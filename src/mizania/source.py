"""Download the pinned sources. Each file is checked against the fingerprint kept in data/reports.csv."""

from __future__ import annotations

import csv
import hashlib
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from mizania.config import RAW, ROOT, settings


def reports(group: str | None = None) -> list[dict]:
    """The 346 annual reports of the study: company, year, document, set (design, test, fresh), source, path, bytes, sha256."""
    with open(ROOT / "data" / "reports.csv") as f:
        rows = [r | {"year": int(r["year"]), "bytes": int(r["bytes"])} for r in csv.DictReader(f)]
    return [r for r in rows if group in (None, r["set"])]


def pdf_path(document: str) -> Path:
    return RAW / "pdf" / f"{document}.pdf"


def _get(url: str, target: Path, sha: str | None = None) -> Path:
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_suffix(target.suffix + ".part")
        with urllib.request.urlopen(url, timeout=120) as answer, open(part, "wb") as out:
            while chunk := answer.read(1 << 20):
                out.write(chunk)
        part.rename(target)
    if sha and hashlib.sha256(target.read_bytes()).hexdigest() != sha:
        raise ValueError(f"{target.name}: the file is not the one used in the study")
    return target


def fetch_reports(group: str | None = None) -> None:
    sources = settings()["sources"]

    def one(r: dict) -> Path:
        source = sources[r["source"]]
        return _get(f"{source['base_url']}/{source['commit']}/{quote(r['path'])}", pdf_path(r["document"]), r["sha256"])

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(one, reports(group)))


def fetch(name: str) -> dict[str, Path]:
    """Any other source of configs/mizania.yaml: a list of files with their fingerprints."""
    source = settings()["sources"][name]
    return {Path(f["path"]).name if "as" not in f else f["as"]: _get(
        f"{source['base_url']}/{source['commit']}/{f['path']}", RAW / name / f.get("as", Path(f["path"]).name), f["sha256"])
        for f in source["files"]}
