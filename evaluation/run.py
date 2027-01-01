"""Fixed-corpus retrieval benchmark. No generated answers or hosted providers."""
import argparse
import csv
import hashlib
import json
import os
import time
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
from app.services.rerank_service import RerankService
from app.services.citation_service import get_citation_service

base = Path(__file__).parent
cache = Path(os.environ.get("MINILM_CACHE", "/tmp/minilm"))
cache.mkdir(parents=True, exist_ok=True)


def asset(name, checksum):
    path = cache / Path(name).name
    if not path.exists():
        url = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/main/"
        with urlopen(url + name, timeout=120) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != checksum:
            raise ValueError(name)
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != checksum:
        raise ValueError(name)
    return str(path)


tok = Tokenizer.from_file(asset("tokenizer.json", "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037"))
tok.no_padding()  # Single sequences: exclude exported padding from mean pooling.
assert 0 not in tok.encode("test").ids
options = ort.SessionOptions()
options.intra_op_num_threads = 1
encoder = ort.InferenceSession(asset("onnx/model_quint8_avx2.onnx",
    "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21"), options)


def vector(text):
    ids = np.array([tok.encode(text).ids], dtype=np.int64)
    hidden = encoder.run(None, dict(input_ids=ids, attention_mask=np.ones_like(ids),
                                    token_type_ids=np.zeros_like(ids)))[0]
    pooled = hidden.mean(axis=1)[0]
    return pooled / np.linalg.norm(pooled)


parser = argparse.ArgumentParser()
split = parser.add_mutually_exclusive_group()
split.add_argument("--transfer", action="store_true")
split.add_argument("--validation", action="store_true", help="Evaluate the independent second reader")
parser.add_argument("--output", type=Path)
args = parser.parse_args()
reader, negatives, output = (
    ("validation.tsv", "validation_unknown.txt", "validation_results.json") if args.validation
    else ("reader.tsv", "unknown.txt", "results.json")
)
if args.transfer:
    output = "transfer_results.json"
    docs = list(csv.DictReader((base / "transfer.psv").read_text().splitlines(), delimiter="|"))
    questions = [(doc[k], n if k in ("direct", "paraphrase") else None)
                 for n, doc in enumerate(docs) for k in ("direct", "paraphrase", "missing", "unrelated")]
else:
    docs = list(csv.DictReader((base / reader).read_text().splitlines(), delimiter="\t"))
    questions = [(doc[k], n) for n, doc in enumerate(docs) for k in ("direct", "paraphrase")]
    questions.extend((q, None) for q in (base / negatives).read_text().splitlines())
answerable = sum(label is not None for _, label in questions)
assert len(questions) == len(set(q for q, _ in questions)) == (160 if args.transfer else 50)
assert answerable == (80 if args.transfer else 40)
assert len(set(d["passage"] for d in docs)) == len(docs)
matrix = np.stack([vector(doc["passage"]) for doc in docs])
ranker = RerankService(refusal_threshold=.40)
assert ranker._get_ranker() is not None


def fail_fallback(*args):
    raise RuntimeError("FlashRank unavailable")


ranker._fallback_fusion = fail_fallback
results = {}
for method in (("evidence_check",) if args.transfer else ("dense", "hybrid", "evidence_check")):
    ranker.check_evidence = method == "evidence_check"
    hits = correct = issued = refused = missed = 0
    latency, rows = [], []
    for q, gold in questions:
        start = time.perf_counter()
        scores = matrix @ vector(q)
        candidates = [dict(source_id="reader", page_number=int(i)+1, text=docs[i]["passage"],
                           dense_score=float(scores[i]), source_type="pdf",
                           sentences=[{"sentence_id":"s0", "text":docs[i]["passage"]}])
                      for i in np.argsort(-scores)[:10]]
        if method != "dense":
            top, decline = ranker._sync_rerank(q, candidates, 5)
        else:
            top, decline = candidates[:5], candidates[0]["dense_score"] < .40
        latency.append((time.perf_counter()-start)*1000)
        pages = [p["page_number"] for p in top]
        expected = None if gold is None else gold+1
        hits += expected in pages
        refused += int(gold is None and decline)
        missed += int(gold is not None and decline)
        cited = None
        if not decline:
            _, refs = get_citation_service().resolve_citations(top[0]["text"]+" [[cite:1]]", top)
            cited = refs[0].page_number
            issued += 1
            correct += cited == expected
        rows.append(dict(question=q, expected=expected, cited=cited, top5=pages))
    metrics = dict(recall_at_5=hits/answerable, citation_precision=round(correct/max(1, issued), 4),
                   correct_citations=correct, issued=issued, unknown_refused=refused,
                   answerable_refused=missed, p95_ms=round(float(np.percentile(latency, 95)), 2))
    print(method, metrics)
    results[method] = dict(metrics=metrics, rows=rows)
(args.output or base / output).write_text(json.dumps(results, indent=2)+"\n")
