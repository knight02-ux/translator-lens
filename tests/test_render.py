from translator_lens.geometry import Rect
from translator_lens.ocr import OcrTextBlock
from translator_lens.render import TranslatedBlock, _fit_overlay_text, layout_overlay_patches


def test_overlay_patch_layout_expands_boxes_and_fits_text() -> None:
    block = OcrTextBlock(
        text="source",
        rect=Rect(20, 20, 80, 44),
        confidence=90,
        language="eng",
        words=(),
    )

    patches = layout_overlay_patches(
        [TranslatedBlock(source=block, translated_text="translated text")],
        bounds=Rect(0, 0, 140, 90),
        padding=6,
    )

    assert len(patches) == 1
    assert patches[0].rect.left == 14
    assert patches[0].rect.top == 14
    assert patches[0].rect.right == 86
    assert patches[0].font_size >= 7
    assert "\n".join(patches[0].lines)


def test_overlay_patch_layout_skips_empty_and_low_confidence_blocks() -> None:
    low_confidence = OcrTextBlock(
        text="source",
        rect=Rect(0, 0, 40, 20),
        confidence=5,
        language="eng",
        words=(),
    )

    patches = layout_overlay_patches(
        [TranslatedBlock(source=low_confidence, translated_text="translated")],
        bounds=Rect(0, 0, 100, 60),
    )

    assert patches == []


def test_overlay_text_fit_shrinks_dense_translation_inside_patch() -> None:
    text = "SEEKING TO FORGIVE YOURSELF FOR YOUR OWN WEAKNESS AFTER HAVING LOST SOMEONE IMPORTANT"

    font_size, lines = _fit_overlay_text(text, width=190, height=64)

    assert font_size < 12
    assert len(lines) <= 12
    assert max(len(line) for line in lines) <= 26
