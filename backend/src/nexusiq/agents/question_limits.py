"""Known dataset limitations and safe handling of AI service outages."""

from __future__ import annotations

import re


def is_category_profit_question(question: str) -> bool:
    """Match simple requests for category profit without swallowing extra requests."""
    normalized = " ".join(question.casefold().split()).strip(" \"'“”‘’?!.")
    return bool(re.fullmatch(
        r"what (?:was|is|were) (?:the )?(?:total )?(?:profit|profits|profit margin|profit margins) "
        r"(?:for|of|by) (?:each|every) (?:product )?categor(?:y|ies)"
        r"(?: in (?:[a-z]+ \d{4}|\d{4}-\d{2}))?",
        normalized,
    ))


def is_provider_unavailable(error: BaseException) -> bool:
    """Recognize transient Google provider errors without exposing their contents."""
    visited: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in visited:
        visited.add(id(current))
        module = type(current).__module__
        if module.startswith(("google.", "langchain_google_genai")):
            status = getattr(current, "status_code", None)
            code = getattr(current, "code", None)
            if callable(code):
                code = code()
            message = str(current).upper()
            if status in (429, 503) or code in (429, 503) or (
                message.startswith(("503 UNAVAILABLE", "429 RESOURCE_EXHAUSTED"))
            ):
                return True
        current = current.__cause__ or current.__context__
    return False
