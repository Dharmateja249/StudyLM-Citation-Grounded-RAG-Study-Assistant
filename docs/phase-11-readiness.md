# Phase 11 · Production readiness

**Release decision — hold deployment.** The Docker daemon exhausted the workspace filesystem during both standard builds. Compose configuration and both Dockerfile checks succeeded independently. These checks cannot establish container startup, health checks or service networking.

## Answer verification

The long-form JSON and SSE routes now check selected monetary amounts, percentages and years from 1900 through 2099 against the next resolved citation. The streaming guard withholds a pending figure across event boundaries, remembers repeated markers, and stops on missing support. Previously emitted text may still be visible. The checks compare literal values, so equivalent formats can be declined and a matching number can still describe the wrong fact. Unquantified prose, causal claims and full semantic entailment remain outside this guard.

- `python -m pytest backend/tests/test_phase6.py -q -o addopts=''` returned 0, 23 checks.
- `python -u verification/local.py --pdfs` returned 0. Disposable PostgreSQL, local Qdrant, emulated object storage and simulated model responses. The new case injected an invented price after a genuine source marker. JSON refused and the SSE response withheld the price. Cleanup completed.
- No live generation or hosted infrastructure test in this phase. See [Phase 10](phase-10-reliability.md) for the earlier live results.

## Backend and dependency checks

The one-shot offline queue drainer now disables notifications. Enqueuing after a completed drain previously invoked a listener whose event loop had closed. Production worker notification settings are unchanged. Updated PyMuPDF imports and raw regex docstrings removed import and compile warnings.

- `python -m pytest backend/tests/e2e -m 'not live' -W error::RuntimeWarning -W error::FutureWarning -q -o addopts=''` returned 0, 82 tests.
- `python -m pytest backend/tests/test_auth.py backend/tests/test_adversarial_m1.py -q --tb=short -o addopts=''` returned 0, 28 tests.
- `python -m pytest backend/tests -m 'not live' --tb=short -o addopts='' -q` returned 0, 400 passed, 14 deselected, zero reported warnings. Earlier run had 399 passes and two docstring warnings before the last cleanup and startup test.
- `python -u verification/local.py --quota` returned 0. One of 16 competing requests took the last slot in each of ten trials. The stored count ended at 60 each time.

The API checks the signing key and debug flag before initializing the database in production. PyJWT replaces python-jose, with the configured algorithm allowlist preserved. The initial pip-audit of the shared 121-package QA environment flagged python-jose, ecdsa and Pillow, including a duplicate ecdsa advisory. The updated dependency graph reachable from backend/requirements.txt contained 107 installed packages, including PyJWT 2.15.1. A pip-audit scan of those exact versions returned 0 with no known advisories. Pillow remains in the verification environment via the PDF fixture tools. The audit reported no fixed release. Old packages in the shared environment were not uninstalled.

To reproduce in a clean virtual environment, install only backend/requirements.txt, export installed versions with `uv pip list --format freeze`, then use `pip-audit --no-deps --disable-pip -r <frozen-file>`. The backend requirements allow version ranges. Resolutions may change. No tracked private-key files or local environment files were identified by the filename check. This is a dependency and configuration review, not a penetration test or certification.

## Frontend

The production pnpm audit initially reported 49 advisories, including five critical. Upgraded Next.js within 15.x, Zod and affected transitive dependencies. A subsequent development-inclusive audit reported 30 advisories. Updated Vitest, Vite, jsdom and supporting dependencies. The final full audit returned 0 with no known advisories. Retain the workspace YAML in the Docker dependency layer so the frozen install uses the same overrides.

A scratch run lacked the sibling backend Dockerfile and root Compose file, causing two parity failures. Vitest 4 also revealed non-constructible arrow functions in two YouTube player mocks. These were changed to regular functions. The real player integration is unchanged. jsdom cannot verify canvas rendering.

## Build limits

- `docker build -t studylm-backend:p11 backend` and `docker build -t studylm-frontend:p11 frontend` each exited 102. The rootless VFS store filled the 7.9 GiB root volume. The frontend attempt stopped before reading the Dockerfile. Both failures preceded the final dependency updates.
- `docker buildx build --check backend`, `docker buildx build --check frontend` and `docker compose config -q` with disposable secret values returned 0. Full image verification requires more space on the Docker daemon volume. Earlier compact archives predate these changes.
- Generated Next output and previous dependencies were retained on the larger scratch disk to keep the workspace usable. No deployment, commit or push.

## Load testing

