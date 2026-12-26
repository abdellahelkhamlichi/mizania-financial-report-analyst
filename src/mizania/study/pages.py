"""Two smaller studies: does the search find the right page, and does the program stay silent when the report has no answer?"""

from __future__ import annotations

import csv
import json
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from mizania.ask.plan import compute
from mizania.ask.planner import recognise
from mizania.ask.search import Index, find
from mizania.config import EVIDENCE, ROOT, settings
from mizania.documents.locate import statements
from mizania.documents.pages import Document
from mizania.source import _get, fetch, pdf_path
from mizania.study.questions import facts_by_document

DEPTHS = (1, 3, 5, 10)


def _open(document: str):
    file = Document(pdf_path(document))
    return document, [file.raw_text(n) for n in range(1, len(file) + 1)], {s: f.pages for s, f in statements(file).items()}


def search() -> dict:
    """The 150 questions of FinanceBench come with the pages where people found the answer."""
    source = settings()["sources"]["financebench"]
    with open(ROOT / "data" / "question_reports.csv") as f:
        for r in csv.DictReader(f):
            _get(f"{source['base_url']}/{source['commit']}/{r['path']}", pdf_path(r["document"]), r["sha256"])
    questions = [json.loads(line) for line in fetch("financebench_questions")["questions.jsonl"].read_text().splitlines()]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        files = {d: (Index(pages), found) for d, pages, found in pool.map(_open, sorted({q["doc_name"] for q in questions}))}
    hits: dict = defaultdict(list)
    for q in questions:
        index, found = files[q["doc_name"]]
        right = {e["evidence_page_num"] + 1 for e in q["evidence"]}
        for name, pages in (("text search alone", [h.page for h in index.search(q["question"], 10)]),
                            ("text search and statements", [h.page for h in find(q["question"], index, found, 10)])):
            for k in DEPTHS:
                hits[name, "all", k].append(bool(right & set(pages[:k])))
                hits[name, q["question_type"], k].append(bool(right & set(pages[:k])))
    out: dict = {"questions": len(questions), "reports": len(files)}
    for (name, kind, k), v in hits.items():
        out.setdefault(name, {}).setdefault(kind, {})[str(k)] = round(sum(v) / len(v), 3)
    return out


def silence() -> dict:
    """20 questions without an answer in the report. The only right behaviour is to say so."""
    facts = facts_by_document()
    rows = []
    with open(ROOT / "data" / "unanswerable.csv") as f:
        for r in csv.DictReader(f):
            plan = recognise(r["question"])
            answer = compute(plan.formula, facts[r["document"]], plan.unit) if plan else None
            rows.append({**r, "formula": plan.formula if plan else None, "status": answer.status if answer else "not a question for the statements",
                         "value": answer.value if answer else None})
    return {"questions": len(rows), "silent": sum(r["value"] is None for r in rows), "rows": rows}


def study() -> dict:
    out = {"search": search(), "silence": silence()}
    (EVIDENCE / "final").mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "final" / "pages.json").write_text(json.dumps(out, indent=1))
    return out
