"""Command line: mizania --help"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Reads annual reports and lets no figure through without a witness.")


@app.command()
def read(file: Path, year: Annotated[int | None, typer.Option(help="Fiscal year of the report")] = None, language: str | None = None,
         note: Annotated[Path | None, typer.Option(help="Write the PDF note here")] = None) -> None:
    """Read one PDF: figures, witnesses, doubts."""
    from mizania.report import make
    from mizania.service import Desk

    desk = Desk()
    report = desk.add(file.read_bytes(), file.stem, year, language)
    last = max(report.years, default=None)
    typer.echo(f"{len(report.pages)} pages, statements: {report.statements}")
    for (name, y), v in report.verdicts.items():
        if y == last:
            why = v.witnesses[0] if v.accepted else "; ".join(v.doubts) or "no witness"
            typer.echo(f"{'ok ' if v.accepted else 'SEE'} {name:24} {v.fact.printed:>16}  p.{v.fact.page:<4} {why}")
    if note:
        note.write_bytes(make(desk, report.id, report.language))
        typer.echo(f"note written to {note}")


@app.command()
def ask(file: Path, question: str, year: int | None = None) -> None:
    """Ask one question about one PDF."""
    from mizania.service import Desk

    desk = Desk()
    typer.echo(json.dumps(desk.ask(desk.add(file.read_bytes(), file.stem, year).id, question), indent=1, ensure_ascii=False))


@app.command()
def fetch(group: Annotated[str, typer.Argument(help="design, test, fresh or all")] = "all") -> None:
    """Download the reports of the study (811 MB for all) and check their fingerprints."""
    from mizania.source import fetch_reports

    fetch_reports(None if group == "all" else group)


@app.command()
def study(again: Annotated[bool, typer.Option(help="Open the PDFs again instead of using the saved readings")] = False) -> None:
    """Rebuild every published result."""
    from mizania.analysis import distress, forecast
    from mizania.study import morocco, pages, pipeline, questions, tiny_model

    for group in pipeline.GROUPS:
        result = pipeline.study(group, again)
        typer.echo(f"{group}: {result['reports']} reports, {result['accepted_share']:.1%} accepted")
    table = questions.run()
    questions.published().to_csv(pipeline.EVIDENCE / "final" / "financebench_published.csv", index=False)
    typer.echo(f"FinanceBench: {int(table.right.sum())} of {len(table)}")
    typer.echo(f"silent on {pages.study()['silence']['silent']} of 20 questions without an answer")
    morocco.study()
    typer.echo(f"distress, test AUC {distress.study()['test']['gradient boosting']['auc']:.3f}")
    typer.echo(f"forecast, gain {forecast.study()['gain_over_best_simple'][1]:.1%}")
    typer.echo(f"tiny model: {tiny_model.study()['reading']}")


@app.command()
def docs() -> None:
    """Write docs/results.md and the tables of the README files."""
    from mizania.study.report import write

    write()


@app.command()
def page(out: Path = Path("site/index.html")) -> None:
    """Build the public page."""
    from mizania.site.build import build

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build())
    typer.echo(f"{out}: {out.stat().st_size // 1000} kB")


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    """Start the API."""
    import uvicorn

    uvicorn.run("mizania.api.main:app", host=host, port=port)


if __name__ == "__main__":
    app()
