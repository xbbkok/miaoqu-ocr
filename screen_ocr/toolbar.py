"""Dark icon toolbar that follows the screenshot selection."""

from __future__ import annotations

import tkinter as tk

from . import ui
from .annotations import PALETTE
from .icons import confirm_color, icon_photo

BG = "#1f2023"
BORDER = "#3a3c40"
HOVER = "#34363b"
ACTIVE = "#07c160"
FG = "#f5f5f5"
MUTED = "#a8abb0"

_TOOLS = (
    ("rect", "矩形"),
    ("line", "横线"),
    ("arrow", "箭头"),
    ("pen", "画笔"),
    ("mosaic", "马赛克画笔"),
    ("mosaic_rect", "矩形打码"),
    ("text", "文字"),
)

_ACTIONS = (
    ("undo", "撤销 (Ctrl+Z)", "undo"),
    ("redo", "重做 (Ctrl+Y)", "redo"),
    ("save", "保存 (Ctrl+S)", "save"),
    ("pin", "置顶到桌面", "pin"),
    ("scroll", "滚动截图", "longshot"),
    ("redact", "一键打码", "auto_redact"),
    ("ocr", "提取文字", "extract_text"),
)

_MOSAIC_STYLES = (
    ("blur", "模糊"),
    ("pixel", "马赛克"),
    ("solid", "纯色"),
)


