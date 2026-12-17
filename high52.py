"""52-week-high test: each month buy the 5 stocks trading closest to their own recent high.

Uses the prices already saved in market.db (the same 30 large Indian stocks as reversal list 1),
so it needs no internet. Judged the same way as verdict.py.

RULES (fixed before any result was seen - do not change after running):
- SCORE: today's price divided by the highest price of the last N trading days (1.0 = at the high).
- WINDOWS N: 63, 126, 189 and 252 trading days (about 3, 6, 9 and 12 months), each tested separately.
- Each month-end: rank the stocks by score, hold the top 5 equal-weight, trade one day AFTER the month-end.
- TIES: several stocks can sit exactly at their high on the same day; ties are broken by the order
  of the stock names (A to Z), so exactly 5 stocks are always held. (Found while testing on fake data,
  before any real result was seen.)
- COST: 0.3% of every rupee traded.
- BENCHMARK: all stocks in the list, equal-weight, same dates.
- A window PASSES if ALL are true: beats the benchmark over the full period AND in the first half
  AND in the second half (yearly return after costs), AND random 5-stock portfolios beat it
  in fewer than 5% of 300 trials.
- The idea is "promising" only if at least 3 of the 4 windows pass.
- Even if promising: survivorship bias helps this idea (today's survivors tend to be near highs), so it
  must then be repeated on a different stock list before any trust. If it fails there, it is rejected.
"""
import sqlite3

import numpy as np
import pandas as pd

DB_FILE = "market.db"
WINDOWS = [63, 126, 189, 252]
TOP_N = 5
COST = 0.003
TRIALS = 300
MAX_RANDOM_BEAT = 5
MIN_PASSES = 3
MAX_MISSING = 0.05


def yearly(x):  # same formula as verdict.py
    return ((1 + x).prod() ** (12 / len(x)) - 1) * 100


def load_prices(db=DB_FILE):
    conn = sqlite3.connect(db)
    try:
        px = pd.read_sql_query("SELECT date, ticker, adj_close FROM prices", conn)
    finally:
        conn.close()
    px["date"] = pd.to_datetime(px["date"])
    wide = px.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    return wide.loc[:, wide.isna().mean() < MAX_MISSING].ffill()


def high_check(prices):
    idx = prices.index
    month = idx.to_period("M")
    pos = pd.Series(range(len(idx)), index=idx)
    last_pos = pos.groupby(month).last()
    entry_pos = (last_pos + 1).clip(upper=len(idx) - 1)  # trade one day after the month-end
    entry = prices.iloc[entry_pos.values].copy()
    entry.index = last_pos.index
    nxt = entry.pct_change(fill_method=None).shift(-1)

    rng = np.random.default_rng(0)
    passed = 0
    for N in WINDOWS:
        score = (prices / prices.rolling(N, min_periods=N).max()).groupby(month).last()
        ok = score.dropna(how="all").index.intersection(nxt.dropna(how="all").index)
        s, r = score.loc[ok], nxt.loc[ok]
        vals = r.fillna(0).values
        avail = (s.notna() & r.notna()).values

        def net_ret(W):
            gross = (W * vals).sum(axis=1)
            turn = np.abs(np.diff(W, axis=0, prepend=0)).sum(axis=1)
            return pd.Series(gross - turn * COST, index=ok)

        pick = (s.where(avail).rank(axis=1, ascending=False, method="first") <= TOP_N).astype(float)
        net = net_ret(pick.div(pick.sum(axis=1), axis=0).fillna(0).values)
        bench = pd.Series(r.mean(axis=1).values, index=ok)
        h = len(net) // 2

        rand = []
        for _ in range(TRIALS):
            Wr = np.zeros_like(vals)
            for i in range(len(vals)):
                cols = np.flatnonzero(avail[i])
                if len(cols) >= TOP_N:
                    Wr[i, rng.choice(cols, size=TOP_N, replace=False)] = 1.0 / TOP_N
            rand.append(yearly(net_ret(Wr)))
        rand_beat = (np.array(rand) >= yearly(net)).mean() * 100

        okay = bool(yearly(net) > yearly(bench) and yearly(net.iloc[:h]) > yearly(bench.iloc[:h])
                    and yearly(net.iloc[h:]) > yearly(bench.iloc[h:]) and rand_beat < MAX_RANDOM_BEAT)
        passed += int(okay)
        print(f"window {N} days | full: {yearly(net):.1f}% vs {yearly(bench):.1f}%"
              f" | half 1: {yearly(net.iloc[:h]):.1f} vs {yearly(bench.iloc[:h]):.1f}"
              f" | half 2: {yearly(net.iloc[h:]):.1f} vs {yearly(bench.iloc[h:]):.1f}"
              f" | random picks beat it in {rand_beat:.0f}% of trials | {'PASS' if okay else 'fail'}")
    print(f">>> passed {passed} of {len(WINDOWS)} | promising: {passed >= MIN_PASSES}")
    return passed


if __name__ == "__main__":
    prices = load_prices()
    print(f"{prices.shape[1]} stocks, {prices.index[0].date()} to {prices.index[-1].date()}")
    high_check(prices)