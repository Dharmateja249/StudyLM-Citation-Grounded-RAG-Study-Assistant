# Phase 7 · Performance and release verification

## Decision

Keep the pool at 10 persistent connections plus 20 overflow connections per process. The change that removed avoidable demand was closing the read session once query history and source rows were materialized. Both query routes now run synchronous vector retrieval in a thread. This leaves the event loop available while Qdrant responds. Study generation already commits its quota transaction before invoking the provider.

The test paused six JSON and six SSE queries concurrently before embedding. Before the change, 12 PostgreSQL connections stayed checked out. After the change, zero stayed checked out and all 12 responses completed. The test uses a local deterministic embedding fixture with a synchronization barrier. It permits up to two background connections. This result does not measure live model throughput.

## Notebook read profile

From the repository root with the verification environment activated and PYTHONPATH=backend, run `python -u verification/local.py --stress`. Exit 0. Each of three consecutive trials exercised GET /notebooks with one authenticated account and one notebook against disposable PostgreSQL 16.2. The harness validated the owner’s exact notebook list. It made 2,880 requests with zero errors. No hosted services received stress traffic.

| Trial | Clients | Reads | p50 ms | p95 ms | p99 ms | RPS | Errors | Peak pool | CPU % | RSS Δ MiB | ASGI p95 ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 60 | 51.81 | 61.48 | 86.34 | 19.02 | 0 | 1 | 20.6 | 0.16 | 14.87 |
| 1 | 5 | 150 | 52.66 | 64.93 | 163.47 | 86.23 | 0 | 5 | 62.1 | 0.73 | 19.68 |
| 1 | 15 | 300 | 87.3 | 139.58 | 179.26 | 150.38 | 0 | 15 | 92.7 | 1.28 | 72.04 |
| 1 | 45 | 450 | 364.16 | 662.64 | 1016.45 | 106.23 | 0 | 30 | 97.3 | 5.96 | 435.08 |
| 2 | 1 | 60 | 51.48 | 58.41 | 191.94 | 18.66 | 0 | 1 | 24.3 | 0.02 | 12.84 |
| 2 | 5 | 150 | 54.4 | 84.81 | 207.16 | 80.86 | 0 | 5 | 70.6 | 0.0 | 34.88 |
| 2 | 15 | 300 | 118.67 | 318.5 | 405.63 | 94.6 | 0 | 13 | 93.3 | 0.02 | 232.04 |
| 2 | 45 | 450 | 416.43 | 882.76 | 1477.84 | 94.09 | 0 | 30 | 95.3 | 0.1 | 424.04 |
| 3 | 1 | 60 | 51.9 | 59.49 | 112.01 | 18.66 | 0 | 1 | 23.3 | 0.0 | 14.69 |
| 3 | 5 | 150 | 52.82 | 75.89 | 95.3 | 88.16 | 0 | 4 | 71.7 | 0.0 | 32.93 |
| 3 | 15 | 300 | 76.34 | 141.69 | 219.45 | 173.2 | 0 | 11 | 90.6 | 0.02 | 56.93 |
| 3 | 45 | 450 | 124.27 | 933.5 | 1498.23 | 124.49 | 0 | 10 | 93.5 | 0.03 | 86.38 |

HTTPX and Uvicorn share a process and event loop with the queue worker on a two-CPU allocation. CPU and RSS cover that combined process, excluding PostgreSQL. RSS is an end-minus-start measurement. ASGI time starts after dispatch and excludes client scheduling and connection delays. The two p95 values are separate distributions. The initial single-trial baseline, before instrumentation, returned 0 errors in 960 reads, with spike p95 1,365.57 ms and 12 peak checkouts. Notebook reads do not use the modified AI query path. Do not attribute timing differences to that change.

Peak checkouts reached 30/30 twice. Saturation duration was not measured. Reproduce on a separate load host with independent client pools before sizing replicas. Budget up to 30 application connections per process plus separate worker, queue, migration and administrative headroom within database limits. Do not raise the cap solely on these numbers.

