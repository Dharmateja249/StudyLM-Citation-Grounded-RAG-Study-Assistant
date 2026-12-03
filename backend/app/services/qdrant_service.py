"""
Qdrant Vector Database Retrieval and Multi-Tenant Isolation Service.

Enforces strict tenant boundaries at the database query layer:
All queries against Qdrant collections MUST include a filter matching
the current user's ID (`user_id == current_user.id`) and optionally
scoped to active ingest runs (`ingest_run_id in active_run_ids`) and
notebook (`notebook_id == notebook_id`).
"""

import logging
import os
from typing import List, Optional, Any
from qdrant_client import QdrantClient
from qdrant_client.http import models

from app.config import get_settings

logger = logging.getLogger("studylm.qdrant_service")

LOCAL_QDRANT_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "data", "qdrant")
)
_local_qdrant_client: Optional[QdrantClient] = None


def get_local_qdrant_client() -> QdrantClient:
    global _local_qdrant_client
    if _local_qdrant_client is None:
        os.makedirs(LOCAL_QDRANT_DIR, exist_ok=True)
        _local_qdrant_client = QdrantClient(path=LOCAL_QDRANT_DIR)
        settings = get_settings()
        try:
            collections = [c.name for c in _local_qdrant_client.get_collections().collections]
            if settings.QDRANT_COLLECTION_NAME not in collections:
                _local_qdrant_client.create_collection(
                    collection_name=settings.QDRANT_COLLECTION_NAME,
                    vectors_config=models.VectorParams(size=768, distance=models.Distance.COSINE),
                )
        except Exception as e:
            logger.warning(f"Error checking local Qdrant collection: {e}")
    return _local_qdrant_client


def get_qdrant_client(url: Optional[str] = None, api_key: Optional[str] = None) -> QdrantClient:
    """
    Initializes and returns a QdrantClient instance using application settings
    or provided overrides. Falls back to embedded local Qdrant on local/memory endpoints.
    """
    settings = get_settings()
    endpoint = url or settings.QDRANT_URL
    key = api_key if api_key is not None else settings.QDRANT_API_KEY
    if endpoint == ":memory:":
        return QdrantClient(":memory:")
    if endpoint in (":local:", "local") or endpoint.startswith("./") or endpoint.startswith("/"):
        return get_local_qdrant_client()
    try:
        return QdrantClient(url=endpoint, api_key=key, timeout=10.0)
    except Exception as exc:
        logger.warning(f"Remote QdrantClient initialization warning ({exc}); local fallback ready.")
        return get_local_qdrant_client()


def build_tenant_filter(
    user_id: str,
    active_run_ids: Optional[List[str]] = None,
    notebook_id: Optional[str] = None,
) -> models.Filter:
    """
    Constructs an authentic Qdrant models.Filter enforcing strict tenant isolation.

    Guarantees:
    - `user_id` clause is unconditionally present in the `must` filter.
    - If `active_run_ids` is provided:
        - Non-empty: matches any ingest_run_id in active_run_ids.
        - Empty: matches a non-existent run ID so 0 chunks are retrieved.
    - If `notebook_id` is provided: scopes retrieval to the specified notebook.
    """
    if not user_id:
        raise ValueError("user_id is required to construct a tenant-isolated filter")

    must_conditions: List[models.FieldCondition] = [
        models.FieldCondition(
            key="user_id",
            match=models.MatchValue(value=user_id),
        )
    ]

    if active_run_ids is not None:
        if len(active_run_ids) > 0:
            must_conditions.append(
                models.FieldCondition(
                    key="ingest_run_id",
                    match=models.MatchAny(any=active_run_ids),
                )
            )
        else:
            # Empty active runs means no active chunks should match
            must_conditions.append(
                models.FieldCondition(
                    key="ingest_run_id",
                    match=models.MatchValue(value="__NO_ACTIVE_RUNS__"),
                )
            )

    if notebook_id:
        must_conditions.append(
            models.FieldCondition(
                key="notebook_id",
                match=models.MatchValue(value=notebook_id),
            )
        )

    return models.Filter(must=must_conditions)


