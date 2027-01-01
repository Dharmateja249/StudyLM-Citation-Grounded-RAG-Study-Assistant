# StudyLM · Citation-grounded AI study assistant

A student can ask a question, open the exact passage behind an answer and turn the same material into a quiz or flashcard deck.

![StudyLM showing a cited answer and its highlighted PDF passage](images/workspace.png)

## The engineering challenge

A correct-looking citation can point to a real page without supporting the answer. StudyLM keeps the source ID, page and sentence coordinates with each chunk. The API resolves model-generated markers against retrieved evidence. Short factual lookups can return the original sentence. For longer answers, a numeric check can withhold an amount, percentage or year that is missing from the cited quote.

The distinction matters. In the [Phase 9 evaluation](phase-9-evaluation.md), a durability answer contained the expected phrase and two matching page quotes, yet a model judge flagged one unsupported claim. The revised short-answer path returned a single supporting sentence for that question. This example motivated separate tests for retrieval, citation location and answer support.

## Demo in 90 seconds

1. **0–20 seconds** · Open the database systems notebook and select the transactions handout.
2. **20–45 seconds** · Ask “Where must the commit record be flushed?” Open the citation to inspect the highlighted passage on page two.
3. **45–65 seconds** · Ask for the transfer fee in euros. The handout does not specify it. Show the refusal and explain why a transfer amount is insufficient evidence.
4. **65–90 seconds** · Open Study tools, answer one quiz question and reveal the explanation. Rate a flashcard and reopen the deck.

The screenshots use local fixtures. A live demo needs configured services and a prepared notebook. Model responses vary.

| Quiz feedback | Flashcard review |
|---|---|
| ![Quiz feedback](images/quiz.png) | ![Flashcard review](images/flashcards.png) |

## What I would show in a backend interview

**A concurrency bug.** With one query left, the old quota check admitted up to 15 simultaneous requests. The [limiter](../backend/app/routers/query.py) uses a conditional PostgreSQL upsert. The [test](../verification/local.py) starts at 59 of 60 and races 16 sessions. In ten trials the stored count always ended at 60.

**A failure boundary.** The upload path waits for object storage before acknowledging a source. A storage outage returned HTTP 503 and left no source record in the isolation test. The worker handles indexing and queued deletion.

**A scaling decision.** At 45 clients, the database pool filled in two of three spikes. Read requests still succeeded. I would measure checkout wait and reserve connections for workers before increasing the pool.

[System diagrams](../README.md#architecture) · [Measurements](phase-13-readiness.md) · [Mobile interface](images/phone-14.png) · [Résumé bullets](resume.md)
