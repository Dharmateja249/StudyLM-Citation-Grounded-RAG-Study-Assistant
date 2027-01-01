# Phase 14 product polish

Kept the Folio identity. Narrow phone actions now share a width, short landscape screens have a scrollable menu, Escape returns keyboard focus, and a skip link leads to main content. Removed a leaked key listener. Sign-in locks background scrolling and restores focus on dismissal. Notebook search announces result counts. Chat and PDF jumps respect reduced motion. Added restrained menu and sample transitions and deferred offscreen feature and use-case grid rendering.

## Cloud verification

All final commands exited 0. Run from the repository root with installed dependencies.

- `pnpm --dir frontend exec tsc --noEmit --incremental false`
- `pnpm --dir frontend exec eslint` with the seven TypeScript files listed below.
- `pnpm --dir frontend exec vitest run --maxWorkers=3 --testTimeout=15000` ran 370 tests in 44 files. This uses Phase 13's extended timeout. jsdom does not render canvas or perform actual scrolling.
- `STANDALONE=true NEXT_TELEMETRY_DISABLED=1 npm --prefix "$S/p14/frontend" run build` ran on a scratch copy with installed dependencies. An earlier direct Next invocation outside the frontend missed Tailwind, ESLint and test type resolution and exited 1. The corrected production build reported 162 kB first-load JS for / including 103 kB shared. No measured speedup or Lighthouse score claimed.
- `python verification/landing_accessibility.py 4124` against that standalone frontend checked 320×480, 375×812, 720×360, 768×1024 and 1366×820 in Chromium. Checked page width, keyboard skip navigation, mobile menu, focus restoration, scroll lock, citation changes and reduced-motion CSS. Real devices, screen readers, authenticated browser workflows, other browsers and live services were not exercised in this phase.
- `git diff --check`

## Phase files

- frontend/src/app/study.css
- frontend/src/components/NotebookDashboard.tsx
- frontend/src/components/auth/SignInModal.tsx
- frontend/src/components/chat/ChatMessageList.tsx
- frontend/src/components/landing/LandingNavbar.tsx
- frontend/src/components/landing/LandingPage.tsx
- frontend/src/components/viewer/PdfViewer.tsx
- frontend/src/lib/scrollBehavior.ts
- verification/landing_accessibility.py
- docs/phase-14-polish.md
