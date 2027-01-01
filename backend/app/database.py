"""
Database Engine, Session Factory, and Lifespan Management.
Supports PostgreSQL with psycopg in production and SQLite with aiosqlite in tests.
Enforces foreign key constraints in SQLite via PRAGMA foreign_keys = ON.
"""

import sys
import asyncio
import socket
from typing import AsyncGenerator

# Resilient DNS resolution fallback (e.g. when local router DNS fails for Neon / cloud databases)
try:
    import time as _time
    import dns.resolver

    _orig_getaddrinfo = socket.getaddrinfo
    _dns_cache: dict[str, tuple[str, float]] = {}
    _DNS_CACHE_TTL_SECONDS = 300.0

    def _resilient_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        try:
            res = _orig_getaddrinfo(host, port, family, type, proto, flags)
            if res and isinstance(host, str) and host not in ("localhost", "127.0.0.1", "::1"):
                _dns_cache[host] = (res[0][4][0], _time.monotonic() + _DNS_CACHE_TTL_SECONDS)
            return res
        except socket.gaierror:
            if isinstance(host, str):
                cached = _dns_cache.get(host)
                if cached and cached[1] > _time.monotonic():
                    return _orig_getaddrinfo(cached[0], port, family, type, proto, flags)
            try:
                resolver = dns.resolver.Resolver()
                resolver.nameservers = ["8.8.8.8", "1.1.1.1"]
                resolver.lifetime = 3.0
                answers = resolver.resolve(host, "A")
                ip = answers[0].to_text()
                if isinstance(host, str):
                    _dns_cache[host] = (ip, _time.monotonic() + _DNS_CACHE_TTL_SECONDS)
                return _orig_getaddrinfo(ip, port, family, type, proto, flags)
            except Exception:
                if isinstance(host, str) and host in _dns_cache:
                    return _orig_getaddrinfo(_dns_cache[host][0], port, family, type, proto, flags)
                raise

    socket.getaddrinfo = _resilient_getaddrinfo
except Exception:
    pass

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import get_settings

settings = get_settings()


def normalize_database_url(url: str) -> str:
    """
    Ensure the database connection URL uses the appropriate async DBAPI driver:
    - postgresql:// or postgres:// -> postgresql+psycopg://
    - sqlite:// -> sqlite+aiosqlite://
    """
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://") and not url.startswith("postgresql+"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    if url.startswith("sqlite://") and not url.startswith("sqlite+"):
        return url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    return url


ASYNC_DATABASE_URL = normalize_database_url(settings.DATABASE_URL)
IS_SQLITE = "sqlite" in ASYNC_DATABASE_URL

engine_kwargs = {
    "echo": settings.DEBUG,
    "future": True,
}

if IS_SQLITE:
    engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    engine_kwargs["pool_pre_ping"] = True
    engine_kwargs["pool_recycle"] = 60
    engine_kwargs["pool_size"] = 10
    engine_kwargs["max_overflow"] = 20
    engine_kwargs["connect_args"] = {
        "connect_timeout": 10,
    }

# Create async SQLAlchemy / SQLModel engine (pooled for app queries)
engine = create_async_engine(ASYNC_DATABASE_URL, **engine_kwargs)

# Direct engine for DDL/migrations (unpooled to avoid PgBouncer session limits per Neon skills)
direct_engine = (
    create_async_engine(
        normalize_database_url(settings.DATABASE_URL_UNPOOLED),
        **engine_kwargs,
    )
    if settings.DATABASE_URL_UNPOOLED
    else engine
)


# Attach foreign key pragma listener and circular constraint interceptor for SQLite connections
if IS_SQLITE:
    @event.listens_for(engine.sync_engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    @event.listens_for(engine.sync_engine, "before_cursor_execute", retval=True)
    def intercept_sqlite_alter_constraint(conn, cursor, statement, parameters, context, executemany):
        """
        Intercepts and silences 'ALTER TABLE ... ADD CONSTRAINT' on SQLite.
        PostgreSQL requires use_alter=True on circular foreign keys;
        SQLite creates the column directly in CREATE TABLE and rejects ADD CONSTRAINT syntax.
        """
        if "ALTER TABLE" in statement and "ADD CONSTRAINT" in statement:
            return "SELECT 1", parameters
        return statement, parameters


# Async session maker
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that yields an active async database session.
    Automatically rolls back on unhandled exception and closes at teardown.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """
    Initialize database schema. Imports models to register tables in metadata.
    Follows Neon agent skills: runs DDL over unpooled direct connection to avoid PgBouncer session limits.
    """
    import app.models  # noqa: F401 - Register models in SQLModel.metadata

    target_engine = direct_engine if settings.DATABASE_URL_UNPOOLED else engine
    async with target_engine.begin() as conn:
        if IS_SQLITE:
            await conn.execute(text("PRAGMA foreign_keys = ON;"))
        else:
            # Serialize first boot across API replicas.
            await conn.execute(text("SELECT pg_advisory_xact_lock(hashtext('studylm.tables'))"))
        await conn.run_sync(SQLModel.metadata.create_all)

    if not IS_SQLITE and settings.ENVIRONMENT != "testing":
        # Use a direct DSN to the same database. Install bundled DDL once,
        # in the same transaction as the lock and existence check.
        import psycopg
        from procrastinate.schema import SchemaManager

        async with await psycopg.AsyncConnection.connect(
            settings.effective_procrastinate_database_url, connect_timeout=10
        ) as db:
            await db.execute("SELECT pg_advisory_xact_lock(hashtext('studylm.queue'))")
            cursor = await db.execute("SELECT to_regclass('procrastinate_jobs')")
            if (await cursor.fetchone())[0] is None:
                await db.execute(SchemaManager.get_schema())
        # Mutations and job insertion share one transaction on the app connection.
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1 FROM procrastinate_jobs LIMIT 0"))


async def close_db() -> None:
    """Dispose of engine connections at shutdown."""
    await engine.dispose()
    if direct_engine is not engine:
        await direct_engine.dispose()
