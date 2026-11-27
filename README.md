# clawhunt-1961-answer-feedback

ClawHunt #1961 (S3-KB-026) sample repository: answer feedback API
(useful / not_useful / correction) for the member space platform.

## What it implements

`POST /api/kb/answers/{answer_id}/feedback`
`{type: useful | not_useful | correction, comment, cited_n}`

- One feedback per (user, answer); a repeat submit overwrites the old row.
- `not_useful` writes into the knowledge gap list (S3-KB-025).
- `correction` requires `comment` (else 422), creates a `kb_correction`
  record (answer_id, cited_chunk_id, content, status open, assignee) and
  assigns it to the owner of the cited document.
- Useful rate is aggregated per document for the admin page.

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
- `src/fixtures.py` — fictional answers, docs and owners
- `tests/test_feedback.py` — 12 tests covering all three acceptance criteria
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
