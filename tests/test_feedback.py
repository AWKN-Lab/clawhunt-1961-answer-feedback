"""Tests for the answer feedback API (ClawHunt #1961, S3-KB-026).

Covers all three acceptance criteria from the platform verbatim:
  AC1 repeat submit keeps only the latest row;
  AC2 correction without comment returns 422 and a correction is
      assigned to the cited document's owner;
  AC3 not_useful feedback shows up in the knowledge gap list.
"""

import pytest

from src.feedback import FeedbackError, Store, list_gaps, submit_feedback, useful_rate_by_doc
from src.fixtures import ANSWER_TO_DOC, DOC_OWNER


def test_repeat_submit_keeps_only_latest():
    store = Store()
    submit_feedback(store, "u1", "ans-1", "useful")
    submit_feedback(store, "u1", "ans-1", "not_useful")
    assert len(store.feedback) == 1
    assert store.feedback[("u1", "ans-1")]["type"] == "not_useful"


def test_repeat_submit_same_type_keeps_one_row():
    store = Store()
    submit_feedback(store, "u1", "ans-1", "useful")
    submit_feedback(store, "u1", "ans-1", "useful")
    assert len(store.feedback) == 1


def test_correction_without_comment_returns_422():
    store = Store()
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(store, "u1", "ans-1", "correction")
    assert exc.value.status == 422
    assert store.feedback == {}
    assert store.corrections == []


def test_correction_blank_comment_returns_422():
    store = Store()
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(store, "u1", "ans-1", "correction", comment="   ")
    assert exc.value.status == 422


def test_correction_assigned_to_doc_owner():
    store = Store()
    submit_feedback(
        store, "u1", "ans-1", "correction",
        comment="the cited chunk is outdated",
        cited_chunk_id="chunk-a1", doc_owner=DOC_OWNER["doc-a"],
    )
    assert len(store.corrections) == 1
    rec = store.corrections[0]
    assert rec["assignee"] == "owner-alice"
    assert rec["status"] == "open"


def test_correction_record_fields():
    store = Store()
    submit_feedback(
        store, "u1", "ans-3", "correction",
        comment="wrong figure", cited_chunk_id="chunk-b1",
        doc_owner=DOC_OWNER["doc-b"],
    )
    rec = store.corrections[0]
    assert rec["answer_id"] == "ans-3"
    assert rec["cited_chunk_id"] == "chunk-b1"
    assert rec["content"] == "wrong figure"
    assert rec["status"] == "open"


def test_not_useful_appears_in_gap_list():
    store = Store()
    submit_feedback(store, "u1", "ans-2", "not_useful")
    gaps = list_gaps(store)
    assert len(gaps) == 1
    assert gaps[0]["answer_id"] == "ans-2"
    assert gaps[0]["source"] == "feedback"


def test_not_useful_overwritten_removes_gap():
    store = Store()
    submit_feedback(store, "u1", "ans-2", "not_useful")
    assert len(list_gaps(store)) == 1
    submit_feedback(store, "u1", "ans-2", "useful")
    assert list_gaps(store) == []


def test_useful_does_not_create_gap():
    store = Store()
    submit_feedback(store, "u1", "ans-1", "useful")
    assert list_gaps(store) == []


def test_useful_rate_by_doc():
    store = Store()
    submit_feedback(store, "u1", "ans-1", "useful")
    submit_feedback(store, "u2", "ans-1", "useful")
    submit_feedback(store, "u3", "ans-1", "useful")
    submit_feedback(store, "u4", "ans-2", "not_useful")
    rates = useful_rate_by_doc(store, ANSWER_TO_DOC)
    assert rates["doc-a"]["useful"] == 3
    assert rates["doc-a"]["total"] == 4
    assert rates["doc-a"]["rate"] == 0.75


def test_invalid_type_returns_422():
    store = Store()
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(store, "u1", "ans-1", "maybe")
    assert exc.value.status == 422


def test_different_users_keep_separate_rows():
    store = Store()
    submit_feedback(store, "u1", "ans-1", "useful")
    submit_feedback(store, "u2", "ans-1", "not_useful")
    assert len(store.feedback) == 2
    assert len(list_gaps(store)) == 1
