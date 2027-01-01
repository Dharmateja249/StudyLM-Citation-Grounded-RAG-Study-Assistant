"""BM25 page retrieval and opt-in Gemini evaluation on public and synthetic PDFs."""
import argparse
import asyncio
import os
import re
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory

from app.services.chunking_service import chunk_document_pages
from app.services.pdf_service import extract_pdf_pages_sync
from app.services.rerank_service import BM25Scorer
from handout import make_pdf

# Physical page, expected answer fragment, question. Never send labels to the model.
CASES = [
    ("lm", 2, "1993", "In what year was the Unicode standard ISO/IEC 10646 published?"),
    ("lm", 2, "Poland", "In which country was the 2002 Bachotek meeting held?"),
    ("lm", 2, "256", "How many characters per font does the 8-bit paradigm allow?"),
    ("lm", 4, "dlig", "Does the OpenType Layout features list for DFLT include dlig?"),
    ("lm", 6, "lmb10", "What short identifier corresponds to LMRomanDemi10-Regular?"),
    ("lm", 7, "lmssbx10", "Which short identifier corresponds to LMSans10-Bold?"),
    ("tx", 1, "40", "How much is debited from account A in the example?"),
    ("tx", 2, "durable storage", "Where must the commit record be flushed?"),
    ("tx", None, None, "What is the bank transfer fee in euros?"),
    ("lm", None, None, "What was the exact attendance at the Bachotek meeting?"),
    ("lm", 2, "ogonek", "Which missing accent was used in Polish, Lithuanian and Navaho?"),
    ("lm", 6, "lmbo10", "Which identifier is listed for LMRomanDemi10-Oblique?"),
    ("tx", 1, "roll back", "What should happen to the debit if the credit fails?"),
    ("tx", 2, "write-ahead log", "Where should the transfer changes be recorded?"),
    ("tx", None, None, "Which bank processed the example transfer?"),
    ("lm", None, None, "How many tickets were sold at the Bachotek meeting?"),
]


def norm(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def corpus():
    pages, chunks = {}, []
    with TemporaryDirectory() as tmp:
        tx = Path(tmp) / "transactions.pdf"
        make_pdf(tx)
        lm = Path(os.getenv("STUDYLM_PDF_DIR", "/usr/share/texmf/doc/fonts/lm")) / "lm-info.pdf"
        for key, path in (("lm", lm), ("tx", tx)):
            data = extract_pdf_pages_sync(path.read_bytes())
            pages.update({(key, p.page_number): norm(p.text) for p in data})
            chunks.extend(c.model_dump() for c in chunk_document_pages(
                data, key, "bench", "local", key, 0, "none", path.name))
    return pages, chunks


async def evaluate(settings, passages, query, pages, source, page, term):
    from app.routers.query import prompt_sanitizer, _build_grounded_prompt
    from app.services.answer_service import generate, is_fact_lookup, resolve_fact
    from app.services.citation_service import get_citation_service
    from faithfulness import assess

    context = [prompt_sanitizer.format_source_prompt_chunk(
        alias=f"C{i}", title=p["source_title"], page=p["page_number"],
        text=p["text"], sentences=p["sentences"]) for i, p in enumerate(passages, 1)]
    prompt = _build_grounded_prompt(query, context, [], "question", None)
    raw = "".join([s async for s in generate(settings, prompt, passages[0], stream=False)])
    if not raw.strip() or "Generation unavailable" in raw:
        raise RuntimeError("Generation unavailable")
    if is_fact_lookup(query, "question", None):
        answer, refs = resolve_fact(query, raw, get_citation_service(), passages)
    else:
        answer, refs = get_citation_service().resolve_citations(raw, passages)
    if page is None:
        print("would_refuse", not refs)
        return not refs
    valid = sum(bool(c.quote and norm(c.quote) and norm(c.quote) in
                     pages.get((c.source_id, c.page_number), "") and c.bboxes) for c in refs)
    target = any((c.source_id, c.page_number) == (source, page) and
                 norm(term) in norm(c.quote or "") for c in refs)
    found = bool(re.search(r"(?<!\w)" + re.escape(norm(term)) + r"(?!\w)", norm(answer)))
    print("page_quotes", valid, "/", len(refs), "target", target, "answer_fragment", found)
    supported = bool(refs) and await assess(settings, answer, [c.model_dump() for c in refs])
    return valid == len(refs) and target and found and supported


async def main(live, cases, interval):
    pages, chunks = corpus()
    print("pages", len(pages), "chunks", len(chunks))
    if live:
        from app.config import get_settings
        settings = get_settings()
        if not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY.startswith("mock-") or settings.ENVIRONMENT == "testing":
            raise SystemExit("Live Gemini configuration required")
        print("model", settings.GEMINI_GENERATION_MODEL)
    ranks, results = [], []
    for i, (source, page, term, query) in enumerate(CASES, 1):
        scores = BM25Scorer().score_documents(query, [c["text"] for c in chunks])
        ordered = [chunks[j] for j in sorted(range(len(scores)), key=scores.__getitem__, reverse=True)
                   if scores[j] > 0]
        print("case", i, end=" ")
        if page:
            assert norm(term) in pages[source, page], "Check benchmark PDF edition"
            rank = next((n for n, c in enumerate(ordered, 1) if
                         (c["source_id"], c["page_number"]) == (source, page)
                         and norm(term) in norm(c["text"])), None)
            ranks.append(rank)
            print("evidence_rank", rank)
        else:
            print("negative control")
        if live and i in cases:
            if results:
                await asyncio.sleep(interval)
            try:
                results.append(await evaluate(settings, ordered[:3], query, pages, source, page, term))
            except Exception as exc:
                print("error", type(exc).__name__, getattr(exc, "code", ""))
                results.append(None)
    print("hits@1", ranks.count(1), "hits@3", sum(bool(r and r <= 3) for r in ranks),
          "of", len(ranks), "MRR", round(sum(1/r for r in ranks if r)/len(ranks), 3))
    if live:
        print("live checks", results.count(True), "of", len(results), "individual", results)
    if len(ranks) != 12 or len(CASES) != 16 or len({q for _, _, _, q in CASES}) != 16:
        raise SystemExit("Unexpected PDF regression set size or duplicate question")
    if ranks.count(1) < 11 or not all(results) or not all(r and r <= 3 for r in ranks):
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    ids = range(1, len(CASES) + 1)
    parser.add_argument("--cases", type=int, choices=ids, nargs="+", default=ids,
                        help="Limit live calls to the specified case numbers")
    parser.add_argument("--interval", type=float, default=14, help="Seconds between live cases")
    args = parser.parse_args()
    asyncio.run(main(args.live, args.cases, args.interval))
