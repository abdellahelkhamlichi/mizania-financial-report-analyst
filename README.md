# MIZANIA

**[Interactive page](https://abdellahelkhamlichi.github.io/mizania-financial-report-analyst/)** · [Français](README.fr.md) · [Results](docs/results.md) · [Protocol](docs/protocol.md)

Reads annual reports (PDF), checks every figure, answers questions, and says which figures a person should look at.

Copying figures out of a report is easy. Knowing which ones are wrong is the hard part. MIZANIA accepts a figure only when something else confirms it: an
addition in the statement, an accounting rule, or the same figure printed in the next report. The rest goes to a person, with the reason.

**A language model never computes and never writes a digit.** It may point at a figure, turn a question into a formula, or improve the style of a note. Code checks
each of these, and the program works without any model.

<!-- results -->
|  | First blind test | Second blind test |
|---|---|---|
| Reports, companies | 128, 16 | 94, 82 |
| Three statements found | 87.5% | 95.7% |
| Figures read right and accepted | 82.3% | **97.4%** |
| Wrong figures accepted | 4 of 473 | **2 of 407** |
| Planted mistakes accepted | 9.3% | 1.1% |
<!-- /results -->

The first test was bad and is published as it was. The defects were corrected, then 94 reports nobody had opened were used once.
[Everything that failed is listed](docs/results.md).

## Try it

```bash
pip install -e .
mizania read report.pdf --year 2023 --note note.pdf     # figures, witnesses, doubts, and a two-page note
mizania ask report.pdf "What is the FY2023 current ratio?"
mizania serve                                            # API on http://localhost:8000/docs
```

Or `docker compose up`, then open http://localhost:8080 for the page and http://localhost:8000/docs for the API.

| Route | What it does |
|---|---|
| `POST /v1/documents` | Upload a PDF. Statements are located, read and checked in one to three seconds |
| `GET /v1/documents/{id}/facts?status=to_review` | Figures with page, row, box, witnesses and doubts |
| `POST /v1/documents/{id}/facts/{field}/{year}/review` | Decision of a person. The figure of the machine is kept beside it |
| `POST /v1/documents/{id}/ask` | A question or a formula. Answer, formula, figures used, pages; or "absent" |
| `GET /v1/documents/{id}/analysis` | Ratios, Altman's Z'', probability of distress, note in English or French |
| `POST /v1/pairs` | Two reports of the same company become witnesses of each other |

To add a language model: `MIZANIA_LLM=anthropic:<model>`, `openai:<model>@<base url>` (Ollama, vLLM, Mistral...) or `file:<path to a .gguf>`.

## How it works

```mermaid
flowchart LR
  P[PDF] --> L[Locate the three statements]
  L --> T[Rebuild rows and columns from positions]
  T --> F[Name the rows]
  M[Language model, optional] -. claims .-> G{On the page?}
  G -- yes --> F
  G -- no --> X[Thrown away]
  F --> C{Confirmed by an addition, a rule or another report?}
  C -- yes --> A[Accepted]
  C -- no --> R[A person decides]
  R --> A
  A --> Q[Formulas run by code] --> N[Answers, ratios, notes]
```

- `documents/` locates statements among hundreds of pages and rebuilds tables from the position of the words.
- `extract/` names the rows. A model's claim is looked up in the table; if the cell does not show it, it is refused.
- `check/` adds up the lines, applies accounting rules, compares reports, and decides.
- `ask/` holds a formula language with five functions. `eval` is never used.
- `analysis/` computes ratios, distress and forecasts; sentences of the note hold names, code puts the figures in.
- `study/` rebuilds every published result.

## Rebuild the results

```bash
pip install -e ".[dev]"
mizania fetch            # 346 reports, 811 MB, each checked against its SHA-256
mizania study --again    # about 15 minutes on two cores
mizania docs && mizania page
pytest
```

The tests need no download, no key and no network.

## Limits

- Banks and insurers are out of scope. So are scanned reports: a PDF without text is refused.
- The checks see a wrong figure, not a wrong name. A true figure taken from the wrong row can go through; four of the six errors found were of this kind.
- The French rules were tried on three Moroccan reports that were seen while writing them. This is a demonstration, not a measure.
- The gold figures were transcribed with an AI assistant before looking at the program's answers, and checked by additions.
- The distress model learned on listed American companies until 2011. It is not a rating, and nothing here is advice to buy or sell.

## Sources

Annual reports and questions: [FinanceBench](https://github.com/patronus-ai/financebench) (Islam et al., 2023), and reports kept in two public repositories
listed in `configs/mizania.yaml`. Bankruptcy data: [Lombardo et al., 2022](https://github.com/sowide/bankruptcy_dataset). Moroccan reports: text blocks from
[financial-intelligence-platform-v2](https://github.com/walidchajari/financial-intelligence-platform-v2). Files are downloaded from their source and are not
redistributed here. Code under the MIT licence.

Abdellah El Khamlichi
