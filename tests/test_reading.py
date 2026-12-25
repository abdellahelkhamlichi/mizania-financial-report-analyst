import pytest
from samples import EN, FR, report

from mizania.analyse import read
from mizania.documents.numbers import parse, scale
from mizania.documents.pages import Document


@pytest.mark.parametrize("text,french,value", [
    ("1,577", False, 1577), ("(1,577)", False, -1577), ("$ 12.5", False, 12.5), ("—", False, 0), ("12%", False, None), ("Note 4", False, None),
    ("12 589,2", True, 12589.2), ("1.234,5", True, 1234.5), ("-4 940", True, -4940), ("(6 993)", True, -6993), ("9 389", True, 9389)])
def test_printed_figures(text, french, value):
    assert parse(text, french) == value


def test_units():
    assert scale("(In millions, except per share data)") == 1e6
    assert scale("(in thousands)") == 1e3
    assert scale("En millions de dirhams") == 1e6
    assert scale("Consolidated balance sheets") is None


def test_a_whole_report_is_read_and_every_figure_keeps_its_place():
    reading = read(Document(report()), 2023)
    assert {s: f.pages for s, f in reading.found.items()} == {"balance": (2,), "income": (3,), "cash_flow": (4,)}
    facts = {(f.field, f.year): f for f in reading.facts}
    assert facts["revenue", 2023].value == 2400e6 and facts["revenue", 2022].value == 2200e6
    assert facts["capex", 2023].value == 130e6
    assert facts["total_assets", 2023].page == 2
    x0, y0, x1, y1 = facts["total_assets", 2023].box
    assert 390 < x0 < x1 <= 431 and 0 < y0 < y1 < 842


def test_french_report():
    reading = read(Document(report(FR, unit="(En millions de dirhams)", french=True)), 2023, french=True)
    facts = {(f.field, f.year): f.value for f in reading.facts}
    assert facts["total_assets", 2023] == pytest.approx(9724.1e6)
    assert facts["inventories", 2022] == pytest.approx(2694.1e6)
    assert facts["long_term_debt", 2023] == pytest.approx(579e6)
    assert reading.judged()["total_assets", 2023].accepted


def test_a_file_without_statements_gives_nothing():
    reading = read(Document(report({"income": ("OUR HISTORY", EN["income"][1][:2])})), 2023)
    assert reading.facts == [] and len(reading.notes) == 4
