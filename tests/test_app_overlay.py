import tkinter as tk

from translator_lens.app import IntegratedLensArea
from translator_lens.geometry import Rect
from translator_lens.render import OverlayPatch


def test_integrated_lens_area_has_visible_frame_and_capture_rect() -> None:
    root = tk.Tk()
    root.geometry("320x240+30+40")
    lens = IntegratedLensArea(root)
    patch = OverlayPatch(rect=Rect(10, 10, 100, 50), text="Hello", font_size=16, lines=("Hello",))
    try:
        root.update_idletasks()

        rect = lens.rect()

        assert rect.width > 0
        assert rect.height > 0
        assert lens.canvas.cget("bg") == "#ff00ff"
        assert len(lens.canvas.find_withtag("frame")) >= 8

        lens.clear_for_capture()
        assert lens.canvas.find_all() == ()

        lens.show_patches((patch,))
        assert lens.canvas.find_all()

        lens.set_positioning(False)
        assert lens.canvas.find_withtag("frame") == ()

        lens.show_positioning()
        assert lens.positioning is True
        assert len(lens.canvas.find_withtag("frame")) >= 8
    finally:
        root.destroy()
