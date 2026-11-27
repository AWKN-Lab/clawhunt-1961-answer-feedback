"""FastAPI wiring (ClawHunt #1961, S3-KB-026).

POST /api/kb/answers/{answer_id}/feedback, returns the unified envelope.
This sample does not force FastAPI to be installed: without it only the
pure function post_feedback is exposed, for tests and integration;
with fastapi installed, app is a working route.
The knowledge-gap list (S3-KB-025) is a stub here; the integration point
is documented in README.
"""

from __future__ import annotations

from .feedback import FeedbackError, Store, list_gaps, submit_feedback, useful_rate_by_doc
from .fixtures import ANSWER_CHUNK, ANSWER_TO_DOC, DOC_OWNER

STORE = Store()


def post_feedback(answer_id: str, payload: dict) -> dict:
    """Same envelope as the route, without needing FastAPI."""
    try:
        record = submit_feedback(
            STORE,
            user_id=payload.get("user_id", "user-1"),
            answer_id=answer_id,
            feedback_type=payload.get("type"),
            comment=payload.get("comment"),
            cited_chunk_id=payload.get("cited_chunk_id")
            or ANSWER_CHUNK.get(answer_id),
            doc_owner=DOC_OWNER.get(ANSWER_TO_DOC.get(answer_id, "")),
        )
    except FeedbackError as exc:
        return {"code": exc.status, "message": exc.message, "data": None}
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
    from fastapi import FastAPI  # type: ignore

    app = FastAPI(title="answer-feedback")

    @app.post("/api/kb/answers/{answer_id}/feedback")
    def feedback(answer_id: str, payload: dict):
        return post_feedback(answer_id, payload)

    @app.get("/api/kb/gaps")
    def gaps():
        return get_gaps()

    @app.get("/api/kb/docs/useful-rate")
    def useful_rate():
        return get_useful_rate()

except ImportError:  # pragma: no cover - fallback when fastapi is absent
    app = None
