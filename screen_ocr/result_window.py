"""Floating result window: editable text, copy, retry, close."""

from __future__ import annotations

import logging
import re
import tkinter as tk

from . import ui

log = logging.getLogger("miaoqu_ocr.result")


class ResultWindow:
    def __init__(
        self,
        root: tk.Misc,
        bbox: tuple,
        hotkey: str,
        on_recapture,
        on_close=None,
        image=None,
        on_edit=None,
    ):
        self.root = root
        self.bbox = bbox
        self.hotkey = hotkey
        self.image = image
        self.on_recapture = on_recapture
        self.on_edit = on_edit
        self._on_close = on_close
        self.closed = False
        self._info = ""

        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.title("秒取 OCR - 识别结果")
        self.win.configure(bg=ui.BG)
        self.win.attributes("-topmost", True)
        ui.set_window_icon(self.win)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<Escape>", lambda _e: self.close())
        self.win.bind("<Control-Return>", lambda _e: self._copy_close())

        self._build()

        width, height = ui.S(660), ui.S(430)
        self.win.minsize(ui.S(400), ui.S(250))
        self.win.geometry(f"{width}x{height}")
        self.win.deiconify()
        ui.place_near(self.win, bbox, width, height)
        self.win.lift()
        self.win.focus_force()
        self.text.focus_set()

    # ------------------------------------------------------------------- UI
    def _build(self) -> None:
        pad = ui.S(16)
        outer = tk.Frame(self.win, bg=ui.BG, padx=pad, pady=ui.S(14))
        outer.pack(fill="both", expand=True)

        head = tk.Frame(outer, bg=ui.BG)
        head.pack(fill="x")
        tk.Label(
            head,
            text="识别结果",
            bg=ui.BG,
            fg=ui.TEXT,
            font=ui.font(16, "bold"),
        ).pack(side="left")
        tk.Label(
            head,
            text="本地离线",
            bg=ui.ACCENT_SOFT,
            fg=ui.ACCENT,
            font=ui.font(11),
            padx=ui.S(8),
            pady=ui.S(2),
        ).pack(side="left", padx=(ui.S(10), 0))
        tk.Label(
            head,
            text=f"{self.hotkey} 重新截图    Esc 关闭",
            bg=ui.BG,
            fg=ui.MUTED,
            font=ui.font(11),
        ).pack(side="right")

        bordered = tk.Frame(outer, bg=ui.BORDER)
        bordered.pack(fill="both", expand=True, pady=(ui.S(12), 0))
        body = tk.Frame(bordered, bg=ui.BG)
        body.pack(fill="both", expand=True, padx=1, pady=1)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)

        self.text = tk.Text(
            body,
            wrap="word",
            width=1,
            height=1,
            font=ui.font(15),
            bg=ui.BG,
            fg=ui.TEXT,
            relief="flat",
            bd=0,
            padx=ui.S(12),
            pady=ui.S(10),
            insertbackground=ui.TEXT,
            selectbackground="#cfe0ff",
            selectforeground=ui.TEXT,
            highlightthickness=0,
            spacing3=ui.S(2),
            undo=True,
        )
        scroll = tk.Scrollbar(
            body,
            command=self.text.yview,
            width=ui.S(10),
            relief="flat",
            bd=0,
            troughcolor=ui.PANEL,
            bg=ui.BORDER,
            activebackground="#c9cfd8",
            highlightthickness=0,
        )
        self.hscroll = tk.Scrollbar(
            body,
            orient="horizontal",
            command=self.text.xview,
            width=ui.S(10),
            relief="flat",
            bd=0,
            troughcolor=ui.PANEL,
            bg=ui.BORDER,
            activebackground="#c9cfd8",
            highlightthickness=0,
        )
        self.text.configure(yscrollcommand=scroll.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        self.hscroll.grid(row=1, column=0, sticky="ew")
        self.hscroll.grid_remove()

        self.text.tag_configure("muted", foreground=ui.MUTED)
        self.text.tag_configure("error", foreground=ui.DANGER)
        self._set_editable(False)

        bar = tk.Frame(outer, bg=ui.BG)
        bar.pack(fill="x", pady=(ui.S(12), 0))
        self.info = tk.Label(
            bar, text="", bg=ui.BG, fg=ui.MUTED, font=ui.font(12), anchor="w"
        )
        self.info.pack(side="left")

        self.copy_btn = ui.button(bar, "复制文本", self._copy, "primary")
        self.copy_btn.pack(side="right")
        self.copy_image_btn = ui.button(
            bar, "复制截图", self._copy_image, "secondary"
        )
        self.copy_image_btn.pack(side="right", padx=(0, ui.S(8)))
        self.edit_btn = ui.button(bar, "标注编辑", self._edit, "secondary")
        self.edit_btn.pack(side="right", padx=(0, ui.S(8)))
        ui.button(bar, "重新截图", self._recapture, "secondary").pack(
            side="right", padx=(0, ui.S(8))
        )
        ui.button(bar, "关闭", self.close, "ghost").pack(
            side="right", padx=(0, ui.S(8))
        )

    # --------------------------------------------------------------- states
    def _apply_text_style(self, text: str) -> None:
        """A table-like result is shown in a fixed-width font, unwrapped, so the
        original columns line up."""
        table_like = any(
            re.search(r"\S {2,}\S", line) for line in text.splitlines()
        )
        if table_like:
            self.text.configure(
                font=ui.mono_font(14),
                wrap="none",
                xscrollcommand=self.hscroll.set,
            )
            self.hscroll.grid()
            self.text.xview_moveto(0)
        else:
            self.text.configure(
                font=ui.font(15),
                wrap="word",
                xscrollcommand="",
            )
            self.hscroll.grid_remove()

    def _set_editable(self, editable: bool) -> None:
        self.text.configure(state="normal" if editable else "disabled")

    def set_loading(self, message: str = "正在识别…") -> None:
        if self.closed:
            return
        self._apply_text_style("")
        self._set_editable(True)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", message, "muted")
        self._set_editable(False)
        self.info.configure(text="")

    def set_result(self, text: str, elapsed_ms: float, lines: int, copied: bool) -> None:
        log.info("set_result lines=%s chars=%s copied=%s", lines, len(text), copied)
        if self.closed:
            return
        self._apply_text_style(text)
        self._set_editable(True)
        self.text.delete("1.0", "end")
        if not text:
            self.text.insert("1.0", "未识别到文字，请重新框选。", "muted")
            self._set_editable(False)
            self._info = ""
            self.info.configure(text="未识别到文字")
            return
        self.text.insert("1.0", text)
        self._set_editable(True)
        self._info = f"{lines} 行 · {elapsed_ms / 1000:.2f} 秒"
        prefix = "文本已复制到剪贴板 · " if copied else ""
        self.info.configure(text=f"{prefix}{self._info}")
        self.win.lift()
        self.text.focus_set()

    def set_error(self, message: str) -> None:
        if self.closed:
            return
        self._apply_text_style("")
        self._set_editable(True)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", f"识别失败：{message}", "error")
        self._set_editable(False)
        self._info = ""
        self.info.configure(text="识别失败")

    # -------------------------------------------------------------- actions
    def _copy(self) -> bool:
        try:
            data = self.text.get("sel.first", "sel.last")
        except tk.TclError:
            data = self.text.get("1.0", "end-1c")
        data = data.strip()
        if not data:
            return False
        ok = ui.set_clipboard_text(data)
        if not ok:
            try:
                self.win.clipboard_clear()
                self.win.clipboard_append(data)
                self.win.update_idletasks()
                ok = True
            except tk.TclError:
                ok = False
        if ok:
            suffix = f" · {self._info}" if self._info else ""
            self.info.configure(text=f"文本已复制到剪贴板{suffix}")
            self._flash_copy(self.copy_btn, "复制文本")
        return ok

    def _copy_image(self) -> bool:
        if self.image is None:
            self.info.configure(text="没有可复制的截图")
            return False
        width, height = self.image.size
        ok = ui.set_clipboard_image(self.image)
        if ok:
            self.info.configure(
                text=f"截图已复制到剪贴板 · {width} × {height} 像素"
            )
            self._flash_copy(self.copy_image_btn, "复制截图")
        else:
            self.info.configure(text="截图复制失败，请重试")
        return ok

    def _flash_copy(self, button: tk.Button, label: str) -> None:
        button.configure(text="已复制")
        self.win.after(1200, lambda: self._reset_button(button, label))

    def _reset_button(self, button: tk.Button, label: str) -> None:
        if not self.closed:
            try:
                button.configure(text=label)
            except tk.TclError:
                pass

    def _copy_close(self) -> None:
        self._copy()
        self.close()

    def _recapture(self) -> None:
        self.close()
        self.on_recapture()

    def _edit(self) -> None:
        log.info("edit requested")
        if self.on_edit is None or self.image is None:
            return
        text = self.text.get("1.0", "end-1c")
        self.close()
        self.on_edit(self.image, text, self.bbox)

    def close(self) -> None:
        if self.closed:
            return
        log.info("result window closed")
        self.closed = True
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self._on_close is not None:
            self._on_close(self)
