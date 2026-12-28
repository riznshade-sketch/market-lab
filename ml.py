"""Can a model pick next month's 5 best stocks? Development stage: data before 2024 only.

Signal at month-end, buy first trading day of the next month, sell first day of the month after.
"""
import sqlite3

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

LOCK = "2024-01-01"  # nothing on or after this date is even loaded
TEST_FROM, TOP, COST = "2019-01", 5, 0.003  # cost: assumed, per stock replaced

MODELS = {
    **{f"ridge alpha={a}": (lambda a=a: Ridge(alpha=a)) for a in (1, 10, 100)},
    **{f"boosted trees depth={d}": (lambda d=d: HistGradientBoostingRegressor(
        max_depth=d, learning_rate=0.03, max_iter=100, min_samples_leaf=50, random_state=0))
       for d in (1, 2, 3)},
}


def load():
    conn = sqlite3.connect("market.db")
    px = pd.read_sql_query("SELECT date, ticker, adj_close, volume FROM prices WHERE date < ?",
                           conn, params=(LOCK,), parse_dates=["date"])
    conn.close()
    return (px.pivot(index="date", columns="ticker", values="adj_close").sort_index(),
            px.pivot(index="date", columns="ticker", values="volume").sort_index())


def build(close, volume):
    month = close.index.to_period("M")
    end = close.groupby(month).last()
    buy = close.groupby(month).first()
    daily = close.pct_change(fill_method=None)
    traded = volume.groupby(month).mean()
    features = {
        "ret_1m": end.pct_change(1, fill_method=None),
        "ret_4m": end.pct_change(4, fill_method=None),
        "ret_12m": end.pct_change(12, fill_method=None),
        "volatility": daily.groupby(month).std(),
        "volume_change": traded / traded.rolling(6).mean() - 1,
        "from_high": end / close.rolling(250).max().groupby(month).last() - 1,
    }
    # each feature becomes the stock's rank among all stocks that month
    data = pd.DataFrame({k: v.rank(axis=1, pct=True).stack() for k, v in features.items()})
    forward = buy.shift(-2) / buy.shift(-1) - 1
    forward = forward.iloc[:-2]  # the last two months have no finished result
    data["forward"] = forward.stack()
    data["target"] = data["forward"] - data.groupby(level=0)["forward"].transform("mean")
    data.index.names = ["month", "ticker"]
    return data.dropna()


def scores(data, make):
    """Walk forward: for each month, train only on results already known by then."""
    cols = [c for c in data.columns if c not in ("forward", "target")]
    m = data.index.get_level_values("month")
    out = []
    for now in sorted(m[m >= pd.Period(TEST_FROM, "M")].unique()):
        train, test = data[m <= now - 2], data[m == now]
        model = make().fit(train[cols], train["target"])
        out.append(pd.Series(model.predict(test[cols]), index=test.index))
    return pd.concat(out)


def evaluate(data, score):
    """Average monthly return of the top 5, minus costs, minus the average stock."""
    held, rows = set(), []
    for month, s in score.groupby(level="month"):
        picks = set(s.nlargest(TOP).index.get_level_values("ticker"))
        fwd = data.loc[month, "forward"]
        cost = COST * len(picks - held) / TOP
        rows.append(fwd[list(picks)].mean() - cost - fwd.mean())
        held = picks
    return np.array(rows)


if __name__ == "__main__":
    data = build(*load())
    results = {name: evaluate(data, scores(data, make)) for name, make in MODELS.items()}
    m = data.index.get_level_values("month")
    recent = data[m >= pd.Period(TEST_FROM, "M")]
    results["simple rule: 4-month losers"] = evaluate(data, -recent["ret_4m"])
    rng = np.random.default_rng(0)
    luck = [evaluate(data, pd.Series(rng.random(len(recent)), index=recent.index)).mean()
            for _ in range(300)]
    print(f"{len(data):,} examples. Tested month by month from {TEST_FROM}; 2024 onwards locked.\n")
    print("Monthly return above the average stock, after cost:")
    for name, r in results.items():
        half = len(r) // 2
        print(f"  {name:28s} {r.mean():+.2%}   halves {r[:half].mean():+.2%} / {r[half:].mean():+.2%}"
              f"   beats {np.mean(r.mean() > np.array(luck)):.0%} of random   ({len(r)} months)")