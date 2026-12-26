"""Build the public page: one HTML file with its data inside, no server needed."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from mizania.analysis.note import build as build_note
from mizania.analysis.profile import altman, distress
from mizania.ask.plan import names
from mizania.check.decide import Verdict
from mizania.check.sums import decimals
from mizania.config import EVIDENCE, RAW, fields
from mizania.extract.facts import Fact
from mizania.study.pipeline import GROUPS, readings
from mizania.study.questions import SCALES

GAME = ("test", "COSTCO_2021_10K", "COSTCO_2022_10K", "Costco, fiscal year 2021")
LINES = ("revenue", "operating_income", "net_income", "operating_cash_flow", "capex", "total_assets", "equity_total")
FINAL = EVIDENCE / "final"


def _json(name: str) -> dict:
    return json.loads((FINAL / f"{name}.json").read_text())


def game() -> dict:
    """A real report as rows the page can add up again, with the same rules as the program."""
    group, document, after, title = GAME
    kept = FINAL / "game.json"
    if not (RAW / f"readings_{group}.pkl").exists():                 # the PDFs are not here: use the rows saved by the study
        return json.loads(kept.read_text())
    data = readings(group)
    reading, following = data[document][1], data[after][1]
    where = {(f.page, f.label): [] for f in reading.facts}
    for f in reading.facts:
        if f.field not in where[f.page, f.label]:
            where[f.page, f.label].append(f.field)
    statements = []
    for key in ("balance", "income", "cash_flow"):
        t = reading.tables[key]
        rows = [{"l": r.label, "s": r.section, "k": r.key, "d": decimals(r), "f": [n for n in where.get((r.page, r.label), []) if fields()[n].statement == key],
                 "v": [r.cells[y].value if y in r.cells else None for y in t.years], "t": [r.cells[y].text if y in r.cells else "" for y in t.years]}
                for r in t.rows if r.label or len(r.cells) == len(t.years)]          # not the page number
        statements.append({"key": key, "page": reading.found[key].pages[0], "years": t.years, "rows": rows})
    later = {f.field: f.value / reading.units["balance"] for f in following.facts if f.year == max(reading.tables["balance"].years)}
    out = {"title": title, "statements": statements, "next": later, "pages": data[document][0],
            "names": {n: f.names["en"] for n, f in fields().items()}, "cost": [n for n, f in fields().items() if f.outflow]}
    kept.write_text(json.dumps(out, ensure_ascii=False))
    return out


def questions() -> list[dict]:
    table = pd.read_csv(FINAL / "financebench_computed.csv").astype(object).where(lambda d: d.notna(), None)
    facts = pd.concat([pd.read_parquet(FINAL / f"facts_{g}.parquet") for g in GROUPS[:2]]).set_index(["document", "field", "year"])
    plans = json.loads(Path(EVIDENCE.parents[1] / "data" / "financebench_plans.json").read_text())["plans"]
    out = []
    for r in table.to_dict("records"):
        used = []
        for name, year in sorted(names(r["formula"]), key=lambda k: (k[1], k[0])):
            f = facts.loc[(r["document"], name, year)]
            used.append([fields()[name].names["en"], year, f.printed, int(f.page)])
        out.append({"d": r["document"], "q": r["question"], "f": r["formula"], "u": r["unit"], "v": r["value"], "g": r["published_answer"], "s": r["status"],
                    "scale": plans[r["id"]].get("scale"), "used": used})
    return out


def _verdicts(rows: pd.DataFrame) -> dict[tuple[str, int], Verdict]:
    out = {}
    for r in rows.itertuples():
        fact = Fact(r.field, int(r.year), float(r.value), r.printed, int(r.page), r.label, (0, 0, 0, 0))
        out[r.field, int(r.year)] = Verdict(fact, [w for w in r.witnesses.split(" | ") if w], [d for d in r.doubts.split(" | ") if d])
    return out


def companies() -> dict:
    """Eight years of figures for the companies of the study, each taken from the report of its own year."""
    kept = FINAL / "companies.json"
    if not (RAW / "readings_test.pkl").exists():
        return json.loads(kept.read_text())
    out = {}
    for group in GROUPS[:2]:
        facts = pd.read_parquet(FINAL / f"facts_{group}.parquet")
        for company, rows in facts.groupby("company"):
            last = rows.document[rows.report_year.idxmax()]
            checked = _verdicts(rows[rows.document == last])
            years, series = sorted(rows.report_year.unique()), {n: [] for n in LINES}
            risk, score = [], []
            for y in years:
                own = rows[rows.report_year == y]
                top = own.groupby("statement").year.max()
                main = own[own.year == own.statement.map(top)].set_index("field")
                for n in LINES:
                    series[n].append(round(float(main.value[n]) / 1e6, 1) if n in main.index and bool(main.accepted[n]) else None)
                v = _verdicts(own)
                at = int(top.get("balance", y))
                z, _ = altman(v, at)
                p = distress(v, at)
                score.append(None if z.value is None else round(z.value, 2))
                risk.append(None if not p or p["probability"] is None else round(p["probability"], 5))
            out[company] = {"years": [int(y) for y in years], "series": series, "z": score, "p": risk,
                            "note": {lang: build_note(checked, lang).text() for lang in ("en", "fr")}}
    kept.write_text(json.dumps(out, ensure_ascii=False))
    return out


def from_pdf_to_risk(firms: dict) -> str:
    """The only bankruptcy that followed a report of the study: PG&E, in January 2019, after its 2018 report."""
    ranked = sorted(((p, n, y) for n, c in firms.items() for y, p in zip(c["years"], c["p"], strict=True) if p is not None), reverse=True)
    place = next(k for k, r in enumerate(ranked) if r[1].startswith("PG&E") and r[2] == 2018)
    alarms = sum(z is not None and z < 1.10 for c in firms.values() for z in c["z"])
    others = " and ".join(f"{n} in {y} ({p:.0%})" for p, n, y in ranked[:place])
    return (f"From the PDF to the probability: of {len(ranked)} company years read here, one was followed by a bankruptcy, PG&E in January 2019. "
            f"Its 2018 report is ranked {place + 1} of {len(ranked)}, with {ranked[place][0]:.0%}"
            + (f", behind {others}, which recovered. " if place else ". ")
            + f"Altman's score raises {alarms} alarms on the same reports. One case proves nothing more than that the chain works.")


def forecast_text(f: dict) -> str:
    low, middle, high = f["gain_over_best_simple"]
    inside = f["interval_90"]
    return (f"Against the best free answer, the usual growth of the company pulled toward the average, the model reduces the mean error by {middle:.1%} "
            f"(between {low:.1%} and {high:.1%}) on {f['rows']['test']:,} company years. The range announced at 90% holds {inside['covered']:.0%} of the time.")


def morocco() -> list[dict]:
    table = pd.read_csv(FINAL / "facts_morocco.csv").fillna("")
    table = table[(table.year == 2024) & table.field.isin(LINES)]
    return [{"c": r.company, "f": fields()[r.field].names["fr"], "t": r.printed, "p": int(r.page), "ok": bool(r.accepted)} for r in table.itertuples()]


def data() -> dict:
    first = json.loads((EVIDENCE / "first_test" / "summary.json").read_text())
    second = json.loads((EVIDENCE / "second_test" / "summary.json").read_text())
    final = {g: _json(f"summary_{g}") for g in GROUPS}
    table = pd.read_csv(FINAL / "financebench_computed.csv")
    firms = companies()
    return {"score": int(table.right.sum()), "rules": int(table.right_by_known_ratios.sum()), "pge": from_pdf_to_risk(firms),
            "fctext": forecast_text(_json("forecast")), "game": game(), "first": first, "second": second, "final": final, "questions": questions(),
            "published": pd.read_csv(FINAL / "financebench_published.csv").to_dict("records"), "pages": _json("pages"), "tiny": _json("tiny_model"),
            "companies": firms, "morocco": morocco(),
            "distress": _json("distress"), "forecast": _json("forecast"), "scales": SCALES}


def build() -> str:
    template = (Path(__file__).parent / "template.html").read_text()
    blob = json.dumps(data(), ensure_ascii=False, separators=(",", ":"), default=float).replace("</", "<\\/")
    return template.replace("/*DATA*/null", blob)
