"""FastAPI wiring (ClawHunt #1961, S3-KB-026).

POST /api/kb/answers/{answer_id}/feedback, returns the unified envelope.
This sample does not force FastAPI to be installed: without it only the
pure function post_feedback is exposed, for tests and integration;
with fastapi installed, app is a working route.
The knowledge-gap list (S3-KB-025) is a stub here; the integration point
is documented in README.

Rework fixes (GPT verdict 2026-11-28, M4/M6):
- M4: the caller identity comes from the X-Auth-User-Id header (the
  authenticated session in production). A user_id inside the JSON
  payload is passed through as the untrusted payload_user_id and must
  match the header, otherwise 403; no header means 401. The payload
  value is never used as the identity.
- M6: errors are never returned as an error dict with HTTP 200.
  post_feedback raises FeedbackError; the route converts it to
  FastAPI HTTPException, so the real HTTP status is returned
  (422 for a correction without comment, 401/403 for auth failures).

Second rework (GPT verdict round 2, 2026-11-28, M11):
- The X-Auth-User-Id header is ONLY a sample auth stub
  (extract_sample_auth_user_id): it reads the header verbatim and
  performs no verification, so anyone can forge it and impersonate
  any user. It exists solely so the sample can exercise the 401/403
  paths without a real auth stack. It must never ship to production.
- Production identity must come from a trusted auth middleware
  (session middleware / JWT verification middleware) that verifies
  credentials and injects the authenticated identity server-side;
  production_identity_from_middleware is that explicit integration
  point. It reads ONLY request.state.authenticated_user_id and never
  any client-supplied header: external headers are forgeable and
  must never be trusted directly as identity.
"""

from __future__ import annotations

from .feedback import FeedbackError, Store, list_gaps, submit_feedback, useful_rate_by_doc
from .fixtures import ANSWER_TO_DOC

STORE = Store()


def extract_sample_auth_user_id(x_auth_user_id: str | None) -> str | None:
    """Sample auth stub (TEST ENVIRONMENT ONLY, M11).

    Returns the X-Auth-User-Id header value verbatim. This stub
    performs NO verification: any caller can send any header value
    and impersonate any user, so it proves nothing about identity.
    It exists only so the sample can exercise the 401/403 paths
    without a real auth stack. Production MUST replace it with
    production_identity_from_middleware below; never ship this stub,
    and never trust an external request header as identity.
    """
    return x_auth_user_id


def production_identity_from_middleware(request) -> str:
    """Production identity source (NOT wired into the sample route).

    Integration point for the formal implementation: a trusted auth
    middleware (session middleware / JWT verification middleware)
    verifies the caller's credentials and injects the authenticated
    identity as request.state.authenticated_user_id. This function
    reads ONLY that server-side value. It never reads X-Auth-User-Id
    or any other client-supplied header: external headers are
    forgeable and must never be trusted directly as identity.
    Missing middleware identity means 401.
    """
    user_id = getattr(getattr(request, "state", None), "authenticated_user_id", None)
    if not user_id:
        raise FeedbackError(401, "authentication required (middleware identity missing)")
    return user_id


def post_feedback(answer_id: str, payload: dict, auth_user_id: str | None = None) -> dict:
    """Same envelope as the route, without needing FastAPI.

    auth_user_id is the authenticated identity (sample: the
    X-Auth-User-Id stub; production: the trusted middleware value).
    Raises FeedbackError (with .status) on any failure; the FastAPI
    route turns it into an HTTPException with the real HTTP status.
    """
    record = submit_feedback(
        STORE,
        user_id=auth_user_id or "",
        answer_id=answer_id,
        feedback_type=payload.get("type"),
        comment=payload.get("comment"),
        cited_n=payload.get("cited_n"),
        cited_chunk_id=payload.get("cited_chunk_id"),
        payload_user_id=payload.get("user_id"),
    )
    return {"code": 0, "message": "ok", "data": record}


def get_gaps() -> dict:
    return {"code": 0, "message": "ok", "data": list_gaps(STORE)}


def get_useful_rate() -> dict:
    return {
        "code": 0,
        "message": "ok",
        "data": useful_rate_by_doc(STORE, ANSWER_TO_DOC),
    }


try:
    from fastapi import FastAPI, Header, HTTPException  # type: ignore

    app = FastAPI(title="answer-feedback")

    @app.post("/api/kb/answers/{answer_id}/feedback")
    def feedback(
        answer_id: str,
        payload: dict,
        x_auth_user_id: str | None = Header(default=None, alias="X-Auth-User-Id"),
    ):
        try:
            # M11: sample route uses the auth stub; production replaces
            # extract_sample_auth_user_id with
            # production_identity_from_middleware(request).
            return post_feedback(
                answer_id, payload,
                auth_user_id=extract_sample_auth_user_id(x_auth_user_id),
            )
        except FeedbackError as exc:
            raise HTTPException(status_code=exc.status, detail=exc.message)

    @app.get("/api/kb/gaps")
    def gaps():
        return get_gaps()

    @app.get("/api/kb/docs/useful-rate")
    def useful_rate():
        return get_useful_rate()

except ImportError:  # pragma: no cover - fallback when fastapi is absent
    app = None
