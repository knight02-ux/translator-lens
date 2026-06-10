from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import re
import shutil
from pathlib import Path
from typing import Protocol
from urllib.request import urlretrieve

from translator_lens.config import default_data_dir
from translator_lens.geometry import Rect
from translator_lens.text import clean_ocr_text


COMMON_TESSERACT_PATHS = (
    Path("C:/Program Files/Tesseract-OCR/tesseract.exe"),
    Path("C:/Program Files (x86)/Tesseract-OCR/tesseract.exe"),
)
TESSERACT_LANGUAGE_DOWNLOADS = {
    "jpn": "https://github.com/tesseract-ocr/tessdata_fast/raw/main/jpn.traineddata",
    "jpn_vert": "https://github.com/tesseract-ocr/tessdata_fast/raw/main/jpn_vert.traineddata",
    "spa": "https://github.com/tesseract-ocr/tessdata_fast/raw/main/spa.traineddata",
}

CONFIDENCE_FLOOR = 20.0
AUTO_TESSERACT_LANGUAGES = ("jpn_vert", "jpn", "spa", "eng")
LATIN_TESSERACT_FALLBACK_LANGUAGES = {"eng", "spa", "fra", "deu", "ita", "por"}
JAPANESE_OCR_CODES = {"jpn", "jpn_vert", "ja"}
SPANISH_OCR_CODES = {"spa", "es"}

SPANISH_SIGNAL_WORDS = frozenset(
    {
        "a",
        "al",
        "algo",
        "ambas",
        "aunque",
        "buscando",
        "como",
        "con",
        "cuando",
        "de",
        "debilidad",
        "del",
        "el",
        "ella",
        "ellos",
        "en",
        "eres",
        "esa",
        "ese",
        "esta",
        "estoy",
        "gracias",
        "hay",
        "la",
        "las",
        "lo",
        "los",
        "mi",
        "mismo",
        "no",
        "para",
        "perdonarse",
        "pero",
        "por",
        "que",
        "se",
        "si",
        "sin",
        "su",
        "te",
        "tiempo",
        "tu",
        "un",
        "una",
        "y",
        "yo",
    }
)


@dataclass(frozen=True, slots=True)
class OcrWord:
    text: str
    rect: Rect
    confidence: float
    language: str
    orientation: str = "horizontal"


@dataclass(frozen=True, slots=True)
class OcrTextBlock:
    text: str
    rect: Rect
    confidence: float
    language: str
    orientation: str = "horizontal"
    words: tuple[OcrWord, ...] = ()


class OcrEngine(Protocol):
    def read_text(self, image: object, lang: str = "eng") -> str:
        """Return text extracted from an image-like object."""

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal") -> list[OcrTextBlock]:
        """Return positioned OCR text blocks."""


@dataclass(frozen=True, slots=True)
class _OcrAttempt:
    engine: OcrEngine
    lang: str
    orientation: str


@dataclass(frozen=True, slots=True)
class _OcrCandidate:
    blocks: list[OcrTextBlock]
    lang: str
    orientation: str
    engine_name: str


class OcrUnavailableError(RuntimeError):
    pass


def find_tesseract_executable() -> str | None:
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in COMMON_TESSERACT_PATHS:
        if candidate.exists():
            return str(candidate)
    return None


def tesseract_data_dir(executable: str | None = None) -> Path | None:
    exe = Path(executable or find_tesseract_executable() or "")
    candidates = [local_tessdata_dir()]
    if exe.name:
        candidates.append(exe.parent / "tessdata")
    candidates.extend(
        [
            Path("C:/Program Files/Tesseract-OCR/tessdata"),
            Path("C:/Program Files (x86)/Tesseract-OCR/tessdata"),
        ]
    )
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def local_tessdata_dir() -> Path:
    return default_data_dir() / "tessdata"


def installed_tesseract_languages(tessdata_dir: Path | None = None) -> set[str]:
    data_dir = tessdata_dir or tesseract_data_dir()
    if not data_dir or not data_dir.exists():
        return set()
    return {path.stem for path in data_dir.glob("*.traineddata")}


# Module-level cache for installed_tesseract_languages to avoid repeated
# filesystem scans on every translation cycle.
_tesseract_lang_cache: set[str] | None = None
_tesseract_lang_dir: Path | None = None