Each run of `python -u verification/local.py --stress` uses authenticated loopback notebook reads and validates the returned notebook ID. The client and API share a process. The first run returned 0 with all 2,880 reads valid. Its spike p95 ranged from 1,197 to 2,502 ms. Other QA tasks overlapped part of the run. No pool sizes were changed.


The repeat ran after competing QA jobs finished. Both runs exited 0, with 5,760 validated reads and zero errors across six trials. The repeat peaked at 165.89 requests/s. Spike p95 varied from 496 to 1,577 ms. The fastest spike occupied all 30 connections while the slowest used 11. This evidence does not justify increasing pool size. Profile client scheduling and pool wait separately with a driver on another host before setting a production latency objective.

| Run | Trial | Stage | Clients | Reads | p50 ms | p95 ms | p99 ms | RPS | Errors | Peak connections | Process CPU % | RSS change MiB | ASGI p95 ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Initial | 1 | baseline | 1 | 60 | 51.31 | 60.23 | 144.31 | 18.76 | 0 | 1 | 23.4 | 0.17 | 12.91 |
| Initial | 1 | ramp | 5 | 150 | 57.9 | 88.04 | 345.25 | 71.64 | 0 | 5 | 81.2 | 0.81 | 39.22 |
| Initial | 1 | ramp | 15 | 300 | 128.18 | 479.82 | 648.07 | 78.8 | 0 | 14 | 95.1 | 1.38 | 402.77 |
| Initial | 1 | spike | 45 | 450 | 170.98 | 1601.51 | 2322.32 | 87.96 | 0 | 12 | 97.1 | 1.22 | 177.15 |
| Initial | 2 | baseline | 1 | 60 | 51.72 | 68.05 | 314.94 | 17.24 | 0 | 1 | 30.4 | 0.01 | 14.8 |
| Initial | 2 | ramp | 5 | 150 | 68.26 | 129.38 | 332.97 | 60.62 | 0 | 5 | 84.9 | 0.0 | 72.45 |
| Initial | 2 | ramp | 15 | 300 | 127.27 | 262.16 | 378.64 | 95.44 | 0 | 13 | 91.9 | 0.05 | 122.48 |
| Initial | 2 | spike | 45 | 450 | 152.3 | 1197.27 | 2193.25 | 95.43 | 0 | 12 | 92.0 | 0.11 | 102.66 |
| Initial | 3 | baseline | 1 | 60 | 51.89 | 56.77 | 92.19 | 19.02 | 0 | 1 | 20.3 | 0.0 | 12.63 |
| Initial | 3 | ramp | 5 | 150 | 62.13 | 88.26 | 106.48 | 74.7 | 0 | 4 | 78.2 | 0.0 | 44.68 |
| Initial | 3 | ramp | 15 | 300 | 125.81 | 254.72 | 335.39 | 98.46 | 0 | 13 | 90.2 | 0.35 | 115.23 |
| Initial | 3 | spike | 45 | 450 | 216.89 | 2501.71 | 4789.12 | 60.33 | 0 | 12 | 77.2 | 0.75 | 260.87 |
| Repeat | 1 | baseline | 1 | 60 | 48.23 | 55.46 | 409.9 | 17.89 | 0 | 1 | 25.0 | 0.17 | 11.82 |
| Repeat | 1 | ramp | 5 | 150 | 56.07 | 86.33 | 415.98 | 69.65 | 0 | 5 | 70.6 | 0.75 | 48.92 |
| Repeat | 1 | ramp | 15 | 300 | 139.49 | 684.41 | 969.93 | 62.95 | 0 | 15 | 95.7 | 1.26 | 183.79 |
| Repeat | 1 | spike | 45 | 450 | 140.6 | 1577.32 | 2569.92 | 88.12 | 0 | 11 | 95.2 | 0.82 | 261.08 |
| Repeat | 2 | baseline | 1 | 60 | 48.25 | 101.12 | 211.24 | 17.7 | 0 | 1 | 27.7 | 0.02 | 9.56 |
| Repeat | 2 | ramp | 5 | 150 | 55.67 | 68.3 | 114.59 | 85.21 | 0 | 5 | 56.2 | 0.0 | 26.06 |
| Repeat | 2 | ramp | 15 | 300 | 75.07 | 239.61 | 530.26 | 154.35 | 0 | 13 | 91.6 | 0.07 | 66.74 |
| Repeat | 2 | spike | 45 | 450 | 277.39 | 495.7 | 520.55 | 147.18 | 0 | 30 | 96.2 | 4.77 | 377.18 |
| Repeat | 3 | baseline | 1 | 60 | 51.64 | 56.03 | 75.62 | 19.88 | 0 | 1 | 18.9 | 0.0 | 13.93 |
| Repeat | 3 | ramp | 5 | 150 | 50.13 | 69.44 | 74.06 | 92.42 | 0 | 4 | 59.1 | 0.0 | 25.99 |
| Repeat | 3 | ramp | 15 | 300 | 73.97 | 173.58 | 250.87 | 165.89 | 0 | 9 | 89.0 | 0.0 | 52.86 |
| Repeat | 3 | spike | 45 | 450 | 138.58 | 1198.08 | 2219.48 | 108.28 | 0 | 10 | 94.1 | 0.02 | 108.59 |

