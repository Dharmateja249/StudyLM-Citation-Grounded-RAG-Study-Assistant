"""Check retrieval regression rows. Never score generated prose here."""
import json
import sys
from pathlib import Path


def check(rows, transfer=False):
    gold = [r for r in rows if r["expected"] is not None]
    unknown = [r for r in rows if r["expected"] is None]
    issued = [r for r in rows if r["cited"] is not None]
    correct = sum(r["expected"] == r["cited"] for r in issued)
    hits = sum(r["expected"] in r["top5"][:5] for r in gold)
    refused = sum(r["cited"] is None for r in unknown)
    positive, negative = (80, 80) if transfer else (40, 10)
    if (len(gold), len(unknown), len({r["question"] for r in rows})) != (positive, negative, positive + negative):
        raise ValueError("Invalid regression set size or duplicate questions")
    min_correct = 70 if transfer else 33
    if (hits / positive < .95 or correct < min_correct or
            correct / max(1, len(issued)) < .93 or refused / negative < .90):
        raise ValueError(f"Retrieval regression: hits={hits}, correct={correct}/{len(issued)}, refused={refused}")
    print(f"Validation passed: recall {hits}/{positive}, citation precision {correct}/{len(issued)}, refusals {refused}/{negative}")


if __name__ == "__main__":
    check(json.loads(Path(sys.argv[1]).read_text())["evidence_check"]["rows"], transfer="--transfer" in sys.argv[2:])