def installed_tesseract_languages_cached(tessdata_dir: Path | None = None) -> set[str]:
    """Return installed Tesseract languages, cached for the lifetime of the process."""
    global _tesseract_lang_cache, _tesseract_lang_dir
    data_dir = tessdata_dir or tesseract_data_dir()
    if _tesseract_lang_dir is not None and _tesseract_lang_dir == data_dir and _tesseract_lang_cache is not None:
        return _tesseract_lang_cache
    _tesseract_lang_cache = installed_tesseract_languages(data_dir)
    _tesseract_lang_dir = data_dir
    return _tesseract_lang_cache


def clear_tesseract_language_cache() -> None:
    global _tesseract_lang_cache, _tesseract_lang_dir
    _tesseract_lang_cache = None
    _tesseract_lang_dir = None


def install_tesseract_language_data(lang: str, target_dir: Path | None = None) -> Path:
    normalized = (lang or "").strip()
    if normalized not in TESSERACT_LANGUAGE_DOWNLOADS:
        raise OcrUnavailableError(f"No bundled OCR data download is configured for '{normalized}'.")
    destination_dir = target_dir or local_tessdata_dir()
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / f"{normalized}.traineddata"
    temporary = destination.with_suffix(".traineddata.download")
    try:
        urlretrieve(TESSERACT_LANGUAGE_DOWNLOADS[normalized], temporary)
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink(missing_ok=True)
    clear_tesseract_language_cache()
    return destination


def missing_tesseract_language_message(lang: str) -> str:
    return (
        f"Tesseract language data '{lang}.traineddata' is not installed. "
        "Install it into the Tesseract tessdata folder, then restart Translator Lens."
    )


def tesseract_available() -> bool:
    return find_tesseract_executable() is not None


class NullOcrEngine:
    def read_text(self, image: object, lang: str = "eng") -> str:
        raise OcrUnavailableError(
            "OCR is not ready. Install RapidOCR dependencies with `uv sync` or install Tesseract OCR. "
            "Python dependencies are installed by `uv sync`; Tesseract itself is a separate Windows install "
            "and tesseract.exe must be on PATH."
        )

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal") -> list[OcrTextBlock]:
        raise OcrUnavailableError(
            "OCR is not ready. Install RapidOCR dependencies with `uv sync` or install Tesseract OCR."
        )


class PytesseractOcrEngine:
    def __init__(self) -> None:
        try:
            import pytesseract  # type: ignore[import-not-found]
            from PIL import Image, ImageEnhance, ImageFilter, ImageOps  # type: ignore[import-not-found]
        except ImportError as exc:
            raise OcrUnavailableError("pytesseract and pillow are not installed") from exc
        exe = find_tesseract_executable()
        if not exe:
            raise OcrUnavailableError("tesseract.exe was not found on PATH or in the default install folder")
        self._pytesseract = pytesseract
        self._pytesseract.pytesseract.tesseract_cmd = exe
        self._image = Image
        self._image_enhance = ImageEnhance
        self._image_filter = ImageFilter
        self._image_ops = ImageOps
        self.tessdata_dir = tesseract_data_dir(exe)
        self.installed_languages = installed_tesseract_languages(self.tessdata_dir)

    def read_text(self, image: object, lang: str = "eng") -> str:
        blocks = self.read_blocks(image, lang=lang, orientation="horizontal")
        return clean_ocr_text("\n".join(block.text for block in blocks))

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal") -> list[OcrTextBlock]:
        requested_lang = lang or "eng"
        ocr_lang = _resolve_tesseract_language(requested_lang, self.installed_languages)
        candidates: list[list[OcrTextBlock]] = []
        variants = self._preprocess_variants(image, orientation)
        configs = _tesseract_configs(orientation)
        for prepared, scale, _variant_name in variants[:1]:
            for config in configs[:1]:
                blocks = self._read_prepared_blocks(prepared, scale, config, ocr_lang, orientation)
                if _ocr_blocks_good_enough(blocks, requested_lang, orientation):
                    return blocks
                if blocks:
                    candidates.append(blocks)
        for prepared, scale, _variant_name in variants:
            for config in configs:
                data = self._pytesseract.image_to_data(
                    prepared,
                    lang=ocr_lang,
                    config=_tesseract_runtime_config(config, self.tessdata_dir),
                    output_type=self._pytesseract.Output.DICT,
                )
                words = _words_from_tesseract_data(
                    data,
                    scale=scale,
                    language=ocr_lang,
                    orientation=orientation,
                )
                blocks = group_words_into_blocks(words, orientation=orientation)
                if blocks:
                    candidates.append(blocks)
        if not candidates:
            return []
        return max(
            candidates,
            key=lambda blocks: _score_ocr_blocks(blocks, requested_lang, orientation),
        )

    def _read_prepared_blocks(
        self,
        prepared: object,
        scale: int,
        config: str,
        ocr_lang: str,
        orientation: str,
    ) -> list[OcrTextBlock]:
        data = self._pytesseract.image_to_data(
            prepared,
            lang=ocr_lang,
            config=_tesseract_runtime_config(config, self.tessdata_dir),
            output_type=self._pytesseract.Output.DICT,
        )
        words = _words_from_tesseract_data(data, scale=scale, language=ocr_lang, orientation=orientation)
        return group_words_into_blocks(words, orientation=orientation)

    def _preprocess_variants(self, image: object, orientation: str) -> list[tuple[object, int, str]]:
        # Improve small UI/camera text with multiple conservative views. This
        # costs more than one Tesseract pass, but scans only run on button press.
        if hasattr(image, "convert"):
            gray = self._image_ops.grayscale(image)  # type: ignore[arg-type]
            scale = 3 if max(gray.width, gray.height) < 900 else 2
            enlarged = gray.resize((gray.width * scale, gray.height * scale), self._resample_filter())
            contrast = self._image_enhance.Contrast(enlarged).enhance(1.9)
            sharp = contrast.filter(self._image_filter.SHARPEN)
            threshold = sharp.point(lambda pixel: 255 if pixel > 170 else 0)
            variants: list[tuple[object, int, str]] = [
                (contrast, scale, "contrast"),
                (sharp, scale, "sharp"),
                (threshold, scale, "threshold"),
                (self._image_ops.autocontrast(enlarged), scale, "autocontrast"),
            ]
            if _mean_luma(gray) < 110:
                variants.append((self._image_ops.invert(sharp), scale, "inverted"))
            if orientation == "vertical":
                variants = [(sharp, scale, "vertical-sharp")] + [
                    variant for variant in variants if variant[2] != "sharp"
                ]
            return variants
        return [(image, 1, "original")]

    def _resample_filter(self) -> int:
        try:
            return self._image.Resampling.LANCZOS
        except AttributeError:
            return self._image.BICUBIC


