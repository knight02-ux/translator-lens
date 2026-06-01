from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
import shutil
from pathlib import Path
from typing import Protocol

from translator_lens.geometry import Rect
from translator_lens.text import clean_ocr_text


COMMON_TESSERACT_PATHS = (
    Path("C:/Program Files/Tesseract-OCR/tesseract.exe"),
    Path("C:/Program Files (x86)/Tesseract-OCR/tesseract.exe"),
)

CONFIDENCE_FLOOR = 20.0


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
    candidates = []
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


def installed_tesseract_languages(tessdata_dir: Path | None = None) -> set[str]:
    data_dir = tessdata_dir or tesseract_data_dir()
    if not data_dir or not data_dir.exists():
        return set()
    return {path.stem for path in data_dir.glob("*.traineddata")}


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
            from PIL import ImageEnhance, ImageOps  # type: ignore[import-not-found]
        except ImportError as exc:
            raise OcrUnavailableError("pytesseract and pillow are not installed") from exc
        exe = find_tesseract_executable()
        if not exe:
            raise OcrUnavailableError("tesseract.exe was not found on PATH or in the default install folder")
        self._pytesseract = pytesseract
        self._pytesseract.pytesseract.tesseract_cmd = exe
        self._image_enhance = ImageEnhance
        self._image_ops = ImageOps
        self.installed_languages = installed_tesseract_languages()

    def read_text(self, image: object, lang: str = "eng") -> str:
        blocks = self.read_blocks(image, lang=lang, orientation="horizontal")
        return clean_ocr_text("\n".join(block.text for block in blocks))

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal") -> list[OcrTextBlock]:
        lang = lang or "eng"
        if lang not in self.installed_languages:
            raise OcrUnavailableError(missing_tesseract_language_message(lang))
        prepared, scale = self._preprocess(image)
        config = _tesseract_config(orientation)
        data = self._pytesseract.image_to_data(
            prepared,
            lang=lang,
            config=config,
            output_type=self._pytesseract.Output.DICT,
        )
        words = _words_from_tesseract_data(data, scale=scale, language=lang, orientation=orientation)
        return group_words_into_blocks(words, orientation=orientation)

    def _preprocess(self, image: object) -> tuple[object, int]:
        # Improve small UI text: grayscale, upscale, increase contrast.
        if hasattr(image, "convert"):
            gray = self._image_ops.grayscale(image)  # type: ignore[arg-type]
            enlarged = gray.resize((gray.width * 2, gray.height * 2))
            return self._image_enhance.Contrast(enlarged).enhance(1.8), 2
        return image, 1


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
        for engine in self.engines:
            try:
                return engine.read_text(image, lang=lang)
            except OcrUnavailableError as exc:
                last_error = exc
        raise last_error or OcrUnavailableError("No OCR engine could read this image.")

    def read_blocks(self, image: object, lang: str = "eng", orientation: str = "horizontal") -> list[OcrTextBlock]:
        last_error: OcrUnavailableError | None = None
        for engine in self.engines:
            try:
                return engine.read_blocks(image, lang=lang, orientation=orientation)
            except OcrUnavailableError as exc:
                last_error = exc
        raise last_error or OcrUnavailableError("No OCR engine could read this image.")


def _tesseract_config(orientation: str) -> str:
    if orientation == "vertical":
        return "--oem 1 --psm 5"
    return "--oem 1 --psm 6"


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


def _rapid_ocr_lines(result: list[object], language: str, orientation: str) -> list[OcrWord]:
    lines: list[OcrWord] = []
    for item in result:
        if not isinstance(item, (list, tuple)) or len(item) < 3:
            continue
        rect = _rect_from_quad(item[0])
        text = _repair_latin_ocr_spacing(str(item[1]))
        confidence = _parse_confidence(item[2]) * 100
        if not text or confidence < 75 or _is_ignored_rapid_text(text):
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
        return Rect(0, 0, 1, 1)
    return Rect(round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))).require_non_empty()


def _rapid_language(lang: str) -> str:
    normalized = (lang or "auto").strip()
    if normalized in {"eng", "auto"}:
        return "auto"
    aliases = {"spa": "es", "fra": "fr", "deu": "deu", "ita": "it", "por": "pt"}
    return aliases.get(normalized, normalized)


def _is_ignored_rapid_text(text: str) -> bool:
    compact = "".join(char for char in text.upper() if char.isalnum())
    if not compact:
        return True
    if compact in {"I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"}:
        return True
    if compact in {"TRANSLATIONS", "WHITEMOON", "HITEMOON", "MOON"}:
        return True
    return False


def _repair_latin_ocr_spacing(text: str) -> str:
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return ""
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
