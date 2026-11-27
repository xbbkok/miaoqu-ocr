"""Full-screen region selection overlay, in the spirit of Tianruo OCR.

The screenshot is taken first, dimmed, and shown edge to edge.  Dragging cuts a
bright hole in the dimming, with a border, corner handles and a size badge.
"""

from __future__ import annotations

import ctypes
import logging
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageEnhance, ImageGrab, ImageTk

from . import ui

log = logging.getLogger("miaoqu_ocr.capture")


def virtual_screen() -> tuple[int, int, int, int]:
    user32 = ctypes.windll.user32
    return (
        user32.GetSystemMetrics(76),  # SM_XVIRTUALSCREEN
        user32.GetSystemMetrics(77),  # SM_YVIRTUALSCREEN
        user32.GetSystemMetrics(78),  # SM_CXVIRTUALSCREEN
        user32.GetSystemMetrics(79),  # SM_CYVIRTUALSCREEN
    )


class RegionSelector:
    def __init__(self, root: tk.Misc, on_done):
        self.root = root
        self.on_done = on_done
        self.closed = False
        self.vx, self.vy, self.vw, self.vh = virtual_screen()
        if self.vw <= 0 or self.vh <= 0:
            raise RuntimeError("无法获取屏幕尺寸")

        self.shot = ImageGrab.grab(all_screens=True).convert("RGB")
        if self.shot.size != (self.vw, self.vh):
            self.shot = self.shot.resize((self.vw, self.vh), Image.LANCZOS)
        self.dimmed = ImageEnhance.Brightness(self.shot).enhance(0.42)

        self._start: tuple[int, int] | None = None
        self._pending: tuple[int, int] | None = None
        self._dragging = False
        self._job = None
        self._selection_photo = None
        self._badge_font = tkfont.Font(font=ui.font(12, "bold"))

        self._build()

    # ---------------------------------------------------------------- window
    def _build(self) -> None:
        self.win = tk.Toplevel(self.root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="#000000")

        self.canvas = tk.Canvas(
            self.win,
            width=self.vw,
            height=self.vh,
            bg="#000000",
            highlightthickness=0,
            bd=0,
            cursor="crosshair",
        )
        self.canvas.pack(fill="both", expand=True)

        self._dim_photo = ImageTk.PhotoImage(self.dimmed)
        self.canvas.create_image(0, 0, image=self._dim_photo, anchor="nw")

        self._selection_item = self.canvas.create_image(
            0, 0, anchor="nw", state="hidden"
        )
        self._border = self.canvas.create_rectangle(
            0,
            0,
            0,
            0,
            outline="#4c8dff",
            width=max(1, ui.S(2)),
            state="hidden",
        )
        self._handles = [
            self.canvas.create_rectangle(
                0, 0, 0, 0, fill="#ffffff", outline="#4c8dff", state="hidden"
            )
            for _ in range(4)
        ]

        # Size badge (pill + text), drawn above the selection.
        self._badge_bg = ui.round_rect(
            self.canvas, 0, 0, 0, 0, ui.S(7), fill="#0b0e14", outline="", state="hidden"
        )
        self._badge_text = self.canvas.create_text(
            0,
            0,
            text="",
            fill="#ffffff",
            font=ui.font(12, "bold"),
            anchor="nw",
            state="hidden",
        )

        # Hint pill, always on top.
        hint = "拖动鼠标框选区域     Esc / 右键取消"
        hint_x, hint_y = self.vw // 2, ui.S(46)
        hint_text = self.canvas.create_text(
            hint_x, hint_y, text=hint, fill="#ffffff", font=ui.font(15)
        )
        x0, y0, x1, y1 = self.canvas.bbox(hint_text)
        pad_x, pad_y = ui.S(20), ui.S(9)
        self._hint_bg = ui.round_rect(
            self.canvas,
            x0 - pad_x,
            y0 - pad_y,
            x1 + pad_x,
            y1 + pad_y,
            ui.S(10),
            fill="#0b0e14",
            outline="",
        )
        self.canvas.tag_raise(hint_text, self._hint_bg)
        self._hint_text = hint_text

        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Button-3>", self._cancel_event)
        self.win.bind("<Button-3>", self._cancel_event)
        self.win.bind("<Escape>", self._cancel_event)

        self.win.geometry(f"{self.vw}x{self.vh}+0+0")
        self.win.deiconify()
        self.win.update_idletasks()
        ui.set_window_rect(
            self.win, self.vx, self.vy, self.vw, self.vh, topmost=True, show=True
        )
        self.win.lift()
        self.win.focus_force()
        self.canvas.focus_set()

    # ---------------------------------------------------------------- events
    def _point(self, x: int, y: int) -> tuple[int, int]:
        return (
            min(max(int(x), 0), max(0, self.vw - 1)),
            min(max(int(y), 0), max(0, self.vh - 1)),
        )

    def _press(self, event) -> None:
        self._start = self._point(event.x, event.y)
        self._pending = self._start
        self._dragging = True
        self._redraw()

    def _motion(self, event) -> None:
        if not self._dragging:
            return
        self._pending = self._point(event.x, event.y)
        if self._job is None:
            self._job = self.win.after(16, self._redraw)

    def _release(self, event) -> None:
        if not self._dragging:
            return
        self._dragging = False
        if self._job is not None:
            try:
                self.win.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        self._pending = self._point(event.x, event.y)
        rect = self._rect()
        if rect is None:
            self._finish(None, None)
            return
        x0, y0, x1, y1 = rect
        if x1 - x0 < 6 or y1 - y0 < 6:
            self._finish(None, None)
            return
        crop = self.shot.crop(rect)
        bbox = (self.vx + x0, self.vy + y0, self.vx + x1, self.vy + y1)
        log.info("capture bbox=%s", bbox)
        self._finish(crop, bbox)

    def _cancel_event(self, _event=None) -> None:
        self._finish(None, None)

    def cancel(self) -> None:
        self._finish(None, None)

    # --------------------------------------------------------------- drawing
    def _rect(self) -> tuple[int, int, int, int] | None:
        if self._start is None or self._pending is None:
            return None
        x0 = min(self._start[0], self._pending[0])
        y0 = min(self._start[1], self._pending[1])
        x1 = max(self._start[0], self._pending[0])
        y1 = max(self._start[1], self._pending[1])
        return x0, y0, x1, y1

    def _redraw(self) -> None:
        self._job = None
        if not self._dragging:
            return
        rect = self._rect()
        if rect is None:
            return
        x0, y0, x1, y1 = rect
        if x1 - x0 < 2 or y1 - y0 < 2:
            self._hide_selection()
            return

        self._selection_photo = ImageTk.PhotoImage(
            self.shot.crop((x0, y0, x1, y1))
        )
        self.canvas.itemconfigure(
            self._selection_item, image=self._selection_photo, state="normal"
        )
        self.canvas.coords(self._selection_item, x0, y0)

        self.canvas.coords(self._border, x0, y0, x1, y1)
        self.canvas.itemconfigure(self._border, state="normal")

        size = max(2, ui.S(6))
        for item, (hx, hy) in zip(
            self._handles,
            ((x0, y0), (x1, y0), (x0, y1), (x1, y1)),
        ):
            self.canvas.coords(
                item, hx - size // 2, hy - size // 2, hx + size // 2, hy + size // 2
            )
            self.canvas.itemconfigure(item, state="normal")

        self._draw_badge(x0, y0, x1, y1)

    def _hide_selection(self) -> None:
        for item in (self._selection_item, self._border, *self._handles):
            self.canvas.itemconfigure(item, state="hidden")
        for item in (self._badge_bg, self._badge_text):
            self.canvas.itemconfigure(item, state="hidden")

    def _draw_badge(self, x0: int, y0: int, x1: int, y1: int) -> None:
        label = f"{x1 - x0} × {y1 - y0}"
        self.canvas.itemconfigure(self._badge_text, text=label, state="normal")
        width = self._badge_font.measure(label) + ui.S(16)
        height = self._badge_font.metrics("linespace") + ui.S(8)
        bx = x1 - width - ui.S(8)
        by = y1 - height - ui.S(8)
        if bx < x0 + ui.S(2):
            bx = x1 + ui.S(4)
            by = y1 + ui.S(4)
        bx = min(max(bx, 0), max(0, self.vw - width))
        by = min(max(by, 0), max(0, self.vh - height))
        self.canvas.coords(
            self._badge_bg, *ui.round_rect_points(bx, by, bx + width, by + height, ui.S(7))
        )
        self.canvas.itemconfigure(self._badge_bg, state="normal")
        self.canvas.coords(self._badge_text, bx + ui.S(8), by + ui.S(4))
        self.canvas.tag_raise(self._badge_bg, self._selection_item)
        self.canvas.tag_raise(self._badge_text, self._badge_bg)
        self.canvas.tag_raise(self._hint_bg)
        self.canvas.tag_raise(self._hint_text)

    # ----------------------------------------------------------------- close
    def _finish(self, image: Image.Image | None, bbox: tuple | None) -> None:
        if self.closed:
            return
        self.closed = True
        if self._job is not None:
            try:
                self.win.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.on_done(image, bbox)