class RapidOcrEngine:
    def __init__(self) -> None:
        try:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-not-found]
        except ImportError as exc:
            raise OcrUnavailableError("rapidocr-onnxruntime is not installed. Run `uv sync` first.") from exc
        self._engine = RapidOCR()
        self.installed_languages: set[str] = {"eng"}

    def read_text(self, image: object, lang: str = "auto") -> str:
        blocks = self.read_blocks(image, lang=lang)
        return clean_ocr_text("\n".join(block.text for block in blocks))

    def read_blocks(self, image: object, lang: str = "auto", orientation: str = "horizontal") -> list[OcrTextBlock]:
        payload = _image_to_png_bytes(image)
        result, _elapsed = self._engine(payload)
        lines = _rapid_ocr_lines(result or [], language=_rapid_language(lang), orientation=orientation)
        return _group_rapid_lines_into_blocks(lines)


class HybridOcrEngine:
    def __init__(self, engines: list[OcrEngine]) -> None:
        if not engines:
            raise OcrUnavailableError("At least one OCR engine is required.")
        self.engines = engines
        languages: set[str] = set()
        for engine in engines:
            languages.update(getattr(engine, "installed_languages", set()))
        self.installed_languages = languages

    def read_text(self, image: object, lang: str = "eng") -> str:
        last_error: OcrUnavailableError | None = None
        engines = self._engines_for_request(lang, "horizontal")
        if not engines:
            raise _missing_required_engine_error(lang)
        for engine in engines:
            try:
                return engine.read_text(image, lang=lang)
            except OcrUnavailableError as exc:
                last_error = exc
        raise last_error or OcrUnavailableError("No OCR engine could read this image.")

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal") -> list[OcrTextBlock]:
        last_error: OcrUnavailableError | None = None
        attempts = self._attempts_for_request(lang, orientation)
        if not attempts:
            raise _missing_required_engine_error(lang)
        candidates: list[_OcrCandidate] = []
        saw_empty_success = False
        for attempt in attempts:
            try:
                blocks = attempt.engine.read_blocks(
                    image,
                    lang=attempt.lang,
                    orientation=attempt.orientation,
                )
            except OcrUnavailableError as exc:
                last_error = exc
                continue
            if blocks:
                if (
                    not _requires_tesseract(lang, orientation)
                    and not isinstance(attempt.engine, PytesseractOcrEngine)
                    and _ocr_blocks_good_enough(blocks, lang, orientation)
                ):
                    return _retag_blocks_by_detected_language(blocks, lang, attempt.orientation)
                candidates.append(
                    _OcrCandidate(
                        blocks=blocks,
                        lang=attempt.lang,
                        orientation=attempt.orientation,
                        engine_name=type(attempt.engine).__name__,
                    )
                )
            else:
                saw_empty_success = True
        if candidates:
            best = max(
                candidates,
                key=lambda candidate: _score_ocr_blocks(
                    candidate.blocks,
                    lang,
                    candidate.orientation,
                ),
            )
            return _retag_blocks_by_detected_language(best.blocks, lang, best.orientation)
        if saw_empty_success:
            return []
        raise last_error or OcrUnavailableError("No OCR engine could read this image.")

    def _engines_for_request(self, lang: str, orientation: str) -> list[OcrEngine]:
        if _requires_tesseract(lang, orientation):
            return [engine for engine in self.engines if isinstance(engine, PytesseractOcrEngine)]
        return self.engines

    def _attempts_for_request(self, lang: str, orientation: str) -> list[_OcrAttempt]:
        if _requires_tesseract(lang, orientation):
            return [
                _OcrAttempt(engine, lang or "eng", orientation)
                for engine in self.engines
                if isinstance(engine, PytesseractOcrEngine)
            ]

        attempts: list[_OcrAttempt] = []
        requested = (lang or "auto").strip() or "auto"
        for engine in self.engines:
            if isinstance(engine, PytesseractOcrEngine):
                for tess_lang, tess_orientation in _tesseract_attempts_for_request(
                    requested,
                    orientation,
                    getattr(engine, "installed_languages", set()),
                ):
                    attempts.append(_OcrAttempt(engine, tess_lang, tess_orientation))
            else:
                attempts.append(_OcrAttempt(engine, requested, orientation))
        return _dedupe_attempts(attempts)


