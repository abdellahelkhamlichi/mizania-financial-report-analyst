import pytest
from samples import report

from mizania.analyse import read
from mizania.ask.plan import BadPlan, compute, names
from mizania.ask.planner import Plan, fits, recognise
from mizania.ask.search import Index, find
from mizania.documents.pages import Document


@pytest.fixture(scope="module")
def facts():
    return read(Document(report()), 2023).judged()


def test_a_formula_is_computed_by_code_and_keeps_its_sources(facts):
    a = compute("365 * avg(payables[2022], payables[2023]) / (cost_of_revenue[2023] + inventories[2023] - inventories[2022])", facts, "days")
    assert a.status == "answered" and a.value == pytest.approx(365 * 250 / 1515)
    assert {(v.fact.field, v.fact.page) for v in a.used} == {("payables", 2), ("inventories", 2), ("cost_of_revenue", 3)}


@pytest.mark.parametrize("text", [
    "__import__('os').system('ls')", "revenue", "revenue[2023] if 1 else 2", "open('x')", "revenue[2023] ** 9", "(lambda: 1)()", "revenue['2023']",
    "salary[2023]", "avg()", "growth(1)", "revenue[3]", "1 +", "[1, 2]", "revenue[2023].real"])
def test_nothing_else_than_the_small_language_runs(text, facts):
    with pytest.raises(BadPlan):
        names(text)
    assert compute(text, facts).status == "refused"


def test_a_missing_figure_is_said_not_guessed(facts):
    a = compute("goodwill[2021] / total_assets[2023]", facts)
    assert a.status == "absent" and a.value is None and a.missing == ["Goodwill 2021"]


def test_a_doubtful_figure_marks_the_answer():
    doubtful = read(Document(report(change=lambda s, x, v: (209, v[1]) if x == "Inventories" and s == "balance" else v)), 2023).judged()
    a = compute("cost_of_revenue[2023] / inventories[2023]", doubtful)
    assert a.status == "to review" and a.note


@pytest.mark.parametrize("question,formula", [
    ("What is the FY2023 current ratio?", "current_assets[2023] / current_liabilities[2023]"),
    ("Quelle est la marge nette en 2023 ?", "net_income[2023] / revenue[2023]"),
    ("What is the revenue growth from FY2022 to FY2023?", "growth(revenue[2022], revenue[2023])"),
    ("What is the 2 year revenue CAGR from FY2021 to FY2023?", "cagr(revenue[2021], revenue[2023], 2)")])
def test_known_ratios(question, formula):
    assert recognise(question).formula == formula


@pytest.mark.parametrize("question", ["Should I buy the shares?", "What will revenue be next year?", "Who is the chief executive in 2023?",
                                      "Is the FY2023 net margin better than its competitors?"])
def test_no_formula_for_what_the_statements_cannot_say(question):
    assert recognise(question) is None


def test_a_formula_must_talk_about_its_question():
    q = "What is the FY2023 current ratio?"
    assert fits(q, Plan("current_assets[2023] / current_liabilities[2023]", "ratio", "m"))
    assert not fits(q, Plan("net_income[2023] / revenue[2023]", "ratio", "m"))
    assert not fits(q, Plan("current_assets[2019] / current_liabilities[2019]", "ratio", "m"))


def test_search_shows_the_right_page():
    file = Document(report())
    index = Index([file.raw_text(n) for n in range(1, len(file) + 1)])
    assert find("How much dividends were paid?", index, {"balance": (2,), "income": (3,), "cash_flow": (4,)}, 2)[0].page == 4
