# StudyLM remediation and verification

Branch `chore/full-qa-load-verification` based on `0e998fd`. Scope covers the five requested fixes. No commit or push. The original report below is historical, including its deployment warnings, command IDs and original file inventory.

## Follow-up engineering checks

This section supersedes the earlier status of OAuth, dispatch, evaluation, screenshots and CI below. Deployment is on hold. No commit or push was made.

| Check | Result |
|---|---|
| Backend suite B | Exit 0, 339 offline cases completed, 14 live cases deselected, 5 warnings. Simulated Google and SQLite fixtures included. The Qdrant shutdown warning remains. |
| F and TS | F exit 0 with 96 jsdom cases. Running TS while Next regenerated .next/types first exited 2. Standalone TS after shutdown exited 0. |
| D, Q and C | Each exited 0. PostgreSQL 16.2, ten trials admitting one of sixteen, and two storage checks including a simulated outage. |
| Browser and queue | STUDYLM_SCREENSHOTS=1 python -u verification/local.py --smoke --browser exited 0. Chromium signed in through Next and FastAPI, created a notebook, opened two PDF references using seeded history, and the API runner confirmed queued cleanup. All three job types staged and disappeared on rollback. The initial browser harness closed the page before reading its response and exited 1. It now reads the response before closing. |
| Retrieval | PYTHONPATH=backend python evaluation/run.py exited 0. The first prototype included tokenizer padding in the mean. The corrected benchmark disables padding. See [results](../evaluation/results.json) for the final scores. No generated answer claims. |
| Observability | Local in-memory OpenTelemetry reader verified bounded labels and histogram boundaries. Targeted telemetry rerun after the bucket adjustment exited 0. Compose config validation with the observability overlay exited 0. Prometheus ingestion, dashboard rendering and GitHub Actions have not run in hosted environments. |

The browser authorization-code callback now checks state and keeps the JWT out of URLs. Page renders use the authenticated dependency and no longer accept query-string tokens. Direct bearer-token logins still use the existing client storage. PostgreSQL route mutations stage queue jobs transactionally using the pinned Procrastinate SQL function. Use the same PostgreSQL database and schema for queue and application connections. SQLite retains its test connector. The load measurements below predate this follow-up and were not repeated for this revision.

## Per-Fix Verification Log

Run from the repository root with Python 3.12.14 and Node 24.22.3. The existing local environment was reused. For a fresh verification environment, run the following in Bash.

```bash
export HOME=/tmp UV_CACHE_DIR=/tmp/uv PYTHONPATH=backend
uv venv /tmp/qa
export PATH=/tmp/qa/bin:$PATH XDG_RUNTIME_DIR=/tmp/qa/run
mkdir -p -m700 "$XDG_RUNTIME_DIR"
uv pip install --python /tmp/qa/bin/python -r verification/requirements.txt
pnpm --dir frontend install --frozen-lockfile
```

| Order | Cause and files changed | Verification commands below and outcomes |
|---|---|---|
| 1 | Compose selected asyncpg instead of the installed psycopg. docker-compose.yml and .env.example use one URL-safe password for both consumers and Postgres. verification/compose_db.py renders both DSNs and uses their driver with a private PostgreSQL 16.2 socket. | D exit 0, including schema initialization and SELECT 1. Initial Docker build exit 1 on package certificate validation. See image checks below. |
| 2 | create_all omitted queue tables. backend/app/database.py serializes DDL with transaction locks and installs the bundled queue SQL on the direct queue DSN. backend/requirements.txt and backend/pyproject.toml pin Procrastinate 3.12.0. Compose worker waits for healthy API. verification/local.py removes manual queue setup. | S exit 0. Two simultaneous initializers, four queue tables, two credential migration runs, API restart initialization and actual queued deletion of the notebook and message. Existing installations still need version-specific queue upgrades. |
| 3 | Separate reads and increments lost updates. backend/app/routers/query.py uses a conditional upsert for first use, expiry and increment. verification/local.py repeats the contention test. | Q exit 0. Ten trials admitted exactly 1/16 each. First full B exit 1 with 336 green and one stale ORM object on window reset. Added RETURNING with populate_existing. R exit 0 and Q exit 0 again, 10/10 trials with final count 60. |
| 4 | FlashRank 0.2.10 needs the older tokenizer API. Moved pins into backend/requirements.txt and backend/pyproject.toml from verification/requirements.txt. | T exit 0. Real local ranker initialized, all four previously failing offline cases completed, 78 other cases deselected. External AI and storage remain simulated. |
| 5 | Storage previously cached before PUT and suppressed errors. backend/app/services/storage_service.py now caches only after success. backend/app/routers/sources.py maps storage failures to 503. verification/test_storage.py and verification/local.py check cleanup and error propagation. | C exit 0, two checks including an injected connection failure and retry. S also exercises the actual HTTP route and SDK against a closed loopback port. HTTP 503, no source row. No live R2 write. |