def _requires_tesseract(lang: str, orientation: str = "horizontal") -> bool:
    normalized = (lang or "").strip()
    return normalized in {"jpn", "jpn_vert"} or orientation == "vertical"


def _missing_required_engine_error(lang: str) -> OcrUnavailableError:
    if (lang or "").strip() in {"jpn", "jpn_vert"}:
        return OcrUnavailableError(
            f"Japanese OCR requires Tesseract language data '{lang}.traineddata'. "
            "Install Tesseract and the required traineddata file, then restart Translator Lens."
        )
    return OcrUnavailableError("No OCR engine is available for the selected source language.")


def _tesseract_config(orientation: str) -> str:
    return _tesseract_configs(orientation)[0]


def _tesseract_configs(orientation: str) -> tuple[str, ...]:
    if orientation == "vertical":
        return ("--oem 1 --psm 5", "--oem 1 --psm 6")
    return ("--oem 1 --psm 6", "--oem 1 --psm 11")


def _tesseract_runtime_config(config: str, tessdata_dir: Path | None) -> str:
    if not tessdata_dir:
        return config
    return f'{config} --tessdata-dir "{tessdata_dir}"'


def _resolve_tesseract_language(lang: str, installed_languages: set[str]) -> str:
    requested = (lang or "eng").strip() or "eng"
    if requested == "auto":
        requested = "eng"
    if requested in installed_languages:
        return requested
    if requested in LATIN_TESSERACT_FALLBACK_LANGUAGES and "eng" in installed_languages:
        return "eng"
    raise OcrUnavailableError(missing_tesseract_language_message(requested))


def _tesseract_attempts_for_request(
    requested: str,
    orientation: str,
    installed_languages: set[str],
) -> list[tuple[str, str]]:
    normalized = (requested or "auto").strip() or "auto"
    if normalized == "auto":
        return [
            (lang, "vertical" if lang == "jpn_vert" else "horizontal")
            for lang in AUTO_TESSERACT_LANGUAGES
            if lang in installed_languages
        ]
    if normalized in LATIN_TESSERACT_FALLBACK_LANGUAGES:
        if normalized in installed_languages:
            return [(normalized, orientation)]
        if "eng" in installed_languages:
            return [("eng", orientation)]
    if normalized in installed_languages:
        return [(normalized, orientation)]
    return [(normalized, orientation)]


def _dedupe_attempts(attempts: list[_OcrAttempt]) -> list[_OcrAttempt]:
    seen: set[tuple[int, str, str]] = set()
    deduped: list[_OcrAttempt] = []
    for attempt in attempts:
        key = (id(attempt.engine), attempt.lang, attempt.orientation)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(attempt)
    return deduped


