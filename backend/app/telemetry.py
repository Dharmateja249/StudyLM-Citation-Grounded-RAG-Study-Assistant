"""Opt-in request telemetry. Never attach raw URLs, user IDs, prompts or exception text."""
import json
import logging
from contextlib import nullcontext

import os
import time


class RequestMetrics:
    def __init__(self, app, meter=None, tracer=None, access_log=False):
        self.app = app
        self.tracer = tracer
        self.access_log = access_log
        self.requests = None
        if meter is None:
            return
        self.duration = meter.create_histogram(
            "studylm_request_duration", unit="s",
            explicit_bucket_boundaries_advisory=(.005, .01, .025, .05, .1, .25, .5, 1, 2, 5, 10, 30, 60),
        )
        self.requests = meter.create_counter("studylm_requests")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = time.perf_counter()
        code = 500

        async def wrapped(message):
            nonlocal code
            if message["type"] == "http.response.start":
                code = message["status"]
            await send(message)

        context = self.tracer.start_as_current_span(
            "http.request", record_exception=False, set_status_on_exception=False
        ) if self.tracer else nullcontext()
        with context as span:
            try:
                await self.app(scope, receive, wrapped)
            except Exception:
                code = 500
                raise
            finally:
                route = getattr(scope.get("route"), "path", "unmatched")
                labels = {"route": route, "status_class": f"{code // 100}xx"}
                duration = time.perf_counter() - started
                if self.requests is not None:
                    self.requests.add(1, labels)
                    self.duration.record(duration, labels)
                if span is not None:
                    from opentelemetry.trace import StatusCode
                    span.update_name(route)
                    span.set_attributes(labels)
                    if code >= 500:
                        span.set_status(StatusCode.ERROR)
                if self.access_log:
                    logging.getLogger("uvicorn.error").info(json.dumps({
                        "event": "request", **labels, "duration_ms": round(duration * 1000, 2),
                        "trace_id": format(span.get_span_context().trace_id, "032x") if span else None,
                    }))


def configure(app):
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_METRICS_ENDPOINT")
    trace_endpoint = os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
    access_log = os.getenv("STUDYLM_REQUEST_LOG") == "1"
    if not (endpoint or trace_endpoint or access_log):
        return
    tracer = None
    if trace_endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.resources import Resource

        provider = TracerProvider(resource=Resource.create({"service.name": "studylm-api"}))
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=trace_endpoint, timeout=3)))
        tracer = provider.get_tracer("studylm")
    meter = _meter(endpoint) if endpoint else None
    app.add_middleware(RequestMetrics, meter=meter, tracer=tracer, access_log=access_log)


def _meter(endpoint):
    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.resources import Resource

    reader = PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=endpoint, timeout=3),
                                           export_interval_millis=10000)
    provider = MeterProvider(resource=Resource.create({"service.name": "studylm-api"}),
                             metric_readers=[reader])
    global _attempts, _tokens, _cost
    meter = provider.get_meter("studylm")
    _attempts = meter.create_counter("studylm_generation_attempts")
    _tokens = meter.create_counter("studylm_generation_tokens")
    _cost = meter.create_counter("studylm_estimated_generation_usd")
    from app.database import engine
    from opentelemetry.metrics import Observation

    if hasattr(engine.pool, "checkedout"):
        meter.create_observable_gauge(
            "studylm_db_connections_in_use",
            callbacks=[lambda options: [Observation(engine.pool.checkedout())]],
        )
    return meter


_attempts = None
_tokens = None
_cost = None


def generation(mode, outcome, usage=None, model=None):
    """Record each attempt once. Streaming usage is cumulative."""
    if _attempts is None:
        return
    _attempts.add(1, {"mode": mode, "outcome": outcome})
    for field, kind in (("prompt_token_count", "input"), ("candidates_token_count", "output"), ("thoughts_token_count", "thinking")):
        count = getattr(usage, field, None)
        if isinstance(count, int) and count > 0:
            _tokens.add(count, {"mode": mode, "kind": kind})
            if _cost is not None and model:
                try:
                    rates = json.loads(os.getenv("STUDYLM_USD_PER_MILLION", "{}"))
                    rate = rates[model]["input" if kind == "input" else "output"]
                    if isinstance(rate, (int, float)) and 0 < rate < 1_000_000:
                        _cost.add(count * rate / 1_000_000, {"mode": mode, "model": model, "kind": kind})
                except (TypeError, KeyError, ValueError):
                    # Missing prices must not fail generation or imply a zero bill.
                    continue
