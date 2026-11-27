#!/usr/bin/env python3
"""Mutation self-proof: prove the tests really catch regressions, not always green.

A phase: run pytest as-is, all must pass.
B phase: inject 3 mutants one at a time (each changes one line, restore
immediately after and verify SHA256):
  M1 upsert-append: repeat submit appends instead of replacing, expect
     test_repeat_submit_keeps_only_latest to fail;
  M2 correction-no-comment-check: drop the 422 guard, expect
     test_correction_without_comment_returns_422 to fail;
  M3 gap-write-removed: not_useful no longer writes a gap, expect
     test_not_useful_appears_in_gap_list to fail.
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
TARGET = ROOT / "src" / "feedback.py"

MUTANTS = [
    (
        "M1-upsert-append",
        '    store.feedback[key] = record',
        '    store.feedback[(user_id, answer_id, record["id"])] = record  # MUTATED: append instead of replace',
        ["tests/test_feedback.py::test_repeat_submit_keeps_only_latest"],
    ),
    (
        "M2-correction-no-comment-check",
        '    if feedback_type == "correction" and not (comment or "").strip():',
        '    if False:  # MUTATED: correction 422 guard removed',
        ["tests/test_feedback.py::test_correction_without_comment_returns_422"],
    ),
    (
        "M3-gap-write-removed",
        '    if feedback_type == "not_useful":',
        '    if False:  # MUTATED: not_useful no longer writes a gap',
        ["tests/test_feedback.py::test_not_useful_appears_in_gap_list"],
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
    original = sha(TARGET)

    a = run_pytest(py, ["tests/"])
    print("A-phase:", a.stdout.strip().splitlines()[-1] if a.stdout.strip() else a.stderr.strip())
    if a.returncode != 0:
        print("MUTATION CHECK: FAIL (A-phase not green)")
        return 1

    caught = 0
    for name, old, new, tests in MUTANTS:
        text = TARGET.read_text()
        assert old in text, f"mutant anchor missing: {name}"
        TARGET.write_text(text.replace(old, new, 1))
        try:
            r = run_pytest(py, tests)
        finally:
            TARGET.write_text(text)
        ok = sha(TARGET) == original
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
    print(f"MUTATION CHECK: PASS (mutants caught {caught}/3)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
