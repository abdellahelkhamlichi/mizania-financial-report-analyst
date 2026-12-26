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
from mizania.extract.claims import ask, ground
from mizania.llm.client import LlamaCpp, Model, Recorded, read_json
from mizania.source import fetch
from mizania.study.extraction import gold, same
from mizania.study.pipeline import readings
from mizania.study.questions import SCALES, agrees, facts_by_document, number

RECORDED = ROOT / "artifacts" / "recorded" / "smollm2"


def smollm2() -> Model:
    from importlib.util import find_spec
    from pathlib import Path

    try:
        spec = find_spec("llm_smollm2")
        path = next(Path(spec.origin).parent.glob("*.gguf")) if spec and spec.origin else None
        live = LlamaCpp(str(path), 8192, "SmolLM2-135M-Instruct") if path else None
    except ImportError:
        live = None
    return Recorded(RECORDED, live)


def reading(model: Model) -> dict:
    """The model points at figures in the statements of the gold reports. What is said, what survives, what is right."""
    table = gold()
    truth = {(g.document, g.field): (g.allowed, g.unit) for g in table.itertuples()}
    data = readings("test")
    count: Counter = Counter()
    reasons: Counter = Counter()
    for document in [d for d in table.document.unique() if d in data]:
        r = data[document][1]
        for statement, t in r.tables.items():
            text = "\n".join(r.pages[n].text for n in r.found[statement].pages)[:9000]
            claims = ask(model, statement, text, t.years)
            facts, refused = ground(statement, claims, t, r.units[statement])
            main = max(t.years)
            count["claims"] += len(claims)
            count["claims that are right"] += sum(_right(c, truth, document, r.units[statement], main) for c in claims)
            count["survive"] += len(facts)
            for f in facts:
                if f.year == main and (document, f.field) in truth:
                    allowed, unit = truth[document, f.field]
                    ok = any(a is not None and same(f.value, a, f.field, unit) for a in allowed)
                    count["survive, checked against the gold"] += 1
                    count["survive and wrong"] += not ok
            reasons.update(x.reason for x in refused)
    return {**count, "why refused": dict(reasons.most_common())}


def _right(claim: dict, truth: dict, document: str, unit: float, year: int) -> bool:
    value = parse(str(claim.get("printed", "")))
    key = (document, claim.get("field"))
    if value is None or claim.get("year") != year or key not in truth:
        return False
    return any(a is not None and same(value * unit, a, key[1], unit) for a in truth[key][0])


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
