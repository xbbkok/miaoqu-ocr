"""One running instance; a second launch asks the first one to start a capture."""

from __future__ import annotations

import ctypes
import socket
import threading
import time
from ctypes import wintypes

MUTEX_NAME = "Local\\MiaoQuOCR.Instance"
PORT = 47685
HOST = "127.0.0.1"
ERROR_ALREADY_EXISTS = 183

_mutex = None


def acquire() -> bool:
    """True when this process owns the single-instance mutex."""
    global _mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPCVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    _mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if not _mutex:
        return True
    return ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def send_capture() -> bool:
    """Ask the running instance to start a capture (retries while it boots)."""
    for _ in range(12):
        try:
            with socket.create_connection((HOST, PORT), timeout=0.5) as sock:
                sock.sendall(b"capture\n")
            return True
        except OSError:
            time.sleep(0.1)
    return False


class CaptureServer(threading.Thread):
    """Tiny loopback server: a second double-click of the exe lands here."""

    def __init__(self, on_capture):
        super().__init__(daemon=True, name="instance-ipc")
        self._on_capture = on_capture
        self._sock: socket.socket | None = None
        self._stopped = threading.Event()

    def start(self) -> None:  # type: ignore[override]
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((HOST, PORT))
        sock.listen(8)
        sock.settimeout(0.5)
        self._sock = sock
        super().start()

    def run(self) -> None:
        while not self._stopped.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(1.0)
                try:
                    data = conn.recv(64)
                except OSError:
                    data = b""
            if b"capture" in data:
                self._on_capture()

    def stop(self) -> None:
        self._stopped.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
