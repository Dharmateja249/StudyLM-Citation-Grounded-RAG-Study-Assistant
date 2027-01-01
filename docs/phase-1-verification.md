# StudyLM Phase 1 verification

## Scope and infrastructure

The recovered configuration uses Neon for relational data and Supabase's S3-compatible storage endpoint for files. The recently initialized Supabase PostgreSQL schema is separate. No existing source rows were edited, requeued or deleted. Provider values were supplied to the test process in memory. The archived code and SQLite file were not installed.

* Neon HTTPS SQL read-only checks succeeded. Both pooled and unpooled PostgreSQL connections on port 5432 failed from this runtime, including retries outside the sandbox. The API and Procrastinate require PostgreSQL sessions. The HTTPS probe cannot verify worker connectivity.
* The worker tests used a fresh local PostgreSQL 16.2 server. Live provider tests used Gemini embedding and generation, a temporary 768-dimensional Qdrant Cloud collection and a unique Supabase Storage prefix. These tests incur provider usage. No load test ran against the hosted services.
* The existing Qdrant collection had 123 points. All five points matching the ready YouTube source, notebook, owner and active run contained start timestamps. This read-only check does not exercise a fresh transcript download.

## Existing data

| Source group | Rows | Evidence |
|---|---:|---|
| Ready | 6 | Five PDFs and one YouTube video, all with active index runs |
| Legacy completed | 20 | One notebook, one shared YouTube link, 20 different titles, zero active runs and no matching retained queue jobs |
| Deleting | 2 | One image with failed ingest and delete jobs and one PDF with no matching retained job |

The 20 rows resemble fixtures, but their origin is unconfirmed. The API now maps these unindexed legacy videos to ERR_YT_NOT_INDEXED without changing persisted state. Review the affected notebook before reimporting anything. Check ownership, object paths and the original deletion intent before retrying either deletion. Job history alone does not establish why the historical jobs failed.

## Findings and retests

1. YouTube metadata and transcript requests returned proxy errors, including a retry outside the sandbox. Classifying the generated placeholder title had produced a false education rejection. Missing provider metadata now produces ERR_YT_METADATA_UNAVAILABLE. The combined live run exited 1 with this explicit error. The PDF checks and remote cleanup succeeded. Fresh YouTube ingestion remains unverified.
2. Timestamp links previously used the internal source ID. Both JSON and streamed answers now resolve the video ID from the authorized source URL. A regression test checks a 42.7-second sentence, a 42-second link and the unchanged internal source ID.
3. The first offline suite after the metadata change had six failures, 335 passes and 14 deselections. Six offline cases had relied on live metadata falling back to their fixture titles. Their fixture now supplies metadata explicitly. The rerun passed 341 tests with 14 deselected. The legacy-row test was then added.
4. Email and username login, wrong-password rejection and OAuth redirect state were exercised through FastAPI. Google token exchange and identity verification were mocked in the callback test. Interactive Google consent remains unverified.

## Commands

Run from the repository root with verification dependencies installed. Configure rotated secrets via the runtime environment. The provider runner generates its own database, signing key and collection name. Keep credentials out of version control.

```bash
export PYTHONPATH=backend
python -m pytest backend/tests -m 'not live' -o 'addopts=-ra --strict-markers' -q --tb=short --disable-warnings
python -u verification/local.py --providers
python -u verification/local.py --providers --youtube
python -u verification/local.py --providers --browser
```

The provider runner requires QDRANT_URL, QDRANT_API_KEY, R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET_NAME, GOOGLE_CLIENT_ID, GEMINI_API_KEY and the configured model names. The browser option requires frontend dependencies and Chromium. The browser checks sign-in and notebook navigation. The API runner uploads the PDF and validates citations. The PDF-only command exited 0.

## Remaining actions

Run the app from a host with PostgreSQL egress and YouTube access, using the pooled Neon DSN for DATABASE_URL and the direct DSN for DATABASE_URL_UNPOOLED and PROCRASTINATE_DATABASE_URL. Test interactive Google sign-in on the registered callback origin. The archive contained secrets. Replace the Neon password, storage access keys, Qdrant database key, Google OAuth client secret, Gemini key and application signing key in the corresponding provider accounts and secret store. Verify replacements before retiring old credentials. Signing key rotation invalidates existing sessions. No keys were rotated in this run.

## Final results

The final backend run exited 0 with 342 passing tests, 14 live cases deselected and five warnings. The browser plus provider run exited 0. Chromium completed login, notebook navigation and sign-out. The API uploaded a two-page study handout. The storage download matched the original bytes, two indexed chunks were present in the active remote run, and the answer contained five citations including a page-two quote with coordinates. Queued cleanup removed the records, stored object and vectors. The test collection was removed. One document and one question establish a functional smoke check, not an accuracy benchmark.

## Connectivity recheck

Run the [read-only connectivity probe](../verification/connectivity.py) from the project root on a network with PostgreSQL and YouTube access. Use the current branch, installed backend dependencies and secure local configuration. The probe checks schema access without returning data and checks public video metadata and captions. It never starts a worker.

```powershell
$env:PYTHONPATH = "backend"
python verification/connectivity.py
```

In the cloud runtime, the application, direct and worker PostgreSQL probes returned OperationalError. Metadata and captions returned ProxyError. Exit 1 is intentional if any dependency fails. A disposable local PostgreSQL fixture passed the SQL probe. Direct connectivity and metadata remained blocked after the network retry. Google account consent and provider-side credential rotation remain outstanding.
