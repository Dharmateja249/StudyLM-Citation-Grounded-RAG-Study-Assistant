"""Disk cache isolation and simulated object store outage."""
from pathlib import Path
from unittest.mock import Mock

import pytest
from botocore.exceptions import EndpointConnectionError

from app.services import storage_service as storage


def test_purge(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL_PAGE_CACHE_DIR", str(tmp_path))
    files = []
    for user, run in [("alpha", "old"), ("alpha", "new"), ("bravo", "new")]:
        path = Path(storage.get_page_cache_path(user, "source", 1, 96, run))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"page")
        files.append(path)
    assert len(set(files)) == 3
    storage.purge_source_page_cache("alpha", "source")
    assert [p.exists() for p in files] == [False, False, True]


@pytest.mark.asyncio
async def test_outage(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "LOCAL_STORAGE_DIR", str(tmp_path))
    remote = Mock()
    remote.put_object.side_effect = EndpointConnectionError(endpoint_url="http://localhost")
    svc = storage.StorageService(settings=Mock(ENVIRONMENT="production", R2_BUCKET_NAME="qa"),
                                 client=remote)
    key = "alpha/book/source/test.pdf"
    with pytest.raises(storage.StorageServiceError):
        await svc.upload_file(b"fixture", key)
    remote.put_object.assert_called_once()
    assert list(tmp_path.rglob("*")) == []

    remote.put_object.side_effect = None
    assert await svc.upload_file(b"retry", key) == key
    assert await svc.get_file_bytes(key) == b"retry"
    remote.get_object.assert_not_called()
