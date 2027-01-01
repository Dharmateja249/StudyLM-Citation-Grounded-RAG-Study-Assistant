"""Real PDF ingestion with disposable services. Run via local.py --pdfs."""
import asyncio
from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import boto3
import pymupdf as fitz
from moto import mock_aws
from handout import make_pdf


@contextmanager
def isolated_services():
    bucket = "studylm-qa"
    os.environ.update(QDRANT_URL=":local:", GEMINI_API_KEY="mock-offline",
                      R2_BUCKET_NAME=bucket)
    with TemporaryDirectory() as root, mock_aws():
        from app.services import qdrant_service as q, storage_service as storage
        from app.config import get_settings
        q.LOCAL_QDRANT_DIR = root + "/vectors"
        storage.LOCAL_STORAGE_DIR = root + "/files"
        storage.LOCAL_PAGE_CACHE_DIR = root + "/pages"
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=bucket)
        storage.get_storage_service()._client = s3
        db = q.get_local_qdrant_client()
        try:
            yield
            assert db.count(get_settings().QDRANT_COLLECTION_NAME).count == 0
            assert s3.list_objects_v2(Bucket=bucket)["KeyCount"] == 0
            print("Verified vector and object deletion")
        finally:
            db.close()


def document_folder():
    return Path(os.getenv("STUDYLM_PDF_DIR", "/usr/share/texmf/doc/fonts/lm"))


def documents():
    folder = document_folder()
    for name in ("lm-info.pdf", "tstlmot1.pdf"):
        yield name, (folder / name).read_bytes(), None
    with TemporaryDirectory() as root:
        path = Path(root) / "handout.pdf"
        make_pdf(path)
        with fitz.open(path) as doc, fitz.open() as scan:
            yield path.name, path.read_bytes(), None
            page = scan.new_page()
            yield "blank.pdf", scan.tobytes(), "ERR_NO_TEXT"
            page.insert_image(page.rect, stream=doc[0].get_pixmap().tobytes("png"))
            yield "scan.pdf", scan.tobytes(), None
            doc[0].set_rotation(90)
            yield "rotated.pdf", doc.tobytes(), None
            doc.insert_pdf(scan)
            yield "mixed.pdf", doc.tobytes(), None
            yield "locked.pdf", doc.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256,
                                             user_pw=os.urandom(8).hex()), "ERR_CORRUPT_FILE"
    yield "broken.pdf", b"%PDF-1.4\n%%EOF", "ERR_CORRUPT_FILE"


async def check_documents(client, call, path, other):
    from app.services import qdrant_service as q
    from app.config import get_settings
    from app.services.embedding_service import get_embedding_service
    from app.services.citation_service import get_citation_service
    failures = []
    endpoint = path + "/sources"
    for name, data, error in documents():
        print("Uploading", name, len(data))
        src = await call("POST", endpoint, 201, files={"file": (name, data, "application/pdf")})
        sid = src["id"]
        async with asyncio.timeout(60):
            while True:
                rows = await call("GET", endpoint)
                row = next(r for r in rows if r["id"] == sid)
                if row["status"] in ("ready", "error"):
                    break
                await asyncio.sleep(.25)
        print(name, row["status"], row.get("page_count"), row.get("error_code"))
        if error:
            if row["status"] != "error" or row["error_code"] != error:
                failures.append(name)
            continue
        assert row["status"] == "ready", row.get("error_message")
        with fitz.open(stream=data, filetype="pdf") as doc:
            assert len(doc) == row["page_count"]
        base = "/sources/" + sid
        await call("GET", base + "/stream", 404, headers=other)
        partial = await client.get(base + "/stream", headers={"Range": "bytes=0-63"})
        assert not partial.headers.get("content-encoding")
        assert partial.status_code == 206 and partial.content == data[:64], partial.status_code
        image = await client.get(base + "/pages/1/render?dpi=72")
        assert image.content.startswith(b"\x89PNG"), image.status_code
        args = dict(client=q.get_local_qdrant_client(), collection_name=get_settings().QDRANT_COLLECTION_NAME,
                    notebook_id=path.split("/")[-1], active_run_ids=[row["active_ingest_run_id"]])
        points = q.execute_tenant_retrieval(user_id=row["user_id"], **args)
        assert points and all(p.payload["source_id"] == sid for p in points)
        payload = points[0].payload
        vector, = await get_embedding_service().embed_documents([payload["text"]])
        hits = q.execute_tenant_retrieval(user_id=row["user_id"], query_vector=vector, **args)
        assert hits and hits[0].score > .99
        sentence_id = payload["sentences"][0]["sentence_id"]
        _, citations = get_citation_service().resolve_citations(f"[[cite:C1#{sentence_id}]]", [payload])
        citation, = citations
        assert citation.source_id == sid and citation.page_number == payload["page_number"]
        assert citation.bboxes and citation.quote in payload["text"]
        if name == "handout.pdf":
            await verify_unsupported(client, call, path, sid)
            from pool_check import verify_provider_wait
            await verify_provider_wait(client, path, sid)
        if name == "scan.pdf":
            assert "atomicity" in payload["text"].lower()
            body = {"mode": "quiz", "source_ids": [sid]}
            await call("POST", path + "/study", 404, headers=other, json=body)
            await call("POST", path + "/study", 422, json=dict(body, mode="compare"))
            from reviews import verify_reviews
            await verify_reviews(call, path, sid, other)
        assert not q.execute_tenant_retrieval(user_id="another-user", **args)
    assert not failures, failures