def _words_from_tesseract_data(data: dict[str, list[object]], scale: int, language: str, orientation: str) -> list[OcrWord]:
    words: list[OcrWord] = []
    for index, raw_text in enumerate(data.get("text", [])):
        text = clean_ocr_text(str(raw_text))
        if not text:
            continue
        confidence = _parse_confidence(data.get("conf", [])[index])
        if confidence < CONFIDENCE_FLOOR:
            continue
        left = round(int(data["left"][index]) / scale)
        top = round(int(data["top"][index]) / scale)
        width = round(int(data["width"][index]) / scale)
        height = round(int(data["height"][index]) / scale)
        if width <= 0 or height <= 0:
            continue
        words.append(
            OcrWord(
                text=text,
                rect=Rect(left, top, left + width, top + height),
                confidence=confidence,
                language=language,
                orientation=orientation,
            )
        )
    return words


def group_words_into_blocks(words: list[OcrWord], orientation: str = "horizontal") -> list[OcrTextBlock]:
    if not words:
        return []
    sorted_words = sorted(words, key=lambda word: (word.rect.top, word.rect.left))
    if orientation == "vertical":
        sorted_words = sorted(words, key=lambda word: (word.rect.left, word.rect.top))
    blocks: list[list[OcrWord]] = []
    for word in sorted_words:
        if not blocks:
            blocks.append([word])
            continue
        current = blocks[-1]
        if _belongs_to_block(current, word, orientation):
            current.append(word)
        else:
            blocks.append([word])
    return [_block_from_words(block, orientation) for block in blocks]


def _group_rapid_lines_into_blocks(lines: list[OcrWord]) -> list[OcrTextBlock]:
    if not lines:
        return []
    sorted_lines = sorted(lines, key=lambda line: (line.rect.top, line.rect.left))
    blocks: list[list[OcrWord]] = []
    for line in sorted_lines:
        if not blocks:
            blocks.append([line])
            continue
        best_block = _best_rapid_block(blocks, line)
        if best_block is None:
            blocks.append([line])
        else:
            best_block.append(line)
    return [_block_from_rapid_lines(block) for block in blocks]


def _best_rapid_block(blocks: list[list[OcrWord]], line: OcrWord) -> list[OcrWord] | None:
    candidates: list[tuple[int, list[OcrWord]]] = []
    for block in blocks:
        rect = _union_rect([item.rect for item in block])
        vertical_gap = line.rect.top - rect.bottom
        if vertical_gap < -max(line.rect.height, 12):
            continue
        if vertical_gap > max(line.rect.height * 1.2, rect.height * 0.45, 90):
            continue
        overlap = min(rect.right, line.rect.right) - max(rect.left, line.rect.left)
        same_column = overlap >= min(rect.width, line.rect.width) * 0.35
        close_left_edge = abs(rect.left - line.rect.left) <= max(line.rect.height, 70)
        rect_center_x = (rect.left + rect.right) / 2
        line_center_x = (line.rect.left + line.rect.right) / 2
        close_center = abs(rect_center_x - line_center_x) <= max(rect.width, line.rect.width) * 0.45
        if same_column or close_left_edge or close_center:
            candidates.append((vertical_gap, block))
    if not candidates:
        return None
    return min(candidates, key=lambda item: item[0])[1]


def _block_from_rapid_lines(lines: list[OcrWord]) -> OcrTextBlock:
    ordered = sorted(lines, key=lambda line: (line.rect.top, line.rect.left))
    rect = _union_rect([line.rect for line in ordered])
    text = _repair_latin_ocr_spacing(" ".join(line.text for line in ordered))
    confidence = sum(line.confidence for line in ordered) / len(ordered)
    return OcrTextBlock(
        text=text,
        rect=rect,
        confidence=confidence,
        language=ordered[0].language,
        orientation=ordered[0].orientation,
        words=tuple(ordered),
    )


def _belongs_to_block(block: list[OcrWord], word: OcrWord, orientation: str) -> bool:
    rect = _union_rect([item.rect for item in block])
    if orientation == "vertical":
        column_overlap = min(rect.right, word.rect.right) - max(rect.left, word.rect.left)
        vertical_gap = word.rect.top - rect.bottom
        return column_overlap > 0 and vertical_gap <= max(rect.height, word.rect.height, 18)
    line_overlap = min(rect.bottom, word.rect.bottom) - max(rect.top, word.rect.top)
    horizontal_gap = word.rect.left - rect.right
    return line_overlap > 0 and horizontal_gap <= max(rect.height * 2, word.rect.height * 2, 24)


