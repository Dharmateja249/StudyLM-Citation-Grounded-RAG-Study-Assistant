# StudyLM | AI Study Assistant

**Python · FastAPI · PostgreSQL · Qdrant · Gemini · Next.js**\
[GitHub repository](https://github.com/Dharmateja249/StudyLM-Citation-Grounded-RAG-Study-Assistant)

## Backend and AI internship

- Built FastAPI endpoints and PostgreSQL-backed workers to process PDFs, stream Gemini answers with source citations, and generate quizzes and flashcards from study materials.
- Evaluated hybrid retrieval with MiniLM, BM25 and FlashRank on 260 offline questions. Retrieved the expected page in the top five for all 160 answerable questions and declined 96 of 100 unsupported prompts.
- Fixed a rate-limit race with an atomic PostgreSQL upsert, reducing admissions for the last quota slot from up to 15 to exactly one across 10 trials with 16 concurrent requests each.

## Alternative bullet for a performance-focused role

- Load-tested 2,880 authenticated notebook reads with up to 45 concurrent clients and zero errors locally. Identified database pool saturation in two of three spikes.

## Interview notes

Use the first three bullets for Plum. The [retrieval benchmark](../README.md#retrieval-results) uses development fixtures and deterministic citation markers. The reader declined 20 answerable prompts and located the correct page for 139 of 144 issued citations. The [load test](phase-13-readiness.md) covers notebook reads. The [live evaluation](phase-13-readiness.md) judged one generated answer.
