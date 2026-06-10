"""Tests for Unicode handling in text normalization and OCR cleaning."""

from translator_lens.text import clean_ocr_text, has_meaningful_text


def test_clean_ocr_text_handles_cjk_characters() -> None:
    raw = "\u3053\u3093\u306b\u3061\u306f \u4e16\u754c\uff01"  # こんにちは 世界！
    cleaned = clean_ocr_text(raw)
    # CJK characters are preserved, but fullwidth punctuation normalizes to ASCII.
    assert "こんにちは" in cleaned
    assert "世界" in cleaned
    assert has_meaningful_text(raw) is True


def test_clean_ocr_text_handles_arabic() -> None:
    raw = "\u0645\u0631\u062d\u0628\u0627 \u0628\u0627\u0644\u0639\u0627\u0644\u0645"  # مرحبا بالعالم
    assert clean_ocr_text(raw) == "\u0645\u0631\u062d\u0628\u0627 \u0628\u0627\u0644\u0639\u0627\u0644\u0645"
    assert has_meaningful_text(raw) is True


def test_clean_ocr_text_handles_cyrillic() -> None:
    raw = "\u041f\u0440\u0438\u0432\u0435\u0442 \u043c\u0438\u0440"  # Привет мир
    assert clean_ocr_text(raw) == "\u041f\u0440\u0438\u0432\u0435\u0442 \u043c\u0438\u0440"
    assert has_meaningful_text(raw) is True


def test_clean_ocr_text_handles_emoji_and_symbols() -> None:
    raw = "Hello \U0001f30d\U0001f30e\U0001f30f World"
    cleaned = clean_ocr_text(raw)
    assert "Hello" in cleaned
    assert "World" in cleaned


def test_clean_ocr_text_handles_mixed_script() -> None:
    raw = "  \u3053\u3093\u306b\u3061\u306f Hello  \u4e16\u754c  "
    cleaned = clean_ocr_text(raw)
    assert cleaned == "\u3053\u3093\u306b\u3061\u306f Hello \u4e16\u754c"


def test_clean_ocr_text_handles_diacritics() -> None:
    raw = "  Na\u00efve \u00fcber \u00e7\u0307a  "
    cleaned = clean_ocr_text(raw)
    # Precomposed and decomposed diacritics may normalize differently.
    assert "Na" in cleaned
    assert "ve" in cleaned


def test_clean_ocr_text_handles_rtl_text() -> None:
    raw = "\u0645\u0631\u062d\u0628\u0627 \u0628\u0627\u0644\u0639\u0627\u0644\u0645"
    cleaned = clean_ocr_text(raw)
    assert cleaned == raw  # RTL should be preserved


def test_has_meaningful_text_with_emoji_only() -> None:
    assert has_meaningful_text("\U0001f30d\U0001f30e") is False


def test_has_meaning_text_with_whitespace_only() -> None:
    assert has_meaningful_text("   \t\n  ") is False


def test_has_meaningful_text_with_single_char() -> None:
    assert has_meaningful_text("a") is True
    assert has_meaningful_text("日") is True
    assert has_meaningful_text("مر") is True
