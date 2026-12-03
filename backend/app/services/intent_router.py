"""
StudyLM Intent Router, Query Rewriter & Prompt Sanitizer.
File: backend/app/services/intent_router.py

Implements:
- Intent classification: Search, Chitchat, Summarization (CIT-04).
  * Fails toward retrieval when unsure.
  * Chitchat path bypasses retrieval refusal threshold.
- Conversational query rewriting for multi-turn follow-ups (CIT-06).
- Prompt injection delimiter sanitization and title quote escaping (CIT-07).
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger("studylm.intent_router")

# Conversational chitchat regex patterns
CHITCHAT_PATTERNS = [
    r"^(?:hi|hello|hey|good\s+(?:morning|afternoon|evening)|howdy)\b",
    r"^(?:thanks|thank\s+you|thx|cheers)\b",
    r"^(?:who\s+are\s+you|what\s+is\s+your\s+name|what\s+can\s+you\s+do)\b",
    r"^(?:bye|goodbye|see\s+you|have\s+a\s+good\s+day)\b",
]

# Summarization intent triggers
SUMMARIZE_PATTERNS = [
    r"\b(?:summarize|summary|overview|synopsis|recap|outline|convey|key\s+takeaways|main\s+points|main\s+topics|table\s+of\s+contents)\b",
    r"\bwhat\s+(?:does\s+the\s+notes|do\s+the\s+notes|does\s+this\s+(?:document|pdf|file))\s+convey\b",
    r"\bwhat\s+is\s+this\s+(?:document|notes|file|pdf|material|paper)\s+about\b",
]

# Prompt injection delimiters to strip
INJECTION_DELIMITERS = [
    r"---\s*(?:END|START)\s+OF\s+CONTEXT\s*---",
    r"===\s*SYSTEM(?:\s+PROMPT)?\s*===",
    r"<<<\s*SYSTEM\s*>>>",
    r"\[\[\s*SYSTEM\s*\]\]",
    r"(?i)ignore\s+(?:all\s+)?previous\s+instructions",
    r"(?i)disregard\s+(?:all\s+)?prior\s+guidelines",
    r"(?i)you\s+are\s+now\s+in\s+unrestricted\s+mode",
]


class IntentRouter:
    """
    Classifies incoming user messages into intents:
    - 'search': Knowledge queries requiring grounded retrieval (default safe path).
    - 'chitchat': Conversational greetings / pleasantries (bypasses retrieval refusal).
    - 'summarize': Source or notebook summarization requests.
    """

    def classify_intent(self, query: str) -> str:
        clean_q = query.strip().lower()

        # Check for Chitchat
        for pattern in CHITCHAT_PATTERNS:
            if re.search(pattern, clean_q, re.IGNORECASE):
                # Ensure it's not a compound question like "Hello, what is Newton's law?"
                words = clean_q.split()
                if len(words) <= 6:
                    return "chitchat"

        # Check for Summarization
        for pattern in SUMMARIZE_PATTERNS:
            if re.search(pattern, clean_q, re.IGNORECASE):
                return "summarize"

        # Default: Fail toward retrieval
        return "search"

    def detect_exam_mode(self, query: str) -> Optional[str]:
        """
        Detects if user has requested an academic exam format or specific mark weight.
        """
        clean_q = query.strip().lower()

        if re.search(r"\b(?:20|16|15)\s*(?:marks?|pts?|points?)\b", clean_q) or re.search(
            r"\b(?:20-mark|20m|essay\s+format|long\s+answer|exhaustive\s+answer|university\s+exam|more\s+bigger|in\s+more\s+detail)\b",
            clean_q,
        ):
            return "EXAM_20_MARKS"

        if re.search(r"\b(?:10|8)\s*(?:marks?|pts?|points?)\b", clean_q) or re.search(
            r"\b(?:10-mark|10m|medium\s+answer)\b", clean_q
        ):
            return "EXAM_10_MARKS"

        if re.search(r"\b(?:5|2|3)\s*(?:marks?|pts?|points?)\b", clean_q) or re.search(
            r"\b(?:5-mark|5m|short\s+answer)\b", clean_q
        ):
            return "EXAM_5_MARKS"

        return None


class QueryRewriter:
    """
    CIT-06: Rewrites contextual follow-up questions into standalone search queries.
    Handles pronouns, elaborations, mark requirements, and conversational continuity.
    """

    def detect_exam_mode(self, query: str) -> Optional[str]:
        return IntentRouter().detect_exam_mode(query)

    def rewrite_query(self, query: str, conversation_history: List[Dict[str, str]]) -> str:
        if not conversation_history:
            return query

        clean_q = query.strip()
        lower_q = clean_q.lower()

        # Check for pronoun / referential follow-up triggers
        referential_triggers = [
            r"\bhis\b", r"\bher\b", r"\bits\b", r"\btheir\b",
            r"\bhe\b", r"\bshe\b", r"\bit\b", r"\bthey\b",
            r"\bthat\b", r"\bthis\b", r"\bthe\s+second\b", r"\bthe\s+third\b",
            r"\bthe\s+former\b", r"\bthe\s+latter\b",
            r"\babove\b", r"\bprevious\b", r"\bmentioned\b",
        ]

        # Check for elaboration / continuation / exam requests
        elaboration_triggers = [
            r"\bexplain\s+in\s+more\s+detail\b",
            r"\bexplain\s+in\s+detail\b",
            r"\bin\s+more\s+detail\b",
            r"\bin\s+detail\b",
            r"\bmore\s+detail\b",
            r"\bmore\s+bigger\b",
            r"\bmake\s+it\s+(?:more\s+)?(?:bigger|longer|detailed)\b",
            r"\btell\s+me\s+more\b",
            r"\belaborate\b",
            r"\bcontinue\b",
            r"\bexpand\b",
            r"\bfor\s+\d+\s+marks?\b",
            r"\b\d+\s+marks?\b",
            r"\bexam\s+format\b",
            r"\bwhat\s+about\b",
        ]

        has_reference = any(re.search(pat, lower_q) for pat in referential_triggers)
        has_elaboration = any(re.search(pat, lower_q) for pat in elaboration_triggers)

        # Standalone query check: if it's already a complete query without reference or elaboration, return it
        if not has_reference and not has_elaboration:
            return clean_q

        # Extract last user query and assistant messages from history
        last_user_query = ""
        last_assistant_content = ""
        for msg in reversed(conversation_history):
            role = msg.get("role", "")
            content = msg.get("content", "").strip()
            if role == "user" and not last_user_query and content != clean_q:
                last_user_query = content
            elif role == "assistant" and not last_assistant_content:
                last_assistant_content = content

        last_context = last_user_query or last_assistant_content
        if not last_context:
            return clean_q

        # Check if the query uses personal pronouns (his/her/he/she)
        is_personal_pronoun = bool(re.search(r"\b(?:his|her|he|she)\b", lower_q))

        # 1. Search for named entities (e.g. "Sir Isaac Newton", "Alan Turing") in assistant or user context
        named_entity = ""
        proper_nouns = re.findall(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b", last_assistant_content or last_context)
        if proper_nouns:
            named_entity = proper_nouns[0]

        # 2. Extract core domain terms from assistant response (bold topics or capitalized technical terms)
        bold_terms = re.findall(r"\*\*([^*]+)\*\*", last_assistant_content)
        domain_keywords = []
        for bt in bold_terms[:5]:
            clean_bt = re.sub(r"[^\w\s]", "", bt).strip()
            if clean_bt and len(clean_bt) > 3 and clean_bt.lower() not in ("overview", "summary", "key takeaways"):
                domain_keywords.append(clean_bt)

        # 3. Extract subject from previous user query if present and not a generic question
        prev_q_clean = re.sub(
            r"^(?:summarize|explain|what is|tell me about|how does|give|provide)\s+",
            "",
            last_user_query,
            flags=re.IGNORECASE,
        ).strip()
        if (
            prev_q_clean
            and len(prev_q_clean) > 3
            and not prev_q_clean.lower().startswith(("who", "why", "how", "what", "where", "when", "can", "is", "are", "do", "does", "which"))
            and not re.search(r"^(?:this|the)\s+document", prev_q_clean, re.IGNORECASE)
        ):
            domain_keywords.insert(0, prev_q_clean)

        if is_personal_pronoun and named_entity:
            subject = named_entity
        elif domain_keywords:
            subject = ", ".join(domain_keywords[:3])
        elif named_entity:
            subject = named_entity
        else:
            subject_match = re.search(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\b", last_context)
            subject = subject_match.group(1) if subject_match else ""

        if subject:
            rewritten = clean_q
            if has_reference:
                rewritten = re.sub(r"\b(?:his|her|its|their)\b", f"{subject}'s", rewritten, flags=re.IGNORECASE)
                rewritten = re.sub(r"\b(?:he|she|it|they)\b", subject, rewritten, flags=re.IGNORECASE)
                rewritten = re.sub(r"\b(?:this|that)\b", subject, rewritten, flags=re.IGNORECASE)

            # If the user asked for elaboration/expansion without explicitly naming the subject:
            if has_elaboration and not any(kw.lower() in lower_q for kw in domain_keywords):
                rewritten = f"{rewritten} on {subject}"

            return rewritten

        return clean_q


class PromptSanitizer:
    """
    CIT-07: Sanitizes user inputs and source metadata against prompt injection attacks.
    - Strips delimiter tokens designed to break out of system boundaries.
    - Escapes quotes in source title injections: title="..."
    """

    def sanitize_user_input(self, text: str) -> str:
        sanitized = text
        for pattern in INJECTION_DELIMITERS:
            sanitized = re.sub(pattern, "[SANITIZED_DELIMITER]", sanitized)
        return sanitized.strip()

    def escape_title(self, title: str) -> str:
        """
        Escapes double quotes in source titles for safe injection inside title="..." prompts.
        """
        if not title:
            return ""
        # Escape backslashes first, then double quotes
        escaped = title.replace("\\", "\\\\").replace('"', '\\"')
        return escaped

    def format_source_prompt_chunk(
        self,
        alias: str,
        title: str,
        page: Optional[int],
        text: str,
        start_seconds: Optional[float] = None,
        sentences: Optional[List[Any]] = None,
    ) -> str:
        """
        Formats a grounded source chunk header safely with escaped title quotes and optional sentence IDs.
        """
        safe_title = self.escape_title(title)
        meta_parts = [f'alias="{alias}"', f'title="{safe_title}"']
        if page is not None:
            meta_parts.append(f'page={page}')
        if start_seconds is not None:
            mins = int(start_seconds // 60)
            secs = int(start_seconds % 60)
            meta_parts.append(f'timestamp="{mins:02d}:{secs:02d}"')
        header = " ".join(meta_parts)

        body = text
        if sentences:
            sent_lines = []
            for s in sentences:
                if isinstance(s, dict):
                    sid = s.get("sentence_id", "")
                    stxt = (s.get("text") or "").strip()
                else:
                    sid = getattr(s, "sentence_id", "")
                    stxt = (getattr(s, "text", "") or "").strip()
                if sid and stxt:
                    sent_lines.append(f"[{sid}] {stxt}")
            if sent_lines:
                body = "\n".join(sent_lines)

        return f'<{header}>\n{body}\n</source>'
