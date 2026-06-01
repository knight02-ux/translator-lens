from translator_lens.geometry import Rect
from translator_lens.ocr import (
    HybridOcrEngine,
    NullOcrEngine,
    OcrUnavailableError,
    OcrWord,
    _group_rapid_lines_into_blocks,
    _rapid_ocr_lines,
    find_tesseract_executable,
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


def test_hybrid_ocr_falls_back_after_unavailable_engine() -> None:
    engine = HybridOcrEngine([FailingOcr(), WorkingOcr()])

    assert engine.read_text(object()) == "fallback"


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