Additional deployment safeguards in docker-compose.yml use production authentication settings, the correct SECRET_KEY and QDRANT_URL variables, shared R2 settings and no API-only HTTP check in the worker. backend/.dockerignore excludes local .env files, caches and data. Set independent random SECRET_KEY and URL-safe POSTGRES_PASSWORD values in the environment. Existing volumes need their existing DB password. Keep real provider credentials outside source control.

```bash
# D. Generate disposable values for config checks only.
POSTGRES_PASSWORD=$(openssl rand -hex 24) SECRET_KEY=$(openssl rand -hex 32) docker compose config -q
python verification/compose_db.py
# S, Q, R
python verification/local.py --smoke
python verification/local.py --quota
python -m pytest backend/tests/test_grounding.py::test_hourly_chat_rate_limit_enforcement --tb=short -q
# T
UV_CACHE_DIR=/tmp/uv uv pip install --python /tmp/qa/bin/python -r backend/requirements.txt
python -c 'from app.services.rerank_service import RerankService; assert RerankService()._get_ranker() is not None'
python -m pytest backend/tests/e2e -k 'tc_t1_query_01 or tc_t3_pair_06 or tc_t4_e2e_01 or tc_t4_e2e_02' -o 'addopts=-ra' --tb=short -q
# C and B
python -m pytest -q verification/test_storage.py --tb=short
python -m pytest backend/tests -m 'not live' --tb=short --disable-warnings -o 'addopts=-ra --strict-markers' -q
# F and TS
pnpm --dir frontend test:all --maxWorkers=2 --minWorkers=1 --testTimeout=20000
pnpm --dir frontend exec tsc --noEmit --incremental false
# L
for i in 1 2 3; do python -u verification/local.py || exit 1; done
```

## Before vs. After

| Check | Before | After |
|---|---|---|
| Backend offline B | 333 green, 4 failures until local tokenizer pin | Exit 0, 337 green with project pins, 14 live deselected, 5 warnings. Includes mocks and SQLite. |
| Frontend F and TS | Three 5s timeouts under contention, 96 green with adjusted settings. TS exit 0. | F exit 0 with same two-worker, 20s configuration, 96 green in jsdom. TS exit 0. |
| Compose startup | Driver import failed. No automatic queue tables. | Rendered API/worker DSNs agree. Real PostgreSQL connection, schema creation and API startup verified locally. Image scope below. |
| Queue | Harness manually installed schema | Fresh DB provisions four tables, queues and removes notebook and message. S exit 0. |
| Q final-slot race | 15/16 and 13/16 admitted | 1/16 in each of ten final trials. 150 expected 429 exceptions and zero excess admissions. |
| Storage C and S | Failed PUT returned key and cached bytes | Injected failure produces error and no cache entry. HTTP outage returns 503 with no source persisted. Both exit 0. |
| L notebook read errors | 0/2,880 | Exit 0, 0/2,880 including 1,350 spike reads |
| Spike p95 by run | 2,496.47 ms under contention, 2,071.51 and 1,057.16 ms isolated | 712.75, 2,056.77 and 1,612.38 ms |
| Spike pool high-water mark | 10, 30, 30 out of 30 | 30, 13, 12 out of 30 |

Three sequential local runs used fresh PostgreSQL clusters with 960 authenticated requests each. Model calls were outside the measured path. A background package download shared the machine. The fastest spike reached the pool cap, the slowest used 13 connections and process CPU approached one core throughout the spikes. These short samples show variability, with no demonstrated speedup or evidence that a larger pool would reduce the tail.

