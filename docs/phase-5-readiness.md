# Phase 5 verification and release notes

## User changes

Open Study tools and choose Flashcards with the same selected sources to resume. Review progress survives closing the notebook and signing in on another device. A missed card returns in one minute. Remembered cards start at five minutes and double to a maximum of 30 days. Server time governs review eligibility. Ending a session leaves the deck saved.

The API checks notebook ownership and current ready sources before every resume, review and cache lookup. One deck per user, notebook and selection of up to four sources is stored in PostgreSQL. Reindexing or renaming invalidates a deck on next generation. Deleting any participating source removes the deck by foreign key cascade. A row lock and review counter reject duplicate submissions. Startup creates the additive reviewdeck table and /ready checks for its columns. Roll back application code without dropping saved progress.

Quizzes and comparisons reuse successful responses for five minutes per API process, keyed by owner, notebook, selected source IDs, versions, titles, mode and model. There are at most 64 entries. Expiration is lazy. A deleted source blocks access immediately, but cached text can remain in memory until eviction. Cache hits and flashcard resumes do not consume generation quota. Concurrent initial misses can each consume quota. Chat responses are excluded to preserve conversation context.

## Monitoring

Set OTEL_EXPORTER_OTLP_METRICS_ENDPOINT to an OTLP HTTP metrics endpoint. STUDYLM_USD_PER_MILLION accepts a JSON map keyed by exact generation model with numeric input and output prices. Example format using fictitious prices:

    {"example-model":{"input":1,"output":2}}

The studylm_estimated_generation_usd counter uses reported prompt, candidate and thinking tokens. Missing rates omit estimates. Embeddings, discounts, cached token pricing and unreported usage are excluded. Compare against provider billing before using estimates for budgets. Monitor studylm_generation_attempts by outcome. Study response and validated are stages of a single request. Count response events for returned study generations. Monitor cache_hit and resume separately. Investigate rising failed or excerpt events, sustained pool usage and /ready failures before increasing traffic.

## Checks from repository root

Use PYTHONPATH=backend. Exit codes are zero unless noted.

- python -m pytest backend/tests -m 'not live' -o 'addopts=-ra --strict-markers' -q --tb=short --disable-warnings ran 360 offline tests with 14 deselected. Three newly added checks ran separately with python -m pytest backend/tests/test_phase5.py -o addopts= -q.
- python -u verification/local.py --pdfs ran nine PDF cases with temporary PostgreSQL, worker, local Qdrant, simulated storage and deterministic embeddings. Stubbed study generation verified two generator calls across four study requests, saved state, unauthorized review rejection, duplicate rejection and deck cleanup.
- python verification/otlp.py verified loopback metrics and traces with synthetic usage including price estimates.
- python evaluation/run.py --validation --output /tmp/phase5eval.json followed by python evaluation/gate.py /tmp/phase5eval.json measured 40/40 recall at five, 33/41 correct top citations and 2/10 unknown refusals. A negative control with citations removed failed the gate as intended. CI now requires 39 retrieval hits, 33 correct citations, 80% precision and two unknown refusals. This is a regression floor. Eight unsupported prompts still received citations. Expand refusal calibration on a separate training set before release. This benchmark does not assess generated prose.

## Files touched in this phase

- Backend under backend/app includes models.py, main.py, routers/query.py, services/review.py, services/answer_service.py, services/study_service.py and telemetry.py. Also backend/requirements.txt and backend/tests/test_phase5.py.
- Frontend under frontend includes src/components/chat/StudyTools.tsx, src/lib/api/client.ts and tests/StudyTools.test.tsx.
- Verification includes verification/reviews.py, verification/pdf_flow.py, verification/local.py, verification/providers.py, verification/otlp.py, evaluation/gate.py, .github/workflows/verify.yml, .env.example and this report.

## Live and frontend verification

- python -u verification/local.py --providers with credentials injected in memory exited 0. The live Gemini, Qdrant and Supabase storage run used temporary local PostgreSQL. It verified PDF generation flows, comparison, quiz, saved and resumed flashcard ratings, answer checks and remote cleanup. No hosted application database was changed.
- frontend/node_modules/.bin/vitest run --root frontend StudyTools test_chat_input_and_history test_chat_refusal_and_rate_limit --maxWorkers=1 --minWorkers=1 exited 0 with 11 targeted tests using component doubles. frontend/node_modules/.bin/tsc --project frontend/tsconfig.json --noEmit exited 0.
- Full frontend regression, browser interaction, container build, production database migration and load testing were not repeated in this phase. No deployment was made.
