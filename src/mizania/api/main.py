"""HTTP service. Upload a report, read its figures with their witnesses, ask questions, review what the machine doubts."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from mizania import __version__
from mizania.config import fields
from mizania.service import MOST_BYTES, Desk, Refusal, fact_dict


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.desk = Desk()
    yield


app = FastAPI(title="MIZANIA", version=__version__, lifespan=lifespan,
              description="Reads annual reports, checks every figure, answers questions. A language model never computes and never writes a digit.")


@app.exception_handler(Refusal)
async def refused(_: Request, error: Refusal) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=404 if str(error).startswith("unknown document") else 422)


def desk(request: Request) -> Desk:
    return request.app.state.desk


class Question(BaseModel):
    question: str = Field("", max_length=600, examples=["What is the FY2022 current ratio?"])
    formula: str = Field("", max_length=600, examples=["current_assets[2022] / current_liabilities[2022]"])
    unit: Literal["ratio", "percent", "days", "money"] = "ratio"


class Decision(BaseModel):
    value: float = Field(description="Right value in units of currency, not in thousands or millions")
    by: str = Field(min_length=1, max_length=80)


class Pair(BaseModel):
    older: str
    newer: str


@app.get("/health")
def health(request: Request) -> dict:
    d = desk(request)
    return {"status": "ok", "version": __version__, "documents": len(d.reports), "language_model": d.model.name if d.model else None}


@app.get("/v1/fields")
def known_fields() -> list[dict]:
    return [{"field": n, "statement": f.statement, "name": f.names} for n, f in fields().items()]


@app.post("/v1/documents", status_code=201)
def upload(request: Request, file: Annotated[UploadFile, File(description="Annual report, PDF with text")],
           fiscal_year: Annotated[int | None, Query(ge=1990, le=2100)] = None, language: Literal["en", "fr"] | None = None) -> dict:
    content = file.file.read(MOST_BYTES + 1)
    report = desk(request).add(content, file.filename or "", fiscal_year, language)
    return summary(report)


def summary(report) -> dict:
    last = report.years[-1] if report.years else None
    main = [v for (_, y), v in report.verdicts.items() if y == last]
    return {"id": report.id, "name": report.name, "language": report.language, "pages": len(report.pages), "years": report.years,
            "statements": report.statements, "units": report.reading.units, "notes": report.reading.notes,
            "figures": len(report.verdicts), "accepted": sum(v.accepted for v in report.verdicts.values()),
            "last_year": {"year": last, "figures": len(main), "to_review": [v.fact.field for v in main if not v.accepted]}}


@app.get("/v1/documents/{key}")
def document(request: Request, key: str) -> dict:
    return summary(desk(request).get(key))


@app.get("/v1/documents/{key}/facts")
def facts(request: Request, key: str, year: int | None = None, status: Literal["all", "accepted", "to_review"] = "all") -> list[dict]:
    found = desk(request).get(key).verdicts.values()
    return [fact_dict(v) for v in found if (year is None or v.fact.year == year) and (status == "all" or v.accepted == (status == "accepted"))]


@app.post("/v1/documents/{key}/facts/{field}/{year}/review")
def review(request: Request, key: str, field: str, year: int, decision: Decision) -> dict:
    return fact_dict(desk(request).review(key, field, year, decision.value, decision.by))


@app.post("/v1/documents/{key}/ask")
def ask(request: Request, key: str, body: Question) -> dict:
    if not body.question and not body.formula:
        raise HTTPException(422, "a question or a formula is needed")
    return desk(request).ask(key, body.question, body.formula, body.unit)


@app.get("/v1/documents/{key}/analysis")
def analysis(request: Request, key: str, language: Literal["en", "fr"] = "en") -> dict:
    return desk(request).analysis(key, language)


@app.get("/v1/documents/{key}/pages/{number}")
def page(request: Request, key: str, number: int) -> dict:
    report = desk(request).get(key)
    if not 1 <= number <= len(report.pages):
        raise HTTPException(404, "no such page")
    with report.lock:
        p = report.reading.pages.get(number) or report.file.page(number)
    return {"page": number, "width": p.width, "height": p.height, "words": [[w.text, w.x0, w.y0, w.x1, w.y1] for line in p.lines for w in line]}


@app.get("/v1/documents/{key}/note.pdf")
def note_pdf(request: Request, key: str, language: Literal["en", "fr"] = "fr") -> Response:
    from mizania.report import make

    d = desk(request)
    return Response(make(d, key, language), media_type="application/pdf", headers={"content-disposition": f'attachment; filename="mizania-{key}.pdf"'})


@app.post("/v1/pairs")
def pair(request: Request, body: Pair) -> dict:
    return {"figures_in_common": desk(request).link(body.older, body.newer)}
