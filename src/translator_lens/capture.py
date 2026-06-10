from __future__ import annotations

import ctypes
from typing import Protocol

from translator_lens.geometry import Rect


class ScreenCapture(Protocol):
    def capture(self, rect: Rect) -> object:
        """Capture a rectangle and return a PIL Image."""


class MssScreenCapture:
    def __init__(self) -> None:
        try:
            import mss  # type: ignore[import-not-found]
            from PIL import Image  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError("mss and pillow are required for screen capture") from exc
        self._mss = mss
        self._image = Image
        self._dpi_scale = self._get_dpi_scale()

    @staticmethod
    def _get_dpi_scale() -> float:
        """Get the Windows DPI scaling factor for accurate capture coordinates."""
        try:
            from ctypes import windll
            shcore = windll.shcore
            # GetProcessDpiAwareness: 0 = Unaware, 1 = System, 2 = Per-monitor
            result = shcore.GetProcessDpiAwareness(0)
            if result == 0:
                # Unaware: no scaling needed
                return 1.0
            scale = ctypes.c_uint()
            shcore.GetDpiForMonitor(0, 0, ctypes.byref(scale))
            return scale.value / 96.0  # 96 DPI = 100%
        except Exception:
            return 1.0

    def capture(self, rect: Rect) -> object:
        rect.require_non_empty()
        # Apply DPI scaling: mss.grab expects physical pixel coordinates.
        # If the app window is at logical coordinates (e.g., 150% DPI),
        # we need to scale them up to physical pixels for accurate capture.
        scaled = Rect(
            left=round(rect.left * self._dpi_scale),
            top=round(rect.top * self._dpi_scale),
            right=round(rect.right * self._dpi_scale),
            bottom=round(rect.bottom * self._dpi_scale),
        )
        with self._mss.mss() as sct:
            shot = sct.grab(scaled.as_mss_monitor())
        return self._image.frombytes("RGB", shot.size, shot.rgb)


class PlaceholderCapture:
    """Fallback capture when mss/pillow are unavailable.

    Returns a PIL Image (black rectangle) to satisfy the ScreenCapture
    protocol.  The pipeline will detect zero text and report "No OCR
    text detected" rather than crashing on a dict return value.
    """

    def capture(self, rect: Rect) -> object:
        rect.require_non_empty()
        try:
            from PIL import Image  # type: ignore[import-not-found]
        except ImportError:
            # Pillow unavailable — return a minimal object with size attrs
            # so downstream code can at least inspect geometry.
            class _EmptyImage:
                width = rect.width
                height = rect.height
            return _EmptyImage()
        # Return a solid-black PIL Image so OCR gets something valid
        # but finds no text to extract.
        return Image.new("RGB", (rect.width, rect.height), color=(0, 0, 0))


def build_default_capture() -> ScreenCapture:
    try:
        return MssScreenCapture()
    except RuntimeError:
        return PlaceholderCapture()
