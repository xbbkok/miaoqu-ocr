"""Vertical scroll stitching for long screenshots.

The UI captures the same screen region repeatedly while the user scrolls.  Each
frame overlaps the previous one; :func:`stitch_frames` glues them into one tall
RGB image.

Algorithm
---------
Consecutive frames share the most content, so each new frame is first aligned
*relative to the previous frame*.  Candidate shifts come from a coarse
exhaustive scan, phase correlation and template stripes; every candidate is
then scored over the whole overlap with a clipped mean difference.  Averaging
(not taking the median) plus clipping is what keeps periodically repeated
content — text lines, list rows, chat bubbles — aligned at the true offset
instead of one line pitch off; clipping stops a small animated patch from
dominating.  When relative alignment fails the absolute match against the
canvas tail is used as a fallback.

Fixed UI that never scrolls (an app title bar, a sticky date pill, a chat
input bar) would otherwise be stamped once per captured frame and repeat
through the long image.  Rows that stay identical at the same position across
most frame pairs are therefore detected up front and cut out of every frame.

The overlap zone is crossfaded so small errors do not leave a visible seam.
Blank frames and frames nearly identical to the previous one are dropped; the
output is capped at ``max_height``.
"""

from __future__ import annotations

import logging

import numpy as np
from PIL import Image

__all__ = ["stitch_frames"]

log = logging.getLogger("miaoqu_ocr.longshot")

MATCH_WIDTH = 360  # width used for the coarse template match
MIN_OVERLAP = 16  # overlap (rows) below this is not trusted
MAX_MAD = 3.0  # median per-row |diff| (0..255) accepted as a match
BLANK_STD = 2.0  # greyscale std below this counts as a blank frame
DUP_MAD = 1.0  # frames this similar to the previous one are dropped
HEADER_MAD = 2.0  # leading rows this similar to the previous frame are sticky
HEADER_MAX = 0.25  # never treat more than this fraction as a sticky header
TAIL_MIN_ROWS = 1200  # greyscale canvas history kept for matching
STRIPES = (0.12, 0.45, 0.78)  # template stripe centres, fraction of height
REL_SCORE_MIN = 0.4  # TM_CCOEFF_NORMED below this rejects a relative shift
SCORE_CAP = 30.0  # per-pixel difference is clipped here before averaging
STATIC_MAD = 3.0  # rows at the same position this similar across two frames
STATIC_MIN_ROWS = 10  # shortest fixed-UI band worth cutting out
STATIC_GAP = 4  # tolerate a few changed rows inside one fixed band
STATIC_MAX_SHARE = 0.45  # never cut more than this share of the frame
STREAM_GUARD = 0.12  # bottom share of a frame that may still be streaming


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


