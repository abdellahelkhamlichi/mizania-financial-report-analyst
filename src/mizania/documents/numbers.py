"""Figures as they are printed: 1,577 / (1,577) / 12 589,2 / 1.234,5 / — and their scale."""

from __future__ import annotations

import re

from mizania.documents.pages import squash

DASHES = {"-", "–", "—", "−", "--", "-0-"}
PLAIN = re.compile(r"^[(\-−–]?\$?[(\-−–]?\d[\d.,\u00a0\u202f ]*\)?%?$|^[(\-−–]?\$?[.,]\d+\)?%?$")


def parse(text: str, french: bool = False) -> float | None:
    """Value of a printed figure, or None if it is not one. A dash means zero."""
    t = text.strip().replace("$", "").replace("€", "").replace("£", "").strip()
    if t in DASHES:
        return 0.0
    if not t or not PLAIN.match(t) or t.endswith("%"):
        return None
    negative = t[0] in "(-−–"
    t = t.strip("()-−– ").replace("\u00a0", " ").replace("\u202f", " ")
    if french:
        t = t.replace(" ", "")
        if t.count(",") == 1 and not re.fullmatch(r"\d{1,3},\d{3}", t):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
            if t.count(".") > 1 or re.fullmatch(r"\d{1,3}\.\d{3}", t):
                t = t.replace(".", "")
    else:
        if " " in t:
            return None
        t = t.replace(",", "")
    try:
        value = float(t)
    except ValueError:
        return None
    return -value if negative else value


SCALES = (
    (1e9, r"inbillions|enmilliards"),
    (1e6, r"inmillions|\(millions|millionsof|dollarsinmillions|enmillions|millionsde|mdh|mmad|enmmad|\(mmad"),
    (1e3, r"inthousands|\(thousands|us000s|in000s|enmilliers|kmad|kdh|enk"),
)


def scale(text: str) -> float | None:
    """Unit written near the title: 1e6 for millions. None if the page does not say."""
    head = squash(text)
    best = None
    for value, pattern in SCALES:
        found = re.search(pattern.replace(r"\(", ""), head)
        if found and (best is None or found.start() < best[0]):
            best = (found.start(), value)
    if best is None and re.search(r"\(millions|\(thousands", text.lower()):
        return 1e6 if "(millions" in text.lower() else 1e3
    return best[1] if best else None
