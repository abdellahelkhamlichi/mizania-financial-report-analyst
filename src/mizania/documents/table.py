"""Turn a statement page into rows: a label, and one value per year."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from mizania.documents.numbers import DASHES, parse, scale
from mizania.documents.pages import Page, Word, squash

YEAR = re.compile(r"(?<!\d)(20[0-4]\d)(?!\d)")
SHORT_YEAR = re.compile(r"(?:\d{1,2}[-/. ])?(?:d[ée]c|juin|sept|mars|jan|12)[a-zé]*[-/. ]{1,2}(\d{2})(?!\d)", re.I)


@dataclass
class Cell:
    value: float
    words: tuple[Word, ...]
    year: int | None = None

    @property
    def text(self) -> str:
        return "".join(w.text for w in self.words)


@dataclass
class Row:
    page: int
    label: str
    cells: dict[int, Cell] = field(default_factory=dict)
    above: str = ""                 # label of the unfinished line just above, for titles written on two lines
    section: str = ""               # last heading without figures

    @property
    def key(self) -> str:
        return squash(self.label)


@dataclass
class Table:
    years: list[int]
    unit: float | None
    rows: list[Row]


def _year_words(line, line_above=()) -> list[tuple[int, float]]:
    """Fiscal years of a heading and the middle of the word that carries each. A year that ends on January 3, 2016 is fiscal year 2015."""
    early = [_middle(a) for text in (line, line_above) for a, b in zip(text, text[1:], strict=False)
             if a.text.lower().startswith("jan") and re.fullmatch(r"0?\d,?", b.text)]
    out = []
    for word in line:
        match = YEAR.search(word.text) or SHORT_YEAR.search(word.text)
        if match and len(word.text) <= 12:
            value = int(match.group(1))
            value += 0 if value > 100 else 2000
            out.append((value - any(-15 < _middle(word) - x < 65 for x in early), _middle(word)))
    return out


def _middle(word: Word) -> float:
    return (word.x0 + word.x1) / 2


def find_years(page: Page, expected: int | None = None, french: bool = False) -> list[tuple[int, float]]:
    """The heading line that names the periods: two to four different years, standing above the columns of figures."""
    best: list[tuple[int, float]] = []
    most = 0
    for k, line in enumerate(page.lines[: max(18, len(page.lines) // 2)]):
        years = _year_words(line, page.lines[k - 1] if k else ())
        distinct = {y for y, _ in years}
        if not 2 <= len(distinct) <= 4 or len(years) > 5:
            continue
        seen: set[int] = set()
        for k, (year, x) in enumerate(years):                        # 2013, 2013, 2013: broken years. Only the first column keeps its name
            if year in seen:
                years[k] = (-k, x)
            seen.add(year)
        if max(distinct) - min(distinct) > 4 or (expected and not expected - 1 <= max(distinct) <= expected + 1):
            continue
        left = min(x for _, x in years)
        if left < 0.3 * page.width and len(line) > 8:
            continue                                                 # a sentence that mentions years
        under = _figures_under(page, years, french)
        if under > most:
            best, most = years, under
    return best


def _figures_under(page: Page, years, french: bool) -> int:
    centres = sorted(x for _, x in years)
    gap = min(b - a for a, b in zip(centres, centres[1:], strict=False))
    if gap < 20:
        return 0
    count = 0
    for line in page.lines:
        for group in _merge_figures(line, french):
            text = " ".join(w.text for w in group) if french else "".join(w.text for w in group)
            if len(text) > 2 and parse(text, french) is not None and not YEAR.fullmatch(text):
                middle = (group[0].x0 + group[-1].x1) / 2
                count += min(abs(c - middle) for c in centres) < 0.4 * gap
    return count


def _merge_figures(line, french: bool) -> list[tuple[Word, ...]]:
    """Put back together figures cut by the file: '(' '1,577' ')', '12' '589,2'."""
    groups: list[list[Word]] = []
    for word in line:
        text = word.text
        figure = bool(re.fullmatch(r"[()$€\-−–—]*[\d.,]*[()%]*", text)) and text not in {"."}
        if groups and figure and groups[-1][-1] is not None:
            last = groups[-1]
            gap = word.x0 - last[-1].x1
            joined = "".join(w.text for w in last)
            closing = text in {")", ")%", "%"} and re.search(r"\d$", joined)
            opening = joined in {"(", "$(", "-", "$", "($"} and re.search(r"\d", text) and gap < 60
            thousands = french and re.search(r"\d$", joined) and re.fullmatch(r"\d{3}(?:[,.]\d+)?\)?", text) and gap < 0.55 * max(
                word.height, 6)
            if (closing and gap < 12) or opening or thousands:
                last.append(word)
                continue
        groups.append([word])
    return [tuple(g) for g in groups]


def read_table(pages: list[Page], expected: int | None = None, french: bool = False) -> Table:
    """Rows of a statement printed on one or two pages."""
    rows: list[Row] = []
    years: list[tuple[int, float]] = []
    unit = None
    for page in pages:
        header = find_years(page, expected, french)
        if header and (not years or _figures_under(page, header, french) > _figures_under(page, years, french)):
            years = header                                           # otherwise the columns of the page before go on
        if unit is None:
            unit = scale("\n".join(" ".join(w.text for w in line) for line in page.lines[:22]))
        if not years:
            continue
        rows += _read_rows(page, years, french)
    _name_blank_totals(rows)
    for row in rows:
        row.cells = {y: c for y, c in row.cells.items() if y > 0}
    return Table([y for y, _ in years if y > 0], unit, [r for r in rows if r.cells])


def _name_blank_totals(rows: list[Row]) -> None:
    """Some reports print totals without a label. Two cases are safe: the largest amount printed twice in a balance sheet (total assets,
    then liabilities and equity), and the first unnamed total after the heading 'Revenues'."""
    blank = [r for r in rows if not r.key and r.cells]
    for row in blank:
        top = max((abs(c.value) for r in rows for y, c in r.cells.items() if y in row.cells), default=0)
        twins = [r for r in blank if {y: c.value for y, c in r.cells.items()} == {y: c.value for y, c in row.cells.items()}]
        if len(twins) == 2 and max(abs(c.value) for c in row.cells.values()) >= top:
            twins[0].label, twins[1].label = "Total assets", "Total liabilities and equity"
    for row in rows:
        if not row.key and re.fullmatch(r"(net)?(operating)?revenues?|(net)?sales", squash(row.section)):
            row.label = "Total " + row.section
            break


def _read_rows(page: Page, years, french: bool) -> list[Row]:
    columns = sorted(years, key=lambda c: c[1])
    centres = [x for _, x in columns]
    gap = min(b - a for a, b in zip(centres, centres[1:], strict=False))
    rows, above, section = [], "", ""
    for line in page.lines:
        groups = _merge_figures(line, french)
        cells: dict[int, Cell] = {}
        label_end, heading = None, False
        for index in range(len(groups) - 1, -1, -1):
            text = " ".join(w.text for w in groups[index]) if french else "".join(w.text for w in groups[index])
            if text in {"$", "€"}:
                continue
            value = parse(text, french)
            middle = (groups[index][0].x0 + groups[index][-1].x1) / 2
            near = min(range(len(centres)), key=lambda k: abs(centres[k] - middle))
            if value is None or abs(centres[near] - middle) > 0.62 * gap or columns[near][0] in cells:
                label_end = index
                break
            if text.endswith(",") or value == columns[near][0]:
                heading = True                                       # '31,' or '2018': a heading, not a figure
                continue
            cells[columns[near][0]] = Cell(value, groups[index], columns[near][0])
        else:
            label_end = -1
        kept = [g for g in groups[: label_end + 1] if "".join(w.text for w in g) not in {"$", "€"}]
        label = " ".join(w.text for g in kept for w in g).strip()
        dashes = all(c.text in DASHES for c in cells.values())
        if heading or (not label and not cells):
            continue
        if not cells or (dashes and not label):
            if label:
                section, above = (label if len(label) < 90 else section), label
            continue
        rows.append(Row(page.number, label, cells, above, section))
        above = ""
    return rows
