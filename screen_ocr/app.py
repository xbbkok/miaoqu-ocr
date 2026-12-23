"""Tray application: hotkey / icon -> region capture -> local Indra OCR -> text."""

from __future__ import annotations

import ctypes
import logging
import queue
import sys
import threading
import tkinter as tk
import traceback
from tkinter import messagebox

from PIL import Image, ImageGrab

from . import single_instance, ui
from .annotations import Annotation
from .capture import virtual_screen
from .config import Config, config_path, load_config, save_config
from .engine import OCREngine
from .hotkey import GlobalHotkey, HotkeyError
from .overlay import CaptureOverlay
from .result_window import ResultWindow
from .settings import SettingsWindow
from .tray import TrayIcon

log = logging.getLogger("miaoqu_ocr")


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.cfg: Config = load_config()
        self.q: queue.Queue = queue.Queue()
        self.engine = OCREngine()
        self.hotkey = GlobalHotkey(lambda: self.q.put(("capture",)))
        self.server = single_instance.CaptureServer(lambda: self.q.put(("capture",)))
        self.tray = None
        self._pending_notifications: list[tuple[str, str]] = []
        self._selector: CaptureOverlay | None = None
        self._result: ResultWindow | None = None
        self._settings: SettingsWindow | None = None
        self._last_shot: Image.Image | None = None
        self._last_bbox: tuple | None = None
        self._token = 0
        self._quitting = False
        self._engine_started = False

    # ------------------------------------------------------------- lifecycle
    def start(self) -> None:
        try:
            self.server.start()
        except Exception:  # noqa: BLE001
            log.exception("single-instance server unavailable")
        self._start_tray()
        if self.cfg.after_capture != "copy":
            threading.Thread(
                target=_warm_cv2, daemon=True, name="warm-cv2"
            ).start()
        if self.cfg.after_capture == "ocr":
            self._start_engine()
        try:
            self.hotkey.start(self.cfg.hotkey)
        except HotkeyError as exc:
            self._notify("快捷键注册失败", f"{exc}\n可在托盘菜单中选择“设置”更换快捷键。")
        self.root.after(80, self._poll)
        if "--background" not in sys.argv:
            # A double-click on the exe should land straight in the capture UI.
            self.root.after(350, lambda: self.q.put(("capture",)))

    def _start_engine(self) -> None:
        if self._engine_started:
            return
        self._engine_started = True
        threading.Thread(target=self._load_engine, daemon=True, name="ocr-load").start()

    def _load_engine(self) -> None:
        try:
            self.engine.ensure_loaded()
            self.q.put(("engine_ready",))
        except Exception as exc:  # noqa: BLE001
            log.exception("engine load failed")
            self.q.put(("engine_error", str(exc)))

    def _poll(self) -> None:
        while True:
            try:
                event = self.q.get_nowait()
            except queue.Empty:
                break
            kind = event[0]
            if kind == "capture":
                self._begin_capture()
            elif kind == "settings":
                self._open_settings()
            elif kind == "about":
                self._show_about()
            elif kind == "quit":
                self._quit()
                return
            elif kind == "ocr_done":
                self._ocr_done(*event[1:])
            elif kind == "engine_ready":
                if self.cfg.after_capture != "copy":
                    self._notify(
                        "秒取 OCR",
                        f"OCR 引擎已就绪。按 {self.cfg.hotkey} 或双击托盘图标截图。",
                    )
            elif kind == "engine_error":
                self._notify("OCR 模型加载失败", self._short(event[1]))
        self._flush_notifications()
        self.root.after(80, self._poll)

    # --------------------------------------------------------------- capture
    def _begin_capture(self) -> None:
        if self._quitting or self._selector is not None:
            return
        self._close_result()
        self._close_selector()
        if self.cfg.after_capture == "ocr":
            self._start_engine()
        try:
            self._selector = CaptureOverlay(
                self.root,
                self.engine,
                self.cfg,
                mode=self.cfg.after_capture,
                on_done=self._overlay_done,
                on_pin_edit=self._edit_pinned,
            )
        except Exception as exc:  # noqa: BLE001
            self._selector = None
            log.exception("capture failed")
            self._notify("截图失败", self._short(str(exc)))

    def _overlay_done(self, action, image, bbox, shot) -> None:
        log.info("overlay done action=%s bbox=%s", action, bbox)
        self._selector = None
        if shot is not None:
            self._last_shot = shot
            self._last_bbox = bbox
        if self._quitting:
            return
        if action == "copied":
            if image is not None:
                width, height = image.size
                self._notify(
                    "秒取 OCR",
                    f"截图已复制到剪贴板（{width} × {height} 像素）。",
                )
            return
        if action == "copy_failed":
            log.error("clipboard image write failed")
            self._notify("截图复制失败", "剪贴板可能被其他程序占用，请重试。")
            return
        if action != "ocr" or image is None or bbox is None:
            return
        self._token += 1
        token = self._token
        self._start_engine()
        try:
            self._result = ResultWindow(
                self.root,
                bbox,
                self.cfg.hotkey,
                on_recapture=self._begin_capture,
                on_close=self._result_closed,
                image=image,
                on_edit=self._edit_result,
            )
            if self.engine.ready:
                self._result.set_loading("正在识别…")
            else:
                self._result.set_loading("正在加载 OCR 模型，请稍候…")
        except Exception as exc:  # noqa: BLE001
            log.exception("result window failed")
            self._notify("无法显示识别结果", self._short(str(exc)))
            return
        threading.Thread(
            target=self._ocr_job, args=(token, image), daemon=True, name="ocr"
        ).start()

    def _close_selector(self) -> None:
        overlay = self._selector
        self._selector = None
        if overlay is not None:
            overlay.close()

    def _edit_result(self, image, text, bbox) -> None:
        log.info("reopen overlay for editing bbox=%s", bbox)
        self._close_result()
        if self._quitting or self._selector is not None:
            return
        shot = self._last_shot
        if shot is None:
            shot = self._fallback_shot(image, bbox)
        self._start_engine()
        try:
            self._selector = CaptureOverlay(
                self.root,
                self.engine,
                self.cfg,
                mode="wechat",
                on_done=self._overlay_done,
                shot=shot,
                bbox=bbox,
                initial_text=text,
                on_pin_edit=self._edit_pinned,
            )
        except Exception as exc:  # noqa: BLE001
            self._selector = None
            log.exception("editor overlay failed")
            self._notify("无法打开编辑器", self._short(str(exc)))

    def _edit_pinned(self, action, session, info=None) -> None:
        kind = (session or {}).get("kind")
        log.info("pin action=%s kind=%s", action, kind)
        if self._quitting:
            return
        if action == "new":
            self._close_result()
            if self._selector is not None:
                self._close_selector()
            self._begin_capture()
            return
        if not isinstance(session, dict):
            return
        if self._selector is not None:
            self._close_selector()
        self._close_result()
        try:
            if action == "inplace" and info is not None:
                self._open_pinned_inplace(session, info)
            else:
                self._open_pinned_original(session)
        except Exception as exc:  # noqa: BLE001
            self._selector = None
            log.exception("pinned editor overlay failed")
            self._notify("无法打开编辑器", self._short(str(exc)))

    def _open_pinned_original(self, session) -> None:
        original = session.get("origin") or session
        if original.get("kind") == "long":
            self._selector = CaptureOverlay(
                self.root,
                self.engine,
                self.cfg,
                mode="wechat",
                on_done=self._overlay_done,
                annotations=original.get("annotations"),
                long_image=original.get("long_image"),
                on_pin_edit=self._edit_pinned,
            )
        else:
            self._selector = CaptureOverlay(
                self.root,
                self.engine,
                self.cfg,
                mode="wechat",
                on_done=self._overlay_done,
                shot=original.get("shot"),
                bbox=original.get("bbox"),
                annotations=original.get("annotations"),
                on_pin_edit=self._edit_pinned,
            )

    def _open_pinned_inplace(self, session, info) -> None:
        """Edit a pinned screenshot at its current screen position and size.

        The existing pinned image (with its annotations) is redrawn at the
        pinned window's moved/scaled rect and edited there; the desktop behind
        stays visible instead of turning black.
        """
        vx, vy, vw, vh = virtual_screen()
        rect = info
        pin_image = None
        if isinstance(info, dict):
            rect = info.get("rect")
            pin_image = info.get("image")
        orig_annotations = session.get("annotations") or []
        base = None
        origin_x = origin_y = 0
        try:
            if session.get("kind") == "long":
                base = session.get("long_image")
                if base is None:
                    raise ValueError("missing pinned long image")
                base = base.convert("RGB")
                origin_x, origin_y = 0, 0
            else:
                shot = session.get("shot")
                bbox = session.get("bbox")
                if shot is None or bbox is None:
                    raise ValueError("missing pinned screenshot area")
                origin_x = int(round(bbox[0] - vx))
                origin_y = int(round(bbox[1] - vy))
                x1 = int(round(bbox[2] - vx))
                y1 = int(round(bbox[3] - vy))
                base = shot.crop((origin_x, origin_y, x1, y1)).convert("RGB")
        except Exception:
            base = None
        if base is not None:
            try:
                lo, hi = base.convert("L").getextrema()
                if hi - lo <= 2 and pin_image is not None:
                    plo, phi = pin_image.convert("L").getextrema()
                    if phi - plo > 2:
                        base = None
            except Exception:
                pass
        if base is None:
            if pin_image is None:
                raise ValueError("missing pinned image")
            base = pin_image.convert("RGB")
            orig_annotations = []
            origin_x = origin_y = 0
        base_w, base_h = base.size
        if base_w <= 0 or base_h <= 0:
            raise ValueError("empty pinned image")
        if not isinstance(rect, (tuple, list)) or len(rect) != 4:
            raise ValueError("missing pinned rect")
        px, py, pw, ph = (int(value) for value in rect)
        cx = int(round(px - vx))
        cy = int(round(py - vy))
        dw = max(1, min(int(pw), vw))
        dh = max(1, min(int(ph), vh))
        cx = min(max(0, cx), max(0, vw - dw))
        cy = min(max(0, cy), max(0, vh - dh))
        display = base.resize((dw, dh), Image.Resampling.LANCZOS)
        try:
            backdrop = ImageGrab.grab(all_screens=True).convert("RGB")
        except Exception:
            backdrop = None
        if backdrop is None or backdrop.size != (vw, vh):
            original_shot = session.get("shot")
            if original_shot is not None:
                backdrop = original_shot.convert("RGB")
                if backdrop.size != (vw, vh):
                    backdrop = backdrop.resize((vw, vh), Image.Resampling.LANCZOS)
            else:
                backdrop = Image.new("RGB", (vw, vh), (32, 34, 38))
        backdrop = backdrop.copy()
        sx = dw / base_w
        sy = dh / base_h
        scale = (sx + sy) / 2.0
        annotations: list[Annotation] = []
        for ann in orig_annotations:
            points = [
                (
                    cx + (x - origin_x) * sx,
                    cy + (y - origin_y) * sy,
                )
                for x, y in ann.points
            ]
            annotations.append(
                Annotation(
                    ann.kind,
                    points,
                    ann.color,
                    max(1, int(round(ann.width * scale))),
                    ann.text,
                    max(8, int(round(ann.font_size * sy))),
                    ann.style,
                )
            )
        bbox = (vx + cx, vy + cy, vx + cx + dw, vy + cy + dh)
        log.info(
            "pinned in-place edit kind=%s rect=%s scale=%.3f",
            session.get("kind"),
            (cx, cy, dw, dh),
            scale,
        )
        self._selector = CaptureOverlay(
            self.root,
            self.engine,
            self.cfg,
            mode="wechat",
            on_done=self._overlay_done,
            shot=backdrop,
            bbox=bbox,
            annotations=annotations,
            on_pin_edit=self._edit_pinned,
            origin_session=session.get("origin") or session,
            pin_anchor=bbox,
            dim=False,
            edit_base=display,
        )

    def _fallback_shot(self, image, bbox) -> Image.Image:
        try:
            shot = ImageGrab.grab(all_screens=True).convert("RGB")
        except Exception:
            shot = Image.new("RGB", (1920, 1080), (24, 24, 24))
        try:
            vx, vy, _vw, _vh = virtual_screen()
            shot.paste(image, (int(bbox[0]) - vx, int(bbox[1]) - vy))
        except Exception:
            log.exception("could not paste the saved crop into a screen shot")
        return shot

    def _ocr_job(self, token: int, image) -> None:
        try:
            text, elapsed, lines = self.engine.recognize(image)
            self.q.put(("ocr_done", token, text, elapsed, lines, None))
        except Exception as exc:  # noqa: BLE001
            log.exception("ocr failed")
            self.q.put(("ocr_done", token, "", 0.0, 0, str(exc)))

    def _ocr_done(
        self,
        token: int,
        text: str,
        elapsed: float,
        lines: int,
        error: str | None,
    ) -> None:
        if token != self._token or self._result is None or self._quitting:
            return
        if error:
            self._result.set_error(self._short(error, 300))
            self._notify("识别失败", self._short(error))
            return
        copied = False
        if text and self.cfg.auto_copy:
            copied = ui.set_clipboard_text(text)
        self._result.set_result(text, elapsed, lines, copied)

    # -------------------------------------------------------------- windows
    def _close_result(self) -> None:
        window = self._result
        self._result = None
        if window is not None:
            window.close()

    def _result_closed(self, window: ResultWindow) -> None:
        if self._result is window:
            self._result = None

    def _open_settings(self) -> None:
        if self._settings is not None:
            self._settings.win.lift()
            self._settings.win.focus_force()
            return
        self._settings = SettingsWindow(
            self.root,
            self.cfg,
            on_save=self._apply_settings,
            on_close=self._settings_closed,
        )

    def _settings_closed(self, window: SettingsWindow) -> None:
        if self._settings is window:
            self._settings = None

    def _apply_settings(self, new_cfg: Config) -> bool:
        old_cfg = self.cfg
        try:
            self.hotkey.start(new_cfg.hotkey)
        except HotkeyError as exc:
            try:
                self.hotkey.start(old_cfg.hotkey)
            except HotkeyError:
                pass
            parent = self._settings.win if self._settings else self.root
            messagebox.showerror("设置", str(exc), parent=parent)
            return False
        self.cfg = new_cfg
        save_config(new_cfg)
        if new_cfg.after_capture == "ocr":
            self._start_engine()
        try:
            if self.tray is not None:
                self.tray.set_hotkey(new_cfg.hotkey)
        except Exception:
            log.exception("tray hotkey update failed")
        return True

    def _show_about(self) -> None:
        model = self.engine.model_dir
        location = str(model) if model else "首次使用时从 Hugging Face 下载"
        messagebox.showinfo(
            "关于秒取 OCR",
            f"{ui.APP_NAME} {ui.VERSION}\n\n"
            f"双击托盘图标或按 {self.cfg.hotkey}，框选屏幕区域；"
            "默认进入微信式工具条，Enter 复制、Esc 退出。\n"
            "设置中可选择微信式截图、截图后直接 OCR 或仅截图复制。\n"
            "识别完全在本机离线完成（Indra OCR，支持 80+ 种语言，无需 GPU）。\n\n"
            f"模型目录：{location}\n"
            f"配置文件：{config_path()}",
            parent=self.root,
        )

    # ----------------------------------------------------------------- tray
    def _start_tray(self) -> None:
        try:
            self.tray = TrayIcon(
                hotkey=self.cfg.hotkey,
                icon_path=ui.asset_path("app.ico"),
                on_capture=lambda: self.q.put(("capture",)),
                on_settings=lambda: self.q.put(("settings",)),
                on_about=lambda: self.q.put(("about",)),
                on_quit=lambda: self.q.put(("quit",)),
            )
            self.tray.start()
        except Exception:  # noqa: BLE001
            log.exception("tray unavailable")

    def _notify(self, title: str, message: str) -> None:
        self._pending_notifications.append((title, message))
        self._flush_notifications()

    def _flush_notifications(self) -> None:
        tray = self.tray
        if tray is None or not tray.ready:
            return
        while self._pending_notifications:
            title, message = self._pending_notifications.pop(0)
            try:
                tray.notify(title, self._short(message))
            except Exception:
                log.exception("notify failed")
                break

    # ---------------------------------------------------------------- quit
    def _quit(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._close_result()
        self._close_selector()
        try:
            self.hotkey.stop()
        except Exception:
            pass
        try:
            self.server.stop()
        except Exception:
            pass
        try:
            if self.tray is not None:
                self.tray.stop()
        except Exception:
            pass
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass

    @staticmethod
    def _short(message: str, limit: int = 240) -> str:
        message = " ".join(str(message).split())
        return message if len(message) <= limit else message[: limit - 1] + "…"


def _warm_cv2() -> None:
    try:
        import cv2  # noqa: F401
    except Exception:
        pass


def _setup_logging() -> None:
    try:
        folder = config_path().parent
        folder.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=str(folder / "app.log"),
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(threadName)s %(message)s",
            encoding="utf-8",
        )
    except Exception:
        pass


def main() -> None:
    ui.enable_dpi_awareness()
    _setup_logging()
    logging.info("%s %s starting", ui.APP_NAME, ui.VERSION)
    if not single_instance.acquire():
        if not single_instance.send_capture():
            ctypes.windll.user32.MessageBoxW(
                None,
                "程序已在运行，但截图窗口未能唤起。\n"
                "请退出托盘中的秒取 OCR 后重试。",
                "秒取 OCR",
                0x30,
            )
        return
    root = tk.Tk()
    root.withdraw()
    ui.init_ui()
    app = App(root)
    try:
        app.start()
        root.mainloop()
    except Exception:  # noqa: BLE001
        log.exception("fatal error")
        ctypes.windll.user32.MessageBoxW(
            None,
            "程序发生错误：\n\n" + traceback.format_exc(limit=4),
            "秒取 OCR",
            0x10,
        )
    finally:
        logging.shutdown()