| Run | Stage | Clients | n | p50 ms | p95 ms | p99 ms | RPS | Errors | Peak connections | CPU % | RSS Δ MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | baseline | 1 | 60 | 52.39 | 64.66 | 84.12 | 18.34 | 0 | 1 | 22.6 | 0.17 |
| 1 | ramp | 5 | 150 | 62.46 | 97.19 | 116.44 | 74.11 | 0 | 5 | 80.5 | 0.78 |
| 1 | ramp | 15 | 300 | 97.54 | 167.61 | 229.88 | 135.44 | 0 | 15 | 94.8 | 1.24 |
| 1 | spike | 45 | 450 | 324.47 | 712.75 | 802.75 | 119.0 | 0 | 30 | 98.6 | 6.23 |
| 2 | baseline | 1 | 60 | 52.04 | 69.03 | 130.97 | 18.21 | 0 | 1 | 25.5 | 0.16 |
| 2 | ramp | 5 | 150 | 55.37 | 83.61 | 90.07 | 83.55 | 0 | 5 | 65.2 | 0.8 |
| 2 | ramp | 15 | 300 | 143.1 | 358.67 | 565.22 | 70.28 | 0 | 14 | 96.7 | 1.31 |
| 2 | spike | 45 | 450 | 236.96 | 2056.77 | 2942.74 | 69.35 | 0 | 13 | 97.6 | 1.0 |
| 3 | baseline | 1 | 60 | 52.06 | 59.6 | 63.48 | 19.07 | 0 | 1 | 21.3 | 0.18 |
| 3 | ramp | 5 | 150 | 51.86 | 75.96 | 83.23 | 90.17 | 0 | 4 | 63.7 | 0.78 |
| 3 | ramp | 15 | 300 | 111.07 | 163.29 | 217.34 | 125.65 | 0 | 14 | 97.2 | 1.4 |
| 3 | spike | 45 | 450 | 182.48 | 1612.38 | 2821.86 | 77.8 | 0 | 12 | 97.7 | 1.07 |

## Image and Compose checks

- `docker compose build backend` with a disposable POSTGRES_PASSWORD exited 1 on PyPI TLS validation. A temporary Dockerfile with the workspace CA mounted only for pip also exited 1 on Docker network failure. Host `python -m pip download --no-cache-dir --only-binary=:all: --dest /tmp/qa-wheels -r backend/requirements.txt` exited 0. A temporary offline Dockerfile installed the wheels successfully but `docker build --build-context wheels=/tmp/qa-wheels -f /tmp/offline.Dockerfile -t studylm-qa:local backend` exited 102 during final assembly on the quota-limited VFS filesystem.
- Recovery used the same Python 3.12 slim runtime, curl, app source and a non-root user with the workspace UID. The temporary Dockerfile omitted pip installation and invoked Uvicorn via Python. `docker build -f /tmp/mounted.Dockerfile -t studylm-qa:mounted backend` exited 0. A temporary copy of verification/compose_smoke.sh mounted /tmp/qa/lib/python3.12/site-packages read-only as /opt/qa for API and worker, used the mounted tag, and invoked the same worker CLI via python -m procrastinate. No ports published. PostgreSQL, backend and worker only. First `bash /tmp/mounted.sh` exited 1 because Compose --wait rejected the disabled worker check, although API /health returned 200. Replaced it with a worker-specific queue table probe. This checks DB access, not job progress.
- Final Compose configuration validation and the mounted stack rerun both exited 0. All three services reported healthy, SQL read procrastinate_jobs, API health returned 200 and the worker imported psycopg. The disposable stack and volume were removed.
- To reproduce with a normal Docker host, run `docker build -t studylm-qa:local backend && bash verification/compose_smoke.sh` from the root with modern Compose supporting !override. The unmodified packaged image remains unverified. The verification script tears down only its unique disposable project.

## Deferred work and Phase 4 sizing

