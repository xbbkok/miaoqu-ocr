"""Vertical scroll stitching for long screenshots.

The UI captures the same screen region repeatedly while the user scrolls.  Each
frame overlaps the previous one; :func:`stitch_frames` glues them into one tall
RGB image.

Algorithm
---------
Consecutive frames share the most content, so each new frame is first aligned
*relative to the previous frame*.  Candidate shifts come from a coarse
exhaustive scan, phase correlation and template stripes.  Every candidate is
scored only over rows that carry ink: blank rows are dropped from the average,
otherwise a white page with sparse text (a README, a file list) lets an
off-by-one-row shift win because most rows match nothing either way.  Per-pixel
differences are clipped so a small animated patch cannot dominate.

Frames rendered at fractional display scales (125 %, 150 %) move by
non-integer pixel amounts, so the "best" integer shift can be one row too
large.  A seam is therefore checked for a repeated band: rows at the top of
the appended block that merely copy rows already on the canvas are dropped
again.  A shift whose overlap carries too little ink to verify is rejected —
never appended — and the next frame can still align against the canvas.

Wheel notches captured with each frame are used as a hint, never as a ruler:
the pixels per notch depend on the app, the zoom and the smooth-scroll
animation, so the distance is still measured from the images.  Once a few
frames are aligned, the measured pixels per notch predict the next shift and
disambiguate repetitive content that matches equally well one row pitch away.

Fixed UI that never scrolls (an app title bar, a sticky date pill, a chat
input bar) would otherwise be stamped once per captured frame and repeat
through the long image.  Rows that stay identical at the same position across
most frame pairs are therefore detected up front and cut out of every frame.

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
MAX_MAD = 6.0  # mean |diff| over inked rows (0..255) accepted as a match
BLANK_STD = 2.0  # greyscale std below this counts as a blank frame
DUP_MAD = 1.0  # frames this similar to the previous one are dropped
HEADER_MAD = 2.0  # leading rows this similar to the previous frame are sticky
HEADER_MAX = 0.25  # never treat more than this fraction as a sticky header
TAIL_MIN_ROWS = 1200  # greyscale canvas history kept for matching
STRIPES = (0.12, 0.45, 0.78)  # template stripe centres, fraction of height
REL_SCORE_MIN = 0.4  # TM_CCOEFF_NORMED below this rejects a relative shift
SCORE_CAP = 24.0  # per-pixel difference is clipped here before averaging
SCORE_KEEP = 0.6  # shortest overlap prefix considered when a tail changed
PREP_X = 4  # horizontal area-downscale used by the alignment scorer
INK_MIN = 2.5  # rows whose greyscale std is below this count as blank
INK_MIN_ROWS = 6  # an overlap with fewer inked rows proves nothing
SEAM_DUP_MAX = 72  # longest repeated band looked for at a seam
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


def _prep(gray: np.ndarray) -> np.ndarray:
    """Area-downscaled copy for matching: keeps glyph mass, drops noise."""
    import cv2

    h, w = gray.shape
    tw = w // PREP_X
    if tw < 32:
        return gray.astype(np.float32)
    return cv2.resize(gray, (tw, h), interpolation=cv2.INTER_AREA).astype(
        np.float32
    )


def _half(prepped: np.ndarray) -> np.ndarray:
    """Half-resolution copy used for the exhaustive coarse scan."""
    import cv2

    h, w = prepped.shape
    return cv2.resize(
        prepped, (max(16, w // 2), max(1, h // 2)), interpolation=cv2.INTER_AREA
    )


def _match_cost(
    prev: np.ndarray,
    cur: np.ndarray,
    shift: int,
    cap: float = SCORE_CAP,
) -> float | None:
    """Mean |diff| over the inked rows of the overlap, minus a changed tail.

    Rows are compared over the whole overlap, but only rows that carry ink are
    scored: with sparse text most rows are white, and counting them lets a
    wrong shift (one table row, one list item) tie with the right one.

    A capture may differ from the previous one in its newest rows — a streaming
    answer being rewritten at the bottom — and those rows sit at the end of the
    overlap.  The score is therefore the best mean over a prefix of the
    overlap: a changed tail is cut off, an interior change still counts.  A
    plain mean would also let a small shift win just by diluting such rows over
    more paper.  ``cap`` stops one changed row from dominating, and an overlap
    with too little ink to judge is rejected instead of being "verified" by
    white-on-white.
    """
    h = cur.shape[0]
    limit = h - int(h * STREAM_GUARD)
    n = min(prev.shape[0] - shift, limit)
    if shift < 0 or n < MIN_OVERLAP:
        return None
    a = prev[shift : shift + n]
    b = cur[:n]
    row_diff = np.minimum(np.abs(a - b).mean(axis=1), cap)
    ink = np.maximum(a.std(axis=1), b.std(axis=1))
    mask = ink > INK_MIN
    need = max(INK_MIN_ROWS, n // 32)
    if int(mask.sum()) < need:
        return None
    sums = np.concatenate(([0.0], np.cumsum(np.where(mask, row_diff, 0.0))))
    counts = np.concatenate(([0], np.cumsum(mask)))
    lo = max(MIN_OVERLAP, int(n * SCORE_KEEP))
    best: float | None = None
    for end in range(int(lo), n + 1, 4):
        cnt = int(counts[end])
        if cnt < need:
            continue
        score = float(sums[end]) / cnt
        if best is None or score < best:
            best = score
    return best


def _seam_duplicate_rows(
    above: np.ndarray, below: np.ndarray, max_dup: int = SEAM_DUP_MAX
) -> int:
    """Length of the repeated band at a seam.

    A shift one row too large appends rows that are already on the canvas; on
    text that shows up as smeared, double-drawn letters.  Returns the longest
    run ``d`` with ``above[-d:] == below[:d]`` that carries real content, so the
    caller can drop those rows.  Blank runs are not trimmed (they are invisible
    and may be genuine page whitespace).
    """
    limit = min(max_dup, above.shape[0], below.shape[0])
    if limit < 1:
        return 0
    total = 0.0
    inked = 0
    variation = 0.0
    best = 0
    for d in range(1, limit + 1):
        a = above[-d]
        b = below[d - 1]
        total += float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean())
        if d > 1:
            variation += float(
                np.abs(above[-d].astype(np.int16) - above[-d + 1].astype(np.int16)).mean()
            )
        if float(a.std()) > INK_MIN or float(b.std()) > INK_MIN:
            inked += 1
        # A repeat matches row for row; genuine continuation rows differ by
        # 10-40 levels on text.  Requiring some ink keeps blank runs, which
        # cannot be judged, from being trimmed.  Longer runs must also carry
        # row-to-row detail: a page can legitimately show uniform rows (a solid
        # band, a striped list), and those must not be cut away.
        if total / d > 2.5 or inked / d < 0.2:
            continue
        if d > 3 and variation / (d - 1) < 1.5:
            continue
        best = d
    return best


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
            if end - start >= STATIC_MIN_ROWS and same[start:end].mean() >= 0.92:
                bands.append((start, end))
            start = None
            gap = 0
    if start is not None:
        end = h
        if end - start >= STATIC_MIN_ROWS and same[start:end].mean() >= 0.92:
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
    # Blank rows match at any scroll position, so a voted run that is mostly
    # whitespace is just page rhythm, not fixed UI.  A toolbar, a sticky header
    # or an input bar always carries visible content.
    ink = grays[0].std(axis=1) > 3.0
    result = [
        (s, e)
        for s, e in bands
        if e - s >= STATIC_MIN_ROWS and float(ink[s:e].mean()) >= 0.25
    ]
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

    # Exhaustive scan on a half-height copy: pages repeat with row pitches that
    # are not multiples of a coarse grid, so every two-row step is tried and
    # the best clusters are refined at full height afterwards.
    ps = _half(_prep(prev))
    cs = _half(_prep(cur))
    scores: list[tuple[float, int]] = []
    for d2 in range(1, hi // 2 + 1):
        score = _match_cost(ps, cs, d2)
        if score is not None:
            scores.append((score, d2 * 2))
    if scores:
        best = min(s for s, _ in scores)
        clusters: list[int] = []
        for score, d in sorted(scores):
            if score > best + 4.0:
                break
            if all(abs(d - other) > 6 for other in clusters):
                clusters.append(d)
            if len(clusters) >= 8:
                break
        for d in clusters:
            for off in range(-3, 4):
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
    predicted: int | None = None,
) -> int | None:
    """Vertical shift between consecutive frames (positive = content moved up).

    Candidates come from a coarse exhaustive scan, phase correlation and
    template stripes; each is scored at full height over the rows that carry
    ink, so periodically repeated rows (table rows, list items, chat bubbles)
    align at the true offset rather than one row pitch away, and blank stretches
    cannot win by matching nothing.

    Frames captured on a fractional display scale move by non-integer amounts,
    which leaves two neighbouring shifts nearly tied.  The larger one is
    preferred: it duplicates a row, and the duplicate is trimmed at the seam,
    while the smaller one would silently drop a row.

    When several shifts really do match equally well (identical repeated rows)
    the expected shift from the wheel notches (``predicted``) decides first;
    without one the recent step (``prior``) is used, and on the very first pair
    the smallest shift wins because it verifies the most content.
    """
    h, w = prev.shape
    if h < 48 or prev.shape != cur.shape:
        return None
    candidates = _shift_candidates(prev, cur, header)
    # The coarse scan keeps its best clusters; on uniform content those can
    # all sit at small shifts.  Make sure the wheel prediction itself is tried.
    if predicted is not None and predicted > 0:
        top = h - max(MIN_OVERLAP, int(h * 0.12))
        for d in range(max(1, predicted - 6), min(top, predicted + 6) + 1):
            candidates.add(d)
    if not candidates:
        return None

    ps = _prep(prev)
    cs = _prep(cur)
    scored: list[tuple[float, int]] = []
    for d in sorted(candidates):
        score = _match_cost(ps, cs, d)
        if score is not None:
            scored.append((score, d))
    if not scored:
        return None
    scored.sort()
    best_cost, best_d = scored[0]
    # Identical repeated rows (a document of same-looking lines, a uniform
    # list) make shifts several pitches apart score the same.
    tied = [d for cost, d in scored if cost <= best_cost + 0.05]
    if len(tied) > 1:
        near_pred: list[int] = []
        if predicted is not None:
            window = max(24.0, predicted * 0.35)
            near_pred = [d for d in tied if abs(d - predicted) <= window]
        if near_pred:
            best_d = min(near_pred, key=lambda d: (abs(d - predicted), d))
        elif prior is not None:
            best_d = min(tied, key=lambda d: (abs(d - prior), d))
        else:
            best_d = min(tied)
    near = [
        d
        for cost, d in scored
        if abs(d - best_d) <= 2 and cost <= best_cost + 0.10
    ]
    if near:
        best_d = max(near)
    return best_d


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
    frame_p = _prep(frame_gray)
    region_p = _prep(region)
    best_off = -1
    best_score = float("inf")
    for base in bases:
        for off in range(max(off_min, base - radius), min(off_max, base + radius) + 1):
            score = _match_cost(region_p, frame_p, off - region_top)
            if score is None:
                continue
            if score < best_score - 0.01 or (
                abs(score - best_score) <= 0.01 and off < best_off
            ):
                best_score, best_off = score, off
    if best_off < 0 or best_score > MAX_MAD:
        return None
    return best_off


def stitch_frames(
    frames: list[Image.Image],
    max_height: int = 30000,
    steps: list[float] | None = None,
) -> Image.Image:
    """Stitch top-to-bottom scrolling frames into one tall RGB image.

    All frames must share the same width and be ordered from top to bottom with
    some vertical overlap (a downward scroll).  Returns an RGB ``Image`` whose
    height is at most ``max_height``.

    ``steps`` optionally gives the wheel notches that happened before each
    frame (in frame order).  Wheel notches alone cannot say how many pixels the
    page moved — that depends on the app, the zoom and smooth-scroll animation
    — but once a few frames have been aligned, the pixel distance per notch is
    known.  The expected shift is then used to break ties between shifts that
    match equally well on repetitive content.

    An empty ``frames`` list raises ``ValueError``; a single frame is returned
    as RGB (cropped to ``max_height``).  Blank frames and frames nearly
    identical to the previous one are dropped.  Each frame is aligned first
    relative to the previous frame, then against the canvas tail; a frame that
    cannot be verified against enough inked rows is skipped instead of being
    appended whole, and rows repeated at a seam are trimmed.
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

    if steps is None or len(steps) != len(frames):
        notches_in: list[float] = [0.0] * len(frames)
    else:
        notches_in = [max(0.0, float(value)) for value in steps]

    rgb_frames: list[np.ndarray] = []
    grays: list[np.ndarray] = []
    notches_list: list[float] = []
    for frame, notches in zip(frames, notches_in):
        rgb = np.array(frame.convert("RGB"), dtype=np.uint8)
        if rgb.shape[0] == 0:
            continue
        rgb_frames.append(rgb)
        grays.append(_gray(rgb))
        notches_list.append(notches)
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
    px_ratios: list[float] = []
    px_per_notch: float | None = None
    carry_notches = 0.0

    for frame_index, (rgb, gray, frame_notches) in enumerate(
        zip(rgb_frames, grays, notches_list)
    ):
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

        notches = frame_notches + carry_notches
        carry_notches = 0.0
        if _near_dup(prev_gray, gray) or _is_blank(gray):
            carry_notches = notches  # notches still belong to the next frame
            continue

        header = _header_rows(prev_gray, gray)
        predicted = None
        if px_per_notch is not None and notches > 0:
            predicted = int(round(px_per_notch * notches))

        # 1) align relative to the previous frame; consecutive frames share
        # the most content, so this shift is the most trustworthy.  The shift
        # is the scroll distance: overlap = frame height - shift.
        overlap = 0
        seam_cost: float | None = None
        shift = _relative_shift(prev_gray, gray, header, last_shift, predicted)
        if shift is not None:
            mad = _match_cost(_prep(prev_gray), _prep(gray), shift)
            if mad is not None and mad <= MAX_MAD:
                overlap = h - shift
                seam_cost = mad
                last_shift = shift
                if notches > 0 and shift >= 10:
                    ratio = shift / notches
                    if 5.0 <= ratio <= 800.0:
                        px_ratios = (px_ratios + [ratio])[-8:]
                        # Captures taken while the scroll is still animating
                        # under-report the distance, so the high quantile is a
                        # better estimate than the median.
                        px_per_notch = float(np.percentile(px_ratios, 75))
        log.debug(
            "longshot frame=%s notches=%.1f predicted=%s shift=%s cost=%s "
            "overlap=%s px_per_notch=%s",
            frame_index,
            notches,
            predicted,
            shift,
            None if seam_cost is None else round(seam_cost, 2),
            overlap,
            None if px_per_notch is None else round(px_per_notch, 1),
        )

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

        # Fractional display scales make the integer shift land one row late;
        # the rows repeated from the canvas bottom are then trimmed again.  A
        # pixel-exact match cannot be off, and trimming would eat identical
        # neighbouring rows (bubble edges, solid bands) instead.
        if seam_cost is not None and seam_cost > 0.8:
            above_n = min(SEAM_DUP_MAX, canvas_h, tail.shape[0])
            dup = _seam_duplicate_rows(
                tail[tail.shape[0] - above_n :],
                gray[overlap : overlap + min(SEAM_DUP_MAX, h - overlap)],
            )
            if dup:
                overlap += dup
                log.debug("longshot seam trimmed duplicate rows=%s", dup)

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
        "longshot stitched frames=%s skipped=%s height=%s px_per_notch=%s",
        len(rgb_frames),
        skipped,
        canvas_h,
        None if px_per_notch is None else round(px_per_notch, 1),
    )
    if canvas_h <= 0:
        return Image.new("RGB", (width, 0))
    return Image.fromarray(np.ascontiguousarray(canvas[:canvas_h]))
