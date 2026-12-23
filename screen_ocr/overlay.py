"""WeChat-style full-screen capture overlay.

The window stays on screen from the first drag until the user copies, saves,
pins or closes it.  The toolbar follows the selection, the selection can be
moved and resized with eight handles, and annotations are anchored to the
frozen screenshot so they stay aligned when the crop changes.
"""

from __future__ import annotations

import ctypes
import logging
import math
import queue
import threading
import tkinter as tk
from ctypes import wintypes
from datetime import datetime
from tkinter import filedialog, messagebox

from PIL import Image, ImageEnhance, ImageGrab, ImageTk

from . import ui
from .annotations import PALETTE, Annotation, annotation_bbox, render_annotations
from .capture import virtual_screen
from .panels import OcrPanel, PinWindow, TranslateWindow
from .selection import SelectionRect
from .toolbar import Toolbar

log = logging.getLogger("miaoqu_ocr.overlay")

STATE_IDLE = "idle"
STATE_SELECTING = "selecting"
STATE_EDIT = "edit"
STATE_DRAWING = "drawing"
STATE_LONG = "long"
STATE_LONG_PREVIEW = "long_preview"

BORDER = "#07c160"
DIM_FACTOR = 0.38
VK_F8 = 0x77
VK_F9 = 0x78
VK_RETURN = 0x0D
VK_ESCAPE = 0x1B

WM_MOUSEWHEEL = 0x020A
WH_MOUSE_LL = 14
WM_QUIT = 0x0012


class _MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class _WheelLock:
    """Low-level mouse hook that locks scroll capture to one direction.

    Once the first wheel notch is seen the direction is fixed; wheel events
    in the opposite direction are swallowed so the target page cannot scroll
    back.  A dedicated thread pumps messages because low-level hooks are
    dispatched through the installing thread's message queue.
    """

    def __init__(self, owner: "CaptureOverlay") -> None:
        self._owner = owner
        self._proc = None
        self._hook = None
        self._thread_id = None
        self._ready = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="wheel-lock", daemon=True
        )

    def start(self) -> None:
        self._thread.start()
        self._ready.wait(2.0)

    def stop(self) -> None:
        try:
            if self._thread_id is not None:
                user32 = ctypes.windll.user32
                user32.PostThreadMessageW.argtypes = [
                    wintypes.DWORD,
                    wintypes.UINT,
                    wintypes.WPARAM,
                    wintypes.LPARAM,
                ]
                user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        except Exception:
            pass
        self._thread.join(2.0)

    def _run(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        try:
            self._proc = ctypes.WINFUNCTYPE(
                ctypes.c_longlong,  # LRESULT
                ctypes.c_int,
                wintypes.WPARAM,
                wintypes.LPARAM,
            )(self._callback)
            user32.SetWindowsHookExW.argtypes = [
                ctypes.c_int,
                type(self._proc),
                wintypes.HINSTANCE,
                wintypes.DWORD,
            ]
            user32.SetWindowsHookExW.restype = ctypes.c_void_p
            user32.GetMessageW.argtypes = [
                ctypes.POINTER(wintypes.MSG),
                wintypes.HWND,
                wintypes.UINT,
                wintypes.UINT,
            ]
            user32.GetMessageW.restype = ctypes.c_int
            user32.TranslateMessage.argtypes = [
                ctypes.POINTER(wintypes.MSG)
            ]
            user32.DispatchMessageW.argtypes = [
                ctypes.POINTER(wintypes.MSG)
            ]
            user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
            user32.UnhookWindowsHookEx.restype = wintypes.BOOL
            user32.CallNextHookEx.argtypes = [
                ctypes.c_void_p,
                ctypes.c_int,
                wintypes.WPARAM,
                wintypes.LPARAM,
            ]
            user32.CallNextHookEx.restype = ctypes.c_longlong  # LRESULT
            kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
            kernel32.GetModuleHandleW.restype = wintypes.HMODULE
            kernel32.GetCurrentThreadId.restype = wintypes.DWORD
            self._thread_id = int(kernel32.GetCurrentThreadId())
            self._hook = user32.SetWindowsHookExW(
                WH_MOUSE_LL, self._proc, kernel32.GetModuleHandleW(None), 0
            )
        except Exception:
            log.debug("wheel lock hook failed", exc_info=True)
            self._ready.set()
            return
        self._ready.set()
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), 0, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        if self._hook:
            try:
                user32.UnhookWindowsHookEx(self._hook)
            except Exception:
                pass
            self._hook = None

    def _callback(self, nCode: int, wParam: int, lParam: int) -> int:
        try:
            owner = self._owner
            if (
                nCode >= 0
                and owner._long_active
                and int(wParam) == WM_MOUSEWHEEL
            ):
                data = ctypes.cast(
                    lParam, ctypes.POINTER(_MSLLHOOKSTRUCT)
                ).contents
                raw = (int(data.mouseData) >> 16) & 0xFFFF
                delta = ctypes.c_int16(raw).value
                if delta:
                    # Ask for an immediate frame so a fast flick cannot jump
                    # further than one frame height between captures.
                    owner._wheel_pending = True
                    if owner._long_direction == 0:
                        owner._long_direction = 1 if delta > 0 else -1
                        owner._long_notches += abs(delta) / 120.0
                        owner._worker.put(
                            ("long_dir", owner._long_direction, None)
                        )
                    elif (delta > 0) != (owner._long_direction > 0):
                        return 1  # swallow the opposite direction
                    else:
                        owner._long_notches += abs(delta) / 120.0
        except Exception:
            pass
        return int(
            ctypes.windll.user32.CallNextHookEx(0, nCode, wParam, lParam)
        )


def _key_down(code: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(code) & 0x8000)


def _root_hwnd(window: tk.Misc) -> int:
    user32 = ctypes.windll.user32
    user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetAncestor.restype = wintypes.HWND
    handle = user32.GetAncestor(wintypes.HWND(window.winfo_id()), 2)
    return int(handle or window.winfo_id())


def _segment_distance(
    px: float, py: float, x0: float, y0: float, x1: float, y1: float
) -> float:
    """Distance from a point to a line segment."""
    dx, dy = x1 - x0, y1 - y0
    if dx == 0 and dy == 0:
        return math.hypot(px - x0, py - y0)
    t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))


def _copy_annotations(items) -> list[Annotation]:
    return [
        Annotation(
            item.kind,
            list(item.points),
            item.color,
            item.width,
            item.text,
            item.font_size,
            item.style,
        )
        for item in items
    ]