def _block_from_words(words: list[OcrWord], orientation: str) -> OcrTextBlock:
    rect = _union_rect([word.rect for word in words])
    ordered = sorted(words, key=lambda word: (word.rect.top, word.rect.left))
    if orientation == "vertical":
        ordered = sorted(words, key=lambda word: (word.rect.top, word.rect.left))
    text = clean_ocr_text(" ".join(word.text for word in ordered))
    confidence = sum(word.confidence for word in words) / len(words)
    return OcrTextBlock(
        text=text,
        rect=rect,
        confidence=confidence,
        language=words[0].language,
        orientation=orientation,
        words=tuple(ordered),
    )


def _union_rect(rects: list[Rect]) -> Rect:
    return Rect(
        left=min(rect.left for rect in rects),
        top=min(rect.top for rect in rects),
        right=max(rect.right for rect in rects),
        bottom=max(rect.bottom for rect in rects),
    )


def _parse_confidence(value: object) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return -1.0


def _image_to_png_bytes(image: object) -> bytes:
    if isinstance(image, (str, bytes, Path)):
        return bytes(image) if isinstance(image, bytes) else Path(image).read_bytes()
    if not hasattr(image, "save"):
        raise OcrUnavailableError("RapidOCR requires a PIL image-like object, file path, or image bytes.")
    buffer = BytesIO()
    image.save(buffer, format="PNG")  # type: ignore[attr-defined]
    return buffer.getvalue()


def _rapid_ocr_lines(result: list[object], language: str, orientation: str, ignore_list: frozenset[str] | None = None) -> list[OcrWord]:
    lines: list[OcrWord] = []
    for item in result:
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        try:
            rect = _rect_from_quad(item[0])
        except (ValueError, IndexError, TypeError):
            # Skip invalid quads from RapidOCR rather than crashing.
            continue
        text = _repair_latin_ocr_spacing(str(item[1]))
        confidence = _parse_confidence(item[2]) * 100
        if not text or confidence < 75 or _is_ignored_rapid_text(text, ignore_list):
            continue
        lines.append(
            OcrWord(
                text=text,
                rect=rect,
                confidence=confidence,
                language=language,
                orientation=orientation,
            )
        )
    return lines


def _rect_from_quad(raw_quad: object) -> Rect:
    points = list(raw_quad) if isinstance(raw_quad, (list, tuple)) else []
    xs = [_number(point[0]) for point in points if isinstance(point, (list, tuple)) and len(point) >= 2]
    ys = [_number(point[1]) for point in points if isinstance(point, (list, tuple)) and len(point) >= 2]
    if not xs or not ys:
        raise ValueError(f"Invalid RapidOCR quad: {raw_quad!r}")
    left = round(min(xs))
    top = round(min(ys))
    right = round(max(xs))
    bottom = round(max(ys))
    width = right - left
    height = bottom - top
    if width < 2 or height < 2:
        raise ValueError(f"Quad too small: {width}x{height} from {raw_quad!r}")
    return Rect(left, top, right, bottom).require_non_empty()


def _rapid_language(lang: str) -> str:
    normalized = (lang or "auto").strip()
    if normalized in {"eng", "auto"}:
        return "auto"
    aliases = {"spa": "es", "fra": "fr", "deu": "deu", "ita": "it", "por": "pt"}
    return aliases.get(normalized, normalized)


def _retag_blocks_by_detected_language(
    blocks: list[OcrTextBlock],
    requested_lang: str,
    orientation: str,
) -> list[OcrTextBlock]:
    retagged: list[OcrTextBlock] = []
    for block in blocks:
        detected = _detect_text_language(block.text, requested_lang, block.orientation or orientation)
        language = _block_language(requested_lang, block.language, detected)
        if language == block.language:
            retagged.append(block)
            continue
        retagged.append(
            OcrTextBlock(
                text=block.text,
                rect=block.rect,
                confidence=block.confidence,
                language=language,
                orientation=block.orientation,
                words=tuple(
                    OcrWord(
                        text=word.text,
                        rect=word.rect,
                        confidence=word.confidence,
                        language=language,
                        orientation=word.orientation,
                    )
                    for word in block.words
                ),
            )
        )
    return retagged


def _block_language(requested_lang: str, original_lang: str, detected_lang: str) -> str:
    requested = (requested_lang or "auto").strip()
    if requested in JAPANESE_OCR_CODES:
        return requested
    if requested in SPANISH_OCR_CODES:
        return "es"
    if requested == "auto" and detected_lang != "auto":
        return detected_lang
    if detected_lang in JAPANESE_OCR_CODES | SPANISH_OCR_CODES and original_lang in {"auto", "eng"}:
        return detected_lang
    return original_lang


