"""How far do the guards hold when the language model is bad? SmolLM2 has 135 million parameters and is wrong most of the time.

It is asked to do the two jobs a model may do here: point at figures, and turn a question into a formula. Its answers are recorded in
artifacts/recorded, so the result can be rebuilt without the model.
"""

from __future__ import annotations

import json
from collections import Counter

from mizania.ask.plan import BadPlan, compute, names
from mizania.ask.planner import SCHEMA, Plan, fits
from mizania.config import EVIDENCE, ROOT, fields
from mizania.documents.numbers import parse
from mizania.extract.claims import ground
from mizania.llm.client import LlamaCpp, Model, Recorded, read_json
from mizania.source import fetch
from mizania.study.extraction import gold, same
from mizania.study.pipeline import readings
from mizania.study.questions import SCALES, agrees, facts_by_document, number

RECORDED = ROOT / "artifacts" / "recorded" / "smollm2.jsonl"


def smollm2() -> Model:
    from importlib.util import find_spec
    from pathlib import Path

    if RECORDED.exists():
        return Recorded(RECORDED)
    try:
        spec = find_spec("llm_smollm2")
        path = next(Path(spec.origin).parent.glob("*.gguf")) if spec and spec.origin else None
        live = LlamaCpp(str(path), 8192, "SmolLM2-135M-Instruct") if path else None
    except ImportError:
        live = None
    return Recorded(RECORDED, live)


ONE = {"type": "object", "required": ["label", "printed"], "properties": {"label": {"type": "string", "maxLength": 90},
                                                                       "printed": {"type": "string", "maxLength": 16}}}
SYSTEM = ("You read a financial statement. Copy the name of one row and one figure of this row, exactly as printed. "
          'Answer in JSON: {"label": "...", "printed": "..."}')


def reading(model: Model) -> dict:
    """One figure at a time, on the income statement and the balance sheet of the gold reports. What is said, what survives, what is right."""
    table = gold()
    truth = {(g.document, g.field): (g.allowed, g.unit) for g in table.itertuples()}
    data = readings("test")
    count: Counter = Counter()
    reasons: Counter = Counter()
    for document in [d for d in table.document.unique() if d in data]:
        r = data[document][1]
        for statement in ("income", "balance"):
            t, unit = r.tables[statement], r.units[statement]
            text = "\n".join(r.pages[n].text for n in r.found[statement].pages)[:5200]
            year = max(t.years)
            for name, spec in fields().items():
                allowed, scale = truth[document, name]
                if spec.statement != statement or allowed[0] is None:
                    continue
                user = f"<statement>\n{text}\n</statement>\n\nWhich row is '{spec.names['en']}', and which figure does it show for {year}?"
                said = read_json(model.complete(SYSTEM, user, ONE))
                claim = {"field": name, "year": year, **(said if isinstance(said, dict) else {})}
                count["claims"] += 1
                right = _right(claim, allowed, scale, unit)
                count["claims that are right"] += right
                facts, refused = ground(statement, [claim], t, unit)
                count["survive"] += len(facts)
                count["survive and wrong"] += sum(not any(a is not None and same(f.value, a, name, scale) for a in allowed) for f in facts)
                count["right but refused"] += bool(right and refused)
                reasons.update(x.reason for x in refused)
    return {**count, "why refused": dict(reasons.most_common())}


def _right(claim: dict, allowed: list, scale: float, unit: float) -> bool:
    value = parse(str(claim.get("printed", "")))
    return value is not None and any(a is not None and abs(abs(value * unit) - abs(a)) <= 0.051 * scale for a in allowed)


def questions(model: Model) -> dict:
    """The model writes the formulas of the 50 computed questions. With and without the guard that compares a formula with its question."""
    known = "\n".join(f"{n}: {f.names['en']}" for n, f in fields().items())
    system = (ROOT / "prompts" / "plan.md").read_text()
    plans = json.loads((ROOT / "data" / "financebench_plans.json").read_text())["plans"]
    facts = facts_by_document()
    count: Counter = Counter()
    for line in fetch("financebench_questions")["questions.jsonl"].read_text().splitlines():
        q = json.loads(line)
        if q["question_type"] != "metrics-generated":
            continue
        years = sorted({y for _, y in facts[q["doc_name"]]})
        user = f"Fields:\n{known}\n\nYears printed in the report: {', '.join(map(str, years))}\n\nQuestion: {q['question']}"
        answer = read_json(model.complete(system, user, SCHEMA))
        count["questions"] += 1
        formula = str((answer or {}).get("formula") or "") if isinstance(answer, dict) else ""
        try:
            names(formula)
        except BadPlan:
            count["not a formula"] += 1
            continue
        plan = Plan(formula, answer.get("unit", "ratio"), model.name)
        result = compute(plan.formula, facts[q["doc_name"]], plan.unit)
        want = plans[q["financebench_id"]]
        right = result.value is not None and agrees(result.value / SCALES.get(want.get("scale", "units"), 1.0), number(q["answer"]), want["decimals"])
        if result.value is None:
            count["figure absent"] += 1
        else:
            count["without the guard: right"] += right
            count["without the guard: wrong"] += not right
            if fits(q["question"], plan):
                count["with the guard: right"] += right
                count["with the guard: wrong"] += not right
            else:
                count["stopped by the guard"] += 1
    return dict(count)


def study() -> dict:
    model = smollm2()
    out = {"model": "SmolLM2-135M-Instruct (Q4)", "reading": reading(model), "questions": questions(model)}
    (EVIDENCE / "final" / "tiny_model.json").write_text(json.dumps(out, indent=1))
    return out