## Reproduction notes

- `pnpm --dir frontend install --offline --frozen-lockfile` returned 0 using a populated store. First-time installations need online access. The final `pnpm --dir frontend audit --json` and root `npm audit --package-lock-only --json` each returned 0. Development tooling now uses Vitest 4 and its supported worker flags.
- The two intermediate frontend trials reported 368/370 and 365/370 respectively. The second trial accounted for four failed YouTube assertions in the multimodal suite and one player test. The assertion logic was retained. The mocks are now constructible under Vitest 4.
- `pnpm --dir frontend exec tsc --noEmit --incremental false` returned 0 on the final dependency set in the scratch copy.

## Changed files

- Backend configuration and authentication in `backend/app/config.py`, `backend/app/main.py`, `backend/app/services/auth_service.py`, `backend/pyproject.toml`, `backend/requirements.txt` and `.env.example`.
- Answer and PDF code in `backend/app/services/answer_service.py`, `backend/app/routers/query.py`, `backend/app/services/pdf_service.py` and `backend/app/routers/sources.py`.
- Under `backend/tests/` the files are `conftest.py`, `e2e/conftest.py`, `probe_m3_r2.py`, `test_auth.py`, `test_adversarial_m1.py`, `test_adversarial_pdf_m3.py`, `test_ingestion.py`, `test_m2_adversarial_challenge.py`, `test_phase6.py`, `test_production.py` and `test_worker_queue_and_pdf.py`.
- Under `frontend/` the files are `Dockerfile`, `package.json`, `pnpm-lock.yaml`, `pnpm-workspace.yaml`, `next.config.ts`, generated `next-env.d.ts`, `tests/challenger_p4_multimodal_and_youtube.test.tsx` and `tests/phase4/test_youtube_seek_player.test.tsx`.
- Verification and documentation in `.github/workflows/verify.yml`, `verification/pdf_flow.py`, `README.md` and this report.

## Final frontend verification

- The repository run of `pnpm --dir frontend test:all --maxWorkers=2 --testTimeout=40000` exited 0 with 370 tests across 44 files. The repository TypeScript check also exited 0.
- `STANDALONE=true NEXT_TELEMETRY_DISABLED=1 BACKEND_URL=http://backend:8000 pnpm --dir frontend build` and `python verification/standalone.py` returned 0 in the isolated scratch copy. The Next.js 15.5.31 server served HTML and included the expected API rewrite. The repository subsequently made the frontend tracing root explicit to match this isolated layout because both the parent and frontend have lockfiles.
- The root and frontend package audits were rerun against the repository with `npm audit --package-lock-only --json` and `pnpm --dir frontend audit --json`. Both exited 0. The audit is a point-in-time check against published advisories.
- `python -u verification/local.py --browser --smoke --isolation` initially exited 1 because the relocated Next dev output could not find installed modules. After restoring module resolution on scratch and setting the tracing root, it returned 0. Chromium and the local API verified authentication, notebook creation, origin and user boundaries, a storage outage returning 503 without a source, empty-notebook refusals and cleanup. Qdrant version warnings were expected with the closed loopback endpoint. This run did not call hosted services.

## Resume evidence

**StudyLM — Citation-grounded AI study assistant** · Python, FastAPI, PostgreSQL, Qdrant, Gemini, Next.js

- Built a PDF and video study assistant with page-level citations, timestamp navigation, streamed responses and background ingestion.
- Implemented atomic PostgreSQL quota enforcement and verified that only one of 16 concurrent requests consumed the final slot across ten trials.
- Evaluated hybrid retrieval on 160 transfer questions. The expected page ranked in the top five for 80/80 answerable questions, with 70 correct citations among 75 issued and 76/80 unsupported questions declined.
