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

Rework fixes (GPT verdict 2026-11-28, M4-M7):
- M4: user_id is the authenticated identity. submit_feedback takes the
  authenticated id as user_id; a user_id carried in the payload
  (payload_user_id) must equal it, otherwise 403; a missing
  authenticated identity is 401. The payload value is never trusted.
- M5: cited_n is parsed (1-based) into the cited chunk via
  resolve_cited_chunk. A caller-supplied cited_chunk_id must match the
  resolution, otherwise 422; a bare cited_chunk_id with no cited_n is
  only accepted when it is actually cited by this answer, otherwise 422.
  The correction assignee is derived from the resolved chunk's document,
  never from a caller-supplied doc_owner (that parameter is accepted
  for backward compatibility but ignored).
- M6: errors are FeedbackError carrying the real HTTP status; the
  FastAPI route in app.py converts them to HTTPException (see app.py).
- M7: a repeat correction for the same (user, answer) overwrites the
  old kb_correction record instead of appending a new one; overwriting
  a correction with another feedback type retracts its record, the same
  way overwriting not_useful retracts its knowledge gap.

Second rework (GPT verdict round 2, 2026-11-28, M11):
- The 401/403 checks below are sample-level only: they compare the
  payload user_id against whatever identity the caller of
  submit_feedback passes in. In the sample that identity comes from
  the X-Auth-User-Id stub in app.py (extract_sample_auth_user_id),
  which performs no verification and is forgeable. The stub does NOT
  claim to prevent impersonation. Production must replace the stub
  with the trusted middleware integration point
  (production_identity_from_middleware in app.py).

This module is pure stdlib so the sample runs without installing FastAPI.
The FastAPI wiring lives in app.py and reuses these exact functions.
"""

from __future__ import annotations

import uuid

from .fixtures import ANSWER_CITATIONS, ANSWER_TO_DOC, CHUNK_TO_DOC, DOC_OWNER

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
    corrections: kb_correction rows (at most one per (user_id, answer_id))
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


def _remove_correction(store: Store, user_id: str, answer_id: str) -> None:
    store.corrections = [
        c
        for c in store.corrections
        if not (c["user_id"] == user_id and c["answer_id"] == answer_id)
    ]


def resolve_cited_chunk(answer_id: str, cited_n) -> str:
    """Parse cited_n (1-based) into the cited chunk id of this answer.

    Raises FeedbackError(422) for a missing answer, a non-integer
    cited_n, or a cited_n outside the cited-chunk list.
    """
    citations = ANSWER_CITATIONS.get(answer_id)
    if citations is None:
        raise FeedbackError(422, f"unknown answer_id: {answer_id!r}")
    if isinstance(cited_n, bool) or not isinstance(cited_n, int):
        raise FeedbackError(422, "cited_n must be an integer (1-based)")
    if cited_n < 1 or cited_n > len(citations):
        raise FeedbackError(422, f"cited_n out of range: {cited_n}")
    return citations[cited_n - 1]


def submit_feedback(
    store: Store,
    user_id: str,
    answer_id: str,
    feedback_type: str,
    comment: str | None = None,
    cited_n: int | None = None,
    cited_chunk_id: str | None = None,
    doc_owner: str | None = None,
    payload_user_id: str | None = None,
) -> dict:
    """Submit (or overwrite) one feedback row. Returns the stored record.

    user_id is the authenticated identity (from the auth context, never
    from the payload). payload_user_id is the untrusted user_id value
    carried in the request body, if any: it must match user_id.
    doc_owner is accepted for backward compatibility but ignored: the
    correction assignee is always derived from the resolved chunk.
    """
    # M4: never trust the payload identity.
    if not user_id:
        raise FeedbackError(401, "authentication required")
    if payload_user_id is not None and payload_user_id != user_id:
        raise FeedbackError(403, "user_id in payload does not match authenticated identity")
    if feedback_type not in VALID_TYPES:
        raise FeedbackError(422, f"invalid feedback type: {feedback_type!r}")
    if feedback_type == "correction" and not (comment or "").strip():
        raise FeedbackError(422, "correction requires comment")

    # M5: the cited chunk always comes from parsing cited_n; a bare
    # cited_chunk_id is never trusted on its own.
    resolved_chunk: str | None = None
    if feedback_type == "correction":
        if cited_n is None:
            raise FeedbackError(422, "correction requires cited_n")
        resolved_chunk = resolve_cited_chunk(answer_id, cited_n)
        if cited_chunk_id is not None and cited_chunk_id != resolved_chunk:
            raise FeedbackError(422, "cited_chunk_id does not match cited_n")
    else:
        if cited_n is not None:
            resolved_chunk = resolve_cited_chunk(answer_id, cited_n)
            if cited_chunk_id is not None and cited_chunk_id != resolved_chunk:
                raise FeedbackError(422, "cited_chunk_id does not match cited_n")
        elif cited_chunk_id is not None:
            if cited_chunk_id not in ANSWER_CITATIONS.get(answer_id, []):
                raise FeedbackError(422, "cited_chunk_id is not a cited chunk of this answer")
            resolved_chunk = cited_chunk_id

    key = (user_id, answer_id)
    old = store.feedback.get(key)
    if old is not None:
        if old["type"] == "not_useful":
            # Overwriting a not_useful feedback retracts its knowledge gap.
            _remove_gap(store, user_id, answer_id)
        if old["type"] == "correction":
            # M7: overwriting a correction retracts its record; a repeat
            # correction below then adds exactly one fresh record.
            _remove_correction(store, user_id, answer_id)

    record = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "answer_id": answer_id,
        "type": feedback_type,
        "comment": comment,
        "cited_chunk_id": resolved_chunk,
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
        # Assignee derived from the resolved chunk's document, never
        # from a caller-supplied owner.
        doc_id = CHUNK_TO_DOC[resolved_chunk]
        store.corrections.append(
            {
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "answer_id": answer_id,
                "cited_chunk_id": resolved_chunk,
                "content": comment,
                "status": "open",
                "assignee": DOC_OWNER[doc_id],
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
