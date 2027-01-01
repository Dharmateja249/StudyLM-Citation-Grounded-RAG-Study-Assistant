# Phase 3 production engineering

## Behavior

* Liveness at `/health` stays independent of the database. Readiness at `/ready` checks the source schema and the PostgreSQL queue table under a two-second deadline. A failure returns 503 without database details. Readiness does not establish that a worker is consuming jobs or an AI provider is available.
* The embedded worker waits 2, 4, 8, 16 and then 30 seconds between repeated short failures. It resets the delay after a run over 60 seconds. The standalone Compose worker is separate.
* JSON and SSE answers share Gemini generation. Each distinct configured model gets one SDK attempt with a 20-second HTTP timeout. A timeout applies to the HTTP operation, not the entire multi-model request. Invalid input and authentication failures stop the fallback chain. Before generation begins, an outage produces a labeled source excerpt. After output begins, an interruption emits a sanitized error without replaying a second answer.
* The API image uses readiness and disables Uvicorn's default access log. Compose enables route-template request events via STUDYLM_REQUEST_LOG=1. Existing application logs still require access controls.

## Monitoring

Configure OTEL_EXPORTER_OTLP_METRICS_ENDPOINT for OTLP HTTP metrics. The Compose observability overlay directs this endpoint to Prometheus. Supply OTEL_EXPORTER_OTLP_TRACES_ENDPOINT separately for an HTTP trace receiver including its /v1/traces path. The overlay does not provision a trace collector. Request spans exclude raw paths, query strings, exception text and bodies.

The six Grafana panels show requests, server errors, p95 latency, answer generation outcomes, reported input/output tokens and pool usage. Token totals use the last cumulative usage record per model attempt. They omit embedding calls, standalone summaries and unreported usage. Compare interrupted and excerpt outcomes with server errors because a stream can fail after HTTP 200.

## Verification

Run from the repository root with PYTHONPATH=backend. Live checks require private environment configuration.

| Check | Result |
| --- | --- |
| python -m pytest backend/tests -m 'not live' -o 'addopts=-ra --strict-markers' -q --tb=short --disable-warnings | Exit 0. 351 passed, 14 live cases deselected and five warnings |
| python verification/local.py --smoke | Exit 0. Fresh PostgreSQL, readiness, storage rejection, JSON and SSE refusal, queued cleanup |
| python verification/local.py --quota | Exit 0. One admission for the final slot in each of ten 16-way races |
| python verification/local.py --providers --browser | Exit 0. Chromium login and navigation followed by API upload, real Gemini, Qdrant and Supabase Storage with local PostgreSQL. Two chunks, five citations each for JSON and SSE, page-two support and remote cleanup. One handout and one question. No generated-claim accuracy score |
| python verification/otlp.py | Exit 0. Local HTTP receiver checks trace and metric payloads for route templates, instruments and absence of test identifiers |
| uv pip check | Exit 0. Installed environment compatibility only |
| Compose configuration with observability overlay | Exit 0. Grafana and Prometheus runtime behavior unverified |
| Backend image build | Exit 1 during pip network retries. The builder retry and mounted-dependency Compose attempt exhausted disk. The disposable Compose resources were removed. Image and stack startup remain unverified |

GitHub Actions now checks installed packages, runs the local OTLP probe and requests dependency review for high or critical additions on pull requests. Dependency review requires GitHub dependency graph support. Hosted CI has not run.

## Decisions and remaining limits

Retain the atomic PostgreSQL quota and current pool sizing. The earlier spike reached 13 of 30 connections. Adding a Redis dependency or increasing the pool needs new evidence. No Redis cache, hosted deployment or credential rotation was performed. The Phase 1 restrictions on direct Neon, interactive Google consent and fresh YouTube captions still apply.

## Files

- backend/app/main.py, backend/app/telemetry.py, backend/app/routers/query.py
- backend/app/services/answer_service.py, backend/app/services/summary_service.py
- backend/tests/test_production.py, backend/requirements.txt, backend/pyproject.toml
- backend/Dockerfile, backend/.dockerignore, docker-compose.yml
- verification/local.py, verification/providers.py, verification/otlp.py, verification/compose_smoke.sh
- ops/observability.yml, ops/dashboards/api.json, .github/workflows/verify.yml
- README.md and docs/phase-3-production.md
