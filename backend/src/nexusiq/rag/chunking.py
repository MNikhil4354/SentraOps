"""Structure-aware Markdown and text chunking utilities."""

from __future__ import annotations

import re

HEADING_SPLIT_RE = re.compile(r"(?=^#{1,3}\s+)", flags=re.MULTILINE)


def chunk_markdown(
    text: str,
    max_chars: int = 600,
    overlap: int = 100,
) -> list[str]:
    """Split Markdown by headings first, then apply overlapping sliding windows if needed."""
    cleaned = text.strip()
    if not cleaned:
        return []

    sections = [sec.strip() for sec in HEADING_SPLIT_RE.split(cleaned) if sec.strip()]
    chunks: list[str] = []

    for section in sections:
        if len(section) <= max_chars:
            chunks.append(section)
            continue

        start = 0
        step = max(1, max_chars - overlap)
        while start < len(section):
            end = start + max_chars
            piece = section[start:end].strip()
            if piece:
                chunks.append(piece)
            if end >= len(section):
                break
            start += step

    return chunks
