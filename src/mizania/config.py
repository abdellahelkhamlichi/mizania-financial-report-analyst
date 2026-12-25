"""Settings and folders."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("MIZANIA_HOME", Path(__file__).resolve().parents[2]))
RAW = ROOT / "data" / "raw"
EVIDENCE = ROOT / "artifacts" / "evidence"


@dataclass(frozen=True)
class Field:
    name: str
    statement: str
    names: dict[str, str]
    patterns: tuple[re.Pattern, ...]
    reject: re.Pattern | None
    pick: str
    outflow: bool
    after: re.Pattern | None = None         # prefer a row standing below this one
    before: re.Pattern | None = None        # prefer a row standing above this one


@lru_cache
def fields() -> dict[str, Field]:
    raw = yaml.safe_load((ROOT / "configs" / "fields.yaml").read_text())
    out = {}
    for statement, items in raw.items():
        for name, spec in items.items():
            reject = spec.get("not")
            out[name] = Field(name, statement, spec["names"], tuple(re.compile(p) for p in spec["patterns"]),
                              re.compile(reject) if reject else None, spec.get("pick", "first"), spec.get("sign") == "outflow",
                              *(re.compile(spec[k]) if k in spec else None for k in ("after", "before")))
    return out


@lru_cache
def settings() -> dict:
    return yaml.safe_load((ROOT / "configs" / "mizania.yaml").read_text())
