"""Verify rendered Compose driver against disposable PostgreSQL without printing credentials."""
import asyncio
import json
import os
import secrets
import subprocess
import tempfile

import pgserver
from sqlalchemy import text
from sqlalchemy.engine import make_url


async def check():
    from app.database import engine, init_db, close_db
    try:
        await init_db()
        async with engine.connect() as conn:
            assert await conn.scalar(text("select 1")) == 1
            print(engine.driver, await conn.scalar(text("show server_version")))
    finally:
        await close_db()


if __name__ == "__main__":
    os.environ["POSTGRES_PASSWORD"] = secrets.token_hex(24)
    os.environ["SECRET_KEY"] = secrets.token_hex(32)
    services = json.loads(subprocess.check_output(
        ["docker", "compose", "config", "--format", "json"]
    ))["services"]
    assert services["frontend"]["build"]["args"]["BACKEND_URL"] == "http://backend:8000"
    urls = [make_url(services[name]["environment"]["DATABASE_URL"]) for name in ("backend", "worker")]
    assert urls[0] == urls[1] and urls[0].password == services["postgres"]["environment"]["POSTGRES_PASSWORD"]
    for name in ("backend", "worker"):
        env = services[name]["environment"]
        assert env["ENVIRONMENT"] == "production" and env["SECRET_KEY"] == os.environ["SECRET_KEY"]
        assert env["QDRANT_URL"] == "http://qdrant:6333"
    pg = pgserver.get_server(tempfile.mkdtemp(), cleanup_mode="delete")
    try:
        url = make_url(pg.get_uri()).set(drivername=urls[0].drivername).render_as_string(hide_password=False)
        os.environ.update(DATABASE_URL=url, DATABASE_URL_UNPOOLED=url, PROCRASTINATE_DATABASE_URL=pg.get_uri())
        asyncio.run(check())
    finally:
        pg.cleanup()
