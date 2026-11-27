"""Answer feedback core logic (ClawHunt #1961, S3-KB-026).

POST /api/kb/answers/{answer_id}/feedback
  {type: useful | not_useful | correction, comment, cited_n}

Rules (from the task scope):
- one feedback per (user, answer); a repeat submit overwrites the old one;
- not_useful writes into the knowledge gap list (S3-KB-025);
- correction requires comment, creates a kb_correction record
  (answer_id, cited_chunk_id, content, status open/accepted/rejected,
  handler) and assigns it to the owner of the cited document;
- useful rate is aggregated per document for the admin page.

This module is pure stdlib so the sample runs without installing FastAPI.
The FastAPI wiring lives in app.py and reuses these exact functions.
"""

from __future__ import annotations

import uuid

VALID_TYPES = ("useful", "not_useful", "correction")


class FeedbackError(Exception):
    """Carries the HTTP status the API must return."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class Store:
    """In-memory stand-in for the SQLAlchemy tables.

    feedback:   (user_id, answer_id) -> record (one row per pair, latest wins)
    corrections: kb_correction rows
    gaps:        knowledge-gap rows fed by not_useful feedback (S3-KB-025)
    """

    def __init__(self):
        self.feedback: dict[tuple[str, str], dict] = {}
        self.corrections: list[dict] = []
        self.gaps: list[dict] = []


def _remove_gap(store: Store, user_id: str, answer_id: str) -> None:
    store.gaps = [
        g
        for g in store.gaps
        if not (g["user_id"] == user_id and g["answer_id"] == answer_id)
    ]


def submit_feedback(
    store: Store,
    user_id: str,
    answer_id: str,
    feedback_type: str,
    comment: str | None = None,
    cited_chunk_id: str | None = None,
    doc_owner: str | None = None,
) -> dict:
    """Submit (or overwrite) one feedback row. Returns the stored record."""
    if feedback_type not in VALID_TYPES:
        raise FeedbackError(422, f"invalid feedback type: {feedback_type!r}")
    if feedback_type == "correction" and not (comment or "").strip():
        raise FeedbackError(422, "correction requires comment")

    key = (user_id, answer_id)
    old = store.feedback.get(key)
    if old is not None and old["type"] == "not_useful":
        # Overwriting a not_useful feedback retracts its knowledge gap.
        _remove_gap(store, user_id, answer_id)

    record = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "answer_id": answer_id,
        "type": feedback_type,
        "comment": comment,
        "cited_chunk_id": cited_chunk_id,
    }
    store.feedback[key] = record

    if feedback_type == "not_useful":
        store.gaps.append(
            {
                "id": str(uuid.uuid4()),
                "answer_id": answer_id,
                "user_id": user_id,
                "source": "feedback",
                "status": "open",
            }
        )
    elif feedback_type == "correction":
        store.corrections.append(
            {
                "id": str(uuid.uuid4()),
                "answer_id": answer_id,
                "cited_chunk_id": cited_chunk_id,
                "content": comment,
                "status": "open",
                "assignee": doc_owner,
            }
        )
    return record


def list_gaps(store: Store) -> list[dict]:
    """Knowledge gap list (S3-KB-025): every current not_useful feedback."""
    return list(store.gaps)


def useful_rate_by_doc(store: Store, answer_to_doc: dict[str, str]) -> dict[str, dict]:
    """Per-document useful rate for the admin page.

    {doc_id: {"useful": n, "total": m, "rate": n / m}}
    Only answers present in answer_to_doc are counted.
    """
    per_doc: dict[str, dict] = {}
    for (user_id, answer_id), rec in store.feedback.items():
        doc_id = answer_to_doc.get(answer_id)
        if doc_id is None:
            continue
        slot = per_doc.setdefault(doc_id, {"useful": 0, "total": 0})
        slot["total"] += 1
        if rec["type"] == "useful":
            slot["useful"] += 1
    for slot in per_doc.values():
        slot["rate"] = slot["useful"] / slot["total"] if slot["total"] else 0.0
    return per_doc
