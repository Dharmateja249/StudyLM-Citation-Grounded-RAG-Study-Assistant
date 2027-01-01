# StudyLM PDF verification

The local run used disposable PostgreSQL 16.2, a Procrastinate worker, HTTP requests to FastAPI, PyMuPDF, an embedded Qdrant index and two authenticated users. Moto emulated S3. Deterministic embeddings tested vector round trips. The citation check supplied a marker for a stored sentence and verified its quote, source, page and bounding boxes. This does not measure semantic retrieval or generated answer quality.

## Findings

| Finding | Reproduction and resolution |
| --- | --- |
| High — documents without text appeared ready | The initial nine-file run exited 1. Both a blank page and a raster copy of a handout reached ready with zero chunks. The ingestion task now returns ERR_NO_TEXT with OCR guidance before publishing a run. It also rejects mismatched embedding counts. |
| High — primary vector write failures were hidden | With production settings and an injected connection failure the regression test exited 1. The write now has to succeed before mirroring. Failures reach the worker's retry handler. This tests an unavailable write, not the hosted cluster's actual state. |
| Medium — the queue retried unprocessable PDFs | The worker log showed a second attempt for the same blank file. The retry policy now skips corrupt and textless documents while retaining retries for connection failures. |

## API cases

| Inputs | Observed behavior after fixes |
| --- | --- |
| Published Latin Modern documents lm-info.pdf and tstlmot1.pdf | Ready with 26 and 11 pages |
| Teaching handout, rotated copy, mixed text and scan | Ready with 2, 2 and 3 pages. Only the text layer is searchable. |
| Blank page, raster-only scan | ERR_NO_TEXT |
| Password-protected document, malformed file | ERR_CORRUPT_FILE |

For each ready document the runner checks page count, the first 64 bytes via HTTP 206, page-one PNG rendering, cross-user stream denial, tenant-filtered retrieval and a citation. After queued notebook deletion it checks notebook and message removal, an empty vector collection and empty object storage. The nine-file API rerun exited 0. An intermediate assertion assumed every chunk had sentence s0. Sentence numbers are page-relative, so the runner now reads the actual sentence ID.

## Reproduction

Use Python 3.12 with verification/requirements.txt, installed frontend dependencies, Chromium and the Latin Modern font documentation. Set STUDYLM_PDF_DIR if the two published files are outside /usr/share/texmf/doc/fonts/lm. Run from the repository root.

```bash
export PYTHONPATH=backend
python -u verification/local.py --pdfs
python -u verification/local.py --pdfs --browser
python -m pytest -q verification/test_vector_write.py verification/test_storage.py
python -m pytest backend/tests -m 'not live' --tb=short --disable-warnings -o 'addopts=-ra --strict-markers' -q
frontend/node_modules/.bin/tsc --project frontend/tsconfig.json --noEmit
frontend/node_modules/.bin/vitest run --root frontend --maxWorkers=2 --minWorkers=1 --testTimeout=20000
```

Hosted Supabase, Qdrant Cloud, R2 and live AI providers were excluded. No hosted project was changed. Image-only scans require external OCR.

## Verification log

* Browser and API combined, exit 0. Chromium signed in, created and filtered notebooks, uploaded tstlmot1.pdf through the file input, observed ready status and signed out. The API then repeated all nine cases. The four expected document errors each appeared once in the worker log. Deletion checks succeeded.
* Backend offline, exit 0. 339 passed, 14 live cases deselected, five warnings. The retry-policy adjustment was made while this run was underway. The focused command below and the browser run exercised the final policy.
* Final targeted checks, exit 0. 23 passed with one PyMuPDF import deprecation warning. The outage checks inject failures.

```bash
python -m pytest -q verification/test_vector_write.py verification/test_storage.py backend/tests/test_ingestion.py --tb=short -o 'addopts=-ra'
```

* TypeScript exited 0. The initial phase-only Vitest run with the default five-second timeout exited 1 with 93 passing tests and three timeouts. A subsequent npm exec invocation used the wrong root and was stopped during collection. The full run uses the explicit frontend root above.
* Full Vitest with concurrent backend and browser work, exit 1. 363 of 364 passed. Interleaved PDF and YouTube citation clicks exceeded 20 seconds. Running tests/challenger_p5_e2e_stress.test.tsx with one worker and the same timeout exited 0 with all 13 passing, including the case in 4.713 seconds. Repeating the full command alone exited 0 with 364 of 364 tests across 43 files in 294.33 seconds. No frontend behavior or assertions changed to address the timeout.

## Files affected by this verification

* backend/app/tasks/ingestion_tasks.py and backend/app/services/qdrant_service.py
* verification/local.py, verification/browser_flow.py, verification/pdf_flow.py, verification/test_vector_write.py and verification/requirements.txt
* docs/pdf-verification.md

## Hosted follow-up

The Supabase connector confirmed StudyLM was INACTIVE. Supabase rejected restoration because the account already had two active free projects. A second status check confirmed INACTIVE. No other project was paused or upgraded. Hosted database tests remain blocked. Qdrant Cloud still requires authenticated dashboard access.

### Restoration and connectivity

After the approved Dev pause, Supabase restored StudyLM. StudyLM and Mumbai both reported ACTIVE_HEALTHY and Dev reported INACTIVE. A read-only SQL query returned 1 through the connector. The public schema contained zero tables. A cross-schema check found only Supabase-managed tables and none of the StudyLM tables or Procrastinate jobs. There is no evidence here of whether the application previously used this instance. No hosted migrations were run. Application connectivity, hosted PDF ingestion and Qdrant Cloud remain unverified.

### Hosted initialization completed

Applied studylm_initial_tables_and_procrastinate to the empty StudyLM public schema after a local PostgreSQL rehearsal. Generate the one-time SQL from the repository root with `PYTHONPATH=backend python verification/supabase_bootstrap.py`. The generator uses SQLModel metadata and the pinned Procrastinate schema. It refuses a populated schema. Do not reapply it to the initialized project.

The Supabase connector executed verification/supabase_smoke.sql successfully. The transaction wrote to all six application tables, deferred a job, verified its queue event, rolled back the synthetic records and checked for residual user and job rows. Sequences may advance. All ten tables have RLS. Anonymous and authenticated browser roles have no table CRUD or public function execution privileges. The security advisor reported RLS without policies, expected for backend-only access. The backend requires a trusted database role with appropriate privileges.

This verifies hosted PostgreSQL through the connector. FastAPI and the worker still require secure database connection strings. Qdrant Cloud, hosted object storage and live AI remain unverified.