class CaptureOverlay:
    def __init__(
        self,
        root: tk.Misc,
        engine,
        cfg,
        mode: str = "wechat",
        on_done=None,
        shot: Image.Image | None = None,
        bbox: tuple | None = None,
        initial_text: str = "",
        annotations: list[Annotation] | None = None,
        long_image: Image.Image | None = None,
        on_pin_edit=None,
        origin_session=None,
        pin_anchor=None,
        dim: bool = True,
        edit_base: Image.Image | None = None,
    ):
        self.root = root
        self.engine = engine
        self.cfg = cfg
        self.mode = mode if mode in ("wechat", "ocr", "copy") else "wechat"
        self.on_done = on_done
        self.on_pin_edit = on_pin_edit
        self.origin_session = origin_session
        self.pin_anchor = pin_anchor
        self._edit_base = (
            edit_base.convert("RGB") if edit_base is not None else None
        )
        self.vx, self.vy, self.vw, self.vh = virtual_screen()
        if self.vw <= 0 or self.vh <= 0:
            raise RuntimeError("无法获取屏幕尺寸")

        if shot is None:
            self.shot = ImageGrab.grab(all_screens=True).convert("RGB")
        else:
            self.shot = shot.convert("RGB").copy()
        if self.shot.size != (self.vw, self.vh):
            self.shot = self.shot.resize((self.vw, self.vh), Image.LANCZOS)
        if dim:
            self.dimmed = ImageEnhance.Brightness(self.shot).enhance(DIM_FACTOR)
        else:
            self.dimmed = self.shot.copy()

        self.closed = False
        self.selection: SelectionRect | None = None
        self.state = STATE_IDLE
        self.tool: str | None = None
        self.color = PALETTE[0]
        self.line_width = 4
        self.mosaic_style = "blur"
        self.annotations: list[Annotation] = []
        self._sel_ann: Annotation | None = None
        self._hover_ann: Annotation | None = None
        self._ann_drag: str | None = None
        self._ann_drag_start = (0.0, 0.0)
        self._ann_drag_orig: list[tuple[float, float]] | None = None
        self._ann_drag_font = 0
        self._ann_drag_box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self.history: list[list[Annotation]] = [[]]
        self.history_index = 0

        self._drag_mode: str | None = None
        self._drag_start = (0, 0)
        self._drag_origin: SelectionRect | None = None
        self._drag_handle: str | None = None
        self._move_ann_orig: (
            list[tuple[Annotation, list[tuple[float, float]]]] | None
        ) = None
        self._scale_ann_orig: (
            list[tuple[Annotation, list[tuple[float, float]], int, int]]
            | None
        ) = None
        self._edit_preview_base: Image.Image | None = None
        self._right_moving = False
        self._right_moved = False
        self._prev_selection: SelectionRect | None = None
        self._prev_annotations: list[Annotation] = []
        self._prev_history: list[list[Annotation]] = [[]]
        self._prev_history_index = 0
        self._drawing = False
        self._start = (0.0, 0.0)
        self._points: list[tuple[float, float]] = []
        self._mouse = (0, 0)

        self._text_entry: tk.Entry | None = None
        self._text_point: tuple[float, float, int] | None = None
        self._text_cancel = False

        self._photo_dim = None
        self._photo_sel = None
        self._refresh_job = None
        self._toast_job = None

        self._panel: OcrPanel | None = None
        self._ocr_token = 0
        self._ocr_running = False
        self._redact_running = False
        self._translate_token = 0
        self._worker: queue.Queue = queue.Queue()

        self._long_active = False
        self._long_stitching = False
        self._long_frames: list[Image.Image] = []
        self._long_steps: list[float] = []
        self._long_notches = 0.0
        self._long_last: Image.Image | None = None
        self._long_key_state = {VK_F8: False, VK_F9: False}
        self._long_tick_count = 0
        self._long_target_hwnd = None
        self._long_hint = None
        self._long_label = None
        self._long_tick_job = None
        self._long_hidden = False
        self._capture_excluded = False
        self._orig_exstyle = None
        self._long_direction = 0  # 0 unlocked, +1 up, -1 down
        self._wheel_pending = False
        self._wheel_lock: _WheelLock | None = None
        self._live_stitcher = None
        self._live_pending: list = []
        self._live_lock = threading.Lock()

        self._long_image: Image.Image | None = None
        self._long_base = None
        self._long_photo = None
        self._long_scale = 1.0
        self._long_offset = (0, 0)
        self._long_view_h = 1
        self._long_scroll = 0

        self._long_preview_win = None
        self._long_preview_image = None
        self._long_preview_status = None
        self._long_preview_photo = None
        self._long_preview_running = False
        self._long_preview_seq = 0
        self._long_preview_done_seq = 0
        self._long_preview_started = 0.0
        self._long_preview_thumb_size = (1, 1)
        self._long_live_count = 0

        self._build()
        if annotations and long_image is None:
            self.annotations = _copy_annotations(annotations)
            self.history = [_copy_annotations(annotations)]
            self.history_index = 0
        log.info("overlay opened mode=%s bbox=%s", self.mode, bbox)

        if bbox is not None and self.mode == "wechat":
            self.selection = SelectionRect.from_box(
                (
                    int(bbox[0]) - self.vx,
                    int(bbox[1]) - self.vy,
                    int(bbox[2]) - self.vx,
                    int(bbox[3]) - self.vy,
                )
            ).clamped(self.vw, self.vh)
            self.state = STATE_EDIT

        self._refresh()
        self.win.deiconify()
        self.win.update_idletasks()
        ui.set_window_rect(
            self.win, self.vx, self.vy, self.vw, self.vh, topmost=True, show=True
        )
        self.win.lift()
        self.win.focus_force()
        self.canvas.focus_set()
        self._set_capture_excluded()

        if long_image is not None:
            self._enter_long_preview(
                long_image, initial_annotations=annotations
            )
        elif self.state == STATE_EDIT:
            self._enter_edit(initial_text)
        else:
            self._show_hint()

        self._poll_job = self.win.after(80, self._poll_worker)

    # ------------------------------------------------------------------ UI
    def _build(self) -> None:
        self.win = tk.Toplevel(self.root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="#000000")
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        self.canvas = tk.Canvas(
            self.win,
            width=self.vw,
            height=self.vh,
            bg="#000000",
            highlightthickness=0,
            bd=0,
            cursor="crosshair",
            takefocus=1,
        )
        self.canvas.pack(fill="both", expand=True)

        self._photo_dim = ImageTk.PhotoImage(self.dimmed)
        self.canvas.create_image(0, 0, image=self._photo_dim, anchor="nw")

        self._selection_item = self.canvas.create_image(
            0, 0, anchor="nw", state="hidden"
        )
        self._border = self.canvas.create_rectangle(
            0,
            0,
            0,
            0,
            outline=BORDER,
            width=max(1, ui.S(2)),
            state="hidden",
        )
        self._handles = [
            self.canvas.create_rectangle(
                0,
                0,
                0,
                0,
                fill="#ffffff",
                outline=BORDER,
                width=max(1, ui.S(1)),
                state="hidden",
            )
            for _ in range(8)
        ]

        self._badge_bg = self.canvas.create_polygon(
            0,
            0,
            0,
            0,
            smooth=True,
            splinesteps=16,
            fill="#101214",
            outline="",
            state="hidden",
        )
        self._badge_text = self.canvas.create_text(
            0,
            0,
            text="",
            fill="#ffffff",
            font=ui.font(10, "bold"),
            anchor="nw",
            state="hidden",
        )

        self._readout_bg = self.canvas.create_polygon(
            0,
            0,
            0,
            0,
            smooth=True,
            splinesteps=16,
            fill="#101214",
            outline="",
            state="hidden",
        )
        self._readout_text = self.canvas.create_text(
            0,
            0,
            text="",
            fill="#ffffff",
            font=ui.font(9),
            anchor="nw",
            state="hidden",
        )

        self._hint_bg = self.canvas.create_polygon(
            0,
            0,
            0,
            0,
            smooth=True,
            splinesteps=16,
            fill="#101214",
            outline="",
            state="hidden",
        )
        self._hint_text = self.canvas.create_text(
            0,
            0,
            text="拖动鼠标框选区域    Esc / 右键取消",
            fill="#ffffff",
            font=ui.font(14),
            anchor="nw",
            state="hidden",
        )

        self._toast_bg = self.canvas.create_polygon(
            0,
            0,
            0,
            0,
            smooth=True,
            splinesteps=16,
            fill="#101214",
            outline="",
            state="hidden",
        )
        self._toast_text = self.canvas.create_text(
            0,
            0,
            text="",
            fill="#ffffff",
            font=ui.font(11),
            anchor="nw",
            state="hidden",
        )
        self._progress_bg = self.canvas.create_polygon(
            0,
            0,
            0,
            0,
            smooth=True,
            splinesteps=16,
            fill="#101214",
            outline="",
            state="hidden",
        )
        self._progress_text = self.canvas.create_text(
            0,
            0,
            text="",
            fill="#ffffff",
            font=ui.font(14, "bold"),
            anchor="center",
            state="hidden",
        )

        self.toolbar = Toolbar(self.win, self)

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<ButtonPress-3>", self._on_right_press)
        self.canvas.bind("<B3-Motion>", self._on_right_drag)
        self.canvas.bind("<ButtonRelease-3>", self._on_right_release)
        self.win.bind("<Button-3>", self._on_right_click)
        for widget in (self.win, self.canvas):
            widget.bind("<Escape>", self._on_escape)
            widget.bind("<Return>", self._on_enter)
            widget.bind("<KP_Enter>", self._on_enter)
            widget.bind("<Control-s>", lambda _e: self._save_shortcut())
            widget.bind("<Control-S>", lambda _e: self._save_shortcut())
            widget.bind("<Control-c>", self._on_ctrl_c)
            widget.bind("<Control-C>", self._on_ctrl_c)
            widget.bind("<Control-z>", lambda _e: self._undo_shortcut())
            widget.bind("<Control-Z>", lambda _e: self._undo_shortcut())
            widget.bind("<Control-y>", lambda _e: self._redo_shortcut())
            widget.bind("<Control-Y>", lambda _e: self._redo_shortcut())
            widget.bind("<Control-Shift-L>", lambda _e: self._longshot_shortcut())
            widget.bind("<Control-Shift-l>", lambda _e: self._longshot_shortcut())
            widget.bind("<MouseWheel>", self._on_wheel)

    def _show_hint(self) -> None:
        if self.selection is not None:
            return
        self.canvas.itemconfigure(self._hint_text, state="normal")
        self.canvas.itemconfigure(self._hint_bg, state="normal")
        x, y = self.vw // 2, ui.S(42)
        self.canvas.coords(self._hint_text, x, y)
        self.canvas.itemconfigure(self._hint_text, anchor="center")
        bbox = self.canvas.bbox(self._hint_text)
        if bbox:
            pad_x, pad_y = ui.S(18), ui.S(8)
            points = ui.round_rect_points(
                bbox[0] - pad_x,
                bbox[1] - pad_y,
                bbox[2] + pad_x,
                bbox[3] + pad_y,
                ui.S(9),
            )
            self.canvas.coords(self._hint_bg, *points)
        self.canvas.tag_raise(self._hint_bg)
        self.canvas.tag_raise(self._hint_text)

    def _hide_hint(self) -> None:
        self.canvas.itemconfigure(self._hint_bg, state="hidden")
        self.canvas.itemconfigure(self._hint_text, state="hidden")

    # ------------------------------------------------------------- selection
    def _point(self, event) -> tuple[int, int]:
        x = min(max(int(event.x), 0), max(0, self.vw - 1))
        y = min(max(int(event.y), 0), max(0, self.vh - 1))
        return x, y

    def _clamp_to_selection(self, x: float, y: float) -> tuple[float, float]:
        sel = self.selection
        if sel is None:
            return x, y
        return (
            min(max(float(x), sel.x0), max(sel.x0, sel.x1 - 1)),
            min(max(float(y), sel.y0), max(sel.y0, sel.y1 - 1)),
        )

    def _edit_base_for_render(self) -> Image.Image | None:
        if self._edit_base is None:
            return None
        if self._edit_preview_base is not None:
            return self._edit_preview_base
        return self._edit_base

    def _scaled_selection(
        self, origin: SelectionRect, handle: str, dx: int, dy: int
    ) -> SelectionRect:
        """Proportionally scale an in-place edited image from a handle."""
        w, h = origin.width, origin.height
        if w <= 0 or h <= 0:
            return origin
        want_w = want_h = None
        if "e" in handle:
            want_w = w + dx
        elif "w" in handle:
            want_w = w - dx
        if "s" in handle:
            want_h = h + dy
        elif "n" in handle:
            want_h = h - dy
        if want_w is not None and want_h is not None:
            rx = want_w / w
            ry = want_h / h
            scale = rx if abs(rx - 1.0) >= abs(ry - 1.0) else ry
        elif want_w is not None:
            scale = want_w / w
        elif want_h is not None:
            scale = want_h / h
        else:
            return origin
        min_px = max(24, ui.S(32))
        min_scale = max(min_px / w, min_px / h)
        x0, y0, x1, y1 = origin.box()
        if "w" in handle:
            max_w = x1
        elif "e" in handle:
            max_w = self.vw - x0
        else:
            cx = (x0 + x1) / 2.0
            max_w = min(self.vw, 2.0 * min(cx, self.vw - cx))
        if "n" in handle:
            max_h = y1
        elif "s" in handle:
            max_h = self.vh - y0
        else:
            cy = (y0 + y1) / 2.0
            max_h = min(self.vh, 2.0 * min(cy, self.vh - cy))
        max_scale = max(1.0, min(max_w / w, max_h / h))
        scale = min(max(scale, min_scale), max_scale)
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        if "w" in handle:
            nx0 = x1 - new_w
        elif "e" in handle:
            nx0 = x0
        else:
            nx0 = int(round(x0 + (w - new_w) / 2.0))
        if "n" in handle:
            ny0 = y1 - new_h
        elif "s" in handle:
            ny0 = y0
        else:
            ny0 = int(round(y0 + (h - new_h) / 2.0))
        nx0 = min(max(0, nx0), max(0, self.vw - new_w))
        ny0 = min(max(0, ny0), max(0, self.vh - new_h))
        return SelectionRect(nx0, ny0, nx0 + new_w, ny0 + new_h)

    def _apply_scale_preview(self) -> None:
        origin = self._drag_origin
        sel = self.selection
        base = self._edit_base
        if origin is None or sel is None or base is None:
            return
        ow, oh = origin.width, origin.height
        if ow <= 0 or oh <= 0:
            return
        sx = sel.width / ow
        sy = sel.height / oh
        s = (sx + sy) / 2.0
        if self._scale_ann_orig is not None:
            for ann, orig_points, width, font_size in self._scale_ann_orig:
                ann.points = [
                    (
                        sel.x0 + (px - origin.x0) * sx,
                        sel.y0 + (py - origin.y0) * sy,
                    )
                    for px, py in orig_points
                ]
                ann.width = max(1, int(round(width * s)))
                ann.font_size = max(8, int(round(font_size * sy)))
        if (sel.width, sel.height) == base.size:
            self._edit_preview_base = None
        else:
            self._edit_preview_base = base.resize(
                (max(1, sel.width), max(1, sel.height)),
                Image.Resampling.BILINEAR,
            )

    def _begin_move_drag(self, x: int, y: int) -> None:
        self._drag_mode = "move"
        self._drag_start = (x, y)
        self._drag_origin = self.selection
        self._move_ann_orig = [
            (
                ann,
                [(float(px), float(py)) for px, py in ann.points],
            )
            for ann in self.annotations
        ]
        self._scale_ann_orig = None

    def _on_press(self, event) -> None:
        if self.closed or self.state == STATE_LONG:
            return
        if self.state == STATE_LONG_PREVIEW:
            self._on_long_preview_press(event)
            return
        x, y = self._point(event)
        self._mouse = (x, y)
        if self._text_entry is not None:
            self._commit_text()

        if self.state == STATE_SELECTING:
            self._drag_mode = "new"
            self._drag_start = (x, y)
            self.selection = SelectionRect.from_points((x, y), (x, y))
            return

        if self.selection is not None and self.state in (STATE_EDIT, STATE_DRAWING):
            tolerance = max(ui.S(7), 5)
            handle = self.selection.handle_at(x, y, tolerance)
            if handle is not None:
                self._cancel_drawing()
                self._drag_mode = "resize"
                self._drag_handle = handle
                self._drag_start = (x, y)
                self._drag_origin = self.selection
                if self._edit_base is not None:
                    self._scale_ann_orig = [
                        (
                            ann,
                            [(float(px), float(py)) for px, py in ann.points],
                            ann.width,
                            ann.font_size,
                        )
                        for ann in self.annotations
                    ]
                    self._edit_preview_base = None
                else:
                    self._scale_ann_orig = None
                self.state = STATE_EDIT
                return
            if self.selection.contains(x, y):
                if self.tool is not None:
                    hit = self._annotation_at_canvas(x, y, tolerance)
                    if hit is not None:
                        self._start_ann_drag(hit[0], hit[1], x, y)
                        return
                    if self.tool == "text":
                        self._open_text((x, y))
                        return
                    self._start_drawing(x, y)
                    return
                hit = self._annotation_at_canvas(x, y, tolerance)
                if hit is not None:
                    self._start_ann_drag(hit[0], hit[1], x, y)
                    return
                if self._sel_ann is not None:
                    self._sel_ann = None
                    self._refresh()
                # Moving the image is bound to right-button drag now; a blank
                # left-button drag no longer starts moving.
                return
            if self.tool is None and self._edit_base is None:
                self._begin_new_selection(x, y)
            return

        self._begin_new_selection(x, y)

    def _on_double_click(self, event) -> str | None:
        """Double-click inside the result copies the finished screenshot.

        Works after selecting/editing (including while a drawing tool is still
        selected) and on the long-image preview.  An open text box keeps its
        own double-click gesture, so typing is never interrupted.
        """
        if self.closed or self.state not in (
            STATE_EDIT,
            STATE_DRAWING,
            STATE_LONG_PREVIEW,
        ):
            return None
        if self._text_entry is not None:
            return None
        x, y = self._point(event)
        if self.state == STATE_LONG_PREVIEW:
            if not self._long_view_contains(x, y):
                return None
        elif self.selection is None or not self.selection.contains(x, y):
            return None
        self.confirm()
        return "break"

    def _on_long_preview_press(self, event) -> None:
        """Annotation tools work on the long-image preview."""
        x, y = self._point(event)
        self._mouse = (x, y)
        if self._text_entry is not None:
            self._commit_text()
            return
        if not self._long_view_contains(x, y):
            return
        tolerance = max(ui.S(7), 5)
        hit = self._annotation_at_canvas(x, y, tolerance)
        if hit is not None:
            self._start_ann_drag(hit[0], hit[1], x, y)
            return
        if self.tool == "text":
            self._open_text((x, y))
            return
        if self.tool is not None:
            self._start_long_drawing(x, y)
            return
        if self._sel_ann is not None:
            self._sel_ann = None
            self._hover_ann = None
            self._refresh()

    def _begin_new_selection(self, x: int, y: int) -> None:
        self._sel_ann = None
        self._hover_ann = None
        self._ann_drag = None
        self._prev_selection = self.selection
        self._prev_annotations = list(self.annotations)
        self._prev_history = [list(item) for item in self.history]
        self._prev_history_index = self.history_index
        self._drag_mode = "new"
        self._drag_start = (x, y)
        self.selection = SelectionRect.from_points((x, y), (x, y))
        self.state = STATE_SELECTING
        self._hide_hint()
        self.toolbar.hide()
        self._close_panel()
        self._refresh()

    def _on_drag(self, event) -> None:
        if self.closed:
            return
        if self._ann_drag is not None:
            x, y = self._point(event)
            self._mouse = (x, y)
            self._drag_annotation(x, y)
            return
        if self._drag_mode is None:
            if self._drawing:
                self._on_drawing_motion(event)
            return
        x, y = self._point(event)
        self._mouse = (x, y)
        if self._drag_mode == "new":
            self.selection = SelectionRect.from_points(self._drag_start, (x, y))
            self.selection = self.selection.clamped(self.vw, self.vh)
            self._schedule_refresh()
        elif self._drag_mode == "move" and self._drag_origin is not None:
            dx = x - self._drag_start[0]
            dy = y - self._drag_start[1]
            self.selection = self._drag_origin.moved(dx, dy, self.vw, self.vh)
            if self._move_ann_orig is not None:
                adx = self.selection.x0 - self._drag_origin.x0
                ady = self.selection.y0 - self._drag_origin.y0
                for ann, orig_points in self._move_ann_orig:
                    ann.points = [
                        (px + adx, py + ady) for px, py in orig_points
                    ]
            self._schedule_refresh()
        elif self._drag_mode == "resize" and self._drag_origin is not None:
            dx = x - self._drag_start[0]
            dy = y - self._drag_start[1]
            if self._edit_base is not None:
                self.selection = self._scaled_selection(
                    self._drag_origin,
                    self._drag_handle or "se",
                    dx,
                    dy,
                )
                self._apply_scale_preview()
            else:
                self.selection = self._drag_origin.resized(
                    self._drag_handle or "se", dx, dy, self.vw, self.vh
                )
            self._schedule_refresh()
        if self._drawing:
            self._on_drawing_motion(event)

    def _on_release(self, event) -> None:
        if self.closed:
            return
        x, y = self._point(event)
        self._mouse = (x, y)
        if self._ann_drag is not None:
            ann = self._sel_ann
            changed = (
                ann is not None
                and self._ann_drag_orig is not None
                and (
                    [tuple(p) for p in ann.points] != self._ann_drag_orig
                    or ann.font_size != self._ann_drag_font
                )
            )
            self._ann_drag = None
            self._ann_drag_orig = None
            if changed:
                self._snapshot()
            self._refresh()
            self.focus_canvas()
            return
        if self._drag_mode == "new":
            valid = (
                self.selection is not None
                and self.selection.width >= max(6, ui.S(4))
                and self.selection.height >= max(6, ui.S(4))
            )
            if valid:
                if self.mode != "wechat":
                    log.info("selection ready mode=%s bbox=%s", self.mode, self._screen_bbox())
                    self._handoff()
                    return
                self.annotations = []
                self.history = [[]]
                self.history_index = 0
                self.toolbar.set_history(False, False)
                self._enter_edit()
            else:
                self.selection = self._prev_selection
                self.annotations = self._prev_annotations
                self.history = self._prev_history
                self.history_index = self._prev_history_index
                self.state = STATE_EDIT if self.selection is not None else STATE_IDLE
                if self.selection is None:
                    self._show_hint()
                self._refresh()
                if self.state == STATE_EDIT:
                    self._show_toolbar()
        elif self._drag_mode in ("move", "resize"):
            if self._drag_origin is not None and self.selection is not None:
                origin = self._drag_origin
                sel = self.selection
                if self._drag_mode == "move":
                    tdx = sel.x0 - origin.x0
                    tdy = sel.y0 - origin.y0
                    if tdx or tdy:
                        for state_items in self.history:
                            for item in state_items:
                                item.points = [
                                    (px + tdx, py + tdy)
                                    for px, py in item.points
                                ]
                elif self._edit_base is not None and self._drag_mode == "resize":
                    if (
                        (sel.width, sel.height)
                        != (origin.width, origin.height)
                        and origin.width > 0
                        and origin.height > 0
                    ):
                        sx = sel.width / origin.width
                        sy = sel.height / origin.height
                        s = (sx + sy) / 2.0
                        for state_items in self.history:
                            for item in state_items:
                                item.points = [
                                    (
                                        sel.x0 + (px - origin.x0) * sx,
                                        sel.y0 + (py - origin.y0) * sy,
                                    )
                                    for px, py in item.points
                                ]
                                item.width = max(1, int(round(item.width * s)))
                                item.font_size = max(
                                    8, int(round(item.font_size * sy))
                                )
                        self._edit_base = self._edit_base.resize(
                            (max(1, sel.width), max(1, sel.height)),
                            Image.Resampling.LANCZOS,
                        )
                        self._edit_preview_base = None
            self._move_ann_orig = None
            self._scale_ann_orig = None
            self.state = STATE_EDIT
            self._refresh()
            self._show_toolbar()
        self._drag_mode = None
        self._drag_handle = None
        self._drag_origin = None
        if self._drawing:
            self._finish_drawing(x, y)
        # A click with the text tool opens its input on press; stealing focus
        # back to the canvas here would close the empty box immediately.
        if self._text_entry is None:
            self.focus_canvas()

    def _schedule_refresh(self) -> None:
        if self._refresh_job is None:
            self._refresh_job = self.win.after(16, self._do_refresh)

    def _do_refresh(self) -> None:
        self._refresh_job = None
        self._refresh()

    def _refresh(self) -> None:
        if self.closed:
            return
        self.canvas.delete("ann_sel")
        self.canvas.delete("ann_handle")
        if self.state == STATE_LONG_PREVIEW:
            self._rebuild_long_base()
            self._refresh_long()
            return
        sel = self.selection
        if sel is None:
            self._hide_selection()
            self.toolbar.hide()
            return
        x0, y0, x1, y1 = sel.box()
        if x1 - x0 < 1 or y1 - y0 < 1:
            self._hide_selection()
            return

        if self._edit_base is not None:
            crop = self._edit_base_for_render().copy()
        else:
            crop = self.shot.crop((x0, y0, x1, y1))
        if self.annotations:
            crop = render_annotations(crop, self.annotations, origin=(x0, y0))
        self._photo_sel = ImageTk.PhotoImage(crop)
        self.canvas.itemconfigure(
            self._selection_item,
            image=self._photo_sel,
            state="normal",
        )
        self.canvas.coords(self._selection_item, x0, y0)

        self.canvas.coords(self._border, x0, y0, x1, y1)
        self.canvas.itemconfigure(self._border, state="normal")

        show_handles = self.state in (STATE_EDIT, STATE_DRAWING)
        size = max(6, ui.S(7))
        for item, (_name, (hx, hy)) in zip(
            self._handles, sel.handle_points().items()
        ):
            self.canvas.coords(
                item,
                hx - size // 2,
                hy - size // 2,
                hx + size // 2,
                hy + size // 2,
            )
            self.canvas.itemconfigure(
                item, state="normal" if show_handles else "hidden"
            )

        self._draw_badge(sel)
        self._update_readout(*self._mouse)
        self.canvas.tag_raise(self._selection_item)
        self.canvas.tag_raise(self._border)
        for item in self._handles:
            self.canvas.tag_raise(item)
        for item in (
            self._badge_bg,
            self._badge_text,
            self._readout_bg,
            self._readout_text,
        ):
            self.canvas.tag_raise(item)
        self.canvas.tag_raise("preview")
        self._draw_ann_selection()

        if self.state in (STATE_EDIT, STATE_DRAWING) and self.mode == "wechat":
            self._show_toolbar()
        elif self.state == STATE_LONG:
            self.toolbar.hide()
        else:
            self.toolbar.hide()

    def _hide_selection(self) -> None:
        self.canvas.delete("ann_sel")
        self.canvas.delete("ann_handle")
        for item in (
            self._selection_item,
            self._border,
            *self._handles,
            self._badge_bg,
            self._badge_text,
            self._readout_bg,
            self._readout_text,
        ):
            self.canvas.itemconfigure(item, state="hidden")

    def _draw_badge(self, sel: SelectionRect) -> None:
        label = f"{sel.width} × {sel.height}"
        self.canvas.itemconfigure(self._badge_text, text=label, state="normal")
        bbox = self.canvas.bbox(self._badge_text)
        if not bbox:
            return
        width = bbox[2] - bbox[0] + ui.S(12)
        height = bbox[3] - bbox[1] + ui.S(8)
        bx = sel.x0 + ui.S(6)
        by = sel.y0 + ui.S(6)
        if bx + width > sel.x1:
            bx = sel.x1 - width - ui.S(4)
        if by + height > sel.y1:
            by = max(0, sel.y0 - height - ui.S(4))
        bx = min(max(bx, 0), max(0, self.vw - width))
        by = min(max(by, 0), max(0, self.vh - height))
        points = ui.round_rect_points(
            bx, by, bx + width, by + height, ui.S(5)
        )
        self.canvas.coords(self._badge_bg, *points)
        self.canvas.itemconfigure(self._badge_bg, state="normal")
        self.canvas.coords(self._badge_text, bx + ui.S(6), by + ui.S(4))
        self.canvas.tag_raise(self._badge_bg, self._border)
        self.canvas.tag_raise(self._badge_text, self._badge_bg)

    def _update_readout(self, x: int, y: int) -> None:
        sel = self.selection
        if sel is None:
            self.canvas.itemconfigure(self._readout_bg, state="hidden")
            self.canvas.itemconfigure(self._readout_text, state="hidden")
            return
        try:
            pixel = self.shot.getpixel((int(x), int(y)))
            color = "#%02x%02x%02x" % pixel[:3]
        except Exception:
            color = "—"
        self.canvas.itemconfigure(
            self._readout_text,
            text=f"{int(x)}, {int(y)}    {color}",
            state="normal",
        )
        bbox = self.canvas.bbox(self._readout_text)
        if not bbox:
            return
        width = bbox[2] - bbox[0] + ui.S(12)
        height = bbox[3] - bbox[1] + ui.S(8)
        bx = sel.x0
        by = sel.y1 + ui.S(5)
        if by + height > self.vh:
            by = sel.y0 - height - ui.S(5)
        bx = min(max(bx, 0), max(0, self.vw - width))
        by = min(max(by, 0), max(0, self.vh - height))
        points = ui.round_rect_points(
            bx, by, bx + width, by + height, ui.S(5)
        )
        self.canvas.coords(self._readout_bg, *points)
        self.canvas.itemconfigure(self._readout_bg, state="normal")
        self.canvas.coords(self._readout_text, bx + ui.S(6), by + ui.S(4))
        self.canvas.tag_raise(self._readout_bg, self._border)
        self.canvas.tag_raise(self._readout_text, self._readout_bg)

    def _on_wheel(self, event):
        if self.closed or self.state != STATE_LONG_PREVIEW:
            return None
        if self._long_base is None:
            return "break"
        max_scroll = max(0, self._long_base.height - self._long_view_h)
        if max_scroll <= 0:
            return "break"
        delta = -1 if event.delta > 0 else 1
        self._long_scroll = min(
            max(0, self._long_scroll + delta * int(ui.S(90))), max_scroll
        )
        self._refresh_long()
        return "break"

    def _on_motion(self, event) -> None:
        if self.closed or self.state == STATE_LONG:
            return
        x, y = self._point(event)
        self._mouse = (x, y)
        if self.state == STATE_LONG_PREVIEW:
            if (
                not self._drawing
                and self._ann_drag is None
                and self._text_entry is None
                and self._long_view_contains(x, y)
            ):
                self._hover_annotation(x, y)
            self._update_cursor(x, y)
            return
        if (
            self.state in (STATE_EDIT, STATE_DRAWING)
            and not self._drawing
            and self._drag_mode is None
            and self._ann_drag is None
            and self._text_entry is None
        ):
            self._hover_annotation(x, y)
        self._update_readout(x, y)
        self._update_cursor(x, y)

    def _update_cursor(self, x: int, y: int) -> None:
        if self.state == STATE_LONG_PREVIEW:
            hit = None
            if self._long_view_contains(x, y):
                hit = self._annotation_at_canvas(x, y, max(ui.S(7), 5))
            if hit is not None:
                if hit[1].startswith("handle:"):
                    cursor = SelectionRect.cursor_for_handle(
                        hit[1].split(":", 1)[1]
                    )
                else:
                    cursor = "fleur"
            elif self.tool and self._long_view_contains(x, y):
                cursor = "xterm" if self.tool == "text" else "crosshair"
            else:
                cursor = "arrow"
            try:
                self.canvas.configure(cursor=cursor)
            except tk.TclError:
                pass
            return
        if self.state in (STATE_EDIT, STATE_DRAWING) and self.selection:
            handle = self.selection.handle_at(x, y, max(ui.S(7), 5))
            if handle is not None:
                cursor = SelectionRect.cursor_for_handle(handle)
            elif self.selection.contains(x, y):
                tolerance = max(ui.S(7), 5)
                hit = self._annotation_at_canvas(x, y, tolerance)
                if hit is not None:
                    if hit[1].startswith("handle:"):
                        cursor = SelectionRect.cursor_for_handle(
                            hit[1].split(":", 1)[1]
                        )
                    else:
                        cursor = "fleur"
                elif self.tool == "text":
                    cursor = "xterm"
                elif self.tool:
                    cursor = "crosshair"
                else:
                    cursor = "fleur"
            else:
                cursor = "crosshair"
        else:
            cursor = "crosshair"
        try:
            self.canvas.configure(cursor=cursor)
        except tk.TclError:
            pass

    def _on_right_press(self, event):
        if self.closed:
            return "break"
        if self._text_entry is not None or self._drawing or self._long_active:
            self._on_right_click(event)
            return "break"
        if (
            self.selection is not None
            and self.state in (STATE_EDIT, STATE_DRAWING)
        ):
            x, y = self._point(event)
            if self.selection.contains(x, y):
                self._begin_move_drag(x, y)
                self._right_moving = True
                self._right_moved = False
                self.state = STATE_EDIT
                return "break"
        return None

    def _on_right_drag(self, event):
        if self.closed or not self._right_moving:
            return "break"
        x, y = self._point(event)
        if (
            abs(x - self._drag_start[0]) > 2
            or abs(y - self._drag_start[1]) > 2
        ):
            self._right_moved = True
        if self._right_moved:
            self._on_drag(event)
        return "break"

    def _on_right_release(self, event):
        if self.closed or not self._right_moving:
            return "break"
        self._right_moving = False
        x, y = self._point(event)
        moved = (
            self._right_moved
            or abs(x - self._drag_start[0]) > 2
            or abs(y - self._drag_start[1]) > 2
        )
        self._right_moved = False
        if moved:
            self._on_drag(event)
            self._on_release(event)
        else:
            self._drag_mode = None
            self._drag_handle = None
            self._drag_origin = None
            self._move_ann_orig = None
            self._scale_ann_orig = None
            self._on_right_click(event)
        return "break"

    def _on_right_click(self, _event=None) -> None:
        if self.closed:
            return
        if self._text_entry is not None:
            self._cancel_text()
            return
        if self._drawing:
            self._cancel_drawing()
            return
        if self._long_active:
            self._cancel_longshot()
            return
        self.close()

    # --------------------------------------------------------------- toolbar
    def _toolbar_work_bounds(self) -> tuple[int, int, int, int]:
        bbox = self._screen_bbox()
        if bbox is None:
            bbox = (self.vx, self.vy, self.vx + self.vw, self.vy + self.vh)
        left, top, right, bottom = ui.work_area(bbox)
        return left - self.vx, top - self.vy, right - self.vx, bottom - self.vy

    def _show_toolbar(self) -> None:
        if self.mode != "wechat":
            return
        if self.state == STATE_LONG_PREVIEW:
            if self._long_base is None:
                self.toolbar.hide()
                return
            left, top, right, bottom = self._long_view_rect()
            bounds = SelectionRect(left, top, right, bottom)
            self.toolbar.place_for(
                bounds, self.vw, self.vh, self._toolbar_work_bounds()
            )
            return
        if self.selection is None:
            return
        if self.state not in (STATE_EDIT, STATE_DRAWING):
            self.toolbar.hide()
            return
        self.toolbar.place_for(
            self.selection, self.vw, self.vh, self._toolbar_work_bounds()
        )

    def set_tool(self, tool: str | None) -> None:
        if self.closed:
            return
        self.tool = tool
        self._hover_ann = None
        if self._sel_ann is not None:
            self._sel_ann = None
            self._refresh()
        self.toolbar.set_tool(tool)
        self._show_toolbar()
        x, y = self._mouse
        self._update_cursor(x, y)
        self.focus_canvas()
        log.info("tool selected kind=%s state=%s", tool, self.state)

    def set_color(self, color: str) -> None:
        self.color = color
        self.toolbar.set_color(color)
        self.focus_canvas()

    def set_mosaic_style(self, style: str) -> None:
        if style not in ("blur", "pixel", "solid"):
            return
        self.mosaic_style = style
        if style == "solid" and self.color == PALETTE[0]:
            # Solid redaction blocks should default to black, not the red
            # annotation color; an explicitly chosen color is kept.
            self.color = "#000000"
            self.toolbar.set_color("#000000")
        self.toolbar.set_mosaic_style(style)
        self.focus_canvas()
        log.info("mosaic style=%s", style)

    def set_width(self, width: int) -> None:
        self.line_width = width
        self.toolbar.set_width(width)
        self.focus_canvas()

    def focus_canvas(self) -> None:
        try:
            if self.win.winfo_exists():
                self.win.focus_force()
                self.canvas.focus_set()
        except tk.TclError:
            pass

    # --------------------------------------------------------------- drawing
    def _start_drawing(self, x: int, y: int) -> None:
        cx, cy = self._clamp_to_selection(x, y)
        self._drawing = True
        self._start = (cx, cy)
        self._points = [(cx, cy)]
        self.state = STATE_DRAWING
        self.canvas.delete("preview")
        self._preview()

    def _start_long_drawing(self, x: int, y: int) -> None:
        cx, cy = self._clamp_to_long_view(x, y)
        self._drawing = True
        self._start = (cx, cy)
        self._points = [(cx, cy)]
        # Stay in STATE_LONG_PREVIEW so the long image keeps showing.
        self.canvas.delete("preview")
        self._preview()

    def _on_drawing_motion(self, event) -> None:
        x, y = self._point(event)
        if self.state == STATE_LONG_PREVIEW:
            cx, cy = self._clamp_to_long_view(x, y)
        else:
            cx, cy = self._clamp_to_selection(x, y)
        if self.tool == "pen" or self.tool == "mosaic":
            self._points.append((cx, cy))
        else:
            self._points = [self._start, (cx, cy)]
        self._preview()

    def _brush_width(self) -> int:
        return max(12, int(self.line_width) * 5)

    def _preview(self) -> None:
        self.canvas.delete("preview")
        if not self._points:
            return
        width = max(1, int(self.line_width))
        if self.tool == "pen":
            pts = [v for point in self._points for v in point]
            if len(pts) >= 4:
                self.canvas.create_line(
                    *pts,
                    fill=self.color,
                    width=width,
                    smooth=True,
                    tags="preview",
                )
        elif self.tool == "mosaic":
            pts = [v for point in self._points for v in point]
            if len(pts) >= 4:
                self.canvas.create_line(
                    *pts,
                    fill=(
                        self.color
                        if self.mosaic_style == "solid"
                        else "#7c828c"
                    ),
                    width=self._brush_width(),
                    capstyle="round",
                    smooth=True,
                    tags="preview",
                )
        elif len(self._points) >= 2:
            x0, y0 = self._points[0]
            x1, y1 = self._points[-1]
            if self.tool == "rect":
                self.canvas.create_rectangle(
                    x0,
                    y0,
                    x1,
                    y1,
                    outline=self.color,
                    width=width,
                    tags="preview",
                )
            elif self.tool == "mosaic_rect":
                if self.mosaic_style == "solid":
                    self.canvas.create_rectangle(
                        x0,
                        y0,
                        x1,
                        y1,
                        fill=self.color,
                        outline="",
                        tags="preview",
                    )
                else:
                    self.canvas.create_rectangle(
                        x0,
                        y0,
                        x1,
                        y1,
                        fill="#7c828c",
                        stipple="gray25",
                        outline="#7c828c",
                        width=1,
                        tags="preview",
                    )
            elif self.tool == "line":
                self.canvas.create_line(
                    x0,
                    y0,
                    x1,
                    y0,
                    fill=self.color,
                    width=width,
                    tags="preview",
                )
            elif self.tool == "arrow":
                self.canvas.create_line(
                    x0,
                    y0,
                    x1,
                    y1,
                    fill=self.color,
                    width=width,
                    arrow="last",
                    arrowshape=(max(8, width * 4), max(9, width * 5), max(4, width * 2)),
                    tags="preview",
                )
        self.canvas.tag_raise("preview")

    def _finish_drawing(self, x: int, y: int) -> None:
        self._drawing = False
        if self.state == STATE_LONG_PREVIEW:
            cx, cy = self._clamp_to_long_view(x, y)
        else:
            cx, cy = self._clamp_to_selection(x, y)
        if self.tool != "pen" and self.tool != "mosaic":
            self._points = [self._start, (cx, cy)]
        else:
            self._points.append((cx, cy))
        ann = None
        if self.tool == "pen":
            moved = any(
                math.hypot(px - self._start[0], py - self._start[1]) >= 3
                for px, py in self._points
            )
            if len(self._points) >= 2 and moved:
                ann = Annotation("pen", list(self._points), self.color, self.line_width)
        elif self.tool == "mosaic":
            moved = any(
                math.hypot(px - self._start[0], py - self._start[1]) >= 3
                for px, py in self._points
            )
            if self._points and moved:
                ann = Annotation(
                    "mosaic_brush",
                    list(self._points),
                    self.color,
                    self._brush_width(),
                    style=self.mosaic_style,
                )
        elif self.tool == "mosaic_rect":
            x0, y0 = self._start
            if abs(cx - x0) >= 3 and abs(cy - y0) >= 3:
                ann = Annotation(
                    "mosaic",
                    [self._start, (cx, cy)],
                    self.color,
                    self.line_width,
                    style=self.mosaic_style,
                )
        elif self.tool == "line":
            x0, y0 = self._start
            if abs(cx - x0) >= 3:
                ann = Annotation("line", [(x0, y0), (cx, y0)], self.color, self.line_width)
        elif self.tool == "arrow":
            if math.hypot(cx - self._start[0], cy - self._start[1]) >= 3:
                ann = Annotation(
                    "arrow",
                    [self._start, (cx, cy)],
                    self.color,
                    self.line_width,
                )
        elif self.tool == "rect":
            if abs(cx - self._start[0]) >= 3 and abs(cy - self._start[1]) >= 3:
                ann = Annotation(
                    "rect", [self._start, (cx, cy)], self.color, self.line_width
                )
        self.canvas.delete("preview")
        self._points = []
        if self.state != STATE_LONG_PREVIEW:
            self.state = STATE_EDIT
        if ann is not None:
            if self.state == STATE_LONG_PREVIEW:
                ann = self._to_long_annotation(ann)
            self.annotations.append(ann)
            self._sel_ann = ann
            self._hover_ann = ann
            self._snapshot()
            if self.tool is not None:
                # One-shot drawing tool: after adding a mark, return to the
                # move/select mode so dragging blank areas moves the picture
                # instead of drawing another shape.
                self.tool = None
                self.toolbar.set_tool(None)
        self._refresh()
        self._show_toolbar()
        if ann is not None and self.state == STATE_LONG_PREVIEW:
            log.info("long preview annotation added kind=%s", ann.kind)
        self.focus_canvas()

    def _cancel_drawing(self) -> None:
        self._drawing = False
        self._points = []
        self.canvas.delete("preview")
        if self.state == STATE_DRAWING:
            self.state = STATE_EDIT
        self.focus_canvas()

    # ------------------------------------------------------------------ text
    def _open_text(self, point: tuple[float, float]) -> None:
        if self._text_entry is not None:
            self._commit_text()
        font_px = max(16, min(48, int(min(self.vw, self.vh) * 0.025)))
        size = max(9, int(font_px / max(1, ui.SCALE)))
        x, y = point
        entry = tk.Entry(
            self.canvas,
            font=ui.font(size),
            bg="#fffdf5",
            fg=self.color if self.color != "#ffffff" else "#222222",
            insertbackground="#222222",
            relief="flat",
            bd=0,
            highlightthickness=2,
            highlightbackground=self.color,
            highlightcolor=self.color,
        )
        width = ui.S(190)
        x = min(x, max(0, self.vw - width - 2))
        y = min(y, max(0, self.vh - ui.S(30)))
        entry.place(x=int(x), y=int(y), width=width)
        entry.bind("<Return>", self._text_enter)
        entry.bind("<KP_Enter>", self._text_enter)
        entry.bind("<Escape>", self._text_escape)
        entry.bind("<FocusOut>", lambda _e: self._commit_text())
        self._text_entry = entry
        self._text_point = (x, y, font_px)
        self._text_cancel = False
        entry.focus_set()

    def _text_enter(self, _event=None):
        self._commit_text()
        return "break"

    def _text_escape(self, _event=None):
        self._cancel_text()
        return "break"

    def _commit_text(self) -> None:
        entry = self._text_entry
        if entry is None or self._text_cancel:
            return
        text = entry.get().strip()
        point = self._text_point
        self._text_entry = None
        try:
            entry.destroy()
        except tk.TclError:
            pass
        if text and point is not None:
            ann = Annotation(
                "text",
                [(point[0], point[1])],
                self.color,
                self.line_width,
                text=text,
                font_size=point[2],
            )
            if self.state == STATE_LONG_PREVIEW:
                ann = self._to_long_annotation(ann)
            self.annotations.append(ann)
            self._sel_ann = ann
            self._hover_ann = ann
            self._snapshot()
            self._refresh()
            if self.state == STATE_LONG_PREVIEW:
                log.info("long preview annotation added kind=text")
        if self.tool == "text":
            # Leaving the text tool active makes the next double-click land in
            # a fresh empty text box instead of copying the finished image.
            self.tool = None
            self.toolbar.set_tool(None)
            self._show_toolbar()
        self.focus_canvas()

    def _cancel_text(self) -> None:
        entry = self._text_entry
        self._text_cancel = True
        self._text_entry = None
        self._text_point = None
        if entry is not None:
            try:
                entry.destroy()
            except tk.TclError:
                pass
        self.focus_canvas()

    # ------------------------------------------------------ annotation edit
    def _ann_scale(self) -> float:
        if self.state == STATE_LONG_PREVIEW:
            return max(0.01, float(self._long_scale))
        return 1.0

    def _ann_point_to_canvas(
        self, px: float, py: float
    ) -> tuple[float, float]:
        if self.state == STATE_LONG_PREVIEW:
            ox, oy = self._long_offset
            scale = self._ann_scale()
            return ox + px * scale, oy + py * scale - self._long_scroll
        return float(px), float(py)

    def _ann_point_from_canvas(
        self, x: float, y: float
    ) -> tuple[float, float]:
        if self.state == STATE_LONG_PREVIEW:
            ox, oy = self._long_offset
            scale = self._ann_scale()
            return (x - ox) / scale, (y - oy + self._long_scroll) / scale
        return float(x), float(y)

    def _annotation_at_canvas(
        self, x: float, y: float, tolerance: float
    ) -> tuple[Annotation, str] | None:
        ax, ay = self._ann_point_from_canvas(x, y)
        return self._annotation_hit(ax, ay, tolerance / self._ann_scale())

    def _annotation_handles(
        self, ann: Annotation
    ) -> dict[str, tuple[float, float]]:
        """Draggable handles of an annotation, in image coordinates."""
        kind = ann.kind
        box = annotation_bbox(ann)
        if kind in ("rect", "mosaic", "text"):
            x0, y0, x1, y1 = box
            return {
                "nw": (x0, y0),
                "ne": (x1, y0),
                "sw": (x0, y1),
                "se": (x1, y1),
            }
        if kind in ("arrow", "line") and len(ann.points) >= 2:
            return {
                "p0": (ann.points[0][0], ann.points[0][1]),
                "p1": (ann.points[-1][0], ann.points[-1][1]),
            }
        return {}

    def _annotation_contains(
        self, ann: Annotation, x: float, y: float, tolerance: float
    ) -> bool:
        if ann.kind in ("arrow", "line") and len(ann.points) >= 2:
            (x0, y0) = ann.points[0]
            (x1, y1) = ann.points[-1]
            if ann.kind == "line":
                y1 = y0
            return _segment_distance(x, y, x0, y0, x1, y1) <= tolerance
        x0, y0, x1, y1 = annotation_bbox(ann)
        return (
            x0 - tolerance <= x <= x1 + tolerance
            and y0 - tolerance <= y <= y1 + tolerance
        )

    def _annotation_handle_hit(
        self, x: float, y: float, tolerance: float
    ) -> tuple[Annotation, str] | None:
        """Handle-only hit test, used while a drawing tool is active."""
        for ann in reversed(self.annotations):
            for name, (hx, hy) in self._annotation_handles(ann).items():
                if abs(x - hx) <= tolerance and abs(y - hy) <= tolerance:
                    return ann, "handle:" + name
        return None

    def _annotation_hit(
        self, x: float, y: float, tolerance: float
    ) -> tuple[Annotation, str] | None:
        """Topmost annotation at the point and which part was hit.

        Handles are hit-tested for every annotation, not only the selected
        one, so a corner can be grabbed directly without selecting first.
        """
        for ann in reversed(self.annotations):
            for name, (hx, hy) in self._annotation_handles(ann).items():
                if abs(x - hx) <= tolerance and abs(y - hy) <= tolerance:
                    return ann, "handle:" + name
            if self._annotation_contains(ann, x, y, tolerance):
                return ann, "body"
        return None

    def _start_ann_drag(self, ann: Annotation, part: str, x: float, y: float) -> None:
        log.info("annotation drag kind=%s part=%s", ann.kind, part)
        ax, ay = self._ann_point_from_canvas(x, y)
        self._sel_ann = ann
        self._hover_ann = ann
        self._ann_drag = part
        self._ann_drag_start = (ax, ay)
        self._ann_drag_orig = [(float(px), float(py)) for px, py in ann.points]
        self._ann_drag_font = ann.font_size
        self._ann_drag_box = annotation_bbox(ann)
        self._drag_mode = None
        if self.state != STATE_LONG_PREVIEW:
            self.state = STATE_EDIT
        self._refresh()

    def _drag_annotation(self, x: float, y: float) -> None:
        ann = self._sel_ann
        if ann is None or self._ann_drag_orig is None:
            return
        if self.state == STATE_LONG_PREVIEW and self._long_image is not None:
            sx0, sy0 = 0.0, 0.0
            sx1, sy1 = float(self._long_image.width), float(self._long_image.height)
        elif self.selection is not None:
            sx0, sy0, sx1, sy1 = self.selection.box()
        else:
            return
        part = self._ann_drag or "body"
        ax, ay = self._ann_point_from_canvas(x, y)
        dx = ax - self._ann_drag_start[0]
        dy = ay - self._ann_drag_start[1]

        if part == "body":
            bx0, by0, bx1, by1 = self._ann_drag_box
            dx = max(sx0 - bx0, min(dx, sx1 - bx1))
            dy = max(sy0 - by0, min(dy, sy1 - by1))
            ann.points = [(ox + dx, oy + dy) for ox, oy in self._ann_drag_orig]
        elif part.startswith("handle:"):
            handle = part.split(":", 1)[1]
            if ann.kind in ("arrow", "line") and handle in ("p0", "p1"):
                idx = 0 if handle == "p0" else len(ann.points) - 1
                px, py = self._ann_drag_orig[idx]
                nx = min(max(px + dx, sx0), sx1)
                ny = min(max(py + dy, sy0), sy1)
                pts = [list(p) for p in self._ann_drag_orig]
                pts[idx] = [nx, ny]
                if ann.kind == "line" and len(pts) >= 2:
                    # The line tool draws horizontally: both ends share the y.
                    pts[1 if idx == 0 else 0][1] = ny
                ann.points = [(float(px), float(py)) for px, py in pts]
            elif ann.kind in ("rect", "mosaic") and handle in (
                "nw",
                "ne",
                "sw",
                "se",
            ):
                bx0, by0, bx1, by1 = self._ann_drag_box
                nx = bx0 + dx if "w" in handle else bx1 + dx
                ny = by0 + dy if "n" in handle else by1 + dy
                nx = min(max(nx, sx0), sx1)
                ny = min(max(ny, sy0), sy1)
                if "w" in handle:
                    bx0 = nx
                else:
                    bx1 = nx
                if "n" in handle:
                    by0 = ny
                else:
                    by1 = ny
                if bx1 < bx0:
                    bx0, bx1 = bx1, bx0
                if by1 < by0:
                    by0, by1 = by1, by0
                ann.points = [(bx0, by0), (bx1, by1)]
            elif ann.kind == "text" and handle in ("nw", "ne", "sw", "se"):
                bx0, by0, bx1, by1 = self._ann_drag_box
                orig_w = max(1.0, bx1 - bx0)
                orig_h = max(1.0, by1 - by0)
                scale_x = (orig_w + (dx if "e" in handle else -dx)) / orig_w
                scale_y = (orig_h + (dy if "s" in handle else -dy)) / orig_h
                if abs(scale_x - 1.0) >= abs(scale_y - 1.0):
                    scale = scale_x
                else:
                    scale = scale_y
                scale = max(0.15, min(6.0, scale))
                new_font = int(
                    max(8, min(120, round(self._ann_drag_font * scale)))
                )
                probe = Annotation(
                    "text",
                    [(0.0, 0.0)],
                    ann.color,
                    ann.width,
                    ann.text,
                    new_font,
                )
                pb = annotation_bbox(probe)
                new_w = max(1.0, pb[2] - pb[0])
                new_h = max(1.0, pb[3] - pb[1])
                desired_x0 = bx1 - new_w if "w" in handle else bx0
                desired_y0 = by1 - new_h if "n" in handle else by0
                desired_x0 = min(max(desired_x0, sx0), max(sx0, sx1 - new_w))
                desired_y0 = min(max(desired_y0, sy0), max(sy0, sy1 - new_h))
                ann.font_size = new_font
                ann.points = [
                    (desired_x0 - pb[0], desired_y0 - pb[1])
                ]
        self._schedule_refresh()

    def _hover_annotation(self, x: float, y: float) -> None:
        """Reveal an annotation's handles as soon as the mouse reaches it.

        With a drawing tool active only the corner handles are offered, so
        drawing over existing annotations keeps working everywhere else.
        """
        tolerance = max(ui.S(7), 6)
        hit = self._annotation_at_canvas(x, y, tolerance)
        ann = hit[0] if hit is not None else None
        if ann is self._hover_ann and ann is self._sel_ann:
            return
        self._hover_ann = ann
        if ann is not None:
            if ann is not self._sel_ann:
                self._sel_ann = ann
                self._update_ann_selection()
        elif self._sel_ann is not None:
            self._sel_ann = None
            self._update_ann_selection()

    def _update_ann_selection(self) -> None:
        self.canvas.delete("ann_sel")
        self.canvas.delete("ann_handle")
        self._draw_ann_selection()

    def _draw_ann_selection(self) -> None:
        ann = self._sel_ann
        if ann is None or self.state not in (STATE_EDIT, STATE_LONG_PREVIEW):
            return
        box = annotation_bbox(ann)
        if box[2] > box[0] and box[3] > box[1]:
            cx0, cy0 = self._ann_point_to_canvas(box[0], box[1])
            cx1, cy1 = self._ann_point_to_canvas(box[2], box[3])
            self.canvas.create_rectangle(
                cx0, cy0, cx1, cy1,
                outline="#1e88e5", dash=(4, 3), tags="ann_sel"
            )
        r = max(4, ui.S(5))
        for hx, hy in self._annotation_handles(ann).values():
            chx, chy = self._ann_point_to_canvas(hx, hy)
            self.canvas.create_rectangle(
                chx - r,
                chy - r,
                chx + r,
                chy + r,
                fill="#ffffff",
                outline="#1e88e5",
                width=2,
                tags="ann_handle",
            )
        self.canvas.tag_raise("ann_sel")
        self.canvas.tag_raise("ann_handle")
        self.canvas.tag_raise("preview")

    # -------------------------------------------------------------- history
    def _snapshot(self) -> None:
        self.history = self.history[: self.history_index + 1]
        self.history.append(
            [
                Annotation(
                    item.kind,
                    list(item.points),
                    item.color,
                    item.width,
                    item.text,
                    item.font_size,
                    item.style,
                )
                for item in self.annotations
            ]
        )
        if len(self.history) > 100:
            self.history = self.history[-100:]
        self.history_index = len(self.history) - 1
        self._update_history()

    def _update_history(self) -> None:
        self.toolbar.set_history(
            self.history_index > 0,
            self.history_index < len(self.history) - 1,
        )

    def _undo(self) -> None:
        if self._text_entry is not None:
            self._commit_text()
        if self.history_index <= 0:
            return
        self.history_index -= 1
        self._sel_ann = None
        self._hover_ann = None
        self.annotations = [
            Annotation(
                item.kind,
                list(item.points),
                item.color,
                item.width,
                item.text,
                item.font_size,
                item.style,
            )
            for item in self.history[self.history_index]
        ]
        self._refresh()
        self._update_history()
        self.focus_canvas()

    def _redo(self) -> None:
        if self._text_entry is not None:
            self._commit_text()
        if self.history_index >= len(self.history) - 1:
            return
        self.history_index += 1
        self._sel_ann = None
        self._hover_ann = None
        self.annotations = [
            Annotation(
                item.kind,
                list(item.points),
                item.color,
                item.width,
                item.text,
                item.font_size,
                item.style,
            )
            for item in self.history[self.history_index]
        ]
        self._refresh()
        self._update_history()
        self.focus_canvas()

    def undo(self) -> None:
        self._undo()

    def redo(self) -> None:
        self._redo()

    def _undo_shortcut(self):
        if self._text_entry is not None:
            return None
        self._undo()
        return "break"

    def _redo_shortcut(self):
        if self._text_entry is not None:
            return None
        self._redo()
        return "break"

    # --------------------------------------------------------------- output
    def _final_image(self) -> Image.Image:
        if self.state == STATE_LONG_PREVIEW and self._long_image is not None:
            return render_annotations(self._long_image, self.annotations)
        sel = self.selection
        if sel is None:
            return self.shot.copy()
        x0, y0, x1, y1 = sel.box()
        if self._edit_base is not None:
            crop = self._edit_base_for_render().copy()
        else:
            crop = self.shot.crop((x0, y0, x1, y1))
        return render_annotations(crop, self.annotations, origin=(x0, y0))

    def _screen_bbox(self) -> tuple[int, int, int, int] | None:
        if self.selection is None:
            return None
        x0, y0, x1, y1 = self.selection.box()
        return self.vx + x0, self.vy + y0, self.vx + x1, self.vy + y1

    def confirm(self) -> None:
        if self.closed or self.state in (STATE_IDLE, STATE_SELECTING, STATE_LONG):
            return
        if self._text_entry is not None:
            self._commit_text()
        image = self._final_image()
        if ui.set_clipboard_image(image):
            self._finish("copied", image)
        else:
            messagebox.showerror(
                "复制失败",
                "剪贴板可能被其他程序占用，请重试。",
                parent=self.win,
            )

    def save(self) -> None:
        if self.closed or self.state in (STATE_IDLE, STATE_SELECTING, STATE_LONG):
            return
        if self._text_entry is not None:
            self._commit_text()
        image = self._final_image()
        name = f"秒取截图_{datetime.now():%Y%m%d_%H%M%S}.png"
        path = filedialog.asksaveasfilename(
            parent=self.win,
            title="保存截图",
            initialfile=name,
            defaultextension=".png",
            filetypes=[("PNG 图片", "*.png"), ("JPEG 图片", "*.jpg;*.jpeg")],
        )
        if not path:
            return
        try:
            if path.lower().endswith((".jpg", ".jpeg")):
                image.convert("RGB").save(path, quality=95)
            else:
                image.save(path)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("保存失败", str(exc), parent=self.win)
            return
        self._finish("saved", image)

    def pin(self) -> None:
        if self.closed or self.state in (STATE_IDLE, STATE_SELECTING, STATE_LONG):
            return
        if self._text_entry is not None:
            self._commit_text()
        image = self._final_image()
        on_edit = on_reopen = on_new_capture = None
        if self.on_pin_edit is not None:
            callback = self.on_pin_edit
            session = None
            if self.state == STATE_LONG_PREVIEW and self._long_image is not None:
                session = {
                    "kind": "long",
                    "long_image": self._long_image.copy(),
                    "annotations": _copy_annotations(self.annotations),
                }
            elif self.selection is not None:
                session_shot = self.shot
                if self._edit_base is not None:
                    session_shot = self.shot.copy()
                    session_shot.paste(
                        self._edit_base_for_render(),
                        (self.selection.x0, self.selection.y0),
                    )
                session = {
                    "kind": "crop",
                    "shot": session_shot,
                    "bbox": self._screen_bbox(),
                    "annotations": _copy_annotations(self.annotations),
                }
            if session is not None:
                if self.origin_session is not None:
                    session["origin"] = self.origin_session
                on_edit = (
                    lambda pin, s=session, cb=callback: cb(
                        "inplace",
                        s,
                        {
                            "rect": pin.image_screen_rect(),
                            "image": pin.image,
                        },
                    )
                )
                on_reopen = (
                    lambda pin, s=session, cb=callback: cb("original", s, None)
                )
                on_new_capture = (
                    lambda pin, cb=callback: cb("new", None, None)
                )
        initial_rect = self.pin_anchor
        if (
            initial_rect is not None
            and self.state != STATE_LONG_PREVIEW
            and self.selection is not None
        ):
            initial_rect = self._screen_bbox()
        if initial_rect is not None:
            x0, y0, x1, y1 = initial_rect
            initial_rect = (x0, y0, max(1, x1 - x0), max(1, y1 - y0))
        PinWindow(
            self.root,
            image,
            on_edit=on_edit,
            on_reopen=on_reopen,
            on_new_capture=on_new_capture,
            initial_rect=initial_rect,
        )
        log.info("pinned screenshot %sx%s", image.width, image.height)
        self._finish("pinned", image)

    def _save_shortcut(self):
        if self._text_entry is not None:
            return None
        self.save()
        return "break"

    def _longshot_shortcut(self):
        if self._text_entry is not None:
            return None
        self.longshot()
        return "break"

    def _on_enter(self, _event=None):
        if self._text_entry is not None:
            self._commit_text()
            return "break"
        self.confirm()
        return "break"

    def _on_ctrl_c(self, _event=None):
        if self._text_entry is not None:
            return None
        self.confirm()
        return "break"

    def _on_escape(self, _event=None):
        if self._text_entry is not None:
            self._cancel_text()
            return "break"
        if self._drawing:
            self._cancel_drawing()
            return "break"
        if self._long_active:
            self._cancel_longshot()
            return "break"
        self.close()
        return "break"

    # ------------------------------------------------------------------ OCR
    def extract_text(self) -> None:
        if self.closed or self.selection is None:
            return
        if self._panel is not None:
            self._panel.win.lift()
            return
        self._open_panel()

    def _open_panel(self, text: str | None = None) -> None:
        bbox = self._screen_bbox() or (0, 0, 0, 0)
        panel = OcrPanel(
            self.win,
            bbox,
            on_close=self._panel_closed,
            on_retry=self._ocr_selection,
            on_translate=self._translate_text,
        )
        self._panel = panel
        if text:
            panel.set_text(text, "")
        else:
            self._ocr_selection()

    def _panel_closed(self, panel) -> None:
        if self._panel is panel:
            self._panel = None
            self._ocr_token += 1
            self._translate_token += 1
            self.focus_canvas()

    def _close_panel(self) -> None:
        panel = self._panel
        self._panel = None
        self._ocr_token += 1
        self._translate_token += 1
        if panel is not None:
            panel.close()

    def _ocr_selection(self) -> None:
        if self.closed or self.selection is None:
            return
        panel = self._panel
        if panel is None:
            return
        self._ocr_token += 1
        token = self._ocr_token
        x0, y0, x1, y1 = self.selection.box()
        image = self.shot.crop((x0, y0, x1, y1)).copy()
        panel.set_status(
            "识别中…" if self.engine.ready else "正在加载 OCR 模型…"
        )
        threading.Thread(
            target=self._ocr_job,
            args=(token, image),
            daemon=True,
            name="overlay-ocr",
        ).start()

    def _ocr_job(self, token: int, image: Image.Image) -> None:
        try:
            text, elapsed, rows = self.engine.recognize(image)
            self._worker.put(("ocr", token, text, elapsed, rows, None))
        except Exception as exc:  # noqa: BLE001
            self._worker.put(("ocr", token, "", 0.0, 0, str(exc)))

    def _translate_text(self, text: str, target: str) -> None:
        url = (getattr(self.cfg, "translate_url", "") or "").strip()
        if not url:
            parent = self._panel.win if self._panel is not None else self.win
            messagebox.showinfo(
                "翻译服务未配置",
                "请在托盘菜单 → 设置中填写 LibreTranslate 兼容的服务地址。\n"
                "翻译会把识别文字发送到该服务；留空则完全离线。",
                parent=parent,
            )
            return
        key = getattr(self.cfg, "translate_key", "") or ""
        self._translate_token += 1
        token = self._translate_token
        if self._panel is not None:
            self._panel.set_status("翻译中…")
        threading.Thread(
            target=self._translate_job,
            args=(token, text, target, url, key),
            daemon=True,
            name="overlay-translate",
        ).start()

    def _translate_job(self, token, text, target, url, key) -> None:
        try:
            from .translate import translate

            result = translate(text, target, url, key)
            self._worker.put(("translate", token, result, None))
        except Exception as exc:  # noqa: BLE001
            self._worker.put(("translate", token, "", str(exc)))

    # --------------------------------------------------------------- redact
    def auto_redact(self) -> None:
        if self.closed or self.selection is None or self._redact_running:
            return
        self._redact_running = True
        x0, y0, x1, y1 = self.selection.box()
        image = self.shot.crop((x0, y0, x1, y1)).copy()
        self._show_toast("正在检测手机号/证件/银行卡/邮箱/人脸…")
        threading.Thread(
            target=self._redact_job,
            args=(image, (x0, y0)),
            daemon=True,
            name="overlay-redact",
        ).start()

    def _redact_job(self, image: Image.Image, origin: tuple[int, int]) -> None:
        try:
            from .redact import find_sensitive_boxes

            page = self.engine.analyze(image)
            boxes = find_sensitive_boxes(page, image)
            self._worker.put(("redact", boxes, origin, None))
        except Exception as exc:  # noqa: BLE001
            self._worker.put(("redact", [], origin, str(exc)))

    # -------------------------------------------------------------- longshot
    def longshot(self) -> None:
        if self.closed or self.selection is None or self._long_active:
            return
        if self.state not in (STATE_EDIT, STATE_DRAWING):
            return
        log.info(
            "longshot start excluded=%s bbox=%s",
            self._capture_excluded,
            self._screen_bbox(),
        )
        if self._text_entry is not None:
            self._commit_text()
        self._cancel_drawing()
        self._close_panel()
        self.toolbar.hide()
        self._hide_hint()
        self._long_active = True
        self._long_frames = []
        self._long_steps = []
        self._long_notches = 0.0
        with self._live_lock:
            self._live_stitcher = None
            self._live_pending = []
        self._long_last = None
        self._long_key_state = {VK_F8: False, VK_F9: False}
        self._long_tick_count = 0
        self._long_target_hwnd = None
        self._long_direction = 0
        self.state = STATE_LONG
        self._refresh()
        self._set_click_through(True)
        if not self._capture_excluded:
            self._long_hidden = True
            self.win.withdraw()
        self._long_preview_running = False
        self._long_preview_seq = 0
        self._long_preview_done_seq = 0
        self._long_preview_started = 0.0
        self._long_live_count = 0
        self._wheel_pending = False
        self._destroy_long_preview()
        self._show_long_hint()
        self._show_long_preview()
        self._start_wheel_lock()
        self._activate_selection_target()
        self.win.attributes("-topmost", True)
        self.win.lift()
        # The full-screen overlay is topmost; raise the floating windows after
        # it so the confirm buttons and the live preview stay visible.
        self._raise_long_windows()
        self._long_capture_tick()

    @staticmethod
    def _long_hint_text(count: int, direction: int = 0, notches: float = 0.0) -> str:
        wheel = f" · 滚轮 {notches:g} 格" if notches else ""
        if direction > 0:
            return f"方向已锁定：向上 ↑ · 已捕获 {count} 帧{wheel}"
        if direction < 0:
            return f"方向已锁定：向下 ↓ · 已捕获 {count} 帧{wheel}"
        return f"滚轮滚动 · 已捕获 {count} 帧{wheel}"

    def _show_long_hint(self) -> None:
        bbox = self._screen_bbox() or (0, 0, 0, 0)
        left, top, right, bottom = ui.work_area(bbox)
        width, height = ui.S(400), ui.S(42)
        x = bbox[0]
        y = bbox[3] + ui.S(12)
        if y + height > bottom:
            y = bbox[1] - height - ui.S(12)
        x = min(max(x, left + ui.S(8)), max(left + ui.S(8), right - width - ui.S(8)))
        y = min(max(y, top + ui.S(8)), max(top + ui.S(8), bottom - height - ui.S(8)))

        hint = tk.Toplevel(self.root)
        hint.overrideredirect(True)
        hint.attributes("-topmost", True)
        hint.title("滚动截图")
        hint.configure(bg="#111315")
        hint.geometry(f"{width}x{height}+{x}+{y}")
        frame = tk.Frame(hint, bg="#111315")
        frame.pack(fill="both", expand=True, padx=ui.S(8), pady=ui.S(4))
        self._long_label = tk.Label(
            frame,
            text=self._long_hint_text(0),
            bg="#111315",
            fg="#ffffff",
            font=ui.font(10),
            anchor="w",
        )
        self._long_label.pack(side="left", fill="x", expand=True)
        # Pack the green confirm button first so it sits at the outer edge.
        for text, command, color in (
            ("完成 (Enter)", self._finish_longshot, "#07c160"),
            ("取消 (Esc)", self._cancel_longshot, "#33373d"),
        ):
            tk.Button(
                frame,
                text=text,
                command=command,
                font=ui.font(10),
                bg=color,
                fg="#ffffff",
                activebackground="#4a4f57",
                activeforeground="#ffffff",
                relief="flat",
                bd=0,
                padx=ui.S(8),
                pady=ui.S(2),
                cursor="hand2",
                highlightthickness=0,
                takefocus=0,
            ).pack(side="right", padx=(ui.S(4), 0))
        hint.deiconify()
        hint.lift()
        self._long_hint = hint
        self._set_capture_excluded_window(hint)
        log.info("longshot hint shown at %s,%s", x, y)

    def _show_long_preview(self) -> None:
        """Top-most panel showing the live stitched long image."""
        bbox = self._screen_bbox() or (0, 0, 0, 0)
        left, top, right, bottom = ui.work_area(bbox)
        width, height = ui.S(212), min(ui.S(460), max(ui.S(260), bottom - top - ui.S(48)))
        gap = ui.S(10)
        x = bbox[2] + gap
        if x + width > right - ui.S(8):
            x = bbox[0] - gap - width
        if x < left + ui.S(8):
            x = max(left + ui.S(8), right - width - ui.S(8))
        y = min(
            max(bbox[1], top + ui.S(8)),
            max(top + ui.S(8), bottom - height - ui.S(8)),
        )

        win = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.title("实时拼接预览")
        win.configure(bg="#3a3c40")
        inner = tk.Frame(win, bg="#111315")
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        tk.Label(
            inner,
            text="实时拼接预览",
            bg="#111315",
            fg="#ffffff",
            font=ui.font(10, "bold"),
            anchor="w",
        ).pack(fill="x", padx=ui.S(8), pady=(ui.S(6), ui.S(2)))
        self._long_preview_image = tk.Label(
            inner,
            text="等待滚动…",
            bg="#0b0c0e",
            fg="#a8abb0",
            font=ui.font(10),
        )
        self._long_preview_image.pack(
            fill="both", expand=True, padx=ui.S(8), pady=ui.S(4)
        )
        self._long_preview_status = tk.Label(
            inner,
            text="0 帧",
            bg="#111315",
            fg="#a8abb0",
            font=ui.font(9),
            anchor="w",
        )
        self._long_preview_status.pack(
            fill="x", padx=ui.S(8), pady=(ui.S(2), ui.S(6))
        )
        self._long_preview_win = win
        self._long_preview_thumb_size = (
            max(ui.S(40), width - ui.S(18)),
            max(ui.S(60), height - ui.S(64)),
        )
        win.geometry(f"{width}x{height}+{x}+{y}")
        win.deiconify()
        win.lift()
        self._set_capture_excluded_window(win)
        log.info("longshot live preview panel at %s,%s %sx%s", x, y, width, height)

    def _raise_long_windows(self) -> None:
        # Preview first, hint last: the confirm buttons must stay on top even
        # when the target application itself is an always-on-top window.
        for win in (self._long_preview_win, self._long_hint):
            if win is None:
                continue
            try:
                win.attributes("-topmost", True)
                win.lift()
            except tk.TclError:
                pass

    def _destroy_long_preview(self) -> None:
        win = self._long_preview_win
        self._long_preview_win = None
        self._long_preview_image = None
        self._long_preview_status = None
        self._long_preview_photo = None
        if win is not None:
            try:
                win.destroy()
            except tk.TclError:
                pass

    def _start_wheel_lock(self) -> None:
        self._stop_wheel_lock()
        lock = _WheelLock(self)
        self._wheel_lock = lock
        lock.start()
        log.info("longshot wheel direction lock started")

    def _stop_wheel_lock(self) -> None:
        lock = self._wheel_lock
        self._wheel_lock = None
        if lock is not None:
            lock.stop()

    def _ordered_stitch_frames(self, frames, steps=None) -> Image.Image:
        """Stitch frames in scroll order; upward scrolls are flipped first."""
        from .longshot import stitch_frames

        if self._long_direction > 0:
            frames = [
                frame.transpose(Image.Transpose.FLIP_TOP_BOTTOM) for frame in frames
            ]
            return stitch_frames(frames, steps=steps).transpose(
                Image.Transpose.FLIP_TOP_BOTTOM
            )
        return stitch_frames(frames, steps=steps)

    def _schedule_live_preview(self) -> None:
        if not self._long_active or self._long_preview_win is None:
            return
        if self._long_preview_running or len(self._long_frames) < 2:
            return
        import time

        now = time.monotonic()
        if now - self._long_preview_started < 0.2:
            return
        self._long_preview_started = now
        self._long_preview_running = True
        self._long_preview_seq += 1
        threading.Thread(
            target=self._live_preview_job,
            args=(
                self._long_preview_seq,
                self._long_preview_thumb_size,
                self._long_direction,
            ),
            daemon=True,
            name="overlay-live-preview",
        ).start()

    def _live_preview_job(self, seq, size, direction) -> None:
        """Extend the preview canvas with the frames captured since last time.

        Re-stitching every frame on each update took seconds once a capture had
        a few dozen frames, so the preview lagged behind the scroll.  Keeping a
        :class:`LongStitcher` per capture makes each update cost one frame.
        """
        try:
            from .longshot import LongStitcher

            with self._live_lock:
                pending = self._live_pending
                self._live_pending = []
                stitcher = self._live_stitcher
            if stitcher is None:
                if not pending:
                    return
                stitcher = LongStitcher(pending[0][0].width)
                with self._live_lock:
                    self._live_stitcher = stitcher
            for frame, step in pending:
                if direction > 0:
                    frame = frame.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                stitcher.add_frame(frame, step)
            image = stitcher.image()
            if direction > 0:
                image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            thumb = image.copy()
            thumb.thumbnail(size, Image.Resampling.LANCZOS)
            self._worker.put(
                (
                    "long_live",
                    seq,
                    thumb,
                    image.width,
                    image.height,
                    stitcher.frames,
                    None,
                )
            )
        except Exception as exc:  # noqa: BLE001
            self._worker.put(("long_live", seq, None, 0, 0, 0, str(exc)))

    def _long_capture_tick(self) -> None:
        self._long_tick_job = None
        if not self._long_active or self.closed:
            return
        # Enter/F8 finish, Esc/F9 cancel.  Poll them globally because the
        # target window owns the keyboard during scrolling capture.
        finish_key = _key_down(VK_F8) or _key_down(VK_RETURN)
        cancel_key = _key_down(VK_F9) or _key_down(VK_ESCAPE)
        if finish_key and not self._long_key_state[VK_F8]:
            self._finish_longshot()
            return
        if cancel_key and not self._long_key_state[VK_F9]:
            self._cancel_longshot()
            return
        self._long_key_state[VK_F8] = finish_key
        self._long_key_state[VK_F9] = cancel_key

        # Sample the finish/cancel keys often (50 ms) but only grab a frame
        # every fifth tick, so a quick F8/F9 tap is not missed.
        # Grab every 150 ms, or immediately after a wheel notch, so a fast
        # flick cannot jump further than the frame height between captures.
        capture = self._long_tick_count % 3 == 0 or self._wheel_pending
        self._long_tick_count += 1
        if capture:
            self._wheel_pending = False
            frame = self._grab_frame()
            if frame is not None:
                self._show_live_frame(frame)
                duplicate = False
                if self._long_last is not None:
                    import numpy as np

                    a = np.asarray(self._long_last, dtype=np.int16)
                    b = np.asarray(frame, dtype=np.int16)
                    if a.shape == b.shape:
                        duplicate = float(np.abs(a - b).mean()) < 0.8
                if not duplicate:
                    # Notches since the previous kept frame: identical captures
                    # while the page is still animating accumulate into this one.
                    step = self._long_notches if self._long_frames else 0.0
                    self._long_frames.append(frame)
                    self._long_steps.append(step)
                    self._long_notches = 0.0
                    self._long_last = frame
                    with self._live_lock:
                        self._live_pending.append((frame, step))
                    if self._long_label is not None:
                        try:
                            total_notches = sum(self._long_steps) + self._long_notches
                            self._long_label.configure(
                                text=self._long_hint_text(
                                    len(self._long_frames),
                                    self._long_direction,
                                    total_notches,
                                )
                            )
                        except tk.TclError:
                            pass
                    self._schedule_live_preview()
            if self._long_tick_count % 20 == 0:
                self._raise_long_windows()
        if len(self._long_frames) >= 120:
            self._finish_longshot()
            return
        self._long_tick_job = self.win.after(50, self._long_capture_tick)

    def _show_live_frame(self, frame: Image.Image) -> None:
        """Update the bright selection hole with the live scrolled content."""
        if self.closed or self.state != STATE_LONG or self.selection is None:
            return
        try:
            self._photo_sel = ImageTk.PhotoImage(frame)
            self.canvas.itemconfigure(
                self._selection_item, image=self._photo_sel, state="normal"
            )
            sel = self.selection
            self.canvas.coords(self._selection_item, sel.x0, sel.y0)
            for item in (
                self._border,
                *self._handles,
                self._badge_bg,
                self._badge_text,
                self._readout_bg,
                self._readout_text,
            ):
                self.canvas.tag_raise(item)
        except tk.TclError:
            pass

    def _grab_frame(self) -> Image.Image | None:
        bbox = self._screen_bbox()
        if bbox is None:
            return None
        try:
            return ImageGrab.grab(bbox=bbox, all_screens=True).convert("RGB")
        except Exception:
            return None

    def _finish_longshot(self) -> None:
        if not self._long_active:
            return
        self._long_active = False
        self._stop_wheel_lock()
        if self._long_tick_job is not None:
            try:
                self.win.after_cancel(self._long_tick_job)
            except tk.TclError:
                pass
            self._long_tick_job = None
        frames = self._long_frames
        steps = self._long_steps
        self._long_frames = []
        self._long_steps = []
        with self._live_lock:
            self._live_stitcher = None
            self._live_pending = []
        log.info(
            "longshot finish frames=%s notches=%.1f",
            len(frames),
            float(sum(steps)),
        )
        if len(frames) >= 2:
            self._show_progress("正在拼接长图，请稍候…")
        self._long_preview_running = False
        self._destroy_long_hint()
        self._destroy_long_preview()
        self._restore_after_long()
        if len(frames) < 2:
            self._hide_progress()
            self.state = STATE_EDIT
            self._refresh()
            self._show_toast("未捕获到滚动内容")
            return
        self._long_stitching = True
        self.state = STATE_LONG
        threading.Thread(
            target=self._stitch_job,
            args=(list(frames), list(steps)),
            daemon=True,
            name="overlay-stitch",
        ).start()

    def _stitch_job(self, frames, steps=None) -> None:
        try:
            import time

            started = time.perf_counter()
            image = self._ordered_stitch_frames(frames, steps)
            log.info(
                "longshot stitched %sx%s in %.2fs",
                image.width,
                image.height,
                time.perf_counter() - started,
            )
            self._worker.put(("long", image, None))
        except Exception as exc:  # noqa: BLE001
            self._worker.put(("long", None, str(exc)))

    def _cancel_longshot(self) -> None:
        if not self._long_active:
            return
        log.info("longshot cancelled")
        self._long_active = False
        self._stop_wheel_lock()
        if self._long_tick_job is not None:
            try:
                self.win.after_cancel(self._long_tick_job)
            except tk.TclError:
                pass
            self._long_tick_job = None
        self._long_preview_running = False
        with self._live_lock:
            self._live_stitcher = None
            self._live_pending = []
        self._long_frames = []
        self._long_steps = []
        self._destroy_long_hint()
        self._destroy_long_preview()
        self._restore_after_long()
        self.state = STATE_EDIT
        self._refresh()
        self._show_toolbar()
        self._show_toast("已取消滚动截图")
        self.focus_canvas()

    def _bring_to_front(self) -> None:
        """Take the OS foreground back from the window that was scrolling."""
        try:
            user32 = ctypes.windll.user32
            user32.BringWindowToTop.argtypes = [wintypes.HWND]
            user32.SetForegroundWindow.argtypes = [wintypes.HWND]

            hwnd = _root_hwnd(self.win)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        except Exception:
            log.debug("could not take the foreground", exc_info=True)
        try:
            self.win.focus_force()
            self.canvas.focus_set()
        except tk.TclError:
            pass

    def _restore_after_long(self) -> None:
        self._set_click_through(False)
        if self._long_hidden:
            self._long_hidden = False
            try:
                self.win.deiconify()
            except tk.TclError:
                pass
        try:
            self.win.lift()
        except tk.TclError:
            pass
        self._bring_to_front()

    def _destroy_long_hint(self) -> None:
        hint = self._long_hint
        self._long_hint = None
        self._long_label = None
        if hint is not None:
            try:
                hint.destroy()
            except tk.TclError:
                pass

    def _enter_long_preview(
        self, image: Image.Image, initial_annotations=None
    ) -> None:
        self._hide_progress()
        self._long_image = image.convert("RGB")
        if initial_annotations:
            self.annotations = _copy_annotations(initial_annotations)
            self.history = [_copy_annotations(initial_annotations)]
        else:
            self.annotations = []
            self.history = [[]]
        self.history_index = 0
        left, top, right, bottom = ui.work_area(self._screen_bbox() or (0, 0, 0, 0))
        max_w = max(ui.S(200), (right - left) - ui.S(80))
        max_h = max(ui.S(160), (bottom - top) - ui.S(140))
        self._long_scale = min(1.0, max_w / image.width)
        display_w = max(1, int(image.width * self._long_scale))
        display_h = max(1, int(image.height * self._long_scale))
        self._long_view_h = min(display_h, max_h)
        self._long_scroll = 0
        self._long_photo = None
        self._long_offset = (
            left + ((right - left) - display_w) // 2,
            top + ((bottom - top) - self._long_view_h) // 2,
        )
        log.info(
            "long preview entered %sx%s scale=%.3f offset=%s",
            image.width,
            image.height,
            self._long_scale,
            self._long_offset,
        )
        self.state = STATE_LONG_PREVIEW
        self.toolbar.set_tool(None)
        self.toolbar.set_long_preview(True)
        self.toolbar.set_history(False, False)
        self._refresh()
        hint = " · 滚轮查看，可用工具条标注" if display_h > self._long_view_h else " · 可用工具条标注"
        self._show_toast(
            f"长图已生成：{image.width} × {image.height} 像素{hint}",
            3500,
        )
        self._bring_to_front()

    def _rebuild_long_base(self) -> None:
        """Rescale the long image with its annotations baked in."""
        if self._long_image is None:
            return
        image = self._long_image
        if self.annotations:
            image = render_annotations(image, self.annotations)
        self._long_base = image.resize(
            (
                max(1, int(image.width * self._long_scale)),
                max(1, int(image.height * self._long_scale)),
            ),
            Image.Resampling.LANCZOS,
        )

    def _long_view_rect(self) -> tuple[float, float, float, float]:
        ox, oy = self._long_offset
        width = self._long_base.width if self._long_base is not None else 0
        return ox, oy, ox + width, oy + self._long_view_h

    def _long_view_contains(self, x: float, y: float) -> bool:
        left, top, right, bottom = self._long_view_rect()
        return left <= x <= right and top <= y <= bottom

    def _clamp_to_long_view(self, x: float, y: float) -> tuple[float, float]:
        left, top, right, bottom = self._long_view_rect()
        return (
            min(max(float(x), left), max(left, right - 1)),
            min(max(float(y), top), max(top, bottom - 1)),
        )

    def _to_long_annotation(self, ann: Annotation) -> Annotation:
        """Convert canvas-space annotation into long-image pixels."""
        scale = max(0.01, self._long_scale)
        ox, oy = self._long_offset
        points = [
            ((px - ox) / scale, (py - oy + self._long_scroll) / scale)
            for px, py in ann.points
        ]
        return Annotation(
            ann.kind,
            points,
            ann.color,
            max(1, int(round(ann.width / scale))),
            ann.text,
            max(8, int(round(ann.font_size / scale))),
            ann.style,
        )

    def _refresh_long(self) -> None:
        if self._long_base is None:
            return
        max_scroll = max(0, self._long_base.height - self._long_view_h)
        self._long_scroll = min(max(0, self._long_scroll), max_scroll)
        visible = self._long_base.crop(
            (
                0,
                self._long_scroll,
                self._long_base.width,
                self._long_scroll + self._long_view_h,
            )
        )
        self._long_photo = ImageTk.PhotoImage(visible)
        self.canvas.itemconfigure(
            self._selection_item, image=self._long_photo, state="normal"
        )
        x, y = self._long_offset
        self.canvas.coords(self._selection_item, x, y)
        for item in (
            self._border,
            *self._handles,
            self._badge_bg,
            self._badge_text,
            self._readout_bg,
            self._readout_text,
        ):
            self.canvas.itemconfigure(item, state="hidden")
        self.canvas.tag_raise(self._selection_item)
        bounds = SelectionRect(
            x,
            y,
            x + int(self._long_base.width),
            y + int(self._long_view_h),
        )
        self.toolbar.place_for(
            bounds, self.vw, self.vh, self._toolbar_work_bounds()
        )
        self._draw_ann_selection()

    # --------------------------------------------------------------- helpers
    def _show_toast(self, text: str, duration: int = 2200) -> None:
        if self.closed:
            return
        if self._toast_job is not None:
            try:
                self.win.after_cancel(self._toast_job)
            except tk.TclError:
                pass
            self._toast_job = None
        self.canvas.itemconfigure(self._toast_text, text=text, state="normal")
        bbox = self.canvas.bbox(self._toast_text)
        if not bbox:
            return
        width = bbox[2] - bbox[0] + ui.S(20)
        height = bbox[3] - bbox[1] + ui.S(10)
        x = (self.vw - width) // 2
        y = ui.S(18)
        points = ui.round_rect_points(x, y, x + width, y + height, ui.S(7))
        self.canvas.coords(self._toast_bg, *points)
        self.canvas.itemconfigure(self._toast_bg, state="normal")
        self.canvas.coords(self._toast_text, x + ui.S(10), y + ui.S(5))
        self.canvas.tag_raise(self._toast_bg)
        self.canvas.tag_raise(self._toast_text)
        self._toast_job = self.win.after(duration, self._hide_toast)

    def _hide_toast(self) -> None:
        self._toast_job = None
        try:
            self.canvas.itemconfigure(self._toast_bg, state="hidden")
            self.canvas.itemconfigure(self._toast_text, state="hidden")
        except tk.TclError:
            pass

    def _show_progress(self, text: str) -> None:
        if self.closed:
            return
        self.canvas.itemconfigure(self._progress_text, text=text, state="normal")
        bbox = self.canvas.bbox(self._progress_text)
        if not bbox:
            return
        width = bbox[2] - bbox[0] + ui.S(44)
        height = bbox[3] - bbox[1] + ui.S(28)
        x = (self.vw - width) // 2
        y = (self.vh - height) // 2
        points = ui.round_rect_points(x, y, x + width, y + height, ui.S(9))
        self.canvas.coords(self._progress_bg, *points)
        self.canvas.itemconfigure(self._progress_bg, state="normal")
        self.canvas.coords(self._progress_text, self.vw // 2, self.vh // 2)
        self.canvas.tag_raise(self._progress_bg)
        self.canvas.tag_raise(self._progress_text)

    def _hide_progress(self) -> None:
        try:
            self.canvas.itemconfigure(self._progress_bg, state="hidden")
            self.canvas.itemconfigure(self._progress_text, state="hidden")
        except tk.TclError:
            pass

    def _set_capture_excluded(self) -> None:
        if self._set_capture_excluded_window(self.win):
            self._capture_excluded = True

    def _set_capture_excluded_window(self, window: tk.Misc) -> bool:
        try:
            user32 = ctypes.windll.user32
            user32.SetWindowDisplayAffinity.argtypes = [
                wintypes.HWND,
                wintypes.DWORD,
            ]
            user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
            hwnd = _root_hwnd(window)
            return bool(user32.SetWindowDisplayAffinity(hwnd, 0x11))
        except Exception:
            return False

    def _activate_selection_target(self) -> None:
        """Focus the window inside the selection, not the layer under the cursor."""
        sel = self.selection
        if sel is None:
            return
        try:
            user32 = ctypes.windll.user32
            user32.WindowFromPoint.argtypes = [wintypes.POINT]
            user32.WindowFromPoint.restype = wintypes.HWND
            user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
            user32.GetAncestor.restype = wintypes.HWND
            point = wintypes.POINT(
                self.vx + (sel.x0 + sel.x1) // 2,
                self.vy + (sel.y0 + sel.y1) // 2,
            )
            hwnd = user32.WindowFromPoint(point)
            if not hwnd:
                return
            target = user32.GetAncestor(hwnd, 2)
            if not target or int(target) == _root_hwnd(self.win):
                return
            user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.ShowWindow.restype = wintypes.BOOL
            user32.SetForegroundWindow.argtypes = [wintypes.HWND]
            user32.SetForegroundWindow.restype = wintypes.BOOL
            user32.GetForegroundWindow.restype = wintypes.HWND
            user32.ShowWindow(target, 9)  # SW_RESTORE
            user32.SetForegroundWindow(target)
            if int(user32.GetForegroundWindow() or 0) != int(target):
                # SetForegroundWindow can be refused while another app owns the
                # foreground; this legacy switch bypasses that restriction.
                try:
                    user32.SwitchToThisWindow.argtypes = [
                        wintypes.HWND,
                        wintypes.BOOL,
                    ]
                    user32.SwitchToThisWindow(target, True)
                except Exception:
                    log.debug("SwitchToThisWindow unavailable", exc_info=True)
            active = int(user32.GetForegroundWindow() or 0)
            self._long_target_hwnd = int(target)
            log.info(
                "longshot target activated target=%s foreground=%s bbox=%s",
                int(target),
                active,
                self._screen_bbox(),
            )
        except Exception:
            log.debug("could not activate the selected window", exc_info=True)

    def _set_click_through(self, enabled: bool) -> None:
        try:
            user32 = ctypes.windll.user32
            user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.GetWindowLongPtrW.restype = ctypes.c_longlong
            user32.SetWindowLongPtrW.argtypes = [
                wintypes.HWND,
                ctypes.c_int,
                ctypes.c_longlong,
            ]
            user32.SetWindowLongPtrW.restype = ctypes.c_longlong
            user32.SetLayeredWindowAttributes.argtypes = [
                wintypes.HWND,
                wintypes.COLORREF,
                wintypes.BYTE,
                wintypes.DWORD,
            ]
            user32.SetLayeredWindowAttributes.restype = wintypes.BOOL
            hwnd = _root_hwnd(self.win)
            gwl_exstyle = -20
            ws_ex_layered = 0x00080000
            ws_ex_transparent = 0x00000020
            if enabled:
                if self._orig_exstyle is None:
                    self._orig_exstyle = int(
                        user32.GetWindowLongPtrW(hwnd, gwl_exstyle)
                    )
                style = self._orig_exstyle | ws_ex_layered | ws_ex_transparent
                user32.SetWindowLongPtrW(hwnd, gwl_exstyle, style)
                user32.SetLayeredWindowAttributes(hwnd, 0, 255, 0x2)
            elif self._orig_exstyle is not None:
                user32.SetWindowLongPtrW(
                    hwnd, gwl_exstyle, int(self._orig_exstyle)
                )
                self._orig_exstyle = None
        except Exception:
            log.debug("click-through unavailable", exc_info=True)

    # ---------------------------------------------------------------- worker
    def _poll_worker(self) -> None:
        if self.closed:
            return
        try:
            while True:
                event = self._worker.get_nowait()
                kind = event[0]
                if kind == "ocr":
                    _, token, text, elapsed, rows, error = event
                    if token != self._ocr_token or self._panel is None:
                        continue
                    if error:
                        self._panel.set_status("识别失败")
                        messagebox.showerror(
                            "识别失败", error, parent=self._panel.win
                        )
                    else:
                        self._panel.set_text(
                            text, f"{rows} 行 · {elapsed / 1000:.2f} 秒"
                        )
                elif kind == "redact":
                    _, boxes, origin, error = event
                    self._redact_running = False
                    if error:
                        messagebox.showerror(
                            "一键打码失败", error, parent=self.win
                        )
                        self._show_toast("一键打码失败")
                        continue
                    if not boxes:
                        self._show_toast("未发现可自动打码的号码/证件/邮箱/人脸")
                        continue
                    ox, oy = origin
                    for item in boxes:
                        box = getattr(item, "box", item)
                        x0, y0, x1, y1 = box
                        self.annotations.append(
                            Annotation(
                                "mosaic",
                                [
                                    (ox + x0, oy + y0),
                                    (ox + x1, oy + y1),
                                ],
                                self.color,
                                self.line_width,
                                style=self.mosaic_style,
                            )
                        )
                    self._snapshot()
                    self._refresh()
                    self._show_toast(f"已自动打码 {len(boxes)} 处")
                elif kind == "translate":
                    _, token, text, error = event
                    if token != self._translate_token:
                        continue
                    if error:
                        if self._panel is not None:
                            self._panel.set_status("翻译失败")
                        messagebox.showerror(
                            "翻译失败",
                            error,
                            parent=self._panel.win if self._panel else self.win,
                        )
                    else:
                        if self._panel is not None:
                            self._panel.set_status("翻译完成")
                        TranslateWindow(self.win, text)
                elif kind == "long":
                    _, image, error = event
                    self._long_stitching = False
                    self._hide_progress()
                    if self.closed:
                        continue
                    if error or image is None:
                        self.state = STATE_EDIT
                        self._refresh()
                        self._show_toolbar()
                        messagebox.showerror(
                            "长截图失败",
                            error or "没有可拼接的内容",
                            parent=self.win,
                        )
                        continue
                    self._enter_long_preview(image)
                elif kind == "long_live":
                    _, seq, thumb, width, height, count, error = event
                    self._long_preview_running = False
                    if (
                        not self._long_active
                        or self._long_preview_win is None
                        or thumb is None
                        or seq < self._long_preview_done_seq
                    ):
                        if error:
                            log.debug("longshot live preview failed: %s", error)
                        continue
                    self._long_preview_done_seq = seq
                    self._long_preview_photo = ImageTk.PhotoImage(thumb)
                    self._long_preview_image.configure(
                        image=self._long_preview_photo, text=""
                    )
                    self._long_preview_status.configure(
                        text=f"{count} 帧 · 长图 {width} × {height} px"
                    )
                    self._long_live_count += 1
                    if self._long_live_count == 1 or self._long_live_count % 10 == 0:
                        log.info(
                            "longshot live preview #%s %sx%s frames=%s",
                            self._long_live_count,
                            width,
                            height,
                            count,
                        )
                elif kind == "long_dir":
                    _, direction, _ = event
                    if self._long_label is not None:
                        try:
                            total_notches = (
                                sum(self._long_steps) + self._long_notches
                            )
                            self._long_label.configure(
                                text=self._long_hint_text(
                                    len(self._long_frames),
                                    direction,
                                    total_notches,
                                )
                            )
                        except tk.TclError:
                            pass
                    log.info("longshot scroll direction locked dir=%s", direction)
        except queue.Empty:
            pass
        self._poll_job = self.win.after(80, self._poll_worker)

    # ------------------------------------------------------------------ mode
    def _handoff(self) -> None:
        sel = self.selection
        if sel is None:
            self.close()
            return
        crop = self.shot.crop(sel.box())
        if self.mode == "copy":
            if ui.set_clipboard_image(crop):
                self._finish("copied", crop)
            else:
                self._finish("copy_failed", crop)
        else:
            self._finish("ocr", crop)

    def _enter_edit(self, initial_text: str = "") -> None:
        if self.mode != "wechat" or self.selection is None:
            return
        self.state = STATE_EDIT
        self._hide_hint()
        self.toolbar.set_tool(self.tool)
        self._show_toolbar()
        self._refresh()
        self._update_history()
        self.focus_canvas()
        if initial_text.strip():
            self.win.after(120, lambda: self._open_initial_text(initial_text))

    def _open_initial_text(self, text: str) -> None:
        if self.closed or self._panel is not None:
            return
        self._open_panel(text)

    # ----------------------------------------------------------------- close
    def _finish(self, action: str, image: Image.Image | None) -> None:
        if self.closed:
            return
        self.closed = True
        bbox = self._screen_bbox()
        shot = self.shot
        log.info("overlay finished action=%s", action)
        for attr in ("_poll_job", "_refresh_job", "_long_tick_job", "_toast_job"):
            job = getattr(self, attr, None)
            if job is not None:
                try:
                    self.win.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
        self._long_active = False
        self._long_preview_running = False
        self._stop_wheel_lock()
        self._destroy_long_hint()
        self._destroy_long_preview()
        panel = self._panel
        self._panel = None
        if panel is not None:
            panel.close()
        if self._text_entry is not None:
            try:
                self._text_entry.destroy()
            except tk.TclError:
                pass
            self._text_entry = None
        try:
            self.toolbar.destroy()
        except tk.TclError:
            pass
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.on_done is not None:
            try:
                self.on_done(action, image, bbox, shot)
            except Exception:
                log.exception("capture overlay callback failed")

    def close(self) -> None:
        self._finish("closed", None)

    def cancel(self) -> None:
        self.close()