## Verification log

All successful commands below exited 0. Run from the repository root.

- `python -m pytest backend/tests -m 'not live' -o 'addopts=-ra --strict-markers' -q --tb=short --disable-warnings` ran 376 offline tests with 14 live tests deselected.
- `python -m pytest verification/test_storage.py verification/test_vector_write.py -q --disable-warnings` ran four fixture-based tests.
- `frontend/node_modules/.bin/vitest run --root frontend --maxWorkers=2 --minWorkers=1 --testTimeout=40000` ran 369 tests in 44 files. The test:all command now includes the whole configured suite.
- `python -u verification/local.py --smoke --isolation` checked invalid authentication, cross-origin cookie rejection, second-user notebook and message access, updates, queries, streams and deletion. Unreachable storage was deliberate and expected to return 503.
- `python -u verification/local.py --quota` admitted exactly one of 16 contenders in each of ten final-slot trials. All ended at 60.
- `python -u verification/local.py --pdfs` initially exited 1 on the new pool assertion. After the fix, `python -u verification/local.py --pdfs --browser` exited 0. Chromium used the development server. It exercised login, notebook navigation, upload and worker readiness. Nine PDF fixtures exercised real PostgreSQL, local Qdrant, simulated S3, deterministic embeddings, review persistence and deletion.
- `python verification/otlp.py` checked instrument export over loopback. `uv pip check --python /tmp/qa/bin/python` found 121 compatible installed packages.

## Production packaging

- The first direct invocation of Next from the repository root exited 1. Tailwind and ESLint did not find their frontend configuration and TypeScript could not resolve jest-dom. Running the package build in its project context with `STANDALONE=true BACKEND_URL=http://backend:8000 npm --prefix frontend run build` exited 0. `frontend/node_modules/.bin/tsc --project frontend/tsconfig.json --noEmit --incremental false` exited 0.
- Next rewrites are compiled at build time. Compose now passes BACKEND_URL as a build argument instead of setting a different public variable at runtime. `python verification/standalone.py` exited 0. The generated server returned HTML on loopback and the route manifest pointed to backend:8000. This does not test container networking or Caddy. Frontend Docker context exclusions now cover env files, keys and ZIPs.
- Bare Compose validation correctly rejected missing credentials. `docker compose --env-file /dev/null config -q` with generated ephemeral credentials passed. `python verification/compose_db.py` exited 0, including rendered driver and frontend argument checks and a psycopg connection to disposable PostgreSQL.
- `docker build --check backend` and `docker build --check frontend` each exited 0. `docker build -t studylm-qa:phase7 backend` exited 102. The VFS builder exhausted overlay storage while preparing the dependency layer. Neither full image nor the container smoke test was verified. Build on a runner with more storage before release. No existing images or volumes were pruned. The updated CI workflow has not run remotely.

## Changed files

- API and verification include backend/app/routers/query.py, verification/local.py, verification/pdf_flow.py, verification/pool_check.py, verification/compose_db.py, verification/standalone.py and verification/faithfulness.py.
- Build and documentation include docker-compose.yml, frontend/Dockerfile, frontend/.dockerignore, frontend/package.json, .github/workflows/verify.yml, README.md and this report.

## Live provider checks and cleanup

Two runs of `python -u verification/local.py --providers` used credentials injected in memory, local disposable PostgreSQL, Gemini, hosted Qdrant and Supabase object storage. The first exited 1 on quote support for a four-citation answer. The original cause cannot be distinguished from that run's boolean alone. After adding count-only diagnostics, a fresh five-citation answer passed the same check (exit 0). The judge accepted a positive control and rejected a fabricated fee. The marker check rejected a mismatched citation. This is one pass in two attempts, with different generated answers. Treat faithfulness as an open release risk. Both runs verified remote object and vector cleanup. The hosted application database was excluded.

The temporary pnpm cache was restored. The regenerable Next build cache moved to temporary RAM. The standalone output was rechecked. Only the unshared Docker COPY cache entry from this failed build was pruned to recover disk space.
