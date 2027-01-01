"""Bounded generation for JSON and SSE queries, with source-only degradation."""
import asyncio
import logging
import re
from contextlib import asynccontextmanager

from app import telemetry

logger = logging.getLogger("studylm.answers")


def excerpt(passage):
    sentences = passage.get("sentences") or []
    first = sentences[0] if sentences and isinstance(sentences[0], dict) else {}
    text = first.get("text") or passage.get("text", "")
    # Source text cannot introduce additional citation markers.
    text = re.sub(r"\[+\s*cite\s*:[^\]]*\]+", "", text, flags=re.I).strip()
    if len(text) > 400:
        text = text[:400].rstrip() + "…"
    marker = first.get("sentence_id", "")
    key = f"C1#{marker}" if re.fullmatch(r"s\d+", marker) else "C1"
    return f"Generation unavailable. Source excerpt: {text} [[cite:{key}]]"


@asynccontextmanager
async def _models(settings):
    from google import genai
    from google.genai import types

    options = types.HttpOptions(timeout=20000, retry_options=types.HttpRetryOptions(attempts=1))
    with genai.Client(api_key=settings.GEMINI_API_KEY, http_options=options) as client:
        async with client.aio as api:
            yield api.models


async def generate(settings, prompt, passage, *, stream):
    mode = "stream" if stream else "json"
    started = False
    if settings.ENVIRONMENT != "testing" and settings.GEMINI_API_KEY and not settings.GEMINI_API_KEY.startswith("mock-"):
        try:
            async with _models(settings) as api:
                models = dict.fromkeys([settings.GEMINI_GENERATION_MODEL, *settings.GEMINI_FALLBACK_MODELS])
                for model in models:
                    usage = None
                    try:
                        if stream:
                            chunks = await api.generate_content_stream(model=model, contents=prompt)
                            async for chunk in chunks:
                                usage = chunk.usage_metadata or usage
                                if chunk.text:
                                    started = True
                                    yield chunk.text
                        else:
                            reply = await api.generate_content(model=model, contents=prompt)
                            usage = reply.usage_metadata
                            if reply.text and reply.text.strip():
                                started = True
                                yield reply.text.strip()
                        if started:
                            telemetry.generation(mode, "success", usage, model=model)
                            return
                        telemetry.generation(mode, "empty", usage, model=model)
                    except Exception as exc:
                        telemetry.generation(mode, "interrupted" if started else "failed", usage, model=model)
                        logger.warning("Generation failed (%s)", type(exc).__name__)
                        if started:
                            raise
                        if getattr(exc, "code", None) in (400, 401, 403):
                            break
        except Exception as exc:
            if started:
                raise RuntimeError("Response interrupted") from None
            logger.warning("Generation unavailable (%s)", type(exc).__name__)
    telemetry.generation(mode, "excerpt")
    yield excerpt(passage)


NO_SUPPORT = "I couldn't verify this answer against the selected sources."


# High-risk literals that must appear in the specific cited quote, not just elsewhere
# in the notebook. Avoid treating numbered lists and citation IDs as factual figures.
_FIGURE = re.compile(
    r"[$€£₹]\s*\d[\d,]*(?:\.\d+)?|"
    r"(?<!\w)\d[\d,]*(?:\.\d+)?\s*(?:%|euros?\b|dollars?\b|rupees?\b|USD\b|EUR\b|INR\b)|"
    r"\b(?:19|20)\d{2}\b", re.I)
_MARKER = re.compile(r"\[\[cite:(\d+)\]\]")


def _figures(text):
    return {re.sub(r"[\s,]", "", m.group().casefold()) for m in _FIGURE.finditer(text)}


def figures_supported(text, quotes):
    """True for grounded figures, False for mismatches, None when awaiting a marker."""
    start = 0
    for marker in _MARKER.finditer(text):
        claim = text[start:marker.start()]
        values = _figures(claim)
        if values and not values.issubset(_figures(quotes.get(int(marker[1]), ""))):
            return False
        start = marker.end()
    return None if _figures(text[start:]) else True


async def guard_figures(events):
    """Hold a risky sentence until its marker arrives, including reused citations."""
    quotes = {}
    pending = []
    text = ""
    async for event in events:
        if event["type"] == "done" and not pending:
            yield event
            return
        quotes.update((c["marker_id"], c["quote"]) for c in event.get("citations", []))
        text += event.get("text", "")
        supported = figures_supported(text, quotes)
        if supported is False or event["type"] == "done" or (supported is None and len(text) > 8192):
            yield {"type": "refusal", "message": NO_SUPPORT}
            yield {"type": "done", "total_citations": 0}
            return
        pending.append(event)
        if supported:
            for part in pending:
                yield part
            pending.clear()
            text = ""


