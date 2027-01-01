"""Regression tests for evidence strength across ranking paths."""
import pytest

from app.services.rerank_service import RerankService


@pytest.mark.parametrize("fallback", [True, False])
def test_incidental_word_is_not_sufficient_evidence(monkeypatch, fallback):
    ranker = RerankService(refusal_threshold=0.4, check_evidence=True)
    if fallback:
        monkeypatch.setattr(ranker, "_get_ranker", lambda: None)
    else:
        class WeakRanker:
            def rerank(self, request):
                return [{"id": "0", "score": 0.01}]
        monkeypatch.setattr(ranker, "_get_ranker", WeakRanker)
    results, refused = ranker._sync_rerank(
        "What is the maximum allowed connection count?",
        [{"text": "A connection transports bytes.", "dense_score": 0.15}], 1,
    )
    assert refused
    assert results[0]["bm25_score"] == 1.0


def test_identifier_and_repeated_words(monkeypatch):
    ranker = RerankService(refusal_threshold=0.4, check_evidence=True)
    monkeypatch.setattr(ranker, "_get_ranker", lambda: None)
    top, refused = ranker._sync_rerank(
        "Explain retry_limit retry_limit",
        [{"text": "retry_limit caps attempts.", "dense_score": .2}], 1,
    )
    assert top[0]["bm25_score"] == 1
    assert not refused
