"""Read-only Phase 1 checks. Run from the repository root with PYTHONPATH=backend."""
import logging
import re
from urllib.parse import urlsplit

import httpx
import psycopg
import requests
from youtube_transcript_api import YouTubeTranscriptApi

VIDEO = "aircAruvnKk"


def check_database(uri, direct=False):
    uri = re.sub(r"^postgresql\+\w+://", "postgresql://", uri)
    parsed = urlsplit(uri)
    if parsed.scheme not in {"postgres", "postgresql"}:
        raise ValueError("PostgreSQL configuration required")
    if direct and parsed.hostname and parsed.hostname.split(".")[0].endswith("-pooler"):
        raise ValueError("Expected direct endpoint")
    with psycopg.connect(uri, connect_timeout=6, options="-c default_transaction_read_only=on -c statement_timeout=6000") as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute('SELECT id FROM public."user" LIMIT 0')
        db.execute("SELECT active_ingest_run_id FROM public.source LIMIT 0")
        db.execute("SELECT id FROM public.procrastinate_jobs LIMIT 0")
        db.rollback()


def check_metadata():
    response = httpx.get("https://www.youtube.com/oembed", timeout=8,
                         params={"url": f"https://www.youtube.com/watch?v={VIDEO}", "format": "json"})
    response.raise_for_status()
    if not response.json().get("title"):
        raise ValueError("No title")


class BoundedSession(requests.Session):
    def request(self, *args, **kwargs):
        kwargs["timeout"] = 8
        return super().request(*args, **kwargs)


def check_captions():
    with BoundedSession() as session:
        api = YouTubeTranscriptApi(http_client=session)
        if not list(api.fetch(VIDEO, languages=["en", "en-US", "en-GB"])):
            raise ValueError("Empty transcript")


def main():
    logging.disable(logging.CRITICAL)
    try:
        from app.config import get_settings
        settings = get_settings()
    except Exception as exc:
        print("Configuration failed", type(exc).__name__)
        return 2
    checks = {
        "Application PostgreSQL": lambda: check_database(settings.DATABASE_URL),
        "Direct PostgreSQL": lambda: check_database(settings.DATABASE_URL_UNPOOLED or settings.DATABASE_URL, True),
        "Worker PostgreSQL": lambda: check_database(settings.effective_procrastinate_database_url, True),
        "YouTube metadata": check_metadata,
        "YouTube captions": check_captions,
    }
    failed = False
    for name, check in checks.items():
        try:
            check()
        except Exception as exc:
            # Provider messages may include DSNs or other sensitive details.
            print(name, "FAILED", type(exc).__name__)
            failed = True
        else:
            print(name, "OK")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
