"""Vertical scroll stitching for long screenshots.

The UI captures the same screen region repeatedly while the user scrolls.  Each
frame overlaps the previous one; :func:`stitch_frames` glues them into one tall
RGB image.

Algorithm
---------
A short greyscale history of the canvas tail (a few frames' worth of rows) is
kept.  Rows at the top of the frame that did not move since the previous
frame are treated as a sticky header and used as the template start line.  A
few horizontal stripes are located in the canvas with ``cv2.matchTemplate``
(normalised cross-correlation) at reduced width, then the rough offset is
refined at full resolution.  A candidate is accepted only when the median
per-row absolute difference over the overlap is small.  The new bottom strip
is appended.  Frames that are blank, nearly identical to the previous one, or
whose overlap cannot be trusted are skipped or appended whole.  The output is
capped at ``max_height``.
"""

from __future__ import annotations

import numpy as np
from PIL import Image

__all__ = ["stitch_frames"]

MATCH_WIDTH = 360  # width used for the coarse template match
MIN_OVERLAP = 16  # overlap (rows) below this is not trusted
MAX_MAD = 3.0  # median per-row |diff| (0..255) accepted as a match
BLANK_STD = 2.0  # greyscale std below this counts as a blank frame
DUP_MAD = 1.0  # frames this similar to the previous one are dropped
HEADER_MAD = 2.0  # leading rows this similar to the previous frame are sticky
HEADER_MAX = 0.25  # never treat more than this fraction as a sticky header
TAIL_MIN_ROWS = 1200  # greyscale canvas history kept for matching
STRIPES = (0.12, 0.45, 0.78)  # template stripe centres, fraction of height


def _gray(rgb: np.ndarray) -> np.ndarray:
    """Integer ITU-R 601 luma of an (h, w, 3) uint8 array."""
    r = rgb[..., 0].astype(np.uint16)
    g = rgb[..., 1].astype(np.uint16)
    b = rgb[..., 2].astype(np.uint16)
    return ((77 * r + 150 * g + 29 * b) >> 8).astype(np.uint8)


def _shrink(a: np.ndarray, target_w: int) -> np.ndarray:
    import cv2

    if a.shape[1] <= target_w:
        return a
    h = max(1, int(round(a.shape[0] * target_w / a.shape[1])))
    return cv2.resize(a, (target_w, h), interpolation=cv2.INTER_AREA)


def _is_blank(gray: np.ndarray) -> bool:
    return float(gray.std()) < BLANK_STD


