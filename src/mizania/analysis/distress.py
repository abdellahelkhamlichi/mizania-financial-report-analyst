"""Financial distress: Altman's Z'' and a model trained on 8,262 American companies, with ratios an annual report can give.

The public file needs two repairs, both proved by accounting identities (see `repair`):
its columns carry no names (X1 to X18), and the decimal point is lost in every amount that had exactly three decimals.
"""

from __future__ import annotations

import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from mizania.config import EVIDENCE, ROOT, settings
from mizania.source import fetch

COLUMNS = {
    "X1": "current_assets", "X2": "total_assets", "X3": "cost_of_revenue", "X4": "long_term_debt", "X5": "depreciation", "X6": "ebit", "X7": "ebitda",
    "X8": "gross_profit", "X9": "inventories", "X10": "current_liabilities", "X11": "net_income", "X12": "retained_earnings", "X13": "receivables",
    "X14": "revenue", "X15": "market_value", "X16": "total_liabilities", "X17": "net_sales", "X18": "operating_expenses"}
IDENTITIES = {
    "revenue - cost of revenue = gross profit": lambda d: d.revenue - d.cost_of_revenue - d.gross_profit,
    "EBITDA - depreciation = EBIT": lambda d: d.ebitda - d.depreciation - d.ebit,
    "net sales - operating expenses = EBITDA": lambda d: d.net_sales - d.operating_expenses - d.ebitda}
RATIOS = ["working_capital_ta", "retained_ta", "ebit_ta", "equity_tl", "net_income_ta", "debt_ta", "sales_ta", "current_ratio", "cash_flow_tl", "log_assets",
          "receivables_days", "inventory_days"]
FEATURES = [*RATIOS, *(f"d_{r}" for r in ("working_capital_ta", "ebit_ta", "equity_tl", "net_income_ta", "log_assets", "sales_ta"))]


def repair(path: Path, last_year: int | None = None) -> tuple[pd.DataFrame, dict]:
    """Read the file as text. '511267' was 511.267 million: an amount without a decimal point is divided by 1,000."""
    raw = pd.read_csv(path, dtype=str)
    if last_year:
        raw = raw[raw.fyear.astype(float) <= last_year]
    names = {k: v for k, v in COLUMNS.items()}
    broken = raw[list(names)].astype(float).rename(columns=names)
    fixed = raw[list(names)].apply(lambda c: c.astype(float) / np.where(c.str.contains(".", regex=False), 1, 1000)).rename(columns=names)
    held = {}
    for title, gap in IDENTITIES.items():
        held[title] = {k: round(float((gap(d).abs() <= 0.002 * d.revenue.abs() + 0.01).mean()), 4) for k, d in (("as published", broken), ("repaired", fixed))}
    fixed["company"], fixed["year"] = raw.company_name, raw.fyear.astype(float).astype(int)
    fixed["failed"] = raw.status_label.eq("failed")
    return fixed.sort_values(["company", "year"]).reset_index(drop=True), held


def ratios(d: pd.DataFrame) -> pd.DataFrame:
    """Everything here can be computed from the figures read in an annual report."""
    ta, tl, sales = d.total_assets.clip(lower=1e-3), d.total_liabilities.clip(lower=1e-3), d.revenue.clip(lower=1e-3)
    out = pd.DataFrame({
        "working_capital_ta": (d.current_assets - d.current_liabilities) / ta, "retained_ta": d.retained_earnings / ta, "ebit_ta": d.ebit / ta,
        "equity_tl": (ta - tl) / tl, "net_income_ta": d.net_income / ta, "debt_ta": d.long_term_debt / ta, "sales_ta": d.revenue / ta,
        "current_ratio": d.current_assets / d.current_liabilities.clip(lower=1e-3), "cash_flow_tl": (d.net_income + d.depreciation) / tl,
        "log_assets": np.log(ta), "receivables_days": 365 * d.receivables / sales, "inventory_days": 365 * d.inventories / sales}, index=d.index)
    return out


def altman(r: pd.DataFrame) -> pd.Series:
    """Z'' (Altman, 1995): made for private and non-manufacturing companies. Above 2.60 safe, below 1.10 in danger."""
    return 6.56 * r.working_capital_ta + 3.26 * r.retained_ta + 6.72 * r.ebit_ta + 1.05 * r.equity_tl


def panel(d: pd.DataFrame) -> pd.DataFrame:
    """One row per company and year. The label in the file is the same for every year of a company; what we predict is failure in the year
    that follows, so only the last fiscal year of a failed company counts as 1."""
    r = ratios(d)
    z = altman(r)
    low, high = r.quantile(0.01), r.quantile(0.99)
    before = r.groupby(d.company).shift(1)
    gap = d.groupby("company").year.diff().eq(1)
    for name in FEATURES[len(RATIOS):]:
        base = name[2:]
        r[name] = (r[base] - before[base]).where(gap).clip(-(high - low)[base], (high - low)[base])
    last = ~d.duplicated("company", keep="last")
    return pd.concat([r, pd.DataFrame({"z": z, "company": d.company, "year": d.year, "y": (last & d.failed).astype(int)})], axis=1)


