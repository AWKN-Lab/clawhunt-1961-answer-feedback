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

# answer_id -> ordered list of cited chunk ids.
# cited_n is 1-based into this list: cited_n=1 is the first cited chunk.
# The cited_chunk_id of a correction is always resolved from cited_n here;
# a caller-supplied chunk id is only accepted when it matches the
# resolution, never trusted on its own (M5 fix).
ANSWER_CITATIONS = {
    "ans-1": ["chunk-a1"],
    "ans-2": ["chunk-a2"],
    "ans-3": ["chunk-b1"],
    "ans-4": ["chunk-b2"],
}

# chunk_id -> doc_id (the document a chunk belongs to)
CHUNK_TO_DOC = {
    "chunk-a1": "doc-a",
    "chunk-a2": "doc-a",
    "chunk-b1": "doc-b",
    "chunk-b2": "doc-b",
}
