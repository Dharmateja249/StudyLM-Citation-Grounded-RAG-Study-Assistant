"""Verify publication fails closed when the configured vector store is down."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services import qdrant_service as vectors


def test_unavailable_primary_does_not_publish_to_mirror(monkeypatch):
    primary, mirror = Mock(), Mock()
    primary.upsert.side_effect = ConnectionError("unavailable")
    monkeypatch.setattr(vectors, "get_settings", lambda: SimpleNamespace(ENVIRONMENT="production"))
    monkeypatch.setattr(vectors, "get_local_qdrant_client", lambda: mirror)
    with pytest.raises(ConnectionError):
        vectors.upsert_chunk_points(primary, "qa", [Mock()])
    mirror.upsert.assert_not_called()


def test_only_transient_ingestion_failures_retry():
    from app.tasks.ingestion_tasks import (
        CorruptPDFError, IngestionRetryStrategy, NoSearchableTextError,
    )

    strategy = IngestionRetryStrategy(max_attempts=3, wait=5)
    job = SimpleNamespace(attempts=1)
    for failure in (CorruptPDFError("invalid"), NoSearchableTextError()):
        assert strategy.get_retry_decision(exception=failure, job=job) is None
    assert strategy.get_retry_decision(exception=ConnectionError(), job=job) is not None
