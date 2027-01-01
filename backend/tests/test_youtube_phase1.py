from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.routers.query import _attach_video_ids
from app.services.citation_service import get_citation_service
from app.services.youtube_service import YouTubeMetadataUnavailableError, YouTubeService


@pytest.mark.asyncio
async def test_missing_metadata_cannot_be_moderated_using_user_title(monkeypatch):
    monkeypatch.setattr(httpx.AsyncClient, "get", AsyncMock(side_effect=httpx.ProxyError("offline")))
    with pytest.raises(YouTubeMetadataUnavailableError):
        await YouTubeService().get_video_metadata("aircAruvnKk", title="Math course lecture")


def test_timestamp_link_preserves_internal_id_and_uses_external_video_id():
    source = SimpleNamespace(id="row-123", source_type="youtube",
                             storage_key_or_url="https://www.youtube.com/watch?v=aircAruvnKk")
    chunks = [dict(source_id=source.id, source_type="youtube", start_seconds=9.0,
                   sentences=[dict(sentence_id="s4", text="A neuron.", start_seconds=42.7)])]
    _attach_video_ids(chunks, [source])
    lookup = get_citation_service().build_citation_map(chunks)
    assert lookup["C1#s4"]["source_id"] == source.id
    assert lookup["C1#s4"]["deep_link"].endswith("v=aircAruvnKk&t=42s")


def test_legacy_completed_video_without_run_is_reported_as_unindexed():
    from app.models import Source, SourceRead

    row = Source(user_id="a", notebook_id="n", title="Legacy video", source_type="youtube",
                 storage_key_or_url="https://youtu.be/aircAruvnKk", status="completed")
    response = SourceRead.model_validate(row)
    assert response.status == "error" and response.error_code == "ERR_YT_NOT_INDEXED"
    assert row.status == "completed" and row.error_code is None
    row.status = "ready"
    row.active_ingest_run_id = "run"
    assert SourceRead.model_validate(row).status == "ready"
