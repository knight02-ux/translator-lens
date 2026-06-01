from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Rect:
    """Screen rectangle represented with left/top/right/bottom coordinates."""

    left: int
    top: int
    right: int
    bottom: int

    @classmethod
    def from_points(cls, x1: int, y1: int, x2: int, y2: int) -> "Rect":
        left, right = sorted((int(x1), int(x2)))
        top, bottom = sorted((int(y1), int(y2)))
        return cls(left=left, top=top, right=right, bottom=bottom)

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def area(self) -> int:
        return self.width * self.height

    def is_empty(self) -> bool:
        return self.width <= 0 or self.height <= 0

    def require_non_empty(self) -> "Rect":
        if self.is_empty():
            raise ValueError("selection rectangle must have positive width and height")
        return self

    def clamp(self, max_width: int, max_height: int) -> "Rect":
        if max_width < 0 or max_height < 0:
            raise ValueError("maximum dimensions must be non-negative")
        return Rect(
            left=max(0, min(self.left, max_width)),
            top=max(0, min(self.top, max_height)),
            right=max(0, min(self.right, max_width)),
            bottom=max(0, min(self.bottom, max_height)),
        )

    def as_box(self) -> tuple[int, int, int, int]:
        return (self.left, self.top, self.right, self.bottom)

    def as_mss_monitor(self) -> dict[str, int]:
        self.require_non_empty()
        return {"left": self.left, "top": self.top, "width": self.width, "height": self.height}


def lens_capture_rect(root_x: int, root_y: int, width: int, height: int, controls_height: int) -> Rect:
    """Calculate the screen area under the movable lens, excluding controls."""
    top = int(root_y) + max(0, int(controls_height))
    return Rect(
        left=int(root_x),
        top=top,
        right=int(root_x) + max(0, int(width)),
        bottom=int(root_y) + max(0, int(height)),
    ).require_non_empty()
