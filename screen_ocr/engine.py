"""The Indra OCR engine, loaded once in the background and reused per capture."""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

from .layout import correct_currency, layout_text


def find_model_dir() -> Path | None:
    env = os.environ.get("INDRA_OCR_MODEL_DIR")
    if env and (Path(env) / "det.onnx").exists():
        return Path(env)
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        candidate = base / "models"
        return candidate if (candidate / "det.onnx").exists() else None
    root = Path(__file__).resolve().parents[1]
    for candidate in (root / "datalab-to" / "indra-ocr", root / "models"):
        if (candidate / "det.onnx").exists():
            return candidate
    return None


class OCREngine:
    """Wraps indra_ocr.  ensure_loaded() is idempotent and safe to call from a
    worker thread while the tray icon is already up."""

    def __init__(self) -> None:
        self._converter = None
        self._lock = threading.Lock()
        self._run_lock = threading.Lock()
        self._model_dir: Path | None = None

    @property
    def ready(self) -> bool:
        return self._converter is not None

    @property
    def model_dir(self) -> Path | None:
        return self._model_dir

    def ensure_loaded(self) -> None:
        if self._converter is not None:
            return
        with self._lock:
            if self._converter is not None:
                return
            import indra_ocr

            path = find_model_dir()
            self._model_dir = path
            threads = max(2, min(4, os.cpu_count() or 4))
            converter = indra_ocr.load(path, threads=threads)
            try:  # warm up ONNX kernels so the first real capture is fast
                converter.ocr(np.full((24, 64), 255, np.uint8))
            except Exception:
                pass
            self._converter = converter

    def analyze(self, image: Image.Image):
        """Run the OCR model and return the raw Page (line boxes for redaction)."""
        self.ensure_loaded()
        gray = np.ascontiguousarray(np.asarray(image.convert("L"), dtype=np.uint8))
        with self._run_lock:
            return self._converter.ocr(gray)

    def recognize(self, image: Image.Image) -> tuple[str, float, int]:
        """(text with the image's row layout, milliseconds, row count)."""
        self.ensure_loaded()
        gray = np.ascontiguousarray(np.asarray(image.convert("L"), dtype=np.uint8))
        started = time.perf_counter()
        # The converter keeps a little per-page state, so one recognition at a time.
        with self._run_lock:
            page = self._converter.ocr(gray)
        elapsed = (time.perf_counter() - started) * 1000.0
        text = correct_currency(layout_text(page))
        rows = text.count("\n") + 1 if text else 0
        return text, elapsed, rows