- Keep the current 10 persistent + 20 overflow connections per API process. Peak occupancy does not establish connection timeouts. The client and server share an event loop here, so separate them and capture checkout wait p95, transaction duration, blocked queries, CPU and PostgreSQL active sessions before changing pool timeouts.
- Start measurement with one API process and one worker group at concurrency four. Compose currently starts both an embedded and a separate worker. Count both until one is explicitly disabled. Budget the sum of per-process SQLAlchemy maxima, all Procrastinate pools and other clients below 80% of the actual DB connection cap. For example, with 100 connections, reserve 20 for operations. Two API replicas at 30 each would leave only 20 for all other pools. Use measured demand to size overflow and bound checkout waits within request deadlines.
- Outstanding review items outside the five fixes include OAuth tokens in redirect URLs, enqueue after DB commit, queue upgrades for existing deployments, and Qdrant client teardown warnings. Test the full proxy/browser flow, deployed Qdrant health, worker restarts, real R2 durability, positive grounded generation, mixed traffic and soak behavior before claiming production readiness. Google, Gemini, hosted Qdrant, YouTube, R2 and Neon are excluded from this verification.

## Portfolio priorities for an entry-level engineering résumé

1. **Demonstrate citation quality.** Publish a small licensed corpus and 50 labeled questions spanning PDFs, videos, unanswerable queries and conflicting sources. Compare dense-only retrieval with hybrid reranking using Recall@5, correct page/timestamp citations, unsupported answer rate and p95 latency. Commit the scoring script, failure examples and actual scores. Report sample sizes by category.
2. **Make the project easy to assess.** Add a 90-second screen recording linked at the top of the README. Show a question, a citation opening the exact highlighted passage, an unsupported question being declined and isolation between two accounts. Include one diagram, a disposable demo fixture and a one-command local setup. Clearly label simulated providers.
3. **Show engineering ownership.** Gate PRs on offline tests, TypeScript, clean PostgreSQL startup, quota contention and a Playwright smoke flow. Publish sanitized CI summaries. Add a short incident write-up explaining the lost update, the SQL fix, the stale ORM object and what the contention test proves.
4. **Measure real usage before claiming scale.** Invite a small student pilot with consent, record task completion and citation corrections without collecting source text, and compare user feedback against the evaluation set. Keep load numbers scoped to the endpoint actually measured.

Suggested résumé bullet after reviewing and adopting these changes

> Built a citation-grounded study assistant with FastAPI, PostgreSQL, Qdrant and Next.js. Fixed concurrent quota enforcement using a conditional SQL upsert, reducing admissions from 13–15 to exactly one for the final slot across ten 16-way PostgreSQL trials.


## Current files

- Deployment and dependencies — .env.example, docker-compose.yml, backend/.dockerignore, backend/requirements.txt, backend/pyproject.toml
- Application — backend/app/database.py, backend/app/routers/query.py, backend/app/routers/sources.py, backend/app/services/storage_service.py
- Verification — verification/compose_db.py, verification/compose_smoke.sh, verification/local.py, verification/requirements.txt, verification/test_storage.py
- Report — docs/full-qa-load-report.md

---

# Historical baseline before these fixes

# StudyLM verification and advancement plan

Revision `0e998fd` from main. Clean before `git checkout -b chore/full-qa-load-verification`. No production edits, commits or pushes. **Hold deployment** until startup, auth configuration and durable storage are verified.

## System map and risk register

