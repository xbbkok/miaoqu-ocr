"""WeChat-style screenshot editor: annotations, save/copy, pin, OCR, redact,
long screenshot and optional translation."""

from __future__ import annotations

import copy
import ctypes
import queue
import re
import threading
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox

from PIL import Image, ImageGrab, ImageTk

from . import ui
from .annotations import PALETTE, Annotation, render_annotations

VK_F8 = 0x77
VK_F9 = 0x78


def _key_down(code: int) -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(code) & 0x8000)


class EditorWindow:
    def __init__(
        self,
        root: tk.Misc,
        image: Image.Image,
        bbox: tuple,
        hotkey: str,
        engine,
        cfg,
        ocr_text: str = "",
        auto_ocr: bool = False,
        on_close=None,
    ):
        self.root = root
        self.base = image.convert("RGB").copy()
        self.bbox = bbox
        self.hotkey = hotkey
        self.engine = engine
        self.cfg = cfg
        self._on_close = on_close
        self.closed = False

        self.annotations: list[Annotation] = []
        self.history: list[list[Annotation]] = [[]]
        self.history_index = 0
        self.tool: str | None = None
        self.color = PALETTE[0]
        self.line_width = 4
        self.scale = 1.0
        self.display_size = (1, 1)
        self.rendered = self.base
        self.photo = None
        self._drawing = False
        self._start = (0.0, 0.0)
        self._points: list[tuple[float, float]] = []
        self._text_entry = None
        self._text_point = None
        self._text_cancel = False
        self._panel_visible = False
        self._worker: queue.Queue = queue.Queue()
        self._ocr_running = False
        self._redact_running = False
        self._long_active = False
        self._long_hint = None
        self._long_frames: list[Image.Image] = []
        self._long_last = None
        self._long_key_state = {VK_F8: False, VK_F9: False}
        self._restore_geometry = None

        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.title("秒取 OCR - 截图编辑")
        self.win.configure(bg=ui.BG)
        self.win.attributes("-topmost", True)
        ui.set_window_icon(self.win)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<Escape>", self._on_escape)
        self.win.bind("<Control-s>", lambda _e: self._save())
        self.win.bind("<Control-S>", lambda _e: self._save())
        self.win.bind("<Control-c>", self._copy_shortcut)
        self.win.bind("<Control-C>", self._copy_shortcut)
        self.win.bind("<Control-z>", lambda _e: self._undo())
        self.win.bind("<Control-Z>", lambda _e: self._undo())
        self.win.bind("<Control-y>", lambda _e: self._redo())
        self.win.bind("<Control-Y>", lambda _e: self._redo())
        self.win.bind("<Control-Shift-L>", lambda _e: self._longshot())
        self.win.bind("<Control-Shift-l>", lambda _e: self._longshot())

        self._build()
        self._layout()
        self._refresh_canvas()
        self.win.deiconify()
        self.win.lift()
        self.win.after(80, self._poll_worker)

        if ocr_text.strip():
            self._show_panel()
            self._set_ocr_text(ocr_text, "")
        elif auto_ocr:
            self._show_panel()
            self._start_ocr()

    # ------------------------------------------------------------------ UI
    def _small_button(self, parent, text, command) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            font=ui.font(12),
            bg="#eef1f6",
            fg=ui.TEXT,
            activebackground="#e2e7ef",
            activeforeground=ui.TEXT,
            relief="flat",
            bd=0,
            padx=ui.S(9),
            pady=ui.S(4),
            cursor="hand2",
            highlightthickness=0,
            takefocus=0,
        )

    def _build(self) -> None:
        pad = ui.S(14)
        self.outer = tk.Frame(self.win, bg=ui.BG, padx=pad, pady=ui.S(12))
        self.outer.pack(fill="both", expand=True)

        head = tk.Frame(self.outer, bg=ui.BG)
        head.pack(fill="x")
        tk.Label(
            head,
            text="截图编辑",
            bg=ui.BG,
            fg=ui.TEXT,
            font=ui.font(16, "bold"),
        ).pack(side="left")
        tk.Label(
            head,
            text="Ctrl+S 保存 · Ctrl+C 复制 · Ctrl+Z 撤销 · Esc 关闭",
            bg=ui.BG,
            fg=ui.MUTED,
            font=ui.font(11),
        ).pack(side="right")

        tools = tk.Frame(self.outer, bg=ui.BG)
        tools.pack(fill="x", pady=(ui.S(10), 0))
        self.tool_buttons: dict[str, tk.Button] = {}
        for key, label in (
            ("rect", "矩形"),
            ("line", "横线"),
            ("arrow", "箭头"),
            ("pen", "画笔"),
            ("text", "文字"),
            ("mosaic", "马赛克"),
        ):
            btn = self._small_button(tools, label, lambda k=key: self._set_tool(k))
            btn.pack(side="left", padx=(0, ui.S(5)))
            self.tool_buttons[key] = btn
        self.undo_btn = self._small_button(tools, "撤销", self._undo)
        self.undo_btn.pack(side="right")
        self.redo_btn = self._small_button(tools, "重做", self._redo)
        self.redo_btn.pack(side="right", padx=(0, ui.S(5)))

        actions = tk.Frame(self.outer, bg=ui.BG)
        actions.pack(fill="x", pady=(ui.S(7), 0))
        for label, command in (
            ("保存", self._save),
            ("复制", self._copy_image),
            ("置顶", self._pin),
            ("长截图", self._longshot),
            ("一键打码", self._auto_redact),
            ("识别文字", lambda: self._ocr_action()),
            ("关闭", self.close),
        ):
            btn = self._small_button(actions, label, command)
            btn.pack(side="left", padx=(0, ui.S(5)))
        self.copy_btn = None

        colors = tk.Frame(actions, bg=ui.BG)
        colors.pack(side="right")
        self.swatches = []
        for color in PALETTE:
            swatch = tk.Button(
                colors,
                bg=color,
                width=2,
                height=1,
                relief="flat",
                bd=0,
                padx=0,
                pady=0,
                cursor="hand2",
                highlightthickness=2,
                highlightbackground=ui.BG,
                activebackground=color,
                command=lambda c=color: self._set_color(c),
            )
            swatch.pack(side="left", padx=ui.S(2))
            self.swatches.append(swatch)
        self._set_color(self.color)

        widths = tk.Frame(actions, bg=ui.BG)
        widths.pack(side="right", padx=(0, ui.S(12)))
        self.width_buttons = {}
        for value in (2, 4, 6):
            btn = self._small_button(widths, str(value), lambda v=value: self._set_width(v))
            btn.pack(side="left", padx=ui.S(2))
            self.width_buttons[value] = btn
        self._set_width(4)

        body = tk.Frame(self.outer, bg=ui.BG)
        body.pack(fill="both", expand=True, pady=(ui.S(10), 0))
        self.body = body
        self.canvas_frame = tk.Frame(body, bg="#1f2329")
        self.canvas_frame.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(
            self.canvas_frame,
            bg="#1f2329",
            highlightthickness=0,
            bd=0,
            cursor="crosshair",
        )
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<Button-3>", self._cancel_current)

        self.panel = tk.Frame(body, bg=ui.BG, width=ui.S(340))
        self._build_ocr_panel()

        self.status = tk.Label(
            self.outer,
            text="",
            bg=ui.BG,
            fg=ui.MUTED,
            font=ui.font(11),
            anchor="w",
        )
        self.status.pack(fill="x", pady=(ui.S(8), 0))
        self._set_status()

    def _build_ocr_panel(self) -> None:
        pad = ui.S(10)
        head = tk.Frame(self.panel, bg=ui.BG)
        head.pack(fill="x", padx=pad, pady=(0, ui.S(6)))
        tk.Label(
            head, text="识别文字", bg=ui.BG, fg=ui.TEXT, font=ui.font(14, "bold")
        ).pack(side="left")
        self.ocr_status = tk.Label(
            head, text="", bg=ui.BG, fg=ui.MUTED, font=ui.font(11)
        )
        self.ocr_status.pack(side="right")

        text_frame = tk.Frame(self.panel, bg=ui.BORDER)
        text_frame.pack(fill="both", expand=True, padx=pad)
        text_frame.grid_rowconfigure(0, weight=1)
        text_frame.grid_columnconfigure(0, weight=1)
        self.ocr_text = tk.Text(
            text_frame,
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
            text_frame,
            command=self.ocr_text.yview,
            width=ui.S(9),
            relief="flat",
            bd=0,
            troughcolor=ui.PANEL,
            bg=ui.BORDER,
            highlightthickness=0,
        )
        self.ocr_hscroll = tk.Scrollbar(
            text_frame,
            orient="horizontal",
            command=self.ocr_text.xview,
            width=ui.S(9),
            relief="flat",
            bd=0,
            troughcolor=ui.PANEL,
            bg=ui.BORDER,
            highlightthickness=0,
        )
        self.ocr_text.configure(yscrollcommand=scroll.set)
        self.ocr_text.grid(row=0, column=0, sticky="nsew", padx=1, pady=1)
        scroll.grid(row=0, column=1, sticky="ns")
        self.ocr_hscroll.grid(row=1, column=0, sticky="ew")
        self.ocr_hscroll.grid_remove()

        bar = tk.Frame(self.panel, bg=ui.BG)
        bar.pack(fill="x", padx=pad, pady=(ui.S(8), pad))
        self._small_button(bar, "重新识别", self._start_ocr).pack(side="left")
        self._small_button(bar, "复制文本", self._copy_text).pack(
            side="left", padx=(ui.S(5), 0)
        )
        self._small_button(bar, "翻译", self._translate).pack(
            side="left", padx=(ui.S(5), 0)
        )
        self.lang_var = tk.StringVar(value="English")
        lang = tk.OptionMenu(bar, self.lang_var, "中文", "English", "日本語", "한국어")
        lang.configure(
            font=ui.font(11),
            bg=ui.BG,
            fg=ui.TEXT,
            activebackground=ui.BG,
            highlightthickness=0,
            bd=0,
            padx=ui.S(4),
            cursor="hand2",
        )
        lang["menu"].configure(font=ui.font(11))
        lang.pack(side="right")

    def _layout(self) -> None:
        self.win.update_idletasks()
        screen_w = self.win.winfo_screenwidth()
        screen_h = self.win.winfo_screenheight()
        panel_w = ui.S(340) if self._panel_visible else 0
        max_w = max(ui.S(240), int(screen_w * 0.92) - panel_w - ui.S(70))
        max_h = max(ui.S(160), int(screen_h * 0.80) - ui.S(190))
        self.scale = min(1.0, max_w / self.base.width, max_h / self.base.height)
        self.scale = max(0.02, self.scale)
        display_w = max(1, int(self.base.width * self.scale))
        display_h = max(1, int(self.base.height * self.scale))
        self.display_size = (display_w, display_h)
        self.canvas.configure(width=display_w, height=display_h)

        if self._panel_visible:
            self.panel.pack(side="right", fill="y", padx=(ui.S(10), 0))
        else:
            self.panel.pack_forget()

        self.win.update_idletasks()
        width = min(screen_w - ui.S(20), self.win.winfo_reqwidth())
        height = min(screen_h - ui.S(40), self.win.winfo_reqheight())
        self.win.geometry(f"{width}x{height}")
        ui.center_window(self.win, width, height)

    def _refresh_canvas(self) -> None:
        self.rendered = render_annotations(self.base, self.annotations)
        display = self.rendered.resize(self.display_size, Image.Resampling.LANCZOS)
        self.photo = ImageTk.PhotoImage(display)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self._update_history_buttons()

    # -------------------------------------------------------------- helpers
    def _set_status(self, message: str = "") -> None:
        if not message:
            message = (
                f"{self.base.width} × {self.base.height} 像素"
                "    选择工具后在图上拖动；右键取消当前绘制"
            )
        self.status.configure(text=message)

    def _set_tool(self, tool: str) -> None:
        self.tool = tool
        for key, btn in self.tool_buttons.items():
            active = key == tool
            btn.configure(
                bg=ui.ACCENT if active else "#eef1f6",
                fg="#ffffff" if active else ui.TEXT,
                activebackground=ui.ACCENT_HOVER if active else "#e2e7ef",
                activeforeground="#ffffff" if active else ui.TEXT,
            )
        hints = {
            "rect": "矩形：拖动框选，松开完成",
            "line": "横线：水平拖动，松开完成",
            "arrow": "箭头：从起点拖到终点",
            "pen": "画笔：按住鼠标自由绘制",
            "text": "文字：点击图片输入，Enter 确认，Esc 取消",
            "mosaic": "马赛克：拖动框选要遮挡的区域",
        }
        self._set_status(hints.get(tool, ""))
        self.canvas.configure(cursor="xterm" if tool == "text" else "crosshair")

    def _set_color(self, color: str) -> None:
        self.color = color
        for swatch, value in zip(self.swatches, PALETTE):
            swatch.configure(
                highlightbackground=ui.ACCENT if value == color else ui.BG,
                relief="solid" if value == color else "flat",
            )

    def _set_width(self, width: int) -> None:
        self.line_width = width
        for value, btn in self.width_buttons.items():
            active = value == width
            btn.configure(
                bg=ui.ACCENT if active else "#eef1f6",
                fg="#ffffff" if active else ui.TEXT,
            )

    def _update_history_buttons(self) -> None:
        self.undo_btn.configure(
            state="normal" if self.history_index > 0 else "disabled"
        )
        self.redo_btn.configure(
            state="normal"
            if self.history_index < len(self.history) - 1
            else "disabled"
        )

    def _snapshot(self) -> None:
        self.history = self.history[: self.history_index + 1]
        self.history.append(copy.deepcopy(self.annotations))
        if len(self.history) > 100:
            self.history = self.history[-100:]
        self.history_index = len(self.history) - 1
        self._update_history_buttons()

    def _undo(self) -> None:
        if self._text_entry is not None or self.history_index <= 0:
            return
        self.history_index -= 1
        self.annotations = copy.deepcopy(self.history[self.history_index])
        self._refresh_canvas()
        self._set_status()

    def _redo(self) -> None:
        if self._text_entry is not None or self.history_index >= len(self.history) - 1:
            return
        self.history_index += 1
        self.annotations = copy.deepcopy(self.history[self.history_index])
        self._refresh_canvas()
        self._set_status()

    # --------------------------------------------------------------- drawing
    def _canvas_point(self, event) -> tuple[float, float]:
        x = min(max(event.x / self.scale, 0), self.base.width - 1)
        y = min(max(event.y / self.scale, 0), self.base.height - 1)
        return x, y

    def _to_canvas(self, point: tuple[float, float]) -> tuple[float, float]:
        return point[0] * self.scale, point[1] * self.scale

    def _on_press(self, event) -> None:
        if self.tool is None:
            return
        point = self._canvas_point(event)
        if self.tool == "text":
            self._open_text(point)
            return
        self._start = point
        self._points = [point]
        self._drawing = True
        self._preview()

    def _on_drag(self, event) -> None:
        if not self._drawing:
            return
        point = self._canvas_point(event)
        if self.tool == "pen":
            self._points.append(point)
        elif self.tool == "line":
            self._points = [self._start, (point[0], self._start[1])]
        else:
            self._points = [self._start, point]
        self._preview()

    def _on_release(self, event) -> None:
        if not self._drawing:
            return
        self._drawing = False
        point = self._canvas_point(event)
        if self.tool == "pen":
            points = list(self._points) + [point]
            if len(points) < 2:
                self.canvas.delete("preview")
                return
            ann = Annotation("pen", points, self.color, self.line_width)
        elif self.tool == "line":
            x0, y0 = self._start
            x1 = point[0]
            if abs(x1 - x0) < 3:
                self.canvas.delete("preview")
                return
            ann = Annotation(
                "line", [(x0, y0), (x1, y0)], self.color, self.line_width
            )
        else:
            x0, y0 = self._start
            x1, y1 = point
            if self.tool == "arrow":
                if abs(x1 - x0) < 3 and abs(y1 - y0) < 3:
                    self.canvas.delete("preview")
                    return
            elif abs(x1 - x0) < 3 or abs(y1 - y0) < 3:
                self.canvas.delete("preview")
                return
            box = [(x0, y0), (x1, y1)]
            if self.tool == "arrow":
                ann = Annotation("arrow", box, self.color, self.line_width)
            elif self.tool == "mosaic":
                ann = Annotation("mosaic", box, self.color, self.line_width)
            else:
                ann = Annotation(self.tool, box, self.color, self.line_width)
        self.annotations.append(ann)
        self._snapshot()
        self.canvas.delete("preview")
        self._refresh_canvas()
        self._set_status()

    def _preview(self) -> None:
        self.canvas.delete("preview")
        if not self._points:
            return
        width = max(1, int(round(self.line_width * self.scale)))
        if self.tool == "pen":
            pts = [self._to_canvas(p) for p in self._points]
            if len(pts) >= 2:
                self.canvas.create_line(
                    *[v for p in pts for v in p],
                    fill=self.color,
                    width=width,
                    smooth=True,
                    tags="preview",
                )
            return
        if len(self._points) < 2:
            return
        x0, y0 = self._to_canvas(self._start)
        x1, y1 = self._to_canvas(self._points[-1])
        if self.tool == "rect":
            self.canvas.create_rectangle(
                x0, y0, x1, y1, outline=self.color, width=width, tags="preview"
            )
        elif self.tool == "line":
            self.canvas.create_line(
                x0, y0, x1, y0, fill=self.color, width=width, tags="preview"
            )
        elif self.tool == "mosaic":
            self.canvas.create_rectangle(
                x0,
                y0,
                x1,
                y1,
                outline=self.color,
                width=width,
                dash=(4, 3),
                tags="preview",
            )
        elif self.tool == "arrow":
            self.canvas.create_line(
                x0, y0, x1, y1, fill=self.color, width=width, tags="preview"
            )
            self._arrow_preview(x0, y0, x1, y1, width)

    def _arrow_preview(self, x0, y0, x1, y1, width) -> None:
        import math

        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length < 2:
            return
        ux, uy = dx / length, dy / length
        head = max(9 * self.scale, width * 4)
        angle = math.radians(28)
        for sign in (-1, 1):
            hx = x1 - head * (ux * math.cos(angle) - sign * uy * math.sin(angle))
            hy = y1 - head * (uy * math.cos(angle) + sign * ux * math.sin(angle))
            self.canvas.create_line(
                x1, y1, hx, hy, fill=self.color, width=width, tags="preview"
            )

    def _on_motion(self, event) -> None:
        if self._drawing:
            return
        x, y = self._canvas_point(event)
        try:
            rgb = self.rendered.getpixel((int(x), int(y)))
            color = "#%02x%02x%02x" % rgb[:3]
        except Exception:
            color = "—"
        self._set_status(
            f"{self.base.width} × {self.base.height} 像素    "
            f"坐标 {int(x)}, {int(y)}    色值 {color}"
        )

    def _cancel_current(self, _event=None) -> None:
        if self._text_entry is not None:
            self._cancel_text()
        self._drawing = False
        self.canvas.delete("preview")

    # ------------------------------------------------------------------ text
    def _open_text(self, point: tuple[float, float]) -> None:
        if self._text_entry is not None:
            self._commit_text()
        size = max(16, min(40, int(min(self.base.size) * 0.05)))
        cx, cy = self._to_canvas(point)
        entry = tk.Entry(
            self.canvas,
            font=ui.font(max(10, int(size * self.scale))),
            bg="#fffbe6",
            fg=self.color if self.color != "#ffffff" else "#333333",
            insertbackground=ui.TEXT,
            relief="solid",
            bd=1,
            highlightthickness=0,
        )
        entry.place(x=cx, y=cy, width=ui.S(180))
        entry.bind("<Return>", lambda _e: self._commit_text())
        entry.bind("<Escape>", lambda _e: self._cancel_text())
        entry.bind("<FocusOut>", lambda _e: self._commit_text())
        self._text_entry = entry
        self._text_point = (point, size)
        self._text_cancel = False
        entry.focus_set()

    def _commit_text(self) -> None:
        entry = self._text_entry
        if entry is None or self._text_cancel:
            return
        text = entry.get().strip()
        point, size = self._text_point
        self._text_entry = None
        try:
            entry.destroy()
        except tk.TclError:
            pass
        if text:
            self.annotations.append(
                Annotation(
                    "text",
                    [point],
                    self.color,
                    self.line_width,
                    text=text,
                    font_size=size,
                )
            )
            self._snapshot()
            self._refresh_canvas()
            self._set_status()

    def _cancel_text(self) -> None:
        entry = self._text_entry
        self._text_cancel = True
        self._text_entry = None
        if entry is not None:
            try:
                entry.destroy()
            except tk.TclError:
                pass

    # --------------------------------------------------------------- actions
    def _current_image(self) -> Image.Image:
        return render_annotations(self.base, self.annotations)

    def _copy_image(self) -> None:
        image = self._current_image()
        if ui.set_clipboard_image(image):
            self._set_status(f"截图已复制到剪贴板 · {image.width} × {image.height} 像素")
        else:
            self._set_status("截图复制失败，请重试")

    def _copy_shortcut(self, _event=None):
        focus = self.win.focus_get()
        if focus is self.ocr_text:
            return None
        self._copy_image()
        return "break"

    def _save(self) -> bool:
        if self._text_entry is not None:
            self._commit_text()
        image = self._current_image()
        name = f"秒取截图_{datetime.now():%Y%m%d_%H%M%S}.png"
        path = filedialog.asksaveasfilename(
            parent=self.win,
            title="保存截图",
            initialfile=name,
            defaultextension=".png",
            filetypes=[("PNG 图片", "*.png"), ("JPEG 图片", "*.jpg;*.jpeg")],
        )
        if not path:
            return False
        try:
            if path.lower().endswith((".jpg", ".jpeg")):
                image.convert("RGB").save(path, quality=95)
            else:
                image.save(path)
            self._set_status(f"已保存到 {path}")
            return True
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("保存失败", str(exc), parent=self.win)
            return False

    def _pin(self) -> None:
        PinWindow(self.root, self._current_image())

    # ------------------------------------------------------------------- OCR
    def _show_panel(self) -> None:
        if self._panel_visible:
            return
        self._panel_visible = True
        self._layout()
        self._refresh_canvas()

    def _set_ocr_text(self, text: str, status: str) -> None:
        table_like = any(
            re.search(r"\S {2,}\S", line) for line in text.splitlines()
        )
        if table_like:
            self.ocr_text.configure(
                font=ui.mono_font(12),
                wrap="none",
                xscrollcommand=self.ocr_hscroll.set,
            )
            self.ocr_hscroll.grid()
            self.ocr_text.xview_moveto(0)
        else:
            self.ocr_text.configure(
                font=ui.font(13),
                wrap="word",
                xscrollcommand="",
            )
            self.ocr_hscroll.grid_remove()
        self.ocr_text.configure(state="normal")
        self.ocr_text.delete("1.0", "end")
        self.ocr_text.insert("1.0", text)
        self.ocr_status.configure(text=status)
        if text:
            self.ocr_text.focus_set()

    def _ocr_action(self) -> None:
        if not self._panel_visible:
            self._show_panel()
        if not self.ocr_text.get("1.0", "end-1c").strip():
            self._start_ocr()
        else:
            self.ocr_text.focus_set()

    def _start_ocr(self) -> None:
        if self._ocr_running:
            return
        self._show_panel()
        self._ocr_running = True
        self.ocr_status.configure(text="识别中…")
        threading.Thread(target=self._ocr_job, daemon=True, name="editor-ocr").start()

    def _ocr_job(self) -> None:
        try:
            text, elapsed, rows = self.engine.recognize(self.base)
            self._worker.put(("ocr", text, elapsed, rows, None))
        except Exception as exc:  # noqa: BLE001
            self._worker.put(("ocr", "", 0.0, 0, str(exc)))

    def _copy_text(self) -> None:
        try:
            data = self.ocr_text.get("sel.first", "sel.last")
        except tk.TclError:
            data = self.ocr_text.get("1.0", "end-1c")
        data = data.strip()
        if data and ui.set_clipboard_text(data):
            self.ocr_status.configure(text="文本已复制")
        else:
            self.ocr_status.configure(text="没有可复制的文本")

    # --------------------------------------------------------------- redact
    def _auto_redact(self) -> None:
        if self._redact_running:
            return
        self._redact_running = True
        self._set_status("正在检测手机号/证件/银行卡/邮箱/人脸…")
        threading.Thread(target=self._redact_job, daemon=True, name="redact").start()

    def _redact_job(self) -> None:
        try:
            from .redact import find_sensitive_boxes

            page = self.engine.analyze(self.base)
            boxes = find_sensitive_boxes(page, self.base)
            self._worker.put(("redact", boxes, None))
        except Exception as exc:  # noqa: BLE001
            self._worker.put(("redact", [], str(exc)))

    # ------------------------------------------------------------- translate
    def _translate(self) -> None:
        text = self.ocr_text.get("1.0", "end-1c").strip()
        if not text:
            self._set_ocr_text("", "先识别文字")
            return
        url = (getattr(self.cfg, "translate_url", "") or "").strip()
        if not url:
            messagebox.showinfo(
                "翻译服务未配置",
                "请在托盘菜单 → 设置中填写 LibreTranslate 兼容的服务地址。\n"
                "翻译会把识别文字发送到该服务；留空则完全离线。",
                parent=self.win,
            )
            return
        target = {"中文": "zh", "English": "en", "日本語": "ja", "한국어": "ko"}.get(
            self.lang_var.get(), "en"
        )
        key = getattr(self.cfg, "translate_key", "") or ""
        self.ocr_status.configure(text="翻译中…")
        threading.Thread(
            target=self._translate_job,
            args=(text, target, url, key),
            daemon=True,
            name="translate",
        ).start()

    def _translate_job(self, text, target, url, key) -> None:
        try:
            from .translate import translate

            result = translate(text, target, url, key)
            self._worker.put(("translate", result, None))
        except Exception as exc:  # noqa: BLE001
            self._worker.put(("translate", "", str(exc)))

    def _show_translation(self, text: str) -> None:
        win = tk.Toplevel(self.win)
        win.title("翻译结果")
        win.configure(bg=ui.BG)
        win.attributes("-topmost", True)
        ui.set_window_icon(win)
        outer = tk.Frame(win, bg=ui.BG, padx=ui.S(14), pady=ui.S(12))
        outer.pack(fill="both", expand=True)
        body = tk.Frame(outer, bg=ui.BORDER)
        body.pack(fill="both", expand=True)
        text_widget = tk.Text(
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
        text_widget.pack(fill="both", expand=True, padx=1, pady=1)
        text_widget.insert("1.0", text)
        text_widget.configure(state="disabled")
        bar = tk.Frame(outer, bg=ui.BG)
        bar.pack(fill="x", pady=(ui.S(10), 0))
        ui.button(bar, "关闭", win.destroy, "ghost").pack(side="right")
        ui.button(
            bar,
            "复制译文",
            lambda: (
                ui.set_clipboard_text(text),
                win.destroy(),
            ),
            "primary",
        ).pack(side="right", padx=(0, ui.S(8)))
        win.update_idletasks()
        ui.center_window(win, win.winfo_reqwidth(), win.winfo_reqheight())
        win.lift()
        win.focus_force()

    # -------------------------------------------------------------- longshot
    def _longshot(self) -> None:
        if self._long_active:
            return
        answer = messagebox.askokcancel(
            "长截图",
            "将隐藏编辑器，请把鼠标放到要滚动的窗口上，滚动滚轮。\n\n"
            "F8 完成并拼接    F9 取消\n\n"
            "注意：所选区域在滚动过程中应保持同一位置。",
            parent=self.win,
        )
        if not answer:
            return
        try:
            from .longshot import stitch_frames  # noqa: F401
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("长截图不可用", str(exc), parent=self.win)
            return
        self._long_active = True
        self._long_frames = []
        self._long_last = None
        self._long_key_state = {VK_F8: False, VK_F9: False}
        self.win.withdraw()
        self._show_long_hint()
        self._long_capture_tick()

    def _show_long_hint(self) -> None:
        screen_w = self.win.winfo_screenwidth()
        screen_h = self.win.winfo_screenheight()
        width, height = ui.S(430), ui.S(40)
        x0, y0, x1, y1 = self.bbox
        candidates = [
            (screen_w - width - ui.S(20), screen_h - height - ui.S(20)),
            (ui.S(20), screen_h - height - ui.S(20)),
            (screen_w - width - ui.S(20), ui.S(20)),
            (ui.S(20), ui.S(20)),
        ]
        position = None
        for x, y in candidates:
            if x + width < x0 or x > x1 or y + height < y0 or y > y1:
                position = (x, y)
                break
        if position is None:
            return
        hint = tk.Toplevel(self.win)
        hint.title("秒取长截图控制")
        hint.overrideredirect(True)
        hint.attributes("-topmost", True)
        hint.configure(bg="#111111")
        hint.geometry(f"{width}x{height}+{position[0]}+{position[1]}")
        frame = tk.Frame(hint, bg="#111111")
        frame.pack(fill="both", expand=True, padx=ui.S(8), pady=ui.S(4))
        self._long_hint_label = tk.Label(
            frame,
            text="滚动滚轮截图 · 已捕获 0 帧",
            bg="#111111",
            fg="#ffffff",
            font=ui.font(10),
            anchor="w",
        )
        self._long_hint_label.pack(side="left", fill="x", expand=True)
        for text, command in (("完成", self._finish_longshot), ("取消", self._cancel_longshot)):
            tk.Button(
                frame,
                text=text,
                command=command,
                font=ui.font(10),
                bg="#333333",
                fg="#ffffff",
                activebackground="#555555",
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
        self._long_hint = hint

    def _long_capture_tick(self) -> None:
        if not self._long_active:
            return
        f8 = _key_down(VK_F8)
        f9 = _key_down(VK_F9)
        if f8 and not self._long_key_state[VK_F8]:
            self._finish_longshot()
            return
        if f9 and not self._long_key_state[VK_F9]:
            self._cancel_longshot()
            return
        self._long_key_state[VK_F8] = f8
        self._long_key_state[VK_F9] = f9
        try:
            frame = ImageGrab.grab(bbox=self.bbox, all_screens=True).convert("RGB")
        except Exception:
            frame = None
        if frame is not None:
            duplicate = False
            if self._long_last is not None:
                import numpy as np

                a = np.asarray(self._long_last, dtype=np.int16)
                b = np.asarray(frame, dtype=np.int16)
                if a.shape == b.shape:
                    duplicate = float(np.abs(a - b).mean()) < 0.8
            if not duplicate:
                self._long_frames.append(frame)
                self._long_last = frame
                if self._long_hint is not None:
                    try:
                        self._long_hint_label.configure(
                            text=f"滚动滚轮截图 · 已捕获 {len(self._long_frames)} 帧 · F8 完成 / F9 取消"
                        )
                    except tk.TclError:
                        pass
        if len(self._long_frames) >= 120:
            self._finish_longshot()
            return
        self.win.after(250, self._long_capture_tick)

    def _finish_longshot(self) -> None:
        if not self._long_active:
            return
        self._long_active = False
        frames = self._long_frames
        self._destroy_long_hint()
        if len(frames) < 2:
            self.win.deiconify()
            self._set_status("长截图未捕获到滚动内容")
            return
        try:
            from .longshot import stitch_frames

            self._set_status("正在拼接长图…")
            result = stitch_frames(frames)
            if result is None:
                raise RuntimeError("没有可拼接的帧")
            self.base = result.convert("RGB")
            self.annotations = []
            self.history = [[]]
            self.history_index = 0
            self._set_ocr_text("", "长图已生成，可重新识别")
            self._layout()
            self._refresh_canvas()
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()
            self._set_status(
                f"长截图已生成：{self.base.width} × {self.base.height} 像素"
            )
        except Exception as exc:  # noqa: BLE001
            self.win.deiconify()
            messagebox.showerror("长截图失败", str(exc), parent=self.win)

    def _cancel_longshot(self) -> None:
        self._long_active = False
        self._destroy_long_hint()
        self.win.deiconify()
        self.win.lift()
        self._set_status("已取消长截图")

    def _destroy_long_hint(self) -> None:
        hint = self._long_hint
        self._long_hint = None
        if hint is not None:
            try:
                hint.destroy()
            except tk.TclError:
                pass

    # --------------------------------------------------------------- worker
    def _poll_worker(self) -> None:
        if self.closed:
            return
        try:
            while True:
                event = self._worker.get_nowait()
                kind = event[0]
                if kind == "ocr":
                    _, text, elapsed, rows, error = event
                    self._ocr_running = False
                    if error:
                        self.ocr_status.configure(text="识别失败")
                        self._set_ocr_text("", "识别失败")
                        messagebox.showerror("识别失败", error, parent=self.win)
                    else:
                        self._set_ocr_text(text, f"{rows} 行 · {elapsed / 1000:.2f} 秒")
                elif kind == "redact":
                    _, boxes, error = event
                    self._redact_running = False
                    if error:
                        messagebox.showerror("一键打码失败", error, parent=self.win)
                        self._set_status()
                        continue
                    if boxes:
                        for item in boxes:
                            box = getattr(item, "box", item)
                            x0, y0, x1, y1 = box
                            self.annotations.append(
                                Annotation(
                                    "mosaic",
                                    [(x0, y0), (x1, y1)],
                                    self.color,
                                    self.line_width,
                                )
                            )
                        self._snapshot()
                        self._refresh_canvas()
                        self._set_status(f"已自动打码 {len(boxes)} 处，可继续手动补框")
                    else:
                        self._set_status("未发现可自动打码的号码/证件/邮箱/人脸")
                elif kind == "translate":
                    _, text, error = event
                    if error:
                        self.ocr_status.configure(text="翻译失败")
                        messagebox.showerror("翻译失败", error, parent=self.win)
                    else:
                        self.ocr_status.configure(text="翻译完成")
                        self._show_translation(text)
        except queue.Empty:
            pass
        self.win.after(100, self._poll_worker)

    # ----------------------------------------------------------------- close
    def _on_escape(self, _event=None) -> None:
        if self._text_entry is not None:
            self._cancel_text()
            return
        if self._long_active:
            self._cancel_longshot()
            return
        self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self._long_active = False
        self._destroy_long_hint()
        if self._text_entry is not None:
            self._cancel_text()
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self._on_close is not None:
            self._on_close(self)


class PinWindow:
    """A lightweight always-on-top screenshot preview."""

    def __init__(self, root: tk.Misc, image: Image.Image):
        self.image = image.convert("RGB")
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        scale = min(1.0, screen_w * 0.7 / self.image.width, screen_h * 0.7 / self.image.height)
        self.display = self.image.resize(
            (max(1, int(self.image.width * scale)), max(1, int(self.image.height * scale))),
            Image.Resampling.LANCZOS,
        )
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="#111111")
        self.photo = ImageTk.PhotoImage(self.display)
        label = tk.Label(self.win, image=self.photo, borderwidth=0, bg="#111111")
        label.pack(padx=2, pady=2)
        self.win.geometry(
            f"{self.display.width + 4}x{self.display.height + 4}+"
            f"{(screen_w - self.display.width) // 2}+{(screen_h - self.display.height) // 2}"
        )
        self.win.bind("<Button-3>", lambda _e: self.win.destroy())
        self.win.bind("<Escape>", lambda _e: self.win.destroy())
        label.bind("<Button-3>", lambda _e: self.win.destroy())
        self._drag = None
        label.bind("<ButtonPress-1>", self._start_drag)
        label.bind("<B1-Motion>", self._drag_move)
        self.win.lift()

    def _start_drag(self, event) -> None:
        self._drag = (
            event.x_root,
            event.y_root,
            self.win.winfo_x(),
            self.win.winfo_y(),
        )

    def _drag_move(self, event) -> None:
        if self._drag is None:
            return
        x0, y0, wx, wy = self._drag
        self.win.geometry(f"+{wx + event.x_root - x0}+{wy + event.y_root - y0}")
