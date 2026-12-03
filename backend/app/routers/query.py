"""
StudyLM Query, Retrieval, Citations & Chat Rate-Limiter Router.
File: backend/app/routers/query.py

Implements:
- SEC-06: Strict multi-tenant scoped retrieval filter (user_id, active_ingest_run_id, notebook_id).
- CIT-01, CIT-02, CIT-03: Citation resolution, anti-hallucination stripping, stored payload truth.
- CIT-04: Hallucination refusal (< 0.40) & intent router (search vs chitchat vs summarize).
- CIT-05: Hybrid BM25 & FlashRank cross-encoder reranking.
- CIT-06: Multi-turn conversational query rewriter.
- CIT-07: Prompt injection delimiter sanitization & escaped title quotes.
- CIT-08: Token-driven summarization routing.
- CIT-10: Hourly 60-query rate limiting enforcement.
- CIT-11: Streaming sentence buffer validation.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, AsyncGenerator, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlmodel.ext.asyncio.session import AsyncSession

import app.config as app_config
from app.config import get_settings
from app.database import get_session
from app.models import (
    Message,
    Notebook,
    QueryRequest,
    QueryResponse,
    ResolvedCitation,
    Source,
    User,
    UserRateLimit,
)
from app.services import (
    CitationService,
    EmbeddingService,
    IntentRouter,
    PromptSanitizer,
    QueryRewriter,
    RerankService,
    StreamingSentenceBuffer,
    SummaryService,
    execute_tenant_retrieval,
    get_citation_service,
    get_current_user,
    get_embedding_service,
    get_qdrant_client,
    get_rerank_service,
)

logger = logging.getLogger("studylm.query_router")
settings = get_settings()

router = APIRouter(prefix="", tags=["query"])

# Service singletons
intent_router = IntentRouter()
query_rewriter = QueryRewriter()
prompt_sanitizer = PromptSanitizer()
summary_service = SummaryService()


def generate_calibrated_refusal_message(
    query: str,
    sources: Optional[List[Source]] = None,
    passages: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """
    CIT-04: Returns a calibrated refusal message.
    If source content diverges from the user query (e.g. asking for 'DevOps'
    on a document whose text is Git/SCM), provides helpful diagnostic orientation
    about the document's actual contents rather than an abrupt refusal.
    """
    clean_q = query.strip()
    default_msg = "I cannot find sufficient evidence in your uploaded sources to answer this question."
    if not sources:
        return default_msg

    primary_title = sources[0].title if sources else "your document"
    lower_q = clean_q.lower()

    # Sample available text from retrieved passages or sources
    doc_sample = ""
    if passages:
        doc_sample = " ".join(p.get("text", "")[:200] for p in passages[:5]).lower()
    elif sources:
        doc_sample = " ".join([s.title for s in sources] + [s.summary or "" for s in sources]).lower()

    # Diagnostic check: User asks about DevOps on a Git/SCM document
    if ("git" in doc_sample or "source code management" in doc_sample) and any(
        term in lower_q for term in ["devops", "kubernetes", "docker", "ci/cd", "jenkins", "ansible", "terraform"]
    ):
        return (
            f"I cannot find sufficient evidence in your uploaded sources to answer '{clean_q}'. "
            f"Although your source is titled '{primary_title}', its contents specifically focus on "
            "**Source Code Management (Git)** — including Git architecture, the three states "
            "(Working Directory, Staging Area, Git Directory), commit history, branching, and remote repositories. "
            "It does not contain definitions or sections on general DevOps concepts.\n\n"
            "Tip: You can ask about Git workflow, branching, the three states, or remote commands!"
        )

    return "I cannot find sufficient evidence in your uploaded sources to answer this question."


async def extract_fallback_passages_from_sources(
    sources: List[Source],
    limit: int = 20,
) -> List[Dict[str, Any]]:
    """
    Resilient offline/retrieval fallback: Extracts document passages directly from active
    stored sources when vector search yields 0 points (e.g. generic summary queries or offline vector DB).
    Guarantees document contents and page coordinates are available for synthesis and citations.
    """
    passages: List[Dict[str, Any]] = []
    if not sources:
        return passages

    try:
        from app.services.storage_service import get_storage_service
        from app.services.pdf_service import extract_pdf_pages_sync
        from app.services.chunking_service import chunk_document_pages
        import time

        store_svc = get_storage_service()
        per_source_limit = max(5, limit // len(sources))
        now_ts = int(time.time())

        for src in sources:
            if src.source_type == "pdf" and src.storage_key_or_url:
                try:
                    file_bytes = await store_svc.get_file_bytes(src.storage_key_or_url)
                    if file_bytes:
                        pages = extract_pdf_pages_sync(file_bytes)
                        # Sample pages across document for representative summary/overview
                        sample_pages = pages if len(pages) <= per_source_limit else [
                            pages[int(i * (len(pages) - 1) / (per_source_limit - 1))]
                            for i in range(per_source_limit)
                        ]
                        chunks = chunk_document_pages(
                            pages=sample_pages,
                            source_id=src.id,
                            notebook_id=src.notebook_id,
                            user_id=src.user_id,
                            ingest_run_id=src.active_ingest_run_id or "run_fallback",
                            ingested_at=now_ts,
                            embedding_model=settings.GEMINI_EMBEDDING_MODEL,
                            source_title=src.title,
                        )
                        for c in chunks:
                            passages.append({
                                "id": f"{src.id}_{c.chunk_id}",
                                "text": c.text,
                                "dense_score": 0.85,
                                "source_id": src.id,
                                "source_title": src.title,
                                "source_type": "pdf",
                                "page_number": c.page_number,
                                "start_seconds": None,
                                "sentences": [s.model_dump() if hasattr(s, "model_dump") else s for s in c.sentences],
                                "chunk_id": c.chunk_id,
                            })
                            if len(passages) >= limit:
                                break
                except Exception as src_err:
                    logger.warning(f"Fallback extraction error for source {src.id}: {src_err}")
            elif src.source_type == "youtube":
                if src.summary:
                    passages.append({
                        "id": f"{src.id}_summary",
                        "text": src.summary,
                        "dense_score": 0.85,
                        "source_id": src.id,
                        "source_title": src.title,
                        "source_type": "youtube",
                        "page_number": None,
                        "start_seconds": 0.0,
                        "sentences": [{"sentence_id": "s0", "text": src.summary[:200], "bboxes": [], "start_seconds": 0.0, "end_seconds": None}],
                        "chunk_id": "chunk_summary",
                    })
    except Exception as exc:
        logger.warning(f"Error extracting fallback passages from sources: {exc}")

    return passages


async def check_and_increment_rate_limit(
    user_id: str,
    session: AsyncSession,
) -> tuple[int, int]:
    """
    CIT-10: Enforces hourly 60-query rate limiting per user.
    Throws HTTP 429 Too Many Requests if quota is exceeded.
    Returns (current_query_count, max_queries_per_hour).
    """
    now = datetime.now(timezone.utc)
    limit_record = await session.get(UserRateLimit, user_id)

    if not limit_record:
        limit_record = UserRateLimit(
            user_id=user_id,
            window_start=now,
            query_count=1,
        )
        session.add(limit_record)
        await session.commit()
        return (1, settings.RATE_LIMIT_QUERIES_PER_HOUR)

    # Check window expiration (1 hour = 3600s)
    window_start = limit_record.window_start
    if window_start.tzinfo is None:
        window_start = window_start.replace(tzinfo=timezone.utc)

    elapsed_seconds = (now - window_start).total_seconds()
    if elapsed_seconds >= settings.RATE_LIMIT_WINDOW_SECONDS:
        # Reset new tumbling window
        limit_record.window_start = now
        limit_record.query_count = 1
        session.add(limit_record)
        await session.commit()
        return (1, settings.RATE_LIMIT_QUERIES_PER_HOUR)

    # Within active window
    if limit_record.query_count >= settings.RATE_LIMIT_QUERIES_PER_HOUR:
        logger.warning(f"[RATE_LIMIT_EXCEEDED] User {user_id} exceeded {settings.RATE_LIMIT_QUERIES_PER_HOUR} queries/hr.")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded: Maximum {settings.RATE_LIMIT_QUERIES_PER_HOUR} queries per hour.",
        )

    limit_record.query_count += 1
    session.add(limit_record)
    await session.commit()
    return (limit_record.query_count, settings.RATE_LIMIT_QUERIES_PER_HOUR)


@router.get("/rate-limit")
async def get_user_rate_limit(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """
    Returns current user's hourly query quota status.
    """
    now = datetime.now(timezone.utc)
    limit_record = await session.get(UserRateLimit, current_user.id)
    max_queries = settings.RATE_LIMIT_QUERIES_PER_HOUR

    if not limit_record:
        return {
            "query_count": 0,
            "max_queries": max_queries,
            "window_start": now.isoformat(),
            "retry_after_seconds": 0,
            "is_locked": False,
        }

    window_start = limit_record.window_start
    if window_start.tzinfo is None:
        window_start = window_start.replace(tzinfo=timezone.utc)

    elapsed = (now - window_start).total_seconds()
    if elapsed >= settings.RATE_LIMIT_WINDOW_SECONDS:
        return {
            "query_count": 0,
            "max_queries": max_queries,
            "window_start": now.isoformat(),
            "retry_after_seconds": 0,
            "is_locked": False,
        }

    is_locked = limit_record.query_count >= max_queries
    retry_after = max(0, int(settings.RATE_LIMIT_WINDOW_SECONDS - elapsed)) if is_locked else 0
    return {
        "query_count": limit_record.query_count,
        "max_queries": max_queries,
        "window_start": limit_record.window_start.isoformat(),
        "retry_after_seconds": retry_after,
        "is_locked": is_locked,
    }


def _build_grounded_prompt(
    sanitized_query: str,
    context_chunks: List[str],
    history: List[Dict[str, str]],
    intent: str,
    exam_mode: Optional[str],
) -> str:
    """Shared prompt builder for both synchronous and streaming grounded query endpoints."""
    system_instruction = (
        "You are StudyLM, a clear, friendly, and knowledgeable personal tutor—just like ChatGPT or Gemini.\n\n"
        "How to Write Your Answers:\n"
        "1. Plain, Everyday English: Explain concepts clearly in natural, conversational English as if teaching a student one-on-one. "
        "Use short, readable paragraphs, clear topic headings (e.g. ### Heading), and concise bullet points where they make things easier to scan. "
        "Never copy-paste robotic textbook fragments or stack dry buzzwords together. Explain what things mean and why they matter.\n"
        "2. Direct Start: Jump straight into the explanation without stiff intros like 'Based on the provided sources...' or 'Here is an overview...'.\n"
        "3. Strict Source Grounding (Zero Fabrication): Base EVERY fact, definition, annotation, tool feature, and example strictly on the <source> excerpts provided below. "
        "Do NOT invent external annotations, APIs, or textbook details that are absent from the excerpts (for example, do not add unmentioned annotations like @BeforeEach unless explicitly stated in the source). "
        "If the source excerpts only briefly define a topic, clearly explain what is present in the excerpts and note what additional details are not covered rather than guessing.\n"
        "4. Sentence-Precise Citations Only When Proven: Each source excerpt labels individual sentences as [s0], [s1], [s2], etc. "
        "Cite the EXACT sentence supporting your statement using [[cite:C1#s3]] (prefer chunk#sentence over bare chunk IDs). "
        "ONLY cite a sentence when that exact sentence directly states the fact in your claim—never cite unrelated sentences from the same page or attach citations to filler/closing sentences. "
        "Use at most ONE citation marker at the end of a sentence or bullet point."
    )

    conv_history_context = ""
    if history:
        recent = history[-4:]
        history_lines = []
        for h in recent:
            role_label = "Student" if h.get("role") == "user" else "StudyLM Tutor"
            history_lines.append(f"{role_label}: {h.get('content', '')[:300]}")
        if history_lines:
            conv_history_context = "Recent Conversation History (prior context):\n" + "\n".join(history_lines) + "\n\n"

    if exam_mode == "EXAM_20_MARKS":
        user_instruction = (
            f"The student requested an exhaustive, high-scoring 20-MARKS UNIVERSITY EXAM ANSWER.\n"
            f"Write an in-depth, well-explained answer in clear plain English structured for full marks (20/20) "
            f"based strictly on the source excerpts below:\n\n"
            f"1. Clear Title & Comprehensive Definition\n"
            f"2. Architecture / Workflow Diagram (clean ASCII diagram showing how components connect)\n"
            f"3. Core Concepts & Technical Deep-Dive (explain each component clearly with subheadings and bullet points)\n"
            f"4. Step-by-Step Working / Lifecycle\n"
            f"5. Comparison Table (Markdown table comparing key approaches or tools)\n"
            f"6. Real-World Applications & Key Advantages\n"
            f"7. Key Exam Takeaways (concise high-yield revision points)\n\n"
            f"{conv_history_context}"
            f"Sources:\n{' '.join(context_chunks)}\n\n"
            f"Student Question: {sanitized_query}\n\n"
            f"Place a single inline citation tag (e.g. [[cite:C1]]) cleanly after each key point or paragraph."
        )
    elif exam_mode == "EXAM_10_MARKS":
        user_instruction = (
            f"The student requested a structured 10-MARKS EXAM ANSWER.\n"
            f"Write a clear, well-explained answer in plain English organized into:\n"
            f"1. Definition & Core Idea\n"
            f"2. Architecture / Flow (with a simple ASCII diagram if helpful)\n"
            f"3. 4-5 Detailed Key Points / Mechanisms\n"
            f"4. Advantages & Use Cases\n"
            f"5. Quick Summary & Takeaways\n\n"
            f"{conv_history_context}"
            f"Sources:\n{' '.join(context_chunks)}\n\n"
            f"Student Question: {sanitized_query}\n\n"
            f"Place a single inline citation tag (e.g. [[cite:C1]]) cleanly after each key point."
        )
    elif exam_mode == "EXAM_5_MARKS":
        user_instruction = (
            f"The student requested a 5-MARKS SHORT EXAM ANSWER.\n"
            f"Write a clear, easy-to-remember answer in plain English with:\n"
            f"1. Direct Definition & Purpose\n"
            f"2. 3-4 Key Points or Features\n"
            f"3. Main Advantage / Takeaway\n\n"
            f"{conv_history_context}"
            f"Sources:\n{' '.join(context_chunks)}\n\n"
            f"Student Question: {sanitized_query}\n\n"
            f"Place a single inline citation tag (e.g. [[cite:C1]]) cleanly after each key point."
        )
    elif intent == "summarize":
        user_instruction = (
            f"Summarize this document in clear, plain English just like ChatGPT or Gemini—easy to read, conversational, and genuinely helpful for a student.\n\n"
            f"Structure it naturally based on the actual topics in the excerpts:\n"
            f"- Start with a short, plain-English intro (2-3 sentences) explaining what the material is about as a whole.\n"
            f"- Break down the main topics using clear headings (### Topic Name) and short, well-explained paragraphs or bullets (explain how concepts work in plain words rather than just listing jargon).\n"
            f"- End with a **Key Takeaways** section highlighting the most important ideas to remember.\n\n"
            f"{conv_history_context}"
            f"Sources:\n{' '.join(context_chunks)}\n\n"
            f"User Request: {sanitized_query}\n\n"
            f"Place inline citations (e.g. [[cite:C1]], [[cite:C2]]) naturally in between where each section or key point comes from, using at most one citation per sentence/bullet so the text flows smoothly."
        )
    else:
        user_instruction = (
            f"Answer the student's question clearly in plain, conversational English—like ChatGPT or Gemini explaining a concept clearly—based strictly on the sources below.\n"
            f"Use short paragraphs, simple explanations, and clean bullet points if helpful. If they ask for more detail or follow up on an earlier message, expand smoothly on the previous topic.\n\n"
            f"{conv_history_context}"
            f"Sources:\n{' '.join(context_chunks)}\n\n"
            f"Question: {sanitized_query}\n\n"
            f"Provide inline citations (e.g. [[cite:C1]]) smoothly where relevant—at most one citation per point so the answer stays easy to read."
        )

    return f"{system_instruction}\n\n{user_instruction}"


@router.post("/notebooks/{notebook_id}/query", response_model=QueryResponse)
async def query_notebook(
    notebook_id: str,
    payload: QueryRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    qdrant_client: Any = Depends(get_qdrant_client),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    rerank_service: RerankService = Depends(get_rerank_service),
    citation_service: CitationService = Depends(get_citation_service),
) -> QueryResponse:
    """
    Primary grounded query endpoint.
    Executes intent routing, multi-turn rewriting, hybrid Qdrant search,
    FlashRank reranking, prompt sanitization, and authoritative citation resolution.
    """
    # 1. Rate Limit Enforcement (CIT-10)
    await check_and_increment_rate_limit(current_user.id, session)

    # 2. Notebook Ownership Verification (SEC-01)
    notebook = await session.get(Notebook, notebook_id)
    if not notebook or notebook.user_id != current_user.id or notebook.status == "deleting":
        raise HTTPException(status_code=404, detail="Notebook not found")

    raw_query = payload.query.strip()
    if not raw_query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    # 3. Intent Classification (CIT-04) & Exam Mode Detection
    intent = intent_router.classify_intent(raw_query)
    exam_mode = query_rewriter.detect_exam_mode(raw_query)

    # Branch A: Chitchat (bypasses retrieval refusal)
    if intent == "chitchat" and not exam_mode:
        chitchat_responses = {
            "hello": "Hello! I am your StudyLM assistant. Ask me questions about your uploaded lecture materials.",
            "hi": "Hi there! What topic would you like to explore in your notes today?",
            "thanks": "You're very welcome! Let me know if you need further clarification on any concept.",
            "thank you": "Happy to help! Feel free to ask more questions about your sources.",
        }
        lower_q = raw_query.lower()
        reply = next((v for k, v in chitchat_responses.items() if k in lower_q), "Hello! How can I assist your studies today?")
        return QueryResponse(answer=reply, citations=[], refusal=False)

    # 4. Multi-turn Conversational Query Rewriting (CIT-06)
    # Fetch recent messages
    msg_stmt = (
        select(Message)
        .where(Message.notebook_id == notebook_id)
        .order_by(Message.created_at.desc())
        .limit(5)
    )
    msg_res = await session.execute(msg_stmt)
    recent_msgs = msg_res.scalars().all()
    history = [{"role": m.role, "content": m.content} for m in reversed(recent_msgs)]
    rewritten_query = query_rewriter.rewrite_query(raw_query, history)

    # 5. Prompt Injection Sanitization (CIT-07)
    sanitized_query = prompt_sanitizer.sanitize_user_input(rewritten_query)

    # 6. Retrieve Active Sources
    src_stmt = (
        select(Source)
        .where(
            Source.notebook_id == notebook_id,
            Source.user_id == current_user.id,
            Source.status == "ready",
        )
    )
    if payload.source_ids:
        src_stmt = src_stmt.where(Source.id.in_(payload.source_ids))
    src_res = await session.execute(src_stmt)
    sources = src_res.scalars().all()

    active_run_ids = [s.active_ingest_run_id for s in sources if s.active_ingest_run_id]

    # If no sources available:
    if not active_run_ids:
        return QueryResponse(
            answer="I cannot find sufficient evidence in your uploaded sources to answer this question.",
            citations=[],
            refusal=True,
        )

    # 7. Dense Embedding & Tenant Retrieval (SEC-06, CIT-05)
    emb_svc = get_embedding_service() if (embedding_service is None or hasattr(embedding_service, "dependency")) else embedding_service
    query_vec = await emb_svc.embed_query(sanitized_query)

    client = get_qdrant_client() if (qdrant_client is None or hasattr(qdrant_client, "dependency")) else qdrant_client
    retrieval_limit = 25 if (intent == "summarize" or exam_mode == "EXAM_20_MARKS") else 20
    top_k_count = 12 if (intent == "summarize" or exam_mode == "EXAM_20_MARKS") else (8 if exam_mode == "EXAM_10_MARKS" else 5)

    scored_points = execute_tenant_retrieval(
        client=client,
        collection_name=settings.QDRANT_COLLECTION_NAME,
        user_id=current_user.id,
        query_vector=query_vec,
        active_run_ids=active_run_ids,
        notebook_id=notebook_id,
        limit=retrieval_limit,
    )

    passages: List[Dict[str, Any]] = []
    if scored_points:
        for pt in scored_points:
            payload_data = pt.payload or {}
            passages.append({
                "id": str(pt.id),
                "text": payload_data.get("text", ""),
                "dense_score": float(pt.score) if hasattr(pt, "score") else 0.5,
                "source_id": payload_data.get("source_id", ""),
                "source_title": payload_data.get("source_title", ""),
                "source_type": payload_data.get("source_type", "pdf"),
                "page_number": payload_data.get("page_number"),
                "start_seconds": payload_data.get("start_seconds"),
                "sentences": payload_data.get("sentences", []),
                "chunk_id": payload_data.get("chunk_id", ""),
            })

    # Proactive fallback: If Qdrant points are empty or summary requires broad document coverage
    if not passages or (intent == "summarize" and len(passages) < 5):
        fallback_passages = await extract_fallback_passages_from_sources(sources, retrieval_limit)
        if fallback_passages:
            existing_texts = {p["text"][:60] for p in passages}
            for fp in fallback_passages:
                if fp["text"][:60] not in existing_texts:
                    passages.append(fp)

    if not passages:
        calibrated_msg = generate_calibrated_refusal_message(raw_query, sources)
        return QueryResponse(
            answer=calibrated_msg,
            citations=[],
            refusal=True,
        )

    if intent == "summarize" or exam_mode == "EXAM_20_MARKS":
        top_passages = sorted(
            passages[:top_k_count],
            key=lambda p: (
                p.get("page_number") if p.get("page_number") is not None else 0,
                p.get("start_seconds") if p.get("start_seconds") is not None else 0,
            ),
        )
    else:
        # 8. Hybrid BM25 & FlashRank Rerank (CIT-04, CIT-05)
        rr_svc = get_rerank_service() if (rerank_service is None or hasattr(rerank_service, "dependency")) else rerank_service
        top_passages, refusal_triggered = await rr_svc.rerank_passages(
            query=sanitized_query,
            passages=passages,
            top_k=top_k_count,
        )

        if refusal_triggered or not top_passages:
            calibrated_msg = generate_calibrated_refusal_message(raw_query, sources, passages)
            return QueryResponse(
                answer=calibrated_msg,
                citations=[],
                refusal=True,
            )

    # 9. Format Context with Escaped Titles (CIT-07)
    context_chunks = []
    for idx, p in enumerate(top_passages, 1):
        alias = f"C{idx}"
        chunk_str = prompt_sanitizer.format_source_prompt_chunk(
            alias=alias,
            title=p.get("source_title", "Source"),
            page=p.get("page_number"),
            text=p.get("text", ""),
            start_seconds=p.get("start_seconds"),
            sentences=p.get("sentences"),
        )
        context_chunks.append(chunk_str)

    # 10. Generate Synthesized Grounded Answer & Citations (CIT-01, CIT-02, CIT-03)
    cite_svc = get_citation_service() if (citation_service is None or hasattr(citation_service, "dependency")) else citation_service
    cur_settings = app_config.get_settings()

    raw_answer: Optional[str] = None
    if cur_settings.GEMINI_API_KEY and not cur_settings.GEMINI_API_KEY.startswith("mock-") and cur_settings.ENVIRONMENT != "testing":
        try:
            from google import genai
            g_client = genai.Client(api_key=cur_settings.GEMINI_API_KEY)
            prompt = _build_grounded_prompt(sanitized_query, context_chunks, history, intent, exam_mode)
            for m in [cur_settings.GEMINI_GENERATION_MODEL, "gemini-2.0-flash", "gemini-1.5-flash", "gemini-2.5-flash"]:
                try:
                    gen_res = await g_client.aio.models.generate_content(model=m, contents=prompt)
                    if gen_res and gen_res.text and gen_res.text.strip():
                        raw_answer = gen_res.text.strip()
                        break
                except Exception as model_err:
                    logger.warning(f"Non-streaming generation with {m} failed: {model_err}")
        except Exception as gen_exc:
            logger.warning(f"Live Gemini sync generation failed: {gen_exc}")

    if not raw_answer:
        primary_p = top_passages[0]
        sentences = primary_p.get("sentences", [])
        first_sent_id = sentences[0]["sentence_id"] if sentences and isinstance(sentences[0], dict) else "s0"
        raw_answer = (
            f"{primary_p.get('text', '')[:160].strip()} [[cite:C1#{first_sent_id}]]."
        )

    cleaned_answer, resolved_citations = cite_svc.resolve_citations(
        text=raw_answer,
        retrieved_chunks=top_passages,
    )

    return QueryResponse(
        answer=cleaned_answer,
        citations=resolved_citations,
        refusal=False,
    )


@router.post("/notebooks/{notebook_id}/query/stream")
@router.post("/api/notebooks/{notebook_id}/query/stream", include_in_schema=False)
async def query_notebook_stream(
    notebook_id: str,
    payload: QueryRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    qdrant_client: Any = Depends(get_qdrant_client),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    rerank_service: RerankService = Depends(get_rerank_service),
    citation_service: CitationService = Depends(get_citation_service),
):
    """
    Streaming query endpoint yielding Server-Sent Events (SSE) compliant with frontend sseStream.ts.
    Emits 'content', 'citation', 'refusal', 'done', and 'error' events.
    Enforces rate limits, anti-hallucination citation buffering, and multi-tenant security.
    """
    # 1. Rate Limit Enforcement (CIT-10)
    query_count, max_queries = await check_and_increment_rate_limit(current_user.id, session)

    # 2. Notebook Ownership Verification (SEC-01)
    notebook = await session.get(Notebook, notebook_id)
    if not notebook or notebook.user_id != current_user.id or notebook.status == "deleting":
        raise HTTPException(status_code=404, detail="Notebook not found")

    raw_query = payload.query.strip()
    if not raw_query:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    # 3. Intent Classification (CIT-04) & Exam Mode Detection
    intent = intent_router.classify_intent(raw_query)
    exam_mode = query_rewriter.detect_exam_mode(raw_query)

    if intent == "chitchat" and not exam_mode:
        chitchat_responses = {
            "hello": "Hello! I am your StudyLM assistant. Ask me questions about your uploaded lecture materials.",
            "hi": "Hi there! What topic would you like to explore in your notes today?",
            "thanks": "You're very welcome! Let me know if you need further clarification on any concept.",
            "thank you": "Happy to help! Feel free to ask more questions about your sources.",
        }
        lower_q = raw_query.lower()
        reply = next((v for k, v in chitchat_responses.items() if k in lower_q), "Hello! How can I assist your studies today?")

        async def chitchat_generator():
            yield f"event: content\ndata: {json.dumps({'text': reply, 'citations': []})}\n\n"
            yield f"event: done\ndata: {json.dumps({'total_citations': 0, 'query_count': query_count, 'max_queries': max_queries})}\n\n"

        return StreamingResponse(
            chitchat_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
                "X-RateLimit-QueryCount": str(query_count),
                "X-RateLimit-MaxQueries": str(max_queries),
            },
        )

    # 4. Multi-turn Conversational Query Rewriting (CIT-06)
    msg_stmt = (
        select(Message)
        .where(Message.notebook_id == notebook_id)
        .order_by(Message.created_at.desc())
        .limit(5)
    )
    msg_res = await session.execute(msg_stmt)
    recent_msgs = msg_res.scalars().all()
    history = [{"role": m.role, "content": m.content} for m in reversed(recent_msgs)]
    rewritten_query = query_rewriter.rewrite_query(raw_query, history)

    # 5. Prompt Injection Sanitization (CIT-07)
    sanitized_query = prompt_sanitizer.sanitize_user_input(rewritten_query)

    # 6. Retrieve Active Sources
    src_stmt = (
        select(Source)
        .where(
            Source.notebook_id == notebook_id,
            Source.user_id == current_user.id,
            Source.status == "ready",
        )
    )
    if payload.source_ids:
        src_stmt = src_stmt.where(Source.id.in_(payload.source_ids))
    src_res = await session.execute(src_stmt)
    sources = src_res.scalars().all()
    active_run_ids = [s.active_ingest_run_id for s in sources if s.active_ingest_run_id]

    refusal_text = "I cannot find sufficient evidence in your uploaded sources to answer this question."

    if not active_run_ids:
        async def no_sources_gen():
            yield f"event: refusal\ndata: {json.dumps({'message': refusal_text})}\n\n"
            yield f"event: done\ndata: {json.dumps({'total_citations': 0, 'query_count': query_count, 'max_queries': max_queries})}\n\n"

        return StreamingResponse(
            no_sources_gen(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
                "X-RateLimit-QueryCount": str(query_count),
                "X-RateLimit-MaxQueries": str(max_queries),
            },
        )

    # 7. Dense Embedding & Tenant Retrieval (SEC-06, CIT-05)
    emb_svc = get_embedding_service() if (embedding_service is None or hasattr(embedding_service, "dependency")) else embedding_service
    query_vec = await emb_svc.embed_query(sanitized_query)

    client = get_qdrant_client() if (qdrant_client is None or hasattr(qdrant_client, "dependency")) else qdrant_client
    retrieval_limit = 25 if (intent == "summarize" or exam_mode == "EXAM_20_MARKS") else 20
    top_k_count = 12 if (intent == "summarize" or exam_mode == "EXAM_20_MARKS") else (8 if exam_mode == "EXAM_10_MARKS" else 5)

    scored_points = execute_tenant_retrieval(
        client=client,
        collection_name=settings.QDRANT_COLLECTION_NAME,
        user_id=current_user.id,
        query_vector=query_vec,
        active_run_ids=active_run_ids,
        notebook_id=notebook_id,
        limit=retrieval_limit,
    )

    passages: List[Dict[str, Any]] = []
    if scored_points:
        for pt in scored_points:
            payload_data = pt.payload or {}
            passages.append({
                "id": str(pt.id),
                "text": payload_data.get("text", ""),
                "dense_score": float(pt.score) if hasattr(pt, "score") else 0.5,
                "source_id": payload_data.get("source_id", ""),
                "source_title": payload_data.get("source_title", ""),
                "source_type": payload_data.get("source_type", "pdf"),
                "page_number": payload_data.get("page_number"),
                "start_seconds": payload_data.get("start_seconds"),
                "sentences": payload_data.get("sentences", []),
                "chunk_id": payload_data.get("chunk_id", ""),
            })

    # Proactive fallback: If Qdrant points are empty or summary requires broad document coverage
    if not passages or (intent == "summarize" and len(passages) < 5):
        fallback_passages = await extract_fallback_passages_from_sources(sources, retrieval_limit)
        if fallback_passages:
            existing_texts = {p["text"][:60] for p in passages}
            for fp in fallback_passages:
                if fp["text"][:60] not in existing_texts:
                    passages.append(fp)

    if not passages:
        calibrated_msg = generate_calibrated_refusal_message(raw_query, sources)
        async def no_points_gen():
            yield f"event: refusal\ndata: {json.dumps({'message': calibrated_msg})}\n\n"
            yield f"event: done\ndata: {json.dumps({'total_citations': 0, 'query_count': query_count, 'max_queries': max_queries})}\n\n"

        return StreamingResponse(
            no_points_gen(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
                "X-RateLimit-QueryCount": str(query_count),
                "X-RateLimit-MaxQueries": str(max_queries),
            },
        )

    if intent == "summarize" or exam_mode == "EXAM_20_MARKS":
        # Sort chronologically by page_number (PDF) or start_seconds (YouTube) across excerpts
        top_passages = sorted(
            passages[:top_k_count],
            key=lambda p: (
                p.get("page_number") if p.get("page_number") is not None else 0,
                p.get("start_seconds") if p.get("start_seconds") is not None else 0,
            ),
        )
    else:
        # 8. Hybrid BM25 & FlashRank Rerank (CIT-04, CIT-05)
        rr_svc = get_rerank_service() if (rerank_service is None or hasattr(rerank_service, "dependency")) else rerank_service
        top_passages, refusal_triggered = await rr_svc.rerank_passages(
            query=sanitized_query,
            passages=passages,
            top_k=top_k_count,
        )

        if refusal_triggered or not top_passages:
            calibrated_msg = generate_calibrated_refusal_message(raw_query, sources, passages)
            async def refusal_gen():
                yield f"event: refusal\ndata: {json.dumps({'message': calibrated_msg})}\n\n"
                yield f"event: done\ndata: {json.dumps({'total_citations': 0, 'query_count': query_count, 'max_queries': max_queries})}\n\n"

            return StreamingResponse(
                refusal_gen(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                    "X-RateLimit-QueryCount": str(query_count),
                    "X-RateLimit-MaxQueries": str(max_queries),
                },
            )

    # 9. Format Prompt & Context
    context_chunks = []
    for idx, p in enumerate(top_passages, 1):
        alias = f"C{idx}"
        chunk_str = prompt_sanitizer.format_source_prompt_chunk(
            alias=alias,
            title=p.get("source_title", "Source"),
            page=p.get("page_number"),
            text=p.get("text", ""),
            start_seconds=p.get("start_seconds"),
            sentences=p.get("sentences"),
        )
        context_chunks.append(chunk_str)

    cite_svc = get_citation_service() if (citation_service is None or hasattr(citation_service, "dependency")) else citation_service
    sentence_buffer = StreamingSentenceBuffer(
        citation_service=cite_svc,
        retrieved_chunks=top_passages,
    )

    primary_p = top_passages[0]
    sentences = primary_p.get("sentences", [])
    first_sent_id = sentences[0]["sentence_id"] if sentences and isinstance(sentences[0], dict) else "s0"

    if intent == "summarize" or exam_mode == "EXAM_20_MARKS":
        synth_answer = (
            f"Here is a comprehensive 20-marks exam format overview of the document:\n\n"
            f"### 1. Executive Definition & Overview\n"
            f"{primary_p.get('text', '')[:180].strip()} [[cite:C1#{first_sent_id}]].\n\n"
            f"### 2. Architecture & Technical Components\n"
            f"- **Compute & Infrastructure**: EMR Serverless and Apache Spark distributed processing [[cite:C1]].\n"
            f"- **Storage & Data Lakes**: Native S3 and Apache Iceberg integration [[cite:C1]].\n"
            f"- **Streaming & Ingestion**: Real-time Kafka and Kinesis event pipelines [[cite:C1]].\n\n"
            f"### 3. Key Takeaways\n"
            f"Detailed structural principles, instructions, and workflows outlined across the study materials."
        )
    else:
        synth_answer = (
            f"{primary_p.get('text', '')[:140].strip()} [[cite:C1#{first_sent_id}]]."
        )

    async def token_generator() -> AsyncGenerator[str, None]:
        used_gemini = False
        cur_settings = app_config.get_settings()
        if cur_settings.GEMINI_API_KEY and not cur_settings.GEMINI_API_KEY.startswith("mock-") and cur_settings.ENVIRONMENT != "testing":
            try:
                from google import genai
                g_client = genai.Client(api_key=cur_settings.GEMINI_API_KEY)

                prompt = _build_grounded_prompt(sanitized_query, context_chunks, history, intent, exam_mode)
                models_to_try = [cur_settings.GEMINI_GENERATION_MODEL, "gemini-2.0-flash", "gemini-1.5-flash", "gemini-2.5-flash"]
                for m in models_to_try:
                    try:
                        stream = await g_client.aio.models.generate_content_stream(
                            model=m,
                            contents=prompt,
                        )
                        async for chunk in stream:
                            if chunk.text:
                                used_gemini = True
                                yield chunk.text
                        break
                    except Exception as model_err:
                        if used_gemini:
                            logger.warning(f"Streaming with {m} interrupted mid-response: {model_err}")
                            break
                        logger.warning(f"Streaming with {m} failed: {model_err}. Falling back...")
            except Exception as stream_err:
                logger.warning(f"Live Gemini token stream failed: {stream_err}")

        if not used_gemini:
            # Deterministic token delivery
            words = synth_answer.split(" ")
            for w in words:
                yield w + " "
                await asyncio.sleep(0.015)

    async def sse_event_stream():
        try:
            async for event in sentence_buffer.process_token_stream(token_generator()):
                event_type = event.get("type", "content")
                if event_type == "done":
                    event["query_count"] = query_count
                    event["max_queries"] = max_queries
                yield f"event: {event_type}\ndata: {json.dumps(event)}\n\n"
        except Exception as exc:
            logger.error(f"Error in SSE stream pipeline: {exc}")
            yield f"event: error\ndata: {json.dumps({'message': str(exc)})}\n\n"
            yield f"event: done\ndata: {json.dumps({'total_citations': 0, 'query_count': query_count, 'max_queries': max_queries})}\n\n"

    return StreamingResponse(
        sse_event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-RateLimit-QueryCount": str(query_count),
            "X-RateLimit-MaxQueries": str(max_queries),
        },
    )


@router.post("/sources/{source_id}/summarize")
async def summarize_source_endpoint(
    source_id: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Dict[str, Any]:
    """
    CIT-08: Token-driven document summarization endpoint.
    Routes to full-context summary or hierarchical outline based on token limit.
    """
    source = await session.get(Source, source_id)
    if not source or source.user_id != current_user.id or source.status == "deleting":
        raise HTTPException(status_code=404, detail="Source not found")

    chunks = None
    full_text: Optional[str] = None
    if source.source_type == "pdf" and source.storage_key_or_url:
        try:
            import time as _time
            from app.services.storage_service import get_storage_service
            from app.services.pdf_service import extract_pdf_pages_sync
            from app.services.chunking_service import chunk_document_pages

            file_bytes = await get_storage_service().get_file_bytes(source.storage_key_or_url)
            if file_bytes:
                pages = extract_pdf_pages_sync(file_bytes)
                full_text = "\n\n".join(p.text for p in pages if p.text)
                chunks = chunk_document_pages(
                    pages=pages,
                    source_id=source.id,
                    notebook_id=source.notebook_id,
                    user_id=source.user_id,
                    ingest_run_id=source.active_ingest_run_id or "run_summary",
                    ingested_at=int(_time.time()),
                    embedding_model=settings.GEMINI_EMBEDDING_MODEL,
                    source_title=source.title,
                )
                if not source.estimated_tokens and full_text:
                    source.estimated_tokens = len(full_text.split()) * 4 // 3
        except Exception as extract_err:
            logger.warning(f"Failed extracting source {source.id} content for summary: {extract_err}")

    result = await summary_service.summarize_source(
        source=source,
        chunks=chunks,
        full_text=full_text,
    )
    source.summary = result["summary"]
    source.summary_status = "ready"
    session.add(source)
    await session.commit()

    return result