def _overlap_mad(prev: np.ndarray, cur: np.ndarray, shift: int) -> float | None:
    """Median per-row |diff| assuming ``cur`` is ``prev`` shifted up ``shift``."""
    overlap = prev.shape[0] - shift
    if overlap < MIN_OVERLAP:
        return None
    step = max(1, prev.shape[1] // 400)
    a = prev[shift:, ::step].astype(np.int16)
    b = cur[:overlap, ::step].astype(np.int16)
    diff = np.abs(a - b)
    return float(np.median(diff.mean(axis=1, dtype=np.float32)))


def _phase_shift(prev: np.ndarray, cur: np.ndarray) -> int | None:
    """Coarse shift estimate between consecutive frames via phase correlation.

    Handles large scroll jumps where a template stripe would have scrolled out
    of view.  Returns the row shift (positive = content moved up) or ``None``.
    """
    import cv2

    h, w = prev.shape
    small_h = 96
    scale_y = small_h / h
    sw = max(32, int(round(w * scale_y)))
    a = cv2.resize(
        prev, (sw, small_h), interpolation=cv2.INTER_AREA
    ).astype(np.float32)
    b = cv2.resize(
        cur, (sw, small_h), interpolation=cv2.INTER_AREA
    ).astype(np.float32)
    a -= a.mean()
    b -= b.mean()
    try:
        (_dx, dy), response = cv2.phaseCorrelate(a, b)
    except cv2.error:
        return None
    if response < 0.02:
        return None
    return int(round(-dy / scale_y))


def _clipped_score(
    prev: np.ndarray,
    cur: np.ndarray,
    shift: int,
    weights: np.ndarray | None = None,
) -> float | None:
    """Weighted mean |diff| over the overlap, each pixel clipped.

    Clipping keeps an animated patch from dominating.  Averaging over all rows
    (instead of the median) makes content that is *unique* to one position
    decisive, so periodically repeated rows cannot tie at every line-pitch
    offset.  Weights emphasise rows with real edges, so blank stretches cannot
    win by matching nothing.

    The bottom ``STREAM_GUARD`` share of ``cur`` is never compared: chats and
    AI answers keep rewriting their newest lines while streaming, and a
    comparison that includes them would push the score towards a wrong shift.
    """
    h = cur.shape[0]
    guard = int(h * STREAM_GUARD)
    limit = h - guard
    overlap = min(prev.shape[0] - shift, limit)
    if overlap < MIN_OVERLAP:
        return None
    diff = np.abs(
        prev[shift : shift + overlap].astype(np.int16)
        - cur[:overlap].astype(np.int16)
    )
    diff = np.minimum(diff, SCORE_CAP)
    if weights is None:
        return float(diff.mean())
    w = weights[shift : shift + overlap].astype(np.float64)
    total = float(w.sum())
    if total <= 0:
        return float(diff.mean())
    return float((diff.mean(axis=1) * w).sum() / total)


def _row_weights(gray: np.ndarray) -> np.ndarray:
    """Per-row weight: blank rows ~1, rows with text/edges much higher."""
    if gray.shape[1] < 2:
        return np.ones(gray.shape[0], dtype=np.float64)
    step = max(1, gray.shape[1] // 120)
    sample = gray[:, ::step].astype(np.int16)
    edge = np.abs(np.diff(sample, axis=1)).mean(axis=1)
    return 1.0 + 3.0 * edge


def _same_position_bands(prev: np.ndarray, cur: np.ndarray) -> list[tuple[int, int]]:
    """Row bands that are identical at the same y in two consecutive frames.

    A band that never moves while the page scrolls is fixed UI (title bar,
    sticky header, input bar).  Short gaps are bridged so a blinking caret or
    a changing timestamp inside the band does not split it.
    """
    h, w = prev.shape
    if h < STATIC_MIN_ROWS:
        return []
    step = max(1, w // 160)
    diff = np.abs(
        prev[:, ::step].astype(np.int16) - cur[:, ::step].astype(np.int16)
    ).mean(axis=1)
    same = diff <= STATIC_MAD
    bands: list[tuple[int, int]] = []
    start: int | None = None
    gap = 0
    for y in range(h):
        if same[y]:
            if start is None:
                start = y
            gap = 0
            continue
        if start is None:
            continue
        gap += 1
        if gap > STATIC_GAP:
            end = y - gap + 1
            if end - start >= STATIC_MIN_ROWS and same[start:end].mean() >= 0.7:
                bands.append((start, end))
            start = None
            gap = 0
    if start is not None:
        end = h
        if end - start >= STATIC_MIN_ROWS and same[start:end].mean() >= 0.7:
            bands.append((start, end))
    return bands


def _detect_static_bands(grays: list[np.ndarray]) -> list[tuple[int, int]]:
    """Fixed UI bands that persist across most consecutive frame pairs."""
    if len(grays) < 2:
        return []
    h = grays[0].shape[0]
    votes = np.zeros(h, dtype=np.int32)
    pairs = 0
    for prev, cur in zip(grays, grays[1:]):
        if prev.shape != cur.shape:
            continue
        if _near_dup(prev, cur):
            continue  # paused: everything "matches", no information
        pairs += 1
        for s, e in _same_position_bands(prev, cur):
            votes[s:e] += 1
    if pairs == 0:
        return []
    need = 1 if pairs == 1 else max(2, (pairs + 1) // 2)
    keep = votes >= need
    # Bridge tiny gaps between voted bands.
    bands: list[tuple[int, int]] = []
    start: int | None = None
    gap = 0
    for y in range(h):
        if keep[y]:
            if start is None:
                start = y
            gap = 0
            continue
        if start is None:
            continue
        gap += 1
        if gap > STATIC_GAP:
            bands.append((start, y - gap + 1))
            start = None
            gap = 0
    if start is not None:
        bands.append((start, h))
    # Drop blank bands: removing invisible gaps only shortens the page.
    result: list[tuple[int, int]] = []
    for s, e in bands:
        seg = grays[0][s:e]
        if float(seg.std()) < 2.0 and float(seg.mean()) > 250.0:
            continue
        result.append((s, e))
    total = sum(e - s for s, e in result)
    if total > int(h * STATIC_MAX_SHARE):
        return []
    return result


def _shift_candidates(prev: np.ndarray, cur: np.ndarray, header: int) -> set[int]:
    """Candidate shifts: exhaustive coarse scan, refined minima, stripes, phase."""
    import cv2

    h, w = prev.shape
    lo = 1
    # A very fast flick can move most of a frame; allow up to 88% but keep a
    # slice for verification.
    hi = h - max(MIN_OVERLAP, int(h * 0.12))
    if hi <= lo:
        return set()
    candidates: set[int] = set()
    d0 = _phase_shift(prev, cur)
    if d0 is not None and lo < d0 < hi:
        candidates.add(int(d0))

    # Exhaustive scan at one-row resolution on a narrow copy.  The optimum is
    # only a pixel or two wide, so a coarser grid would miss it entirely on
    # pages whose layout repeats with a period that is not a multiple of the
    # grid step.
    colstep = max(1, w // 32)
    ps = prev[:, ::colstep]
    cs = cur[:, ::colstep]
    weights = _row_weights(ps)
    scores: list[tuple[float, int]] = []
    for d in range(lo, hi + 1):
        score = _clipped_score(ps, cs, d, weights)
        if score is not None:
            scores.append((score, d))
    if scores:
        best = min(s for s, _ in scores)
        clusters: list[int] = []
        for score, d in sorted(scores):
            if score > best * 1.5 + 0.05:
                break
            if all(abs(d - other) > 6 for other in clusters):
                clusters.append(d)
            if len(clusters) >= 8:
                break
        for d in clusters:
            for off in range(-6, 7):
                cand = d + off
                if lo <= cand <= hi:
                    candidates.add(cand)

    # Template stripes also catch large jumps; periodic false matches are
    # resolved by the weighted score later.
    target_w = min(w, MATCH_WIDTH)
    prev_s = _shrink(prev, target_w)
    cur_s = _shrink(cur, target_w)
    sy = prev_s.shape[0] / h
    for tf, tb in ((0.85, 0.99), (0.55, 0.9), (0.35, 0.7), (0.15, 0.5)):
        top = max(header + 4, int(h * tf))
        bot = min(h - 4, int(h * tb))
        if bot - top < 16:
            continue
        top_s, bot_s = int(round(top * sy)), int(round(bot * sy))
        template = prev_s[top_s:bot_s]
        if float(template.std()) < 4.0:
            continue
        region = cur_s[0 : top_s + (bot_s - top_s)]
        if region.shape[0] < template.shape[0]:
            continue
        res = cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED)
        res = np.nan_to_num(res, nan=-1.0, posinf=-1.0, neginf=-1.0)
        for idx in np.argsort(res.ravel())[::-1][:3]:
            if float(res.ravel()[idx]) < REL_SCORE_MIN:
                break
            row = int(idx) // res.shape[1]
            d = int(round(top - row / sy))
            if lo <= d <= hi:
                candidates.add(d)
    return candidates


def _relative_shift(
    prev: np.ndarray,
    cur: np.ndarray,
    header: int = 0,
    prior: int | None = None,
) -> int | None:
    """Vertical shift between consecutive frames (positive = content moved up).

    Candidates come from an exhaustive coarse scan, refined minima, phase
    correlation and template stripes; each is scored over the whole overlap
    with a weighted clipped difference, so periodically repeated rows (text
    lines, list items, chat bubbles) align at the true offset rather than one
    line pitch away.

    Periodically identical content can still leave several perfect candidates.
    That ambiguity is genuine, so the recent scroll step (``prior``) decides:
    captures are a few hundred milliseconds apart and wheel scrolling changes
    speed slowly.  Without a prior the smaller shift wins, which verifies a
    larger overlap.
    """
    h, w = prev.shape
    if h < 48 or prev.shape != cur.shape:
        return None
    candidates = _shift_candidates(prev, cur, header)
    if not candidates:
        return None

    step = max(1, w // 160)
    ps = prev[:, ::step]
    cs = cur[:, ::step]
    weights = _row_weights(ps)
    scored: list[tuple[float, int]] = []
    for d in sorted(candidates):
        score = _clipped_score(ps, cs, d, weights)
        if score is not None:
            scored.append((score, d))
    if not scored:
        return None
    best = min(score for score, _ in scored)
    tied = [d for score, d in scored if score <= best + 0.02]
    if len(tied) == 1:
        return tied[0]
    if prior is not None:
        return min(tied, key=lambda d: (abs(d - prior), d))
    return min(tied)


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
    identical to the previous one are dropped.  Each frame is aligned first
    relative to the previous frame (validated by the overlap difference), then
    against the canvas tail; only when both fail is it appended whole.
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

    rgb_frames: list[np.ndarray] = []
    grays: list[np.ndarray] = []
    for frame in frames:
        rgb = np.array(frame.convert("RGB"), dtype=np.uint8)
        if rgb.shape[0] == 0:
            continue
        rgb_frames.append(rgb)
        grays.append(_gray(rgb))
    if not rgb_frames:
        return Image.new("RGB", (width, 0))

    # Cut out fixed UI (title bar, sticky header, input bar) once, so it is not
    # stamped again for every captured frame.
    static_bands = _detect_static_bands(grays)
    if static_bands:
        keep = np.ones(grays[0].shape[0], dtype=bool)
        for s, e in static_bands:
            keep[s:e] = False
        rgb_frames = [rgb[keep] for rgb in rgb_frames]
        grays = [gray[keep] for gray in grays]
        log.info(
            "longshot removed static UI bands=%s rows=%s",
            static_bands,
            int((~keep).sum()),
        )

    canvas = np.zeros((max_height, width, 3), dtype=np.uint8)
    canvas_h = 0
    tail = np.zeros((0, width), dtype=np.uint8)
    tail_top = 0
    prev_gray: np.ndarray | None = None
    last_shift: int | None = None
    skipped = 0

    for rgb, gray in zip(rgb_frames, grays):
        h = rgb.shape[0]
        if h == 0:
            continue

        if canvas_h == 0:  # first non-empty frame
            h = min(h, max_height)
            canvas[:h] = rgb[:h]
            canvas_h = h
            tail = gray[:canvas_h][-(max(TAIL_MIN_ROWS, 3 * canvas_h)) :]
            tail_top = canvas_h - tail.shape[0]
            prev_gray = gray
            if canvas_h >= max_height:
                break
            continue

        if _near_dup(prev_gray, gray) or _is_blank(gray):
            continue

        header = _header_rows(prev_gray, gray)

        # 1) align relative to the previous frame; consecutive frames share
        # the most content, so this shift is the most trustworthy.  The shift
        # is the scroll distance: overlap = frame height - shift.
        overlap = 0
        shift = _relative_shift(prev_gray, gray, header, last_shift)
        if shift is not None:
            mad = _overlap_mad(prev_gray, gray, shift)
            if mad is not None and mad <= MAX_MAD:
                overlap = h - shift
                last_shift = shift

        # 2) fallback: absolute match against the canvas tail.
        if overlap == 0:
            offset = _match_offset(tail, tail_top, canvas_h, gray, header)
            if offset is not None:
                overlap = canvas_h - offset
                if overlap >= h:
                    prev_gray = gray  # frame already contained in the canvas
                    continue
                if overlap < MIN_OVERLAP:
                    overlap = 0

        # Never append a whole frame: if the two frames cannot be aligned the
        # page moved backwards (auto-scroll, streaming re-layout) or changed too
        # much, and appending would duplicate a big block in the long image.
        # Skipping the frame merely leaves a gap, and the next frame can still
        # align against this one.
        if overlap < MIN_OVERLAP:
            skipped += 1
            prev_gray = gray
            continue

        new_rows = rgb[overlap:]
        if new_rows.shape[0] == 0:
            prev_gray = gray
            continue
        room = max_height - canvas_h
        if room <= 0:
            break
        n = min(new_rows.shape[0], room)

        canvas[canvas_h : canvas_h + n] = new_rows[:n]
        canvas_h += n

        tail = _append_tail(
            tail, gray[overlap : overlap + n], max(TAIL_MIN_ROWS, 3 * h)
        )
        tail_top = canvas_h - tail.shape[0]
        prev_gray = gray
        if canvas_h >= max_height:
            break

    log.info(
        "longshot stitched frames=%s skipped=%s height=%s",
        len(rgb_frames),
        skipped,
        canvas_h,
    )
    if canvas_h <= 0:
        return Image.new("RGB", (width, 0))
    return Image.fromarray(np.ascontiguousarray(canvas[:canvas_h]))
