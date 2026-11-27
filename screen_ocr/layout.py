"""Plain text that keeps the screenshot's visual rows and columns.

The OCR detector can split one visual line into several boxes (table cells, a
label far from its value, columns) or merge several columns into one box.  This
module groups lines back into visual rows and, for table-like pages, rebuilds
the column spacing from the per-token x positions saved by the pipeline.  Word
spacing inside a segment comes from the OCR text itself, so words are never cut
apart; only clear column gaps become extra spaces.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
# Amounts explicitly marked as another currency must keep their dollar sign.
_FOREIGN_CURRENCY_RE = re.compile(
    r"(?:\bUSD\b|US\$|\bHKD\b|HK\$|\bSGD\b|\bCAD\b|\bAUD\b|\bEUR\b|\bGBP\b|"
    r"美元|美金|港币|港元|新台币|新加坡元|加元|澳元|欧元|英镑)",
    re.IGNORECASE,
)
_DOLLAR_AMOUNT_RE = re.compile(r"[$＄](?=\s*[-−]?\s*\d)")


def correct_currency(text: str) -> str:
    """In a Chinese page, the recognizer often reads ¥ as $.

    On pages containing Chinese, turn ``$1,280.00`` into ``¥1,280.00`` unless
    the line marks a different currency (USD, US$, 美元, HK$, ...).  Pure
    English pages are left alone, so a real dollar amount is never rewritten.
    """
    if not _CJK_RE.search(text):
        return text
    lines = []
    for line in text.splitlines():
        if not _FOREIGN_CURRENCY_RE.search(line):
            line = _DOLLAR_AMOUNT_RE.sub("¥", line)
        lines.append(line)
    return "\n".join(lines)


@dataclass
class _Row:
    y0: float
    y1: float
    items: list = field(default_factory=list)

    @property
    def height(self) -> float:
        return max(1.0, self.y1 - self.y0)


def _is_rtl(text: str) -> bool:
    rtl = ltr = 0
    for char in text:
        direction = unicodedata.bidirectional(char)
        if direction in ("R", "AL"):
            rtl += 1
        elif direction == "L":
            ltr += 1
    return rtl > ltr


def _text_cells(text: str) -> int:
    """Rough terminal width: CJK / full-width glyphs count two cells."""
    cells = 0
    for char in text:
        if unicodedata.combining(char):
            continue
        if unicodedata.east_asian_width(char) in ("W", "F"):
            cells += 2
        else:
            cells += 1
    return max(1, cells)


def _line_tokens(line) -> list[tuple[str, float]] | None:
    """Tokens (text, centre x) when their text agrees with the line text."""
    spans = getattr(line, "_spans", None)
    if not spans:
        return None
    tokens = [(text, float(x)) for text, x in spans if text]
    if not tokens:
        return None
    joined = "".join(text for text, _ in tokens)
    if "".join(joined.split()) != "".join(line.text.split()):
        return None
    return tokens


def _line_segments(line, cell_w: float) -> list[tuple[str, float]]:
    """A line as (text, centre x) word / column segments.

    Normal spaces stay in the text; a segment break only happens where the
    geometric gap is clearly wider than a space, or where a space token sits and
    the next word starts.  This keeps columns from being lost while never
    inserting spaces inside a word.
    """
    tokens = _line_tokens(line)
    if not tokens:
        text = line.text.strip()
        if not text:
            return []
        return [(text, (float(line.box[0]) + float(line.box[2])) / 2)]

    segments: list[tuple[str, float]] = []
    parts: list[str] = []
    first_x = last_x = None
    previous_width = previous_x = None

    def close() -> None:
        nonlocal parts, first_x, last_x
        text = "".join(parts).strip()
        if text and first_x is not None and last_x is not None:
            segments.append((text, (first_x + last_x) / 2))
        parts = []
        first_x = last_x = None

    for text, x in tokens:
        if not text:
            continue
        if not text.strip():
            if parts:
                parts.append(" ")
            continue
        width = _text_cells(text)
        if parts and previous_x is not None:
            expected = (previous_width + width) * cell_w / 2
            # A column gap is wider than a normal word space; token jitter inside
            # a word stays under one cell.
            if x - previous_x - expected > 1.0 * cell_w:
                close()
        if first_x is None:
            first_x = x
        last_x = x
        parts.append(text)
        previous_width, previous_x = width, x
    close()
    return segments


def _estimate_cell_width(lines, fallback: float) -> float:
    """Pixels per ASCII cell, from gaps between neighbouring tokens."""
    pairs = []
    for line in lines:
        tokens = _line_tokens(line)
        if not tokens:
            continue
        previous = None
        for text, x in tokens:
            if not text.strip():
                continue
            width = _text_cells(text)
            if previous is not None:
                delta = x - previous[1]
                average = (previous[0] + width) / 2
                if delta > 0 and average > 0:
                    pairs.append((delta, average))
            previous = (width, x)
    if not pairs:
        return fallback
    deltas = sorted(delta for delta, _ in pairs)
    median = deltas[len(deltas) // 2]
    # Columns are much wider than the character pitch; keep only normal gaps.
    estimates = sorted(delta / width for delta, width in pairs if delta <= 1.8 * median)
    if not estimates:
        return fallback
    return max(3.0, estimates[len(estimates) // 2])


def _row_chunks(row: _Row, cell_w: float) -> list[tuple[str, float]]:
    chunks: list[tuple[str, float]] = []
    for line in row.items:
        chunks.extend(_line_segments(line, cell_w))
    chunks.sort(key=lambda chunk: chunk[1])
    return chunks


def _row_column_gaps(row: _Row, cell_w: float) -> int:
    chunks = _row_chunks(row, cell_w)
    gaps = 0
    for (text_a, x_a), (text_b, x_b) in zip(chunks, chunks[1:]):
        expected = (_text_cells(text_a) + _text_cells(text_b)) * cell_w / 2
        if x_b - x_a - expected > 2.0 * cell_w:
            gaps += 1
    return gaps


def _is_column_page(rows: list[_Row], cell_w: float) -> bool:
    """True when at least two rows have clear column gaps (or one row has three)."""
    column_rows = 0
    best_gaps = 0
    for row in rows:
        gaps = _row_column_gaps(row, cell_w)
        best_gaps = max(best_gaps, gaps)
        if gaps >= 2:
            column_rows += 1
    return column_rows >= 2 or best_gaps >= 3


def _spaced_row(row: _Row, base_x: float, cell_w: float) -> str:
    """Place word / column segments on a character grid from their original x.

    Segments are words or whole columns, so this aligns columns without ever
    inserting a space inside a word.
    """
    pieces: list[str] = []
    cursor = 0
    first = True
    for text, x in _row_chunks(row, cell_w):
        text = text.strip()
        if not text:
            continue
        width = _text_cells(text)
        target = max(0, int(round((x - base_x) / cell_w - width / 2)))
        if first and target <= 1:  # sub-cell rounding, not real indentation
            target = 0
        if target > cursor:
            pieces.append(" " * (target - cursor))
            cursor = target
        pieces.append(text)
        cursor += width
        first = False
    return "".join(pieces).rstrip()


def _plain_row(row: _Row, base_x: float, median_h: float) -> str:
    """Rows that are not tabular: keep the line's own text and spacing."""
    row.items.sort(key=lambda line: line.box[0])
    offset = float(row.items[0].box[0]) - base_x
    char_w = max(4.0, median_h * 0.55)
    indent = max(0, min(32, int(round(offset / char_w))))
    pieces: list[str] = []
    previous = None
    for line in row.items:
        text = line.text.strip()
        if not text:
            continue
        if previous is None:
            separator = " " * indent
        else:
            gap = float(line.box[0]) - float(previous.box[2])
            separator = " " if gap <= 1.2 * median_h else "\t"
        pieces.append(separator + text)
        previous = line
    return "".join(pieces).rstrip()


