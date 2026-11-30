"""Floating panels used by the screenshot overlay.

PinWindow keeps a finished screenshot on top of other windows; OcrPanel shows
extracted text next to the selection; TranslateWindow shows an optional
translation.  All three are deliberately plain Toplevels so the full-screen
overlay can stay interactive underneath.
"""

from __future__ import annotations

import re
import tkinter as tk

from PIL import Image, ImageTk

from . import ui

_LANGS = {
    "中文": "zh",
    "English": "en",
    "日本語": "ja",
    "한국어": "ko",
}


class PinWindow:
    """A lightweight always-on-top screenshot preview."""

    def __init__(self, root: tk.Misc, image: Image.Image):
        self.image = image.convert("RGB")
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        scale = min(
            1.0,
            screen_w * 0.7 / self.image.width,
            screen_h * 0.7 / self.image.height,
        )
        self.display = self.image.resize(
            (
                max(1, int(self.image.width * scale)),
                max(1, int(self.image.height * scale)),
            ),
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
            f"{(screen_w - self.display.width) // 2}+"
            f"{(screen_h - self.display.height) // 2}"
        )
        self.close_btn = tk.Button(
            self.win,
            text="×",
            command=self.win.destroy,
            font=ui.font(13, "bold"),
            bg="#1f2023",
            fg="#ffffff",
            activebackground="#d93a3a",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=0,
            pady=0,
            takefocus=0,
            highlightthickness=0,
            cursor="hand2",
        )
        self.close_btn.place(
            relx=1.0, x=-ui.S(4), y=ui.S(4), width=ui.S(24), height=ui.S(24),
            anchor="ne",
        )
        self.win.bind("<Button-3>", lambda _e: self.win.destroy())
        self.win.bind("<Escape>", lambda _e: self.win.destroy())
        label.bind("<Button-3>", lambda _e: self.win.destroy())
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
        drag = getattr(self, "_drag", None)
        if drag is None:
            return
        x0, y0, wx, wy = drag
        self.win.geometry(f"+{wx + event.x_root - x0}+{wy + event.y_root - y0}")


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
