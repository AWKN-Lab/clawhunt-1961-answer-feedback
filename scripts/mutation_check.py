#!/usr/bin/env python3
"""Mutation self-proof: prove the tests really catch regressions, not always green.

A phase: run pytest as-is, all must pass.
B phase: inject 7 mutants one at a time (each changes one line, restore
immediately after and verify SHA256):
  M1 upsert-append: repeat submit appends instead of replacing, expect
     test_repeat_submit_keeps_only_latest to fail;
  M2 correction-no-comment-check: drop the 422 guard, expect
     test_correction_without_comment_returns_422 to fail;
  M3 gap-write-removed: not_useful no longer writes a gap, expect
     test_not_useful_appears_in_gap_list to fail;
  M4 impersonation-guard-removed: payload user_id no longer checked
     against the authenticated identity, expect
     test_payload_user_id_mismatch_returns_403 to fail;
  M5 cited-mismatch-check-removed: cited_chunk_id no longer compared
     with the cited_n resolution, expect
     test_arbitrary_cited_chunk_id_rejected to fail;
  M6 http-error-dict: the route returns the error dict with HTTP 200
     instead of raising HTTPException, expect
     test_http_correction_without_comment_returns_422 to fail.
  M11 production-identity-from-header: the production identity source
     reads the forgeable X-Auth-User-Id header instead of the trusted
     middleware state, expect
     test_production_identity_ignores_forged_header to fail.
C phase: run pytest again, all must pass.
Any phase not matching expectations exits 1; all matching prints
MUTATION CHECK: PASS.
Usage: python3 scripts/mutation_check.py [pytest interpreter]
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FEEDBACK = ROOT / "src" / "feedback.py"
APP = ROOT / "src" / "app.py"

MUTANTS = [
    (
        "M1-upsert-append",
        FEEDBACK,
        '    store.feedback[key] = record',
        '    store.feedback[(user_id, answer_id, record["id"])] = record  # MUTATED: append instead of replace',
        ["tests/test_feedback.py::test_repeat_submit_keeps_only_latest"],
    ),
    (
        "M2-correction-no-comment-check",
        FEEDBACK,
        '    if feedback_type == "correction" and not (comment or "").strip():',
        '    if False:  # MUTATED: correction 422 guard removed',
        ["tests/test_feedback.py::test_correction_without_comment_returns_422"],
    ),
    (
        "M3-gap-write-removed",
        FEEDBACK,
        '    if feedback_type == "not_useful":',
        '    if False:  # MUTATED: not_useful no longer writes a gap',
        ["tests/test_feedback.py::test_not_useful_appears_in_gap_list"],
    ),
    (
        "M4-impersonation-guard-removed",
        FEEDBACK,
        '    if payload_user_id is not None and payload_user_id != user_id:',
        '    if False:  # MUTATED: payload user_id no longer checked',
        ["tests/test_feedback.py::test_payload_user_id_mismatch_returns_403"],
    ),
    (
        "M5-cited-mismatch-check-removed",
        FEEDBACK,
        '        if cited_chunk_id is not None and cited_chunk_id != resolved_chunk:',
        '        if False:  # MUTATED: cited_chunk_id mismatch no longer rejected',
        ["tests/test_feedback.py::test_arbitrary_cited_chunk_id_rejected"],
    ),
    (
        "M6-http-error-dict",
        APP,
        '            raise HTTPException(status_code=exc.status, detail=exc.message)',
        '            return {"code": exc.status, "message": exc.message, "data": None}  # MUTATED: error returned with HTTP 200',
        ["tests/test_http_status.py::test_http_correction_without_comment_returns_422"],
    ),
    (
        "M11-production-identity-from-header",
        APP,
        '    user_id = getattr(getattr(request, "state", None), "authenticated_user_id", None)',
        '    user_id = request.headers.get("X-Auth-User-Id")  # MUTATED: production identity trusts forged header',
        ["tests/test_auth_stub.py::test_production_identity_ignores_forged_header"],
    ),
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_pytest(py: str, args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [py, "-m", "pytest", "-q", *args],
        cwd=ROOT, capture_output=True, text=True, timeout=300,
    )


def main() -> int:
    py = sys.argv[1] if len(sys.argv) > 1 else sys.executable
    originals = {p: sha(p) for p in (FEEDBACK, APP)}

    a = run_pytest(py, ["tests/"])
    print("A-phase:", a.stdout.strip().splitlines()[-1] if a.stdout.strip() else a.stderr.strip())
    if a.returncode != 0:
        print("MUTATION CHECK: FAIL (A-phase not green)")
        return 1

    caught = 0
    for name, target, old, new, tests in MUTANTS:
        text = target.read_text()
        assert old in text, f"mutant anchor missing: {name}"
        target.write_text(text.replace(old, new, 1))
        try:
            r = run_pytest(py, tests)
        finally:
            target.write_text(text)
        ok = sha(target) == originals[target]
        print(f"{name}: returncode={r.returncode} restored_sha_ok={ok}")
        if r.returncode == 0:
            print(f"MUTATION CHECK: FAIL ({name} not caught by tests)")
            return 1
        if not ok:
            print(f"MUTATION CHECK: FAIL ({name} not restored)")
            return 1
        caught += 1

    c = run_pytest(py, ["tests/"])
    print("C-phase:", c.stdout.strip().splitlines()[-1] if c.stdout.strip() else c.stderr.strip())
    if c.returncode != 0:
        print("MUTATION CHECK: FAIL (C-phase not green)")
        return 1
    print(f"MUTATION CHECK: PASS (mutants caught {caught}/{len(MUTANTS)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