| Boundary | Contract and lifecycle | Key risks |
|---|---|---|
| Next 15, React 19, Zustand, Zod | App page restores session and last notebook, loads sources/history, uploads, polls, streams chat and opens citation inspector. Caddy strips /api, proxies FastAPI, forwards Range and SSE. API registers plain and /api paths plus auth aliases. | localStorage session exposure, proxy buffering, stale source selection, API alias drift |
| Identity | Google redirect/callback or ID token establishes user. Authenticated set-credentials stores PBKDF2 hash. POST /auth/login takes identifier and password, returns access_token. Bearer JWT plus active DB user protects /auth/me and data. Account deletion deactivates and schedules cleanup. | 401 invalid/expired, 403 inactive, callback URLs contain tokens, unsafe development defaults |
| Relational core | Async SQLModel with psycopg, PostgreSQL in Compose or external Neon. User links last notebook. POST /notebooks takes title, returns 201 with ID and owner. List, detail, PATCH, DELETE, /messages with role, content, citations and injected IDs. UserRateLimit and SearchHistory store quota and retrieval history. | Foreign notebook returns 404. Deleting rows disappear before physical cleanup. Concurrent quota updates race. Startup create_all plus manual credentials DDL, no versioned migration chain found. |
| Source acquisition | Scoped multipart file or YouTube URL tied to notebook. Check size, type, ownership and quota. Store object under user/notebook/source, persist processing row, enqueue ingestion. Poll source, request byte ranges (206/416), rendered pages or signed URL. | Oversize/invalid input, duplicate work, missing transcript, noneducational rejection, storage or enqueue failure. Local file and page caches and embedded Qdrant are process or disk local. No Redis service. |
| Background execution | Procrastinate uses direct PostgreSQL. API lifespan runs a supervised worker outside tests, Compose adds a CLI worker. Sources, cleanup and default queues. Parse PDF spans or timed transcripts, moderate, chunk, embed, upsert, switch active run. Source/notebook cleanup, minute stalled recovery and hourly orphan/vector sweeps. | Duplicate consumers increase resource demand. Stale jobs, reindex races, partial R2/vector purge. Worker needs queue schema and shared durable objects. |
| Answers | POST /notebooks/{id}/query with query and optional source_ids. Quota before ownership and blank checks (429/404/400). Intent, history rewrite, Gemini embeddings, tenant/notebook/active-run Qdrant retrieval, fallback, BM25 + FlashRank, generation, citation resolution. Chitchat bypasses retrieval. Summary selects full context or hierarchical outline. | Empty/weak evidence yields refusal. Remote failures can trigger scroll, local vector or source-text fallback. Verify degraded answers separately. |
| Wire format | JSON answer, citations, refusal. /query/stream emits SSE content, refusal or error and done with counts. Chunk payload includes user, notebook, source, run, model, text, sentences and page or timestamps. Validate markers against retrieved spans for PDF boxes and video seeks. | Truncation, fabricated markers, stale run references, raw exception details in SSE |

Sources include backend/app/main.py:35–111, database.py:80–167, models.py:36–588, routers, services and tasks, frontend/src, both Dockerfiles, frontend/docker/Caddyfile, .env.example and docker-compose.yml. Root npm manifest is Neon tooling. Backend image uses Python 3.12 and frontend uses Node 22 standalone. No tracked GitHub workflow found.

## Reproduction ledger

Bash from repository root. Linux, two CPU quota, Python 3.12.14, Node 24.22.3, pnpm 11.25.0, FastAPI 0.170.3, SQLModel 0.0.57, Procrastinate 3.12.0, qdrant-client 1.21.0. No private .env supplied. No live Google, Gemini, Neon, hosted Qdrant, YouTube or R2 verification. No deployed browser, Caddy or complete Compose run. Never run cleanup probes on shared data.

Fresh reproduction of the adjusted environment uses the verification requirements file. The actual staged install used these commands.

```bash
export UV_CACHE_DIR=/tmp/uv
uv venv /tmp/qa
uv pip install --python /tmp/qa/bin/python -r backend/requirements.txt psutil
uv pip install --python /tmp/qa/bin/python pgserver
mkdir -m700 /tmp/qa/run
uv pip install --python /tmp/qa/bin/python platformdirs==4.3.8
HOME=/tmp pnpm --dir frontend install --frozen-lockfile
docker compose config -q
docker pull postgres:16-alpine
```

Each above exited 0. The pulled image was unused. pgserver provided a private Unix socket and disposable PostgreSQL 16.2 data directory. Initial plain `uv venv /tmp/qa` exited 2 and `pnpm --dir frontend install --frozen-lockfile` exited 254 due to read-only home paths. Initial `PYTHONPATH=backend /tmp/qa/bin/python -u verification/local.py` and retry with XDG_RUNTIME_DIR as below exited 1 on platformdirs 4.16 runtime directory validation at verification/local.py:12. The temporary pin fixed startup. These P3 setup failures affect tooling only.

