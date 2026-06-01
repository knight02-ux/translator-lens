import pytest

from translator_lens.geometry import Rect, lens_capture_rect


def test_rect_from_points_normalizes_drag_direction() -> None:
    rect = Rect.from_points(20, 30, 5, 10)

    assert rect == Rect(left=5, top=10, right=20, bottom=30)
    assert rect.width == 15
    assert rect.height == 20
    assert rect.area == 300


def test_rect_rejects_empty_selection() -> None:
    with pytest.raises(ValueError, match="positive width and height"):
        Rect.from_points(10, 10, 10, 20).require_non_empty()


def test_rect_clamps_to_screen_bounds() -> None:
    rect = Rect(left=-5, top=3, right=120, bottom=80)

    assert rect.clamp(100, 50) == Rect(left=0, top=3, right=100, bottom=50)


def test_rect_converts_to_mss_monitor_shape() -> None:
    assert Rect(10, 20, 40, 60).as_mss_monitor() == {"left": 10, "top": 20, "width": 30, "height": 40}


def test_lens_capture_rect_excludes_control_bar() -> None:
    assert lens_capture_rect(root_x=100, root_y=200, width=500, height=300, controls_height=44) == Rect(
        left=100,
        top=244,
        right=600,
        bottom=500,
    )
