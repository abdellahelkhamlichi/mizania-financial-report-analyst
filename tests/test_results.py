"""The published results are in the repository. These tests keep the claims of the README attached to them."""

import json

import pandas as pd

from mizania.config import EVIDENCE, ROOT


def load(name):
    return json.loads((EVIDENCE / name).read_text())


def test_the_two_blind_tests_are_kept_as_they_were():
    first, second = load("first_test/summary.json"), load("second_test/summary.json")
    assert first["gold"]["outcomes"]["SILENT ERROR"] == 4 and first["gold"]["accepted"] == 473
    assert second["gold"]["outcomes"]["SILENT ERROR"] == 2 and second["gold"]["accepted"] == 407


def test_design_test_and_fresh_companies_never_mix():
    r = pd.read_csv(ROOT / "data" / "reports.csv")
    sets = {g: set(x.company) for g, x in r.groupby("set")}
    assert not sets["design"] & sets["test"] and not (sets["design"] | sets["test"]) & sets["fresh"]


def test_the_bankruptcy_file_is_read_with_its_repair():
    held = load("final/distress.json")["identities"]
    assert all(v["as published"] < 0.6 and v["repaired"] > 0.999 for v in held.values())


def test_the_page_is_built_from_the_evidence():
    from mizania.site.build import data

    d = data()
    assert d["score"] == int(pd.read_csv(EVIDENCE / "final" / "financebench_computed.csv").right.sum())
    assert len(d["questions"]) == 50 and len(d["companies"]) == 32
