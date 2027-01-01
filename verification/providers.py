"""Opt-in real provider smoke test, called by local.py --providers with disposable Postgres."""
import asyncio
import json
import os
from contextlib import closing, contextmanager
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit, parse_qs

from qdrant_client import QdrantClient, models

from handout import make_pdf


@contextmanager
def isolated():
    from app.services import qdrant_service as vectors, storage_service as storage
    from app.config import get_settings
    settings = get_settings()
    name = settings.QDRANT_COLLECTION_NAME
    if name != os.environ["QDRANT_COLLECTION_NAME"] or not name.startswith("studylm_qa_"):
        raise RuntimeError("Expected isolated collection")
    prefix = name + "/"
    if (not settings.QDRANT_URL.startswith("https://")
            or not (settings.R2_ENDPOINT_URL or "").startswith("https://")
            or not settings.QDRANT_API_KEY or not settings.GEMINI_API_KEY
            or settings.GEMINI_API_KEY.startswith("mock-")):
        raise RuntimeError("Real provider credentials and HTTPS endpoints are required")
    s3 = storage.get_storage_service().client
    bucket = settings.R2_BUCKET_NAME

    def scope(params, model, **kwargs):
        if params.get("Bucket") != bucket or model.name not in {
            "PutObject", "HeadObject", "GetObject", "DeleteObject", "ListObjectsV2"
        }:
            raise RuntimeError("Unexpected storage operation")
        field = "Prefix" if model.name == "ListObjectsV2" else "Key"
        params[field] = prefix + params.get(field, "")

    s3.meta.events.register("before-parameter-build.s3", scope)
    remote = QdrantClient(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY, timeout=20)
    with TemporaryDirectory() as root:
        vectors.LOCAL_QDRANT_DIR = root + "/vectors"
        storage.LOCAL_STORAGE_DIR = root + "/objects"
        storage.LOCAL_PAGE_CACHE_DIR = root + "/cache"
        remote.create_collection(name, vectors_config=models.VectorParams(size=768, distance=models.Distance.COSINE))
        try:
            for field in ("user_id", "notebook_id", "source_id", "ingest_run_id"):
                remote.create_payload_index(name, field, models.PayloadSchemaType.KEYWORD, wait=True)
            yield
            assert remote.count(name).count == 0
            assert s3.list_objects_v2(Bucket=bucket)["KeyCount"] == 0
            print("Worker removed remote objects and vectors")
        finally:
            try:
                for item in s3.list_objects_v2(Bucket=bucket).get("Contents", []):
                    if item["Key"].startswith(prefix):
                        s3.delete_object(Bucket=bucket, Key=item["Key"][len(prefix):])
                assert not s3.list_objects_v2(Bucket=bucket)["KeyCount"]
            finally:
                remote.delete_collection(name)
                assert not remote.collection_exists(name)
                remote.close()
                if vectors._local_qdrant_client is not None:
                    vectors._local_qdrant_client.close()
                print("Temporary collection removed")


