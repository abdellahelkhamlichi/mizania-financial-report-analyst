"""The 50 computed questions of FinanceBench: formulas run on checked figures, compared with the published answers and with GPT-4."""

from __future__ import annotations

import json
import re

import pandas as pd

from mizania.ask.plan import compute
from mizania.ask.planner import recognise
from mizania.config import EVIDENCE, ROOT
from mizania.source import fetch
from mizania.study.pipeline import GROUPS, readings

SCALES = {"millions": 1e6, "billions": 1e9, "units": 1.0}
PUBLISHED = {
    "gpt-4-1106-preview_closedBook": "GPT-4 Turbo, no document",
    "gpt-4-1106-preview_sharedStore": "GPT-4 Turbo, search in all reports",
    "gpt-4-1106-preview_singleStore": "GPT-4 Turbo, search in the right report",
    "gpt-4-1106-preview_inContext_reverse": "GPT-4 Turbo, whole report given",
    "gpt-4-1106-preview_oracle": "GPT-4 Turbo, right pages given", "claude-2_inContext_reverse": "Claude 2, whole report given",
    "llama2_singleStore": "Llama 2, search in the right report"}


def number(text: str) -> float | None:
    """'$1,577.00', '-0.02', '1.9%', '$8.70 billion' -> a number, as printed."""
    match = re.search(r"-?\(?\$?\s?-?\d[\d,]*\.?\d*", text)
    if not match:
        return None
    raw = match.group(0)
    value = float(re.sub(r"[^\d.]", "", raw).rstrip("."))
    return -value if "-" in raw or raw.startswith("(") else value


def agrees(value: float, gold: float, decimals: int) -> bool:
    """Within one unit of the last digit asked for; or equal once rounded like the published answer ('$8.70' for 8.738 billion)."""
    if abs(round(value, decimals) - gold) <= 1.01 * 10.0**-decimals:
        return True
    printed = len(f"{gold:.6f}".rstrip("0").partition(".")[2])
    return printed > 0 and round(value, printed) == gold


def facts_by_document() -> dict[str, dict]:
    """Checked figures of each report, by (field, year)."""
    out = {}
    for group in GROUPS[:2]:
        data = readings(group)
        out |= _verdicts(group, data)
    return out


def _verdicts(group: str, data: dict) -> dict[str, dict]:
    from mizania.check.decide import compare
    from mizania.source import reports

    companies: dict[str, list] = {}
    for r in sorted(reports(group), key=lambda r: r["year"]):
        companies.setdefault(r["company"], []).append(r["document"])
    out = {}
    for documents in companies.values():
        for d in documents:
            out[d] = data[d][1].judged()
        for a, b in zip(documents, documents[1:], strict=False):
            compare(out[a], out[b], max(data[a][1].grain, data[b][1].grain))
    return out


def run() -> pd.DataFrame:
    files = fetch("financebench_questions")
    plans = json.loads((ROOT / "data" / "financebench_plans.json").read_text())["plans"]
    facts = facts_by_document()
    rows = []
    for line in files["questions.jsonl"].read_text().splitlines():
        q = json.loads(line)
        if q["question_type"] != "metrics-generated":
            continue
        plan = plans[q["financebench_id"]]
        answer = compute(plan["formula"], facts[q["doc_name"]], plan["unit"])
        value = None if answer.value is None else round(answer.value / SCALES.get(plan.get("scale", "units"), 1.0), plan["decimals"])
        gold = number(q["answer"])
        right = value is not None and gold is not None and agrees(answer.value / SCALES.get(plan.get("scale", "units"), 1.0), gold,
                                                                       plan["decimals"])
        known = recognise(q["question"])                             # the planner without any model, on the same question
        alone = compute(known.formula, facts[q["doc_name"]], known.unit) if known else None
        by_rules = bool(alone and alone.value is not None and gold is not None
                        and agrees(alone.value / SCALES.get(plan.get("scale", "units"), 1.0), gold, plan["decimals"]))
        rows.append({"id": q["financebench_id"], "document": q["doc_name"], "question": q["question"], "formula": plan["formula"],
                     "unit": plan["unit"], "status": answer.status, "value": value, "published_answer": q["answer"], "right": right,
                     "right_by_known_ratios": by_rules, "note": answer.note,
                     "missing": "; ".join(answer.missing), "pages": ", ".join(str(p) for p in sorted({v.fact.page for v in answer.used}))})
    table = pd.DataFrame(rows)
    (EVIDENCE / "final").mkdir(parents=True, exist_ok=True)
    table.to_csv(EVIDENCE / "final" / "financebench_computed.csv", index=False)
    return table


def published() -> pd.DataFrame:
    """Labels given by people to the answers of other systems, on the same 50 questions (files of the FinanceBench repository)."""
    files = fetch("financebench_questions")
    kinds = {}
    for line in files["questions.jsonl"].read_text().splitlines():
        q = json.loads(line)
        kinds[q["financebench_id"]] = q["question_type"]
    rows = []
    for name, title in PUBLISHED.items():
        labels = [json.loads(line) for line in files[f"{name}.jsonl"].read_text().splitlines()]
        labels = [x["label"] for x in labels if kinds.get(x["financebench_id"]) == "metrics-generated"]
        rows.append({"system": title, "right": labels.count("Correct Answer"), "wrong": labels.count("Incorrect Answer"),
                     "refused": labels.count("Refusal"), "questions": len(labels)})
    return pd.DataFrame(rows)
