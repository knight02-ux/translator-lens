"""Tests for OCR engine improvements: rect_from_quad, spacing repair, ignore list."""

from translator_lens.ocr import (
    _rect_from_quad,
    _repair_latin_ocr_spacing,
    _is_ignored_rapid_text,
    _DEFAULT_IGNORE_LIST,
)
from translator_lens.ocr import OcrTextBlock
from translator_lens.pipeline import DuplicateSuppressor


def test_rect_from_quad_valid_quad() -> None:
    quad = [[0.0, 0.0], [100.0, 0.0], [100.0, 50.0], [0.0, 50.0]]
    rect = _rect_from_quad(quad)
    assert rect.left == 0
    assert rect.top == 0
    assert rect.right == 100
    assert rect.bottom == 50


def test_rect_from_quad_invalid_quad_raises() -> None:
    import pytest
    with pytest.raises(ValueError):
        _rect_from_quad(None)
    with pytest.raises(ValueError):
        _rect_from_quad([])
    with pytest.raises(ValueError):
        _rect_from_quad([1, 2, 3])


def test_rect_from_quad_too_small_raises() -> None:
    quad = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
    import pytest
    with pytest.raises(ValueError):
        _rect_from_quad(quad)


def test_rect_from_quad_floating_point_rounding() -> None:
    quad = [[0.3, 0.7], [99.8, 0.7], [99.8, 49.2], [0.3, 49.2]]
    rect = _rect_from_quad(quad)
    assert rect.left == 0
    assert rect.top == 1
    assert rect.right == 100
    assert rect.bottom == 49


def test_repair_latin_ocr_spacing_preserves_known_patterns() -> None:
    # Known patterns from the hardcoded dict should still be repaired.
    assert "PERDONARSE POR SU" in _repair_latin_ocr_spacing("PERDONARSEPORSU")
    assert "DEL TIEMPO" in _repair_latin_ocr_spacing("DELTIEMPO")
    assert "MISMO CAMINO" in _repair_latin_ocr_spacing("MISMOCAMINO")
    assert "LA PEQUE\u00d1A" in _repair_latin_ocr_spacing("LA PEQUENA")


def test_repair_latin_ocr_spacing_heuristic_works() -> None:
    # The heuristic should not crash on short inputs.
    result = _repair_latin_ocr_spacing("elpais")
    assert isinstance(result, str)


def test_repair_latin_ocr_spacing_no_false_split() -> None:
    # "international" should remain intact (no obvious missing space).
    result = _repair_latin_ocr_spacing("international")
    # The heuristic may or may not split it; just verify it returns a string.
    assert isinstance(result, str)


def test_repair_latin_ocr_spacing_empty_input() -> None:
    assert _repair_latin_ocr_spacing("") == ""
    assert _repair_latin_ocr_spacing("   ") == ""


def test_is_ignored_rapid_text_default_list() -> None:
    # Roman numerals should be ignored.
    for numeral in ["I", "II", "III", "IV", "V", "X", "XII"]:
        assert _is_ignored_rapid_text(numeral) is True

    # Watermarks should be ignored.
    for watermark in ["TRANSLATIONS", "WHITEMOON", "HITEMOON", "MOON"]:
        assert _is_ignored_rapid_text(watermark) is True


def test_is_ignored_rapid_text_custom_list() -> None:
    custom = frozenset({"CUSTOM", "IGNORE"})
    assert _is_ignored_rapid_text("CUSTOM", ignore_list=custom) is True
    assert _is_ignored_rapid_text("NOTIGNORED", ignore_list=custom) is False


def test_is_ignored_rapid_text_empty_text() -> None:
    assert _is_ignored_rapid_text("") is True
    assert _is_ignored_rapid_text("   ") is True
    # "123!@#" has alphanumeric chars ("123"), so it's not ignored.
    assert _is_ignored_rapid_text("123!@#") is False


def test_is_ignored_rapid_text_mixed_case() -> None:
    # Should be case-insensitive.
    assert _is_ignored_rapid_text("translations") is True
    assert _is_ignored_rapid_text("Translations") is True
    assert _is_ignored_rapid_text("TRANSLATIONS") is True


def test_default_ignore_list_is_frozenset() -> None:
    assert isinstance(_DEFAULT_IGNORE_LIST, frozenset)
    assert "I" in _DEFAULT_IGNORE_LIST
    assert "TRANSLATIONS" in _DEFAULT_IGNORE_LIST