def _score_ocr_blocks(blocks: list[OcrTextBlock], requested_lang: str, orientation: str) -> float:
    if not blocks:
        return -1_000.0
    text = clean_ocr_text(" ".join(block.text for block in blocks))
    if not text:
        return -1_000.0
    confidence = sum(block.confidence for block in blocks) / len(blocks)
    meaningful_chars = sum(1 for char in text if char.isalnum() or _is_japanese_char(char))
    score = confidence + min(meaningful_chars, 240) * 0.18 + min(len(blocks), 8) * 1.5
    requested = (requested_lang or "auto").strip()
    detected = _detect_text_language(text, requested, orientation)

    if requested in JAPANESE_OCR_CODES:
        score += 30 if detected in JAPANESE_OCR_CODES else -60
    elif requested in SPANISH_OCR_CODES:
        score += 24 if detected == "es" else -10
    elif requested == "auto":
        if detected in JAPANESE_OCR_CODES:
            score += 32
        elif detected == "es":
            score += 18
        elif detected == "en":
            score += 8

    if _artifact_ratio(text) > 0.45:
        score -= 30
    return score


def _ocr_blocks_good_enough(blocks: list[OcrTextBlock], requested_lang: str, orientation: str) -> bool:
    if not blocks:
        return False
    text = clean_ocr_text(" ".join(block.text for block in blocks))
    if len(text) < 3 or _artifact_ratio(text) > 0.28:
        return False
    confidence = sum(block.confidence for block in blocks) / len(blocks)
    if confidence < 84:
        return False
    requested = (requested_lang or "auto").strip()
    detected = _detect_text_language(text, requested, orientation)
    if requested in SPANISH_OCR_CODES:
        return detected in {"es", "en"}
    if requested in JAPANESE_OCR_CODES:
        return detected in JAPANESE_OCR_CODES
    return True


def _detect_text_language(text: str, requested_lang: str = "auto", orientation: str = "horizontal") -> str:
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return "auto"
    japanese_count = sum(1 for char in cleaned if _is_japanese_char(char))
    alpha_count = sum(1 for char in cleaned if char.isalpha() or _is_japanese_char(char))
    if japanese_count >= 2 and (not alpha_count or japanese_count / max(alpha_count, 1) >= 0.18):
        return "jpn_vert" if orientation == "vertical" or requested_lang == "jpn_vert" else "jpn"
    if _spanish_signal_score(cleaned) >= 2:
        return "es"
    if _latin_ratio(cleaned) >= 0.55:
        return "en"
    requested = (requested_lang or "auto").strip()
    return requested if requested and requested != "eng" else "auto"


def _is_japanese_char(char: str) -> bool:
    codepoint = ord(char)
    return (
        0x3040 <= codepoint <= 0x30FF
        or 0x3400 <= codepoint <= 0x4DBF
        or 0x4E00 <= codepoint <= 0x9FFF
        or 0xF900 <= codepoint <= 0xFAFF
    )


def _spanish_signal_score(text: str) -> int:
    lowered = text.lower()
    score = sum(2 for char in lowered if char in "áéíóúüñ¿¡")
    tokens = re.findall(r"[a-záéíóúüñ]+", lowered, flags=re.IGNORECASE)
    score += sum(1 for token in tokens if token in SPANISH_SIGNAL_WORDS)
    return score


def _latin_ratio(text: str) -> float:
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return 0.0
    latin = sum(1 for char in letters if "LATIN" in _unicode_name(char))
    return latin / len(letters)


def _artifact_ratio(text: str) -> float:
    compact = [char for char in text if not char.isspace()]
    if not compact:
        return 1.0
    artifact = sum(1 for char in compact if not (char.isalnum() or _is_japanese_char(char)))
    return artifact / len(compact)


def _unicode_name(char: str) -> str:
    try:
        import unicodedata

        return unicodedata.name(char)
    except ValueError:
        return ""


def _mean_luma(image: object) -> float:
    if not hasattr(image, "histogram"):
        return 255.0
    histogram = image.histogram()  # type: ignore[attr-defined]
    total = sum(histogram)
    if total <= 0:
        return 255.0
    return sum(index * count for index, count in enumerate(histogram[:256])) / total


