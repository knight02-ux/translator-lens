from __future__ import annotations

from queue import Empty, Queue
import threading
import tkinter as tk
from tkinter import ttk

from translator_lens.capture import build_default_capture
from translator_lens.config import AppConfig, load_config, save_config
from translator_lens.geometry import Rect
from translator_lens.history import HistoryStore
from translator_lens.languages import (
    by_label,
    effective_tesseract_code,
    labels,
    missing_required_ocr_message,
    orientation,
    translator_code,
)
from translator_lens.ocr import (
    NullOcrEngine,
    OcrUnavailableError,
    build_default_ocr_engine,
    installed_tesseract_languages,
)
from translator_lens.pipeline import OverlayTranslationResult, TranslatorLensPipeline
from translator_lens.render import OverlayPatch
from translator_lens.translation import TranslationUnavailableError, build_default_translator

RESTORE_DELAY_MS = 180
TRANSPARENT_COLOR = "#ff00ff"
MIN_WINDOW_WIDTH = 680
MIN_WINDOW_HEIGHT = 360


class IntegratedLensArea:
    def __init__(self, parent: tk.Widget) -> None:
        self.positioning = True
        self.frame = ttk.Frame(parent, padding=(8, 0, 8, 8))
        self.frame.pack(fill=tk.BOTH, expand=True)
        self.canvas = tk.Canvas(self.frame, bg=TRANSPARENT_COLOR, highlightthickness=0, bd=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda _event: self.draw_positioning_frame())
        self.draw_positioning_frame()

    def rect(self) -> Rect:
        self.canvas.update_idletasks()
        x = self.canvas.winfo_rootx()
        y = self.canvas.winfo_rooty()
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        return Rect(x, y, x + width, y + height).require_non_empty()

    def set_positioning(self, enabled: bool) -> None:
        self.positioning = bool(enabled)
        self.canvas.delete("all")
        self.draw_positioning_frame()

    def clear_for_capture(self) -> None:
        self.canvas.delete("all")
        self.canvas.update_idletasks()

    def show_patches(self, patches: tuple[OverlayPatch, ...]) -> None:
        self.canvas.delete("all")
        for patch in patches:
            self._draw_patch(patch)
        self.draw_positioning_frame()

    def show_positioning(self) -> None:
        self.positioning = True
        self.canvas.delete("all")
        self.draw_positioning_frame()

    def draw_positioning_frame(self) -> None:
        self.canvas.delete("frame")
        if not self.positioning:
            return
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        self.canvas.create_rectangle(2, 2, width - 3, height - 3, outline="#020617", width=8, tags="frame")
        self.canvas.create_rectangle(7, 7, width - 8, height - 8, outline="#38bdf8", width=4, tags="frame")
        self.canvas.create_text(
            20,
            18,
            text="CAPTURE AREA - resize the app window, then press Translate",
            fill="#ffffff",
            anchor="w",
            font=("Segoe UI Semibold", 11),
            tags="frame",
        )
        self.canvas.create_rectangle(12, 10, min(width - 12, 430), 34, fill="#1d4ed8", outline="#eff6ff", width=2, tags="frame")
        handle_size = 24
        handles = (
            (6, 6),
            (width - handle_size - 6, 6),
            (6, height - handle_size - 6),
            (width - handle_size - 6, height - handle_size - 6),
            ((width - handle_size) // 2, 6),
            ((width - handle_size) // 2, height - handle_size - 6),
            (6, (height - handle_size) // 2),
            (width - handle_size - 6, (height - handle_size) // 2),
        )
        for x, y in handles:
            self.canvas.create_rectangle(
                x,
                y,
                x + handle_size,
                y + handle_size,
                fill="#f8fafc",
                outline="#1d4ed8",
                width=3,
                tags="frame",
            )

    def _draw_patch(self, patch: OverlayPatch) -> None:
        rect = patch.rect
        self._draw_round_rect(rect, radius=8, fill="#fffdf7")
        self.canvas.create_text(
            rect.left + (rect.width // 2),
            rect.top + (rect.height // 2),
            text="\n".join(patch.lines),
            fill="#161616",
            font=("Segoe UI Semibold", patch.font_size),
            justify="center",
            width=max(1, rect.width - 8),
        )

    def _draw_round_rect(self, rect: Rect, radius: int, fill: str) -> None:
        radius = max(0, min(radius, rect.width // 2, rect.height // 2))
        if radius <= 0:
            self.canvas.create_rectangle(rect.left, rect.top, rect.right, rect.bottom, fill=fill, outline=fill)
            return
        self.canvas.create_rectangle(rect.left + radius, rect.top, rect.right - radius, rect.bottom, fill=fill, outline=fill)
        self.canvas.create_rectangle(rect.left, rect.top + radius, rect.right, rect.bottom - radius, fill=fill, outline=fill)
        self.canvas.create_oval(rect.left, rect.top, rect.left + radius * 2, rect.top + radius * 2, fill=fill, outline=fill)
        self.canvas.create_oval(rect.right - radius * 2, rect.top, rect.right, rect.top + radius * 2, fill=fill, outline=fill)
        self.canvas.create_oval(rect.left, rect.bottom - radius * 2, rect.left + radius * 2, rect.bottom, fill=fill, outline=fill)
        self.canvas.create_oval(rect.right - radius * 2, rect.bottom - radius * 2, rect.right, rect.bottom, fill=fill, outline=fill)


class TranslatorLensApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.config = load_config()
        self.ocr_engine = build_default_ocr_engine()
        self.translator = build_default_translator()
        self.pipeline = TranslatorLensPipeline(
            capture=build_default_capture(),
            ocr=self.ocr_engine,
            translator=self.translator,
            history=HistoryStore(limit=self.config.history_limit),
        )
        self.source_var = tk.StringVar(value=by_label(self.config.source_lang, allow_auto=True).label)
        self.target_var = tk.StringVar(value=by_label(self.config.target_lang, allow_auto=False).label)
        self.positioning_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="Ready")
        self._busy = False
        self._result_queue: Queue[tuple[str, object]] = Queue()
        self._capture_thread: threading.Thread | None = None
        self._last_result: OverlayTranslationResult | None = None
        self.lens: IntegratedLensArea
        self._build()
        self._update_dependency_status()

    def _build(self) -> None:
        self.root.title("Translator Lens")
        self.root.geometry("860x560+140+120")
        self.root.minsize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        self.root.attributes("-topmost", bool(self.config.always_on_top))
        try:
            self.root.attributes("-transparentcolor", TRANSPARENT_COLOR)
        except tk.TclError:
            pass

        controls = ttk.Frame(self.root, padding=10)
        controls.pack(side=tk.TOP, fill=tk.X)
        controls.columnconfigure(8, weight=1)

        ttk.Label(controls, text="From").grid(row=0, column=0, sticky="w")
        self.source_combo = ttk.Combobox(
            controls,
            textvariable=self.source_var,
            values=labels(include_auto=True),
            state="readonly",
            width=24,
        )
        self.source_combo.grid(row=0, column=1, padx=(4, 12), sticky="w")
        self.source_combo.bind("<<ComboboxSelected>>", self._selection_changed)

        ttk.Label(controls, text="To").grid(row=0, column=2, sticky="w")
        self.target_combo = ttk.Combobox(
            controls,
            textvariable=self.target_var,
            values=labels(include_auto=False),
            state="readonly",
            width=18,
        )
        self.target_combo.grid(row=0, column=3, padx=(4, 12), sticky="w")
        self.target_combo.bind("<<ComboboxSelected>>", self._selection_changed)

        ttk.Button(controls, text="Translate", command=self.translate_now).grid(row=0, column=4, padx=(0, 8))
        ttk.Button(controls, text="Clear", command=self.clear_overlay).grid(row=0, column=5, padx=(0, 8))
        ttk.Button(controls, text="Install Model", command=self.install_model).grid(row=0, column=6, padx=(0, 8))
        ttk.Checkbutton(
            controls,
            text="Show Border",
            variable=self.positioning_var,
            command=self._toggle_positioning,
        ).grid(row=0, column=7, padx=(0, 8))

        ttk.Label(controls, textvariable=self.status_var).grid(row=1, column=0, columnspan=9, sticky="we", pady=(10, 0))
        self.lens = IntegratedLensArea(self.root)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _selection_changed(self, _event: tk.Event) -> None:
        self._update_dependency_status()

    def _toggle_positioning(self) -> None:
        self.lens.set_positioning(self.positioning_var.get())

    def _update_dependency_status(self) -> bool:
        if isinstance(self.ocr_engine, NullOcrEngine):
            self.status_var.set("OCR not ready: run `uv sync` for RapidOCR or install Tesseract OCR.")
            return False
        ocr_warning = self._ocr_warning()
        if ocr_warning and not self._has_rapid_ocr():
            self.status_var.set(ocr_warning)
            return False
        if not self.translator.can_translate(
            translator_code(self.source_var.get(), allow_auto=True),
            translator_code(self.target_var.get(), allow_auto=False),
        ):
            self.status_var.set("Translation unavailable: check network access or click Install Model for offline Argos.")
            return False
        mode = "RapidOCR" if self._has_rapid_ocr() else "Tesseract OCR"
        self.status_var.set(f"Ready with {mode}. Resize the capture area over text, then press Translate.")
        return True

    def _ocr_warning(self) -> str:
        return missing_required_ocr_message(self.source_var.get(), installed_tesseract_languages())

    def _ocr_lang_for_capture(self) -> str:
        if self._has_rapid_ocr() and translator_code(self.source_var.get(), allow_auto=True) == "auto":
            return "auto"
        return effective_tesseract_code(self.source_var.get(), installed_tesseract_languages())

    def _has_rapid_ocr(self) -> bool:
        engines = getattr(self.ocr_engine, "engines", [self.ocr_engine])
        return any(engine.__class__.__name__ == "RapidOcrEngine" for engine in engines)

    def clear_overlay(self) -> None:
        self._last_result = None
        self.positioning_var.set(True)
        self.lens.show_positioning()
        self.status_var.set("Overlay cleared. Resize the app over text, then press Translate.")

    def translate_now(self) -> None:
        if self._busy or not self._update_dependency_status():
            return
        self._busy = True
        rect = self.lens.rect()
        self.positioning_var.set(False)
        self.lens.set_positioning(False)
        self.lens.clear_for_capture()
        self.status_var.set("Scanning selected area...")
        self.root.withdraw()
        self.root.after(RESTORE_DELAY_MS, lambda: self._start_capture_worker(rect))

    def _start_capture_worker(self, rect: Rect) -> None:
        source_lang = translator_code(self.source_var.get(), allow_auto=True)
        target_lang = translator_code(self.target_var.get(), allow_auto=False)
        ocr_lang = self._ocr_lang_for_capture()
        ocr_orientation = orientation(self.source_var.get())
        self._capture_thread = threading.Thread(
            target=self._capture_worker,
            args=(rect, source_lang, target_lang, ocr_lang, ocr_orientation),
            daemon=True,
        )
        self._capture_thread.start()
        self.root.after(80, self._poll_capture_result)

    def _capture_worker(
        self,
        rect: Rect,
        source_lang: str,
        target_lang: str,
        ocr_lang: str,
        ocr_orientation: str,
    ) -> None:
        try:
            result = self.pipeline.translate_overlay_region(
                rect,
                source_lang=source_lang,
                target_lang=target_lang,
                ocr_lang=ocr_lang,
                orientation=ocr_orientation,
            )
        except Exception as exc:
            self._result_queue.put(("error", exc))
        else:
            self._result_queue.put(("ok", result))

    def _poll_capture_result(self) -> None:
        try:
            kind, payload = self._result_queue.get_nowait()
        except Empty:
            self.root.after(80, self._poll_capture_result)
            return

        self.root.deiconify()
        self.root.attributes("-topmost", bool(self.config.always_on_top))
        if kind == "error" and isinstance(payload, OcrUnavailableError):
            self.lens.show_patches(())
            self.status_var.set(str(payload))
        elif kind == "error":
            self.lens.show_patches(())
            self.status_var.set(f"Capture/translation failed: {payload}")
        else:
            result = payload
            assert isinstance(result, OverlayTranslationResult)
            self._last_result = result
            self.lens.show_patches(result.overlay_patches)
            status = " ".join(result.status_messages)
            self.status_var.set(status)
        self._busy = False

    def install_model(self) -> None:
        try:
            self.status_var.set("Installing offline model. This may take a moment...")
            self.root.update_idletasks()
            self.translator.install_pair(
                translator_code(self.source_var.get(), allow_auto=True),
                translator_code(self.target_var.get(), allow_auto=False),
            )
        except TranslationUnavailableError as exc:
            self.status_var.set(str(exc))
        except Exception as exc:
            self.status_var.set(f"Model install failed: {exc}")
        else:
            self.status_var.set("Offline model installed for this language pair.")

    def close(self) -> None:
        save_config(
            AppConfig(
                source_lang=self.source_var.get(),
                target_lang=self.target_var.get(),
                always_on_top=self.config.always_on_top,
                overlay_opacity=self.config.overlay_opacity,
                history_limit=self.config.history_limit,
            )
        )
        self.root.destroy()


def run_app() -> None:
    root = tk.Tk()
    TranslatorLensApp(root)
    root.mainloop()
