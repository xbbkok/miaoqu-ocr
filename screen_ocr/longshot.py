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

__all__ = ["stitch_frames", "LongStitcher"]

log = logging.getLogger("miaoqu_ocr.longshot")

MATCH_WIDTH = 360  # width used for the coarse template match
MIN_OVERLAP = 16  # overlap (rows) below this is not trusted
MAX_MAD = 16.0  # ink-weighted mean |diff| (0..255) accepted as a match
BLANK_STD = 2.0  # greyscale std below this counts as a blank frame
DUP_MAD = 1.0  # frames this similar to the previous one are dropped
HEADER_MAD = 2.0  # leading rows this similar to the previous frame are sticky
HEADER_MAX = 0.25  # never treat more than this fraction as a sticky header
TAIL_MIN_ROWS = 1200  # greyscale canvas history kept for matching
STRIPES = (0.12, 0.45, 0.78)  # template stripe centres, fraction of height
REL_SCORE_MIN = 0.4  # TM_CCOEFF_NORMED below this rejects a relative shift
SCORE_CAP = 255.0  # per-pixel difference is clipped here before averaging
SCORE_KEEP = 0.6  # shortest overlap prefix considered when a tail changed
PREP_X = 4  # horizontal area-downscale used by the alignment scorer
INK_MIN = 2.5  # rows whose greyscale std is below this count as blank
INK_MIN_ROWS = 6  # an overlap with fewer inked rows proves nothing
INK_DELTA = 7.0  # pixels this far from the row background count as ink
INK_MIN_PIXELS = 60  # an overlap with fewer ink pixels proves nothing
SEAM_DUP_MAX = 72  # longest repeated band looked for at a seam
TINY_MAD = 12.0  # near-exact score required for a 1..MIN_OVERLAP-1 row overlap
SMALL_OVERLAP_MAD = 12.0  # stricter score when only a sliver of rows overlaps
BLANK_ROW_MAD = 3.0  # blank-overlap rows must match this closely to align on them
STATIC_MAD = 3.0  # rows at the same position this similar across two frames
STATIC_MIN_ROWS = 10  # shortest fixed-UI band worth cutting out
STATIC_GAP = 4  # tolerate a few changed rows inside one fixed band
STATIC_PAIR_MOVED = 4.0  # frame pairs this different are informative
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


