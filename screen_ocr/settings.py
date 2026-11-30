"""Small settings window: screenshot hotkey, OCR / screenshot mode, auto-copy."""

from __future__ import annotations

import tkinter as tk

from . import ui
from .config import Config
from .hotkey import hotkey_from_event, parse_hotkey


class SettingsWindow:
    def __init__(self, root: tk.Misc, cfg: Config, on_save, on_close=None):
        self.root = root
        self.on_save = on_save
        self._on_close = on_close
        self.closed = False
        self._recording = False
        self._hotkey = cfg.hotkey

        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.title("设置 - 秒取 OCR")
        self.win.configure(bg=ui.BG)
        self.win.attributes("-topmost", True)
        self.win.resizable(False, False)
        ui.set_window_icon(self.win)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<KeyPress>", self._on_key)

        self.auto_var = tk.BooleanVar(value=cfg.auto_copy)
        self.mode_var = tk.StringVar(value=cfg.after_capture)
        self.translate_url = tk.StringVar(value=cfg.translate_url)
        self.translate_key = tk.StringVar(value=cfg.translate_key)
        self._build()

        width, height = ui.S(540), ui.S(580)
        self.win.geometry(f"{width}x{height}")
        self.win.deiconify()
        ui.center_window(self.win, width, height)
        self.win.focus_force()

    def _build(self) -> None:
        pad = ui.S(20)
        outer = tk.Frame(self.win, bg=ui.BG, padx=pad, pady=ui.S(18))
        outer.pack(fill="both", expand=True)

        tk.Label(
            outer, text="设置", bg=ui.BG, fg=ui.TEXT, font=ui.font(17, "bold")
        ).pack(anchor="w")

        row = tk.Frame(outer, bg=ui.BG)
        row.pack(fill="x", pady=(ui.S(20), 0))
        tk.Label(
            row, text="截图快捷键", bg=ui.BG, fg=ui.TEXT, font=ui.font(13)
        ).pack(side="left")
        self.hotkey_btn = tk.Button(
            row,
            text=self._hotkey,
            command=self._record,
            font=ui.font(13),
            bg="#eef1f6",
            fg=ui.TEXT,
            activebackground="#e2e7ef",
            activeforeground=ui.TEXT,
            relief="flat",
            bd=0,
            padx=ui.S(16),
            pady=ui.S(5),
            cursor="hand2",
            highlightthickness=0,
            takefocus=0,
            width=14,
        )
        self.hotkey_btn.pack(side="right")

        self.hint = tk.Label(
            outer,
            text="点击按钮后按下新的组合键；F1–F12 可以单独使用。",
            bg=ui.BG,
            fg=ui.MUTED,
            font=ui.font(11),
            anchor="w",
        )
        self.hint.pack(fill="x", pady=(ui.S(8), 0))

        tk.Label(
            outer,
            text="截图后处理",
            bg=ui.BG,
            fg=ui.TEXT,
            font=ui.font(13, "bold"),
        ).pack(anchor="w", pady=(ui.S(18), 0))
        radio_style = dict(
            bg=ui.BG,
            fg=ui.TEXT,
            activebackground=ui.BG,
            activeforeground=ui.TEXT,
            selectcolor=ui.BG,
            font=ui.font(13),
            bd=0,
            highlightthickness=0,
            anchor="w",
            cursor="hand2",
        )
        self.wechat_radio = tk.Radiobutton(
            outer,
            text="微信式截图（框选后显示工具条）",
            variable=self.mode_var,
            value="wechat",
            command=self._mode_changed,
            **radio_style,
        )
        self.wechat_radio.pack(anchor="w", pady=(ui.S(6), 0))
        self.ocr_radio = tk.Radiobutton(
            outer,
            text="识别文字（框选后直接 OCR）",
            variable=self.mode_var,
            value="ocr",
            command=self._mode_changed,
            **radio_style,
        )
        self.ocr_radio.pack(anchor="w", pady=(ui.S(4), 0))
        self.shot_radio = tk.Radiobutton(
            outer,
            text="仅截图，自动复制图片到剪贴板",
            variable=self.mode_var,
            value="copy",
            command=self._mode_changed,
            **radio_style,
        )
        self.shot_radio.pack(anchor="w", pady=(ui.S(4), 0))

        self.mode_hint = tk.Label(
            outer,
            text="微信式：框选后直接出现工具条，Enter 复制、Esc 退出。",
            bg=ui.BG,
            fg=ui.MUTED,
            font=ui.font(11),
            anchor="w",
            justify="left",
            wraplength=ui.S(480),
        )
        self.mode_hint.pack(fill="x", pady=(ui.S(6), 0))

        self.auto_check = tk.Checkbutton(
            outer,
            text="OCR 结果窗自动复制文本到剪贴板",
            variable=self.auto_var,
            bg=ui.BG,
            fg=ui.TEXT,
            activebackground=ui.BG,
            activeforeground=ui.TEXT,
            selectcolor=ui.BG,
            disabledforeground=ui.MUTED,
            font=ui.font(13),
            bd=0,
            highlightthickness=0,
            anchor="w",
            cursor="hand2",
        )
        self.auto_check.pack(fill="x", pady=(ui.S(14), 0))
        self._mode_changed()

        tk.Label(
            outer,
            text="翻译服务（可选）",
            bg=ui.BG,
            fg=ui.TEXT,
            font=ui.font(13, "bold"),
        ).pack(anchor="w", pady=(ui.S(16), 0))
        url_row = tk.Frame(outer, bg=ui.BG)
        url_row.pack(fill="x", pady=(ui.S(6), 0))
        tk.Label(
            url_row, text="服务地址", bg=ui.BG, fg=ui.TEXT, font=ui.font(12)
        ).pack(side="left")
        tk.Entry(
            url_row,
            textvariable=self.translate_url,
            font=ui.font(12),
            bg="#f7f8fa",
            fg=ui.TEXT,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=ui.BORDER,
            insertbackground=ui.TEXT,
        ).pack(side="right", fill="x", expand=True, padx=(ui.S(10), 0), ipady=ui.S(4))
        key_row = tk.Frame(outer, bg=ui.BG)
        key_row.pack(fill="x", pady=(ui.S(6), 0))
        tk.Label(
            key_row, text="API Key", bg=ui.BG, fg=ui.TEXT, font=ui.font(12)
        ).pack(side="left")
        tk.Entry(
            key_row,
            textvariable=self.translate_key,
            show="*",
            font=ui.font(12),
            bg="#f7f8fa",
            fg=ui.TEXT,
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=ui.BORDER,
            insertbackground=ui.TEXT,
        ).pack(side="right", fill="x", expand=True, padx=(ui.S(10), 0), ipady=ui.S(4))
        tk.Label(
            outer,
            text="LibreTranslate 兼容地址，例如 https://libretranslate.com/translate；留空则关闭翻译。"
            "翻译会把识别文字发送到该服务，API Key 仅保存在本机配置中。",
            bg=ui.BG,
            fg=ui.MUTED,
            font=ui.font(10),
            anchor="w",
            justify="left",
            wraplength=ui.S(480),
        ).pack(fill="x", pady=(ui.S(5), 0))

        footer = tk.Frame(outer, bg=ui.BG)
        footer.pack(side="bottom", fill="x")
        ui.button(footer, "保存", self._save, "primary").pack(side="right")
        ui.button(footer, "取消", self.close, "secondary").pack(
            side="right", padx=(0, ui.S(8))
        )

    # -------------------------------------------------------------- hotkey
    def _record(self) -> None:
        self._recording = True
        self.hotkey_btn.configure(
            text="请按快捷键…", bg=ui.ACCENT_SOFT, fg=ui.ACCENT
        )
        self.hint.configure(text="按下新的快捷键；Esc 取消录制。")
        self.win.focus_force()

    def _stop_record(self) -> None:
        self._recording = False
        self.hotkey_btn.configure(
            text=self._hotkey, bg="#eef1f6", fg=ui.TEXT
        )
        self.hint.configure(text="点击按钮后按下新的组合键；F1–F12 可以单独使用。")

    def _on_key(self, event):
        if not self._recording:
            if event.keysym == "Escape":
                self.close()
                return "break"
            return None
        spec = hotkey_from_event(event)
        if spec == "":
            self._stop_record()
            return "break"
        if spec is None:
            self.hint.configure(
                text="这个按键不能单独使用，请用 F1–F12，或加上 Ctrl / Alt / Shift。"
            )
            return "break"
        try:
            parse_hotkey(spec)
        except ValueError as exc:
            self.hint.configure(text=str(exc))
            return "break"
        self._hotkey = spec
        self._stop_record()
        return "break"

    # --------------------------------------------------------------- mode
    def _mode_changed(self) -> None:
        ocr = self.mode_var.get() == "ocr"
        self.auto_check.configure(
            state="normal" if ocr else "disabled",
            fg=ui.TEXT if ocr else ui.MUTED,
            cursor="hand2" if ocr else "arrow",
        )
        if self.mode_var.get() == "wechat":
            self.mode_hint.configure(
                text="微信式：框选后留在遮罩内，工具条贴着选区；"
                "可移动/缩放选区、标注、长截图、打码，Enter 复制、Esc 退出。"
            )
        elif self.mode_var.get() == "copy":
            self.mode_hint.configure(
                text="仅截图：不识别文字，框选后直接把图片复制到剪贴板。"
            )
        else:
            self.mode_hint.configure(
                text="OCR：框选后显示识别结果；可在结果窗点击“标注编辑”进入微信式编辑器。"
            )

    # --------------------------------------------------------------- save
    def _save(self) -> None:
        mode = self.mode_var.get()
        new_cfg = Config(
            hotkey=self._hotkey,
            auto_copy=self.auto_var.get(),
            ocr_enabled=mode != "copy",
            after_capture=mode,
            translate_url=self.translate_url.get().strip(),
            translate_key=self.translate_key.get().strip(),
        )
        if not self.on_save(new_cfg):
            return
        self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        if self._on_close is not None:
            self._on_close(self)
