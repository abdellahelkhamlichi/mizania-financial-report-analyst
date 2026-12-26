# Protocol

Written and committed before any report of the test companies was opened. The Git history shows the order.

## Question

Can a program read the main statements of an annual report, and know by itself which figures it should not be trusted on?

The measure that matters is the **silent error**: a figure that is wrong and that the program accepts without asking for a look.

## Data

- 252 annual reports (10-K) of 32 companies, fiscal years 2015 to 2022, from the public FinanceBench repository, pinned by commit and by
  SHA-256 (`data/reports.csv`). Banks and insurers are out of scope: their statements have another structure.
- Companies are sorted by the SHA-256 of their name. The first 16 are the **design** set, the last 16 the **test** set.
- Three Moroccan reports (Cosumar, Maroc Telecom, OCP, fiscal year 2024) are read from text blocks published by a third party, because the
  site of the regulator could not be reached from the computer used. They were looked at while the French rules were written.
  **They are a demonstration, not a test.**

What was seen before the freeze: every page of the design companies; the file sizes and fingerprints of the test companies, nothing of their
content; the published scores of GPT-4, Claude 2 and Llama 2 on FinanceBench; one FinanceBench question with its answer (3M, capital
expenditure 2018).

## What is frozen

The rules that find the statements, read the tables, name the rows, check the figures and accept or refuse them: `src/mizania/documents`,
`src/mizania/extract`, `src/mizania/check`, `configs/fields.yaml`, `configs/mizania.yaml`.

If a mistake is found on the test set, it is reported in the results as it is. A correction may be made afterwards; the corrected figures are
then given next to the first ones and called what they are: not a blind test any more.

## Measures on the test set

**A. Gold by hand.** One report per test company, picked by the SHA-256 of "company + gold". For each, the value of every field of
`configs/fields.yaml` for the main fiscal year is transcribed from the text of the pages, before looking at what the program answered. The
transcription is made with the help of an AI assistant (Claude) and checked by additions; it is kept in `data/gold.csv`.

- *silent error*: accepted, but different from the gold, or accepted for a field that has no row of its own in the statement
- *right and accepted*: equal to the gold and accepted
- *to review*: read but not accepted; right or wrong is counted apart
- *missed*: in the gold, not read

**B. All test reports.** Share of reports where the three statements are found; share of figures accepted; and, with the checks *inside* a
report only, how often an accepted figure is contradicted by the report of the next year. Contradictions are read one by one: restatement by
the company, or mistake of the program.

**C. Planted errors.** On the test reports, figures are damaged in known ways (wrong digit, two digits swapped, a digit lost, the column of
another year, the row above or below, sign, unit, invented figure), in two situations: the page is right and the reader lies (language
model), and the page itself is misread (scan). Share of damaged figures that would still be accepted.

## Expectations, written now

1. The three statements are found in at least 95% of the test reports.
2. At least 90% of the figures read are accepted.
3. At most 1% of the accepted figures of the gold sample are silent errors.
4. At least 85% of the gold figures are read right and accepted.
5. Fewer than 1 planted error in 20 is accepted, for each kind of damage.

## Next steps, each with its own freeze

- **Questions.** The 50 FinanceBench questions of the "metrics-generated" kind are answered by a plan (a small program) executed by code. The
  plans are written from the text of the questions and committed before the answers are compared.
- **Distress and forecasts.** The split in time is written in `configs/mizania.yaml` and committed before the last period is used.

---

# Second blind test

Written after the first one, and committed with the corrected version before any of the new reports was opened.

## Why

The first test (`artifacts/evidence/first_test`, version `freeze-1`) found real defects: the cash flow statement of Microsoft and the balance
sheet of American Water Works were never found, two rows were taken for another one, some costs kept the minus sign they are printed with, and
19% of the figures with one wrong digit were still accepted. The program was corrected with the design **and** test companies in view.
Whatever it now scores on them is not a blind result. Only reports that nobody has looked at can say if the corrections are real.

## Data

94 reports of 83 other companies, listed with their fingerprints in `data/reports.csv` (set `fresh`):

- 27 reports of 16 companies: FedEx, Foot Locker, McDonald's, PayPal, Salesforce, Ulta Beauty, Alphabet, Freeport-McMoRan, International
  Paper, Lam Research, Meta, Moderna, NVIDIA, Roper, Snap, Tesla;
- 67 reports of software companies, fiscal year 2022. Their file names do not say which company it is, and some are annual brochures or a
  20-F rather than a 10-K.

They were downloaded and fingerprinted, not opened. No accounting rule, name or threshold was written with them in mind.

## Measures

The same as in the first test. The gold sample has 12 reports: the first 6 companies of each group in the order of the SHA-256 of
"company + gold". Planted errors that change a figure by one unit of its last printed digit are counted apart: they are below the rounding of
the reports themselves.

## Expectations, written now

1. The three statements are found in at least 95% of the reports.
2. At least 90% of the figures read are accepted. Most of these companies have a single report here, so one witness is missing.
3. At most 1% of the accepted figures of the gold sample are silent errors.
4. At least 85% of the gold figures are read right and accepted.
5. Fewer than 1 planted error in 50 is accepted, for each kind of damage, off-by-one apart.

---

# Distress model

Written before the years 2015 to 2018 of the bankruptcy file were used. Training: until 2011. Choice of the model and of its probability
scale: 2012 to 2014. Test, once: 2015 to 2018. What is predicted is failure in the year that follows: only the last fiscal year of a failed
company counts as 1. Only ratios that an annual report can give are used, so the same model runs on a PDF; the market value is left out.

Expectations: the boosted trees beat Altman's Z'' on the test years, with an interval of the difference in AUC above zero; the mean
probability stays within a factor of 1.5 of the observed rate.

---

# Revenue forecast

Written before the forecast was computed on the last years. Same file, same cuts as the distress model: the model learns on answers known in
2011 at the latest, its interval is corrected on the answers of 2012 to 2014, and the answers of 2015 to 2018 are used once. It must beat
three free answers: the same revenue as this year, the usual growth of the company, and that growth pulled toward the average.
Expectation: a small gain, 10% at best on the mean error, and an interval that holds 90% within 3 points.