def _frame_changed_enough(prev: np.ndarray | None, cur: np.ndarray) -> bool:
    """True when two frames show clearly different content.

    Used to distinguish a real fast scroll (the whole viewport changed) from a
    streaming page updating a few lines while the scroll position stays put.
    """
    if prev is None or prev.shape != cur.shape:
        return True
    step_y = max(1, cur.shape[0] // 64)
    step_x = max(1, cur.shape[1] // 200)
    a = prev[::step_y, ::step_x].astype(np.int16)
    b = cur[::step_y, ::step_x].astype(np.int16)
    return float(np.abs(a - b).mean()) > 2.5


def _blank_overlap_shift(
    prev: np.ndarray,
    cur: np.ndarray,
    predicted: int | None,
    last_shift: int | None,
) -> int | None:
    """Shift for a frame pair whose overlap is blank/whitespace.

    A large white gap or the blank top of an animated media element leaves
    too little ink for the normal scorer to confirm a shift, even though every
    overlapping row matches exactly.  Any shift whose overlap stays inside the
    blank band gives the same seamless white seam; use the motion estimate
    (previous shift / wheel prior) clamped into that band instead of skipping
    the frame and cutting its whole height out of the long image.
    """
    h = cur.shape[0]
    if prev.shape[0] != h or h < 2:
        return None
    ink_prev = prev.std(axis=1) > INK_MIN
    ink_cur = cur.std(axis=1) > INK_MIN
    prev_idx = np.flatnonzero(ink_prev)
    cur_idx = np.flatnonzero(ink_cur)
    prev_end = int(prev_idx[-1]) + 1 if prev_idx.size else 0
    cur_start = int(cur_idx[0]) if cur_idx.size else h
    d_min = max(1, prev_end, h - cur_start)
    hi = h - 1
    if d_min > hi:
        return None
    candidates: list[int] = []
    if last_shift is not None:
        candidates.append(int(last_shift))
    if predicted is not None:
        candidates.append(int(predicted))
    candidates.append(d_min)
    for cand in candidates:
        d = min(max(cand, d_min), hi)
        a = prev[d:]
        b = cur[: h - d]
        if a.shape[0] == 0 or b.shape[0] == 0:
            continue
        diff = np.abs(a.astype(np.int16) - b.astype(np.int16)).mean(axis=1)
        if float(diff.max()) <= BLANK_ROW_MAD:
            return d
    return None


def _fast_jump_window(h: int) -> int:
    """Expected overlaps up to this many rows are too small to verify safely."""
    return max(2 * MIN_OVERLAP, int(h * 0.08))


def _tiny_overlap_cost(
    prev: np.ndarray, cur: np.ndarray, shift: int
) -> float | None:
    """Mean |diff| over the 1..MIN_OVERLAP-1 rows shared at ``shift``.

    Only used with the wheel prior when the page jumped almost a full frame;
    returns None when those few rows carry no ink to verify.
    """
    h = cur.shape[0]
    n = h - shift
    if n <= 0 or n >= MIN_OVERLAP:
        return None
    a = prev[shift : shift + n]
    b = cur[:n]
    mask = _ink_mask(a, b)
    if int(mask.sum()) < 20:
        return None
    return float(np.abs(a - b)[mask].mean())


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
    """Area-downscaled copy for matching: keeps glyph mass, drops noise.

    A light vertical blur makes the score tolerant of fractional-pixel
    scrolling (Electron/Chromium smooth scroll, 125%/150% scaling), where the
    same text row is antialiased differently from frame to frame.
    """
    import cv2

    h, w = gray.shape
    tw = w // PREP_X
    if tw < 32:
        out = gray.astype(np.float32)
    else:
        out = cv2.resize(gray, (tw, h), interpolation=cv2.INTER_AREA).astype(
            np.float32
        )
    if h >= 8:
        out = cv2.GaussianBlur(out, (1, 7), 0)
    return out


def _half(prepped: np.ndarray) -> np.ndarray:
    """Half-resolution copy used for the exhaustive coarse scan."""
    import cv2

    h, w = prepped.shape
    return cv2.resize(
        prepped, (max(16, w // 2), max(1, h // 2)), interpolation=cv2.INTER_AREA
    )


def _ink_mask(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Pixels carrying ink in either array (compared to each row's background)."""
    bg_a = float(np.median(a[::4, ::4]))
    bg_b = float(np.median(b[::4, ::4]))
    return (np.abs(a - bg_a) > INK_DELTA) | (np.abs(b - bg_b) > INK_DELTA)


def _match_cost(
    prev: np.ndarray,
    cur: np.ndarray,
    shift: int,
    cap: float = SCORE_CAP,
) -> float | None:
    """Ink-weighted mean |diff| over the overlap, minus a changed tail.

    Only ink pixels (strokes, borders) are scored; white page background is
    ignored.  Averaging whole rows mostly averages white paper, which makes
    two different lines of small text look almost identical (and wrong shifts
    that merely line up the row rhythm win).  A light vertical blur from
    ``_prep`` keeps the score tolerant of fractional-pixel smooth scrolling.

    A capture may differ from the previous one in its newest rows — a streaming
    answer being rewritten at the bottom — and those rows sit at the end of the
    overlap.  The score is therefore the best mean over a prefix of the
    overlap: a changed tail is cut off, an interior change still counts.  An
    overlap with too little ink to judge is rejected instead of being
    "verified" by white-on-white.
    """
    h = cur.shape[0]
    limit = h - int(h * STREAM_GUARD)
    n = min(prev.shape[0] - shift, limit)
    if shift < 0 or n < MIN_OVERLAP:
        return None
    a = prev[shift : shift + n]
    b = cur[:n]
    mask = _ink_mask(a, b)
    row_sum = np.where(mask, np.minimum(np.abs(a - b), cap), 0.0).sum(axis=1)
    row_cnt = mask.sum(axis=1)
    sums = np.concatenate(([0.0], np.cumsum(row_sum)))
    counts = np.concatenate(([0.0], np.cumsum(row_cnt)))
    # A prefix that drops a changed bottom still has to verify a substantial
    # share of the overlap's ink; otherwise a wrong shift could cherry-pick a
    # tiny matching header line inside an otherwise blank band.
    need = max(INK_MIN_PIXELS, n // 8, int(float(counts[-1]) * 0.4))
    lo = max(MIN_OVERLAP, int(n * SCORE_KEEP))
    best: float | None = None
    for end in range(int(lo), n + 1, 4):
        cnt = float(counts[end])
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
    """Fixed UI bands that persist across most consecutive frame pairs.

    A pair only counts when the page clearly moved between its two frames.
    Nearly identical frames cannot tell a fixed bar from a slow scroll, and a
    couple of coincidental matches would otherwise delete real content rows
    from every frame.  Three informative pairs are required, and a band must
    repeat in three quarters of them.
    """
    if len(grays) < 2:
        return []
    h = grays[0].shape[0]
    votes = np.zeros(h, dtype=np.int32)
    pairs = 0
    same_inked = 0
    inked_rows = 0
    for prev, cur in zip(grays, grays[1:]):
        if prev.shape != cur.shape:
            continue
        step = max(1, prev.shape[1] // 200)
        sample_prev = prev[:, ::step].astype(np.int16)
        sample_cur = cur[:, ::step].astype(np.int16)
        moved = float(np.abs(sample_prev - sample_cur).mean())
        if moved < STATIC_PAIR_MOVED:
            continue  # paused or barely moved: no information
        pairs += 1
        row_diff = np.abs(sample_prev - sample_cur).mean(axis=1)
        inked = (prev.std(axis=1) > 3.0) | (cur.std(axis=1) > 3.0)
        same_inked += int(((row_diff <= STATIC_MAD) & inked).sum())
        inked_rows += int(inked.sum())
        for s, e in _same_position_bands(prev, cur):
            votes[s:e] += 1
    if pairs < 3:
        return []
    # A page whose inked rows mostly match at the same y is uniform content
    # (identical list rows, a pattern), not fixed UI: cutting it would delete
    # real rows.
    if inked_rows and same_inked / inked_rows > 0.6:
        return []
    need = max(2, int(np.ceil(pairs * 0.75)))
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
        if e - s >= STATIC_MIN_ROWS
        and float(ink[s:e].mean()) >= 0.25
        # Fixed UI is anchored to the captured viewport: a title bar at the
        # top, an input bar at the bottom.  Bands in the middle are almost
        # always page content whose rows happen to repeat at the same y, and
        # cutting them leaves holes in the long image.
        and (s <= 4 or e >= h - 4)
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
    # Keep the exhaustive scan conservative: with only a sliver of overlap a
    # periodic table or list can match several rows too far down.  Bigger fast
    # flicks are brought in through the wheel prior in _relative_shift.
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
        top = h - MIN_OVERLAP
        center = min(max(1, predicted), top)
        radius = max(8, int(predicted * 0.06))
        for d in range(max(1, center - radius), min(top, center + radius) + 1):
            candidates.add(d)
    if not candidates:
        return None

    ps = _prep(prev)
    cs = _prep(cur)
    # A fast flick can leave only a handful of overlapping rows.  The normal
    # scorer rejects those, but with the wheel prior pointing at a jump of
    # almost a full frame an exact pixel match on those rows still pins the
    # shift and avoids duplicating the overlap band at the seam.
    if predicted is not None and predicted >= h - _fast_jump_window(h):
        radius = max(8, int(predicted * 0.06))
        lo_t = max(h - MIN_OVERLAP + 1, predicted - radius)
        hi_t = min(h - 1, predicted + radius)
        best_tiny: tuple[tuple[float, int, int], int] | None = None
        for d in range(lo_t, hi_t + 1):
            cost = _tiny_overlap_cost(ps, cs, d)
            if cost is None or cost > TINY_MAD:
                continue
            key = (cost, abs(d - predicted), d)
            if best_tiny is None or key < best_tiny[0]:
                best_tiny = (key, d)
        if best_tiny is not None:
            return best_tiny[1]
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
    # list) make shifts several pitches apart score the same.  On animated or
    # otherwise changing content every candidate has a noisy floor; a slightly
    # lower score far from the wheel prediction is not trustworthy there.
    if predicted is not None and best_cost > 0.6 * MAX_MAD:
        margin = max(1.0, best_cost * 0.25)
    else:
        margin = max(0.05, min(0.6, best_cost * 0.5))
    tied = [d for cost, d in scored if cost <= best_cost + margin]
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
    specs: list[tuple[int, int]] = []
    for frac in STRIPES:
        specs.append((int(round(h * frac - th / 2)), th))
    specs.append((header + 2, th))
    # Thin bands near the top still overlap when a fast flick moves almost a
    # whole frame; they let such a frame anchor to the canvas instead of being
    # skipped and leaving a gap.
    for band_h in (16, 24, 32, 48):
        if band_h >= h:
            continue
        for frac in (0.0, 0.04, 0.08):
            specs.append((max(header + 2, int(round(h * frac))), band_h))
    seen: list[tuple[int, int]] = []
    for raw, band_h in specs:
        s = min(max(0, raw), max(0, h - band_h))
        if s < header:
            s = header + 2
        if s < 0 or s + band_h > h:
            continue
        if any(abs(s - us) <= 2 and abs(band_h - uh) <= 2 for us, uh in seen):
            continue
        seen.append((s, band_h))
        s_s = int(round(s * sy))
        th_s = max(6, int(round(band_h * sy)))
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


class LongStitcher:
    """Incremental form of :func:`stitch_frames`, used for the live preview.

    Frames are added one at a time and :meth:`image` returns what has been
    built so far, so the preview updates within one frame instead of
    re-stitching the whole capture every time.  The per-frame decisions use the
    same helpers and thresholds as :func:`stitch_frames`; the only difference
    is that fixed-UI bands are cut by the final pass, which sees all frames.
    """

    def __init__(
        self,
        width: int,
        max_height: int = 30000,
        static_bands: list[tuple[int, int]] | None = None,
    ) -> None:
        self.width = int(width)
        self.max_height = int(max_height)
        self.canvas = np.zeros((self.max_height, self.width, 3), dtype=np.uint8)
        self.canvas_h = 0
        self.tail = np.zeros((0, self.width), dtype=np.uint8)
        self.tail_top = 0
        self.prev_gray: np.ndarray | None = None
        self.last_shift: int | None = None
        self.skipped = 0
        self.frames = 0
        self.px_per_notch: float | None = None
        self._cal_shift = 0.0
        self._cal_notches = 0.0
        self._carry_notches = 0.0
        self._bands = list(static_bands or [])
        self._keep: np.ndarray | None = None

    def _cut(
        self, rgb: np.ndarray, gray: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        if not self._bands:
            return rgb, gray
        if self._keep is None:
            keep = np.ones(rgb.shape[0], dtype=bool)
            for start, end in self._bands:
                keep[start:end] = False
            self._keep = keep
        if self._keep.shape[0] != rgb.shape[0]:
            return rgb, gray
        return rgb[self._keep], gray[self._keep]

    def add_frame(self, image: Image.Image, notches: float = 0.0) -> bool:
        """Add one captured frame (PIL image).  Returns True if it was used."""
        rgb = np.array(image.convert("RGB"), dtype=np.uint8)
        if rgb.shape[0] == 0:
            return False
        rgb, gray = self._cut(rgb, _gray(rgb))
        return self.add_arrays(rgb, gray, notches)

    def add_arrays(
        self, rgb: np.ndarray, gray: np.ndarray, notches: float = 0.0
    ) -> bool:
        """Add one frame already converted to RGB / greyscale arrays."""
        if self.canvas_h >= self.max_height:
            return False
        self.frames += 1
        h = rgb.shape[0]
        if h == 0:
            return False

        if self.canvas_h == 0:  # first non-empty frame
            h = min(h, self.max_height)
            self.canvas[:h] = rgb[:h]
            self.canvas_h = h
            self.tail = gray[:h][-(max(TAIL_MIN_ROWS, 3 * h)) :]
            self.tail_top = self.canvas_h - self.tail.shape[0]
            self.prev_gray = gray
            return True

        notches = float(notches) + self._carry_notches
        self._carry_notches = 0.0
        prev_gray = self.prev_gray
        if _near_dup(prev_gray, gray) or _is_blank(gray):
            self._carry_notches = notches  # notches belong to the next frame
            return False

        header = _header_rows(prev_gray, gray)
        predicted = None
        if self.px_per_notch is not None and notches > 0:
            predicted = int(round(self.px_per_notch * notches))

        # 1) align relative to the previous frame; consecutive frames share
        # the most content, so this shift is the most trustworthy.  The shift
        # is the scroll distance: overlap = frame height - shift.
        overlap = 0
        seam_cost: float | None = None
        blank_aligned = False
        blank_shift = _blank_overlap_shift(
            prev_gray, gray, predicted, self.last_shift
        )
        shift = _relative_shift(prev_gray, gray, header, self.last_shift, predicted)
        if shift is not None:
            prev_prep = _prep(prev_gray)
            cur_prep = _prep(gray)
            if shift > h - MIN_OVERLAP:
                mad = _tiny_overlap_cost(prev_prep, cur_prep, shift)
                mad_limit = TINY_MAD
            else:
                mad = _match_cost(prev_prep, cur_prep, shift)
                mad_limit = MAX_MAD
                if h - shift < max(2 * MIN_OVERLAP, int(h * 0.08)):
                    mad_limit = SMALL_OVERLAP_MAD
            if mad is not None and mad <= mad_limit:
                overlap = h - shift
                seam_cost = mad
                self.last_shift = shift
                # Cumulative distance / notches converges even while the page
                # is still animating: a capture taken before the page moved
                # contributes zero distance and its notches, the following one
                # contributes the movement, and the running ratio settles at
                # the true pixels per notch.
                if notches > 0 or self._cal_notches > 0:
                    self._cal_shift += shift
                    self._cal_notches += notches
                    if self._cal_notches >= 1.0:
                        self.px_per_notch = self._cal_shift / self._cal_notches
                        if self._cal_notches > 40:
                            self._cal_shift *= 0.5
                            self._cal_notches *= 0.5
        log.debug(
            "longshot frame=%s notches=%.1f predicted=%s shift=%s cost=%s "
            "overlap=%s px_per_notch=%s",
            self.frames,
            notches,
            predicted,
            shift,
            None if seam_cost is None else round(seam_cost, 2),
            overlap,
            None
            if self.px_per_notch is None
            else round(self.px_per_notch, 1),
        )

        # 2) blank overlap (white gap, blank part of an animated media block):
        # every overlapping row matches, so the shift is only constrained to a
        # blank band.  Keep the frame and use the motion estimate inside it.
        if overlap == 0 and blank_shift is not None:
            overlap = h - blank_shift
            seam_cost = 0.0
            blank_aligned = True
            self.last_shift = blank_shift
            log.info(
                "longshot blank overlap aligned frame=%s shift=%s predicted=%s",
                self.frames,
                blank_shift,
                predicted,
            )

        # 3) fallback: absolute match against the canvas tail.
        if overlap == 0:
            offset = _match_offset(
                self.tail, self.tail_top, self.canvas_h, gray, header
            )
            if offset is not None:
                overlap = self.canvas_h - offset
                if overlap >= h:
                    self.prev_gray = gray  # frame already contained in canvas
                    return False
                if overlap < MIN_OVERLAP:
                    overlap = 0

        # Never append a whole frame: if the two frames cannot be aligned the
        # page moved backwards (auto-scroll, streaming re-layout) or changed too
        # much, and appending would duplicate a big block in the long image.
        # Skipping the frame merely leaves a gap, and the next frame can still
        # align against this one.
        if overlap < MIN_OVERLAP and not blank_aligned:
            # A fast flick can move almost a whole frame between two captures.
            # There is no reliable pixel overlap left to verify, but the wheel
            # notches say the page really jumped forward and the frames show
            # different content; keep the frame instead of silently dropping
            # its whole height from the long image.
            fast_jump_window = _fast_jump_window(h)
            fast_jump = (
                predicted is not None
                and notches > 0
                and predicted >= h - fast_jump_window
                and _frame_changed_enough(prev_gray, gray)
            )
            if fast_jump:
                log.info(
                    "longshot fast jump notches=%.1f predicted=%s; appending "
                    "frame whole",
                    notches,
                    predicted,
                )
                overlap = 0
                seam_cost = None
            elif (
                predicted is not None
                and 0 < predicted <= h - MIN_OVERLAP
                and _frame_changed_enough(prev_gray, gray)
            ):
                # Animated/dynamic content can defeat pixel verification even
                # though the page really scrolled; keep the frame at the wheel
                # estimate instead of cutting its height out of the image.
                log.info(
                    "longshot dynamic overlap aligned frame=%s shift=%s",
                    self.frames,
                    predicted,
                )
                overlap = h - predicted
                seam_cost = None
                self.last_shift = predicted
            else:
                self.skipped += 1
                log.info(
                    "longshot frame skipped frame=%s notches=%.1f predicted=%s "
                    "shift=%s",
                    self.frames,
                    notches,
                    predicted,
                    shift,
                )
                self.prev_gray = gray
                return False

        # Fractional display scales make the integer shift land one row late;
        # the rows repeated from the canvas bottom are then trimmed again.  A
        # pixel-exact match cannot be off, and trimming would eat identical
        # neighbouring rows (bubble edges, solid bands) instead.
        if seam_cost is not None and seam_cost > 0.8:
            above_n = min(SEAM_DUP_MAX, self.canvas_h, self.tail.shape[0])
            dup = _seam_duplicate_rows(
                self.tail[self.tail.shape[0] - above_n :],
                gray[overlap : overlap + min(SEAM_DUP_MAX, h - overlap)],
            )
            if dup:
                overlap += dup
                log.debug("longshot seam trimmed duplicate rows=%s", dup)

        new_rows = rgb[overlap:]
        if new_rows.shape[0] == 0:
            self.prev_gray = gray
            return False
        room = self.max_height - self.canvas_h
        if room <= 0:
            return False
        n = min(new_rows.shape[0], room)

        self.canvas[self.canvas_h : self.canvas_h + n] = new_rows[:n]
        self.canvas_h += n

        self.tail = _append_tail(
            self.tail, gray[overlap : overlap + n], max(TAIL_MIN_ROWS, 3 * h)
        )
        self.tail_top = self.canvas_h - self.tail.shape[0]
        self.prev_gray = gray
        return True

    def image(self) -> Image.Image:
        if self.canvas_h <= 0:
            return Image.new("RGB", (self.width, 0))
        return Image.fromarray(np.ascontiguousarray(self.canvas[: self.canvas_h]))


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
        rows = sum(e - s for s, e in static_bands)
        log.info("longshot removed static UI bands=%s rows=%s", static_bands, rows)

    stitcher = LongStitcher(width, max_height, static_bands)
    for frame, notches in zip(frames, notches_in):
        stitcher.add_frame(frame, notches)
        if stitcher.canvas_h >= max_height:
            break

    log.info(
        "longshot stitched frames=%s skipped=%s height=%s px_per_notch=%s",
        stitcher.frames,
        stitcher.skipped,
        stitcher.canvas_h,
        None
        if stitcher.px_per_notch is None
        else round(stitcher.px_per_notch, 1),
    )
    return stitcher.image()
