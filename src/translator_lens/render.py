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


def expand_ocr_blocks_to_bubbles(
    image: object,
    blocks: list[OcrTextBlock],
    max_expansion: int = 56,
) -> list[OcrTextBlock]:
    """Expand OCR boxes into nearby white speech-bubble space when possible."""

    if not blocks or not hasattr(image, "convert"):
        return blocks
    gray = image.convert("L")  # type: ignore[attr-defined]
    width, height = gray.size
    pixels = gray.load()
    expanded: list[OcrTextBlock] = []
    for block in blocks:
        rect = _expand_rect_to_white_region(
            block.rect,
            pixels,
            width,
            height,
            max_expansion=max_expansion,
        )
        expanded.append(
            OcrTextBlock(
                text=block.text,
                rect=rect,
                confidence=block.confidence,
                language=block.language,
                orientation=block.orientation,
                words=block.words,
            )
        )
    return _merge_overlapping_blocks(expanded)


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
        return max(default, min(28, int(max(block.source.rect.width, block.source.rect.height) * 0.08)))
    longest_side = max(block.source.rect.width, block.source.rect.height)
    return max(default, min(36, int(longest_side * 0.08)))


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
    usable_width = max(1, width - 18)
    usable_height = max(1, height - 14)
    max_size = max(8, min(24, usable_height // 2 if usable_height > 36 else usable_height))
    for size in range(max_size, 6, -1):
        max_chars = max(1, int(usable_width / max(4, size * 0.72)))
        lines = _wrap_plain_text(text, max_chars)
        estimated_height = len(lines) * size * 1.28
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
            break_on_hyphens=False,
            replace_whitespace=True,
        )
        lines.extend(wrapped or [""])
    return lines[:12]


def _expand_rect_to_white_region(
    rect: Rect,
    pixels: object,
    image_width: int,
    image_height: int,
    max_expansion: int,
) -> Rect:
    rect = rect.clamp(image_width, image_height).require_non_empty()
    margin = max(6, min(18, int(max(rect.width, rect.height) * 0.18)))
    grown = Rect(
        max(0, rect.left - margin),
        max(0, rect.top - margin),
        min(image_width, rect.right + margin),
        min(image_height, rect.bottom + margin),
    ).require_non_empty()
    step = 3
    budget = max(margin, max_expansion)
    left_budget = right_budget = top_budget = bottom_budget = budget
    changed = True
    while changed:
        changed = False
        if left_budget > 0 and grown.left > 0:
            candidate = Rect(max(0, grown.left - step), grown.top, grown.left, grown.bottom)
            if _strip_is_bubble_white(candidate, pixels):
                grown = Rect(candidate.left, grown.top, grown.right, grown.bottom)
                left_budget -= step
                changed = True
        if right_budget > 0 and grown.right < image_width:
            candidate = Rect(grown.right, grown.top, min(image_width, grown.right + step), grown.bottom)
            if _strip_is_bubble_white(candidate, pixels):
                grown = Rect(grown.left, grown.top, candidate.right, grown.bottom)
                right_budget -= step
                changed = True
        if top_budget > 0 and grown.top > 0:
            candidate = Rect(grown.left, max(0, grown.top - step), grown.right, grown.top)
            if _strip_is_bubble_white(candidate, pixels):
                grown = Rect(grown.left, candidate.top, grown.right, grown.bottom)
                top_budget -= step
                changed = True
        if bottom_budget > 0 and grown.bottom < image_height:
            candidate = Rect(grown.left, grown.bottom, grown.right, min(image_height, grown.bottom + step))
            if _strip_is_bubble_white(candidate, pixels):
                grown = Rect(grown.left, grown.top, grown.right, candidate.bottom)
                bottom_budget -= step
                changed = True
    return grown.require_non_empty()


def _strip_is_bubble_white(rect: Rect, pixels: object) -> bool:
    if rect.is_empty():
        return False
    total = 0
    dark = 0
    light_sum = 0
    sample_step = max(1, min(rect.width, rect.height, 4))
    for y in range(rect.top, rect.bottom, sample_step):
        for x in range(rect.left, rect.right, sample_step):
            value = pixels[x, y]  # type: ignore[index]
            total += 1
            light_sum += int(value)
            if int(value) < 185:
                dark += 1
    if total == 0:
        return False
    dark_ratio = dark / total
    mean_light = light_sum / total
    return dark_ratio <= 0.06 and mean_light >= 222


def _merge_overlapping_blocks(blocks: list[OcrTextBlock]) -> list[OcrTextBlock]:
    if len(blocks) <= 1:
        return blocks
    ordered = sorted(blocks, key=lambda block: (block.rect.top, block.rect.left))
    merged: list[OcrTextBlock] = []
    for block in ordered:
        target_index = _find_merge_target(merged, block)
        if target_index is None:
            merged.append(block)
            continue
        merged[target_index] = _merge_two_blocks(merged[target_index], block)
    return sorted(merged, key=lambda block: (block.rect.top, block.rect.left))


def _find_merge_target(blocks: list[OcrTextBlock], block: OcrTextBlock) -> int | None:
    for index, candidate in enumerate(blocks):
        overlap_area = _intersection_area(candidate.rect, block.rect)
        smaller_area = max(1, min(candidate.rect.area, block.rect.area))
        if overlap_area / smaller_area >= 0.55:
            return index
        center_distance_x = abs(_center_x(candidate.rect) - _center_x(block.rect))
        center_distance_y = abs(_center_y(candidate.rect) - _center_y(block.rect))
        if (
            center_distance_x <= max(candidate.rect.width, block.rect.width) * 0.35
            and center_distance_y <= max(candidate.rect.height, block.rect.height) * 0.42
            and overlap_area > 0
        ):
            return index
    return None


def _merge_two_blocks(first: OcrTextBlock, second: OcrTextBlock) -> OcrTextBlock:
    ordered = sorted((first, second), key=lambda block: (block.rect.top, block.rect.left))
    words = tuple(word for block in ordered for word in block.words)
    return OcrTextBlock(
        text="\n".join(block.text for block in ordered if block.text.strip()),
        rect=_union_rect([first.rect, second.rect]),
        confidence=(first.confidence + second.confidence) / 2,
        language=first.language,
        orientation=first.orientation,
        words=words,
    )


def _intersection_area(first: Rect, second: Rect) -> int:
    left = max(first.left, second.left)
    top = max(first.top, second.top)
    right = min(first.right, second.right)
    bottom = min(first.bottom, second.bottom)
    if right <= left or bottom <= top:
        return 0
    return (right - left) * (bottom - top)


def _union_rect(rects: list[Rect]) -> Rect:
    return Rect(
        left=min(rect.left for rect in rects),
        top=min(rect.top for rect in rects),
        right=max(rect.right for rect in rects),
        bottom=max(rect.bottom for rect in rects),
    )


def _center_x(rect: Rect) -> float:
    return rect.left + rect.width / 2


def _center_y(rect: Rect) -> float:
    return rect.top + rect.height / 2
