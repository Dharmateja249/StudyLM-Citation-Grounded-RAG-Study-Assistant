import httpx
import pytest
from fastapi import FastAPI
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader

from app.telemetry import RequestMetrics


@pytest.mark.asyncio
async def test_metrics_have_bounded_labels():
    reader = InMemoryMetricReader()
    provider = MeterProvider(metric_readers=[reader])
    app = FastAPI()
    app.add_middleware(RequestMetrics, meter=provider.get_meter("test"))

    @app.get("/notes/{note}")
    async def detail(note: str):
        return {"ok": True}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://local") as client:
        await client.get("/notes/private-id?query=private-text")
        await client.get("/missing/private-id")
    metrics = reader.get_metrics_data().resource_metrics[0].scope_metrics[0].metrics
    assert {m.name for m in metrics} == {"studylm_requests", "studylm_request_duration"}
    for metric in metrics:
        if metric.name.endswith("duration"):
            assert .05 in metric.data.data_points[0].explicit_bounds
        assert [dict(p.attributes) for p in metric.data.data_points] == [
            {"route": "/notes/{note}", "status_class": "2xx"},
            {"route": "unmatched", "status_class": "4xx"},
        ]
    provider.shutdown()
