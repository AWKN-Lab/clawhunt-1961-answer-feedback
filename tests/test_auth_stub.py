"""Auth stub boundary tests (ClawHunt #1961, S3-KB-026, M11 second rework).

Honest boundary, stated up front: the X-Auth-User-Id header is ONLY a
sample auth stub (extract_sample_auth_user_id in src/app.py). It reads
the header verbatim and performs NO verification, so a forged header
impersonates any user inside the sample. The stub does not claim to
prevent forgery. These tests lock that boundary in:

  1. the stub returns the header value as-is (forgeable by design);
  2. production identity comes ONLY from the trusted middleware
     (request.state.authenticated_user_id) and ignores any forged
     header; without middleware identity it is 401.
"""

from types import SimpleNamespace

import pytest

from src.app import extract_sample_auth_user_id, production_identity_from_middleware
from src.feedback import FeedbackError


class FakeRequest:
    """Minimal stand-in for a Starlette Request (state + headers)."""

    def __init__(self, state_user=None, headers=None):
        self.state = SimpleNamespace()
        if state_user is not None:
            self.state.authenticated_user_id = state_user
        self.headers = dict(headers or {})


def test_stub_returns_header_value_verbatim():
    # The stub does no verification: whatever the header says is what
    # the sample treats as the identity. That is the documented limit.
    assert extract_sample_auth_user_id("u2") == "u2"
    assert extract_sample_auth_user_id(None) is None


def test_production_identity_requires_middleware():
    # No middleware identity injected -> 401, even with a header present.
    req = FakeRequest(headers={"X-Auth-User-Id": "u1"})
    with pytest.raises(FeedbackError) as exc:
        production_identity_from_middleware(req)
    assert exc.value.status == 401


def test_production_identity_uses_middleware_value():
    req = FakeRequest(state_user="u1", headers={"X-Auth-User-Id": "u2"})
    assert production_identity_from_middleware(req) == "u1"


def test_production_identity_ignores_forged_header():
    # Forged header claims u2; the middleware-injected identity is u1.
    # Production must trust the middleware value, never the header.
    req = FakeRequest(state_user="u1", headers={"X-Auth-User-Id": "u2"})
    assert production_identity_from_middleware(req) == "u1"
    assert production_identity_from_middleware(req) != req.headers["X-Auth-User-Id"]
