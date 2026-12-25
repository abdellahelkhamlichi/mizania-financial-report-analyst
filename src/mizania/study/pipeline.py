"""Rebuild the results of the reading study: every number printed in the README comes from the files written here."""

from __future__ import annotations

import json
import pickle

import pandas as pd

from mizania.check.decide import close
from mizania.config import EVIDENCE, RAW
from mizania.corpus import judged, read_group
from mizania.study import damage
from mizania.study.extraction import against_gold, latest, summary

GROUPS = ("design", "test", "fresh")


def readings(group: str, again: bool = False) -> dict:
    """Readings are kept on disk: opening the PDFs is the slow part."""
    path = RAW / f"readings_{group}.pkl"
    if path.exists() and not again:
        return pickle.loads(path.read_bytes())
    out = read_group(group)
    path.write_bytes(pickle.dumps(out))
    return out


def study(group: str, again: bool = False) -> dict:
    data = readings(group, again)
    facts, files = judged(group, data)
    folder = EVIDENCE / "final"
    folder.mkdir(parents=True, exist_ok=True)
    facts.to_parquet(folder / f"facts_{group}.parquet", index=False)
    files.to_csv(folder / f"reports_{group}.csv", index=False)
    main = latest(facts)
    found = (files[["balance", "income", "cash_flow"]].fillna("") != "").all(axis=1)
    planted = damage.run(group, data)
    planted.drop(columns=["witnesses"]).to_parquet(folder / f"planted_{group}.parquet", index=False)
    visible = planted[~planted.off_by_one]
    result = {
        "reports": len(files), "pages": int(files.pages.sum()), "companies": int(files.company.nunique()),
        "three_statements_found": float(found.mean()), "figures": len(facts), "figures_main_year": len(main),
        "accepted_share": float(main.accepted.mean()), "contradictions": contradictions(group, data),
        "planted": {"all": len(planted), "accepted_all": float(planted.accepted.mean()), "off_by_one_apart": len(visible),
                    "accepted_off_by_one_apart": float(visible.accepted.mean()),
                    "by_kind": visible.groupby("kind").accepted.agg(["mean", "sum", "count"]).round(4).to_dict("index")},
        "doubts": pd.Series([d for x in main[~main.accepted].doubts for d in (x.split(" | ") if x else ["no witness"])]).value_counts().to_dict()}
    scored = against_gold(facts, set(files.document))
    if len(scored):
        scored.to_csv(folder / f"gold_{group}.csv", index=False)
        result["gold"] = summary(scored)
    (folder / f"summary_{group}.json").write_text(json.dumps(result, indent=1, default=float))
    return result


def contradictions(group: str, data: dict) -> dict:
    """With the checks inside one report only: how often does the next report give another figure for the same year?"""
    facts, _ = judged(group, data, between_reports=False)
    pairs = facts[facts.accepted].merge(facts, on=["company", "field", "year"], suffixes=("", "_next"))
    pairs = pairs[pairs.report_year_next == pairs.report_year + 1]
    if pairs.empty:
        return {"pairs": 0, "different": 0}
    same = [close(a, b, max(data[x][1].grain, data[y][1].grain), 0.5)
            for a, b, x, y in zip(pairs.value, pairs.value_next, pairs.document, pairs.document_next, strict=True)]
    return {"pairs": len(pairs), "different": len(pairs) - sum(same)}
