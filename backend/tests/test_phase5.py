from types import SimpleNamespace
from unittest.mock import Mock

from app import telemetry
from app.services import review


def test_scope_and_version():
    a = SimpleNamespace(id="a", user_id="u", notebook_id="n", active_ingest_run_id="1", title="a")
    b = SimpleNamespace(id="b", user_id="u", notebook_id="n", active_ingest_run_id="2", title="b")
    key, version = review.selection([a, b])
    assert (key, version) == review.selection([b, a])
    a.active_ingest_run_id = "3"
    other, changed = review.selection([a, b])
    assert key == other and version != changed
    a.user_id = "another"
    assert review.selection([a, b])[0] != key


def test_expiry(monkeypatch):
    from collections import OrderedDict
    monkeypatch.setattr(review, "_cache", OrderedDict())
    clock = Mock(return_value=1)
    monkeypatch.setattr(review, "time", SimpleNamespace(monotonic=clock))
    for i in range(65):
        review.cached(i, [i])
    assert review.cached(0) is None
    assert review.cached(64) == [64]
    clock.return_value = 301
    assert review.cached(64) is None


def test_price_estimate(monkeypatch):
    for name in ("_tokens", "_attempts", "_cost"):
        monkeypatch.setattr(telemetry, name, Mock())
    usage = SimpleNamespace(prompt_token_count=10, candidates_token_count=3, thoughts_token_count=2)
    monkeypatch.setenv("STUDYLM_USD_PER_MILLION", '{"fixture":{"input":1,"output":4}}')
    telemetry.generation("quiz", "response", usage, model="unknown")
    telemetry._cost.add.assert_not_called()
    telemetry.generation("quiz", "response", usage, model="fixture")
    assert [c.args[0] for c in telemetry._cost.add.call_args_list] == [10e-6, 12e-6, 8e-6]
