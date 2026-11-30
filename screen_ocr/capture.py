"""Screen geometry helpers shared by the capture overlay."""

from __future__ import annotations

import ctypes

from PIL import Image, ImageGrab


def virtual_screen() -> tuple[int, int, int, int]:
    """(x, y, width, height) of the whole virtual desktop."""
    user32 = ctypes.windll.user32
    return (
        user32.GetSystemMetrics(76),  # SM_XVIRTUALSCREEN
        user32.GetSystemMetrics(77),  # SM_YVIRTUALSCREEN
        user32.GetSystemMetrics(78),  # SM_CXVIRTUALSCREEN
        user32.GetSystemMetrics(79),  # SM_CYVIRTUALSCREEN
    )


def grab_virtual() -> Image.Image:
    """Freeze the virtual desktop as an RGB image."""
    image = ImageGrab.grab(all_screens=True).convert("RGB")
    vx, vy, width, height = virtual_screen()
    if width > 0 and height > 0 and image.size != (width, height):
        image = image.resize((width, height), Image.LANCZOS)
    return image
