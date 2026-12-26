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
    r"^flux|^resultat|^ebitda|^soustotal|^marge|^variation.*tresorerie|^capitauxpropres|^actifs?|^passifs?|^tresorerie.*(cloture|fin)|^increase|^decrease|^change")
SUBTOTAL = re.compile(r"activities$|investing$|financing$|activites?.*$|^(total)?flux")
SUM_EXPECTED = re.compile(r"^total|activities$|investing$|financing$|activites?.*$")
EQUITY = re.compile(r"^total(?!.*liabilities).*(equity|deficit|investment)$|^(total)?capitauxpropres(?!.*passif)")
DETAIL = re.compile(r"^\s*[-–•]\s*\w|^(?:dont|of which|o/w)\b", re.I)
MOST = 45


def add_up(table: Table, year: int, signs_are_free: bool = False) -> dict[int, str]:
    """Rows confirmed by an addition: row index -> label of the total that confirms it (a total confirms itself).

    An addition may only start where a block starts: at the first line, under a heading, or around an earlier total. Trying every
    possible start would find sums by luck, and luck is not a witness. For the same reason the printed signs are respected, except in
    an income statement, where costs are often printed without a sign (`signs_are_free`).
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
            first = _first_allowed(table, row, open_items, totals)
            starts = [len(open_items) - k for k in range(first, len(open_items)) if _starts_block(table, open_items, k, totals)]
            single = bool(open_items) and SUBTOTAL.search(row.key) is not None and not signs_are_free
            values = [-abs(v) if table.rows[k].key.startswith(("less", "moins")) else v for v, k in open_items]
            used = _match(value, values, sorted(starts), decimals(row), signs_are_free, single)
        if used:
            for _, k in open_items[-used:]:
                if k in totals or not SUM_EXPECTED.search(table.rows[k].key):         # a total that matches no sum stays unconfirmed
                    confirmed.setdefault(k, row.label or "total")
            confirmed[index] = row.label or "total"
            totals.add(index)
            open_items = open_items[:-used]
        open_items.append((value, index))
    return confirmed


def _first_allowed(table: Table, row: Row, items, totals: set[int]) -> int:
    """'Net cash from financing' never contains the operating cash flow, and 'total equity' never contains the liabilities."""
    if SUBTOTAL.search(row.key):
        return max((k + 1 for k, (_, i) in enumerate(items) if i in totals), default=0)
    if EQUITY.search(row.key):
        return max((k + 1 for k, (_, i) in enumerate(items) if "liabilities" in table.rows[i].key or "passif" in table.rows[i].key), default=0)
    return 0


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


def _match(total: float, items: list[float], counts: list[int], digits: int, signs_are_free: bool, single: bool) -> int:
    """How many of the last open lines give this total: a plain sum; where signs are free, the first minus the others, or up to 4 signs."""
    unit = 10.0**-digits
    for count in counts:
        tail = items[-count:]
        slack = unit * min(1 + count / 12, 2.5) + 1e-6
        if count > MOST or abs(total) <= 5 * slack or not any(tail):
            continue
        if count == 1:                                               # one line in the block, then its total: they must be identical
            if single and abs(tail[0] - total) < 1e-6:
                return 1
            continue
        if abs(sum(tail) - total) <= slack or (signs_are_free and abs(2 * tail[0] - sum(tail) - total) <= slack):
            return count
        if signs_are_free and count <= 4 and abs(total) > 50 * unit:
            for signs in product((1, -1), repeat=count - 1):
                signed = [tail[0], *(s * v for s, v in zip(signs, tail[1:], strict=True))]
                cancels = any(a and a == -b for i, a in enumerate(signed) for b in signed[i + 1:])        # x - x proves nothing about x
                if not cancels and abs(sum(signed) - total) <= slack:
                    return count
    return 0
