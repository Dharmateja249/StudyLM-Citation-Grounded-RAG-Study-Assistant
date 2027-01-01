# Phase 10 · Answer reliability

## What changed

Short English lookups for locations, times, counts, certain monetary units, exact attributes and some named actors now ask for one sentence. The JSON and SSE paths resolve the citation against stored source text and return a relevant quote with its marker or decline. The stream buffers up to 8,192 characters before releasing that quote. This adds time to first output on those lookups. Explanations, summaries and exam answers retain the existing generation and streaming path.

BM25 now preserves compound identifiers alongside the original tokens. The evidence filter recognizes passive location questions matching imperative instructions when the object words and verb stem occur in the passage. This fixed a refusal on “Where must the commit record be flushed?” that ranking alone missed.

The PDF benchmark grew from 10 to 16 cases. CI now runs its offline retrieval check (at least 11/12 first hits and all 12 within three) and includes the judge contract tests. Live evaluation remains opt-in. Duplicate or empty citation entries fail the judge precheck.

## Results

| Check | Outcome |
|---|---|
| Original PDF retrieval subset | First hits increased from 7/8 to 8/8 |
| Expanded PDF retrieval | 12/12 at rank one over 41 chunks, two PDFs, 28 pages |
| Local validation gate | Recall@5 40/40, citation precision 33/33, unsupported refusals 10/10, seven answerable refusals |
| Local transfer gate | Recall@5 80/80, citation precision 70/75, unsupported refusals 76/80, nine answerable refusals |
| Phase 9 durability question | Separate live retest and expanded run both returned a page-matched quote accepted by the judge |
| Expanded live run | 13/16, exit 1. All 12 positive answers accepted by the judge, 13/13 cited quotes found on the referenced pages with nonempty boxes. Only one of four unsupported cases had no resolved citation. |
| Targeted live reruns | Cases 3, 9, 10 and 16 passed together. Case 15 passed separately. Both commands exited 0. |

The negative failures concerned an unspecified fee, meeting attendance and bank identity. Before the adjustments, unrelated citations survived resolution. The follow-ups checked the requested currency, counted or exact attribute, and named action. Negative tests use the absence of resolved citations as the API refusal condition. They do not demonstrate that the original model prose was free of hallucinations. The 16 cases did not all pass in one run.

The live checks used Gemini with gemini-3.5-flash-lite configured as primary and judge. Fallback models were enabled. The benchmark supplies the best three BM25 passages to production generation and citation code. It excludes the API retrieval screen and hosted vector search. The local validation and transfer gates use MiniLM and FlashRank, scoring retrieval independently of generated answers.

## Reproduction

From the repository root, use the verification dependencies, PYTHONPATH=backend and a writable XDG_RUNTIME_DIR. Inject Gemini configuration in memory for live checks.

- `python verification/pdf_benchmark.py` exited 0.
- `python verification/pdf_benchmark.py --live --cases 8` exited 0. The full `--live --interval 9` run exited 1. Follow-ups used `--live --cases 3 9 10 16 --interval 14` and `--live --cases 15`.
- `python evaluation/run.py --validation --output /tmp/10finalval.json` and `python evaluation/gate.py /tmp/10finalval.json` exited 0.
- `python evaluation/run.py --transfer --output /tmp/10finaltransfer.json` and `python evaluation/gate.py /tmp/10finaltransfer.json --transfer` exited 0.
- `python -m pytest verification/test_storage.py verification/test_vector_write.py verification/test_faithfulness.py -q -o addopts=''` exited 0, eight offline checks including simulated outages and model responses.

- `python -m pytest backend/tests -m "not live" --tb=short -o addopts='' -q` exited 0. 389 passed, 14 deselected and five warnings including PyMuPDF deprecation and unawaited queue notifications.
- `python -u verification/local.py --pdfs` first exited 1 on the passive question. The corrected reruns exited 0 on fresh PostgreSQL with local Qdrant, emulated storage and simulated AI. Six documents reached ready and three invalid inputs produced expected errors. JSON and SSE removed injected unsupported prose and cleanup was verified.

## Limits

Exact word checks can reject synonyms, paraphrases and inflections. They cannot establish entailment or independently authenticate a source. The regression set is small and was used during development. Test on unseen subjects with independent human labels before publishing general accuracy claims. The transfer gate still permits five incorrect citations. Long-form claim verification and independent judging remain open.

## Files

- backend/app/routers/query.py
- backend/app/services/answer_service.py
- backend/app/services/rerank_service.py
- backend/tests/test_grounding.py
- verification/pdf_flow.py
- verification/pdf_benchmark.py
- verification/faithfulness.py
- verification/test_faithfulness.py
- .github/workflows/verify.yml
- docs/phase-10-reliability.md
