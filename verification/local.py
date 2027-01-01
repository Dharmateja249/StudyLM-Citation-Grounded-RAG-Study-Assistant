"""Disposable PostgreSQL + real HTTP test. Run from repo root with PYTHONPATH=backend."""
import asyncio
from contextlib import AsyncExitStack
import logging
import math
import os
import secrets
import socket
import sys
import tempfile
import time

import httpx
import pgserver
import psutil
import uvicorn
from sqlalchemy import event, text


async def exercise():
    from app.database import AsyncSessionLocal, engine, init_db
    from app.main import app
    from app.models import User
    from app.services.auth_service import hash_password
    from migrate_user_credentials import migrate

    await asyncio.gather(init_db(), init_db())
    async with engine.begin() as conn:
        print(await conn.scalar(text("show server_version")))
        for table in ("jobs", "workers", "periodic_defers", "events"):
            assert await conn.scalar(text("select to_regclass(:name)"), {"name": "procrastinate_" + table})
        # Simulate pre-credentials schema only inside this fresh cluster.
        await conn.execute(text('alter table "user" drop column username, drop column hashed_password, drop column has_credentials'))
    await migrate()
    await migrate()

    password = secrets.token_urlsafe()
    async with AsyncSessionLocal() as db:
        def seed():
            for name in ("alpha", "bravo"):
                db.add(User(google_id=name, email=name+"@example.org", name=name,
                            username=name, hashed_password=hash_password(password), has_credentials=True))
        seed()
        await db.flush()
        await db.rollback()
        assert not await db.scalar(text('select count(*) from "user"'))
        seed()
        await db.commit()

    from app.tasks.dispatch import stage_job
    async with AsyncSessionLocal() as db:
        for job in ("ingest_source_task", "delete_source_task", "cleanup_notebook_task"):
            assert await stage_job(db, job, "rollback-test")
        assert await db.scalar(text("select count(*) from procrastinate_jobs")) == 3
        await db.rollback()
        assert await db.scalar(text("select count(*) from procrastinate_jobs")) == 0

    if "--quota" in sys.argv:
        from app.routers.query import check_and_increment_rate_limit
        from fastapi import HTTPException

        async def attempt():
            async with AsyncSessionLocal() as db:
                try:
                    await check_and_increment_rate_limit("alpha", db)
                    return 1
                except HTTPException as exc:
                    assert exc.status_code == 429
                    return 0

        for trial in range(10):
            async with engine.begin() as conn:
                await conn.execute(text("delete from userratelimit"))
            for _ in range(59):
                assert await attempt()
            admitted = sum(await asyncio.gather(*(attempt() for _ in range(16))))
            async with engine.connect() as conn:
                stored = await conn.scalar(text("select query_count from userratelimit"))
            print("trial, admitted, stored", trial + 1, admitted, stored)
            assert admitted == 1 and stored == 60
        await engine.dispose()
        return

    peaks = []
    processing_ms = []

    async def timed_app(scope, receive, send):
        started = time.perf_counter()
        try:
            await app(scope, receive, send)
        finally:
            if scope["type"] == "http" and scope["path"] == "/notebooks":
                processing_ms.append(1000 * (time.perf_counter() - started))

    @event.listens_for(engine.sync_engine, "checkout")
    def track(*args):
        peaks.append(engine.pool.checkedout())

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(timed_app, log_level="warning", access_log=False))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        stack = AsyncExitStack()
        try:
            async with asyncio.timeout(30):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("startup")
                    await asyncio.sleep(.05)
            address = f"127.0.0.1:{sock.getsockname()[1]}"
            base_url = "http://" + address
            if "--proxy" in sys.argv:
                from proxy import proxy
                base_url = await stack.enter_async_context(proxy(address))
            async with httpx.AsyncClient(base_url=base_url,
                                         trust_env=False, timeout=10) as client:
                async def call(method, path, status=200, **kw):
                    r = await client.request(method, path, **kw)
                    assert r.status_code == status, (method, path, r.status_code)
                    return r.json()

                assert (await call("GET", "/ready"))["status"] == "ready"
                await call("GET", "/notebooks", 401)
                async def login(name):
                    result = await call("POST", "/auth/login", json=dict(identifier=name, password=password))
                    return {"Authorization": "Bearer "+result["access_token"]}

                owner, other = await login("alpha"), await login("bravo")
                client.headers.update(owner)
                assert (await call("GET", "/auth/me"))["username"] == "alpha"
                if "--browser" in sys.argv:
                    from browser_flow import run_browser
                    browser_ids = await run_browser(str(client.base_url).rstrip("/"), password,
                                                    upload_pdf="--pdfs" in sys.argv)
                    assert (await call("GET", "/notebooks/"+browser_ids[0]))["title"] == "Database Systems"
                    for browser_id in browser_ids:
                        await call("DELETE", "/notebooks/"+browser_id)
                    print("browser login and notebook creation verified")
                nid = (await call("POST", "/notebooks", 201, json={"title":"QA"}))["id"]
                path = "/notebooks/"+nid
                await call("GET", path, 404, headers=other)
                await call("PATCH", path, 404, headers=other, json={"title":"wrong"})
                assert (await call("PATCH", path, json={"title":"edited"}))["title"] == "edited"
                await call("POST", path+"/messages", 201, json=dict(role="user", content="hello"))
                assert (await call("GET", path+"/messages"))[0]["content"] == "hello"
                if "--isolation" in sys.argv:
                    await verify_isolation(call, path, other)
                if "--providers" in sys.argv:
                    from providers import verify
                    provider_failures = await verify(client, call, path, login, password, other)
                elif "--pdfs" in sys.argv:
                    from pdf_flow import check_documents
                    await check_documents(client, call, path, other)
                elif "--smoke" in sys.argv:
                    # The test endpoint is a closed loopback port. No provider credentials used.
                    await call("POST", path+"/sources", 503,
                               files={"file": ("qa.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")})
                    assert await call("GET", path+"/sources") == []
                    print("unavailable storage returned 503 without a source")
                    query = {"query": "What is a mitochondrion?"}
                    response = await call("POST", path+"/query", json=query)
                    assert response["refusal"] and not response["citations"]
                    async with client.stream("POST", path+"/query/stream", json=query) as stream:
                        assert stream.status_code == 200
                        assert stream.headers["content-type"].startswith("text/event-stream")
                        events = [line async for line in stream.aiter_lines()
                                  if line.startswith("event:")]
                        assert events == ["event: refusal", "event: done"], events
                    print("empty notebook JSON and SSE refusal observed")
                else:
                    for trial in range(3 if "--stress" in sys.argv else 1):
                        print("Trial", trial + 1)
                        await load(client, peaks, nid, processing_ms)
                assert (await call("DELETE", path))["status"] == "deleting"
                assert await call("GET", "/notebooks") == []
                for _ in range(40):
                    async with engine.connect() as conn:
                        if not await conn.scalar(text("select count(*) from notebook")):
                            assert not await conn.scalar(text("select count(*) from message"))
                            assert not await conn.scalar(text("select count(*) from reviewdeck"))
                            print("cleanup observed")
                            break
                    await asyncio.sleep(.5)
                else:
                    raise AssertionError("cleanup timeout")
                if "--providers" in sys.argv:
                    return provider_failures
        finally:
            await stack.aclose()
            server.should_exit = True
            await task


