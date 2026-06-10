from translator_lens.geometry import Rect
from translator_lens.ocr import (
    HybridOcrEngine,
    NullOcrEngine,
    OcrUnavailableError,
    OcrTextBlock,
    PytesseractOcrEngine,
    OcrWord,
    _detect_text_language,
    _group_rapid_lines_into_blocks,
    _rapid_ocr_lines,
    _resolve_tesseract_language,
    _score_ocr_blocks,
    _tesseract_attempts_for_request,
    find_tesseract_executable,
    install_tesseract_language_data,
    group_words_into_blocks,
    installed_tesseract_languages,
    missing_tesseract_language_message,
    tesseract_available,
)


def test_null_ocr_engine_reports_tesseract_setup_message() -> None:
    try:
        NullOcrEngine().read_text(object())
    except OcrUnavailableError as exc:
        assert "Tesseract OCR" in str(exc)
        assert "PATH" in str(exc)
    else:
        raise AssertionError("NullOcrEngine should raise")


def test_tesseract_available_returns_boolean() -> None:
    assert isinstance(tesseract_available(), bool)


def test_find_tesseract_executable_returns_path_or_none() -> None:
    result = find_tesseract_executable()
    assert result is None or result.lower().endswith("tesseract.exe") or result.lower().endswith("tesseract")


def test_installed_tesseract_languages_reads_traineddata_files(tmp_path) -> None:
    (tmp_path / "eng.traineddata").write_text("", encoding="utf-8")
    (tmp_path / "jpn_vert.traineddata").write_text("", encoding="utf-8")

    assert installed_tesseract_languages(tmp_path) == {"eng", "jpn_vert"}


def test_install_tesseract_language_data_downloads_to_target_dir(tmp_path, monkeypatch) -> None:
    def fake_urlretrieve(url, filename):
        assert url.endswith("/spa.traineddata")
        filename.write_bytes(b"traineddata")
        return filename, None

    monkeypatch.setattr("translator_lens.ocr.urlretrieve", fake_urlretrieve)

    path = install_tesseract_language_data("spa", target_dir=tmp_path)

    assert path == tmp_path / "spa.traineddata"
    assert path.read_bytes() == b"traineddata"


def test_missing_tesseract_language_message_names_required_file() -> None:
    assert "jpn_vert.traineddata" in missing_tesseract_language_message("jpn_vert")


def test_group_words_into_horizontal_blocks() -> None:
    words = [
        OcrWord("hello", Rect(0, 0, 20, 10), 90, "eng"),
        OcrWord("world", Rect(24, 0, 50, 10), 88, "eng"),
        OcrWord("next", Rect(0, 40, 20, 50), 95, "eng"),
    ]

    blocks = group_words_into_blocks(words, orientation="horizontal")

    assert [block.text for block in blocks] == ["hello world", "next"]
    assert blocks[0].rect == Rect(0, 0, 50, 10)


def test_group_words_into_vertical_blocks() -> None:
    words = [
        OcrWord("top", Rect(40, 0, 55, 20), 90, "jpn_vert", "vertical"),
        OcrWord("bottom", Rect(40, 24, 55, 48), 90, "jpn_vert", "vertical"),
        OcrWord("other", Rect(0, 0, 14, 20), 90, "jpn_vert", "vertical"),
    ]

    blocks = group_words_into_blocks(words, orientation="vertical")

    assert [block.text for block in blocks] == ["other", "top bottom"]
    assert blocks[1].orientation == "vertical"


class FailingOcr:
    installed_languages = set()

    def read_text(self, image: object, lang: str = "eng") -> str:
        raise OcrUnavailableError("nope")

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal"):
        raise OcrUnavailableError("nope")


class WorkingOcr:
    installed_languages = {"eng"}

    def read_text(self, image: object, lang: str = "eng") -> str:
        return "fallback"

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal"):
        return []


class FakeRapidOcr:
    installed_languages = {"eng"}

    def read_text(self, image: object, lang: str = "eng") -> str:
        return "rapid"

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal"):
        return [
            OcrTextBlock("rapid", Rect(0, 0, 20, 10), 90, lang, orientation),
        ]


class FakeTesseractOcr(PytesseractOcrEngine):
    installed_languages = {"jpn", "jpn_vert"}

    def __init__(self) -> None:
        pass

    def read_text(self, image: object, lang: str = "eng") -> str:
        return f"tesseract:{lang}"

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal"):
        return [
            OcrTextBlock(f"tesseract:{lang}", Rect(0, 0, 20, 10), 90, lang, orientation),
        ]