class Toolbar(tk.Frame):
    def __init__(self, parent, controller):
        super().__init__(
            parent,
            bg=BG,
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            takefocus=0,
        )
        self.controller = controller
        self.current_tool = getattr(controller, "tool", None)
        self._images = {}
        self._tool_buttons: dict[str, tk.Button] = {}
        self._action_buttons: dict[str, tk.Button] = {}
        self._swatches: dict[str, tk.Canvas] = {}
        self._width_buttons: dict[int, tk.Button] = {}
        self._style_buttons: dict[str, tk.Button] = {}
        self.mosaic_style = getattr(controller, "mosaic_style", "blur")
        self._tip = None
        self._tip_job = None
        self._tip_text = ""
        self._tool_group: list[tk.Widget] = []
        self._extra_group: list[tk.Widget] = []

        self._options_row = tk.Frame(self, bg=BG)
        self._options_row.pack(fill="x", padx=ui.S(6), pady=(ui.S(5), 0))
        self._main = tk.Frame(self, bg=BG)
        self._main.pack(fill="x", padx=ui.S(6), pady=ui.S(5))
        self._color_group = tk.Frame(self._options_row, bg=BG)
        self._width_group = tk.Frame(self._options_row, bg=BG)
        self._style_group = tk.Frame(self._options_row, bg=BG)
        self._build_options()
        self._build_main()
        self._options_row.pack_forget()
        self.set_color(getattr(controller, "color", PALETTE[0]))
        self.set_width(getattr(controller, "line_width", 4))
        self.set_mosaic_style(self.mosaic_style)
        self.set_history(False, False)

    # ----------------------------------------------------------------- build
    def _build_options(self) -> None:
        label = tk.Label(
            self._color_group,
            text="颜色",
            bg=BG,
            fg=MUTED,
            font=ui.font(10),
        )
        label.pack(side="left", padx=(0, ui.S(4)))
        for color in PALETTE:
            swatch = tk.Canvas(
                self._color_group,
                width=ui.S(15),
                height=ui.S(15),
                bg=color,
                highlightthickness=2,
                highlightbackground=BG,
                bd=0,
                takefocus=0,
                cursor="hand2",
            )
            swatch.pack(side="left", padx=ui.S(2))
            swatch.bind("<Button-1>", lambda _e, c=color: self.controller.set_color(c))
            self._swatches[color] = swatch

        self._separator(self._width_group)
        tk.Label(
            self._width_group, text="粗细", bg=BG, fg=MUTED, font=ui.font(10)
        ).pack(side="left", padx=(0, ui.S(4)))
        for width in (2, 4, 6):
            btn = tk.Button(
                self._width_group,
                text=str(width),
                command=lambda w=width: self.controller.set_width(w),
                font=ui.font(10, "bold"),
                bg=BG,
                fg=FG,
                activebackground=HOVER,
                activeforeground=FG,
                relief="flat",
                bd=0,
                padx=ui.S(5),
                pady=0,
                takefocus=0,
                highlightthickness=0,
                cursor="hand2",
            )
            btn.pack(side="left", padx=ui.S(2))
            self._width_buttons[width] = btn

        self._separator(self._style_group)
        tk.Label(
            self._style_group, text="样式", bg=BG, fg=MUTED, font=ui.font(10)
        ).pack(side="left", padx=(0, ui.S(4)))
        for key, text in _MOSAIC_STYLES:
            btn = tk.Button(
                self._style_group,
                text=text,
                command=lambda k=key: self.controller.set_mosaic_style(k),
                font=ui.font(10, "bold"),
                bg=BG,
                fg=FG,
                activebackground=HOVER,
                activeforeground=FG,
                relief="flat",
                bd=0,
                padx=ui.S(5),
                pady=0,
                takefocus=0,
                highlightthickness=0,
                cursor="hand2",
            )
            btn.pack(side="left", padx=ui.S(2))
            self._style_buttons[key] = btn

    def _build_main(self) -> None:
        for key, label in _TOOLS:
            btn = self._icon_button(key, self._main, lambda k=key: self._toggle_tool(k))
            btn.pack(side="left", padx=ui.S(1))
            self._tool_buttons[key] = btn
            self._tool_group.append(btn)
            self._bind_tip(btn, label)

        self._separator(self._main)
        for key, tip, method in _ACTIONS[:2]:
            btn = self._icon_button(
                key,
                self._main,
                getattr(self.controller, method),
            )
            btn.pack(side="left", padx=ui.S(1))
            self._action_buttons[key] = btn
            self._bind_tip(btn, tip)

        self._separator(self._main)
        for key, tip, method in _ACTIONS[2:]:
            btn = self._icon_button(
                key, self._main, getattr(self.controller, method)
            )
            btn.pack(side="left", padx=ui.S(1))
            self._action_buttons[key] = btn
            self._extra_group.append(btn)
            self._bind_tip(btn, tip)

        self._separator(self._main)
        check = self._icon_button(
            "check",
            self._main,
            self.controller.confirm,
            color=confirm_color(),
        )
        check.pack(side="left", padx=(ui.S(2), ui.S(1)))
        self._action_buttons["check"] = check
        self._bind_tip(check, "完成并复制 (Enter)")

        close = self._icon_button("close", self._main, self.controller.close)
        close.pack(side="left", padx=ui.S(1))
        self._action_buttons["close"] = close
        self._bind_tip(close, "关闭 (Esc)")

    def _icon_button(self, name, parent, command, color="#ffffff") -> tk.Button:
        photo = icon_photo(name, ui.S(19), color)
        self._images[name] = photo

        def invoke():
            command()

        return tk.Button(
            parent,
            image=photo,
            command=invoke,
            width=ui.S(28),
            height=ui.S(28),
            bg=BG,
            activebackground=HOVER,
            relief="flat",
            bd=0,
            padx=0,
            pady=0,
            takefocus=0,
            highlightthickness=0,
            cursor="hand2",
        )

    def _separator(self, parent) -> None:
        tk.Frame(parent, bg=BORDER, width=1, height=ui.S(18)).pack(
            side="left", padx=ui.S(5)
        )

    # --------------------------------------------------------------- states
    def _toggle_tool(self, key: str) -> None:
        self.controller.set_tool(None if self.current_tool == key else key)
        self.controller.focus_canvas()

    def _layout_options(self, tool: str | None) -> None:
        for group in (self._color_group, self._width_group, self._style_group):
            group.pack_forget()
        self._color_group.pack(side="left")
        if tool != "mosaic_rect":
            self._width_group.pack(side="left")
        if tool in ("mosaic", "mosaic_rect"):
            self._style_group.pack(side="left")

    def set_tool(self, tool: str | None) -> None:
        self.current_tool = tool
        for key, btn in self._tool_buttons.items():
            active = key == tool
            btn.configure(
                bg=ACTIVE if active else BG,
                activebackground=ACTIVE if active else HOVER,
            )
        if tool is None:
            self._options_row.pack_forget()
        else:
            self._layout_options(tool)
            self._options_row.pack(
                fill="x", padx=ui.S(6), pady=(ui.S(5), 0), before=self._main
            )

    def set_mosaic_style(self, style: str) -> None:
        self.mosaic_style = style
        for key, btn in self._style_buttons.items():
            active = key == style
            btn.configure(
                bg=ACTIVE if active else BG,
                activebackground=ACTIVE if active else HOVER,
            )

    def set_color(self, color: str) -> None:
        for value, swatch in self._swatches.items():
            swatch.configure(
                highlightbackground=ACTIVE if value == color else BG
            )

    def set_width(self, width: int) -> None:
        for value, btn in self._width_buttons.items():
            active = value == width
            btn.configure(
                bg=ACTIVE if active else BG,
                activebackground=ACTIVE if active else HOVER,
            )

    def set_history(self, can_undo: bool, can_redo: bool) -> None:
        self._action_buttons["undo"].configure(
            state="normal" if can_undo else "disabled"
        )
        self._action_buttons["redo"].configure(
            state="normal" if can_redo else "disabled"
        )

    def set_drawing_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for btn in self._tool_buttons.values():
            btn.configure(state=state)
        for key in ("undo", "redo", "redact", "ocr"):
            self._action_buttons[key].configure(state=state)
        if not enabled:
            self._options_row.pack_forget()
            self.current_tool = None

    def set_long_preview(self, drawing: bool) -> None:
        """Long-image preview: annotation tools on, capture actions off."""
        state = "normal" if drawing else "disabled"
        for btn in self._tool_buttons.values():
            btn.configure(state=state)
        for key in ("undo", "redo"):
            self._action_buttons[key].configure(state=state)
        for key in ("scroll", "redact", "ocr"):
            self._action_buttons[key].configure(state="disabled")
        if not drawing:
            self._options_row.pack_forget()
            self.current_tool = None

    # -------------------------------------------------------------- placement
    def place_for(self, selection, screen_w: int, screen_h: int, work=None) -> None:
        self.place(x=0, y=0)
        self.update_idletasks()
        width = max(1, self.winfo_reqwidth())
        height = max(1, self.winfo_reqheight())
        gap = ui.S(10)
        left, top, right, bottom = work or (0, 0, screen_w, screen_h)

        x = selection.x1 + gap
        if x + width > right:
            x = selection.x0 - width - gap
        if x < left:
            x = min(max(selection.x1 - width, left), max(left, right - width))

        y = selection.y1 + gap
        if y + height > bottom:
            y = selection.y0 - height - gap
        if y < top:
            y = min(max(selection.y1 - height, top), max(top, bottom - height))

        self.place(x=int(x), y=int(y))
        self.lift()

    def hide(self) -> None:
        self._hide_tip()
        self.place_forget()

    # --------------------------------------------------------------- tooltip
    def _bind_tip(self, widget: tk.Widget, text: str) -> None:
        widget.bind(
            "<Enter>",
            lambda _e, w=widget, t=text: self._schedule_tip(w, t),
            add="+",
        )
        widget.bind("<Leave>", lambda _e: self._hide_tip(), add="+")
        widget.bind("<ButtonPress>", lambda _e: self._hide_tip(), add="+")

    def _schedule_tip(self, widget: tk.Widget, text: str) -> None:
        self._hide_tip()
        try:
            if str(widget.cget("state")) == "disabled":
                return
        except tk.TclError:
            return
        self._tip_text = text
        self._tip_job = self.after(450, self._show_tip)

    def _show_tip(self) -> None:
        self._tip_job = None
        if not self._tip_text:
            return
        try:
            x = self.winfo_pointerx() + ui.S(10)
            y = self.winfo_pointery() + ui.S(16)
        except tk.TclError:
            return
        tip = tk.Toplevel(self)
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        frame = tk.Frame(tip, bg="#0d0e10", padx=ui.S(8), pady=ui.S(4))
        frame.pack()
        tk.Label(
            frame,
            text=self._tip_text,
            bg="#0d0e10",
            fg="#ffffff",
            font=ui.font(10),
        ).pack()
        tip.geometry(f"+{x}+{y}")
        self._tip = tip

    def _hide_tip(self) -> None:
        if self._tip_job is not None:
            try:
                self.after_cancel(self._tip_job)
            except tk.TclError:
                pass
            self._tip_job = None
        tip = self._tip
        self._tip = None
        if tip is not None:
            try:
                tip.destroy()
            except tk.TclError:
                pass

    def destroy(self) -> None:
        self._hide_tip()
        super().destroy()

