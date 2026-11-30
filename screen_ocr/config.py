"""Settings, stored in %APPDATA%/MiaoQuOCR/config.json."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

APP_DIR = "MiaoQuOCR"


@dataclass
class Config:
    hotkey: str = "F4"
    auto_copy: bool = True
    ocr_enabled: bool = True
    after_capture: str = "wechat"  # wechat | ocr | copy
    translate_url: str = ""
    translate_key: str = ""
    mode_version: int = 2


def config_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / APP_DIR / "config.json"


def load_config() -> Config:
    try:
        # utf-8-sig also reads files written by Notepad with a BOM.
        data = json.loads(config_path().read_text(encoding="utf-8-sig"))
        cfg = Config()
        if isinstance(data.get("hotkey"), str) and data["hotkey"].strip():
            cfg.hotkey = data["hotkey"].strip()
        if isinstance(data.get("auto_copy"), bool):
            cfg.auto_copy = data["auto_copy"]
        if isinstance(data.get("translate_url"), str):
            cfg.translate_url = data["translate_url"].strip()
        if isinstance(data.get("translate_key"), str):
            cfg.translate_key = data["translate_key"]

        version = data.get("mode_version")
        if not isinstance(version, int):
            version = 0
        mode = data.get("after_capture")
        if mode not in ("wechat", "ocr", "editor", "copy"):
            enabled = data.get("ocr_enabled")
            mode = ("ocr" if enabled else "copy") if isinstance(enabled, bool) else None
        if mode == "editor":
            mode = "wechat"
        # One-time upgrade from the old OCR-first layout.  "copy" stays as it is,
        # and users who already run mode_version >= 2 keep an explicit "ocr".
        if version < 2 and mode == "ocr":
            mode = "wechat"
        if mode is not None:
            cfg.after_capture = mode
        cfg.ocr_enabled = cfg.after_capture != "copy"
        if version < 2:
            save_config(cfg)
        return cfg
    except Exception:
        return Config()


def save_config(cfg: Config) -> None:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(cfg), ensure_ascii=False, indent=2), encoding="utf-8"
    )