```bash
# D
PYTHONPATH=backend DATABASE_URL=postgresql+asyncpg://localhost/qa /tmp/qa/bin/python -c 'import app.database'
# B, run before and after T
HOME=/tmp PYTHONPATH=backend /tmp/qa/bin/python -m pytest backend/tests -m 'not live' --tb=short --disable-warnings -o 'addopts=-ra --strict-markers' -q
# T
UV_CACHE_DIR=/tmp/uv uv pip install --python /tmp/qa/bin/python tokenizers==0.21.4
# F1, F2, F3
HOME=/tmp pnpm --dir frontend test:all --maxWorkers=3 --minWorkers=1
HOME=/tmp pnpm --dir frontend test:all --maxWorkers=2 --minWorkers=1 --testTimeout=20000
HOME=/tmp pnpm --dir frontend exec tsc --noEmit --incremental false
# L, Q, S, C
XDG_RUNTIME_DIR=/tmp/qa/run PYTHONPATH=backend /tmp/qa/bin/python -u verification/local.py
XDG_RUNTIME_DIR=/tmp/qa/run PYTHONPATH=backend /tmp/qa/bin/python -u verification/local.py --quota
XDG_RUNTIME_DIR=/tmp/qa/run PYTHONPATH=backend /tmp/qa/bin/python -u verification/local.py --smoke
PYTHONPATH=backend /tmp/qa/bin/python -m pytest -q verification/test_storage.py --tb=short
```

| ID | Exit and observations |
|---|---|
| D | 1, asyncpg unavailable. Compose syntax validation alone misses this. |
| B | 1 initially, pytest counted 333 green, 4 failed, 14 deselected, 11 warnings. After T (exit 0) pytest exited 0 with 337 green, 14 deselected, 5 warnings. No runtime skips reported. These are test cases, including four E2E tiers, using SQLite, fake identity/storage, in-memory queue/Qdrant and simulated AI. No live signoff. Separate non-discovered challenger_live_probes.py and probe_m3_r2.py excluded. |
| F1/F2/F3 | 1 with 3 timeouts and 93 other cases, then 0 with all 96 cases in 23 files completing and no skips. jsdom and mocked API, including phase 5. TypeScript exited 0. |
| L | 0 under contention and 0 isolated. Real Uvicorn over loopback, no dependency overrides. Fresh schema, remove just credentials columns to simulate old user table, replay migration twice, initialize queue separately, flush and roll back two users, seed two credentials, login twice, profile, unauthenticated 401, create, foreign read/write 404, rename, append/read message, list load, delete, verify worker physically removed notebook and message. No child sources. |
| Q | 1. Direct production limiter with independent PostgreSQL sessions after 59 sequential admissions. 15 of 16 admitted for one remaining slot. Final count 60. |
| S | 0. Same user lifecycle with empty notebook refusal in JSON and SSE refusal then done. Qdrant version probe warned twice on deliberately unavailable loopback endpoint. No model or retrieval success inferred. |
| C | 0, two cases. Real disk purge separated users and runs. Injected R2 connection failure returned a key and served local bytes without a remote read. This characterizes an outage and does not verify R2. |

## Load and stress

No k6, Locust or Vegeta installed. L uses closed-loop HTTPX, one authenticated owner, one notebook, one message. Every GET /notebooks must return HTTP 200 and exactly that notebook ID. Nearest-rank milliseconds include JSON checks. Primary isolated run after T, 960 requests, zero errors.

| Stage | Clients × rounds | p50 | p95 | p99 | RPS | Errors | Peak checked out / 30 | CPU % | RSS Δ MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 1 × 60 | 51.93 | 63.11 | 150.13 | 18.29 | 0% | 1 | 27.4 | +0.18 |
| Ramp | 5 × 30 | 60.37 | 94.03 | 235.48 | 72.16 | 0% | 4 | 77.9 | +0.74 |
| Ramp | 15 × 20 | 125.26 | 278.71 | 413.40 | 98.57 | 0% | 14 | 96.3 | +1.36 |
| Spike | 45 × 10 | 278.87 | 2071.51 | 3839.58 | 63.33 | 0% | 30 | 97.1 | +2.45 |

