"""Tests for render.py edge cases and layout logic."""

from translator_lens.geometry import Rect
from translator_lens.ocr import OcrTextBlock
from translator_lens.render import TranslatedBlock, _fit_overlay_text, layout_overlay_patches


def test_fit_overlay_text_with_short_text() -> None:
    font_size, lines = _fit_overlay_text("Hi", width=200, height=100)
    assert font_size >= 12
    assert lines == ["Hi"]


def test_fit_overlay_text_with_very_long_text() -> None:
    long_text = "A" * 500
    font_size, lines = _fit_overlay_text(long_text, width=200, height=100)
    assert font_size < 12
    assert len(lines) <= 12
    # Lines are split to fit width; exact max length depends on font metrics.
    assert max(len(line) for line in lines) <= 50


def test_fit_overlay_text_with_multiline_text() -> None:
    text = "Line one\nLine two\nLine three"
    font_size, lines = _fit_overlay_text(text, width=200, height=64)
    assert len(lines) == 3
    assert font_size >= 7


def test_layout_with_zero_size_bounds() -> None:
    block = OcrTextBlock(
        text="test",
        rect=Rect(10, 10, 50, 30),
        confidence=90,
        language="eng",
    )
    # Zero bounds should raise ValueError (padded rect would be empty).
    import pytest
    with pytest.raises(ValueError):
        layout_overlay_patches(
            [TranslatedBlock(source=block, translated_text="test")],
            bounds=Rect(0, 0, 0, 0),
        )


def test_layout_with_tiny_bounds() -> None:
    block = OcrTextBlock(
        text="test",
        rect=Rect(10, 10, 50, 30),
        confidence=90,
        language="eng",
    )
    patches = layout_overlay_patches(
        [TranslatedBlock(source=block, translated_text="test")],
        bounds=Rect(0, 0, 5, 5),
    )
    # Tiny bounds produce a minimal patch (2x2 after padding).
    assert len(patches) == 1
    assert patches[0].rect.width >= 2
    assert patches[0].rect.height >= 2


def test_layout_with_multiple_blocks() -> None:
    blocks = [
        OcrTextBlock(text="first", rect=Rect(10, 10, 80, 30), confidence=90, language="eng"),
        OcrTextBlock(text="second", rect=Rect(10, 50, 80, 70), confidence=90, language="eng"),
        OcrTextBlock(text="third", rect=Rect(10, 90, 80, 110), confidence=90, language="eng"),
    ]
    patches = layout_overlay_patches(
        [TranslatedBlock(source=b, translated_text=b.text) for b in blocks],
        bounds=Rect(0, 0, 200, 140),
    )
    assert len(patches) == 3


def test_layout_with_low_confidence_block() -> None:
    block = OcrTextBlock(
        text="low quality",
        rect=Rect(10, 10, 80, 30),
        confidence=4,
        language="eng",
    )
    patches = layout_overlay_patches(
        [TranslatedBlock(source=block, translated_text="low quality")],
        bounds=Rect(0, 0, 200, 140),
    )
    assert patches == []


def test_layout_with_large_bounds() -> None:
    block = OcrTextBlock(
        text="test",
        rect=Rect(100, 100, 200, 140),
        confidence=90,
        language="eng",
    )
    patches = layout_overlay_patches(
        [TranslatedBlock(source=block, translated_text="test")],
        bounds=Rect(0, 0, 300, 200),
    )
    assert len(patches) == 1
    # Patch should be within bounds.
    assert patches[0].rect.right <= 300
    assert patches[0].rect.bottom <= 200


def test_fit_overlay_text_with_unicode() -> None:
    text = "\u3053\u3093\u306b\u3061\u306f \u4e16\u754c"
    font_size, lines = _fit_overlay_text(text, width=200, height=64)
    assert font_size >= 7
    assert lines == [text]
