from translator_lens.languages import (
    by_label,
    can_use_english_ocr_fallback,
    effective_tesseract_code,
    labels,
    missing_required_ocr_message,
    orientation,
    required_traineddata,
    tesseract_code,
    translator_code_from_ocr_code,
    translator_code,
)


def test_language_dropdown_labels_include_required_languages() -> None:
    source_labels = labels(include_auto=True)
    target_labels = labels(include_auto=False)

    assert source_labels[0] == "Auto Detect"
    assert "English" in target_labels
    assert "Chinese Simplified" in target_labels
    assert "Japanese Horizontal" in source_labels
    assert "Japanese Vertical Manga" in source_labels
    assert "Japanese Vertical Manga" not in target_labels
    assert "Japanese" in target_labels
    assert "Ukrainian" in target_labels
    assert "Auto Detect" not in target_labels


def test_language_codes_support_translation_and_ocr() -> None:
    assert translator_code("Auto Detect") == "auto"
    assert translator_code("English", allow_auto=False) == "en"
    assert translator_code("Chinese Simplified", allow_auto=False) == "zh-CN"
    assert tesseract_code("French") == "fra"
    assert tesseract_code("Auto Detect") == "eng"
    assert tesseract_code("Japanese Vertical Manga") == "jpn_vert"
    assert orientation("Japanese Vertical Manga") == "vertical"
    assert required_traineddata("Japanese Horizontal") == "jpn"


def test_unknown_language_falls_back_safely() -> None:
    assert by_label("not real").label == "Auto Detect"
    assert by_label("not real", allow_auto=False).label == "English"


def test_latin_languages_can_use_english_ocr_fallback_but_japanese_cannot() -> None:
    assert can_use_english_ocr_fallback("Spanish") is True
    assert can_use_english_ocr_fallback("French") is True
    assert can_use_english_ocr_fallback("Japanese Vertical Manga") is False


def test_spanish_uses_english_ocr_fallback_without_warning_when_spa_data_missing() -> None:
    installed = {"eng", "osd"}

    assert effective_tesseract_code("Spanish", installed) == "eng"
    assert missing_required_ocr_message("Spanish", installed) == ""


def test_japanese_vertical_reports_required_ocr_data_when_missing() -> None:
    installed = {"eng", "osd"}

    assert effective_tesseract_code("Japanese Vertical Manga", installed) == "jpn_vert"
    assert "jpn_vert.traineddata" in missing_required_ocr_message("Japanese Vertical Manga", installed)
    assert "Install OCR Data" in missing_required_ocr_message("Japanese Vertical Manga", installed)


def test_translator_code_from_ocr_code_normalizes_tesseract_and_ocr_codes() -> None:
    assert translator_code_from_ocr_code("spa") == "es"
    assert translator_code_from_ocr_code("jpn_vert") == "ja"
    assert translator_code_from_ocr_code("es") == "es"