async def verify_isolation(call, path, other):
    await call("GET", "/auth/me", 401, headers={"Authorization": "Bearer invalid"})
    await call("GET", "/auth/me", 403, headers={
        "Authorization": "Bearer cookie-session", "Origin": "https://outside.invalid"})
    assert await call("GET", "/notebooks", headers=other) == []
    await call("GET", path + "/messages", 404, headers=other)
    await call("POST", path + "/messages", 404, headers=other, json={"role":"user","content":"other"})
    for suffix in ("/query", "/query/stream"):
        await call("POST", path + suffix, 404, headers=other, json={"query":"hello"})
    await call("DELETE", path, 404, headers=other)
    assert [m["content"] for m in await call("GET", path + "/messages")] == ["hello"]
    print("Verified authentication, origin and cross-user boundaries")


async def load(client, peaks, nid, processing_ms):
    proc = psutil.Process()
    errors = 0
    for name, users, rounds in [("baseline",1,60), ("ramp",5,30), ("ramp",15,20), ("spike",45,10)]:
        peaks.clear()
        processing_ms.clear()
        ms = []
        bad = []
        async def user():
            for _ in range(rounds):
                start = time.perf_counter()
                try:
                    r = await client.get("/notebooks")
                    if r.status_code != 200 or [x["id"] for x in r.json()] != [nid]:
                        bad.append(r.status_code)
                except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                    bad.append(type(exc).__name__)
                ms.append(1000*(time.perf_counter()-start))
        rss = proc.memory_info().rss
        proc.cpu_percent()
        start = time.perf_counter()
        await asyncio.gather(*(user() for _ in range(users)))
        duration = time.perf_counter()-start
        ms.sort()
        processing_ms.sort()
        print(name, users, len(ms), *(round(ms[math.ceil(p*len(ms))-1],2) for p in (.5,.95,.99)),
              round(len(ms)/duration,2), len(bad), max(peaks, default=0), proc.cpu_percent(),
              round((proc.memory_info().rss-rss)/2**20,2),
              "ASGI_p95_ms", round(processing_ms[math.ceil(.95 * len(processing_ms))-1], 2)
              if processing_ms else None)
        errors += len(bad)
    assert errors == 0, errors


if __name__ == "__main__":
    if "--providers" in sys.argv and any(flag in sys.argv for flag in ("--smoke", "--quota", "--pdfs")):
        raise SystemExit("Choose either live providers or offline fixtures")
    logging.disable(logging.CRITICAL if "--providers" in sys.argv else logging.INFO)
    pg = pgserver.get_server(tempfile.mkdtemp(), cleanup_mode="delete")
    try:
        url = pg.get_uri()
        os.environ.update(DATABASE_URL=url, DATABASE_URL_UNPOOLED=url, PROCRASTINATE_DATABASE_URL=url,
                          RATE_LIMIT_QUERIES_PER_HOUR="60", SECRET_KEY=secrets.token_urlsafe(48), ENVIRONMENT="production", DEBUG="false")
        if "--providers" not in sys.argv:
            os.environ.update(
                R2_ACCESS_KEY_ID=secrets.token_hex(), R2_SECRET_ACCESS_KEY=secrets.token_hex(),
                QDRANT_URL="http://127.0.0.1:1", R2_ENDPOINT_URL="http://127.0.0.1:1")
        if "--providers" in sys.argv:
            os.environ["QDRANT_COLLECTION_NAME"] = "studylm_qa_" + secrets.token_hex(16)
            from providers import isolated
            with isolated():
                failures = asyncio.run(exercise())
            assert not failures, failures
        elif "--pdfs" in sys.argv:
            from pdf_flow import isolated_services
            with isolated_services():
                asyncio.run(exercise())
        else:
            asyncio.run(exercise())
    finally:
        pg.cleanup()
