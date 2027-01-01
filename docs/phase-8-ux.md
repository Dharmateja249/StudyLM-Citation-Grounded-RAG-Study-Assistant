# Phase 8 · Study session UX

The notebook now shows quiz progress, the selected and correct answers, and a final score. Starting another quiz clears the previous score. Flashcards use the same responsive dialog, with the answer and source ahead of the review actions. The dialog supports keyboard focus, a sticky close control, wrapping text and reduced motion. Scores are local to the session.

## Verification

Run from the repository root with the project dependencies installed and PYTHONPATH set to backend.

| Command | Result |
| --- | --- |
| `frontend/node_modules/.bin/vitest run --root frontend --maxWorkers=2 --minWorkers=1 --testTimeout=40000` | 370/370 across 44 files per the retained run log. Study component tests mock the API. |
| `frontend/node_modules/.bin/tsc --project frontend/tsconfig.json --noEmit --incremental false` | Exit 0 |
| `STUDYLM_SCREENSHOTS=1 python -u verification/local.py --browser --smoke` | Exit 0. Chromium with Next.js, local API and disposable PostgreSQL. |
| `STANDALONE=true BACKEND_URL=http://backend:8000 npm --prefix frontend run build` | Exit 0 |
| `python verification/standalone.py` | Exit 0. Verified standalone HTML and compiled API rewrite. |

The browser run exercised login, notebook creation, filtering and history, seeded PDF citations, the empty notebook response and cleanup. It verified answer focus, scoring, a 320 × 568 overflow check with the source expanded, flashcard review and Escape focus restoration. The screenshots use a 1440 × 900 desktop and 390 × 844 phone viewport.

The browser intercepted study generation and review requests with deterministic fixtures. Live AI faithfulness, hosted Qdrant and Supabase, review persistence, physical devices and other browser engines remain unverified here. The smoke run warned that Qdrant's version was unavailable.

## Files and captures

- `frontend/src/components/chat/StudyTools.tsx` and `frontend/src/app/study.css`
- `frontend/tests/StudyTools.test.tsx` and `verification/browser_flow.py`
- `docs/phase-8-ux.md`
- New [quiz](images/quiz.png) and [flashcards](images/flashcards.png) captures
- Refreshed [landing](images/landing.png), [sign-in](images/sign-in.png), [library](images/notebooks.png), [workspace](images/workspace.png) and [mobile chat](images/mobile.png) captures
