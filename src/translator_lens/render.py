from __future__ import annotations

from dataclasses import dataclass
import textwrap

from translator_lens.geometry import Rect
from translator_lens.ocr import OcrTextBlock


@dataclass(frozen=True, slots=True)
class TranslatedBlock:
    source: OcrTextBlock
    translated_text: str
    skipped_duplicate: bool = False
    error: str = ""


@dataclass(frozen=True, slots=True)
class OverlayPatch:
    rect: Rect
    text: str
    font_size: int
    lines: tuple[str, ...]


def layout_overlay_patches(
    blocks: list[TranslatedBlock],
    bounds: Rect,
    padding: int = 8,
    min_confidence: float = 20.0,
) -> list[OverlayPatch]:
    """Create transparent-window patch geometry without rendering a screenshot."""

    patches: list[OverlayPatch] = []
    for block in blocks:
        text = (block.translated_text or "").strip()
        if not text or block.source.confidence < min_confidence:
            continue
        rect = _padded_rect(
            block.source.rect,
            bounds.width,
            bounds.height,
            padding=_padding_for_block(block, padding),
        )
        font_size, lines = _fit_overlay_text(text, rect.width, rect.height)
        patches.append(OverlayPatch(rect=rect, text=text, font_size=font_size, lines=tuple(lines)))
    return patches


def _padding_for_block(block: TranslatedBlock, default: int) -> int:
    if block.source.words:
        return default
    longest_side = max(block.source.rect.width, block.source.rect.height)
    return max(default, min(32, int(longest_side * 0.05)))


def _padded_rect(rect: Rect, image_width: int, image_height: int, padding: int) -> Rect:
    return Rect(
        max(0, rect.left - padding),
        max(0, rect.top - padding),
        min(image_width, rect.right + padding),
        min(image_height, rect.bottom + padding),
    ).require_non_empty()


def _fit_overlay_text(text: str, width: int, height: int) -> tuple[int, list[str]]:
    if not text:
        return 10, [""]
    usable_width = max(1, width - 16)
    usable_height = max(1, height - 12)
    max_size = max(7, min(42, usable_height))
    for size in range(max_size, 6, -1):
        max_chars = max(1, int(usable_width / max(4, size * 0.72)))
        lines = _wrap_plain_text(text, max_chars)
        estimated_height = len(lines) * size * 1.35
        estimated_width = max((len(line) for line in lines), default=0) * size * 0.72
        if estimated_height <= usable_height and estimated_width <= usable_width:
            return size, lines
    return 7, _wrap_plain_text(text, max(1, int(usable_width / 5)))


def _wrap_plain_text(text: str, max_chars: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.splitlines() or [text]:
        wrapped = textwrap.wrap(
            paragraph,
            width=max_chars,
            break_long_words=True,
            replace_whitespace=True,
        )
        lines.extend(wrapped or [""])
    return lines[:12]
