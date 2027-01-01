"""Stage Procrastinate 3.12 jobs on the caller's PostgreSQL transaction."""
import json
import time
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def stage_job(session: AsyncSession, task: str, entity_id: str) -> bool:
    # SQLite fixtures retain their in-memory connector and explicit deferrals.
    if session.get_bind().dialect.name != "postgresql":
        return False
    if task == "cleanup_notebook_task":
        args = {"notebook_id": entity_id, "started_at_epoch": time.time()}
        lock = f"notebook_{entity_id}"
    elif task in {"ingest_source_task", "delete_source_task"}:
        args = {"source_id": entity_id}
        lock = f"source_{entity_id}"
        if task == "ingest_source_task":
            args.update(ingest_run_id=str(uuid.uuid4()), is_reindex=False)
    else:
        raise ValueError("Unsupported job")
    # Use the pinned queue schema's own function, including its notification triggers.
    await session.execute(text("""
        SELECT procrastinate_defer_jobs_v2(ARRAY[
            ROW(:queue, :task, 0, :lock, NULL, CAST(:args AS jsonb), NULL, 'ordered')
            ::procrastinate_job_to_defer_v2
        ])
    """), {"queue": "sources" if task == "ingest_source_task" else "cleanup",
           "task": task, "lock": lock, "args": json.dumps(args)})
    return True
