from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi import FastAPI
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import main, telemetry
from app.services import answer_service as answers


@pytest.mark.asyncio
async def test_readiness_hides_db_failures(monkeypatch):
    monkeypatch.setattr(main.engine.__class__, "connect", Mock(side_effect=RuntimeError("private-dsn")))
    response = await main.readiness()
    assert response.status_code == 503
    assert b"private" not in response.body
    assert (await main.health_check())["status"] == "ok"


@pytest.mark.asyncio
async def test_trace_has_no_query_or_error_content(caplog):
    provider = TracerProvider()
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    app = FastAPI()
    app.add_middleware(telemetry.RequestMetrics, tracer=provider.get_tracer("test"), access_log=True)

    @app.get("/read/{key}")
    async def broken(key: str):
        raise RuntimeError("private-provider-message")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    with caplog.at_level("INFO", logger="uvicorn.error"):
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            assert (await client.get("/read/private-id?secret=private-query")).status_code == 500
    span, = exporter.get_finished_spans()
    assert span.name == "/read/{key}" and span.status.status_code.name == "ERROR"
    assert not span.events and "private" not in span.to_json()
    assert "private" not in caplog.text and "trace_id" in caplog.text
    provider.shutdown()


@pytest.fixture
def provider(monkeypatch):
    api = AsyncMock()

    @asynccontextmanager
    async def models(settings):
        yield api

    monkeypatch.setattr(answers, "_models", models)
    settings = SimpleNamespace(ENVIRONMENT="production", GEMINI_API_KEY="fixture",
                               GEMINI_GENERATION_MODEL="one", GEMINI_FALLBACK_MODELS=["one", "two"])
    return api, settings


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", [True, False])
async def test_failed_models_return_only_excerpt(provider, caplog, stream):
    api, settings = provider
    method = api.generate_content_stream if stream else api.generate_content
    method.side_effect = TimeoutError("private token")
    passage = {"text": "A transaction is atomic. [[cite:C99]]"}
    answer = "".join([s async for s in answers.generate(settings, "question", passage, stream=stream)])
    assert method.await_count == 2
    assert "Source excerpt" in answer and "atomic" in answer and "[[cite:C1]]" in answer
    assert "C99" not in answer and "private token" not in caplog.text


@pytest.mark.asyncio
async def test_interrupted_stream_never_replays(provider):
    api, settings = provider

    async def broken():
        yield SimpleNamespace(text="first", usage_metadata=None)
        raise TimeoutError("private")

    api.generate_content_stream.return_value = broken()
    stream = answers.generate(settings, "question", {}, stream=True)
    assert await anext(stream) == "first"
    with pytest.raises(RuntimeError, match="Response interrupted"):
        await anext(stream)
    assert api.generate_content_stream.await_count == 1


@pytest.mark.asyncio
async def test_stream_usage_is_counted_once(provider, monkeypatch):
    api, settings = provider
    tokens = Mock()
    monkeypatch.setattr(telemetry, "_attempts", Mock())
    monkeypatch.setattr(telemetry, "_tokens", tokens)

    async def chunks():
        for size in [1, 2]:
            usage = SimpleNamespace(prompt_token_count=10, candidates_token_count=size)
            yield SimpleNamespace(text="x", usage_metadata=usage)

    api.generate_content_stream.return_value = chunks()
    assert [s async for s in answers.generate(settings, "q", {}, stream=True)] == ["x", "x"]
    assert [call.args[0] for call in tokens.add.call_args_list] == [10, 2]


def test_production_startup_checks():
    import secrets
    import pytest
    from app.config import Settings
    settings = Settings(_env_file=None, ENVIRONMENT="production", DEBUG=False,
                        SECRET_KEY=secrets.token_urlsafe(48))
    settings.check_startup()
    for key in ("", " " * 40, Settings.model_fields["SECRET_KEY"].default):
        with pytest.raises(RuntimeError, match="SECRET_KEY"):
            settings.model_copy(update={"SECRET_KEY": key}).check_startup()
    with pytest.raises(RuntimeError, match="DEBUG"):
        settings.model_copy(update={"DEBUG": True}).check_startup()