async def require_citation(events):
    """Hold the introduction until a citation resolves, including split SSE markers."""
    pending = []
    size = 0
    verified = False
    async for event in events:
        if verified:
            yield event
        elif event["type"] == "done":
            yield {"type": "refusal", "message": NO_SUPPORT}
            yield event
        elif event.get("citations"):
            verified = True
            for part in pending:
                yield part
            pending.clear()
            yield event
        else:
            size += len(event.get("text", ""))
            if size > 8192:
                yield {"type": "refusal", "message": NO_SUPPORT}
                yield {"type": "done", "total_citations": 0}
                return
            pending.append(event)


_CURRENCIES = {
    "euro": r"€|\b(?:eur|euros?)\b",
    "dollar": r"\$|\b(?:usd|dollars?)\b",
    "rupee": r"₹|\b(?:inr|rupees?)\b",
    "pound": r"£|\b(?:gbp|pounds?)\b",
}
_ACTOR = re.compile(r"^which \w+ (\w{3,}ed)\b", re.I)
_PRICE_UNIT = re.compile(r"\bin (euro|dollar|rupee|pound)s?\s*[?.!]?\s*$", re.I)


def is_fact_lookup(query, intent, exam_mode):
    """Keep summaries, compound requests and explanations on the normal streaming path."""
    return bool(not exam_mode and intent != "summarize" and len(query) <= 160
                and (re.match(r"^(?:where|when|how many|how much|(?:in )?(?:what|which) "
                              r"(?:year|country|date)|what (?:is|was) the exact)\b", query.strip(), re.I)
                     or _ACTOR.match(query.strip())
                     or (query.lower().startswith("what ") and _PRICE_UNIT.search(query)))
                and not re.search(r"\b(?:explain|why|compare|describe|and how|and what)\b|\?\s*\S", query, re.I))


def resolve_fact(query, raw, resolver, passages):
    """A single fact must be traceable to one relevant sentence. Never emit extra claims."""
    if not raw.strip() or len(raw) > 8192:
        return NO_SUPPORT, []
    _, refs = resolver.resolve_citations(raw, passages)
    if not refs:
        return NO_SUPPORT, []
    ignored = {"where", "when", "what", "which", "many", "much", "year", "country",
               "date", "from", "does", "must", "were", "that", "this", "have", "with"}
    terms = set(re.findall(r"\w{4,}", query.casefold())) - ignored
    for ref in refs:
        quote = ref.quote.strip()
        if not quote or len(quote) > 600 or re.search(r"\[+\s*cite\s*:", quote, re.I):
            continue
        words = set(re.findall(r"\w+", quote.casefold()))
        if terms and not terms.intersection(words):
            continue
        if re.search(r"\b(?:what|which) year\b", query, re.I) and not re.search(r"\b\d{4}\b", quote):
            continue
        # A nearby amount or date cannot establish a different requested unit or attribute.
        actor = _ACTOR.match(query.strip())
        if actor and actor[1].casefold() not in words:
            continue
        currency = _PRICE_UNIT.search(query)
        if currency and not re.search(_CURRENCIES[currency[1].lower()], quote, re.I):
            continue
        attribute = re.search(r"\b(?:the exact|how many) (\w+)", query.casefold())
        if attribute and attribute[1] not in words:
            continue
        prefix = "Generation unavailable. Source excerpt: " if raw.startswith("Generation unavailable.") else ""
        return prefix + quote + " [[cite:1]]", [ref.model_copy(update={"marker_id": 1})]
    return NO_SUPPORT, []


async def fact_events(query, tokens, resolver, passages):
    """Buffer only short fact lookups so unsupported prose cannot leak before verification."""
    raw = ""
    async for token in tokens:
        if len(raw) + len(token) > 8192:
            raw = ""
            break
        raw += token
    answer, refs = resolve_fact(query, raw, resolver, passages)
    if refs:
        yield {"type": "content", "text": answer, "citations": [c.model_dump() for c in refs]}
    else:
        yield {"type": "refusal", "message": NO_SUPPORT}
    yield {"type": "done", "total_citations": len(refs)}
