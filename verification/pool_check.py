"""Local only. Park JSON and SSE queries at a simulated slow embedding provider."""
import asyncio
from unittest.mock import patch


async def verify_provider_wait(client, path, sid):
    from app.database import engine
    from app.services.embedding_service import EmbeddingService

    reached = asyncio.Event()
    release = asyncio.Event()
    count = 0
    original = EmbeddingService.embed_query

    async def delayed(service, text):
        nonlocal count
        count += 1
        if count == 12:
            reached.set()
        await release.wait()
        return await original(service, text)

    body = {"query": "What is atomicity?", "source_ids": [sid]}
    with patch.object(EmbeddingService, "embed_query", delayed):
        tasks = [asyncio.create_task(client.post(path + suffix, json=body, timeout=60))
                 for suffix in ("/query", "/query/stream") for _ in range(6)]
        try:
            await asyncio.wait_for(reached.wait(), timeout=30)
            held = engine.pool.checkedout()
            print("Paused queries", count, "connections in use", held)
        finally:
            release.set()
            responses = await asyncio.gather(*tasks)
    assert all(r.status_code == 200 for r in responses)
    assert all(r.json()["citations"] for r in responses[:6])
    assert all("event: done" in r.text and "event: error" not in r.text for r in responses[6:])
    assert held < 3, f"{held} connections occupied during embedding"