def fit(p: pd.DataFrame):
    """Logistic regression and gradient boosting, tuned on the validation years, then turned into probabilities on those same years."""
    import lightgbm as lgb
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import QuantileTransformer

    cut = settings()["distress"]
    train, valid = p[p.year <= cut["train_until"]], p[(p.year > cut["train_until"]) & (p.year <= cut["valid_until"])]
    simple = make_pipeline(QuantileTransformer(output_distribution="normal", random_state=0), LogisticRegression(C=0.1, max_iter=2000))
    simple.fit(train[RATIOS], train.y)
    best = None
    for leaves in (7, 15, 31):
        for smallest in (100, 400):
            model = lgb.train({"objective": "binary", "learning_rate": 0.03, "num_leaves": leaves, "min_data_in_leaf": smallest, "feature_fraction": 0.7,
                               "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 5, "verbose": -1, "seed": 0, "deterministic": True,
                               "metric": "average_precision"},
                              lgb.Dataset(train[FEATURES], train.y), 1500, valid_sets=[lgb.Dataset(valid[FEATURES], valid.y)],
                              callbacks=[lgb.early_stopping(80, verbose=False)])
            score = model.best_score["valid_0"]["average_precision"]
            if best is None or score > best[0]:
                best = (score, model, {"num_leaves": leaves, "min_data_in_leaf": smallest, "rounds": model.best_iteration})
    _, booster, chosen = best
    logit = _logit(booster.predict(valid[FEATURES]))
    scale = LogisticRegression(C=1e6).fit(logit.reshape(-1, 1), valid.y)
    return {"simple": simple, "booster": booster, "scale": (float(scale.coef_[0, 0]), float(scale.intercept_[0])), "chosen": chosen}


def _logit(p):
    p = np.clip(p, 1e-9, 1 - 1e-9)
    return np.log(p / (1 - p))


def predict(model: dict, r: pd.DataFrame) -> np.ndarray:
    a, b = model["scale"]
    return 1 / (1 + np.exp(-(a * _logit(model["booster"].predict(r[FEATURES])) + b)))


def measure(y: np.ndarray, risk: np.ndarray) -> dict:
    from sklearn.metrics import average_precision_score, roc_auc_score

    order = np.argsort(-risk)
    top = order[: max(1, len(order) // 20)]
    return {"auc": float(roc_auc_score(y, risk)), "average_precision": float(average_precision_score(y, risk)), 
            "found_in_top_5pct": float(y[top].sum() / y.sum())}


def study(test: bool = True) -> dict:
    cut = settings()["distress"]
    d, held = repair(fetch("bankruptcy")["american_bankruptcy_dataset.csv"], None if test else cut["valid_until"])
    p = panel(d)
    if not test:                                                     # without the test years, the last year of a company is not known to be the last
        p = p[p.year < cut["valid_until"]]
    model = fit(p)
    groups = {"validation": p[(p.year > cut["train_until"]) & (p.year <= cut["valid_until"])]}
    if test:
        groups["test"] = p[p.year > cut["valid_until"]]
    out = {"identities": held, "rows": len(p), "companies": int(p.company.nunique()), "failures": int(p.y.sum()), "chosen": model["chosen"]}
    for name, g in groups.items():
        y = g.y.to_numpy()
        risks = {"Altman Z''": -g.z.to_numpy(), "logistic regression": model["simple"].predict_proba(g[RATIOS])[:, 1], "gradient boosting": predict(model, g)}
        out[name] = {"rows": len(g), "failures": int(y.sum()), **{k: measure(y, v) for k, v in risks.items()}}
        risk = risks["gradient boosting"]
        out[name]["mean_probability"], out[name]["observed_rate"] = float(risk.mean()), float(y.mean())
        rng = np.random.default_rng(0)
        firms = g.company.astype("category").cat.codes.to_numpy()
        gaps = []
        for _ in range(300):
            weight = np.bincount(rng.integers(0, firms.max() + 1, firms.max() + 1), minlength=firms.max() + 1)[firms]
            k = np.repeat(np.arange(len(y)), weight)
            gaps.append(measure(y[k], risk[k])["auc"] - measure(y[k], risks["Altman Z''"][k])["auc"])
        out[name]["auc_gain_over_altman"] = [round(float(q), 4) for q in np.quantile(gaps, [0.025, 0.5, 0.975])]
    if test:
        folder = ROOT / "artifacts" / "models"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "distress.pkl").write_bytes(pickle.dumps({"booster": model["booster"].model_to_string(), "scale": model["scale"]}))
        (EVIDENCE / "final").mkdir(parents=True, exist_ok=True)
        (EVIDENCE / "final" / "distress.json").write_text(json.dumps(out, indent=1))
    return out
