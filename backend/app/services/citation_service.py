"""
StudyLM Authoritative Citation Resolution & Streaming Validation Service.
File: backend/app/services/citation_service.py

Implements:
- Inline custom token citation resolution [[cite:1]], [[cite:C1#s0]] (CIT-01).
- Anti-hallucination stripping: strips invalid / ungrounded markers cleanly (CIT-02).
- Metadata extraction strictly from Qdrant stored payload truth (CIT-03).
- Sentence-buffered SSE streaming validator preventing invalid markers escaping (CIT-11).
"""

from __future__ import annotations

import logging
import re
from typing import Any, AsyncGenerator, Dict, List, Optional, Set, Tuple

from app.models import ChunkPayload, ResolvedCitation, SentenceSpan

logger = logging.getLogger("studylm.citation_service")

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by", "can",
    "could", "did", "do", "does", "for", "from", "had", "has", "have", "he",
    "her", "here", "his", "how", "if", "in", "into", "is", "it", "its", "may",
    "might", "more", "most", "must", "no", "not", "of", "on", "or", "other",
    "our", "out", "over", "should", "so", "some", "such", "than", "that", "the",
    "their", "them", "then", "there", "these", "they", "this", "those", "to",
    "under", "up", "use", "used", "using", "was", "were", "what", "when",
    "where", "which", "while", "who", "will", "with", "within", "would",
}


def _tokenize_content(text: str) -> Set[str]:
    """Extracts canonicalized non-stopword content tokens, preserving C#/F#/.NET tokens."""
    if not text:
        return set()
    cleaned = re.sub(r"\[\[cite:[^\]]+\]\]|\[Citation Unverified\]", " ", text.lower())
    cleaned = re.sub(r"[`*_\[\]()]", " ", cleaned)
    raw_tokens = re.findall(r"[a-z0-9]+#?|[a-z0-9]+", cleaned)
    tokens: Set[str] = set()
    for tok in raw_tokens:
        if tok in _STOPWORDS:
            continue
        if len(tok) < 2 and tok != "c":
            continue
        # Canonicalize once so a single word never counts as multiple matches
        canon = tok
        if len(tok) > 4 and tok.endswith("ing"):
            canon = tok[:-3]
        elif len(tok) > 3 and tok.endswith("ed"):
            canon = tok[:-2]
        elif len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
            canon = tok[:-1]
        tokens.add(canon)
    return tokens


def _extract_claim_context(full_text: str, marker_start: int) -> str:
    """Extracts the claiming clause/sentence immediately preceding a citation marker."""
    prefix = full_text[:marker_start]
    # Look back to previous line break or sentence boundary
    last_nl = prefix.rfind("\n")
    last_dot = max(prefix.rfind(". "), prefix.rfind("? "), prefix.rfind("! "))
    start_idx = max(last_nl + 1, last_dot + 2, 0)
    clause = prefix[start_idx:].strip()
    if len(clause) < 20 and last_nl != -1:
        # Include bullet/line header context if short
        clause = prefix[max(0, last_nl - 120):].strip()
    return clause


def _score_sentence_overlap(claim_tokens: Set[str], sentence_text: str) -> float:
    """Computes content-word relevance between an LLM claim and a candidate source sentence."""
    if not claim_tokens or not sentence_text:
        return 0.0
    sent_tokens = _tokenize_content(sentence_text)
    if not sent_tokens:
        return 0.0
    overlap = claim_tokens & sent_tokens
    if not overlap:
        # Fallback prefix check for morphological variants (>=5 chars)
        fuzzy = 0.0
        for ct in claim_tokens:
            if len(ct) >= 5 and any(st.startswith(ct[:5]) or ct.startswith(st[:5]) for st in sent_tokens if len(st) >= 5):
                fuzzy += 0.7
        return fuzzy
    score = float(len(overlap))
    # Boost longer/specific domain terms (e.g. junit, nunit, sonarqube, c#)
    for tok in overlap:
        if "#" in tok or len(tok) >= 5:
            score += 0.5
    return score


