"""Native Windows notification-area icon (Win32 Shell_NotifyIcon via ctypes).

pystray has to own the main thread on Windows and Tk already does, so the tray
lives on its own thread with a hidden message window instead.
"""

from __future__ import annotations

import ctypes
import logging
import threading
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger("miaoqu_ocr.tray")

WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_NULL = 0x0000
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_RBUTTONUP = 0x0205
WM_LBUTTONDBLCLK = 0x0203

NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010
NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2
NIIF_NOSOUND = 0x00000010
NIIF_RESPECT_QUIET_TIME = 0x00000080

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
MF_STRING = 0x00000000
MF_SEPARATOR = 0x00000800
TPM_RIGHTBUTTON = 0x0002
TPM_NONOTIFY = 0x0080
TPM_RETURNCMD = 0x0100

ID_CAPTURE = 1
ID_SETTINGS = 2
ID_ABOUT = 3
ID_QUIT = 4
ICON_ID = 1
TRAY_CLASS = "MiaoQuOcrTrayWindow"
IDI_APPLICATION = 32512

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(
    LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
    ]


_API_READY = False


def _setup_api() -> None:
    global _API_READY
    if _API_READY:
        return
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    shell32 = ctypes.windll.shell32

    user32.DefWindowProcW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.DefWindowProcW.restype = LRESULT
    user32.RegisterClassW.argtypes = [ctypes.c_void_p]
    user32.RegisterClassW.restype = wintypes.ATOM
    user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        ctypes.c_void_p,
    ]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    user32.LoadImageW.argtypes = [
        wintypes.HINSTANCE,
        wintypes.LPCWSTR,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
    user32.LoadIconW.restype = wintypes.HICON
    user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterWindowMessageW.restype = wintypes.UINT
    user32.CreatePopupMenu.argtypes = []
    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.AppendMenuW.argtypes = [
        wintypes.HMENU,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPCWSTR,
    ]
    user32.AppendMenuW.restype = wintypes.BOOL
    user32.TrackPopupMenu.argtypes = [
        wintypes.HMENU,
        wintypes.UINT,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        ctypes.c_void_p,
    ]
    user32.TrackPopupMenu.restype = wintypes.UINT
    user32.DestroyMenu.argtypes = [wintypes.HMENU]
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]

    shell32.Shell_NotifyIconW.argtypes = [
        wintypes.DWORD,
        ctypes.POINTER(NOTIFYICONDATAW),
    ]
    shell32.Shell_NotifyIconW.restype = wintypes.BOOL

    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE
    _API_READY = True