SQLAlchemy checkout event peak includes 10 base and 20 overflow slots. No duration-at-cap or wait-time measurement. CPU is process average per stage (100% = one core). RSS grew 4.73 MiB cumulatively. API, client and embedded worker share a process and event loop. PostgreSQL runs separately. During concurrent suites before T a further 960 reads had zero errors but spike p95 was 2496.47 ms at 56.05 RPS and 10 peak slots. Saturation alone cannot explain tail latency. Short samples, no steady-state soak, small data and no model inference. Do not extrapolate production capacity, leak rate or RAG latency.

## Triage

References below use backend/app unless prefixed otherwise. Ledger IDs are exact reproductions. Static findings are identified separately.

| Priority | Reproduce and cause | Impact and smallest proposed fix |
|---|---|---|
| P0 blocker | D, docker-compose.yml:39,58 and backend/requirements.txt:17, database.py:80–99. Explicit asyncpg URL bypasses psycopg conversion. | API and worker imports blocked. Use psycopg DSNs for both, rebuild and check clean startup. |
| P0 blocker | L, verification/local.py:27–36 confirms no procrastinate_jobs after database.py:157–167. main.py:39–55 starts worker without installing queue schema. | Fresh DB cannot provide durable jobs without preparation. Apply Procrastinate schema once in migration stage, then check readiness. L explicitly performs this prerequisite. |
| P1 high | Q, routers/query.py:195–243,410,627. Read then increment then commit races across sessions. | Quota overspend. Use a conditional atomic PostgreSQL upsert with window reset and RETURNING. Require exactly one admission in Q. |
| P1 high | B before T. backend/tests/e2e/test_tier1_feature_coverage.py:883, test_tier3_pairwise_combinations.py:487, test_tier4_real_world_scenarios.py:141,271 all received refusal=true. services/rerank_service.py:134–142 catches FlashRank 0.2.10 initialization error at Ranker.py:123. tokenizers 1.0.1 lacks enable_truncation. | Grounded answer, reindex continuity, study session and tenant scenario stop at refusal. No evidence of tenant leakage. Pin tested tokenizer 0.21.4 and lock transitive dependencies. T also changed huggingface-hub from 2.8.0 to 0.36.2. Add a ranker startup check. |
| P1 high | C simulated outage, services/storage_service.py:323–343. Remote errors only propagate in testing. Compose volumes at lines 11,25,85 exclude API/worker storage. | Acknowledged upload may exist on one ephemeral disk only. Require durable PUT before acceptance or persist a pending retry with durable staging. |
| P1 high | Static review via `git grep -nE 'ENVIRONMENT|JWT_SECRET|QDRANT_HOST' -- docker-compose.yml backend/app/config.py`. Compose:39–42,58–61 vs config.py:36,47,102 and services/auth_service.py:38–41,131–137. | Compose supplies different variable names and leaves development auth enabled by default. Require production mode, SECRET_KEY from secret manager, QDRANT_URL and explicit provider configuration. Reject placeholder settings on boot. |
| P1 high | Static, `git grep -n redirect_target backend/app/routers/auth.py`, auth.py:227–239, frontend/src/stores/authStore.ts:48–65. | JWT and profile in redirect URL can persist in history/logs. Use one-time exchange and secure HttpOnly cookie with CSRF protection. |
| P1 high | B includes injected enqueue failures. routers/notebooks.py:269–282 and sources.py:300–323 commit before defer and catch errors. | Processing/deleting may stall. Persist job intent transactionally, retry with deduplication and alert on oldest pending work. |
| P2 medium | L, database.py:90–96, routers/notebooks.py:126–143. Spike reaches pool limit and near one core. Unpaged ordered list. Exact bottleneck unresolved. | Long tails even on small data. Separate driver, trace pool waits and SQL before resizing. |
| P2 medium | F1, frontend/tests/phase4/test_multimodal_tab_switcher.test.tsx:32 and phase5/test_e2e_entertainment_video_rejection.test.tsx:40, test_e2e_student_complete_rag_journey.test.tsx:38 exceeded default 5s. | Flaky UI gate under contention. F2 recovers with two changes, individual contribution unknown. Isolate CPU, use deterministic waits. |
| P3 low | B exits with ignored QdrantClient destructor ImportError during interpreter shutdown. Inspect backend/tests/conftest.py:484 and services/qdrant_service.py:27–42. Exact owner unconfirmed. | Teardown noise. Explicitly close clients in fixture and lifespan finalizers. Also track runtime setup failures above. |