class CitationService:
    """
    Authoritative citation resolution engine.
    Maps inline citation markers to verified ground-truth payloads stored in Qdrant.
    """

    # Regex matching [[cite:1]], [[cite:C1#s0]], [cite: C1], [cite: C1, C3], etc.
    CITATION_REGEX = re.compile(r"\[{1,2}cite:\s*([a-zA-Z0-9_#,\s]+)\]{1,2}")

    def build_citation_map(
        self,
        retrieved_chunks: List[Dict[str, Any]],
    ) -> Dict[str, Dict[str, Any]]:
        """
        Builds a lookup map from chunk aliases (C1, C2) and sentence IDs (s0, s1)
        to verified ground truth payload data.
        """
        lookup: Dict[str, Dict[str, Any]] = {}

        for idx, chunk_data in enumerate(retrieved_chunks, 1):
            alias = f"C{idx}"
            chunk_id = chunk_data.get("chunk_id", f"c_{idx}")
            source_id = chunk_data.get("source_id", "")
            source_title = chunk_data.get("source_title", "Untitled Source")
            source_type = chunk_data.get("source_type", "pdf")
            page_number = chunk_data.get("page_number")
            start_seconds = chunk_data.get("start_seconds")

            # Extract sentences
            raw_sentences = chunk_data.get("sentences", [])
            sentences: List[SentenceSpan] = []
            for s in raw_sentences:
                if isinstance(s, dict):
                    sentences.append(SentenceSpan(**s))
                elif isinstance(s, SentenceSpan):
                    sentences.append(s)

            # Build deep link
            if source_type == "youtube":
                video_id = chunk_data.get("video_id") or source_id
                deep_link = f"https://youtube.com/watch?v={video_id}&t={int(start_seconds or 0)}s"
            else:
                deep_link = f"/sources/{source_id}/view#page={page_number or 1}"

            # Store sentence-level entries first so chunk_info can access all_sentences
            sentence_infos: List[Dict[str, Any]] = []
            for s_idx, sent in enumerate(sentences):
                sent_key = f"{alias}#{sent.sentence_id}"
                sent_link = deep_link
                if source_type == "youtube" and sent.start_seconds is not None:
                    sent_link = f"https://youtube.com/watch?v={video_id}&t={int(sent.start_seconds)}s"

                sent_info = {
                    "source_id": source_id,
                    "source_title": source_title,
                    "source_type": source_type,
                    "page_number": page_number,
                    "bboxes": sent.bboxes,
                    "start_seconds": sent.start_seconds or start_seconds,
                    "deep_link": sent_link,
                    "quote": sent.text,
                    "alias": alias,
                    "sentence_id": sent.sentence_id,
                    "chunk_id": chunk_id,
                }
                sentence_infos.append(sent_info)
                lookup[sent_key] = sent_info
                # Also allow direct sentence id if unique
                if sent.sentence_id not in lookup:
                    lookup[sent.sentence_id] = sent_info

            # Store chunk-level entry with all candidate sentences for claim-based matching
            first_quote = sentences[0].text if sentences else chunk_data.get("text", "")[:100]
            first_bboxes = sentences[0].bboxes if sentences else []

            chunk_info = {
                "source_id": source_id,
                "source_title": source_title,
                "source_type": source_type,
                "page_number": page_number,
                "bboxes": first_bboxes,
                "start_seconds": start_seconds,
                "deep_link": deep_link,
                "quote": first_quote,
                "alias": alias,
                "chunk_id": chunk_id,
                "all_sentences": sentence_infos,
            }

            lookup[alias] = chunk_info
            lookup[str(idx)] = chunk_info  # allow numeric index [[cite:1]]

        return lookup

    def resolve_citations(
        self,
        text: str,
        retrieved_chunks: List[Dict[str, Any]],
        resolved_marker_map: Optional[Dict[str, int]] = None,
        counter_state: Optional[List[int]] = None,
        fallback_claim_context: str = "",
    ) -> Tuple[str, List[ResolvedCitation]]:
        """
        CIT-01, CIT-02, CIT-03:
        Resolves inline citation markers against stored Qdrant payload truth.
        - Valid markers are numbered sequentially: [[cite:1]], [[cite:2]], ...
        - Invalid / hallucinated markers are stripped cleanly from the answer text.
        - Accepts stateful resolved_marker_map and counter_state for multi-sentence streams.
        """
        lookup = self.build_citation_map(retrieved_chunks)
        resolved: List[ResolvedCitation] = []
        if resolved_marker_map is None:
            resolved_marker_map = {}
        if counter_state is None:
            counter_state = [1]

        def replace_marker(match: re.Match) -> str:
            raw_content = match.group(1).strip()
            # Split comma-separated citations if present, e.g. "C1, C3"
            keys = [k.strip() for k in raw_content.split(",") if k.strip()]
            claim_text = _extract_claim_context(text, match.start())
            if not claim_text and fallback_claim_context:
                claim_text = fallback_claim_context
            claim_tokens = _tokenize_content(claim_text)

            replacement_tokens = []
            for raw_key in keys:
                if raw_key in lookup:
                    data = lookup[raw_key]
                    is_chunk_level = "#" not in raw_key and isinstance(data.get("all_sentences"), list) and len(data["all_sentences"]) > 0

                    if is_chunk_level:
                        candidates = data["all_sentences"]
                        best_sent = None
                        best_score = 0.0
                        for cand in candidates:
                            sc = _score_sentence_overlap(claim_tokens, cand["quote"])
                            if sc > best_score:
                                best_score = sc
                                best_sent = cand

                        if best_sent is not None and best_score > 0:
                            data = best_sent
                        elif len(claim_tokens) >= 2 and len(candidates) > 1:
                            # Chunk has multiple sentences and none support this claim -> drop irrelevant citation
                            logger.info(
                                f"[SKIP_UNRELATED_CITE] Dropped unrelated chunk marker {raw_key} for claim '{claim_text[:80]}'"
                            )
                            continue
                    elif "#" in raw_key:
                        # Explicit C1#sN marker: if sN has 0 overlap while another sentence in the same chunk matches strongly, auto-correct
                        alias_prefix = raw_key.split("#", 1)[0]
                        parent_chunk = lookup.get(alias_prefix)
                        if (
                            parent_chunk
                            and isinstance(parent_chunk.get("all_sentences"), list)
                            and len(claim_tokens) >= 2
                            and _score_sentence_overlap(claim_tokens, data["quote"]) == 0
                        ):
                            best_sent = None
                            best_score = 0.0
                            for cand in parent_chunk["all_sentences"]:
                                sc = _score_sentence_overlap(claim_tokens, cand["quote"])
                                if sc > best_score:
                                    best_score = sc
                                    best_sent = cand
                            if best_sent is not None and best_score >= 2.0:
                                data = best_sent

                    # Disambiguate by source_id, page_number, start_seconds, and quote
                    canonical_key = (
                        f"{data['source_id']}_{data.get('page_number')}_"
                        f"{data.get('start_seconds')}_{data.get('quote')}"
                    )

                    if canonical_key in resolved_marker_map:
                        m_id = resolved_marker_map[canonical_key]
                    else:
                        m_id = counter_state[0]
                        counter_state[0] += 1
                        resolved_marker_map[canonical_key] = m_id
                        resolved.append(
                            ResolvedCitation(
                                marker_id=m_id,
                                source_id=data["source_id"],
                                source_title=data["source_title"],
                                source_type=data["source_type"],
                                page_number=data["page_number"],
                                bboxes=data["bboxes"],
                                start_seconds=data["start_seconds"],
                                deep_link=data["deep_link"],
                                quote=data["quote"],
                            )
                        )
                    replacement_tokens.append(f"[[cite:{m_id}]]")
                else:
                    # Hallucinated or non-existent marker: strip cleanly (CIT-02)
                    logger.warning(f"[STRIP_HALLUCINATED_CITE] Stripping ungrounded marker: {raw_key}")

            return " ".join(replacement_tokens)

        # Replace valid markers with normalized sequential [[cite:N]] and strip hallucinated
        cleaned_text = self.CITATION_REGEX.sub(replace_marker, text)
        # Collapse commas/slashes between consecutive citation markers: "[[cite:1]], [[cite:2]]" -> "[[cite:1]] [[cite:2]]"
        cleaned_text = re.sub(r"(\[\[cite:\d+\]\])\s*,\s*(?=\[\[cite:\d+\]\])", r"\1 ", cleaned_text)
        # Remove stray commas directly before a sentence-ending period: ",." or ", ." -> "."
        cleaned_text = re.sub(r"\s*,\s*\.", ".", cleaned_text)
        # Ensure citations placed before sentence-ending periods are placed after the period:
        # e.g. "grid [[cite:1]]." -> "grid. [[cite:1]]" (prevents orphaned line-wrapped punctuation)
        cleaned_text = re.sub(r"\s*((?:\[\[cite:\d+\]\]\s*)+)\.", r". \1", cleaned_text)
        # Fix spacing between citation tag and following word or punctuation
        cleaned_text = re.sub(r"(\]\])([A-Za-z])", r"\1 \2", cleaned_text)
        cleaned_text = re.sub(r"(\]\]\.)([A-Za-z])", r"\1 \2", cleaned_text)
        cleaned_text = re.sub(r"(\]\]\.?)(\d+\.)", r"\1 \2", cleaned_text)
        # Ensure punctuation followed directly by an uppercase letter (not in acronyms/decimals) has a space: e.g. ".It" -> ". It"
        cleaned_text = re.sub(r"([.!?])([A-Z][a-z])", r"\1 \2", cleaned_text)
        # Ensure numbered list items have space: e.g. "1.Spark" -> "1. Spark"
        cleaned_text = re.sub(r"(^|\n)(\d+\.)([A-Za-z])", r"\1\2 \3", cleaned_text)
        # Remove stray whitespace left before sentence punctuation (e.g. "claim ." -> "claim.") without altering ".NET"
        cleaned_text = re.sub(r"([^\S\n]+)([.,!?;:](?=\s|$|\[))", r"\2", cleaned_text)
        # Ensure Markdown headings (##-######) or punctuation-preceded # headings get double newline, without splitting tokens like C# or F#
        cleaned_text = re.sub(r"([^\n#A-Za-z0-9])(\#{2,6}\s+)", r"\1\n\n\2", cleaned_text)
        cleaned_text = re.sub(r"([:.\]!?;])(\#\s+)", r"\1\n\n\2", cleaned_text)
        # Ensure bullet points glued to periods are placed on new line
        cleaned_text = re.sub(r"(\.)\s+(\*\s+)", r"\1\n\2", cleaned_text)
        # Clean up any leftover double spaces without collapsing newlines
        cleaned_text = re.sub(r"[^\S\n]+", " ", cleaned_text).strip()

        return cleaned_text, resolved


