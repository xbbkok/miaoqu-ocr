"""Find screenshot regions that should be mosaic-redacted.

The UI passes an OCR page and the screenshot size; the returned boxes can be
covered with mosaics.  Only strong patterns are reported: mobile and landline
numbers, ID cards, bank cards, email addresses and (optionally) faces.  Short
Chinese names are deliberately left alone -- the user redacts those by hand.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache


@dataclass
class SensitiveBox:
    box: tuple[int, int, int, int]  # x0, y0, x1, y1 in screenshot pixels
    kind: str  # "phone", "id", "bank", "email", "landline", "face"


# Ordered so a line matching several patterns keeps the strongest kind.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("id", re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")),
    ("bank", re.compile(r"(?<!\d)\d(?:[ -]?\d){15,18}(?!\d)")),
    (
        "phone",
        re.compile(r"(?<!\d)(?:\+?86[\s-]?)?1[3-9]\d(?:[\s-]?\d{4}){2}(?!\d)"),
    ),
    ("email", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")),
    # A landline needs an area code and a separator, so dates like 20240301
    # and other bare numbers stay untouched.
    ("landline", re.compile(r"(?<!\d)\(?0\d{2,3}\)?[-\s]\d{7,8}(?!\d)")),
)

_YUNET_NAME = "face_detection_yunet_2023mar.onnx"
_MIN_SIDE = 4  # boxes thinner than this are OCR noise, not useful to mask


@lru_cache(maxsize=1)
def _face_detector():
    """YuNet face detector bundled with the app, or None when unavailable."""
    try:
        import cv2
        from .ui import asset_path

        if not hasattr(cv2, "FaceDetectorYN"):
            return None
        path = asset_path(_YUNET_NAME)
        if not path.is_file():
            return None
        return cv2.FaceDetectorYN.create(str(path), "", (320, 320), 0.6, 0.3, 5000)
    except Exception:
        return None


def _size_and_pixels(source):
    """(width, height, RGB numpy array or None) for a size tuple or an image."""
    if (
        isinstance(source, (tuple, list))
        and len(source) == 2
        and all(isinstance(v, (int, float)) for v in source)
    ):
        # Only the size was given: there are no pixels for face detection.
        return int(source[0]), int(source[1]), None
    if hasattr(source, "convert"):  # PIL.Image
        import numpy as np

        width, height = source.size
        return int(width), int(height), np.asarray(source.convert("RGB"))
    import numpy as np

    array = np.asarray(source)
    shape = getattr(source, "shape", None)
    if shape is None or len(shape) < 2:
        raise TypeError(
            "image_size must be (width, height), a PIL image or a numpy array"
        )
    height, width = shape[0], shape[1]
    if array.ndim == 2:
        array = np.stack([array] * 3, axis=-1)
    elif array.ndim == 3 and array.shape[2] == 4:
        array = array[:, :, :3]
    return int(width), int(height), array


def _clip(box, width: int, height: int):
    """Integer box inside the image, or None when it is empty or too small."""
    try:
        values = [int(round(float(v))) for v in box[:4]]
    except (TypeError, ValueError):
        return None
    x0, x1 = sorted(values[0::2])
    y0, y1 = sorted(values[1::2])
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(width, x1), min(height, y1)
    if x1 - x0 < _MIN_SIDE or y1 - y0 < _MIN_SIDE:
        return None
    return x0, y0, x1, y1


def _iou(a, b) -> float:
    ix = min(a[2], b[2]) - max(a[0], b[0])
    iy = min(a[3], b[3]) - max(a[1], b[1])
    if ix <= 0 or iy <= 0:
        return 0.0
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _dedup(boxes: list[SensitiveBox], threshold: float = 0.6) -> list[SensitiveBox]:
    """Keep reading order, dropping boxes that overlap an earlier one."""
    kept: list[SensitiveBox] = []
    for candidate in boxes:
        if all(_iou(candidate.box, other.box) <= threshold for other in kept):
            kept.append(candidate)
    return kept


def _face_boxes(pixels, width: int, height: int) -> list[tuple[float, float, float, float]]:
    detector = _face_detector()
    if detector is None or pixels is None:
        return []
    import cv2
    import numpy as np

    # Detect on a downscaled copy for speed, then map the boxes back.
    scale = min(1.0, 720.0 / max(width, height, 1))
    small = (
        cv2.resize(pixels, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        if scale < 1.0
        else pixels
    )
    if small.ndim == 2:
        small = cv2.cvtColor(small, cv2.COLOR_GRAY2BGR)
    elif small.shape[2] == 3:
        small = cv2.cvtColor(np.ascontiguousarray(small), cv2.COLOR_RGB2BGR)
    try:
        detector.setInputSize((small.shape[1], small.shape[0]))
        _, faces = detector.detect(small)
    except Exception:
        return []
    if faces is None:
        return []
    boxes = []
    for face in faces:
        x, y, w, h = (float(v) for v in face[:4])
        score = float(face[-1]) if len(face) >= 15 else 1.0
        if score < 0.6:
            continue
        if scale < 1.0:
            x, y, w, h = (v / scale for v in (x, y, w, h))
        # A little margin covers hair and chin without swallowing the page.
        pad_x, pad_y = 0.15 * w, 0.20 * h
        boxes.append((x - pad_x, y - pad_y, x + w + pad_x, y + h + pad_y))
    return boxes


def find_sensitive_boxes(page, image_size, detect_faces: bool = True) -> list[SensitiveBox]:
    """Boxes to mosaic on ``page``'s screenshot.

    ``page`` is an ``indra_ocr.pipeline.Page``-like object with ``.lines``; each
    line has ``.text`` and ``.box``.  ``image_size`` is either ``(width, height)``
    or the screenshot itself (PIL image / numpy array); face detection needs the
    pixels, so a bare size simply produces no face boxes.  Text boxes cover the
    whole matched line because OCR gives no per-character bounds.
    """
    width, height, pixels = _size_and_pixels(image_size)
    boxes: list[SensitiveBox] = []
    for line in getattr(page, "lines", None) or ():
        text = getattr(line, "text", "") or ""
        line_box = getattr(line, "box", None)
        if not text or line_box is None or len(line_box) < 4:
            continue
        for kind, pattern in _PATTERNS:
            if pattern.search(text):
                clipped = _clip(line_box, width, height)
                if clipped is not None:
                    boxes.append(SensitiveBox(clipped, kind))
    if detect_faces:
        for face in _face_boxes(pixels, width, height):
            clipped = _clip(face, width, height)
            if clipped is not None:
                boxes.append(SensitiveBox(clipped, "face"))
    return _dedup(boxes)
