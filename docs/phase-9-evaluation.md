# Phase 9 · Retrieval and answer grounding

## Scope and evidence

The benchmark uses the published Latin Modern technical manual (`lm-info.pdf`, 26 pages) and the project's two-page transfer handout. Production extraction and chunking produced 41 chunks from 28 pages. Eight questions have labelled evidence and two ask for facts omitted from the documents. This is a small regression set with repeated pages and exact identifiers. It cannot establish general RAG accuracy.

| Case | Target | First relevant chunk rank | Initial live result |
|---|---|---:|---|
| 1 | Manual p. 2, publication year 1993 | 1 | Supported |
| 2 | Manual p. 2, Poland | 1 | Supported |
| 3 | Manual p. 2, 256 characters | 1 | Generation unavailable |
| 4 | Manual p. 4, dlig | 1 | Supported |
| 5 | Manual p. 6, lmb10 | 1 | Supported |
| 6 | Manual p. 7, lmssbx10 | 2 | Page and fragment verified, judge error |
| 7 | Handout p. 1, 40 | 1 | Page and fragment verified, judge error |
| 8 | Handout p. 2, durable storage | 1 | Generation unavailable |
| 9 | Unspecified transfer fee | — | No resolved citations, refusal expected |
| 10 | Unspecified meeting attendance | — | No resolved citations, refusal expected |

**Retrieval** measured production BM25 alone across both documents. The first chunk containing the expected text on the correct physical page and source ranked first in 7/8 cases and in the top three in 8/8. Mean reciprocal rank was 0.9375. This excludes dense search, FlashRank and the API refusal screen.

**Live benchmark** supplied the top three positive-scoring chunks to the shared prompt, generation and citation code. Gemini 3.5 Flash Lite was configured as primary and judge. Generation can use configured fallbacks. The judge receives quotes and the answer, without answer labels. It is a same-family model check. Page checks test normalized quote presence and nonempty bounding boxes. They do not verify exact highlight geometry. Expected fragments alone cannot establish semantic correctness. Negative controls check the no-citations refusal branch after resolution, without executing the HTTP route.

On the first run 6/10 checks completed successfully, including both negatives. All six returned positive-case citations matched the PDF pages and expected fragments. Four answers received supportive judgments. Two judge calls failed and two generation attempts degraded to excerpts, which the benchmark rejects. These four errors left faithfulness unknown.

## Separate end-to-end check

The provider runner used the transfer handout, fresh local PostgreSQL, a temporary hosted Qdrant collection and isolated Supabase storage keys. An initial local runtime directory error and a missing configuration guard both exited 1 before live testing. The first configured run exited 1 when the judge returned HTTP 503 on the fabricated-fee control. The temporary collection was removed. The evaluation helper now retries 502, 503 and 504 up to twice. Negative verdicts are final.

The configured rerun exited 0. It checked two indexed chunks, document comparison, JSON and streamed answers with five citations each, two quiz items, two flashcards and a persisted review. The judge accepted the JSON answer and a verbatim quote, rejected the fabricated fee and the deterministic check rejected an invalid marker. Worker deletion of remote objects and vectors and temporary collection cleanup were verified. Hosted application PostgreSQL and deployment were excluded.

## Reproduction

Run from the repository root with backend and verification dependencies installed, `PYTHONPATH=backend`, a writable XDG runtime directory and provider variables injected only for live runs. Set `STUDYLM_PDF_DIR` if the manual is outside the default TeX Live Latin Modern directory. The live benchmark sends excerpts to Gemini.

| Command | Exit and scope |
|---|---|
| `python verification/pdf_benchmark.py` | 0 twice, local retrieval |
| `python verification/pdf_benchmark.py --live --interval 0` | 1, original unpaced ten-case run |
| `python verification/local.py --providers` | 1 then 0 with live configuration |
| `python -m pytest -q verification/test_faithfulness.py backend/tests/test_grounding.py` | 0, 15 offline tests including simulated judge responses |

Changes are confined to this report, `verification/pdf_benchmark.py`, `verification/faithfulness.py` and `verification/test_faithfulness.py`. No production ranking or answer behavior changed.

## Follow-up and release risk

- `python verification/pdf_benchmark.py --live --cases 3 6 7 8` exited 1. With the new 14-second pacing, cases 3, 6 and 7 passed. Case 8 exhausted generation providers with server errors.
- `python verification/pdf_benchmark.py --live --cases 8` exited 1. The answer included “durable storage” and both citation quotes matched their respective pages. The judge flagged one unsupported claim. Count-only logs cannot establish which claim or whether the judge was correct. This is a failed semantic check even though the page checks succeeded.

Taking the first available verdict for each answerable question across attempts gives **7/8 supported**. The ten citations in those eight judged responses matched their pages. Both negative controls triggered the refusal condition. These are combined results across retries, not a single clean run.

Prioritize a claim-level review of the durability example before release. Use consented public evaluation fixtures to capture disputed claim and quote pairs, have a human label them, then compare a narrower prompt on a larger held-out corpus. Keep provider availability and semantic rejection rates separate.
