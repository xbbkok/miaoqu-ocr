"""Pure geometry for the full-screen screenshot selection frame.

All coordinates are canvas pixels (the virtual screen's top-left corner is
``(0, 0)``).  Keeping this module free of Tk makes the hit-testing and clamping
easy to test on its own.
"""

from __future__ import annotations

from dataclasses import dataclass

HANDLES = ("nw", "ne", "se", "sw", "n", "s", "e", "w")

_CURSORS = {
    "nw": "size_nwse",
    "se": "size_nwse",
    "ne": "size_nesw",
    "sw": "size_nesw",
    "n": "sb_v_double_arrow",
    "s": "sb_v_double_arrow",
    "e": "sb_h_double_arrow",
    "w": "sb_h_double_arrow",
}


@dataclass(frozen=True)
class SelectionRect:
    x0: int
    y0: int
    x1: int
    y1: int

    @classmethod
    def from_points(cls, first, second) -> "SelectionRect":
        x0, x1 = sorted((int(first[0]), int(second[0])))
        y0, y1 = sorted((int(first[1]), int(second[1])))
        return cls(x0, y0, x1, y1)

    @classmethod
    def from_box(cls, box) -> "SelectionRect":
        return cls(int(box[0]), int(box[1]), int(box[2]), int(box[3]))

    @property
    def width(self) -> int:
        return max(0, self.x1 - self.x0)

    @property
    def height(self) -> int:
        return max(0, self.y1 - self.y0)

    def box(self) -> tuple[int, int, int, int]:
        return self.x0, self.y0, self.x1, self.y1

    def contains(self, x: float, y: float, margin: int = 0) -> bool:
        return (
            self.x0 - margin <= x <= self.x1 + margin
            and self.y0 - margin <= y <= self.y1 + margin
        )

    def handle_points(self) -> dict[str, tuple[int, int]]:
        mid_x = (self.x0 + self.x1) // 2
        mid_y = (self.y0 + self.y1) // 2
        return {
            "nw": (self.x0, self.y0),
            "ne": (self.x1, self.y0),
            "se": (self.x1, self.y1),
            "sw": (self.x0, self.y1),
            "n": (mid_x, self.y0),
            "s": (mid_x, self.y1),
            "e": (self.x1, mid_y),
            "w": (self.x0, mid_y),
        }

    def handle_at(self, x: float, y: float, tolerance: int) -> str | None:
        best = None
        best_distance = float("inf")
        for name, (hx, hy) in self.handle_points().items():
            distance = max(abs(x - hx), abs(y - hy))
            if distance <= tolerance and distance < best_distance:
                best = name
                best_distance = distance
        return best

    def moved(self, dx: int, dy: int, screen_w: int, screen_h: int) -> "SelectionRect":
        width, height = self.width, self.height
        x0 = min(max(self.x0 + int(dx), 0), max(0, screen_w - width))
        y0 = min(max(self.y0 + int(dy), 0), max(0, screen_h - height))
        return SelectionRect(x0, y0, x0 + width, y0 + height)

    def resized(
        self,
        handle: str,
        dx: int,
        dy: int,
        screen_w: int,
        screen_h: int,
        min_size: int = 8,
    ) -> "SelectionRect":
        x0, y0, x1, y1 = self.box()
        if "w" in handle:
            x0 = min(max(x0 + int(dx), 0), x1 - min_size)
        if "e" in handle:
            x1 = max(min(x1 + int(dx), screen_w), x0 + min_size)
        if "n" in handle:
            y0 = min(max(y0 + int(dy), 0), y1 - min_size)
        if "s" in handle:
            y1 = max(min(y1 + int(dy), screen_h), y0 + min_size)
        return SelectionRect(x0, y0, x1, y1)

    def clamped(self, screen_w: int, screen_h: int) -> "SelectionRect":
        x0 = min(max(self.x0, 0), max(0, screen_w - 1))
        y0 = min(max(self.y0, 0), max(0, screen_h - 1))
        x1 = min(max(self.x1, x0 + 1), screen_w)
        y1 = min(max(self.y1, y0 + 1), screen_h)
        return SelectionRect(x0, y0, x1, y1)

    @staticmethod
    def cursor_for_handle(handle: str | None) -> str:
        if handle is None:
            return "fleur"
        return _CURSORS.get(handle, "fleur")