async def verify(client, call, path, login, password, other):
    from app.config import get_settings
    from app.services.storage_service import get_storage_service
    email = await login("alpha@example.org")
    assert (await call("GET", "/auth/me", headers=email))["username"] == "alpha"
    await call("POST", "/auth/login", 401, json={"identifier":"alpha@example.org","password":password+"x"})
    redirect = await client.get("/auth/google/login")
    location = urlsplit(redirect.headers["location"])
    assert redirect.status_code == 302 and location.hostname == "accounts.google.com"
    params = parse_qs(location.query)
    assert params["state"][0] == redirect.cookies["studylm_oauth_state"]
    assert params["client_id"][0] == get_settings().GOOGLE_CLIENT_ID
    assert params["client_id"][0].endswith(".apps.googleusercontent.com")
    print("Email login, invalid password and Google redirect verified")
    client.timeout = 120
    endpoint = path + "/sources"
    failures = []
    kinds = ("pdf", "youtube") if "--youtube" in sys.argv else ("pdf",)
    for kind in kinds:
        if kind == "pdf":
            with TemporaryDirectory() as folder:
                pdf = Path(folder) / "Transactions.pdf"
                make_pdf(pdf)
                pdf_bytes = pdf.read_bytes()
                src = await call("POST", endpoint, 201, files={"file": (pdf.name, pdf_bytes, "application/pdf")})
            question = "How does the write-ahead log protect a committed transfer during crash recovery?"
        else:
            src = await call("POST", endpoint + "/youtube", 201,
                             json={"url":"https://www.youtube.com/watch?v=aircAruvnKk"})
            question = "What is a neural network and how do neurons represent digits?"
        sid = src["id"]
        async with asyncio.timeout(150):
            while True:
                row = next(r for r in await call("GET", endpoint) if r["id"] == sid)
                if row["status"] in ("ready","error"):
                    break
                await asyncio.sleep(1)
        print(kind, row["status"], row["error_code"])
        if row["status"] != "ready":
            failures.append(kind)
            continue
        await call("GET", path, 404, headers=other)
        settings = get_settings()
        if kind == "pdf":
            stored = get_storage_service().client.get_object(
                Bucket=settings.R2_BUCKET_NAME, Key=row["storage_key_or_url"])
            assert stored["Body"].read() == pdf_bytes
        with closing(QdrantClient(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY, timeout=20)) as remote:
            count = remote.count(
                settings.QDRANT_COLLECTION_NAME,
                count_filter=models.Filter(must=[
                    models.FieldCondition(key="source_id", match=models.MatchValue(value=sid)),
                    models.FieldCondition(key="ingest_run_id",
                                          match=models.MatchValue(value=row["active_ingest_run_id"])),
                ])
            ).count
            assert count > 0
            print(kind, "indexed chunks", count)
            import pymupdf
            with pymupdf.open() as subset:
                # Compare distinct examples. Copying the first page verbatim can
                # legitimately leave the model with no contrast to explain.
                page = subset.new_page()
                page.insert_text((60, 80), "Atomicity in inventory management")
                page.insert_text((60, 110), "Reserve a seat and record the purchase as one transaction.")
                page.insert_text((60, 135), "If payment fails, release the seat and cancel the purchase.")
                page.insert_text((60, 160), "Both changes commit together or neither takes effect.")
                second = await call("POST", endpoint, 201, files={"file": ("Atomicity.pdf", subset.tobytes(), "application/pdf")})
            async with asyncio.timeout(120):
                while True:
                    row = next(r for r in await call("GET", endpoint) if r["id"] == second["id"])
                    assert row["status"] != "error"
                    if row["status"] == "ready":
                        break
                    await asyncio.sleep(1)
            ids = [sid, second["id"]]
            items = await call("POST", path + "/study", json={"mode": "compare", "source_ids": ids})
            assert items and all({r["source_id"] for r in i["references"]} == set(ids) for i in items)
            print("Comparison verified", len(items))
        result = await call("POST", path+"/query", json={"query":question,"source_ids":[sid]})
        if "Generation unavailable" in result["answer"]:
            failures.append(kind + " generation")
        if kind == "pdf":
            async with client.stream("POST", path + "/query/stream",
                                     json={"query": question, "source_ids": [sid]}) as response:
                assert response.status_code == 200
                events = [json.loads(line[6:]) async for line in response.aiter_lines()
                          if line.startswith("data: ")]
            assert events and events[-1]["type"] == "done"
            assert all(event["type"] == "content" for event in events[:-1])
            assert "Generation unavailable" not in "".join(e.get("text", "") for e in events)
            assert any(c["source_id"] == sid and c["page_number"] == 2
                       for e in events for c in e.get("citations", []))
            print(kind, "stream citations", events[-1]["total_citations"])
            from faithfulness import assess
            for mode in ("quiz", "flashcards"):
                items = await call("POST", path + "/study", json={"mode": mode, "source_ids": [sid]})
                assert items and all(i["references"][0]["source_id"] == sid for i in items)
                print(mode, len(items))
                if mode == "flashcards":
                    rating = dict(source_ids=[sid], review_id=items[0]["review_id"], reviews=0, remembered=True)
                    saved = await call("POST", path + "/review", json=rating)
                    assert sum(c["reviews"] for c in saved) == 1
                    assert saved == await call("POST", path + "/study", json={"mode":mode, "source_ids":[sid]})
                    print("Live deck resumed")
            supported = await assess(get_settings(), result["answer"], result["citations"])
            print("Answer supported by returned quotes", supported)
            if not supported:
                failures.append("quote support")
            first = result["citations"][0]
            marker = f"[[cite:{first['marker_id']}]]"
            assert await assess(get_settings(), first["quote"] + " " + marker, [first])
            assert not await assess(get_settings(), "The fee is exactly 700 euros. " + marker, [first])
            assert not await assess(get_settings(), "No claim is supported. [[cite:9999]]", [first])
            print("Checked quote, fabricated amount and invalid marker")
        citations = result["citations"]
        print(kind, "refusal", result["refusal"], "citations", len(citations))
        if result["refusal"] or not any(
            c["source_id"] == sid and c["quote"] and
            (c["page_number"] == 2 and c["bboxes"] if kind == "pdf" else c["start_seconds"] is not None and "v=aircAruvnKk&t=" in c["deep_link"])
            for c in citations
        ):
            failures.append(kind)
    return failures
