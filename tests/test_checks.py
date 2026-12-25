from samples import EN, report

from mizania.analyse import read
from mizania.check.decide import compare
from mizania.documents.pages import Document


def judged(**kw):
    return read(Document(report(**kw)), kw.get("years", (2023, 2022))[0]).judged()


def swap(statement, label, new):
    return lambda s, name, values: new if (s, name) == (statement, label) else values


def test_a_clean_report_is_accepted():
    verdicts = judged()
    assert len(verdicts) > 50
    refused = {k for k, v in verdicts.items() if not v.accepted}
    assert not refused, refused


def test_a_wrong_digit_is_never_accepted():
    for statement, rows in (("balance", EN["balance"][1]), ("cash_flow", EN["cash_flow"][1])):
        for label, values in rows:
            if values is None:
                continue
            wrong = values[0] + (9 if values[0] > 0 else -9)
            verdicts = judged(change=swap(statement, label, (wrong, values[1])))
            for (name, year), v in verdicts.items():
                if year == 2023 and v.fact.label == label and name not in ("net_income_cash_flow",):
                    assert not v.accepted or abs(v.fact.value - wrong * 1e6) > 1, (label, name, v.witnesses)


def test_two_units_in_one_report_are_noticed():
    thousand = {s: (t, [(x, tuple(n * 1000 for n in v) if v and s == "cash_flow" else v) for x, v in rows]) for s, (t, rows) in EN.items()}
    verdicts = judged(statements=thousand)
    assert not verdicts["net_income_cash_flow", 2023].accepted and not verdicts["total_assets", 2023].accepted


def test_missing_unit_stops_everything():
    assert not any(v.accepted for v in judged(unit="").values())


def test_next_report_confirms_or_contradicts():
    first = judged()
    later = {s: (t, [(x, (v[0], v[0]) if v else v) for x, v in rows]) for s, (t, rows) in EN.items()}
    second = judged(statements=later, years=(2024, 2023))
    compare(first, second, 1e6)
    assert first["goodwill", 2023].accepted and "same figure in the next report" in first["goodwill", 2023].witnesses
    shifted = {s: (t, [(x, (v[0], v[0] * 1.31) if v else v) for x, v in rows]) for s, (t, rows) in EN.items()}
    first, second = judged(), judged(statements=shifted, years=(2024, 2023))
    compare(first, second, 1e6)
    assert not any(v.accepted for (_, y), v in first.items() if y == 2023)


def test_luck_is_not_a_witness():
    from mizania.check.sums import _match

    assert _match(100, [40, 60], [2], 0, False, False) == 2
    assert _match(-20, [40, 60], [2], 0, False, False) == 0                  # 40 - 60: printed signs are respected
    assert _match(-20.0 * 10, [400, 600], [2], 0, True, False) == 2          # an income statement prints costs without a sign
    assert _match(500, [500, 70, 70], [3], 0, True, False) == 0              # 500 + 70 - 70 says nothing about 70


def test_total_equity_never_adds_up_with_the_liabilities():
    verdicts = judged(change=swap("balance", "Total stockholders' equity", (1625, 735)))
    assert not verdicts["equity_total", 2023].accepted


def test_columns_moved_by_a_year_are_noticed():
    first = judged(years=(2023, 2022))
    second = judged(years=(2024, 2023))                                      # same figures under other years
    compare(first, second, 1e6)
    assert not any(v.accepted for (_, y), v in first.items() if y == 2023)