## Repeatability check

`UV_CACHE_DIR=/tmp/uv uv pip install --python /tmp/qa/bin/python -r verification/requirements.txt` found the adjusted environment satisfied (0). Final L completed again (0), including cleanup. Final Q failed again (1), admitting 13/16 with one slot left and storing 60. These are independent disposable databases. The limiter race is reproducible, though scheduling changes the count.

| L repeat clients | n | p50 ms | p95 ms | p99 ms | RPS | Errors | Pool peak | CPU % | RSS Δ MiB |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 60 | 51.88 | 56.43 | 61.37 | 19.33 | 0% | 1 | 20.3 | +0.17 |
| 5 | 150 | 61.63 | 102.20 | 137.53 | 70.28 | 0% | 5 | 81.5 | +0.80 |
| 15 | 300 | 115.67 | 251.93 | 317.11 | 104.75 | 0% | 15 | 93.9 | +1.15 |
| 45 | 450 | 180.62 | 1057.16 | 1798.49 | 125.58 | 0% | 30 | 95.7 | +3.61 |

Across three L runs 2,880/2,880 notebook reads returned expected content. Both isolated spikes filled the pool but only the first lost throughput relative to 15 clients. Prioritize tail latency and repeatability over peak RPS.

## Roadmap for approval

1. **Reliability and security, release gate.** Fix both P0 items and configuration first. Add versioned SQL migrations and readiness checks for tables, queue and vector schema. Verify production denies test identities, rotate any deployed default secrets, separate migration/API/worker privileges and enforce owner checks on every read and mutation. Fix Q, require durable uploads and transactional job dispatch keyed by source and run. Bound provider deadlines, retry transient failures with jitter and honor Retry-After. Choose one worker deployment mode, drain jobs on shutdown and test restart during ingestion. Require no stranded records or duplicate active runs.
2. **Testing and CI/CD, next PR gates.** Lock Python dependencies and model artifact checksum. Run offline pytest, TypeScript and Vitest with deterministic fixtures. Add fresh and upgrade PostgreSQL jobs, real Qdrant plus S3 emulator and separate worker. Drive Playwright through Caddy with isolated identity, upload, polling, cited question, PDF highlight, video seek, refusal, SSE disconnect, cross-user denial and cleanup. Keep live provider tests opt-in on disposable tenants. Emit structured request/job/run IDs without prompts or credentials, traces for checkout, retrieval, generation and first SSE byte, metrics for queue age, refusal, retry and orphan rates.
3. **Performance and scale, after instrumentation.** Separate load generator and API. Run five warm repeats plus 30-minute soak with mixed reads, uploads, worker contention and streaming. Proposed gates after calibration on stable runners are zero content/ownership errors, under 0.5% transport errors, median p95 regression at most 20% and RPS loss at most 10%. Measure pool wait and memory after drain. Budget pools across replicas and direct workers. Check EXPLAIN for notebook owner/created time and message notebook/time indexes, paginate, measure query counts for N+1 and batch source lookups if confirmed. Bound page cache size and TTL by run, isolate blocking vector and PDF work, propagate stream cancellation and enforce backpressure.
4. **Product, AI and DX, next iteration.** Version prompts and build labeled PDF/video sets with unanswerable, reindexed and cross-tenant cases. Measure recall@k, citation precision, box/time alignment, refusal accuracy, cost and time to first citation by fallback mode. Validate generated schemas and SSE events against Pydantic/Zod fixtures. Show degraded retrieval and retryable ingestion states. Document one clean Compose bootstrap with separate offline and live profiles, safe example settings and rollback steps.

## Workspace changes

New files only: docs/full-qa-load-report.md, verification/local.py, verification/requirements.txt and verification/test_storage.py. No tracked file changed. Generated dependencies, caches and temporary logs are outside the source change set. No production changes implemented.
