"""Tests for the answer feedback API (ClawHunt #1961, S3-KB-026).

Covers all three acceptance criteria from the platform verbatim:
  AC1 repeat submit keeps only the latest row;
  AC2 correction without comment returns 422 and a correction is
      assigned to the cited document's owner;
  AC3 not_useful feedback shows up in the knowledge gap list.

Plus the rework fixes from the GPT verdict 2026-11-28:
  M4 authenticated identity (payload user_id never trusted);
  M5 cited_n parsing (arbitrary cited_chunk_id rejected);
  M7 repeat correction overwrites instead of appending, and the two
      useful-rate scenes (demo 2/4 = 0.5 vs test 3/4 = 0.75) are
      kept as separate tests with their datasets spelled out.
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
        submit_feedback(store, "u1", "ans-1", "correction", cited_n=1)
    assert exc.value.status == 422
    assert store.feedback == {}
    assert store.corrections == []


def test_correction_blank_comment_returns_422():
    store = Store()
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(store, "u1", "ans-1", "correction", comment="   ", cited_n=1)
    assert exc.value.status == 422


def test_correction_assigned_to_doc_owner():
    store = Store()
    # doc_owner is deliberately wrong here: the assignee must be derived
    # from the resolved chunk (chunk-a1 -> doc-a -> owner-alice), never
    # from a caller-supplied owner (M5).
    submit_feedback(
        store, "u1", "ans-1", "correction",
        comment="the cited chunk is outdated",
        cited_n=1, cited_chunk_id="chunk-a1", doc_owner="owner-bob",
    )
    assert len(store.corrections) == 1
    rec = store.corrections[0]
    assert rec["assignee"] == "owner-alice"
    assert rec["status"] == "open"


def test_correction_record_fields():
    store = Store()
    submit_feedback(
        store, "u1", "ans-3", "correction",
        comment="wrong figure", cited_n=1, cited_chunk_id="chunk-b1",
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
    # Scene B (unit-test scene): u1/u2/u3 mark ans-1 useful, u4 marks
    # ans-2 not_useful; both answers belong to doc-a.
    # doc-a: useful 3, total 4, rate 3/4 = 0.75.
    store = Store()
    submit_feedback(store, "u1", "ans-1", "useful")
    submit_feedback(store, "u2", "ans-1", "useful")
    submit_feedback(store, "u3", "ans-1", "useful")
    submit_feedback(store, "u4", "ans-2", "not_useful")
    rates = useful_rate_by_doc(store, ANSWER_TO_DOC)
    assert rates["doc-a"]["useful"] == 3
    assert rates["doc-a"]["total"] == 4
    assert rates["doc-a"]["rate"] == 0.75


def test_useful_rate_demo_scene_half():
    # Scene A (acceptance-demo scene, evidence file): u1/u2 mark ans-1
    # useful, u3/u4 mark ans-2 not_useful; both answers belong to doc-a.
    # doc-a: useful 2, total 4, rate 2/4 = 0.5. A different dataset
    # from scene B above, so 0.5 and 0.75 do not contradict each other.
    store = Store()
    submit_feedback(store, "u1", "ans-1", "useful")
    submit_feedback(store, "u2", "ans-1", "useful")
    submit_feedback(store, "u3", "ans-2", "not_useful")
    submit_feedback(store, "u4", "ans-2", "not_useful")
    rates = useful_rate_by_doc(store, ANSWER_TO_DOC)
    assert rates["doc-a"]["useful"] == 2
    assert rates["doc-a"]["total"] == 4
    assert rates["doc-a"]["rate"] == 0.5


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


# --- M4: authenticated identity; payload user_id is never trusted ---


def test_payload_user_id_mismatch_returns_403():
    store = Store()
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(
            store, "u1", "ans-1", "useful", payload_user_id="u2",
        )
    assert exc.value.status == 403
    assert store.feedback == {}


def test_missing_auth_user_returns_401():
    store = Store()
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(store, "", "ans-1", "useful")
    assert exc.value.status == 401
    assert store.feedback == {}


def test_payload_user_id_matching_auth_ok():
    store = Store()
    rec = submit_feedback(
        store, "u1", "ans-1", "useful", payload_user_id="u1",
    )
    assert rec["user_id"] == "u1"
    assert len(store.feedback) == 1


def test_payload_user_id_absent_uses_auth():
    store = Store()
    rec = submit_feedback(store, "u1", "ans-1", "useful")
    assert rec["user_id"] == "u1"


# --- M5: cited_n parsing; arbitrary cited_chunk_id rejected ---


def test_correction_without_cited_n_returns_422():
    store = Store()
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(store, "u1", "ans-1", "correction", comment="wrong")
    assert exc.value.status == 422
    assert store.corrections == []


def test_cited_n_out_of_range_returns_422():
    store = Store()
    # ans-1 cites exactly one chunk, so cited_n=2 is out of range;
    # cited_n=0 is below the 1-based range.
    for bad_n in (0, 2):
        with pytest.raises(FeedbackError) as exc:
            submit_feedback(
                store, "u1", "ans-1", "correction",
                comment="wrong", cited_n=bad_n,
            )
        assert exc.value.status == 422
    assert store.corrections == []


def test_cited_n_non_integer_returns_422():
    store = Store()
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(
            store, "u1", "ans-1", "correction",
            comment="wrong", cited_n="1",
        )
    assert exc.value.status == 422


def test_arbitrary_cited_chunk_id_rejected():
    store = Store()
    # cited_n=1 on ans-1 resolves to chunk-a1; claiming chunk-b1
    # (a chunk of another document) must not pass.
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(
            store, "u1", "ans-1", "correction",
            comment="wrong", cited_n=1, cited_chunk_id="chunk-b1",
        )
    assert exc.value.status == 422
    assert store.corrections == []
    assert store.feedback == {}


def test_cited_chunk_id_matching_cited_n_ok():
    store = Store()
    rec = submit_feedback(
        store, "u1", "ans-1", "correction",
        comment="wrong", cited_n=1, cited_chunk_id="chunk-a1",
    )
    assert rec["cited_chunk_id"] == "chunk-a1"
    assert store.corrections[0]["cited_chunk_id"] == "chunk-a1"


def test_bare_cited_chunk_id_not_in_answer_rejected():
    store = Store()
    # No cited_n to anchor it, and chunk-b1 is not cited by ans-1.
    with pytest.raises(FeedbackError) as exc:
        submit_feedback(
            store, "u1", "ans-1", "useful", cited_chunk_id="chunk-b1",
        )
    assert exc.value.status == 422
    assert store.feedback == {}


# --- M7: repeat correction overwrites instead of appending ---


def test_repeat_correction_keeps_one_record():
    store = Store()
    submit_feedback(
        store, "u1", "ans-3", "correction",
        comment="first version", cited_n=1,
    )
    submit_feedback(
        store, "u1", "ans-3", "correction",
        comment="second version", cited_n=1,
    )
    assert len(store.corrections) == 1
    assert store.corrections[0]["content"] == "second version"
    assert store.corrections[0]["status"] == "open"
    assert len(store.feedback) == 1


def test_correction_overwritten_by_useful_removes_correction():
    store = Store()
    submit_feedback(
        store, "u1", "ans-3", "correction",
        comment="wrong figure", cited_n=1,
    )
    assert len(store.corrections) == 1
    submit_feedback(store, "u1", "ans-3", "useful")
    assert store.corrections == []
    assert len(store.feedback) == 1
