"""What the API and the command line do: keep documents, answer questions, collect the decisions of the people who review."""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

from mizania.analyse import Reading, read
from mizania.analysis.note import build, rewrite
from mizania.analysis.profile import METRICS, altman, distress, ratios
from mizania.ask.plan import Answer, compute
from mizania.ask.planner import Plan, ask_model, recognise
from mizania.ask.search import Index, evoked, find, passage
from mizania.check.decide import Verdict, compare
from mizania.config import ROOT, fields
from mizania.documents.pages import Document
from mizania.llm.client import from_environment

MOST_PAGES, MOST_BYTES = 800, 60_000_000


class Refusal(ValueError):
    """Something the caller can fix: wrong file, unknown field, unknown document."""


@dataclass
class Report:
    id: str
    name: str
    language: str
    pages: list[str]
    reading: Reading
    verdicts: dict[tuple[str, int], Verdict]
    file: Document
    lock: threading.Lock = field(default_factory=threading.Lock)       # the PDF library is not made for several threads at once

    @property
    def years(self) -> list[int]:
        return sorted({y for _, y in self.verdicts})

    @property
    def statements(self) -> dict[str, tuple[int, ...]]:
        return {s: f.pages for s, f in self.reading.found.items()}


class Desk:
    """Documents in memory, decisions on disk. A decision never replaces the figure of the machine: both are kept, with who and when."""

    def __init__(self, folder: Path | str | None = None, keep: int = 20):
        self.folder = Path(folder or os.environ.get("MIZANIA_DATA", ROOT / "data" / "desk"))
        self.keep = keep
        self.reports: OrderedDict[str, Report] = OrderedDict()
        self.lock = threading.Lock()
        self.model = from_environment()

    # ---- documents
    def add(self, content: bytes, name: str = "", year: int | None = None, language: str | None = None) -> Report:
        if len(content) > MOST_BYTES:
            raise Refusal("the file is larger than 60 MB")
        if not content.startswith(b"%PDF"):
            raise Refusal("this is not a PDF")
        key = hashlib.sha256(content).hexdigest()[:16]
        with self.lock:
            if key in self.reports:
                self.reports.move_to_end(key)
                return self.reports[key]
        try:
            file = Document(content)
            if len(file) > MOST_PAGES:
                raise Refusal(f"more than {MOST_PAGES} pages")
            pages = [file.raw_text(n) for n in range(1, len(file) + 1)]
        except Refusal:
            raise
        except Exception as error:
            raise Refusal("this PDF cannot be opened") from error
        if sum(len(p) for p in pages) < 200:
            raise Refusal("this PDF has no text: it is a scan. Run an OCR program on it first")
        language = language or guess_language(pages)
        reading = read(file, year, french=language == "fr")
        report = Report(key, name or key, language, pages, reading, reading.judged(), file)
        self._recall(report)
        with self.lock:
            self.reports[key] = report
            while len(self.reports) > self.keep:
                self.reports.popitem(last=False)
        return report

    def get(self, key: str) -> Report:
        with self.lock:
            if key not in self.reports:
                raise Refusal("unknown document")
            return self.reports[key]

    def link(self, older: str, newer: str) -> int:
        """Tell the desk that two reports are of the same company, one year apart: each becomes a witness of the other."""
        a, b = self.get(older), self.get(newer)
        shared = [k for k in a.verdicts if k in b.verdicts]
        if not shared:
            raise Refusal("these two reports have no year in common")
        a.verdicts, b.verdicts = a.reading.judged(), b.reading.judged()
        compare(a.verdicts, b.verdicts, max(a.reading.grain, b.reading.grain))
        self._recall(a)
        self._recall(b)
        return len(shared)

    # ---- people
    def review(self, key: str, name: str, year: int, value: float, by: str) -> Verdict:
        """A person looked at the page and gives the right value, in units of currency. It may be the same one."""
        report = self.get(key)
        if (name, year) not in report.verdicts:
            raise Refusal("this figure was not read in this report")
        if not by.strip():
            raise Refusal("the name of the reviewer is needed")
        line = {"document": key, "field": name, "year": year, "read": report.verdicts[name, year].fact.value, "value": value, "by": by.strip(),
                "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        self.folder.mkdir(parents=True, exist_ok=True)
        with self.lock, open(self.folder / "reviews.jsonl", "a") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        _apply(report, line)
        return report.verdicts[name, year]

    def _recall(self, report: Report) -> None:
        path = self.folder / "reviews.jsonl"
        if path.exists():
            for line in map(json.loads, path.read_text().splitlines()):
                if line["document"] == report.id and (line["field"], line["year"]) in report.verdicts:
                    _apply(report, line)

    # ---- questions
    def ask(self, key: str, question: str = "", formula: str = "", unit: str = "ratio") -> dict:
        report = self.get(key)
        plan: Plan | None
        if formula:
            plan = Plan(formula, unit, "the user")
        else:
            plan = recognise(question, report.years[-1] if report.years else None)
            if plan is None and self.model is not None:
                plan = ask_model(self.model, question, report.years)
        answer = compute(plan.formula, report.verdicts, plan.unit) if plan else None
        if plan and answer.status == "refused":
            raise Refusal(answer.note)
        index = Index(report.pages)
        near = [] if formula else find(question, index, report.statements, 4) if index.pages else []
        return {"question": question, "planned_by": plan.by if plan else None, "answer": answer_dict(answer) if answer else None,
                "status": answer.status if answer else ("pages only" if near else "absent"),
                "pages": [{"page": h.page, "passage": passage(h.text, question)} for h in near]}

    # ---- analysis
    def analysis(self, key: str, language: str = "en") -> dict:
        report = self.get(key)
        facts = report.verdicts
        last = max((y for n, y in facts if n == "total_assets"), default=None)
        z, zone = altman(facts, last) if last else (None, "unknown")
        table = {n: {str(y): answer_dict(a) for y, a in by.items()} for n, by in ratios(facts).items()}
        return {"years": report.years, "ratios": {n: {"name": METRICS[n][0][language], "unit": METRICS[n][2], "by_year": v} for n, v in table.items()},
                "altman": {"year": last, "zone": zone, **answer_dict(z)} if z else None, "distress": distress(facts, last) if last else None,
                "note": self.note(key, language)}

    def note(self, key: str, language: str = "en", use_model: bool = False) -> dict | None:
        note = build(self.get(key).verdicts, language)
        if note is None:
            return None
        text, rewritten = rewrite(note, self.model) if use_model and self.model else (note.text(), False)
        return {"text": text, "rewritten_by_model": rewritten, "sentences": note.sentences, "values": note.values,
                "sources": {h: [fact_dict(v) for v in used] for h, used in note.sources.items()}}


def _apply(report: Report, line: dict) -> None:
    v = report.verdicts[line["field"], line["year"]]
    v.reviewed = line
    v.witnesses.append(f"checked on the page by {line['by']}")
    v.doubts.clear()
    if line["value"] != v.fact.value:
        from dataclasses import replace

        v.fact = replace(v.fact, value=float(line["value"]), reader="person")


def guess_language(pages: list[str]) -> str:
    text = " ".join(pages[:60]).lower()
    french, english = (len(re.findall(rf"\b(?:{w})\b", text)) for w in ("les|des|et|dans|exercice", "the|and|of|fiscal|year"))
    return "fr" if french > english else "en"


def fact_dict(v: Verdict) -> dict:
    f = v.fact
    return {"field": f.field, "name": fields()[f.field].names, "year": f.year, "value": f.value, "printed": f.printed, "page": f.page, "label": f.label,
            "box": f.box, "accepted": v.accepted, "witnesses": v.witnesses, "doubts": v.doubts, "restated": v.restated, "reviewed": v.reviewed,
            "reader": f.reader}


def answer_dict(a: Answer) -> dict:
    return {"status": a.status, "value": a.value, "unit": a.unit, "formula": a.formula, "used": [fact_dict(v) for v in a.used], "missing": a.missing,
            "note": a.note}


__all__ = ["Desk", "Refusal", "answer_dict", "evoked", "fact_dict"]
