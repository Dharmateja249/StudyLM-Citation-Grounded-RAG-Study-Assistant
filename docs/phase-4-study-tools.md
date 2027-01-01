# Phase 4 study tools

Open **Study tools** in notebook chat. Select one to four ready sources for a quiz or flashcards, or two for a comparison. Each generation request consumes one query once ownership and source readiness are verified, including failed generation attempts. Quiz answers include explanations. Expand a source title to inspect the excerpt.

Flashcards use a one-minute retry and a five-minute initial success interval, doubling up to one hour. Closing the dialog preserves the current session. Leaving the workspace, refreshing, ending the session or changing the source selection clears it. No additional browser storage or database tables are used.

## Scope

- POST `/notebooks/{notebook_id}/study` accepts `mode` (quiz, flashcards or compare) and distinct `source_ids`. The server samples up to eight active indexed chunks across the selection, capped at 1,200 characters each. A comparison covers these excerpts and may omit other document content.
- Each set contains one to five items. The server validates answer choices, excerpt keys and comparison coverage, then attaches stored titles, locations and text. This checks attribution structure. It cannot guarantee factual correctness.
- Image-only pages use English Tesseract at 180 dpi, limited to 20 attempts per document and 10 megapixels per page. Native text takes priority. Scans beyond those limits, poor scans and partially searchable pages may lose content. Install Tesseract and English data for local workers. Docker dependencies were edited but the image was not rebuilt.
- The optional provider verification asks the same model in a separate call to judge the answer against returned quotes. It also checks an invented fee claim. This is a smoke test, not an independent accuracy benchmark.

## Verification

Run from the repository root with backend dependencies and verification tools installed.

- `PYTHONPATH=backend python -m pytest backend/tests -m 'not live' -o 'addopts=-ra --strict-markers' -q --tb=short --disable-warnings` exited 0 with 360 passing and 14 deselected. Includes offline doubles.
- `PYTHONPATH=backend python -u verification/local.py --pdfs` initially exited 1 because OCR words were extracted without updating page text. After correction it exited 0. Six PDFs indexed, including a raster scan with a checked keyword, quote and bounding boxes. Blank, encrypted and malformed PDFs produced expected errors. Cross-user access and single-source comparison were rejected. Real disposable PostgreSQL and worker, local Qdrant, simulated S3 and deterministic embeddings.
- `frontend/node_modules/.bin/tsc --project frontend/tsconfig.json --noEmit` exited 0. The first Vitest selector matched both heading and button. After switching to button role, three component tests passed with a mocked API.
- `PYTHONPATH=backend python -u verification/local.py --providers --browser` with credentials injected in memory exited 0 on the first run. Live Gemini, Qdrant and Supabase object storage were used with disposable PostgreSQL. Generated quiz and flashcards, JSON and streamed answers, quote judgment, negative control and cleanup succeeded. A subsequent run exercised the browser dialog and Escape with an empty selection, then exited 1 at the streamed answer fallback assertion. Provider error details were suppressed. Live generation reliability remains unproven.
- The final `PYTHONPATH=backend python -u verification/local.py --providers` run exited 0. A two-page handout and a separate copy of its first page yielded one comparison citing both files. Two quiz questions and two flashcards were generated. JSON and streaming checks, quote judgment, negative control and remote cleanup succeeded. The comparison is a coverage check on overlapping material. Try unrelated and contradictory documents before making quality claims.
- `frontend/node_modules/.bin/vitest run --root frontend StudyTools $(grep -rl 'ChatContainer\|WorkspaceShell' frontend/tests --include='*.tsx' | sed 's|frontend/||') --maxWorkers=2 --minWorkers=1 --testTimeout=40000` exited 0 with 152 tests in 18 files. This selected run uses jsdom and doubles. Canvas warnings appeared. Live API generation and UI interaction were tested separately.

## Files in this phase

- Backend changes in `backend/Dockerfile`, `backend/app/routers/query.py`, `backend/app/services/pdf_service.py`, `backend/app/services/study_service.py` and `backend/tests/test_study_tools.py`.
- Frontend changes in `frontend/src/components/chat/ChatContainer.tsx`, `frontend/src/components/chat/StudyTools.tsx`, `frontend/src/lib/api/client.ts` and `frontend/tests/StudyTools.test.tsx`.
- Verification changes in `verification/browser_flow.py`, `verification/pdf_flow.py`, `verification/providers.py`, `verification/faithfulness.py` and this report.
