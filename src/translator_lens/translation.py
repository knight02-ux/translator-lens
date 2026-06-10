from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from translator_lens.text import clean_ocr_text


@dataclass(frozen=True, slots=True)
class TranslationRequest:
    text: str
    source_lang: str = "auto"
    target_lang: str = "en"


@dataclass(frozen=True, slots=True)
class TranslationResult:
    source_text: str
    translated_text: str
    source_lang: str
    target_lang: str
    provider: str
    created_at: datetime


class TranslationUnavailableError(RuntimeError):
    pass


def normalize_argos_code(code: str) -> str:
    normalized = (code or "").strip()
    aliases = {
        "zh-CN": "zh",
        "zh-TW": "zt",
        "auto": "",
    }
    return aliases.get(normalized, normalized)


class ArgosTranslator:
    provider_name = "argos/offline"

    def can_translate(self, source_lang: str, target_lang: str) -> bool:
        source = normalize_argos_code(source_lang)
        target = normalize_argos_code(target_lang)
        if not source or not target or source == target:
            return bool(source and target)
        return self._find_translation(source, target) is not None

    def install_pair(self, source_lang: str, target_lang: str) -> bool:
        source = normalize_argos_code(source_lang)
        target = normalize_argos_code(target_lang)
        if not source or not target:
            raise TranslationUnavailableError("Choose explicit source and target languages before installing a model.")
        if self.can_translate(source, target):
            return True
        try:
            from argostranslate import package, translate  # type: ignore[import-not-found]
        except ImportError as exc:
            raise TranslationUnavailableError("argostranslate is not installed. Run `uv sync` first.") from exc

        # Cache the package index to avoid repeated network requests.
        # The index file is typically valid for hours; 1-hour TTL is a
        # good balance between freshness and performance.
        index_path = package.get_package_index_path()
        stale = True
        if index_path.exists():
            try:
                age = datetime.now(UTC).timestamp() - index_path.stat().st_mtime
                stale = age > 3600  # 1 hour
            except OSError:
                stale = True
        if stale:
            package.update_package_index()
        available = package.get_available_packages()
        model = next(
            (
                item
                for item in available
                if item.from_code == source and item.to_code == target
            ),
            None,
        )
        if model is None:
            raise TranslationUnavailableError(f"No Argos model was found for {source}->{target}.")
        package.install_from_path(model.download())
        translate.load_installed_languages()
        return True

    def translate(self, request: TranslationRequest) -> TranslationResult:
        source_text = clean_ocr_text(request.text)
        source_lang = normalize_argos_code(request.source_lang)
        target_lang = normalize_argos_code(request.target_lang)
        if not source_text:
            translated = ""
        elif not source_lang or not target_lang:
            translated = _missing_model_text(source_text, source_lang, target_lang)
        elif source_lang == target_lang:
            translated = source_text
        else:
            translation = self._find_translation(source_lang, target_lang)
            if translation is None:
                translated = _missing_model_text(source_text, source_lang, target_lang)
            else:
                translated = translation.translate(source_text)
        return TranslationResult(
            source_text=source_text,
            translated_text=translated or "",
            source_lang=source_lang or request.source_lang,
            target_lang=target_lang or request.target_lang,
            provider=self.provider_name,
            created_at=datetime.now(UTC),
        )

    def _find_translation(self, source_lang: str, target_lang: str):
        try:
            from argostranslate import translate  # type: ignore[import-not-found]
        except ImportError as exc:
            raise TranslationUnavailableError("argostranslate is not installed. Run `uv sync` first.") from exc
        installed_languages = translate.get_installed_languages()
        source = next((lang for lang in installed_languages if lang.code == source_lang), None)
        target = next((lang for lang in installed_languages if lang.code == target_lang), None)
        if not source or not target:
            return None
        return source.get_translation(target)


def _missing_model_text(source_text: str, source_lang: str, target_lang: str) -> str:
    pair = f"{source_lang or 'source'}->{target_lang or 'target'}"
    return f"[Offline model missing for {pair}. Use Install Model once, then retry.]\n\nOCR text:\n{source_text}"


class DeepTranslator(ArgosTranslator):
    """Backward-compatible name; the default translator is now offline Argos."""


class GoogleWebTranslator:
    provider_name = "google/web"

    def can_translate(self, source_lang: str, target_lang: str) -> bool:
        return bool(_normalize_web_code(target_lang, is_source=False))

    def install_pair(self, source_lang: str, target_lang: str) -> bool:
        return self.can_translate(source_lang, target_lang)

    def translate(self, request: TranslationRequest) -> TranslationResult:
        source_text = clean_ocr_text(request.text)
        source_lang = _normalize_web_code(request.source_lang, is_source=True)
        target_lang = _normalize_web_code(request.target_lang, is_source=False)
        if not source_text:
            translated = ""
        elif not target_lang:
            translated = _missing_model_text(source_text, source_lang, target_lang)
        else:
            try:
                from deep_translator import GoogleTranslator  # type: ignore[import-not-found]

                translated = GoogleTranslator(
                    source=source_lang or "auto",
                    target=target_lang,
                ).translate(source_text)
                translated = clean_ocr_text(translated)
            except Exception as exc:
                raise TranslationUnavailableError(f"Google web translation failed: {exc}") from exc
        return TranslationResult(
            source_text=source_text,
            translated_text=translated,
            source_lang=source_lang or request.source_lang,
            target_lang=target_lang or request.target_lang,
            provider=self.provider_name,
            created_at=datetime.now(UTC),
        )


class HybridTranslator:
    provider_name = "hybrid"

    def __init__(self, translators: list[ArgosTranslator | GoogleWebTranslator]) -> None:
        if not translators:
            raise TranslationUnavailableError("At least one translator is required.")
        self.translators = translators

    def can_translate(self, source_lang: str, target_lang: str) -> bool:
        return any(translator.can_translate(source_lang, target_lang) for translator in self.translators)

    def install_pair(self, source_lang: str, target_lang: str) -> bool:
        for translator in self.translators:
            if isinstance(translator, ArgosTranslator):
                return translator.install_pair(source_lang, target_lang)
        return self.translators[0].install_pair(source_lang, target_lang)

    def translate(self, request: TranslationRequest) -> TranslationResult:
        last_error: TranslationUnavailableError | None = None
        for translator in self.translators:
            try:
                result = translator.translate(request)
            except TranslationUnavailableError as exc:
                last_error = exc
                continue
            if not result.translated_text.startswith("[Offline model missing"):
                return result
        if last_error:
            raise last_error
        return self.translators[-1].translate(request)


def _normalize_web_code(code: str, *, is_source: bool) -> str:
    normalized = (code or "").strip()
    if is_source and normalized in {"", "auto"}:
        return "auto"
    aliases = {
        "zh-CN": "zh-CN",
        "zh-TW": "zh-TW",
        "zt": "zh-TW",
    }
    return aliases.get(normalized, normalized)


def build_default_translator() -> ArgosTranslator | GoogleWebTranslator | HybridTranslator:
    translators: list[ArgosTranslator | GoogleWebTranslator] = []
    # Offline-first: Argos translator goes first so translation works
    # without network access. GoogleWebTranslator is the fallback.
    translators.append(ArgosTranslator())
    translators.append(GoogleWebTranslator())
    if len(translators) == 1:
        return translators[0]
    return HybridTranslator(translators)


LocalTranslator = ArgosTranslator
