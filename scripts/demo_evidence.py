#!/usr/bin/env python3
"""Demo evidence for the acceptance file (ClawHunt #1961, S3-KB-026).

Prints, with datasets spelled out:
  Scene A (acceptance demo): doc-a useful rate 2/4 = 0.5
  Scene B (unit-test scene):  doc-a useful rate 3/4 = 0.75
  M7 repeat correction: two submits keep exactly one record
  M4/M5/M6 HTTP spot checks via TestClient (real status codes)
  M11 stub boundary: a forged header impersonates in the sample;
      the production function ignores the header and trusts only
      the middleware-injected identity
Usage: python3 scripts/demo_evidence.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.feedback import Store, submit_feedback, useful_rate_by_doc
from src.fixtures import ANSWER_TO_DOC


def scene_a() -> None:
    # Scene A (acceptance demo): u1/u2 mark ans-1 useful,
    # u3/u4 mark ans-2 not_useful; both answers belong to doc-a.
    store = Store()
    submit_feedback(store, "u1", "ans-1", "useful")
    submit_feedback(store, "u2", "ans-1", "useful")
    submit_feedback(store, "u3", "ans-2", "not_useful")
    submit_feedback(store, "u4", "ans-2", "not_useful")
    rates = useful_rate_by_doc(store, ANSWER_TO_DOC)
    print("scene A (acceptance demo): u1 ans-1 useful, u2 ans-1 useful, "
          "u3 ans-2 not_useful, u4 ans-2 not_useful")
    print(f"useful rate doc-a: {rates['doc-a']}  (2/4 = 0.5)")


def scene_b() -> None:
    # Scene B (unit-test scene): u1/u2/u3 mark ans-1 useful,
    # u4 marks ans-2 not_useful; both answers belong to doc-a.
    store = Store()
    submit_feedback(store, "u1", "ans-1", "useful")
    submit_feedback(store, "u2", "ans-1", "useful")
    submit_feedback(store, "u3", "ans-1", "useful")
    submit_feedback(store, "u4", "ans-2", "not_useful")
    rates = useful_rate_by_doc(store, ANSWER_TO_DOC)
    print("scene B (unit-test scene): u1/u2/u3 ans-1 useful, "
          "u4 ans-2 not_useful")
    print(f"useful rate doc-a: {rates['doc-a']}  (3/4 = 0.75)")


def repeat_correction() -> None:
    store = Store()
    submit_feedback(store, "u1", "ans-3", "correction",
                    comment="first version", cited_n=1)
    submit_feedback(store, "u1", "ans-3", "correction",
                    comment="second version", cited_n=1)
    print(f"repeat correction, records: {len(store.corrections)} "
          f"latest content: {store.corrections[0]['content']!r}")


def http_spot_checks() -> None:
    from fastapi.testclient import TestClient

    import src.app as app_module

    app_module.STORE = Store()
    auth = {"X-Auth-User-Id": "u1"}
    with TestClient(app_module.app) as client:
        r = client.post("/api/kb/answers/ans-1/feedback",
                        json={"type": "correction", "cited_n": 1}, headers=auth)
        print(f"HTTP correction without comment -> {r.status_code} "
              f"(detail: {r.json().get('detail')})")
        r = client.post("/api/kb/answers/ans-1/feedback",
                        json={"type": "useful", "user_id": "u2"}, headers=auth)
        print(f"HTTP payload user_id u2 with auth u1 -> {r.status_code}")
        r = client.post("/api/kb/answers/ans-1/feedback",
                        json={"type": "correction", "comment": "wrong",
                              "cited_n": 1, "cited_chunk_id": "chunk-b1"},
                        headers=auth)
        print(f"HTTP arbitrary cited_chunk_id -> {r.status_code}")
        r = client.post("/api/kb/answers/ans-1/feedback",
                        json={"type": "useful"})
        print(f"HTTP no auth header -> {r.status_code}")
        r = client.post("/api/kb/answers/ans-1/feedback",
                        json={"type": "correction", "comment": "wrong figure",
                              "cited_n": 1}, headers=auth)
        print(f"HTTP valid correction -> {r.status_code} "
              f"assignee: {r.json()['data']['cited_chunk_id']} -> "
              f"{app_module.STORE.corrections[0]['assignee']}")


def stub_boundary() -> None:
    from types import SimpleNamespace

    from src.app import extract_sample_auth_user_id, production_identity_from_middleware
    from src.feedback import FeedbackError

    # Sample stub: verbatim, no verification -> forged header u2 is
    # taken as u2. The stub does not prevent impersonation.
    print(f"sample stub, header u2 -> {extract_sample_auth_user_id('u2')!r} (forgeable, test-only)")

    class FakeRequest:
        def __init__(self, state_user=None, headers=None):
            self.state = SimpleNamespace()
            if state_user is not None:
                self.state.authenticated_user_id = state_user
            self.headers = dict(headers or {})

    # Production function: forged header u2 ignored, middleware u1 wins.
    req = FakeRequest(state_user="u1", headers={"X-Auth-User-Id": "u2"})
    print(f"production, middleware u1 + forged header u2 -> "
          f"{production_identity_from_middleware(req)!r} (header ignored)")
    # No middleware identity -> 401 even with a header present.
    try:
        production_identity_from_middleware(FakeRequest(headers={"X-Auth-User-Id": "u1"}))
    except FeedbackError as exc:
        print(f"production, no middleware identity -> {exc.status}")


def main() -> int:
    scene_a()
    scene_b()
    repeat_correction()
    http_spot_checks()
    stub_boundary()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
