"""Floating panels used by the screenshot overlay.

PinWindow keeps a finished screenshot on top of other windows; OcrPanel shows
extracted text next to the selection; TranslateWindow shows an optional
translation.  All three are deliberately plain Toplevels so the full-screen
overlay can stay interactive underneath.
"""

from __future__ import annotations

import logging
import re
import tkinter as tk

from PIL import Image, ImageTk

from . import ui
from .icons import icon_photo

log = logging.getLogger("miaoqu_ocr.panels")

_LANGS = {
    "中文": "zh",
    "English": "en",
    "日本語": "ja",
    "한국어": "ko",
}


class PinWindow:
    """An always-on-top screenshot preview.

    The image can be dragged around, resized proportionally from any edge or
    corner, re-opened in the annotation editor (hover button, double-click or
    context menu) and dismissed with the hover button, context menu or
    Escape.
    """

    BORDER = 0
    _CURSORS = {
        "nw": "size_nw_se",
        "se": "size_nw_se",
        "ne": "size_ne_sw",
        "sw": "size_ne_sw",
        "n": "size_ns",
        "s": "size_ns",
        "e": "size_we",
        "w": "size_we",
    }

    def __init__(
        self,
        root: tk.Misc,
        image: Image.Image,
        on_edit=None,
        on_reopen=None,
        on_new_capture=None,
        initial_rect=None,
    ):
        self.root = root
        self.image = image.convert("RGB")
        self.on_edit = on_edit
        self.on_reopen = on_reopen
        self.on_new_capture = on_new_capture
        self.closed = False
        self.screen_w = root.winfo_screenwidth()
        self.screen_h = root.winfo_screenheight()
        scale = min(
            1.0,
            self.screen_w * 0.7 / self.image.width,
            self.screen_h * 0.7 / self.image.height,
        )
        self._disp_w = max(1, int(self.image.width * scale))
        self._disp_h = max(1, int(self.image.height * scale))
        self._x = max(0, (self.screen_w - self._disp_w) // 2)
        self._y = max(0, (self.screen_h - self._disp_h) // 2)
        if initial_rect is not None:
            try:
                ix, iy, iw, ih = (int(value) for value in initial_rect)
                self._disp_w = max(1, min(iw, self.screen_w))
                self._disp_h = max(1, min(ih, self.screen_h))
                self._x = max(0, ix - self.BORDER)
                self._y = max(0, iy - self.BORDER)
                self._x = min(self._x, max(0, self.screen_w - self._disp_w - 2 * self.BORDER))
                self._y = min(self._y, max(0, self.screen_h - self._disp_h - 2 * self.BORDER))
            except Exception:
                pass
        self._photo = None
        self._render_job = None
        self._render_fast = False
        self._drag = None
        self._resize = None
        self._right_drag = None
        self._right_moved = False
        self._menu = None
        self._controls_visible = False

        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="#111111")

        self.canvas = tk.Canvas(
            self.win,
            bg="#111111",
            highlightthickness=0,
            bd=0,
            cursor="fleur",
        )
        self.canvas.pack(fill="both", expand=True)
        self._image_item = self.canvas.create_image(
            self.BORDER, self.BORDER, anchor="nw"
        )

        self._build_controls()

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Enter>", lambda _e: self._show_controls())
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<ButtonPress-3>", self._on_right_press)
        self.canvas.bind("<B3-Motion>", self._on_right_drag)
        self.canvas.bind("<ButtonRelease-3>", self._on_right_release)
        self.canvas.bind("<Escape>", lambda _e: self.close())
        self.win.bind("<ButtonPress-3>", self._on_right_press)
        self.win.bind("<B3-Motion>", self._on_right_drag)
        self.win.bind("<ButtonRelease-3>", self._on_right_release)
        self.win.bind("<Escape>", lambda _e: self.close())

        self._apply_geometry(
            self._x, self._y, self._disp_w, self._disp_h, fast=False
        )
        self.win.lift()
        self._show_controls()
        try:
            self.win.after(2200, self._poll_controls)
        except tk.TclError:
            pass

    def image_screen_rect(self) -> tuple[int, int, int, int]:
        """Current screen rect (x, y, w, h) of the displayed image."""
        return (
            self._x + self.BORDER,
            self._y + self.BORDER,
            self._disp_w,
            self._disp_h,
        )

    # ---------------------------------------------------------------- controls
    def _build_controls(self) -> None:
        self._controls = tk.Frame(self.win, bg="#1f2023")
        entries = []
        if self.on_edit is not None:
            entries.append(("edit", self._edit))
        if self.on_reopen is not None:
            entries.append(("reopen", self._reopen))
        if self.on_new_capture is not None:
            entries.append(("camera", self._new_capture))
        entries.append(("close", self.close))
        self._actions = entries
        self._icons = {}
        for name, command in entries:
            photo = icon_photo(name, ui.S(17), "#ffffff")
            self._icons[name] = photo
            tk.Button(
                self._controls,
                image=photo,
                command=command,
                bg="#1f2023",
                activebackground="#34363b",
                relief="flat",
                bd=0,
                width=ui.S(27),
                height=ui.S(27),
                padx=0,
                pady=0,
                takefocus=0,
                highlightthickness=0,
                cursor="hand2",
            ).pack(side="left", padx=ui.S(1))

    def _show_controls(self) -> None:
        if self.closed or self._controls_visible:
            return
        try:
            self._controls.place(
                relx=1.0, x=-ui.S(6), y=ui.S(6), anchor="ne"
            )
            self._controls.lift()
            self._controls_visible = True
        except tk.TclError:
            pass

    def _hide_controls(self) -> None:
        if not self._controls_visible:
            return
        try:
            self._controls.place_forget()
        except tk.TclError:
            pass
        self._controls_visible = False

    def _refresh_controls(self) -> None:
        if self.closed:
            return
        try:
            px, py = self.win.winfo_pointerx(), self.win.winfo_pointery()
            x, y = self.win.winfo_rootx(), self.win.winfo_rooty()
            inside = (
                x <= px < x + self.win.winfo_width()
                and y <= py < y + self.win.winfo_height()
            )
        except tk.TclError:
            inside = False
        if inside:
            self._show_controls()
        else:
            self._hide_controls()

    def _poll_controls(self) -> None:
        if self.closed:
            return
        self._refresh_controls()
        try:
            self.win.after(150, self._poll_controls)
        except tk.TclError:
            pass

    # ----------------------------------------------------------------- drawing
    def _render(self, fast: bool = False) -> None:
        if self.closed:
            return
        resample = (
            Image.Resampling.BILINEAR if fast else Image.Resampling.LANCZOS
        )
        if (self._disp_w, self._disp_h) == self.image.size:
            display = self.image
        else:
            display = self.image.resize(
                (max(1, self._disp_w), max(1, self._disp_h)), resample
            )
        self._photo = ImageTk.PhotoImage(display)
        try:
            self.canvas.itemconfigure(self._image_item, image=self._photo)
        except tk.TclError:
            pass

    def _schedule_render(self, fast: bool = True) -> None:
        self._render_fast = fast
        if self._render_job is not None:
            return
        try:
            self._render_job = self.win.after(16, self._flush_render)
        except tk.TclError:
            self._render_job = None

    def _flush_render(self) -> None:
        self._render_job = None
        self._render(self._render_fast)

    def _apply_geometry(
        self, x: int, y: int, disp_w: int, disp_h: int, fast: bool = True
    ) -> None:
        self._x = int(x)
        self._y = int(y)
        self._disp_w = max(1, int(disp_w))
        self._disp_h = max(1, int(disp_h))
        width = self._disp_w + self.BORDER * 2
        height = self._disp_h + self.BORDER * 2
        if self.closed:
            return
        try:
            self.win.geometry(f"{width}x{height}+{self._x}+{self._y}")
        except tk.TclError:
            return
        if fast:
            self._schedule_render(True)
            return
        if self._render_job is not None:
            try:
                self.win.after_cancel(self._render_job)
            except tk.TclError:
                pass
            self._render_job = None
        self._render(False)

    # ------------------------------------------------------------- interaction
    def _zone_at(self, x: int, y: int) -> str | None:
        win_w = self._disp_w + self.BORDER * 2
        win_h = self._disp_h + self.BORDER * 2
        edge = max(6, ui.S(7))
        left = x <= edge
        right = x >= win_w - edge
        top = y <= edge
        bottom = y >= win_h - edge
        if top and left:
            return "nw"
        if top and right:
            return "ne"
        if bottom and left:
            return "sw"
        if bottom and right:
            return "se"
        if left:
            return "w"
        if right:
            return "e"
        if top:
            return "n"
        if bottom:
            return "s"
        return None

    def _on_motion(self, event) -> None:
        if self.closed or self._resize is not None or self._drag is not None:
            return
        zone = self._zone_at(event.x, event.y)
        try:
            self.canvas.configure(cursor=self._CURSORS.get(zone, "fleur"))
        except tk.TclError:
            pass

    def _on_press(self, event) -> None:
        if self.closed:
            return
        self.win.lift()
        zone = self._zone_at(event.x, event.y)
        if zone is not None:
            self._resize = {
                "zone": zone,
                "px": event.x_root,
                "py": event.y_root,
                "x": self._x,
                "y": self._y,
                "w": self._disp_w + self.BORDER * 2,
                "h": self._disp_h + self.BORDER * 2,
                "dw": self._disp_w,
                "dh": self._disp_h,
            }
            self._drag = None
        else:
            # Interior left-drag no longer moves the pin; right-button drag
            # is the move gesture now (same as the screenshot editor).
            self._drag = None
            self._resize = None

    def _on_drag(self, event) -> None:
        if self.closed:
            return
        if self._resize is not None:
            self._drag_resize(event)
            return
        drag = self._drag
        if drag is None:
            return
        dx = event.x_root - drag["px"]
        dy = event.y_root - drag["py"]
        self._x = drag["x"] + dx
        self._y = drag["y"] + dy
        try:
            self.win.geometry(f"+{self._x}+{self._y}")
        except tk.TclError:
            pass

    def _drag_resize(self, event) -> None:
        info = self._resize
        if info is None:
            return
        zone = info["zone"]
        dx = event.x_root - info["px"]
        dy = event.y_root - info["py"]
        dw, dh = info["dw"], info["dh"]
        want_w = None
        want_h = None
        if "e" in zone:
            want_w = dw + dx
        elif "w" in zone:
            want_w = dw - dx
        if "s" in zone:
            want_h = dh + dy
        elif "n" in zone:
            want_h = dh - dy
        if want_w is not None and want_h is not None:
            rx = want_w / dw
            ry = want_h / dh
            scale = rx if abs(rx - 1.0) >= abs(ry - 1.0) else ry
        elif want_w is not None:
            scale = want_w / dw
        elif want_h is not None:
            scale = want_h / dh
        else:
            return
        min_disp = max(24, ui.S(32))
        min_scale = max(min_disp / dw, min_disp / dh)
        max_scale = min(self.screen_w / dw, self.screen_h / dh)
        scale = min(max(scale, min_scale), max(1.0, max_scale))
        ratio = self.image.width / max(1, self.image.height)
        new_dw = max(1, int(round(dw * scale)))
        new_dh = max(1, int(round(new_dw / ratio)))
        new_w = new_dw + self.BORDER * 2
        new_h = new_dh + self.BORDER * 2
        if "w" in zone:
            nx = info["x"] + info["w"] - new_w
        elif "e" in zone:
            nx = info["x"]
        else:
            nx = info["x"] + (info["w"] - new_w) // 2
        if "n" in zone:
            ny = info["y"] + info["h"] - new_h
        elif "s" in zone:
            ny = info["y"]
        else:
            ny = info["y"] + (info["h"] - new_h) // 2
        self._apply_geometry(nx, ny, new_dw, new_dh, fast=True)

    def _on_release(self, _event=None) -> None:
        if self.closed:
            return
        was_resizing = self._resize is not None
        self._resize = None
        self._drag = None
        if was_resizing:
            if self._render_job is not None:
                try:
                    self.win.after_cancel(self._render_job)
                except tk.TclError:
                    pass
                self._render_job = None
            self._render(False)
            try:
                self.canvas.configure(cursor="fleur")
            except tk.TclError:
                pass

    def _on_right_press(self, event):
        if self.closed:
            return "break"
        self.win.lift()
        self._right_drag = {
            "px": event.x_root,
            "py": event.y_root,
            "x": self._x,
            "y": self._y,
        }
        self._right_moved = False
        return "break"

    def _on_right_drag(self, event):
        if self.closed or self._right_drag is None:
            return "break"
        drag = self._right_drag
        dx = event.x_root - drag["px"]
        dy = event.y_root - drag["py"]
        if abs(dx) > 2 or abs(dy) > 2:
            self._right_moved = True
        self._x = drag["x"] + dx
        self._y = drag["y"] + dy
        try:
            self.win.geometry(f"+{self._x}+{self._y}")
        except tk.TclError:
            pass
        return "break"

    def _on_right_release(self, event):
        if self.closed or self._right_drag is None:
            return "break"
        moved = self._right_moved
        self._right_drag = None
        self._right_moved = False
        if not moved:
            self._show_menu(event)
        return "break"

    def _on_double_click(self, event):
        if self.closed:
            return None
        if self._zone_at(event.x, event.y) is not None:
            return None
        self._edit()
        return "break"

    # ----------------------------------------------------------------- actions
    def _show_menu(self, event) -> str:
        if self.closed:
            return "break"
        if self._menu is not None:
            try:
                self._menu.destroy()
            except tk.TclError:
                pass
        menu = tk.Menu(self.win, tearoff=0)
        for name, command in self._actions:
            menu.add_command(image=self._icons.get(name), command=command)
        self._menu = menu
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass
        return "break"

    def _run_action(self, callback, label: str) -> None:
        if self.closed or callback is None:
            return
        log.info("pin window %s requested", label)
        self.close()
        try:
            callback(self)
        except Exception:
            log.exception("pin window %s callback failed", label)

    def _edit(self) -> None:
        self._run_action(self.on_edit, "re-edit")

    def _reopen(self) -> None:
        self._run_action(self.on_reopen, "reopen original")

    def _new_capture(self) -> None:
        self._run_action(self.on_new_capture, "new capture")

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        log.info("pin window closed")
        if self._render_job is not None:
            try:
                self.win.after_cancel(self._render_job)
            except tk.TclError:
                pass
            self._render_job = None
        menu = self._menu
        self._menu = None
        if menu is not None:
            try:
                menu.destroy()
            except tk.TclError:
                pass
        try:
            self.win.destroy()
        except tk.TclError:
            pass


class OcrPanel:
    """Extracted text floating next to the screenshot selection."""

    def __init__(
        self,
        parent: tk.Misc,
        bbox: tuple,
        on_close=None,
        on_retry=None,
        on_translate=None,
    ):
        self.parent = parent
        self.bbox = bbox
        self.on_close = on_close
        self.on_retry = on_retry
        self.on_translate = on_translate
        self.closed = False

        self.win = tk.Toplevel(parent)
        self.win.withdraw()
        self.win.title("提取文字 - 秒取 OCR")
        self.win.configure(bg=ui.BG)
        self.win.attributes("-topmost", True)
        ui.set_window_icon(self.win)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<Escape>", lambda _e: self.close())
        self.lang_var = tk.StringVar(value="English")
        self._build()

        width, height = ui.S(430), ui.S(420)
        self.win.minsize(ui.S(280), ui.S(220))
        self.win.deiconify()
        ui.place_near(self.win, bbox, width, height)
        self.win.lift()

    def _build(self) -> None:
        pad = ui.S(12)
        outer = tk.Frame(self.win, bg=ui.BG, padx=pad, pady=ui.S(10))
        outer.pack(fill="both", expand=True)

        head = tk.Frame(outer, bg=ui.BG)
        head.pack(fill="x", pady=(0, ui.S(6)))
        tk.Label(
            head,
            text="提取文字",
            bg=ui.BG,
            fg=ui.TEXT,
            font=ui.font(14, "bold"),
        ).pack(side="left")
        self.status = tk.Label(
            head, text="", bg=ui.BG, fg=ui.MUTED, font=ui.font(11)
        )
        self.status.pack(side="right")

        body = tk.Frame(outer, bg=ui.BORDER)
        body.pack(fill="both", expand=True)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)
        self.text = tk.Text(
            body,
            wrap="word",
            width=1,
            height=1,
            font=ui.font(13),
            bg=ui.BG,
            fg=ui.TEXT,
            relief="flat",
            bd=0,
            padx=ui.S(8),
            pady=ui.S(6),
            insertbackground=ui.TEXT,
            highlightthickness=0,
            undo=True,
        )
        scroll = tk.Scrollbar(
            body,
            command=self.text.yview,
            width=ui.S(9),
            relief="flat",
            bd=0,
            troughcolor=ui.PANEL,
            bg=ui.BORDER,
            highlightthickness=0,
        )
        self.hscroll = tk.Scrollbar(
            body,
            orient="horizontal",
            command=self.text.xview,
            width=ui.S(9),
            relief="flat",
            bd=0,
            troughcolor=ui.PANEL,
            bg=ui.BORDER,
            highlightthickness=0,
        )
        self.text.configure(yscrollcommand=scroll.set)
        self.text.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        scroll.grid(row=0, column=1, sticky="ns")
        self.hscroll.grid(row=1, column=0, sticky="ew")
        self.hscroll.grid_remove()

        bar = tk.Frame(outer, bg=ui.BG)
        bar.pack(fill="x", pady=(ui.S(8), 0))
        ui.button(bar, "重新识别", self._retry, "secondary").pack(side="left")
        ui.button(bar, "复制文本", self._copy, "primary").pack(
            side="left", padx=(ui.S(6), 0)
        )
        lang = tk.OptionMenu(
            bar, self.lang_var, "中文", "English", "日本語", "한국어"
        )
        lang.configure(
            font=ui.font(10),
            bg=ui.BG,
            fg=ui.TEXT,
            activebackground=ui.BG,
            highlightthickness=0,
            bd=0,
            padx=ui.S(4),
            cursor="hand2",
        )
        lang["menu"].configure(font=ui.font(10))
        lang.pack(side="right")
        ui.button(bar, "翻译", self._translate, "secondary").pack(
            side="right", padx=(0, ui.S(6))
        )

    def set_text(self, text: str, status: str = "") -> None:
        if self.closed:
            return
        table_like = any(
            re.search(r"\S {2,}\S", line) for line in text.splitlines()
        )
        if table_like:
            self.text.configure(
                font=ui.mono_font(12),
                wrap="none",
                xscrollcommand=self.hscroll.set,
            )
            self.hscroll.grid()
            self.text.xview_moveto(0)
        else:
            self.text.configure(
                font=ui.font(13),
                wrap="word",
                xscrollcommand="",
            )
            self.hscroll.grid_remove()
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)
        if status:
            self.status.configure(text=status)

    def set_status(self, status: str) -> None:
        if not self.closed:
            self.status.configure(text=status)

    def get_text(self) -> str:
        return self.text.get("1.0", "end-1c").strip()

    def _copy(self) -> None:
        try:
            data = self.text.get("sel.first", "sel.last")
        except tk.TclError:
            data = self.text.get("1.0", "end-1c")
        data = data.strip()
        if data and ui.set_clipboard_text(data):
            self.status.configure(text="文本已复制")
        else:
            self.status.configure(text="没有可复制的文本")

    def _retry(self) -> None:
        if self.on_retry is not None:
            self.on_retry()

    def _translate(self) -> None:
        text = self.get_text()
        if not text:
            self.status.configure(text="先识别文字")
            return
        if self.on_translate is None:
            return
        target = _LANGS.get(self.lang_var.get(), "en")
        self.on_translate(text, target)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self.on_close is not None:
            self.on_close(self)


