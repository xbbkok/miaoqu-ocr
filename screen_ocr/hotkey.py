"""Global hotkey (RegisterHotKey) on a dedicated message-loop thread."""

from __future__ import annotations

import ctypes
import re
import threading
from ctypes import wintypes

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

MODIFIERS = {
    "CTRL": MOD_CONTROL,
    "CONTROL": MOD_CONTROL,
    "ALT": MOD_ALT,
    "SHIFT": MOD_SHIFT,
    "WIN": MOD_WIN,
    "WINDOWS": MOD_WIN,
}

SPECIAL_KEYS = {
    "PRINTSCREEN": 0x2C,
    "PRTSC": 0x2C,
    "INSERT": 0x2D,
    "INS": 0x2D,
    "DELETE": 0x2E,
    "DEL": 0x2E,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    "SPACE": 0x20,
    "TAB": 0x09,
    "ENTER": 0x0D,
    "BACKSPACE": 0x08,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "UP": 0x26,
    "DOWN": 0x28,
    "LEFT": 0x25,
    "RIGHT": 0x27,
}

_TK_SPECIAL = {
    "space": "Space",
    "Print": "PrintScreen",
    "Insert": "Insert",
    "Delete": "Delete",
    "Home": "Home",
    "End": "End",
    "Prior": "PageUp",
    "Next": "PageDown",
    "Tab": "Tab",
    "Return": "Enter",
    "BackSpace": "Backspace",
}


class HotkeyError(Exception):
    pass


def parse_hotkey(spec: str) -> tuple[int, int]:
    """'Ctrl+Alt+Q' -> (modifier flags, virtual-key code)."""
    parts = [p.strip().upper() for p in spec.split("+") if p.strip()]
    if not parts:
        raise ValueError("快捷键不能为空")
    key = parts[-1]
    mods = 0
    for part in parts[:-1]:
        if part not in MODIFIERS:
            raise ValueError(f"未知修饰键：{part}")
        mods |= MODIFIERS[part]
    if re.fullmatch(r"F([1-9]|1[0-9]|2[0-4])", key):
        vk = 0x6F + int(key[1:])
    elif len(key) == 1 and (key.isalpha() or key.isdigit()):
        vk = ord(key)
    elif key in SPECIAL_KEYS:
        vk = SPECIAL_KEYS[key]
    else:
        raise ValueError(f"不支持的按键：{key}")
    if not mods and not key.startswith("F"):
        raise ValueError("单键快捷键仅支持 F1-F24，其他按键请搭配 Ctrl / Alt / Shift")
    return mods, vk


def hotkey_from_event(event) -> str | None:
    """Tk KeyPress event -> hotkey string; '' means the recording was cancelled,
    None means the key cannot be used alone."""
    if event.keysym == "Escape":
        return ""
    parts = []
    if event.state & 0x4:
        parts.append("Ctrl")
    if event.state & 0x20000:
        parts.append("Alt")
    if event.state & 0x1:
        parts.append("Shift")
    sym = event.keysym
    if re.fullmatch(r"F([1-9]|1[0-9]|2[0-4])", sym):
        key = sym
    elif len(sym) == 1 and sym.isalnum():
        key = sym.upper()
    else:
        key = _TK_SPECIAL.get(sym)
    if not key:
        return None
    if not parts and not key.startswith("F"):
        return None
    return "+".join(parts + [key])


class GlobalHotkey:
    """RegisterHotKey lives on its own thread; the callback runs there, so it must
    only feed a thread-safe queue."""

    ID = 0x4F43

    def __init__(self, callback):
        self._callback = callback
        self._thread: threading.Thread | None = None
        self._tid = 0
        self._ready = threading.Event()
        self._error: str | None = None

    def start(self, spec: str) -> None:
        mods, vk = parse_hotkey(spec)
        self.stop()
        self._ready.clear()
        self._error = None
        self._thread = threading.Thread(
            target=self._run, args=(mods, vk), daemon=True, name="hotkey"
        )
        self._thread.start()
        if not self._ready.wait(3.0):
            raise HotkeyError("快捷键注册超时")
        if self._error:
            raise HotkeyError(self._error)

    def _run(self, mods: int, vk: int) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._tid = kernel32.GetCurrentThreadId()
        message = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)  # create the queue
        if not user32.RegisterHotKey(None, self.ID, mods | MOD_NOREPEAT, vk):
            self._error = "快捷键已被其他程序占用，请在设置中更换"
            self._ready.set()
            return
        self._ready.set()
        try:
            while True:
                result = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
                if result <= 0:
                    break
                if message.message == WM_HOTKEY and message.wParam == self.ID:
                    try:
                        self._callback()
                    except Exception:
                        pass
        finally:
            user32.UnregisterHotKey(None, self.ID)

    def stop(self) -> None:
        thread = self._thread
        if thread and thread.is_alive() and self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            thread.join(1.5)
        self._thread = None
        self._tid = 0
