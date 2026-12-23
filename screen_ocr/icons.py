"""Small vector icons drawn at runtime with Pillow.

Keeping the icons in code avoids shipping a second asset folder and lets them
stay crisp at any DPI: each icon is drawn on a 4x grid and downsampled.
"""

from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageDraw, ImageTk

_UNIT = 24  # drawing grid
_SUPERSAMPLE = 4

_GREEN = "#07c160"


@lru_cache(maxsize=256)
def icon_photo(name: str, size: int, color: str = "#ffffff") -> ImageTk.PhotoImage:
    """Return a cached Tk photo for ``name`` at ``size`` physical pixels."""
    canvas_size = max(8, int(size))
    image = Image.new(
        "RGBA",
        (canvas_size * _SUPERSAMPLE, canvas_size * _SUPERSAMPLE),
        (0, 0, 0, 0),
    )
    draw = ImageDraw.Draw(image)
    factor = canvas_size * _SUPERSAMPLE / _UNIT
    width = max(2, int(round(2.0 * factor)))

    def p(x: float, y: float) -> tuple[float, float]:
        return x * factor, y * factor

    def line(points, fill=None, w=None):
        draw.line(
            [p(x, y) for x, y in points],
            fill=fill or color,
            width=w or width,
            joint="curve",
        )

    if name == "rect":
        draw.rounded_rectangle(
            (*p(4, 5), *p(20, 19)),
            radius=2 * factor,
            outline=color,
            width=width,
        )
    elif name == "line":
        line([(3, 12), (21, 12)])
    elif name == "arrow":
        line([(4, 19), (19, 5)])
        line([(10, 5), (19, 5), (19, 13)])
    elif name == "pen":
        line([(5, 19), (16, 8)], w=max(2, int(3.2 * factor)))
        draw.polygon(
            [p(4, 20), p(8, 19), p(5, 16)],
            fill=color,
        )
        line([(14, 6), (18, 10)], w=max(2, int(3.2 * factor)))
    elif name == "edit":
        line([(5, 18), (15, 8)], w=max(2, int(2.8 * factor)))
        draw.polygon([p(4, 20), p(8, 19), p(5, 16)], fill=color)
        line([(13, 6), (17, 10)], w=max(2, int(2.8 * factor)))
        line([(5, 21), (19, 21)], w=max(1, width // 2))
    elif name in ("reopen", "restore"):
        draw.arc(
            (*p(5, 5), *p(19, 19)),
            start=35,
            end=315,
            fill=color,
            width=width,
        )
        draw.polygon([p(12, 3), p(19, 5), p(14, 10)], fill=color)
    elif name in ("camera", "newshot"):
        draw.rounded_rectangle(
            (*p(3, 7), *p(21, 19)),
            radius=2 * factor,
            outline=color,
            width=width,
        )
        draw.rounded_rectangle(
            (*p(8, 4), *p(16, 7)),
            radius=max(1, factor),
            fill=color,
        )
        draw.ellipse(
            (*p(9, 10), *p(15, 16)),
            outline=color,
            width=max(1, width // 2),
        )
    elif name == "mosaic":
        cell = 5
        for row in range(3):
            for col in range(3):
                x = 4 + col * cell
                y = 4 + row * cell
                if (row + col) % 2 == 0:
                    draw.rectangle(
                        (*p(x, y), *p(x + cell - 1, y + cell - 1)),
                        fill=color,
                    )
                else:
                    draw.rectangle(
                        (*p(x, y), *p(x + cell - 1, y + cell - 1)),
                        outline=color,
                        width=max(1, width // 2),
                    )
    elif name == "mosaic_rect":
        draw.rounded_rectangle(
            (*p(3, 5), *p(21, 19)),
            radius=2 * factor,
            outline=color,
            width=width,
        )
        cell = 4
        for row in range(2):
            for col in range(3):
                x = 7 + col * cell
                y = 9 + row * cell
                if (row + col) % 2 == 0:
                    draw.rectangle(
                        (*p(x, y), *p(x + cell - 1, y + cell - 1)),
                        fill=color,
                    )
                else:
                    draw.rectangle(
                        (*p(x, y), *p(x + cell - 1, y + cell - 1)),
                        outline=color,
                        width=max(1, width // 2),
                    )
    elif name == "text":
        line([(5, 5), (19, 5)], w=max(2, int(2.6 * factor)))
        line([(12, 5), (12, 20)], w=max(2, int(2.6 * factor)))
        line([(8, 20), (16, 20)], w=max(1, width // 2))
    elif name in ("undo", "redo"):
        def mirrored(points):
            if name == "redo":
                return [(24 - x, y) for x, y in points]
            return points

        line(mirrored([(5, 9), (13, 9), (17, 12), (17, 16), (14, 19), (10, 19)]))
        line(mirrored([(9, 5), (5, 9), (9, 13)]))
    elif name == "save":
        line([(5, 14), (5, 20), (19, 20), (19, 14)])
        line([(12, 4), (12, 14)])
        line([(8, 10), (12, 14), (16, 10)])
    elif name == "pin":
        draw.ellipse((*p(9, 4), *p(15, 10)), outline=color, width=width)
        draw.polygon([p(10, 10), p(14, 10), p(13, 15), p(11, 15)], fill=color)
        line([(9, 10), (15, 10)])
        line([(12, 15), (12, 20)], w=max(1, width // 2))
    elif name == "scroll":
        draw.rounded_rectangle(
            (*p(5, 4), *p(19, 20)),
            radius=2 * factor,
            outline=color,
            width=width,
        )
        line([(12, 7), (12, 15)])
        line([(9, 12), (12, 15), (15, 12)])
    elif name == "redact":
        draw.rounded_rectangle(
            (*p(4, 5), *p(20, 19)),
            radius=2 * factor,
            outline=color,
            width=width,
        )
        line([(7, 17), (17, 7)])
        line([(7, 7), (11, 11)], w=max(1, width // 2))
        line([(13, 13), (17, 17)], w=max(1, width // 2))
    elif name == "ocr":
        draw.rounded_rectangle(
            (*p(5, 4), *p(19, 20)),
            radius=2 * factor,
            outline=color,
            width=width,
        )
        line([(8, 9), (16, 9)], w=max(1, width // 2))
        line([(12, 9), (12, 16)], w=max(1, width // 2))
        line([(8, 16), (16, 16)], w=max(1, width // 2))
    elif name == "check":
        draw.ellipse((*p(3, 3), *p(21, 21)), fill=color)
        line([(7, 12), (11, 16), (18, 8)], fill="#ffffff", w=max(2, int(2.6 * factor)))
    elif name == "close":
        line([(6, 6), (18, 18)])
        line([(18, 6), (6, 18)])
    else:
        draw.ellipse((*p(8, 8), *p(16, 16)), fill=color)

    image = image.resize((canvas_size, canvas_size), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(image)


def confirm_color() -> str:
    return _GREEN
