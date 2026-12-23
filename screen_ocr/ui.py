"""Small UI helpers: DPI awareness, fonts, colors, clipboard and window placement."""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path

import tkinter as tk
from tkinter import font as tkfont

APP_NAME = "秒取 OCR"
VERSION = "1.2.10"

ACCENT = "#2563eb"
ACCENT_HOVER = "#1d4ed8"
ACCENT_SOFT = "#e8f0ff"
BG = "#ffffff"
PANEL = "#f6f7f9"
TEXT = "#1f2329"
MUTED = "#707883"
BORDER = "#e2e6ec"
DANGER = "#d93025"

SCALE = 1.0
FAMILY = "Microsoft YaHei UI"
MONO_FAMILY = "Consolas"

GA_ROOT = 2
SWP_NOSIZE = 0x0001
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
HWND_TOPMOST = ctypes.c_void_p(-1)
HWND_TOP = ctypes.c_void_p(0)


class _RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", _RECT),
        ("rcWork", _RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def enable_dpi_awareness() -> None:
    """Physical pixels everywhere: screenshots, mouse events and Tk geometry."""
    user32 = ctypes.windll.user32
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def _system_dpi() -> int:
    try:
        return int(ctypes.windll.user32.GetDpiForSystem())
    except Exception:
        pass
    try:
        user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        dc = user32.GetDC(0)
        try:
            return int(gdi32.GetDeviceCaps(dc, 88))  # LOGPIXELSX
        finally:
            user32.ReleaseDC(0, dc)
    except Exception:
        return 96


def init_ui() -> None:
    global SCALE, FAMILY, MONO_FAMILY
    SCALE = min(2.5, max(1.0, _system_dpi() / 96.0))
    try:
        families = set(tkfont.families())
    except Exception:
        families = set()
    for name in ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", "Tahoma"):
        if name in families:
            FAMILY = name
            break
    for name in ("Cascadia Mono", "Consolas", "Courier New"):
        if name in families:
            MONO_FAMILY = name
            break
    else:
        MONO_FAMILY = FAMILY


def S(value: float) -> int:
    """Logical pixels -> physical pixels for the current DPI."""
    return max(1, int(round(value * SCALE)))


def font(size: float = 14, weight: str = "normal") -> tuple:
    # Negative sizes are pixels, so Tk does not apply its own DPI scaling twice.
    return (FAMILY, -max(9, S(size)), weight)


def mono_font(size: float = 14, weight: str = "normal") -> tuple:
    """Fixed-width font for table results, so columns line up."""
    return (MONO_FAMILY, -max(9, S(size)), weight)


def button(parent, text: str, command, kind: str = "secondary") -> tk.Button:
    bg, fg, active, hover_fg = {
        "primary": (ACCENT, "#ffffff", ACCENT_HOVER, "#ffffff"),
        "secondary": ("#eef1f6", TEXT, "#e2e7ef", TEXT),
        "ghost": (BG, MUTED, "#f1f3f6", TEXT),
    }[kind]
    return tk.Button(
        parent,
        text=text,
        command=command,
        font=font(13),
        bg=bg,
        fg=fg,
        activebackground=active,
        activeforeground=hover_fg,
        relief="flat",
        bd=0,
        padx=S(15),
        pady=S(6),
        cursor="hand2",
        highlightthickness=0,
        takefocus=0,
    )


def round_rect_points(x0, y0, x1, y1, r) -> list:
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    return [
        x0 + r, y0,
        x1 - r, y0,
        x1, y0,
        x1, y0 + r,
        x1, y1 - r,
        x1, y1,
        x1 - r, y1,
        x0 + r, y1,
        x0, y1,
        x0, y1 - r,
        x0, y0 + r,
        x0, y0,
    ]


def round_rect(canvas: tk.Canvas, x0, y0, x1, y1, r, **kwargs):
    return canvas.create_polygon(
        round_rect_points(x0, y0, x1, y1, r),
        smooth=True,
        splinesteps=16,
        **kwargs,
    )


def asset_path(name: str) -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base / "assets" / name
    return Path(__file__).resolve().parent / "assets" / name


def set_window_icon(window: tk.Misc) -> None:
    try:
        png = asset_path("app.png")
        if png.exists():
            image = tk.PhotoImage(file=str(png))
            window.iconphoto(True, image)
            window._app_icon = image  # type: ignore[attr-defined]
    except Exception:
        pass


def _hwnd(window: tk.Misc) -> int:
    user32 = ctypes.windll.user32
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    handle = user32.GetAncestor(wintypes.HWND(window.winfo_id()), GA_ROOT)
    return int(handle or window.winfo_id())


def set_window_rect(
    window: tk.Misc,
    x: int,
    y: int,
    width: int,
    height: int,
    topmost: bool = False,
    activate: bool = True,
    show: bool = False,
) -> None:
    """Place a window in physical pixels (Tk geometry cannot express negative x)."""
    window.update_idletasks()
    user32 = ctypes.windll.user32
    user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    flags = 0
    if not activate:
        flags |= SWP_NOACTIVATE
    if show:
        flags |= SWP_SHOWWINDOW
    z = HWND_TOPMOST if topmost else HWND_TOP
    user32.SetWindowPos(_hwnd(window), z, int(x), int(y), int(width), int(height), flags)


def work_area(bbox: tuple) -> tuple[int, int, int, int]:
    user32 = ctypes.windll.user32
    cx = int((bbox[0] + bbox[2]) // 2)
    cy = int((bbox[1] + bbox[3]) // 2)
    try:
        user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        user32.MonitorFromPoint.restype = wintypes.HMONITOR
        monitor = user32.MonitorFromPoint(wintypes.POINT(cx, cy), 2)
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
        if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            r = info.rcWork
            return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    return (
        user32.GetSystemMetrics(76),
        user32.GetSystemMetrics(77),
        user32.GetSystemMetrics(76) + user32.GetSystemMetrics(78),
        user32.GetSystemMetrics(77) + user32.GetSystemMetrics(79),
    )


def place_near(window: tk.Misc, bbox: tuple, width: int, height: int) -> None:
    left, top, right, bottom = work_area(bbox)
    gap = S(12)
    x = bbox[2] + gap
    y = bbox[1]
    if x + width > right - gap:
        x = max(left + gap, right - width - gap)
    if y + height > bottom - gap:
        y = max(top + gap, bottom - height - gap)
    if y < top + gap:
        y = top + gap
    window.geometry(f"{width}x{height}")
    window.update_idletasks()
    set_window_rect(window, x, y, width, height)


def center_window(window: tk.Misc, width: int, height: int) -> None:
    left, top, right, bottom = work_area((0, 0, 0, 0))
    x = left + (right - left - width) // 2
    y = top + (bottom - top - height) // 2
    window.geometry(f"{width}x{height}")
    window.update_idletasks()
    set_window_rect(window, x, y, width, height)


def _clipboard_write(format_id: int, data: bytes) -> bool:
    """Win32 clipboard write, so the data survives the app closing."""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.CloseClipboard.argtypes = []
    user32.EmptyClipboard.argtypes = []

    opened = False
    for _ in range(12):
        if user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.03)
    if not opened:
        return False
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        if not handle:
            return False
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            kernel32.GlobalFree(handle)
            return False
        ctypes.memmove(pointer, data, len(data))
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(format_id, handle):
            kernel32.GlobalFree(handle)
            return False
        return True
    finally:
        user32.CloseClipboard()


def set_clipboard_text(text: str) -> bool:
    return _clipboard_write(13, text.encode("utf-16-le") + b"\x00\x00")


def set_clipboard_image(image) -> bool:
    """Copy a PIL image as CF_DIB (pastes into Paint, Word, WeChat, ...)."""
    try:
        import struct

        import numpy as np

        rgb = image.convert("RGB")
        width, height = rgb.size
        if width <= 0 or height <= 0:
            return False
        bgr = np.ascontiguousarray(np.asarray(rgb, dtype=np.uint8)[:, :, ::-1])
        row_size = ((width * 3 + 3) // 4) * 4
        padded = np.zeros((height, row_size), dtype=np.uint8)
        padded[:, : width * 3] = bgr.reshape(height, width * 3)
        pixels = padded[::-1].tobytes()  # DIB rows are bottom-up
        header = struct.pack(
            "<IiiHHIIiiII",
            40,  # biSize
            width,
            height,
            1,  # biPlanes
            24,  # biBitCount
            0,  # BI_RGB
            len(pixels),
            0,
            0,
            0,
            0,
        )
        return _clipboard_write(8, header + pixels)  # CF_DIB
    except Exception:
        return False