class StreamingSentenceBuffer:
    """
    CIT-11: Sentence-level token buffer for SSE streaming validation.
    Buffers incoming LLM token chunks, detects complete sentences, validates
    citation markers before emitting events, preventing hallucinated markers from escaping.
    """

    def __init__(self, citation_service: CitationService, retrieved_chunks: List[Dict[str, Any]]):
        self.citation_service = citation_service
        self.retrieved_chunks = retrieved_chunks
        self.buffer = ""
        self.emitted_citations: List[ResolvedCitation] = []
        self.resolved_marker_map: Dict[str, int] = {}
        self.counter_state: List[int] = [1]
        self._last_claim_context: str = ""
        # Split only on sentence punctuation followed by whitespace (never mid-decimal like "4." before "0"), or on newlines
        self.sentence_end_pattern = re.compile(r"((?:(?<!\d)[.!?]+|\d+[.!?]+)\s+|\n+)")

    async def process_token_stream(
        self,
        token_stream: AsyncGenerator[str, None],
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        Yields validated sentence chunks as they complete in the stream.
        """
        is_first_chunk = True
        async for token in token_stream:
            self.buffer += token
            # Check for sentence boundaries
            while True:
                match = self.sentence_end_pattern.search(self.buffer)
                if not match:
                    break

                split_point = match.end()
                sentence_raw = self.buffer[:split_point]

                # Ensure we do not split prematurely across an unclosed citation bracket: e.g. "[[cite:C1"
                last_open = sentence_raw.rfind("[")
                last_close = sentence_raw.rfind("]")
                if last_open != -1 and last_open > last_close:
                    break

                # Keep trailing [[cite:...]] on the same sentence instead of splitting right before it
                remainder = self.buffer[split_point:]
                cite_tail = re.match(r"^(\s*(?:\[{1,2}cite:[^\]]*\]{1,2}\s*)+)", remainder)
                if cite_tail:
                    split_point += cite_tail.end()
                    sentence_raw = self.buffer[:split_point]
                elif re.match(r"^\s*\[(?:$|\[(?:$|c|ci|cit|cite))", remainder):
                    break

                self.buffer = self.buffer[split_point:]

                # Strip robotic introductory boilerplate on first chunk
                if is_first_chunk:
                    sentence_raw = re.sub(
                        r"^(?:based\s+on\s+(?:the\s+)?(?:provided\s+|uploaded\s+)?(?:sources|notes|materials|documents)[^:\n]*[:\n-]*\s*)",
                        "",
                        sentence_raw,
                        flags=re.IGNORECASE,
                    )
                    sentence_raw = re.sub(
                        r"^(?:according\s+to\s+(?:the\s+)?(?:provided\s+|uploaded\s+)?(?:sources|notes|materials|documents)[^:\n]*[:\n-]*\s*)",
                        "",
                        sentence_raw,
                        flags=re.IGNORECASE,
                    )
                    is_first_chunk = False

                # Preserve trailing whitespace (such as space or newline) from sentence_raw
                trailing_ws_match = re.search(r"(\s+)$", sentence_raw)
                trailing_ws = trailing_ws_match.group(1) if trailing_ws_match else " "

                # Resolve & validate citations in completed sentence using persistent stream mapping
                cleaned_sentence, new_cites = self.citation_service.resolve_citations(
                    sentence_raw,
                    self.retrieved_chunks,
                    resolved_marker_map=self.resolved_marker_map,
                    counter_state=self.counter_state,
                    fallback_claim_context=self._last_claim_context,
                )
                plain_part = re.sub(r"\[\[cite:\d+\]\]", "", cleaned_sentence).strip()
                if plain_part:
                    self._last_claim_context = plain_part
                self.emitted_citations.extend(new_cites)

                if cleaned_sentence.strip():
                    # Re-attach trailing space so consecutive streamed sentences don't merge without spaces
                    formatted_chunk = cleaned_sentence.rstrip() + trailing_ws
                    yield {
                        "type": "content",
                        "text": formatted_chunk,
                        "citations": [c.model_dump() for c in new_cites],
                    }

        # Flush remaining buffer at stream end
        if self.buffer.strip():
            remaining = self.buffer
            if is_first_chunk:
                remaining = re.sub(
                    r"^(?:based\s+on\s+(?:the\s+)?(?:provided\s+|uploaded\s+)?(?:sources|notes|materials|documents)[^:\n]*[:\n-]*\s*)",
                    "",
                    remaining,
                    flags=re.IGNORECASE,
                )
                remaining = re.sub(
                    r"^(?:according\s+to\s+(?:the\s+)?(?:provided\s+|uploaded\s+)?(?:sources|notes|materials|documents)[^:\n]*[:\n-]*\s*)",
                    "",
                    remaining,
                    flags=re.IGNORECASE,
                )
            cleaned_sentence, final_cites = self.citation_service.resolve_citations(
                remaining,
                self.retrieved_chunks,
                resolved_marker_map=self.resolved_marker_map,
                counter_state=self.counter_state,
                fallback_claim_context=self._last_claim_context,
            )
            self.emitted_citations.extend(final_cites)
            if cleaned_sentence:
                yield {
                    "type": "content",
                    "text": cleaned_sentence,
                    "citations": [c.model_dump() for c in final_cites],
                }

        # Final end-of-stream event
        yield {
            "type": "done",
            "total_citations": len(self.emitted_citations),
        }


# Global instance
_citation_service: Optional[CitationService] = None


def get_citation_service() -> CitationService:
    global _citation_service
    if _citation_service is None:
        _citation_service = CitationService()
    return _citation_service
