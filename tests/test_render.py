from translator_lens.geometry import Rect
from translator_lens.ocr import OcrTextBlock
from translator_lens.render import (
    TranslatedBlock,
    _fit_overlay_text,
    expand_ocr_blocks_to_bubbles,
    layout_overlay_patches,
)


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


def test_expand_ocr_blocks_to_bubbles_expands_and_merges_lines() -> None:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (180, 120), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((20, 15, 150, 95), outline="black", width=3)
    blocks = [
        OcrTextBlock("line one", Rect(55, 35, 95, 50), 92, "es"),
        OcrTextBlock("line two", Rect(58, 56, 98, 72), 91, "es"),
    ]

    expanded = expand_ocr_blocks_to_bubbles(image, blocks)

    assert len(expanded) == 1
    assert expanded[0].rect.left < 45
    assert expanded[0].rect.right > 110
    assert "line one" in expanded[0].text
    assert "line two" in expanded[0].text
