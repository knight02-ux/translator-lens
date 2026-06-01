from __future__ import annotations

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

    def capture(self, rect: Rect) -> object:
        rect.require_non_empty()
        with self._mss.mss() as sct:
            shot = sct.grab(rect.as_mss_monitor())
        return self._image.frombytes("RGB", shot.size, shot.rgb)


class PlaceholderCapture:
    def capture(self, rect: Rect) -> object:
        rect.require_non_empty()
        return {"bbox": rect.as_box()}


def build_default_capture() -> ScreenCapture:
    try:
        return MssScreenCapture()
    except RuntimeError:
        return PlaceholderCapture()
