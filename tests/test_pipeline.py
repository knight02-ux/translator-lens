from datetime import UTC, datetime

from translator_lens.geometry import Rect
from translator_lens.history import HistoryStore
from translator_lens.ocr import OcrTextBlock
from translator_lens.pipeline import DuplicateSuppressor, TranslatorLensPipeline
from translator_lens.translation import TranslationResult


class FakeCapture:
    def __init__(self) -> None:
        self.rects = []

    def capture(self, rect: Rect) -> object:
        self.rects.append(rect)
        return object()


class FakeScaledImage:
    width = 200
    height = 120


class FakeOcr:
    def __init__(self, text: str = " Hola ") -> None:
        self.text = text
        self.langs: list[str] = []

    def read_text(self, image: object, lang: str = "eng") -> str:
        self.langs.append(lang)
        return self.text

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal"):
        self.langs.append(f"{lang}:{orientation}")
        return [
            OcrTextBlock(
                text=self.text.strip(),
                rect=Rect(0, 0, 60, 20),
                confidence=90,
                language=lang,
                orientation=orientation,
            )
        ]


class MovingFakeOcr(FakeOcr):
    def __init__(self) -> None:
        super().__init__("same text")
        self.calls = 0

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal"):
        self.calls += 1
        left = 0 if self.calls == 1 else 120
        return [
            OcrTextBlock(
                text="same text",
                rect=Rect(left, 0, left + 60, 20),
                confidence=90,
                language=lang,
                orientation=orientation,
            )
        ]


class FakeTranslator:
    def __init__(self) -> None:
        self.requests = []

    def translate(self, request):
        self.requests.append(request)
        return TranslationResult(
            source_text=request.text.strip(),
            translated_text="Hello",
            source_lang=request.source_lang,
            target_lang=request.target_lang,
            provider="fake",
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        )


class LanguageDetectingOcr(FakeOcr):
    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal"):
        self.langs.append(f"{lang}:{orientation}")
        return [
            OcrTextBlock(
                text="Buscando perdonarse",
                rect=Rect(0, 0, 120, 40),
                confidence=94,
                language="es",
                orientation=orientation,
            )
        ]


def test_pipeline_captures_ocr_translates_and_records_history(tmp_path) -> None:
    capture = FakeCapture()
    ocr = FakeOcr()
    history = HistoryStore(tmp_path / "history.jsonl", limit=5)
    pipeline = TranslatorLensPipeline(capture, ocr, FakeTranslator(), history)

    result = pipeline.translate_region(Rect.from_points(0, 0, 20, 10), source_lang="es", target_lang="en", ocr_lang="spa")

    assert capture.rects == [Rect(left=0, top=0, right=20, bottom=10)]
    assert ocr.langs == ["spa"]
    assert result.ocr_text == "Hola"
    assert result.translation.translated_text == "Hello"
    assert history.list_entries()[0].translated_text == "Hello"


def test_duplicate_suppressor_skips_repeated_ocr_text() -> None:
    suppressor = DuplicateSuppressor()

    assert suppressor.should_translate(" hello  world ") is True
    assert suppressor.should_translate("hello world") is False
    assert suppressor.should_translate("new text") is True


def test_pipeline_skips_duplicate_translation(tmp_path) -> None:
    capture = FakeCapture()
    ocr = FakeOcr("same text")
    pipeline = TranslatorLensPipeline(capture, ocr, FakeTranslator(), HistoryStore(tmp_path / "history.jsonl"))

    first = pipeline.translate_region(Rect(0, 0, 10, 10))
    second = pipeline.translate_region(Rect(0, 0, 10, 10))

    assert first.skipped_duplicate is False
    assert second.skipped_duplicate is True
    assert second.translation.provider == "duplicate-suppressed"


def test_overlay_pipeline_returns_patches_without_rendered_screenshot(tmp_path) -> None:
    capture = FakeCapture()
    translator = FakeTranslator()
    pipeline = TranslatorLensPipeline(capture, FakeOcr("hola"), translator, HistoryStore(tmp_path / "history.jsonl"))

    result = pipeline.translate_overlay_region(
        Rect(10, 20, 210, 140),
        source_lang="es",
        target_lang="en",
        ocr_lang="eng",
        orientation="horizontal",
    )

    assert result.capture_rect == Rect(10, 20, 210, 140)
    assert capture.rects == [Rect(10, 20, 210, 140)]
    assert result.overlay_patches[0].text == "Hello"
    assert result.overlay_patches[0].rect.left >= 0
    assert not hasattr(result, "rendered_image")


def test_overlay_pipeline_reuses_duplicate_translation_without_model_call(tmp_path) -> None:
    capture = FakeCapture()
    translator = FakeTranslator()
    pipeline = TranslatorLensPipeline(capture, FakeOcr("same text"), translator, HistoryStore(tmp_path / "history.jsonl"))

    first = pipeline.translate_overlay_region(Rect(0, 0, 100, 60))
    second = pipeline.translate_overlay_region(Rect(0, 0, 100, 60))

    assert len(translator.requests) == 1
    assert first.overlay_patches[0].text == "Hello"
    assert second.overlay_patches[0].text == "Hello"
    assert second.translated_blocks[0].skipped_duplicate is True


def test_overlay_pipeline_reuses_translation_for_same_text_at_new_position(tmp_path) -> None:
    capture = FakeCapture()
    translator = FakeTranslator()
    pipeline = TranslatorLensPipeline(capture, MovingFakeOcr(), translator, HistoryStore(tmp_path / "history.jsonl"))

    pipeline.translate_overlay_region(Rect(0, 0, 220, 80))
    result = pipeline.translate_overlay_region(Rect(0, 0, 220, 80))

    assert len(translator.requests) == 1
    assert result.translated_blocks[0].skipped_duplicate is True


def test_overlay_pipeline_scales_physical_ocr_coordinates_to_logical_capture(tmp_path) -> None:
    class ScaledCapture(FakeCapture):
        def capture(self, rect: Rect) -> object:
            self.rects.append(rect)
            return FakeScaledImage()

    class ScaledOcr(FakeOcr):
        def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal"):
            return [
                OcrTextBlock(
                    text="scaled",
                    rect=Rect(20, 20, 120, 80),
                    confidence=90,
                    language=lang,
                    orientation=orientation,
                )
            ]

    pipeline = TranslatorLensPipeline(ScaledCapture(), ScaledOcr(), FakeTranslator(), HistoryStore(tmp_path / "history.jsonl"))

    result = pipeline.translate_overlay_region(Rect(0, 0, 100, 60))

    assert result.ocr_blocks[0].rect == Rect(10, 10, 60, 40)


def test_overlay_pipeline_uses_detected_block_language_for_auto_source(tmp_path) -> None:
    translator = FakeTranslator()
    pipeline = TranslatorLensPipeline(
        FakeCapture(),
        LanguageDetectingOcr(),
        translator,
        HistoryStore(tmp_path / "history.jsonl"),
    )

    pipeline.translate_overlay_region(Rect(0, 0, 200, 80), source_lang="auto", target_lang="en", ocr_lang="auto")

    assert translator.requests[0].source_lang == "es"
