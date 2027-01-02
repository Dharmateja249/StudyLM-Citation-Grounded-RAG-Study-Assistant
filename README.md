# StudyLM · AI study assistant

Ask questions about PDFs and YouTube lectures, open the passage behind an answer, and turn the same material into quizzes and flashcards.

[90-second demo guide](docs/portfolio.md) · [Results](#engineering-results) · [Architecture](#architecture) · [Run locally](#run-locally) · [Verification](#verification)

![StudyLM workspace with a database systems notebook, chat, numbered citations and highlighted lecture notes](docs/images/workspace.png)

*Chromium screenshot of the running Next.js app. A local PostgreSQL fixture supplies the example conversation. The PDF viewer renders a two-page teaching handout through FastAPI.*

## Engineering results

| Check | Observed result | Scope |
| --- | --- | --- |
| Retrieval | **160/160** expected pages in the top five | 260 offline questions including 100 unsupported prompts |
| Citation location | **139/144** issued citations pointed to the expected page | Deterministic benchmark with evidence checks |
| Concurrent quota | **1 of 16** admitted in each of 10 trials | Independent PostgreSQL sessions competing for one remaining slot |
| Authenticated reads | **2,880 requests, zero errors** | Local notebook listing, three trials, up to 45 clients |
| Backend and verification | **409 passed, 14 deselected** | Offline pytest run including simulated providers |
| Frontend | **370 passed** across 44 files | Vitest with a 15-second timeout. TypeScript passed. |
| Browser | **5 viewport sizes** | Chromium navigation, keyboard focus, sign-in dialog and citation switching |

**Where the system slowed down.** Throughput peaked at 182.55 requests/s with 15 clients. At 45 clients, p95 ranged from 439 to 781 ms and the pool reached 30/30 connections in two of three spikes. These measurements cover authenticated notebook reads on shared hardware. AI generation has a separate latency profile.

[Load measurements and live checks](docs/phase-13-readiness.md) · [Frontend verification](docs/phase-14-polish.md) · [Earlier QA findings](docs/full-qa-load-report.md)

**Release status.** The [GitHub Actions release job](https://github.com/Dharmateja249/StudyLM-Citation-Grounded-RAG-Study-Assistant/actions/runs/53205744595/job/164762940959) built the standard Docker images and verified six healthy services on an isolated runner. Public HTTPS and live provider configuration require separate checks. See the [private release rehearsal and rollout guide](docs/phase-16-release.md).

## Answer grounding

For short factual questions, StudyLM can return a sentence directly from the source. Longer answers use numbered citations. If an amount, percentage or year fails a literal check against its linked quote, the API can decline the answer. Earlier text may already have streamed. This check cannot detect every unsupported claim.

The [latest live check](docs/phase-13-readiness.md) used Gemini, hosted Qdrant and Supabase Storage. One answer returned five citations. The model judge found no unsupported claims in that answer and rejected a fabricated price. A single example cannot establish a general accuracy rate.

The [16-case PDF benchmark](docs/phase-10-reliability.md) found the labelled evidence first for 12/12 answerable questions. The live Gemini judge accepted all 12 answers. The first run declined only one of four unsupported questions. All four met the refusal condition in targeted follow-ups. These are development fixtures, and the judge shares the generator’s model family.

## Retrieval results

The [benchmark](evaluation/run.py) uses MiniLM embeddings, BM25 and FlashRank. The API enables an additional evidence check for ranked questions. Across 260 offline regression questions the expected page appeared in the top five for all 160 answerable questions. The check declined 20 answerable questions. It issued 144 citations, 139 to the correct page.

| Reader with evidence check | Correct page among issued citations | Unsupported declined | Answerable declined |
| --- | ---: | ---: | ---: |
| Original | 36/36 | 10/10 | 4/40 |
| Validation | 33/33 | 10/10 | 7/40 |
| [Transfer](evaluation/transfer_results.json) | 70/75 | 76/80 | 9/80 |

These sets informed calibration. On its first run before further tuning, the new transfer set scored 70/85 page precision and declined 66/80 unsupported questions. See [Phase 6](docs/phase-6-reliability.md) for limitations.

The benchmark supplies a deterministic marker for the first passage to the citation resolver. This measures retrieval and page selection only. It cannot establish generated-answer accuracy or faithfulness. The JSON files include local timings from a shared CPU run. [Original results](evaluation/results.json) · [Validation results](evaluation/validation_results.json) · [Phase 1 verification](docs/phase-1-verification.md)

## Architecture

[Request routing](#request-routing) · [Source indexing](#source-indexing) · [Answer verification](#answer-verification) · [Data model](#data-model)

Select a diagram to open the full-size SVG. The deployment view shows the intended production topology. The remaining views trace the code paths and data contracts.

### Request routing

The [production overlay](ops/production.yml) exposes only Caddy on host loopback. A host TLS proxy forwards traffic to Caddy, which sends pages to Next.js and API requests to FastAPI.

[![Browser traffic through the TLS proxy and Caddy to Next.js and FastAPI, with PostgreSQL jobs, worker processes, storage and model services](docs/diagrams/runtime.svg)](docs/diagrams/runtime.svg)

Outside testing, the [API lifespan](backend/app/main.py) starts a supervised worker. [Compose](docker-compose.yml) also runs a separate worker. Both consume PostgreSQL jobs, so include both in the connection budget. The [optional monitoring stack](ops/observability.yml) tracks API latency and pool usage.

[Gateway routes](frontend/docker/Caddyfile) · [Session handling](backend/app/routers/auth.py) · [Database setup](backend/app/database.py)

### Source indexing

HTTP `201` confirms the PDF has been stored and its job queued. The source becomes searchable when a worker publishes its active run ID. During a PDF reindex, the previous run stays available if the replacement fails.

[![PDF upload sequence across the browser, API, PostgreSQL, worker, storage, Gemini and Qdrant, including rollback and concurrent deletion.](docs/diagrams/ingestion.svg)](docs/diagrams/ingestion.svg)

YouTube sources use the same queue. The worker checks video eligibility and extracts timestamped captions in place of PDF pages.

For PDFs, the API checks ownership and capacity again after writing the PDF. If that second check fails, it attempts to remove the uploaded object. Ingestion and source deletion share a per-source lock so those tasks cannot run concurrently for the same source.

[Upload routes](backend/app/routers/sources.py) · [Transactional dispatch](backend/app/tasks/dispatch.py) · [Ingestion worker](backend/app/tasks/ingestion_tasks.py) · [Cleanup tasks](backend/app/tasks/cleanup_tasks.py)

### Answer verification

For a question such as “Where must the commit record be flushed?”, retrieval selects candidate passages. The citation resolver then links the answer to a sentence and its location in the original material.

[![Ranked question flow from authorization and scoped retrieval through BM25, FlashRank, Gemini and citation checks to a highlighted PDF passage, video timestamp or refusal](docs/diagrams/evidence.svg)](docs/diagrams/evidence.svg)

| Request | Vector search limit | Passage selection |
| --- | ---: | --- |
| Standard question | 20 | Rerank and keep up to 5 |
| 10-mark exam answer | 20 | Rerank and keep up to 8 |
| Summary or 20-mark exam answer | 25 | Take up to 12 and order by page or timestamp |

When the reranker falls back to score fusion, it weights dense similarity at 60% and BM25 at 40%. The API checks numeric claims against linked quotes. A valid page reference alone cannot establish that every claim is supported.

[Query routes](backend/app/routers/query.py) · [Reranking](backend/app/services/rerank_service.py) · [Answer generation](backend/app/services/answer_service.py) · [Citation resolution](backend/app/services/citation_service.py)

### Data model

The [SQLModel definitions](backend/app/models.py) connect three representations of the same evidence. PostgreSQL records the owner and active ingestion run. Qdrant holds the corresponding passages and sentence locations. The API returns the quote and coordinates needed to open the original source.

[![Selected PostgreSQL keys, ownership constraints, review deck references, Qdrant chunk payload and resolved PDF or video citation](docs/diagrams/schema.svg)](docs/diagrams/schema.svg)

The composite foreign key on `source` requires its notebook and owner to match the same `notebook` row. Qdrant cannot enforce a PostgreSQL constraint, so [vector retrieval](backend/app/services/qdrant_service.py) applies user, notebook and run filters explicitly.

To edit the figures, update [the diagram source](docs/diagrams/render.py) and run `python docs/diagrams/render.py` from the repository root.

<details>
<summary>Product screenshots</summary>

![StudyLM landing page with product introduction and interactive example](docs/images/desktop-14.png)

| Quiz feedback | Flashcard review |
| --- | --- |
| ![Mobile quiz](docs/images/quiz.png) | ![Mobile flashcards](docs/images/flashcards.png) |

The mobile study screenshots use fixed generation and review responses.

![Searchable notebook library with three sample subjects](docs/images/notebooks.png)

[Sign-in](docs/images/sign-in.png) · [Mobile landing page](docs/images/phone-14.png) · [Mobile chat](docs/images/mobile.png) · [Desktop layout reference](docs/study-workspace-reference.html)

</details>

## Run locally

Use Python 3.12, Node.js 24, pnpm 11 and Bash. The verification path runs an isolated PostgreSQL 16 cluster on Linux. No hosted credentials are needed for these checks. The first run needs network access for packages, Chromium and model weights.

```bash
git clone https://github.com/Dharmateja249/StudyLM-Citation-Grounded-RAG-Study-Assistant.git
cd StudyLM-Citation-Grounded-RAG-Study-Assistant
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r verification/requirements.txt
pnpm --dir frontend install --frozen-lockfile
python -m playwright install chromium
export PYTHONPATH=backend
python verification/local.py --smoke --browser
```

The browser runner starts Uvicorn and Next.js on temporary loopback ports, signs in with a disposable account, creates three notebooks, checks search and history navigation, signs out, and verifies queued cleanup. To include desktop and mobile PDF citation checks with a seeded conversation and refresh the screenshots, use `STUDYLM_SCREENSHOTS=1 python verification/local.py --smoke --browser`. This overwrites the images in `docs/images/`.

### Interactive development

Copy `.env.example` to an untracked `.env`. Generate a new `SECRET_KEY` with `openssl rand -hex 32`. Production startup rejects debug mode, the development signing key and keys shorter than 32 bytes. Set `DATABASE_URL` to a PostgreSQL database using the psycopg driver. Use a direct connection to **the same database and schema** for `DATABASE_URL_UNPOOLED` and `PROCRASTINATE_DATABASE_URL`. A fresh database needs permission to create tables and functions. Startup installs the pinned Procrastinate schema. Existing queue installations require their own version migrations.

Set `FRONTEND_URL=http://localhost:3000` and register `http://localhost:3000/api/auth/callback/google` with Google. Configure Google credentials, Gemini models and key, Qdrant URL and collection, and R2 endpoint, bucket and credentials for the corresponding live features. The Next.js proxy uses `BACKEND_URL=http://127.0.0.1:8000`. Use HTTPS in production so secure OAuth cookies can be set. Keep development auth on a trusted local machine only.

```bash
# Terminal 1, virtual environment active
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# Terminal 2, repository root
pnpm --dir frontend dev
```

Open [the workspace](http://localhost:3000) or [the API docs](http://127.0.0.1:8000/docs). For an existing pre-credentials database, review [the credentials migration](backend/migrate_user_credentials.py) before applying it.

## Verification

Run from the root with the virtual environment active and `PYTHONPATH=backend`.

```bash
python -m pytest backend/tests verification/test_storage.py verification/test_vector_write.py verification/test_faithfulness.py -m 'not live' -q -o addopts=''
python verification/local.py --quota
python verification/local.py --stress
python verification/local.py --smoke --isolation
pnpm --dir frontend audit --prod
pnpm --dir frontend exec tsc --noEmit --incremental false
pnpm --dir frontend exec vitest run --maxWorkers=3 --testTimeout=15000
python evaluation/run.py
python evaluation/run.py --validation
python evaluation/run.py --transfer
```

With the UI already running on port 3000, run `python verification/landing_accessibility.py 3000` for the five-viewport Chromium check.

The benchmark downloads checksum-verified [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) assets and uses [FlashRank](https://github.com/PrithivirajDamodaran/FlashRank) TinyBERT. It rewrites `evaluation/results.json`. The offline backend suite uses SQLite, in-memory services and mocked providers. The PostgreSQL and browser runners are separate. Hosted Google, YouTube, Gemini, Neon, R2 and Qdrant checks require controlled test resources.

[GitHub Actions](.github/workflows/verify.yml) defines the offline suites, browser checks, evaluation, and a fresh Compose smoke test. A workflow definition is not a passing hosted run. To check the packaged backend locally with modern Docker Compose, run `docker build -t studylm-qa:local backend && bash verification/compose_smoke.sh`. To check all six services together, run `bash verification/release_smoke.sh` on a Docker host with adequate free space. It creates a temporary Compose project with no published ports and removes its volumes on exit. See the [release report](docs/phase-12-release.md) for the limits of local verification.

### Metrics

The optional [observability overlay](ops/observability.yml) sends API request counts and response durations to Prometheus via OpenTelemetry. The [Grafana dashboard](ops/dashboards/api.json) graphs throughput, server errors, p95 duration, generation outcomes, token counts and pool usage. Labels use route templates and status classes, excluding query text and IDs.

With Docker Compose configured, set independent `POSTGRES_PASSWORD` (URL-safe), `SECRET_KEY` and `GRAFANA_ADMIN_PASSWORD` values. Run `docker compose -f docker-compose.yml -f ops/observability.yml up --build` on a trusted development machine. Grafana listens on [localhost:3001](http://localhost:3001). See [Phase 3 verification](docs/phase-3-production.md) for the live PDF run, optional tracing, readiness checks and remaining build limits.