def _near_dup(prev: np.ndarray | None, cur: np.ndarray) -> bool:
    if prev is None or prev.shape != cur.shape:
        return False
    step = max(1, cur.shape[1] // 200)
    diff = np.abs(prev[:, ::step].astype(np.int16) - cur[:, ::step].astype(np.int16))
    return float(diff.mean()) <= DUP_MAD


def _header_rows(prev: np.ndarray | None, cur: np.ndarray) -> int:
    """Rows at the top of ``cur`` that are unchanged since ``prev``.

    A fixed table header stays put while the content scrolls, so these rows
    must not be used as a template (they would anchor the match at offset 0).
    """
    if prev is None or prev.shape != cur.shape:
        return 0
    limit = min(cur.shape[0], max(8, int(cur.shape[0] * HEADER_MAX)))
    step = max(1, cur.shape[1] // 200)
    diff = np.abs(
        prev[:limit, ::step].astype(np.int16) - cur[:limit, ::step].astype(np.int16)
    ).mean(axis=1)
    n = 0
    while n < limit and diff[n] <= HEADER_MAD:
        n += 1
    return n


def _append_tail(tail: np.ndarray, rows: np.ndarray, cap: int) -> np.ndarray:
    out = rows if tail.size == 0 else np.concatenate([tail, rows], axis=0)
    return out[-cap:]


def _row_mad(
    frame_gray: np.ndarray,
    tail: np.ndarray,
    tail_top: int,
    offset: int,
    canvas_h: int,
) -> float | None:
    """Median per-row |diff| between the frame and the canvas at ``offset``.

    A small value means the overlap is real; the median ignores a few rows of
    sticky header that do not scroll.
    """
    overlap = min(canvas_h - offset, frame_gray.shape[0])
    if overlap < MIN_OVERLAP:
        return None
    start = offset - tail_top
    if start < 0 or start + overlap > tail.shape[0]:
        return None
    import cv2

    step = max(1, frame_gray.shape[1] // 400)
    a = frame_gray[:overlap, ::step]
    b = tail[start : start + overlap, ::step]
    diff = cv2.absdiff(a, b)
    return float(np.median(diff.mean(axis=1, dtype=np.float32)))


def _match_offset(
    tail: np.ndarray,
    tail_top: int,
    canvas_h: int,
    frame_gray: np.ndarray,
    header: int = 0,
) -> int | None:
    """Canvas row where the new frame starts, or ``None`` if no overlap."""
    import cv2

    h, w = frame_gray.shape
    if h < MIN_OVERLAP or canvas_h < MIN_OVERLAP:
        return None
    off_min = max(0, canvas_h - h)
    off_max = canvas_h - MIN_OVERLAP
    if off_max < off_min:
        return None

    region_top = max(off_min, tail_top)
    region = tail[region_top - tail_top : canvas_h - tail_top]
    if region.shape[0] < MIN_OVERLAP + 4:
        return None

    target_w = min(w, MATCH_WIDTH)
    frame_s = _shrink(frame_gray, target_w)
    region_s = _shrink(region, target_w)
    if float(region_s.std()) < 1.0:
        return None
    sy = frame_s.shape[0] / h
    ry = region_s.shape[0] / region.shape[0]
    if sy <= 0 or ry <= 0:
        return None

    th = max(8, min(120, int(h * 0.16)))
    if th > h // 2:
        th = max(2, h // 2)

    proposals: list[tuple[float, float]] = []
    starts: list[int] = []
    for frac in STRIPES:
        starts.append(int(round(h * frac - th / 2)))
    starts.append(header + 2)
    starts_hit: list[int] = []
    for raw in starts:
        s = min(max(0, raw), h - th)
        if s < header:
            s = header + 2
        if s < 0 or s + th > h or any(abs(s - used) <= 2 for used in starts_hit):
            continue
        starts_hit.append(s)
        s_s = int(round(s * sy))
        th_s = max(6, int(round(th * sy)))
        if s_s < 0 or s_s + th_s > frame_s.shape[0]:
            continue
        if th_s > region_s.shape[0]:
            continue
        template = frame_s[s_s : s_s + th_s]
        if float(template.std()) < 4.0:
            continue
        res = cv2.matchTemplate(region_s, template, cv2.TM_CCOEFF_NORMED)
        res = np.nan_to_num(res, nan=-1.0, posinf=-1.0, neginf=-1.0)
        _, score, _, loc = cv2.minMaxLoc(res)
        if score < 0.25:
            continue
        offset = region_top + loc[1] / ry - s_s / sy
        if offset < off_min - 8 or offset > off_max + 8:
            continue
        proposals.append((offset, score))

    if not proposals:
        return None

    bases: list[int] = []
    for offset, _ in sorted(proposals, key=lambda p: -p[1]):
        base = int(round(offset))
        if all(abs(base - other) > 3 for other in bases):
            bases.append(base)

    radius = int(np.ceil(1.0 / min(sy, ry))) + 2
    best_off = -1
    best_score = float("inf")
    for base in bases:
        for off in range(max(off_min, base - radius), min(off_max, base + radius) + 1):
            score = _row_mad(frame_gray, tail, tail_top, off, canvas_h)
            if score is None:
                continue
            if score < best_score - 0.01 or (
                abs(score - best_score) <= 0.01 and off < best_off
            ):
                best_score, best_off = score, off
    if best_off < 0 or best_score > MAX_MAD:
        return None
    return best_off


def stitch_frames(frames: list[Image.Image], max_height: int = 30000) -> Image.Image:
    """Stitch top-to-bottom scrolling frames into one tall RGB image.

    All frames must share the same width and be ordered from top to bottom with
    some vertical overlap (a downward scroll).  Returns an RGB ``Image`` whose
    height is at most ``max_height``.

    An empty ``frames`` list raises ``ValueError``; a single frame is returned
    as RGB (cropped to ``max_height``).  Blank frames and frames nearly
    identical to the previous one are dropped.  When no reliable overlap can be
    found the frame is appended whole.
    """
    if not frames:
        raise ValueError("stitch_frames() requires at least one frame")
    width = frames[0].width
    for frame in frames:
        assert frame.width == width, "all frames must have the same width"
    if width <= 0:
        raise ValueError("frames must have a positive width")
    max_height = int(max_height)
    if max_height <= 0:
        raise ValueError("max_height must be positive")

    blocks: list[np.ndarray] = []
    canvas_h = 0
    tail = np.zeros((0, width), dtype=np.uint8)
    tail_top = 0
    prev_gray: np.ndarray | None = None

    for frame in frames:
        rgb = np.array(frame.convert("RGB"), dtype=np.uint8)
        h = rgb.shape[0]
        if h == 0:
            continue
        gray = _gray(rgb)

        if canvas_h == 0:  # first non-empty frame
            rgb = rgb[:max_height]
            blocks.append(rgb)
            canvas_h = rgb.shape[0]
            tail = gray[:canvas_h][-(max(TAIL_MIN_ROWS, 3 * canvas_h)) :]
            tail_top = canvas_h - tail.shape[0]
            prev_gray = gray
            if canvas_h >= max_height:
                break
            continue

        if _near_dup(prev_gray, gray) or _is_blank(gray):
            continue

        header = _header_rows(prev_gray, gray)
        offset = _match_offset(tail, tail_top, canvas_h, gray, header)
        overlap = 0 if offset is None else canvas_h - offset
        if offset is not None and overlap >= h:
            prev_gray = gray  # frame is already contained in the canvas
            continue
        if overlap < MIN_OVERLAP:
            overlap = 0

        new = rgb[overlap:]
        if new.shape[0] == 0:
            prev_gray = gray
            continue
        room = max_height - canvas_h
        if room <= 0:
            break
        if new.shape[0] > room:
            new = new[:room]
        blocks.append(new)
        canvas_h += new.shape[0]
        tail = _append_tail(
            tail, gray[overlap : overlap + new.shape[0]], max(TAIL_MIN_ROWS, 3 * h)
        )
        tail_top = canvas_h - tail.shape[0]
        prev_gray = gray
        if canvas_h >= max_height:
            break

    if not blocks:
        return Image.new("RGB", (width, 0))
    out = blocks[0] if len(blocks) == 1 else np.concatenate(blocks, axis=0)
    return Image.fromarray(np.ascontiguousarray(out))
