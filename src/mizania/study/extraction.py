"""Score the reader on the gold sample and on all the reports of a group."""

from __future__ import annotations

import csv

import numpy as np
import pandas as pd

from mizania.config import ROOT, fields

ABSOLUTE = {n for n, f in fields().items() if f.outflow}


def gold() -> pd.DataFrame:
    rows = []
    with open(ROOT / "data" / "gold.csv") as f:
        for r in csv.DictReader(f):
            unit = float(r["unit"])
            allowed = [r["value"] or "none", *filter(None, r["also_accepted"].split(";"))]
            rows.append({"document": r["document"], "field": r["field"], "exists": bool(r["value"]),
                         "allowed": [None if a == "none" else float(a) * unit for a in allowed], "unit": unit})
    return pd.DataFrame(rows)


def latest(facts: pd.DataFrame) -> pd.DataFrame:
    """The main fiscal year of each statement: its most recent column."""
    top = facts.groupby(["document", "statement"])["year"].transform("max")
    return facts[facts.year == top]


def against_gold(facts: pd.DataFrame, documents: set[str]) -> pd.DataFrame:
    """One row per field of each gold report, with what happened to it."""
    found = latest(facts).set_index(["document", "field"])
    out = []
    for g in gold().itertuples():
        if g.document not in documents:
            continue
        key = (g.document, g.field)
        if key not in found.index:
            outcome = "missed" if None not in g.allowed else "rightly absent"
            out.append({"document": g.document, "field": g.field, "outcome": outcome})
            continue
        f = found.loc[key]
        right = any(a is not None and same(f.value, a, g.field, g.unit) for a in g.allowed)
        outcome = ("right and accepted" if right else "SILENT ERROR") if f.accepted else ("right, to review" if right else "wrong, to review")
        out.append({"document": g.document, "field": g.field, "outcome": outcome, "value": f.value, "gold": g.allowed[0], "label": f.label,
                    "page": f.page, "witnesses": f.witnesses, "doubts": f.doubts})
    return pd.DataFrame(out)


def same(a: float, b: float, name: str, unit: float) -> bool:
    if name in ABSOLUTE:
        a, b = abs(a), abs(b)
    return abs(a - b) <= 0.051 * unit


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% interval of a share; honest even when no error was seen."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    middle, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, middle - half), min(1.0, middle + half)


def summary(scored: pd.DataFrame) -> dict:
    n = scored.outcome.value_counts().to_dict()
    accepted = n.get("right and accepted", 0) + n.get("SILENT ERROR", 0)
    low, high = wilson(n.get("SILENT ERROR", 0), accepted)
    exists = accepted - n.get("SILENT ERROR", 0) + n.get("right, to review", 0) + n.get("missed", 0)
    wrong_but_exists = scored[(scored.outcome.isin(["SILENT ERROR", "wrong, to review"])) & scored.gold.notna()] if "gold" in scored else scored[:0]
    exists += len(wrong_but_exists)
    return {"outcomes": n, "accepted": accepted, "silent_error_rate": n.get("SILENT ERROR", 0) / max(accepted, 1),
            "silent_error_interval": [round(low, 4), round(high, 4)], "gold_figures": int(exists),
            "right_and_accepted_rate": n.get("right and accepted", 0) / max(exists, 1)}
