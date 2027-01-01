"""Offline judge contract checks. No provider calls."""
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from google.genai.errors import ServerError
import faithfulness

settings = SimpleNamespace(GEMINI_GENERATION_MODEL="test")
answer = "Atomicity applies. [[cite:1]]"
refs = [{"marker_id": 1, "quote": "Atomicity applies."}]


@pytest.mark.asyncio
@pytest.mark.parametrize("errors", [0, 1, 3])
async def test_retry_budget(monkeypatch, errors):
    reply = SimpleNamespace(text='{"supported":true,"unsupported_claims":[]}')
    generate = AsyncMock(side_effect=[ServerError(503, {}) for _ in range(errors)] + [reply])

    @asynccontextmanager
    async def models(_):
        yield SimpleNamespace(generate_content=generate)

    monkeypatch.setattr(faithfulness, "_models", models)
    monkeypatch.setattr(faithfulness.asyncio, "sleep", AsyncMock())
    if errors == 3:
        with pytest.raises(ServerError):
            await faithfulness.assess(settings, answer, refs)
    else:
        assert await faithfulness.assess(settings, answer, refs)
    assert generate.await_count == min(errors + 1, 3)


@pytest.mark.asyncio
async def test_marker_mismatch_never_calls_provider(monkeypatch):
    monkeypatch.setattr(faithfulness, "_models", lambda _: pytest.fail("unexpected provider call"))
    assert not await faithfulness.assess(settings, answer, [])
    assert not await faithfulness.assess(settings, "Unsupported [[cite:2]]", refs)
    assert not await faithfulness.assess(settings, answer, refs + refs)
    assert not await faithfulness.assess(settings, answer, refs + [{"marker_id": 2, "quote": ""}])
