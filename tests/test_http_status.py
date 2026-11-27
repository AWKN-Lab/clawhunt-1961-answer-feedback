"""HTTP status tests (ClawHunt #1961, S3-KB-026, M6 fix).

The FastAPI route must return the real HTTP status code, not an error
dict with HTTP 200. These tests assert on response.status_code through
fastapi.testclient.TestClient, not only on the response body.
"""

import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

import src.app as app_module
from src.feedback import Store


@pytest.fixture()
def client():
    app_module.STORE = Store()
    with TestClient(app_module.app) as c:
        yield c


AUTH = {"X-Auth-User-Id": "u1"}


def test_http_correction_without_comment_returns_422(client):
    resp = client.post(
        "/api/kb/answers/ans-1/feedback",
        json={"type": "correction", "cited_n": 1},
        headers=AUTH,
    )
    assert resp.status_code == 422
    assert app_module.STORE.feedback == {}
    assert app_module.STORE.corrections == []


def test_http_correction_blank_comment_returns_422(client):
    resp = client.post(
        "/api/kb/answers/ans-1/feedback",
        json={"type": "correction", "comment": "   ", "cited_n": 1},
        headers=AUTH,
    )
    assert resp.status_code == 422


def test_http_impersonation_returns_403(client):
    resp = client.post(
        "/api/kb/answers/ans-1/feedback",
        json={"type": "useful", "user_id": "u2"},
        headers=AUTH,
    )
    assert resp.status_code == 403
    assert app_module.STORE.feedback == {}


def test_http_missing_auth_returns_401(client):
    resp = client.post(
        "/api/kb/answers/ans-1/feedback",
        json={"type": "useful"},
    )
    assert resp.status_code == 401


def test_http_correction_ok_returns_200(client):
    resp = client.post(
        "/api/kb/answers/ans-1/feedback",
        json={"type": "correction", "comment": "the cited chunk is outdated", "cited_n": 1},
        headers=AUTH,
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["cited_chunk_id"] == "chunk-a1"
    assert len(app_module.STORE.corrections) == 1
    assert app_module.STORE.corrections[0]["assignee"] == "owner-alice"


def test_http_arbitrary_chunk_returns_422(client):
    resp = client.post(
        "/api/kb/answers/ans-1/feedback",
        json={"type": "correction", "comment": "wrong", "cited_n": 1, "cited_chunk_id": "chunk-b1"},
        headers=AUTH,
    )
    assert resp.status_code == 422
    assert app_module.STORE.corrections == []


def test_http_forged_header_impersonates_in_sample(client):
    # M11 boundary, honest disclosure: the sample auth stub trusts the
    # header verbatim, so a forged X-Auth-User-Id: u2 is recorded as
    # u2. The stub does NOT prevent impersonation; that is exactly why
    # production must replace it with the trusted middleware
    # (production_identity_from_middleware), never ship the stub.
    resp = client.post(
        "/api/kb/answers/ans-1/feedback",
        json={"type": "useful"},
        headers={"X-Auth-User-Id": "u2"},
    )
    assert resp.status_code == 200
    assert app_module.STORE.feedback[("u2", "ans-1")]["user_id"] == "u2"


def test_http_repeat_correction_keeps_one_record(client):
    for comment in ("first version", "second version"):
        resp = client.post(
            "/api/kb/answers/ans-3/feedback",
            json={"type": "correction", "comment": comment, "cited_n": 1},
            headers=AUTH,
        )
        assert resp.status_code == 200
    assert len(app_module.STORE.corrections) == 1
    assert app_module.STORE.corrections[0]["content"] == "second version"
