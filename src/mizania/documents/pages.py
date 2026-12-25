"""Read a PDF into lines of words with their position on the page. Every figure keeps the place where it was read."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pypdfium2 as pdfium


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    y0: float                       # from the top of the page
    x1: float
    y1: float

    @property
    def height(self) -> float:
        return self.y1 - self.y0


@dataclass(frozen=True)
class Page:
    number: int                     # 1 for the first page of the file
    width: float
    height: float
    lines: tuple[tuple[Word, ...], ...]

    @property
    def text(self) -> str:
        return "\n".join(" ".join(w.text for w in line) for line in self.lines)


def group_lines(words: list[Word]) -> tuple[tuple[Word, ...], ...]:
    """Words whose middles are at the same height form a line; lines go down, words go right."""
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda w: ((w.y0 + w.y1) / 2, w.x0)):
        middle = (word.y0 + word.y1) / 2
        if lines:
            last = lines[-1]
            reference = sum((w.y0 + w.y1) / 2 for w in last) / len(last)
            if abs(middle - reference) < 0.45 * max(4.0, min(word.height, max(w.height for w in last))):
                last.append(word)
                continue
        lines.append([word])
    return tuple(tuple(sorted(line, key=lambda w: w.x0)) for line in lines)


class Document:
    """A PDF file opened once. Text of all pages is cheap; positions are read page by page when needed."""

    def __init__(self, path: Path | str | bytes):
        self.pdf = pdfium.PdfDocument(path)
        self._pages: dict[int, Page] = {}

    def __len__(self) -> int:
        return len(self.pdf)

    def raw_text(self, number: int) -> str:
        text = self.pdf[number - 1].get_textpage()
        return text.get_text_range()

    def page(self, number: int) -> Page:
        if number not in self._pages:
            self._pages[number] = self._read(number)
        return self._pages[number]

    def _read(self, number: int) -> Page:
        page = self.pdf[number - 1]
        width, height = page.get_size()
        text = page.get_textpage()
        content = text.get_text_range()
        words, letters, box = [], [], None
        # `content` can be shorter than the number of glyphs (line ends); walk the glyphs themselves.
        for i in range(text.count_chars()):
            letter = text.get_text_range(i, 1) if len(content) != text.count_chars() else content[i]
            if not letter or letter.isspace() or letter in "\u0000\ufffe\u00ad":
                if letters:
                    words.append(_word(letters, box, height))
                letters, box = [], None
                continue
            left, bottom, right, top = text.get_charbox(i, loose=True)
            if box and (left - box[2] > 0.6 * max(top - bottom, 1) or abs(bottom - box[1]) > 0.7 * max(top - bottom, 1)
                        or left < box[0] - 1):
                words.append(_word(letters, box, height))
                letters, box = [], None
            letters.append(letter)
            box = (left, bottom, right, top) if box is None else (min(box[0], left), min(box[1], bottom), max(box[2], right), max(box[3], top))
        if letters:
            words.append(_word(letters, box, height))
        return Page(number, width, height, group_lines([w for w in words if w.x1 > w.x0]))


def _word(letters, box, height) -> Word:
    left, bottom, right, top = box
    return Word("".join(letters), round(left, 2), round(height - top, 2), round(right, 2), round(height - bottom, 2))


def squash(text: str) -> str:
    """Letters and digits only, lower case, no accents: some files cut words in the middle ('Balance Shee t')."""
    import unicodedata

    plain = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in plain if not unicodedata.combining(c)).lower())
