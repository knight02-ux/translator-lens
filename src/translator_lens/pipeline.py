from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from translator_lens.capture import ScreenCapture
from translator_lens.geometry import Rect
from translator_lens.history import HistoryEntry, HistoryStore
from translator_lens.languages import translator_code_from_ocr_code
from translator_lens.ocr import OcrEngine, OcrTextBlock
from translator_lens.render import (
    OverlayPatch,
    TranslatedBlock,
    expand_ocr_blocks_to_bubbles,
    layout_overlay_patches,
)
from translator_lens.translation import ArgosTranslator, TranslationRequest, TranslationResult


@dataclass(frozen=True, slots=True)
class LensResult:
    ocr_text: str
    translation: TranslationResult
    skipped_duplicate: bool = False


@dataclass(frozen=True, slots=True)
class OverlayTranslationResult:
    capture_rect: Rect
    ocr_blocks: tuple[OcrTextBlock, ...]
    translated_blocks: tuple[TranslatedBlock, ...]
    overlay_patches: tuple[OverlayPatch, ...]
    status_messages: tuple[str, ...] = ()


class DuplicateSuppressor:
    def __init__(self) -> None:
        self.last_text = ""

    def should_translate(self, text: str) -> bool:
        normalized = " ".join((text or "").split())
        if not normalized:
            return False
        if normalized == self.last_text:
            return False
        self.last_text = normalized
        return True


class BlockDuplicateSuppressor:
    def __init__(self) -> None:
        self.last_by_rect: dict[tuple[int, int, int, int], str] = {}

    def should_translate(self, block: OcrTextBlock) -> bool:
        normalized = " ".join((block.text or "").split())
        if not normalized:
            return False
        key = _rect_key(block.rect)
        if self.last_by_rect.get(key) == normalized:
            return False
        self.last_by_rect[key] = normalized
        return True


class BlockTranslationCache:
    def __init__(self) -> None:
        self.translations: dict[tuple[tuple[int, int, int, int], str, str, str], str] = {}
        self.text_translations: dict[tuple[str, str, str], str] = {}

    def get(self, block: OcrTextBlock, source_lang: str, target_lang: str) -> str | None:
        return self.translations.get(self._key(block, source_lang, target_lang)) or self.text_translations.get(
            self._text_key(block, source_lang, target_lang)
        )

    def put(self, block: OcrTextBlock, source_lang: str, target_lang: str, translated_text: str) -> None:
        normalized = " ".join((block.text or "").split())
        if normalized and translated_text:
            self.translations[self._key(block, source_lang, target_lang)] = translated_text
            self.text_translations[self._text_key(block, source_lang, target_lang)] = translated_text

    def _key(self, block: OcrTextBlock, source_lang: str, target_lang: str) -> tuple[tuple[int, int, int, int], str, str, str]:
        normalized = " ".join((block.text or "").split())
        return (_rect_key(block.rect), normalized, source_lang, target_lang)

    def _text_key(self, block: OcrTextBlock, source_lang: str, target_lang: str) -> tuple[str, str, str]:
        normalized = " ".join((block.text or "").split())
        return (normalized, source_lang, target_lang)


