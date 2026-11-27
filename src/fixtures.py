"""Fictional fixtures (ClawHunt #1961, S3-KB-026).

All data is fictional. No real personal or company information,
no customer name anywhere.
"""

from __future__ import annotations

# answer_id -> doc_id
ANSWER_TO_DOC = {
    "ans-1": "doc-a",
    "ans-2": "doc-a",
    "ans-3": "doc-b",
    "ans-4": "doc-b",
}

# doc_id -> owner (the person a correction is assigned to)
DOC_OWNER = {
    "doc-a": "owner-alice",
    "doc-b": "owner-bob",
}

# answer_id -> cited chunk id (used by correction feedback)
ANSWER_CHUNK = {
    "ans-1": "chunk-a1",
    "ans-2": "chunk-a2",
    "ans-3": "chunk-b1",
    "ans-4": "chunk-b2",
}
