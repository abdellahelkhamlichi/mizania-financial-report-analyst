"""Read many reports, judge every figure, and keep the result as one table."""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from mizania.analyse import read
from mizania.check.decide import compare
from mizania.config import fields
from mizania.documents.pages import Document
from mizania.source import pdf_path, reports


def _one(job: tuple[str, int]):
    document, year = job
    try:
        file = Document(pdf_path(document))
        return document, len(file), read(file, year)
    except Exception as error:                                       # a broken file must not stop the others
        return document, 0, error


def read_group(group: str) -> dict[str, tuple[int, object]]:
    jobs = [(r["document"], r["year"]) for r in reports(group)]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        return {document: (length, reading) for document, length, reading in pool.map(_one, jobs)}


def judged(group: str, readings: dict, between_reports: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per figure, and one row per report."""
    per_company: dict[str, list[dict]] = {}
    for r in reports(group):
        per_company.setdefault(r["company"], []).append(r)
    facts, files = [], []
    for company, items in per_company.items():
        items = sorted(items, key=lambda r: r["year"])
        good = [r for r in items if not isinstance(readings[r["document"]][1], Exception)]
        verdicts = {r["document"]: readings[r["document"]][1].judged() for r in good}
        if between_reports:
            for a, b in zip(good, good[1:], strict=False):
                unit = max((u for r in (a, b) for u in readings[r["document"]][1].units.values()), default=1.0)
                compare(verdicts[a["document"]], verdicts[b["document"]], unit)
        for r in items:
            length, reading = readings[r["document"]]
            if isinstance(reading, Exception):
                files.append({"document": r["document"], "company": company, "year": r["year"], "pages": length, "notes": repr(reading)})
                continue
            files.append({
                "document": r["document"], "company": company, "year": r["year"], "pages": length, "notes": " | ".join(reading.notes),
                **{s: ",".join(map(str, reading.found[s].pages)) if s in reading.found else "" for s in ("balance", "income", "cash_flow")},
                **{f"unit_{s}": reading.units.get(s) for s in ("balance", "income", "cash_flow")}})
            for (name, year), v in verdicts[r["document"]].items():
                f = v.fact
                facts.append({
                    "company": company, "document": r["document"], "report_year": r["year"], "statement": fields()[name].statement,
                    "field": name, "year": year, "value": f.value, "printed": f.printed, "page": f.page, "label": f.label,
                    "box": json.dumps([round(x, 1) for x in f.box]), "accepted": v.accepted, "witnesses": " | ".join(v.witnesses),
                    "doubts": " | ".join(v.doubts), "restated": v.restated})
    return pd.DataFrame(facts), pd.DataFrame(files)