class TranslateWindow:
    def __init__(self, parent: tk.Misc, text: str):
        self.win = tk.Toplevel(parent)
        self.win.withdraw()
        self.win.title("翻译结果")
        self.win.configure(bg=ui.BG)
        self.win.attributes("-topmost", True)
        ui.set_window_icon(self.win)
        self.win.bind("<Escape>", lambda _e: self.win.destroy())
        outer = tk.Frame(self.win, bg=ui.BG, padx=ui.S(14), pady=ui.S(12))
        outer.pack(fill="both", expand=True)
        body = tk.Frame(outer, bg=ui.BORDER)
        body.pack(fill="both", expand=True)
        widget = tk.Text(
            body,
            wrap="word",
            width=42,
            height=12,
            font=ui.font(14),
            bg=ui.BG,
            fg=ui.TEXT,
            relief="flat",
            bd=0,
            padx=ui.S(10),
            pady=ui.S(8),
            highlightthickness=0,
        )
        widget.pack(fill="both", expand=True, padx=1, pady=1)
        widget.insert("1.0", text)
        widget.configure(state="disabled")
        bar = tk.Frame(outer, bg=ui.BG)
        bar.pack(fill="x", pady=(ui.S(10), 0))
        ui.button(bar, "关闭", self.win.destroy, "ghost").pack(side="right")
        ui.button(
            bar,
            "复制译文",
            lambda: (ui.set_clipboard_text(text), self.win.destroy()),
            "primary",
        ).pack(side="right", padx=(0, ui.S(8)))
        self.win.deiconify()
        self.win.update_idletasks()
        ui.center_window(
            self.win, self.win.winfo_reqwidth(), self.win.winfo_reqheight()
        )
        self.win.lift()
        self.win.focus_force()
