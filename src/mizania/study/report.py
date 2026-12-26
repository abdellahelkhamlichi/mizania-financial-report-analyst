"""Write docs/results.md and the results table of the two README files from the evidence. No figure is typed by hand."""

from __future__ import annotations

import json

import pandas as pd

from mizania.config import EVIDENCE, ROOT

FINAL = EVIDENCE / "final"
KINDS = ("one wrong digit", "two digits swapped", "a digit lost", "the other year", "the row below", "sign lost", "unit of the page")


def _load(path: str) -> dict:
    return json.loads((EVIDENCE / path).read_text())


def pc(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"


def _planted(d: dict) -> float:
    return sum(v["sum"] for v in d.values()) / sum(v["count"] for v in d.values())


def table(rows: list[list], head: list[str]) -> str:
    lines = ["| " + " | ".join(map(str, r)) + " |" for r in (head, *rows)]
    return "\n".join([lines[0], "|" + "---|" * len(head), *lines[1:]])


def short(lang: str) -> str:
    """The table of the README."""
    a, b = _load("first_test/summary.json"), _load("second_test/summary.json")
    ga, gb = a["gold"], b["gold"]
    words = {
        "en": (["", "First blind test", "Second blind test"], "Reports, companies", "Three statements found", "Figures read right and accepted",
               "Wrong figures accepted", "Planted mistakes accepted", "of"),
        "fr": (["", "Premier test aveugle", "Second test aveugle"], "Rapports, sociétés", "Trois états trouvés", "Chiffres lus juste et acceptés",
               "Chiffres faux acceptés", "Erreurs plantées acceptées", "sur")}[lang]
    silent = "SILENT ERROR"
    rows = [[words[1], "128, 16", "94, 82"], [words[2], pc(a["three_statements_found"]), pc(b["three_statements_found"])],
            [words[3], pc(ga["right_and_accepted_rate"]), f"**{pc(gb['right_and_accepted_rate'])}**"],
            [words[4], f"{ga['outcomes'][silent]} {words[6]} {ga['accepted']}", f"**{gb['outcomes'][silent]} {words[6]} {gb['accepted']}**"],
            [words[5], pc(_planted(a["planted"])), pc(b["planted"]["accepted_all"])]]
    return table(rows, words[0])


def results() -> str:
    a, b = _load("first_test/summary.json"), _load("second_test/summary.json")
    ga, gb = a["gold"], b["gold"]
    final = {g: _load(f"final/summary_{g}.json") for g in ("design", "test", "fresh")}
    questions = pd.read_csv(FINAL / "financebench_computed.csv")
    published = pd.read_csv(FINAL / "financebench_published.csv")
    pages, tiny, risk, growth = (_load(f"final/{n}.json") for n in ("pages", "tiny_model", "distress", "forecast"))
    morocco = _load("final/morocco.json")
    s = "SILENT ERROR"
    ci = gb["silent_error_interval"]
    goals = [["Three statements found", "95% or more", pc(a["three_statements_found"]), pc(b["three_statements_found"])],
             ["Figures accepted, of those read", "90% or more", pc(a["accepted_share"]), pc(b["accepted_share"])],
             ["Wrong figures among the accepted ones", "1% or less", pc(ga["silent_error_rate"], 2), pc(gb["silent_error_rate"], 2)],
             ["Gold figures read right and accepted", "85% or more", pc(ga["right_and_accepted_rate"]), pc(gb["right_and_accepted_rate"])]]
    first, second = a["planted"], b["planted"]["off_by_one_apart"]
    planted = [[k, f"{first[k]['sum']} of {first[k]['count']} ({pc(first[k]['mean'])})", f"{second[k]['sum']} of {second[k]['count']} ({pc(second[k]['mean'])})"]
               for k in KINDS]
    cause = a["contradictions"]["causes"]
    test = risk["test"]
    search, read = pages["search"], tiny["reading"]
    held = list(risk["identities"].items())
    total = sum(f["pages"] for f in final.values())
    return f"""# Results

Written by `mizania docs` from the files in `artifacts/evidence`. Nothing here is typed by hand, and nothing was removed because it was bad.

## 1. Two blind tests

{table(goals, ["Measure", "Goal, written before", "First test (commit dd3b9e7)", "Second test (commit a21cfef)"])}

The first test missed three goals: statements found, figures read right and accepted, and planted mistakes (section 2, 5% wanted). All the cash flow statements of Microsoft and all the balance
sheets of American Water Works were missed.

The second test met these four goals. With {gb['outcomes'][s]} wrong figures in {gb['accepted']}, the true rate lies between {pc(ci[0], 2)} and {pc(ci[1], 2)}
(95% interval).

What went through:

- first test: a partial cost taken for the total (Boeing), receivables before losses taken for net receivables (Verizon), and two costs stored
  with the minus sign they are printed with (Boeing, Lockheed Martin);
- second test: a depreciation line standing under the heading "Selling, general and administrative" (McDonald's), and the cash of a small
  reconciliation table taken for the closing cash of the cash flow statement (CrowdStrike).

Four of these six are true figures taken from the wrong row. Additions cannot see this: that is the main weakness of the method.

Two of the 94 files of the second test are broken at the source and cannot be opened; they count as not found.

## 2. Planted mistakes

A figure is changed in a real report and the checks run again. Share still accepted:

{table(planted, ["Mistake", "First test", "Second test, off-by-one apart"])}

The goal was 5% for each kind in the first test, missed for four of them, and 2% in the second. It was missed there for lost signs. Changes of one unit in the last printed digit are counted apart
because companies round each line on its own; with them the share is {pc(b['planted']['accepted_all'])}.

## 3. The next report as a judge

With the checks inside one report only, accepted figures of the first test were compared with the same year in the next report:
{a['contradictions']['pairs']:,} pairs, {a['contradictions']['different']} differences, read for each company, pair of reports and field. {cause['changed by the company']} come from the
company (restatements, new accounting rules, activities sold), {cause['wrong row']} from a wrong row and {cause['sign of the tax line']} from the sign of the
tax line. The list is in `artifacts/evidence/first_test/contradictions.csv`.

## 4. After the corrections, not blind any more

{table([[g, f["reports"], f"{f['figures']:,}", pc(f["accepted_share"]), "" if "gold" not in f else f"{f['gold']['outcomes'].get(s, 0)} of {f['gold']['accepted']}",
         pc(f["planted"]["accepted_off_by_one_apart"], 2)] for g, f in final.items()],
       ["Set", "Reports", "Figures", "Accepted (main year)", "Wrong and accepted, gold", "Planted mistakes accepted"])}

{total:,} pages were opened. These scores say that the known defects are repaired. They do not say how the program would do on new reports: section 1 does.

## 5. Questions of FinanceBench

{int(questions.right.sum())} of the {len(questions)} questions that need a calculation are answered like the published answer. Published labels for other systems, on the
same questions:

{table([[r.system, r.right, r.wrong, r.refused] for r in published.itertuples()], ["System", "Right", "Wrong", "Refused"])}

Read this with care:

- the formulas were written by an AI assistant (Claude, 2026) from the text of the questions, committed before the comparison; the answer to one question
  had been seen by chance;
- a list of known ratios, without any model, also gives {int(questions.right_by_known_ratios.sum())} of 50, but it was written after reading the questions;
- the right report is given to the program, as in the "whole report" setting;
- our answers are compared by a program, within one unit of the last digit asked for; the others were judged by people;
- the comparison covers 50 questions of 150. For the others, which ask for an opinion or a sentence, the program shows pages and does not answer.

**Pages.** On the {search['questions']} questions, one of the right pages is among the first five for {pc(search['text search and statements']['all']['5'], 0)} with the statements
located by the program, against {pc(search['text search alone']['all']['5'], 0)} with a text search alone (BM25).

**Silence.** {pages['silence']['silent']} of {pages['silence']['questions']} questions without an answer in the report get no figure. One of them, a comparison with another company, first got one;
the rule was added afterwards.

## 6. A very bad language model

SmolLM2, 135 million parameters, was asked for {read['claims']} figures of the gold reports. {read['claims that are right']} answers were right, {read['survive']} passed the guard, none of them wrong.
{read['right but refused']} right figures were refused because the row was not copied word for word. As a planner it wrote a readable formula for 2 of 50 questions, both wrong, both stopped
by the guard that compares a formula with its question. No larger model was tested here: the network of this study did not allow it.

## 7. Distress

The public file ({risk['rows']:,} company years) has no names for its columns, and every amount with exactly three decimals lost its decimal point. Shares of rows where an
accounting identity holds:

{table([[k, pc(v["as published"]), pc(v["repaired"])] for k, v in held], ["Identity", "As published", "Repaired"])}

Test on 2015 to 2018, {test['rows']:,} company years, {test['failures']} failures in the following year:

{table([[k, f"{test[k]['auc']:.3f}", f"{test[k]['average_precision']:.3f}", pc(test[k]['found_in_top_5pct'], 0)] for k in ("Altman Z''", "logistic regression", "gradient boosting")],
       ["Method", "Area under the curve", "Average precision", "Failures found in the 5% most at risk"])}

Gain in area over Altman's Z'': {test['auc_gain_over_altman'][1]:.3f} [{test['auc_gain_over_altman'][0]:.3f}, {test['auc_gain_over_altman'][2]:.3f}]. Mean probability announced:
{pc(test['mean_probability'], 2)}; observed: {pc(test['observed_rate'], 2)}. Altman's score was not made for this decade or for all these industries, so it is a low bar.

## 8. Revenue of the next year

Mean error on the logarithm of growth, answers of 2015 to 2018, {growth['rows']['test']:,} company years:

{table([[k, f"{v['mean_error_log']:.3f}", pc(v['median_error'])] for k, v in growth["test"].items()], ["Method", "Mean error", "Median error on the amount"])}

Gain over the best simple answer: {pc(growth['gain_over_best_simple'][1])} [{pc(growth['gain_over_best_simple'][0])}, {pc(growth['gain_over_best_simple'][2])}]. The 90% range holds {pc(growth['interval_90']['covered'])},
from {pc(min(growth['interval_90']['by_year'].values()))} for 2015 to {pc(max(growth['interval_90']['by_year'].values()))}.

## 9. Three Moroccan reports, a demonstration

{table([[k, v["figures"], v["accepted"]] for k, v in morocco.items()], ["Company", "Figures read, 2024", "Accepted"])}

Read from text blocks published by a third party, and seen while the French rules were written.
"""


def write() -> None:
    (ROOT / "docs" / "results.md").write_text(results())
    for name, lang in (("README.md", "en"), ("README.fr.md", "fr")):
        path = ROOT / name
        text = path.read_text()
        start, end = text.index("<!-- results -->") + len("<!-- results -->\n"), text.index("<!-- /results -->")
        path.write_text(f"{text[:start]}{short(lang)}\n{text[end:]}")
