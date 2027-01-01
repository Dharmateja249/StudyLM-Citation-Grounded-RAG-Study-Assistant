# Phase 6 · Retrieval and answer reliability

## What changed

The API's shared reranker previously omitted the evidence checks used in the evaluation report. Ranked queries now use them. The top passage must have independent semantic support or enough query overlap. Additional English heuristics look for quantity, currency, year, URL and instance evidence. The rules can miss spelled-out numbers or paraphrases. An unrelated number can still look relevant. Summaries and 20-mark answers retain chronological retrieval.

The generation prompt instructs the model to ignore commands in sources and withhold missing details. JSON responses without resolved citations become refusals. Streaming holds initial text until a citation resolves and refuses if no citation resolves or the uncited introduction exceeds 8,192 characters. This can delay the first token. A single valid citation does not establish that every subsequent sentence is supported.

## Results

The previous 2/10 refusal figure came from the optional evidence check. The prior default hybrid path refused 0/10 on that reader. Raising similarity alone cost six additional correct answers and was discarded. The final check retains the prior 33 correct citations.

| Offline set | Correct page among issued | Unknown refused | Answerable refused | Recall at five |
|---|---:|---:|---:|---:|
| Original | 36/36 | 10/10 | 4/40 | 40/40 |
| Prior validation | 33/33 | 10/10 | 7/40 | 40/40 |
| New transfer, first run | 70/85 | 66/80 | 9/80 | 80/80 |
| New transfer, after tuning | 70/75 | 76/80 | 9/80 | 80/80 |
| Final combined | 139/144 | 96/100 | 20/160 | 160/160 |

All 260 questions are unique. Each reader is searched separately using local MiniLM, FlashRank and a deterministic top-page marker. The transfer reader contains 40 short passages across biology, earth science, engineering and economics, with two supported prompts, one missing detail and one out-of-topic prompt per passage. Final numbers describe these regression fixtures after calibration. They cannot establish unseen accuracy or hosted embedding performance. Transfer precision alone remains below 95%. Wrongly accepted topics include tooth decay, body temperature, floating ice and sound travel. A condensation question cited evaporation. Evaluate a locked set of real course material before making general accuracy claims.

CI checks the validation and transfer sets separately. Each must reach 95% recall, 93% citation precision and 90% unsupported refusal. Minimum correct counts of 33 and 70 prevent improving precision by declining too many questions.

## Verification

From the project root with PYTHONPATH=backend, these commands exited 0. Benchmark output files were copied into evaluation.

- python evaluation/run.py --output /tmp/calibration-final.json
- python evaluation/run.py --validation --output /tmp/validation-final.json
- python evaluation/run.py --transfer --output /tmp/transfer-final.json
- python evaluation/gate.py evaluation/validation_results.json
- python evaluation/gate.py evaluation/transfer_results.json --transfer
- python -m pytest backend/tests -m 'not live' -o 'addopts=-ra --strict-markers' -q --tb=short --disable-warnings ran 376 offline tests with 14 deselected and five warnings.
- python -u verification/local.py --pdfs exited 0 with nine PDF cases. Both JSON and SSE refused an invalid marker from a stubbed generator and a missing year before generation. Used disposable PostgreSQL, local Qdrant, deterministic embeddings and simulated object storage.
- python -u verification/local.py --providers used injected credentials, disposable PostgreSQL, Gemini, remote Qdrant and Supabase storage. The handout answer returned five citations. A separate same-model judgment accepted the answer and a verbatim quote. A fabricated fee was rejected and an invalid marker failed the deterministic check. This is one smoke example. Remote cleanup completed.

## Files

- backend/app/routers/query.py, backend/app/services/answer_service.py, backend/app/services/rerank_service.py and backend/tests/test_phase6.py
- evaluation/run.py, evaluation/gate.py, evaluation/transfer.psv, evaluation/results.json, evaluation/validation_results.json and evaluation/transfer_results.json
- verification/faithfulness.py, verification/providers.py, verification/pdf_flow.py, .github/workflows/verify.yml, README.md and this report
