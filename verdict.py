import numpy as np
import pandas as pd
import yfinance as yf

# ===== RULES: decide these BEFORE looking at any result =====
LOOKBACKS = [1, 2, 3, 4]   # months of past performance used to rank stocks
TOP_N = 5                  # how many stocks to hold
COST = 0.003               # cost per rupee traded (0.3%)
TRIALS = 300               # random portfolios for the luck check
MAX_RANDOM_BEAT = 5        # random picks may beat us in at most this % of trials
MIN_PASSES = 3             # lookbacks that must pass for "promising"
MAX_MISSING = 0.05         # drop stocks with more than 5% missing prices
# =============================================================


def yearly(x):
    return ((1 + x).prod() ** (12 / len(x)) - 1) * 100


def get_prices(tickers, years=10):
    raw = yf.download(tickers, period=f"{years}y", interval="1d",
                      auto_adjust=True, progress=False)
    prices = raw["Close"]
    prices = prices.loc[:, prices.isna().mean() < MAX_MISSING].ffill()
    dropped = [t for t in tickers if t not in prices.columns]
    return prices, dropped


def reversal_check(prices):
    idx = prices.index
    month = idx.to_period("M")
    pos = pd.Series(range(len(idx)), index=idx)
    last_pos = pos.groupby(month).last()
    monthly = prices.groupby(month).last()

    # trade one day AFTER the month-end signal
    entry_pos = (last_pos + 1).clip(upper=len(idx) - 1)
    entry = prices.iloc[entry_pos.values].copy()
    entry.index = last_pos.index
    nxt = entry.pct_change(fill_method=None).shift(-1)

    rng = np.random.default_rng(0)
    passed = 0

    for L in LOOKBACKS:
        score = -monthly.pct_change(L, fill_method=None)
        ok = score.dropna(how="all").index.intersection(nxt.dropna(how="all").index)
        s, r = score.loc[ok], nxt.loc[ok]
        vals = r.fillna(0).values
        avail = (s.notna() & r.notna()).values

        def net_ret(W):
            gross = (W * vals).sum(axis=1)
            turn = np.abs(np.diff(W, axis=0, prepend=0)).sum(axis=1)
            return pd.Series(gross - turn * COST, index=ok)

        rank = s.where(avail).rank(axis=1, ascending=False)
        pick = (rank <= TOP_N).astype(float)
        W = pick.div(pick.sum(axis=1), axis=0).fillna(0).values
        net = net_ret(W)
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

        full = yearly(net) > yearly(bench)
        h1 = yearly(net.iloc[:h]) > yearly(bench.iloc[:h])
        h2 = yearly(net.iloc[h:]) > yearly(bench.iloc[h:])
        okay = bool(full and h1 and h2 and rand_beat < MAX_RANDOM_BEAT)
        passed += int(okay)

        print("lookback", L,
              "| full:", round(yearly(net), 1), "% vs", round(yearly(bench), 1), "%",
              "| half 1:", round(yearly(net.iloc[:h]), 1), "vs", round(yearly(bench.iloc[:h]), 1),
              "| half 2:", round(yearly(net.iloc[h:]), 1), "vs", round(yearly(bench.iloc[h:]), 1),
              "| random picks beat it in", round(rand_beat), "% of trials",
              "| PASS" if okay else "| fail")
    return passed


def run_verdict(tickers, name="list"):
    prices, dropped = get_prices(tickers)
    print("===", name, "===")
    print("stocks kept:", prices.shape[1], "of", len(tickers))
    if dropped:
        print("dropped:", dropped)
    passed = reversal_check(prices)
    print(">>> passed", passed, "of", len(LOOKBACKS), "| promising:", passed >= MIN_PASSES)
    return prices


def show_picks(prices, lookback=4):
    monthly = prices.groupby(prices.index.to_period("M")).last()
    score = -monthly.pct_change(lookback, fill_method=None).iloc[-1]
    picks = score.dropna().sort_values(ascending=False).head(TOP_N)
    print("As of", prices.index[-1].date(), "- biggest losers over", lookback, "months:")
    for t, s in picks.items():
        print(" ", t, round(-s * 100, 1), "%")