from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Language:
    label: str
    translator_code: str
    tesseract_code: str | None = None
    orientation: str = "horizontal"
    required_traineddata: str | None = None


SOURCE_LANGUAGES: tuple[Language, ...] = (
    Language("Auto Detect", "auto", None),
    Language("English", "en", "eng"),
    Language("French", "fr", "fra"),
    Language("Spanish", "es", "spa"),
    Language("German", "de", "deu"),
    Language("Italian", "it", "ita"),
    Language("Portuguese", "pt", "por"),
    Language("Chinese Simplified", "zh-CN", "chi_sim"),
    Language("Chinese Traditional", "zh-TW", "chi_tra"),
    Language("Japanese Horizontal", "ja", "jpn", "horizontal", "jpn"),
    Language("Japanese Vertical Manga", "ja", "jpn_vert", "vertical", "jpn_vert"),
    Language("Korean", "ko", "kor"),
    Language("Arabic", "ar", "ara"),
    Language("Hindi", "hi", "hin"),
    Language("Russian", "ru", "rus"),
    Language("Ukrainian", "uk", "ukr"),
)

TARGET_LANGUAGES: tuple[Language, ...] = (
    Language("English", "en", "eng"),
    Language("French", "fr", "fra"),
    Language("Spanish", "es", "spa"),
    Language("German", "de", "deu"),
    Language("Italian", "it", "ita"),
    Language("Portuguese", "pt", "por"),
    Language("Chinese Simplified", "zh-CN", "chi_sim"),
    Language("Chinese Traditional", "zh-TW", "chi_tra"),
    Language("Japanese", "ja", "jpn"),
    Language("Korean", "ko", "kor"),
    Language("Arabic", "ar", "ara"),
    Language("Hindi", "hi", "hin"),
    Language("Russian", "ru", "rus"),
    Language("Ukrainian", "uk", "ukr"),
)


def labels(include_auto: bool = True) -> list[str]:
    langs = SOURCE_LANGUAGES if include_auto else TARGET_LANGUAGES
    return [lang.label for lang in langs]


def by_label(label: str, *, allow_auto: bool = True) -> Language:
    normalized = (label or "").strip().lower()
    languages = SOURCE_LANGUAGES if allow_auto else TARGET_LANGUAGES
    for lang in languages:
        if lang.label.lower() == normalized or lang.translator_code.lower() == normalized:
            return lang
    default = SOURCE_LANGUAGES[0] if allow_auto else TARGET_LANGUAGES[0]
    return default


def translator_code(label: str, *, allow_auto: bool = True) -> str:
    return by_label(label, allow_auto=allow_auto).translator_code


def tesseract_code(label: str) -> str:
    # Tesseract cannot auto-detect language in the same way translators can.
    # English is the safest default for unknown/auto selections.
    return by_label(label, allow_auto=True).tesseract_code or "eng"


def orientation(label: str) -> str:
    return by_label(label, allow_auto=True).orientation


def required_traineddata(label: str) -> str:
    language = by_label(label, allow_auto=True)
    return language.required_traineddata or language.tesseract_code or "eng"


def can_use_english_ocr_fallback(label: str) -> bool:
    """Latin-script languages are usually readable enough with eng OCR as a fallback."""

    return translator_code(label, allow_auto=True) in {"auto", "en", "fr", "es", "de", "it", "pt"}


def translator_code_from_ocr_code(code: str) -> str:
    normalized = (code or "").strip()
    aliases = {
        "eng": "en",
        "fra": "fr",
        "spa": "es",
        "deu": "de",
        "ita": "it",
        "por": "pt",
        "chi_sim": "zh-CN",
        "chi_tra": "zh-TW",
        "jpn": "ja",
        "jpn_vert": "ja",
        "kor": "ko",
        "ara": "ar",
        "hin": "hi",
        "rus": "ru",
        "ukr": "uk",
    }
    return aliases.get(normalized, normalized)


def effective_tesseract_code(label: str, installed_languages: set[str]) -> str:
    requested = tesseract_code(label)
    if requested in installed_languages:
        return requested
    if can_use_english_ocr_fallback(label) and "eng" in installed_languages:
        return "eng"
    return requested


def missing_required_ocr_message(label: str, installed_languages: set[str]) -> str:
    requested = tesseract_code(label)
    if requested in installed_languages:
        return ""
    if can_use_english_ocr_fallback(label) and "eng" in installed_languages:
        return ""
    required = required_traineddata(label)
    return f"Missing OCR language: click Install OCR Data or install {required}.traineddata into Tesseract tessdata."
