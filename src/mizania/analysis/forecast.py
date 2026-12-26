"""Next year's revenue: does a model beat the two free answers, 'the same as this year' and 'the usual growth'?"""

from __future__ import annotations

import json
import pickle

import numpy as np
import pandas as pd

from mizania.analysis.distress import RATIOS, ratios, repair
from mizania.config import EVIDENCE, ROOT, settings
from mizania.source import fetch

FEATURES = [*RATIOS, "growth", "growth_before", "usual_growth", "seen", "gross_margin", "d_gross_margin"]


def panel(d: pd.DataFrame) -> pd.DataFrame:
    """One row per company and year t, with the growth of revenue from t to t+1 as target. Nothing of t+1 enters the features."""
    d = d[d.revenue > 1].copy()                                      # 1 million of sales at least: below, a growth rate means nothing
    by = d.groupby("company")
    follows, continues = by.year.diff().eq(1), by.year.shift(-1).sub(d.year).eq(1)
    size = np.log(d.revenue)
    growth = (size - by.revenue.shift(1).pipe(np.log)).where(follows)
    out = ratios(d)
    out["growth"], out["growth_before"] = growth, growth.groupby(d.company).shift(1)
    out["usual_growth"] = growth.groupby(d.company).transform(lambda g: g.expanding().mean())
    out["seen"] = by.cumcount()
    margin = d.gross_profit / d.revenue
    out["gross_margin"], out["d_gross_margin"] = margin, (margin - margin.groupby(d.company).shift(1)).where(follows)
    out["company"], out["year"], out["revenue"] = d.company, d.year, d.revenue
    out["target"] = (by.revenue.shift(-1).pipe(np.log) - size).where(continues)
    return out.dropna(subset=["target", "growth"])


def _guess(p: pd.DataFrame, shrink: float, centre: float) -> np.ndarray:
    return (centre + shrink * (p.usual_growth - centre)).to_numpy()


def _error(p: pd.DataFrame, growth: np.ndarray) -> dict:
    """Relative error of the amount, not of the growth: this is what a budget suffers from."""
    actual, said = np.exp(p.target.to_numpy()), np.exp(growth)
    gap = np.abs(said / actual - 1)
    return {"median_error": float(np.median(gap)), "mean_error_log": float(np.abs(p.target - growth).mean())}


def study() -> dict:
    import lightgbm as lgb

    cut = settings()["distress"]
    d, _ = repair(fetch("bankruptcy")["american_bankruptcy_dataset.csv"])
    p = panel(d)
    # `year` is t; the answer is known at t+1, so the training stops one year earlier than for the distress model
    train, valid = p[p.year < cut["train_until"]], p[(p.year >= cut["train_until"]) & (p.year < cut["valid_until"])]
    test = p[p.year >= cut["valid_until"]]
    centre = float(train.target.median())
    shrink = min(np.linspace(0, 1, 11), key=lambda s: np.abs(valid.target - _guess(valid, s, centre)).mean())
    models = {}
    for q in (0.05, 0.5, 0.95):
        models[q] = lgb.train({"objective": "quantile", "alpha": q, "learning_rate": 0.03, "num_leaves": 31, "min_data_in_leaf": 200, "feature_fraction": 0.8,
                               "bagging_fraction": 0.8, "bagging_freq": 1, "verbose": -1, "seed": 0, "deterministic": True},
                              lgb.Dataset(train[FEATURES], train.target), 2000, valid_sets=[lgb.Dataset(valid[FEATURES], valid.target)],
                              callbacks=[lgb.early_stopping(80, verbose=False)])
    low, high = (models[q].predict(valid[FEATURES]) for q in (0.05, 0.95))
    n = len(valid)
    width = float(np.quantile(np.maximum(low - valid.target, valid.target - high), min(1.0, np.ceil((n + 1) * 0.9) / n)))        # conformal correction
    out = {"rows": {"train": len(train), "validation": n, "test": len(test)}, "companies_in_test": int(test.company.nunique()), "shrink": float(shrink)}
    middle = models[0.5].predict(test[FEATURES])
    said = {"same as this year": np.zeros(len(test)), "usual growth of the company": test.usual_growth.to_numpy(),
            "usual growth, pulled to the average": _guess(test, shrink, centre), "gradient boosting": middle}
    out["test"] = {k: _error(test, v) for k, v in said.items()}
    lo, hi = (models[q].predict(test[FEATURES]) for q in (0.05, 0.95))
    inside = (test.target >= lo - width) & (test.target <= hi + width)
    out["interval_90"] = {"covered": float(inside.mean()), "median_width": float(np.median(np.exp(hi + width) - np.exp(lo - width))),
                          "by_year": {int(y) + 1: round(float(g.mean()), 3) for y, g in inside.groupby(test.year)}}
    rng = np.random.default_rng(0)
    firms = test.company.astype("category").cat.codes.to_numpy()
    a, b = np.abs(test.target - middle).to_numpy(), np.abs(test.target - said["usual growth, pulled to the average"]).to_numpy()
    total = pd.DataFrame({"f": firms, "a": a, "b": b, "n": 1}).groupby("f").sum().to_numpy()
    gains = []
    for _ in range(1000):
        s = total[rng.integers(0, len(total), len(total))].sum(axis=0)
        gains.append(1 - s[0] / s[1])
    out["gain_over_best_simple"] = [round(float(q), 4) for q in np.quantile(gains, [0.025, 0.5, 0.975])]
    folder = ROOT / "artifacts" / "models"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "forecast.pkl").write_bytes(pickle.dumps({"models": {q: m.model_to_string() for q, m in models.items()}, "width": width,
                                                        "centre": centre, "shrink": float(shrink)}))
    (EVIDENCE / "final" / "forecast.json").write_text(json.dumps(out, indent=1))
    return out