def layout_text(page) -> str:
    """Text of a Page with one line per visual row of the image."""
    if getattr(page, "vertical", False):
        return page.text.strip()
    lines = [line for line in page.lines if line.text.strip()]
    if not lines:
        return ""
    if _is_rtl(" ".join(line.text for line in lines)):
        return page.text.strip()

    heights = sorted(float(line.box[3] - line.box[1]) for line in lines)
    median_h = max(1.0, heights[len(heights) // 2])

    rows: list[_Row] = []
    for line in sorted(
        lines, key=lambda item: ((item.box[1] + item.box[3]) / 2, item.box[0])
    ):
        y0, y1 = float(line.box[1]), float(line.box[3])
        height = max(1.0, y1 - y0)
        best, best_overlap = None, 0.0
        for row in rows[-3:]:
            overlap = min(y1, row.y1) - max(y0, row.y0)
            if overlap > best_overlap:
                best, best_overlap = row, overlap
        if best is not None and best_overlap >= 0.5 * min(height, best.height):
            best.items.append(line)
            best.y0 = min(best.y0, y0)
            best.y1 = max(best.y1, y1)
        else:
            rows.append(_Row(y0, y1, [line]))

    rows.sort(key=lambda row: (row.y0 + row.y1) / 2)
    base_x = min(float(line.box[0]) for line in lines)

    # Token positions are in the upright, deskewed page; use them only when the
    # page was not turned or straightened, otherwise the line boxes are the truth.
    use_spans = (
        not getattr(page, "rotation", 0)
        and abs(float(getattr(page, "skew", 0.0))) < 0.01
        and any(getattr(line, "_spans", None) for line in lines)
    )
    cell_w = _estimate_cell_width(lines, median_h * 0.55)
    columns = use_spans and _is_column_page(rows, cell_w)

    out: list[str] = []
    for row in rows:
        if columns and _row_column_gaps(row, cell_w) >= 1:
            text = _spaced_row(row, base_x, cell_w)
        else:
            text = _plain_row(row, base_x, median_h)
        if text.strip():
            out.append(text)
    return "\n".join(out)
