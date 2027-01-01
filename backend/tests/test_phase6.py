import pytest

from app.services.answer_service import require_citation
from app.services.rerank_service import supports_query, get_rerank_service


@pytest.mark.parametrize("question, text, expected", [
    ("How many samples?", "The trial collected samples.", False),
    ("How many samples?", "We used 64 samples.", True),
    ("Which year was it published?", "Published in March.", False),
    ("Which year was it published?", "Published in 2018.", True),
    ("What URL is available?", "The portal is online.", False),
    ("What URL is available?", "Visit https://example.org", True),
    ("Which sensor did we use in 2022?", "We used a sensor in 2023.", False),
    ("How much did it cost?", "Cost varies by site.", False),
    ("How much did it cost?", "The cost was 12 euros.", True),
    ("What is a lens?", "", False),
])
def test_request_type(question, text, expected):
    assert supports_query(question, {"text": text, "dense_score": .98}, .4) is expected


def test_production_evidence():
    assert get_rerank_service().check_evidence


@pytest.mark.asyncio
@pytest.mark.parametrize("cited", [False, True])
async def test_sse_withholds_unsupported_intro(cited):
    async def events():
        yield dict(type="content", text="Claim.", citations=[])
        if cited:
            yield dict(type="content", text="[[cite:1]]", citations=[{"marker_id": 1}])
        yield dict(type="done", total_citations=int(cited))
    response = [e async for e in require_citation(events())]
    assert [e["type"] for e in response] == (["content", "content", "done"] if cited else ["refusal", "done"])
    assert ("Claim." in str(response)) == cited


@pytest.mark.parametrize("text,expected", [
    ("A 2024 survey [[cite:1]]. It cost $40 [[cite:2]].", True),
    ("It cost $40 [[cite:1]]. A 2024 survey [[cite:2]].", False),
    ("A 2024 survey [[cite:1]]. It cost $400 [[cite:2]].", False),
    ("It cost €40 [[cite:2]].", False),
    ("The result was 42% [[cite:2]].", False),
    ("Reported in 2024 [[cite:1]]. A later fee was 700 euros.", None),
    ("1. First point [[cite:1]].", True),
])
def test_figures_need_their_own_evidence(text, expected):
    from app.services.answer_service import figures_supported
    assert figures_supported(text, {1: "Survey published in 2024.", 2: "Price $40."}) is expected


@pytest.mark.asyncio
@pytest.mark.parametrize("tail,allowed", [
    ("[[cite:1]]", True), ("[[cite:2]]", False), ("", False),
])
async def test_no_unverified_streamed_amount(tail, allowed):
    from app.services.answer_service import guard_figures

    async def events():
        yield dict(type="content", text="Costs [[cite:1]]. Dates [[cite:2]].", citations=[
            {"marker_id": 1, "quote": "Price $40."}, {"marker_id": 2, "quote": "In 2024."}])
        yield dict(type="content", text="The price is $40.", citations=[])
        if tail:
            yield dict(type="content", text=tail, citations=[])
        yield dict(type="done", total_citations=2)

    result = [event async for event in guard_figures(events())]
    assert result[-1]["type"] == "done"
    assert ("$40" in "".join(e.get("text", "") for e in result)) == allowed
    assert (result[-2]["type"] == "refusal") != allowed