def test_hybrid_ocr_falls_back_after_unavailable_engine() -> None:
    engine = HybridOcrEngine([FailingOcr(), WorkingOcr()])

    assert engine.read_text(object()) == "fallback"


def test_hybrid_ocr_routes_japanese_to_tesseract() -> None:
    engine = HybridOcrEngine([FakeRapidOcr(), FakeTesseractOcr()])

    blocks = engine.read_blocks(object(), lang="jpn_vert", orientation="vertical")

    assert blocks[0].text == "tesseract:jpn_vert"


def test_hybrid_ocr_does_not_fallback_to_rapidocr_for_japanese() -> None:
    engine = HybridOcrEngine([FakeRapidOcr()])

    try:
        engine.read_blocks(object(), lang="jpn_vert", orientation="vertical")
    except OcrUnavailableError as exc:
        assert "Japanese OCR requires Tesseract" in str(exc)
    else:
        raise AssertionError("Japanese OCR should require Tesseract")


def test_tesseract_language_resolution_uses_spanish_then_english_fallback() -> None:
    assert _resolve_tesseract_language("spa", {"eng", "spa"}) == "spa"
    assert _resolve_tesseract_language("spa", {"eng", "osd"}) == "eng"


def test_auto_tesseract_attempts_prioritize_japanese_and_spanish_when_installed() -> None:
    attempts = _tesseract_attempts_for_request(
        "auto",
        "horizontal",
        {"eng", "osd", "spa", "jpn", "jpn_vert"},
    )

    assert attempts == [
        ("jpn_vert", "vertical"),
        ("jpn", "horizontal"),
        ("spa", "horizontal"),
        ("eng", "horizontal"),
    ]


def test_ocr_language_detection_recognizes_japanese_and_spanish() -> None:
    assert _detect_text_language("\u65e5\u672c\u8a9e\u306e\u6f2b\u753b", "auto") == "jpn"
    assert _detect_text_language("Buscando perdonarse por su propia debilidad", "auto") == "es"


def test_ocr_scoring_prefers_matching_language_candidates() -> None:
    spanish_block = OcrTextBlock(
        "Buscando perdonarse por su propia debilidad",
        Rect(0, 0, 220, 45),
        82,
        "es",
    )
    english_block = OcrTextBlock("Searching to forgive his own weakness", Rect(0, 0, 220, 45), 88, "eng")
    japanese_block = OcrTextBlock(
        "\u3053\u308c\u306f\u65e5\u672c\u8a9e\u3067\u3059",
        Rect(0, 0, 90, 120),
        78,
        "jpn_vert",
        "vertical",
    )

    assert _score_ocr_blocks([spanish_block], "spa", "horizontal") > _score_ocr_blocks(
        [english_block],
        "spa",
        "horizontal",
    )
    assert _score_ocr_blocks([japanese_block], "jpn_vert", "vertical") > _score_ocr_blocks(
        [spanish_block],
        "jpn_vert",
        "vertical",
    )


def test_rapid_ocr_lines_filter_artifacts_and_repair_spacing() -> None:
    raw = [
        [[[20, 207], [486, 205], [486, 264], [20, 266]], "PERDONARSEPORSU", 0.98],
        [[[1515, 404], [1559, 360], [1589, 390], [1545, 434]], "IX", 0.92],
        [[[0, 1208], [130, 1212], [129, 1246], [0, 1243]], "HITEMOON", 0.89],
    ]

    lines = _rapid_ocr_lines(raw, language="auto", orientation="horizontal")

    assert len(lines) == 1
    assert lines[0].text == "PERDONARSE POR SU"


def test_rapid_ocr_lines_group_into_caption_blocks() -> None:
    lines = [
        OcrWord("BUSCANDO", Rect(132, 122, 381, 186), 97, "auto"),
        OcrWord("PERDONARSE POR SU", Rect(20, 205, 486, 266), 98, "auto"),
        OcrWord("PROPIA DEBILIDAD", Rect(54, 288, 456, 349), 96, "auto"),
        OcrWord("A PESAR DEL", Rect(1400, 452, 1688, 512), 96, "auto"),
    ]

    blocks = _group_rapid_lines_into_blocks(lines)

    assert [block.text for block in blocks] == [
        "BUSCANDO PERDONARSE POR SU PROPIA DEBILIDAD",
        "A PESAR DEL",
    ]