def execute_tenant_retrieval(
    client: QdrantClient,
    collection_name: str,
    user_id: str,
    query_vector: Optional[List[float]] = None,
    active_run_ids: Optional[List[str]] = None,
    notebook_id: Optional[str] = None,
    limit: int = 10,
    score_threshold: Optional[float] = None,
) -> List[Any]:
    """
    Executes a vector search or point scroll against Qdrant strictly scoped
    by the tenant filter with local embedded Qdrant fallback.
    """
    tenant_filter = build_tenant_filter(
        user_id=user_id,
        active_run_ids=active_run_ids,
        notebook_id=notebook_id,
    )

    def _query(c: Any):
        if query_vector is not None:
            if hasattr(c, "query_points"):
                response = c.query_points(
                    collection_name=collection_name,
                    query=query_vector,
                    query_filter=tenant_filter,
                    limit=limit,
                    score_threshold=score_threshold,
                    with_payload=True,
                )
                return response.points
            else:
                return c.search(
                    collection_name=collection_name,
                    query_vector=query_vector,
                    query_filter=tenant_filter,
                    limit=limit,
                    score_threshold=score_threshold,
                    with_payload=True,
                )
        else:
            records, _ = c.scroll(
                collection_name=collection_name,
                scroll_filter=tenant_filter,
                limit=limit,
                with_payload=True,
                with_vectors=False,
            )
            return records

    def _scroll(c: Any):
        try:
            records, _ = c.scroll(
                collection_name=collection_name,
                scroll_filter=tenant_filter,
                limit=limit,
                with_payload=True,
                with_vectors=False,
            )
            return records or []
        except Exception:
            return []

    pts = []
    try:
        pts = _query(client)
        if pts:
            return pts
    except Exception as exc:
        logger.warning(f"Primary Qdrant query encountered error ({exc}); attempting local fallback.")

    # Try scroll on client if vector query was empty or failed
    try:
        pts = _scroll(client)
        if pts:
            return pts
    except Exception:
        pass

    # Local fallback
    try:
        local_c = get_local_qdrant_client()
        pts = _query(local_c)
        if pts:
            return pts
        # If vector search yielded 0 points on local_c, scroll fallback
        pts = _scroll(local_c)
        if pts:
            return pts
    except Exception as local_exc:
        logger.warning(f"Local Qdrant query also yielded no results or error: {local_exc}")

    return []


def upsert_chunk_points(
    client: QdrantClient,
    collection_name: str,
    points: List[models.PointStruct],
) -> None:
    """
    Upserts document chunk points into local embedded Qdrant and target client.
    """
    # 1. Mirror points into local embedded Qdrant for offline / fallback resilience
    try:
        local_c = get_local_qdrant_client()
        local_c.upsert(
            collection_name=collection_name,
            points=points,
            wait=True,
        )
    except Exception as local_exc:
        logger.warning(f"Local Qdrant upsert mirror error: {local_exc}")

    # 2. Upsert to primary client
    try:
        client.upsert(
            collection_name=collection_name,
            points=points,
            wait=True,
        )
    except Exception as exc:
        logger.warning(f"Primary Qdrant upsert encountered error ({exc}); local mirror preserved.")
        if get_settings().ENVIRONMENT == "testing":
            raise


def delete_tenant_vectors(
    client: QdrantClient,
    collection_name: str,
    user_id: str,
    notebook_id: Optional[str] = None,
    source_id: Optional[str] = None,
    ingest_run_id: Optional[str] = None,
    raise_on_primary_error: bool = False,
) -> None:
    """
    Deletes points strictly scoped to a tenant from both primary and local embedded Qdrant.
    """
    must_conditions = [
        models.FieldCondition(
            key="user_id",
            match=models.MatchValue(value=user_id),
        )
    ]
    if notebook_id:
        must_conditions.append(
            models.FieldCondition(
                key="notebook_id",
                match=models.MatchValue(value=notebook_id),
            )
        )
    if source_id:
        must_conditions.append(
            models.FieldCondition(
                key="source_id",
                match=models.MatchValue(value=source_id),
            )
        )
    if ingest_run_id:
        must_conditions.append(
            models.FieldCondition(
                key="ingest_run_id",
                match=models.MatchValue(value=ingest_run_id),
            )
        )

    delete_filter = models.Filter(must=must_conditions)
    selector = models.FilterSelector(filter=delete_filter)

    try:
        local_c = get_local_qdrant_client()
        local_c.delete(collection_name=collection_name, points_selector=selector, wait=True)
    except Exception as e:
        logger.warning(f"Local Qdrant delete error: {e}")

    try:
        client.delete(
            collection_name=collection_name,
            points_selector=selector,
            wait=True,
        )
    except Exception as exc:
        logger.warning(f"Primary Qdrant delete error: {exc}")
        if raise_on_primary_error:
            raise