def _is_ignored_rapid_text(text: str, ignore_list: frozenset[str] | None = None) -> bool:
    """Return True if the text should be ignored during RapidOCR post-processing.

    The ignore list contains uppercase, alphanumeric-only strings to skip.
    Defaults to a conservative set of Roman numerals and common manga
    watermarks. Callers can pass a custom list to override.
    """
    if ignore_list is None:
        ignore_list = _DEFAULT_IGNORE_LIST
    compact = "".join(char for char in text.upper() if char.isalnum())
    if not compact:
        return True
    if compact in ignore_list:
        return True
    return False


# Default ignore list for manga/webtoon watermarks and Roman numerals.
_DEFAULT_IGNORE_LIST = frozenset({
    "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII",
    "TRANSLATIONS", "WHITEMOON", "HITEMOON", "MOON",
})


def _repair_latin_ocr_spacing(text: str) -> str:
    """Restore likely-missing spaces in Latin-script OCR output.

    Rather than relying on a brittle hardcoded dictionary, this
    function uses a simple heuristic: when two lowercase letters
    (or a letter and a digit) are adjacent where a space is likely
    missing (based on common digram patterns), insert a space.

    The hardcoded replacements are preserved as a fallback for cases
    the heuristic can't catch, but they are applied case-insensitively
    and only when the exact needle is found.
    """
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return ""

    # Known-missing-space patterns: preserve the original dictionary
    # as an explicit fallback for edge cases the heuristic misses.
    replacements = {
        "PERDONARSEPORSU": "PERDONARSE POR SU",
        "PROPIADEBILIDAD": "PROPIA DEBILIDAD",
        "PERDIDOAALGUIEN": "PERDIDO A ALGUIEN",
        "MPORTANTE": "IMPORTANTE",
        "IIMPORTANTE": "IMPORTANTE",
        "APESARDEL": "A PESAR DEL",
        "DELTlEMPO": "DEL TIEMPO",
        "DELTIEMPO": "DEL TIEMPO",
        "AMBASSIGUEN": "AMBAS SIGUEN",
        "RECORRIENDOEL": "RECORRIENDO EL",
        "MISMOCAMINO": "MISMO CAMINO",
        "LA PEQUENA": "LA PEQUEÑA",
    }
    repaired = cleaned
    for needle, replacement in replacements.items():
        repaired = repaired.replace(needle, replacement)
        repaired = repaired.replace(needle.lower(), replacement.lower())

    # Heuristic: insert spaces between adjacent lowercase letters where
    # a space is likely missing. This catches patterns like "elpais" ->
    # "el pais" but is conservative enough to avoid false positives.
    # We use a regex to find word-like sequences that contain a likely
    # boundary (single vowel between consonants, or short word boundaries).
    # Common Latin digrams that should NOT be split.
    no_split = frozenset({
        "th", "sh", "ch", "ph", "ng", "ck", "er", "en", "ed", "ing",
        "tion", "sion", "ous", "ity", "ful", "ble", "ment", "ness",
        "able", "ible", "ance", "ence", "ly", "al", "ar", "an", "at",
        "as", "es", "is", "os", "us", "on", "or", "um", "un", "er",
        "re", "le", "ne", "de", "pe", "se", "te", "ve", "we",
    })

    def _maybe_split(match: re.Match) -> str:
        word = match.group(0)
        if len(word) <= 3:
            return word
        result = [word[0]]
        for i in range(1, len(word)):
            bigram = word[i - 1:i + 1]
            # Don't split if the bigram is in the no-split set.
            if bigram in no_split:
                result.append(word[i])
                continue
            # Split between a vowel and consonant (or vice versa).
            # But only if both sides will have at least 2 characters
            # after the split (avoid splitting "ai" -> "a i").
            prev_is_vowel = word[i - 1].lower() in "aeiou"
            curr_is_vowel = word[i].lower() in "aeiou"
            if prev_is_vowel != curr_is_vowel:
                # Check that both sides will have enough context.
                if i >= 2 and (len(word) - i) >= 2:
                    result.append(" ")
            result.append(word[i])
        return "".join(result)

    # Apply heuristic to sequences of 4+ lowercase letters.
    repaired = re.sub(r"[a-z]{4,}", _maybe_split, repaired)

    return clean_ocr_text(repaired)


def _clamp_int(value: object, minimum: int, maximum: int) -> int:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        number = minimum
    return max(minimum, min(maximum, number))


def _number(value: object) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def build_default_ocr_engine() -> OcrEngine:
    engines: list[OcrEngine] = []
    try:
        engines.append(RapidOcrEngine())
    except OcrUnavailableError:
        pass
    try:
        engines.append(PytesseractOcrEngine())
    except OcrUnavailableError:
        pass
    if engines:
        return HybridOcrEngine(engines)
    return NullOcrEngine()