async def verify_unsupported(client, call, path, sid):
    from unittest.mock import patch
    from app.services.answer_service import NO_SUPPORT

    async def invalid(*args, **kwargs):
        yield "Invented claim. [[cite:C999#s0]]"

    with patch("app.routers.query.generate", invalid):
        for question in ("What is atomicity?", "Which year was atomicity invented?"):
            body = dict(query=question, source_ids=[sid])
            result = await call("POST", path + "/query", json=body)
            assert result["refusal"] and not result["citations"]
            stream = await client.post(path + "/query/stream", json=body)
            assert stream.status_code == 200
            assert "event: refusal" in stream.text and "event: content" not in stream.text
            assert "Invented claim" not in stream.text and "event: done" in stream.text
            if question.startswith("What"):
                assert result["answer"] == NO_SUPPORT and NO_SUPPORT in stream.text
            else:
                assert result["answer"] != NO_SUPPORT and NO_SUPPORT not in stream.text
    print("Verified invalid citations and absent year on JSON and SSE")

    async def embellished(settings, prompt, passage, *, stream):
        sentence = next(s for s in passage["sentences"] if "durable storage" in s["text"])
        yield "The commit record goes to durable storage with a 700 euro fee [[cite:C1#"
        yield sentence["sentence_id"] + "]]. This is always guaranteed."

    with patch("app.routers.query.generate", embellished):
        body = dict(query="Where must the commit record be flushed?", source_ids=[sid])
        result = await call("POST", path + "/query", json=body)
        assert not result["refusal"] and len(result["citations"]) == 1
        ref = result["citations"][0]
        assert ref["page_number"] == 2 and "durable storage" in ref["quote"]
        assert result["answer"] == ref["quote"].strip() + " [[cite:1]]"
        stream = await client.post(path + "/query/stream", json=body)
        assert stream.status_code == 200 and "event: done" in stream.text
        assert not stream.headers.get("content-encoding")
        assert "700 euro" not in stream.text and "always guaranteed" not in stream.text
        assert "durable storage" in stream.text and "[[cite:1]]" in stream.text
    print("Verified fact correction on JSON and SSE with injected unsupported prose")

    async def invented_price(settings, prompt, passage, *, stream):
        sid0 = passage["sentences"][0]["sentence_id"]
        yield f"Atomicity is a transaction property [[cite:C1#{sid0}]]. "
        yield "Every transfer costs $700. "
        yield f"[[cite:C1#{sid0}]]"

    with patch("app.routers.query.generate", invented_price):
        body = dict(query="What is atomicity?", source_ids=[sid])
        result = await call("POST", path + "/query", json=body)
        assert result["refusal"] and result["answer"] == NO_SUPPORT
        stream = await client.post(path + "/query/stream", json=body)
        assert stream.status_code == 200 and "event: done" in stream.text
        assert "event: refusal" in stream.text and "$700" not in stream.text
    print("Verified unsupported amount after a valid marker on JSON and SSE")
