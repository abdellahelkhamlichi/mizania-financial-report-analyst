"""Three Moroccan annual reports, in French. They were seen while the French rules were written: a demonstration, not a test."""

from __future__ import annotations

import json

import pandas as pd

from mizania.analyse import read
from mizania.analysis.profile import altman
from mizania.config import EVIDENCE
from mizania.documents.blocks import BlockDocument
from mizania.source import fetch

NAMES = {"COSUMAR": "Cosumar", "MAROC_TELECOM": "Maroc Telecom", "OCP": "OCP"}


def verdicts() -> dict[str, tuple[BlockDocument, dict]]:
    files = fetch("morocco")
    out = {}
    for key, name in NAMES.items():
        document = BlockDocument(files[f"{key}.json"])
        out[name] = (document, read(document, 2024, french=True).judged())
    return out


def study() -> dict:
    rows, result = [], {}
    for name, (document, found) in verdicts().items():
        main = {k: v for k, v in found.items() if k[1] == 2024}
        score, zone = altman(found, 2024)
        result[name] = {"figures": len(main), "accepted": sum(v.accepted for v in main.values()), "altman": score.value, "zone": zone}
        rows += [{"company": name, "field": f, "year": y, "value": v.fact.value, "printed": v.fact.printed, "page": document.sheet(v.fact.page),
                  "label": v.fact.label, "accepted": v.accepted, "witnesses": " | ".join(v.witnesses), "doubts": " | ".join(v.doubts)}
                 for (f, y), v in found.items()]
    folder = EVIDENCE / "final"
    folder.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(folder / "facts_morocco.csv", index=False)
    (folder / "morocco.json").write_text(json.dumps(result, indent=1))
    return result
