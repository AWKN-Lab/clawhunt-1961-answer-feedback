# clawhunt-1961-answer-feedback

ClawHunt #1961 (S3-KB-026) sample repository: answer feedback API
(useful / not_useful / correction) for the member space platform.

## What it implements

`POST /api/kb/answers/{answer_id}/feedback`
`{type: useful | not_useful | correction, comment, cited_n}`

- One feedback per (user, answer); a repeat submit overwrites the old row.
- `not_useful` writes into the knowledge gap list (S3-KB-025).
- `correction` requires `comment` (else 422) and `cited_n` (else 422),
  creates a `kb_correction` record (answer_id, cited_chunk_id, content,
  status open, assignee) and assigns it to the owner of the cited
  document. A repeat correction for the same (user, answer) overwrites
  the old record instead of appending a new one.
- Useful rate is aggregated per document for the admin page.

## Auth and cited chunks (rework, GPT verdict 2026-11-28)

- Identity comes from the `X-Auth-User-Id` header (the authenticated
  session in production). A `user_id` inside the JSON payload is never
  trusted: if present it must equal the header identity (else 403);
  no header means 401.

## Auth stub boundary (second rework, GPT verdict round 2, M11)

- `X-Auth-User-Id` is ONLY a sample auth stub
  (`extract_sample_auth_user_id` in `src/app.py`): it reads the header
  verbatim and performs no verification, so anyone can forge the header
  and impersonate any user inside the sample. The stub does not claim
  to prevent forgery, and it must never ship to production.
- Formal implementation: a trusted auth middleware (session middleware
  / JWT verification middleware) verifies credentials and injects the
  authenticated identity as `request.state.authenticated_user_id`;
  `production_identity_from_middleware` in `src/app.py` is that
  explicit integration point. It reads only the middleware value and
  never any client-supplied header; without middleware identity it is
  401. Production replaces the stub with this function at the route
  (see the comment in the `feedback` route in `src/app.py`).
- `cited_n` is 1-based into the answer's cited-chunk list
  (`ANSWER_CITATIONS` in `src/fixtures.py`); the stored
  `cited_chunk_id` is always resolved from `cited_n`. A
  caller-supplied `cited_chunk_id` must match the resolution (else
  422); a bare chunk id with no `cited_n` is only accepted when it is
  actually cited by this answer. The correction assignee is derived
  from the resolved chunk's document, never from a caller-supplied
  owner.
- Errors raise real HTTP statuses through FastAPI `HTTPException`
  (422 / 401 / 403), never an error dict with HTTP 200. The pure
  function `post_feedback` raises `FeedbackError` with the same status.

## Useful-rate scenes (two datasets, no contradiction)

- Scene A (acceptance demo, `scripts/demo_evidence.py`): u1/u2 mark
  ans-1 useful, u3/u4 mark ans-2 not_useful; doc-a is 2/4 = 0.5.
- Scene B (unit test `test_useful_rate_by_doc`): u1/u2/u3 mark ans-1
  useful, u4 marks ans-2 not_useful; doc-a is 3/4 = 0.75.

## Run

```bash
bash setup.sh   # pytest + mutation check + MANIFEST check, prints SELFTEST: PASS
```

Or directly:

```bash
python -m pytest -q tests/
python scripts/mutation_check.py <pytest interpreter>
```

## Layout

- `src/feedback.py` — core logic (stdlib only, no FastAPI needed)
- `src/app.py` — FastAPI wiring; without fastapi installed only the pure
  function `post_feedback` is exposed, with identical envelope
- `src/fixtures.py` — fictional answers, docs, owners and cited chunks
- `tests/test_feedback.py` — 25 tests covering all three acceptance criteria
- `tests/test_http_status.py` — 8 TestClient tests asserting real HTTP statuses
- `tests/test_auth_stub.py` — 4 tests locking the M11 stub boundary
  (stub is forgeable; production trusts middleware only)
- `scripts/demo_evidence.py` — prints both useful-rate scenes, the
  repeat-correction dedup and the HTTP spot checks used in the evidence file
- `docs/openapi-feedback.yaml` — OpenAPI fragment for the endpoint
- `data/fictional-dataset.json` — fictional dataset used by the tests
- `evidence/ACCEPTANCE-EVIDENCE.md` — real test / mutation / output evidence

## Integration points

- Knowledge gap list: this sample keeps gaps in memory (`Store.gaps`);
  in production it writes to the S3-KB-025 gap table instead — the call
  site is `submit_feedback` in `src/feedback.py`.
- Cited document owner: resolved from the doc table in production;
  here it comes from `src/fixtures.py` (`DOC_OWNER`).
- Persistence: `Store` is an in-memory stand-in for the SQLAlchemy
  models + Alembic migration; the model fields match the task spec
  (kb_correction: answer_id, cited_chunk_id, content, status, assignee).

## Data

Only fictional test data. No real personal or company information,
no customer name anywhere in this repository.
