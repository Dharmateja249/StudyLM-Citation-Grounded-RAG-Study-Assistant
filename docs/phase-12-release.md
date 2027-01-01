# Phase 12 · Release candidate

**Decision — hold public deployment.** The application passed a loopback Caddy smoke test and a live provider rerun. The six-service Docker build and startup remain unverified. The Docker daemon uses VFS on a 7.9 GiB volume with only 64 MiB free at preflight. The separate scratch mount cannot hold this daemon’s image layers. Repeating the previous build there would fill the workspace again. No public endpoint was created.

## Findings and verification

| Finding | Action and result |
|---|---|
| Caddy rejected the compression configuration | Caddy 2.11.9 reported an unrecognized response matcher. Moved stream exclusions to a named request matcher. Caddy validation and four frontend parity tests passed. |
| Qdrant readiness depended on curl | The [pinned image recipe](https://github.com/qdrant/qdrant/blob/v1.12.1/Dockerfile#L107-L116) uses Debian slim without installing curl by default. Switched to a Bash HTTP status probe. The rendered command accepted 200 and rejected 503 against a local test server. The actual image was not started. |
| Services could start before their dependencies were ready | Frontend and Caddy now wait for healthy upstreams. The six-service CI smoke job validates isolation and checks the queue, API, frontend rewrite, proxy and vector service. Only configuration mode ran here. |
| Live comparison and quiz failures | The initial comparison returned 422. An unchanged rerun reached the quiz and returned 502. The original 502 cause remains unknown. Replacing the duplicate-page comparison fixture with a distinct seat-reservation example still produced 422. The model returned an empty deck. |
| Comparison lacked explicit document grouping in the prompt | Grouped excerpts by document, kept internal source IDs server-side, made cross-document evidence requirements explicit and set temperature to 0.2. The existing server-side citation and choice validators remain active. The revised live run completed. One success does not establish a reliability rate or isolate which change caused the improvement. |

The final live check used two generated teaching PDFs, disposable local PostgreSQL, Gemini, hosted Qdrant and Supabase object storage. It produced one comparison, two quiz items and two flashcards, resumed a saved review and returned five citations in both JSON and SSE. The same-model judge accepted the answer and a quote control, rejected an invented fee and the marker check rejected an invalid reference. A judge call retried once on HTTP 503. Object and vector cleanup and temporary collection removal were confirmed. No hosted application database, browser OAuth consent, real YouTube processing or public TLS termination was tested.

## Reproduce from the repository root

Use the [setup instructions](../README.md), a writable runtime directory, Caddy on PATH and the verification dependencies. The proxy test accepts CADDY_BIN and STUDYLM_NEXT_BUILD to use a local executable and an existing production build. The run here reused Phase 11’s Next.js 15.5.31 output. Caddy's listener and upstream addresses were changed only in a temporary copy to use loopback ports.

| Command | Result |
|---|---|
| `caddy validate --config frontend/docker/Caddyfile` | Initially rejected, then exit 0 |
| `pnpm --dir frontend exec vitest run tests/phase5/test_deployment_docker_parity.test.ts` | Exit 0, 4/4. The 370-test run in the README is from Phase 11. |
| `python verification/compose_db.py` | Exit 0, psycopg and PostgreSQL 16.2 |
| `bash verification/release_smoke.sh --config-only` | Exit 0, six isolated services, no published ports |
| `python -u verification/local.py --proxy --pdfs` | Exit 0 twice. Real Caddy, standalone HTML, CSS, CSP, API readiness, PostgreSQL, PDF byte ranges, uncompressed streams and cleanup. Local Qdrant, emulated object storage and simulated AI. |
| `python -m pytest backend/tests/test_study_tools.py -q -o addopts=''` | Exit 0, 10/10 |
| `python -m pytest backend/tests -m 'not live' --tb=short -o addopts='' -q` | Exit 0, 401 passed, 14 deselected |
| `python -u verification/local.py --providers` | Live settings injected in memory. Exit codes 1, 1, 1, 0 across attempts. |
| `bash verification/release_smoke.sh` | Pending on a Docker host with sufficient disk. Hosted CI has not run. |

## Before deployment

1. Run the six-service test on a clean Docker runner and inspect health and cleanup. Use the current source tree. Previously exported images predate these changes.
2. Configure an HTTPS ingress, production origin and OAuth callbacks. Keep database, vector and application ports private. The included Caddy listener serves HTTP.
3. Use a staging identity to verify sign-in, upload, citation navigation, review persistence and deletion. Verify backup restoration before migrating a persistent database.
4. Retain the previous image digests and a database backup. On readiness or data integrity failure, stop new writes, revert application images and assess schema compatibility before restoring data.

## Phase files

- Deployment and CI — `docker-compose.yml`, `frontend/docker/Caddyfile`, `.github/workflows/verify.yml`, `verification/release_smoke.sh`, `frontend/tests/phase5/test_deployment_docker_parity.test.ts`
- Verification — `verification/local.py`, `verification/proxy.py`, `verification/pdf_flow.py`, `verification/providers.py`, `backend/tests/test_challenger_live_adversarial.py` (clearly invalid placeholder for a negative test)
- Study generation — `backend/app/services/study_service.py`, `backend/tests/test_study_tools.py`
- Presentation — `README.md`, [portfolio](portfolio.md) and this report

The source archive includes tracked files and uncommitted project files. It excludes Git history, installed dependencies, build output, private environment files and the separate historical logo ZIP. No commit, push or deployment was performed.
