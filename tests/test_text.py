from translator_lens.text import clean_ocr_text, has_meaningful_text


def test_clean_ocr_text_normalizes_spacing_and_line_hyphenation() -> None:
    raw = "  inter- \n national\t\ttext\r\n\r\n\r\n  next line  "

    assert clean_ocr_text(raw) == "international text\n\nnext line"


def test_has_meaningful_text_requires_alphanumeric_content() -> None:
    assert has_meaningful_text("  -- \n") is False
    assert has_meaningful_text("  hola ") is True
