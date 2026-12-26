# Results

Written by `mizania docs` from the files in `artifacts/evidence`. Nothing here is typed by hand, and nothing was removed because it was bad.

## 1. Two blind tests

| Measure | Goal, written before | First test (commit dd3b9e7) | Second test (commit a21cfef) |
|---|---|---|---|
| Three statements found | 95% or more | 87.5% | 95.7% |
| Figures accepted, of those read | 90% or more | 93.9% | 95.2% |
| Wrong figures among the accepted ones | 1% or less | 0.85% | 0.49% |
| Gold figures read right and accepted | 85% or more | 82.3% | 97.4% |

The first test missed three goals: statements found, figures read right and accepted, and planted mistakes (section 2, 5% wanted). All the cash flow statements of Microsoft and all the balance
sheets of American Water Works were missed.

The second test met these four goals. With 2 wrong figures in 407, the true rate lies between 0.13% and 1.77%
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

| Mistake | First test | Second test, off-by-one apart |
|---|---|---|
| one wrong digit | 286 of 1524 (18.8%) | 7 of 1045 (0.7%) |
| two digits swapped | 96 of 1506 (6.4%) | 3 of 1086 (0.3%) |
| a digit lost | 4 of 1482 (0.3%) | 2 of 1073 (0.2%) |
| the other year | 30 of 1522 (2.0%) | 4 of 1083 (0.4%) |
| the row below | 261 of 1463 (17.8%) | 6 of 1032 (0.6%) |
| sign lost | 53 of 157 (33.8%) | 5 of 214 (2.3%) |
| unit of the page | 7 of 254 (2.8%) | 0 of 182 (0.0%) |

The goal was 5% for each kind in the first test, missed for four of them, and 2% in the second. It was missed there for lost signs. Changes of one unit in the last printed digit are counted apart
because companies round each line on its own; with them the share is 1.1%.

## 3. The next report as a judge

With the checks inside one report only, accepted figures of the first test were compared with the same year in the next report:
5,208 pairs, 369 differences, read for each company, pair of reports and field. 356 come from the
company (restatements, new accounting rules, activities sold), 9 from a wrong row and 4 from the sign of the
tax line. The list is in `artifacts/evidence/first_test/contradictions.csv`.

## 4. After the corrections, not blind any more

| Set | Reports | Figures | Accepted (main year) | Wrong and accepted, gold | Planted mistakes accepted |
|---|---|---|---|---|---|
| design | 124 | 11,385 | 98.3% |  | 0.54% |
| test | 128 | 11,673 | 97.6% | 0 of 555 | 0.29% |
| fresh | 94 | 7,981 | 96.4% | 0 of 410 | 0.35% |

58,662 pages were opened. These scores say that the known defects are repaired. They do not say how the program would do on new reports: section 1 does.

## 5. Questions of FinanceBench

50 of the 50 questions that need a calculation are answered like the published answer. Published labels for other systems, on the
same questions:

| System | Right | Wrong | Refused |
|---|---|---|---|
| GPT-4 Turbo, no document | 0 | 0 | 50 |
| GPT-4 Turbo, search in all reports | 6 | 5 | 39 |
| GPT-4 Turbo, search in the right report | 23 | 1 | 26 |
| GPT-4 Turbo, whole report given | 46 | 3 | 1 |
| GPT-4 Turbo, right pages given | 45 | 5 | 0 |
| Claude 2, whole report given | 38 | 10 | 2 |
| Llama 2, search in the right report | 13 | 37 | 0 |

Read this with care:

- the formulas were written by an AI assistant (Claude, 2026) from the text of the questions, committed before the comparison; the answer to one question
  had been seen by chance;
- a list of known ratios, without any model, also gives 50 of 50, but it was written after reading the questions;
- the right report is given to the program, as in the "whole report" setting;
- our answers are compared by a program, within one unit of the last digit asked for; the others were judged by people;
- the comparison covers 50 questions of 150. For the others, which ask for an opinion or a sentence, the program shows pages and does not answer.

**Pages.** On the 150 questions, one of the right pages is among the first five for 78% with the statements
located by the program, against 45% with a text search alone (BM25).

**Silence.** 20 of 20 questions without an answer in the report get no figure. One of them, a comparison with another company, first got one;
the rule was added afterwards.

## 6. A very bad language model

SmolLM2, 135 million parameters, was asked for 388 figures of the gold reports. 10 answers were right, 3 passed the guard, none of them wrong.
7 right figures were refused because the row was not copied word for word. As a planner it wrote a readable formula for 2 of 50 questions, both wrong, both stopped
by the guard that compares a formula with its question. No larger model was tested here: the network of this study did not allow it.

## 7. Distress

The public file (78,682 company years) has no names for its columns, and every amount with exactly three decimals lost its decimal point. Shares of rows where an
accounting identity holds:

| Identity | As published | Repaired |
|---|---|---|
| revenue - cost of revenue = gross profit | 55.9% | 100.0% |
| EBITDA - depreciation = EBIT | 55.7% | 100.0% |
| net sales - operating expenses = EBITDA | 56.5% | 100.0% |

Test on 2015 to 2018, 12,282 company years, 119 failures in the following year:

| Method | Area under the curve | Average precision | Failures found in the 5% most at risk |
|---|---|---|---|
| Altman Z'' | 0.772 | 0.024 | 9% |
| logistic regression | 0.824 | 0.046 | 29% |
| gradient boosting | 0.883 | 0.173 | 49% |

Gain in area over Altman's Z'': 0.110 [0.077, 0.150]. Mean probability announced:
0.96%; observed: 0.97%. Altman's score was not made for this decade or for all these industries, so it is a low bar.

## 8. Revenue of the next year

Mean error on the logarithm of growth, answers of 2015 to 2018, 10,187 company years:

| Method | Mean error | Median error on the amount |
|---|---|---|
| same as this year | 0.192 | 9.7% |
| usual growth of the company | 0.215 | 10.4% |
| usual growth, pulled to the average | 0.184 | 9.2% |
| gradient boosting | 0.176 | 8.6% |

Gain over the best simple answer: 4.1% [3.3%, 4.9%]. The 90% range holds 87.9%,
from 82.7% for 2015 to 91.3%.

## 9. Three Moroccan reports, a demonstration

| Company | Figures read, 2024 | Accepted |
|---|---|---|
| Cosumar | 29 | 21 |
| Maroc Telecom | 28 | 22 |
| OCP | 27 | 19 |

Read from text blocks published by a third party, and seen while the French rules were written.
