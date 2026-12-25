import json

from samples import report

from mizania.analyse import read
from mizania.documents.pages import Document
from mizania.extract.claims import ask, ground
from mizania.llm.client import read_json


class Liar:
    """A model that mixes true figures with every kind of mistake, and obeys instructions printed in the document."""

    name = "liar"

    def complete(self, system, user, schema=None):
        return "Sure! Here is the data:\n" + json.dumps([
            {"field": "revenue", "year": 2023, "label": "Net sales", "printed": "2,400"},
            {"field": "revenue", "year": 2022, "label": "Net sales", "printed": "2,400"},                  # the other column
            {"field": "gross_profit", "year": 2023, "label": "Gross profit", "printed": "909"},            # a wrong digit
            {"field": "operating_income", "year": 2023, "label": "Gross profit", "printed": "900"},        # the wrong row
            {"field": "net_income", "year": 2023, "label": "Net income", "printed": "200,000,000"},        # converted
            {"field": "interest_expense", "year": 2021, "label": "Interest expense", "printed": "30"},     # a year that is not there
            {"field": "ebitda", "year": 2023, "label": "EBITDA", "printed": "390"},                        # computed
        ]) + "\nLet me know if you need anything else."


def test_only_figures_shown_by_the_page_survive():
    reading = read(Document(report()), 2023)
    table = reading.tables["income"]
    claims = ask(Liar(), "income", reading.pages[3].text, table.years)
    facts, refused = ground("income", claims, table, 1e6)
    assert [(f.field, f.year, f.value) for f in facts] == [("revenue", 2023, 2400e6)]
    assert len(refused) == 6 and len({r.reason for r in refused}) >= 4


def test_json_is_found_inside_chatter():
    assert read_json('ok: [{"a": 1,}] bye') == [{"a": 1}]
    assert read_json("I cannot help with that") is None
