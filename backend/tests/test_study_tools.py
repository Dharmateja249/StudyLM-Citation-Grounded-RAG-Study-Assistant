import pytest
from app.services.study_service import Deck, Item, resolve


def generate(mode="quiz", **changes):
    data = dict(question="Which property?", answer="Atomicity", explanation="All or nothing",
                choices=["Atomicity", "Consistency", "Isolation", "Durability"] if mode == "quiz" else [],
                evidence_ids=[1])
    evidence = {1: {"source_id": "a"}, 2: {"source_id": "b"}, 3: {"source_id": "a"}}
    return resolve(Deck(items=[Item(**(data | changes))]), mode, evidence)


@pytest.mark.parametrize("changes", [
    {"choices": ["Atomicity"] * 4}, {"answer": "unknown"}, {"evidence_ids": []},
    {"evidence_ids": [0]}, {"explanation": " "}, {"question": ""},
])
def test_invalid_quiz(changes):
    with pytest.raises(ValueError):
        generate(**changes)


def test_compare_distinct_documents():
    with pytest.raises(ValueError):
        generate("compare", evidence_ids=[1, 3])
    assert len(generate("compare", evidence_ids=[1, 2])[0]["references"]) == 2


@pytest.mark.parametrize("mode", ["quiz", "flashcards"])
def test_server_references(mode):
    assert generate(mode)[0]["references"] == [{"source_id": "a"}]


def test_prompt_groups_excerpts_without_exposing_internal_ids():
    import json
    from app.services.study_service import study_prompt
    evidence = {
        i: dict(source_id=key, title="Same title", quote=f"Excerpt {i}")
        for i, key in enumerate(["internal-a", "internal-b", "internal-a"], 1)
    }
    prompt = study_prompt("compare", evidence)
    assert "internal-" not in prompt
    groups = json.loads(prompt.split("\n", 1)[1])
    assert [[e["id"] for e in g["excerpts"]] for g in groups] == [[1, 3], [2]]
