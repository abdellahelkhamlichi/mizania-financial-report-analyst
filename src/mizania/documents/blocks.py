"""Read a report from the text blocks saved by another program (PyMuPDF layout), when the PDF itself is out of reach.

Blocks give the words and the rectangle of each printed row, not the place of every word. Columns are rebuilt in the order of the
heading, so the same table reader runs on them. Used for three Moroccan reports; the boxes shown are those of the rows.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from mizania.documents.numbers import parse
from mizania.documents.pages import Page, Word, group_lines
from mizania.documents.table import SHORT_YEAR, YEAR

WIDTH, RIGHT = 600.0, 560.0
STEP = 70.0


class BlockDocument:
    """Same interface as Document. Wide sheets that hold two printed pages are cut in two."""

    def __init__(self, path: Path | str):
        self._sheets: list[tuple[int, list[dict]]] = []
        for sheet in json.loads(Path(path).read_text())["layout_blocks"]:
            blocks = [b for b in sheet["blocks"] if (b.get("text") or "").strip()]
            wide = max((b["bbox"][2] for b in blocks), default=0) > 700
            half = 595.0
            for side in (0, 1) if wide else (0,):
                kept = [b for b in blocks if not wide or (b["bbox"][0] >= half) == bool(side)]
                self._sheets.append((int(sheet["page"]) + 1, [_shift(b, half * side) for b in kept]))
        self._pages: dict[int, Page] = {}

    def __len__(self) -> int:
        return len(self._sheets)

    def sheet(self, number: int) -> int:
        """Page of the PDF for a page of this document."""
        return self._sheets[number - 1][0]

    def raw_text(self, number: int) -> str:
        return "\n".join(b["text"] for b in self._sheets[number - 1][1])

    def page(self, number: int) -> Page:
        if number not in self._pages:
            words = [w for b in self._sheets[number - 1][1] for w in _lay_out(b)]
            self._pages[number] = Page(number, WIDTH, 842.0, group_lines(words))
        return self._pages[number]


def _shift(block: dict, by: float) -> dict:
    x0, y0, x1, y1 = block["bbox"]
    return {"bbox": (x0 - by, y0, x1 - by, y1), "text": block["text"]}


def _rows(text: str) -> list[tuple[str, list[str]]]:
    """'Stocks / 9 / 484 / 445 / 323' becomes one label and its figures, in order."""
    rows: list[tuple[str, list[str]]] = []
    for raw in text.split("\n"):
        part = re.sub(r"[\x00-\x1f]", " ", raw).strip()
        if not part:
            continue
        figure = parse(part, french=True) is not None or bool((YEAR.search(part) and len(part) <= 22) or (SHORT_YEAR.search(part) and len(part) < 12))
        if figure and rows:
            rows[-1][1].append(part)
        elif rows and not rows[-1][1]:
            rows[-1] = (f"{rows[-1][0]} {part}", [])
        elif figure:
            rows.append(("", [part]))
        else:
            rows.append((part, []))
    return rows


def _lay_out(block: dict) -> list[Word]:
    x0, y0, _, y1 = block["bbox"]
    rows = _rows(block["text"])
    words, height = [], (y1 - y0) / max(len(rows), 1)
    for k, (label, figures) in enumerate(rows):
        top, bottom = y0 + k * height, y0 + (k + 1) * height
        x = x0
        for token in label.split():
            words.append(Word(token, round(x, 1), top, round(x + 3.0 * len(token), 1), bottom))
            x += 3.0 * len(token) + 1.5
        for n, text in enumerate(reversed(figures)):
            right = RIGHT - n * STEP
            shown = (YEAR.search(text) or SHORT_YEAR.search(text)) if parse(text, french=True) is None else None
            text = shown.group(0) if shown else text.replace(" ", "\u202f")
            words.append(Word(text, right - 4.0 * len(text), top, right, bottom))
    return words
