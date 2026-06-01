from datetime import UTC

from translator_lens.translation import (
    ArgosTranslator,
    GoogleWebTranslator,
    TranslationRequest,
    TranslationResult,
    normalize_argos_code,
)


class FakeTranslation:
    def translate(self, text: str) -> str:
        return f"offline: {text}"


class FakeLanguage:
    def __init__(self, code: str) -> None:
        self.code = code

    def get_translation(self, target):
        if self.code == "ja" and target.code == "en":
            return FakeTranslation()
        return None


def test_argos_translator_uses_installed_offline_model(monkeypatch) -> None:
    import sys
    import types

    fake_translate = types.SimpleNamespace(get_installed_languages=lambda: [FakeLanguage("ja"), FakeLanguage("en")])
    monkeypatch.setitem(sys.modules, "argostranslate", types.SimpleNamespace(translate=fake_translate))

    result = ArgosTranslator().translate(TranslationRequest(text=" manga text ", source_lang="ja", target_lang="en"))

    assert isinstance(result, TranslationResult)
    assert result.source_text == "manga text"
    assert result.translated_text == "offline: manga text"
    assert result.provider == "argos/offline"
    assert result.created_at.tzinfo == UTC


def test_argos_translator_reports_missing_models(monkeypatch) -> None:
    import sys
    import types

    fake_translate = types.SimpleNamespace(get_installed_languages=lambda: [])
    monkeypatch.setitem(sys.modules, "argostranslate", types.SimpleNamespace(translate=fake_translate))

    result = ArgosTranslator().translate(TranslationRequest(text="manga text", source_lang="ja", target_lang="en"))

    assert "Offline model missing for ja->en" in result.translated_text
    assert "OCR text:\nmanga text" in result.translated_text


def test_argos_code_normalization_handles_chinese_and_auto() -> None:
    assert normalize_argos_code("zh-CN") == "zh"
    assert normalize_argos_code("zh-TW") == "zt"
    assert normalize_argos_code("auto") == ""


def test_google_web_translator_uses_auto_source(monkeypatch) -> None:
    import sys
    import types

    calls = {}

    class FakeGoogleTranslator:
        def __init__(self, source, target):
            calls["source"] = source
            calls["target"] = target

        def translate(self, text):
            calls["text"] = text
            return "translated online"

    fake_module = types.SimpleNamespace(GoogleTranslator=FakeGoogleTranslator)
    monkeypatch.setitem(sys.modules, "deep_translator", fake_module)

    result = GoogleWebTranslator().translate(
        TranslationRequest(text=" BUSCANDO ", source_lang="auto", target_lang="en")
    )

    assert result.translated_text == "translated online"
    assert result.provider == "google/web"
    assert calls == {"source": "auto", "target": "en", "text": "BUSCANDO"}
