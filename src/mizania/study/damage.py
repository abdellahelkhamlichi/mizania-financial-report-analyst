"""Plant known mistakes in real reports and count how many would still be accepted."""

from __future__ import annotations

import copy
import os
import random
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from mizania.analyse import Reading
from mizania.check.decide import compare
from mizania.extract.facts import read_facts
from mizania.source import reports

KINDS = ("one wrong digit", "two digits swapped", "a digit lost", "the other year", "the row below", "sign lost", "unit of the page")
PER_KIND = 12


def damage(kind: str, table, row: int, year: int, rng: random.Random) -> bool:
    """Change one cell the way a bad scan or a careless reader would. False if this cell cannot be damaged this way."""
    cells = table.rows[row].cells
    cell = cells[year]
    value = cell.value
    decimals = max(0, len(str(value).rstrip("0").rstrip(".").partition(".")[2]))
    digits = f"{abs(value):.{decimals}f}"
    places = [i for i, c in enumerate(digits) if c.isdigit()]
    sign = -1 if value < 0 else 1
    if kind == "one wrong digit":
        i = rng.choice(places)
        new = digits[:i] + rng.choice([d for d in "0123456789" if d != digits[i]]) + digits[i + 1:]
    elif kind == "two digits swapped":
        pairs = [(a, b) for a, b in zip(places, places[1:], strict=False) if digits[a] != digits[b]]
        if not pairs:
            return False
        a, b = rng.choice(pairs)
        letters = list(digits)
        letters[a], letters[b] = letters[b], letters[a]
        new = "".join(letters)
    elif kind == "a digit lost":
        if len(places) < 3:
            return False
        i = rng.choice(places)
        new = digits[:i] + digits[i + 1:]
    elif kind == "the other year":
        others = [c.value for y, c in cells.items() if y != year and c.value != value]
        if not others:
            return False
        cells[year] = _with(cell, rng.choice(others))
        return True
    elif kind == "the row below":
        below = next((r.cells[year].value for r in table.rows[row + 1:row + 3] if year in r.cells and r.cells[year].value != value), None)
        if below is None:
            return False
        cells[year] = _with(cell, below)
        return True
    elif kind == "sign lost":
        if value >= 0:
            return False
        cells[year] = _with(cell, -value)
        return True
    else:
        raise ValueError(kind)
    changed = sign * float(new)
    if changed == value:
        return False
    cells[year] = _with(cell, changed)
    return True


def _with(cell, value):
    other = copy.copy(cell)
    other.value = value
    return other


def _hurt(reading: Reading, kind: str, name: str, year: int, rng) -> Reading | None:
    """A copy of a reading with one mistake planted in the row of a given field."""
    fact = next(f for f in reading.facts if (f.field, f.year) == (name, year))
    tables, units = copy.deepcopy(reading.tables), dict(reading.units)
    statement = next(s for s, t in tables.items() if any(r.page == fact.page and r.label == fact.label for r in t.rows) and _of(name) == s)
    if kind == "unit of the page":
        units[statement] *= 1000
    else:
        rows = tables[statement].rows
        index = next(i for i, r in enumerate(rows) if r.page == fact.page and r.label == fact.label and year in r.cells
                     and r.cells[year].text == fact.printed)
        if not damage(kind, tables[statement], index, year, rng):
            return None
    facts = [f for s, t in tables.items() for f in read_facts(s, t, units[s])]
    return Reading(reading.found, tables, units, facts, reading.pages, reading.notes)


def _of(name: str) -> str:
    from mizania.config import fields

    return fields()[name].statement


def _company(job) -> list[dict]:
    company, items = job
    rng = random.Random(company)
    out = []
    for i, (document, reading) in enumerate(items):
        year = max(f.year for f in reading.facts)
        clean = {k: v for k, v in reading.judged().items() if k[1] == year and v.fact.value != 0}
        names = sorted(k[0] for k in clean)
        for kind in KINDS:
            for name in rng.sample(names, min(PER_KIND if kind != "unit of the page" else 2, len(names))):
                hurt = _hurt(reading, kind, name, year, rng)
                if hurt is None:
                    continue
                now = next((f.value for f in hurt.facts if (f.field, f.year) == (name, year)), None)
                if now is None or now == clean[name, year].fact.value:
                    continue                                          # the sign of a cost is not kept: nothing was damaged
                alone = hurt.judged()
                first = alone[name, year].accepted
                if i:
                    compare(items[i - 1][1].judged(), alone, max(items[i - 1][1].grain, reading.grain))
                if i + 1 < len(items):
                    compare(alone, items[i + 1][1].judged(), max(items[i + 1][1].grain, reading.grain))
                out.append({"company": company, "document": document, "kind": kind, "field": name, "true": clean[name, year].fact.value,
                            "wrong": now, "accepted_alone": first, "accepted": alone[name, year].accepted,
                            "size": abs(now / clean[name, year].fact.value - 1),
                            "off_by_one": abs(now - clean[name, year].fact.value) < 1.01 * reading.grain,
                            "witnesses": " | ".join(alone[name, year].witnesses)})
    return out


def run(group: str, readings: dict) -> pd.DataFrame:
    companies: dict[str, list] = {}
    for r in sorted(reports(group), key=lambda r: r["year"]):
        reading = readings[r["document"]][1]
        if not isinstance(reading, Exception) and reading.facts:
            companies.setdefault(r["company"], []).append((r["document"], reading))
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        return pd.DataFrame([row for rows in pool.map(_company, companies.items()) for row in rows])
