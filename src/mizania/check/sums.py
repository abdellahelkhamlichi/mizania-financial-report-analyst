"""Do the lines of a statement add up to the totals printed below them?

This is the strongest witness there is: a wrong digit, a wrong column or an invented line breaks the addition.
"""

from __future__ import annotations

import re
from itertools import product

from mizania.documents.table import Row, Table

TOTAL = re.compile(
    r"^(sub)?total|^net(cash|income|earnings|loss|increase|decrease|change|propert|interest|revenue|sales)|^gross|^operating(income|profit|loss|earnings)|"
    r"before.*tax|^(income|earnings|loss|lossincome|incomeloss)from|^consolidatednet|cash.*endof|cash.*attheend|cash.*end$|^cash(provided|used)|"
    r"^flux|^resultat|^soustotal|^marge|^variation.*tresorerie|^capitauxpropres|^actifs?|^passifs?|^tresorerie.*(cloture|fin)|^increase|^decrease|^change")
DETAIL = re.compile(r"^\s*[-–•]\s*\w|^(?:dont|of which|o/w)\b", re.I)
MOST = 45


def add_up(table: Table, year: int) -> dict[int, str]:
    """Rows confirmed by an addition: row index -> label of the total that confirms it (a total confirms itself).

    An addition may only start where a block starts: at the first line, under a heading, or around an earlier total. Trying every
    possible start would find sums by luck, and luck is not a witness.
    """
    confirmed: dict[int, str] = {}
    totals: set[int] = set()
    open_items: list[tuple[float, int]] = []
    for index, row in enumerate(table.rows):
        cell = row.cells.get(year)
        if cell is None:
            continue
        value = cell.value
        if not DETAIL.match(row.label):
            open_items = _fold_details(table, open_items, confirmed, decimals(row))
        used = 0
        if not row.key or TOTAL.search(row.key):
            starts = [len(open_items) - k for k in range(len(open_items)) if _starts_block(table, open_items, k, totals)]
            used = _match(value, [v for v, _ in open_items], sorted(starts), decimals(row))
        if used:
            for _, k in open_items[-used:]:
                confirmed.setdefault(k, row.label or "total")
            confirmed[index] = row.label or "total"
            totals.add(index)
            open_items = open_items[:-used]
        open_items.append((value, index))
    return confirmed


def _starts_block(table: Table, items, k: int, totals: set[int]) -> bool:
    if k == 0:
        return True
    here, before = items[k][1], items[k - 1][1]
    return here in totals or before in totals or table.rows[here].section != table.rows[before].section


def _fold_details(table: Table, items, confirmed, digits: int):
    """'Other assets / - loans / - shares': the lines with a dash explain the line above, they are not counted twice."""
    k = len(items)
    while k and DETAIL.match(table.rows[items[k - 1][1]].label):
        k -= 1
    details = items[k:]
    if not details or not k:
        return items
    parent, index = items[k - 1]
    if abs(sum(v for v, _ in details) - parent) <= 2.01 * 10.0**-digits:
        for _, j in [*details, items[k - 1]]:
            confirmed.setdefault(j, table.rows[index].label)
        return items[:k]
    return items


def decimals(row: Row) -> int:
    texts = [c.text for c in row.cells.values()]
    return max((len(m.group(1)) for t in texts if (m := re.search(r"[.,](\d{1,2})\)?$", t))), default=0)


def _match(total: float, items: list[float], counts: list[int], digits: int) -> int:
    """How many of the last open lines give this total: plain sum, first minus the others, or a few free signs."""
    unit = 10.0**-digits
    for count in counts:
        tail = items[-count:]
        slack = unit * min(1 + count / 8, 3) + 1e-6
        if count > MOST or abs(total) <= 5 * slack or not any(tail):
            continue
        if count == 1:
            if abs(tail[0] - total) < 1e-6:
                return 1
            continue
        if abs(sum(tail) - total) <= slack or abs(2 * tail[0] - sum(tail) - total) <= slack:           # the second: revenue minus its costs
            return count
        if count <= 4 and abs(total) > 50 * unit:
            for signs in product((1, -1), repeat=count - 1):
                if abs(tail[0] + sum(s * v for s, v in zip(signs, tail[1:], strict=True)) - total) <= slack:
                    return count
    return 0
