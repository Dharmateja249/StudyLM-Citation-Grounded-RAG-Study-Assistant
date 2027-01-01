# StudyLM Phase 13 readiness

**Hold public release pending a clean Docker build.** Cloud QA only. No shared database migrations or public deployment.

## Integration evidence

Run from the repository root with Python 3.12, verification dependencies, PYTHONPATH including backend and a writable XDG_RUNTIME_DIR. The initial PostgreSQL launcher failed on read-only /run/user. Pointing XDG_RUNTIME_DIR at private scratch storage resolved this. PostgreSQL 16.2 was disposable for every run.

| Command | Exit | Scope |
|---|---:|---|
| `python -u verification/local.py --providers` | 0 | Live Gemini, Qdrant and Supabase S3 storage. Cloud wrapper injected settings from the supplied archive in memory. Two generated PDFs, one comparison, two quiz items, two flashcards and saved progress. Worker removed remote data and the temporary collection was deleted. |
| `python -u verification/local.py --pdfs` | 0 | Nine files including two real Latin Modern PDFs, OCR, rotated and mixed pages. Six ready, blank rejected for missing text, locked and malformed rejected as corrupt. Local Qdrant, Moto and AI fixtures. |
| `python -u verification/local.py --quota` | 0 | 10 rounds of 16 simultaneous database attempts at 59/60. Exactly one admitted per round. |
| `python -u verification/local.py --stress` | 0 | 2,880 authenticated notebook list requests, zero errors. |
| `docker buildx build --check backend` and `docker buildx build --check frontend` | 0 each | Dockerfile validation only |
| `bash verification/release_smoke.sh --config-only` | 0 | Compose configuration only |

One live answer returned five citations. The model judge found no unsupported claims. A verbatim quote was accepted, a fabricated price rejected and a mismatched marker rejected locally. The test checks at least one cited page and bounding box. This sample cannot establish general citation accuracy. Hosted SQL, Cloudflare R2, YouTube and full Google OAuth were excluded. The R2-named configuration points to Supabase Storage.

## Local load

Each trial exercised GET /notebooks with 60, 150, 300 and 450 requests. Times in milliseconds. CPU is process percentage, RSS is the change in MiB. These are closed-loop local measurements, with other QA work running concurrently. They do not measure AI generation or production capacity.

```text
phase clients n p50 p95 p99 RPS errors peak_connections CPU RSS_delta ASGI_p95_ms
Trial 1
baseline 1 60 48.03 51.93 52.18 20.63 0 1 13.4 0.17 ASGI_p95_ms 8.03
ramp 5 150 50.52 60.05 62.96 96.44 0 4 56.6 0.81 ASGI_p95_ms 18.84
ramp 15 300 79.63 125.41 172.29 165.94 0 12 95.7 1.36 ASGI_p95_ms 72.18
spike 45 450 266.6 641.28 725.84 144.05 0 30 98.9 6.18 ASGI_p95_ms 337.63
Trial 2
baseline 1 60 48.05 52.79 75.73 20.47 0 1 15.4 0.02 ASGI_p95_ms 8.42
ramp 5 150 52.85 83.7 215.98 82.09 0 5 56.4 0.0 ASGI_p95_ms 28.78
ramp 15 300 71.01 162.26 297.35 171.25 0 8 93.0 0.01 ASGI_p95_ms 45.08
spike 45 450 232.61 439.0 473.93 172.91 0 30 99.9 0.13 ASGI_p95_ms 287.4
Trial 3
baseline 1 60 48.12 57.45 95.2 19.92 0 1 19.3 0.0 ASGI_p95_ms 22.73
ramp 5 150 50.74 58.9 61.15 98.68 0 4 52.0 0.0 ASGI_p95_ms 17.48
ramp 15 300 70.95 133.19 279.05 182.55 0 7 93.1 0.0 ASGI_p95_ms 43.14
spike 45 450 130.72 780.81 1131.95 148.27 0 12 94.2 0.03 ASGI_p95_ms 81.01
```

Peak pool usage reached 30/30 in two spikes. No checkout failures. Keep the 10 + 20 pool for now. Budget connections across API processes, workers and administrative reserve before scaling. Record checkout wait separately and rerun on dedicated hardware.

## Release checks

The existing Docker VFS disk had about 528 MiB free. Separate scratch storage had space but rootlesskit reported no subordinate UID range for the cloud user. A full standard build was not rerun on the nearly full filesystem. Prior six-service evidence used custom runtime mounts. Run the standard release smoke job with a larger Docker data disk before publishing.

Frontend production audit via `pnpm --dir frontend audit --prod --json` exited 0 with no advisories. A first uvx launch required writable HOME. The subsequent pip-audit scan of the mounted backend runtime exited 1 with six distinct advisory IDs for pip 25.0.1. Updated only that scratch runtime to pip 26.3.1. Repeating `uvx pip-audit --path <runtime-site-packages> --progress-spinner off` exited 0, as did containerized `python -m pip check`. Scan the final runner independently because the Dockerfile upgrades pip in the builder stage only. These checks exclude OS packages.

## Regression checks

- `python -m pytest backend/tests verification/test_*.py -m 'not live' -q --tb=short -o addopts=''` exited 0 with 409 passed and 14 deselected. Includes mocks. The opt-in provider exercise above ran separately.
- The moved dependency directory was named modules on the cloud scratch disk. Vitest could not resolve its peer dependency from jest-dom and TypeScript lost the panel callback type. Initial exits were 1 and 2 respectively. A separate copy also hit an unwritable pnpm home. Restoring the node_modules lookup path with a scratch symlink fixed resolution in the original checkout. No source or lockfile changes.
- `pnpm --dir frontend exec tsc --noEmit --incremental false` exited 0 on rerun.
- `python -u verification/local.py --smoke --isolation` exited 0. Authentication, origin and cross-user access checks succeeded. An unavailable storage endpoint returned 503 without creating a source. Empty notebooks returned JSON and streaming refusals.
- `pnpm --dir frontend exec vitest run --maxWorkers=3` exited 1 with 369/370. The 30-transition test at frontend/tests/challenger_fe_p2_gateway_and_banner.test.tsx line 20 ran for 8.6 seconds against a 5-second deadline. `pnpm --dir frontend exec vitest run tests/challenger_fe_p2_gateway_and_banner.test.tsx` exited 0 with 16/16 at the original timeout. Track this as a timing-sensitive gate. No repository timeout changed. jsdom does not implement canvas or scrolling here, so these checks do not validate rendering.
- `pnpm --dir frontend exec vitest run --maxWorkers=3 --testTimeout=15000` exited 0 with 370/370 across 44 files. The longer deadline applied to this invocation only.
