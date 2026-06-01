from __future__ import annotations

import re
import unicodedata


_LINE_HYPHEN_RE = re.compile(r"(\w)-\s*\n\s*(\w)")
_HORIZONTAL_SPACE_RE = re.compile(r"[ \t\f\v]+")
_NEWLINE_SPACE_RE = re.compile(r" *\n *")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def clean_ocr_text(text: str) -> str:
    """Normalize noisy OCR output without changing sentence content intentionally."""

    normalized = unicodedata.normalize("NFKC", text or "")
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    normalized = _LINE_HYPHEN_RE.sub(r"\1\2", normalized)
    normalized = _HORIZONTAL_SPACE_RE.sub(" ", normalized)
    normalized = _NEWLINE_SPACE_RE.sub("\n", normalized)
    normalized = _MULTI_NEWLINE_RE.sub("\n\n", normalized)
    return normalized.strip()


def has_meaningful_text(text: str) -> bool:
    cleaned = clean_ocr_text(text)
    return any(char.isalnum() for char in cleaned)