class TrayIcon:
    def __init__(
        self,
        hotkey: str,
        icon_path: Path,
        on_capture,
        on_settings,
        on_about,
        on_quit,
    ):
        _setup_api()
        self._hotkey = hotkey
        self._icon_path = Path(icon_path)
        self._on_capture = on_capture
        self._on_settings = on_settings
        self._on_about = on_about
        self._on_quit = on_quit
        self._thread: threading.Thread | None = None
        self._hwnd = None
        self._hicon = None
        self._nid: NOTIFYICONDATAW | None = None
        self._proc = WNDPROC(self._wnd_proc)  # keep the callback alive
        self._taskbar_created = ctypes.windll.user32.RegisterWindowMessageW(
            "TaskbarCreated"
        )
        self._ready = threading.Event()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ API
    @property
    def ready(self) -> bool:
        return self._ready.is_set()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True, name="tray")
        self._thread.start()
        self._ready.wait(3.0)

    def stop(self) -> None:
        if self._hwnd is not None:
            try:
                if self._nid is not None:
                    ctypes.windll.shell32.Shell_NotifyIconW(
                        NIM_DELETE, ctypes.byref(self._nid)
                    )
                ctypes.windll.user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(2.0)
        self._thread = None
        self._ready.clear()

    def set_hotkey(self, hotkey: str) -> None:
        self._hotkey = hotkey
        self._modify_icon()

    def notify(self, title: str, message: str) -> None:
        if not self._ready.is_set() or self._nid is None:
            return
        with self._lock:
            nid = NOTIFYICONDATAW.from_buffer_copy(self._nid)
            nid.uFlags = NIF_INFO
            nid.szInfo = str(message)[:255]
            nid.szInfoTitle = str(title)[:63]
            nid.dwInfoFlags = NIIF_NOSOUND | NIIF_RESPECT_QUIET_TIME
            nid.uTimeoutOrVersion = 6000
            try:
                ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
            except Exception:
                log.exception("notify failed")

    # -------------------------------------------------------------- internal
    def _run(self) -> None:
        user32 = ctypes.windll.user32
        instance = ctypes.windll.kernel32.GetModuleHandleW(None)

        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = instance
        wc.lpszClassName = TRAY_CLASS
        if not user32.RegisterClassW(ctypes.byref(wc)):
            log.error("RegisterClassW failed: %s", ctypes.get_last_error())
            return
        self._hwnd = user32.CreateWindowExW(
            0, TRAY_CLASS, "MiaoQuOcrTray", 0, 0, 0, 0, 0, None, None, instance, None
        )
        if not self._hwnd:
            log.error("CreateWindowExW failed: %s", ctypes.get_last_error())
            user32.UnregisterClassW(TRAY_CLASS, instance)
            return

        self._load_icon()
        self._add_icon()
        try:
            message = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(message))
                user32.DispatchMessageW(ctypes.byref(message))
        finally:
            self._ready.clear()
            user32.UnregisterClassW(TRAY_CLASS, instance)
            self._hwnd = None

    def _load_icon(self) -> None:
        user32 = ctypes.windll.user32
        handle = None
        if self._icon_path.exists():
            handle = user32.LoadImageW(
                None, str(self._icon_path), IMAGE_ICON, 32, 32, LR_LOADFROMFILE
            )
        if not handle:
            handle = user32.LoadIconW(
                None, ctypes.cast(ctypes.c_void_p(IDI_APPLICATION), wintypes.LPCWSTR)
            )
        self._hicon = handle

    def _make_nid(self) -> NOTIFYICONDATAW:
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = ICON_ID
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self._hicon
        nid.szTip = f"秒取 OCR · {self._hotkey} 截图"
        return nid

    def _add_icon(self) -> None:
        nid = self._make_nid()
        if ctypes.windll.shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            self._nid = nid
            self._ready.set()
        else:
            log.error("Shell_NotifyIconW(NIM_ADD) failed: %s", ctypes.get_last_error())
            self._nid = None

    def _modify_icon(self) -> None:
        if not self._ready.is_set() or self._nid is None:
            return
        with self._lock:
            nid = self._make_nid()
            try:
                ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
                self._nid = nid
            except Exception:
                log.exception("tray tooltip update failed")

    def _show_menu(self) -> None:
        user32 = ctypes.windll.user32
        cursor = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(cursor))
        menu = user32.CreatePopupMenu()
        user32.AppendMenuW(menu, MF_STRING, ID_CAPTURE, f"开始截图（{self._hotkey}）")
        user32.AppendMenuW(menu, MF_STRING, ID_SETTINGS, "设置…")
        user32.AppendMenuW(menu, MF_STRING, ID_ABOUT, "关于")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, ID_QUIT, "退出")
        user32.SetForegroundWindow(self._hwnd)
        command = user32.TrackPopupMenu(
            menu,
            TPM_RETURNCMD | TPM_RIGHTBUTTON | TPM_NONOTIFY,
            cursor.x,
            cursor.y,
            0,
            self._hwnd,
            None,
        )
        user32.PostMessageW(self._hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)
        if command == ID_CAPTURE:
            self._on_capture()
        elif command == ID_SETTINGS:
            self._on_settings()
        elif command == ID_ABOUT:
            self._on_about()
        elif command == ID_QUIT:
            self._on_quit()

    def _wnd_proc(self, hwnd, message, wparam, lparam):
        user32 = ctypes.windll.user32
        if message == WM_TRAY:
            event = int(lparam) & 0xFFFF
            if event == WM_LBUTTONDBLCLK:
                self._on_capture()
            elif event == WM_RBUTTONUP:
                self._show_menu()
            return 0
        if self._taskbar_created and message == self._taskbar_created:
            self._add_icon()
            return 0
        if message == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, message, wparam, lparam)