class TranslatorLensPipeline:
    def __init__(
        self,
        capture: ScreenCapture,
        ocr: OcrEngine,
        translator: ArgosTranslator,
        history: HistoryStore | None = None,
        duplicate_suppressor: DuplicateSuppressor | None = None,
        block_duplicate_suppressor: BlockDuplicateSuppressor | None = None,
        block_translation_cache: BlockTranslationCache | None = None,
    ) -> None:
        self.capture = capture
        self.ocr = ocr
        self.translator = translator
        self.history = history
        self.duplicate_suppressor = duplicate_suppressor or DuplicateSuppressor()
        self.block_duplicate_suppressor = block_duplicate_suppressor or BlockDuplicateSuppressor()
        self.block_translation_cache = block_translation_cache or BlockTranslationCache()

    def translate_region(self, rect: Rect, source_lang: str = "auto", target_lang: str = "en", ocr_lang: str = "eng") -> LensResult:
        image = self.capture.capture(rect.require_non_empty())
        ocr_text = self.ocr.read_text(image, lang=ocr_lang)
        if not self.duplicate_suppressor.should_translate(ocr_text):
            return LensResult(
                ocr_text=ocr_text,
                translation=TranslationResult(
                    source_text=ocr_text,
                    translated_text="",
                    source_lang=source_lang,
                    target_lang=target_lang,
                    provider="duplicate-suppressed",
                    created_at=datetime.now(UTC),
                ),
                skipped_duplicate=True,
            )
        translation = self.translator.translate(
            TranslationRequest(text=ocr_text, source_lang=source_lang, target_lang=target_lang)
        )
        if self.history and translation.source_text:
            self.history.append(
                HistoryEntry(
                    source_text=translation.source_text,
                    translated_text=translation.translated_text,
                    source_lang=translation.source_lang,
                    target_lang=translation.target_lang,
                    provider=translation.provider,
                    created_at=translation.created_at,
                )
            )
        return LensResult(ocr_text=translation.source_text, translation=translation)

    def translate_overlay_region(
        self,
        rect: Rect,
        source_lang: str = "ja",
        target_lang: str = "en",
        ocr_lang: str = "jpn_vert",
        orientation: str = "vertical",
    ) -> OverlayTranslationResult:
        image = self.capture.capture(rect.require_non_empty())
        blocks = self.ocr.read_blocks(image, lang=ocr_lang, orientation=orientation)
        blocks = expand_ocr_blocks_to_bubbles(image, blocks)
        blocks = _scale_blocks_to_capture_rect(blocks, image, rect)
        translated_blocks: list[TranslatedBlock] = []
        status_messages: list[str] = []
        history_entries: list[HistoryEntry] = []
        for block in blocks:
            block_source_lang = _source_language_for_block(source_lang, block)
            cached = self.block_translation_cache.get(block, block_source_lang, target_lang)
            if cached is not None:
                translated_blocks.append(
                    TranslatedBlock(source=block, translated_text=cached, skipped_duplicate=True)
                )
                continue
            translation = self.translator.translate(
                TranslationRequest(text=block.text, source_lang=block_source_lang, target_lang=target_lang)
            )
            display_text = translation.translated_text
            if translation.translated_text.startswith("[Offline model missing"):
                status_messages.append(translation.translated_text.splitlines()[0])
                display_text = ""
            if display_text:
                self.block_translation_cache.put(block, block_source_lang, target_lang, display_text)
            translated_blocks.append(TranslatedBlock(source=block, translated_text=display_text))
            if self.history and translation.source_text:
                history_entries.append(
                    HistoryEntry(
                        source_text=translation.source_text,
                        translated_text=translation.translated_text,
                        source_lang=translation.source_lang,
                        target_lang=translation.target_lang,
                        provider=translation.provider,
                        created_at=translation.created_at,
                    )
                )
        if self.history and history_entries:
            self.history.append_many(history_entries)
        patches = layout_overlay_patches(translated_blocks, bounds=Rect(0, 0, rect.width, rect.height))
        if not blocks:
            status_messages.append("No OCR text detected under the lens.")
        elif patches:
            status_messages.append(f"Showing {len(patches)} translated overlay patch(es).")
        else:
            status_messages.append("No translated overlay patches to show.")
        return OverlayTranslationResult(
            capture_rect=rect,
            ocr_blocks=tuple(blocks),
            translated_blocks=tuple(translated_blocks),
            overlay_patches=tuple(patches),
            status_messages=tuple(dict.fromkeys(status_messages)),
        )


def _rect_key(rect: Rect) -> tuple[int, int, int, int]:
    """Create a deduplication key using the rect's center point.

    Using the center (rather than left/top) means blocks that move
    slightly but stay in roughly the same screen location still hash
    to the same bucket.  Using a 48-pixel bucket keeps nearby blocks
    grouped while avoiding the false-deduplication that 12-pixel
    bucketing caused (blocks at (10,10) and (22,22) mapped to the
    same bucket).
    """
    bucket = 48
    center_x = rect.left + rect.width / 2
    center_y = rect.top + rect.height / 2
    return (
        int(center_x) // bucket,
        int(center_y) // bucket,
        int(rect.width) // bucket,
        int(rect.height) // bucket,
    )


def _source_language_for_block(source_lang: str, block: OcrTextBlock) -> str:
    if source_lang != "auto":
        return source_lang
    detected = translator_code_from_ocr_code(block.language)
    return detected if detected and detected != "auto" else source_lang


def _scale_blocks_to_capture_rect(blocks: list[OcrTextBlock], image: object, capture_rect: Rect) -> list[OcrTextBlock]:
    image_width = int(getattr(image, "width", capture_rect.width) or capture_rect.width)
    image_height = int(getattr(image, "height", capture_rect.height) or capture_rect.height)
    if image_width == capture_rect.width and image_height == capture_rect.height:
        return blocks
    scale_x = capture_rect.width / max(1, image_width)
    scale_y = capture_rect.height / max(1, image_height)
    return [_scale_block(block, scale_x, scale_y) for block in blocks]


def _scale_block(block: OcrTextBlock, scale_x: float, scale_y: float) -> OcrTextBlock:
    return OcrTextBlock(
        text=block.text,
        rect=_scale_rect(block.rect, scale_x, scale_y),
        confidence=block.confidence,
        language=block.language,
        orientation=block.orientation,
        words=tuple(
            type(word)(
                text=word.text,
                rect=_scale_rect(word.rect, scale_x, scale_y),
                confidence=word.confidence,
                language=word.language,
                orientation=word.orientation,
            )
            for word in block.words
        ),
    )


def _scale_rect(rect: Rect, scale_x: float, scale_y: float) -> Rect:
    return Rect(
        left=round(rect.left * scale_x),
        top=round(rect.top * scale_y),
        right=round(rect.right * scale_x),
        bottom=round(rect.bottom * scale_y),
    ).require_non_empty()
