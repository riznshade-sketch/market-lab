"""Trend test, Version B: a small mix of four assets, each held only while above its own average.

RULES (fixed before any result was seen - do not change after running):
- ASSETS (all priced in rupees): Nifty 50 index, Gold (GOLDBEES.NS),
  S&P 500 converted to rupees, US dollar (USD-INR rate).
- WINDOWS: 150, 200 and 250 trading days, each tested separately.
- Each asset gets 1/4 of the money while its price is above its own average;
  otherwise its share sits in cash (earns 0).
- Signal is read on the last trading day of each month and used from the next day.
- COST: 0.2% of every rupee moved when the holdings change.
- BENCHMARK: the same 4 assets, always 1/4 each, never in cash.
- Both halves of the history are judged separately.
- A window PASSES if, in BOTH halves, the strategy's worst fall is at least
  5 points smaller than the benchmark's AND its yearly return is no more than
  2 points below the benchmark's.
- Promising only if at least 2 of the 3 windows pass.
- DATA FIX (added 2026-12-14, after the first run showed bad gold prices of about 0.34 on
  2019-12-19 and 2019-12-20 instead of about 33; first version of the fix only looked
  for one bad day and missed this two-day glitch): any close that is below 1/10 or above
  10 times the middle value (median) of the 11 closes around it is a bad print and is
  replaced by the previous day's close. The pass/fail numbers above were NOT changed.
"""
import pandas as pd
from trend import stats

WINDOWS = [150, 200, 250]
COST = 0.002
MAX_DD_GAIN = 0.05
MAX_RETURN_LAG = 0.02
MIN_PASSES = 2


def clean(px):
    bad = (px / px.rolling(11, center=True, min_periods=1).median() - 1).abs().gt(9) | \
          (px / px.rolling(11, center=True, min_periods=1).median()).lt(0.1)
    if bad.any().any():
        print("bad prints replaced:", [(c, d.date()) for c in px for d in px.index[bad[c]]])
    return px.mask(bad).ffill()


def run_mix(px):
    px = clean(px)
    n = px.shape[1]
    ret = px.pct_change().fillna(0)
    month_end = px.index.to_series().groupby(px.index.to_period("M")).transform("max") == px.index
    passes = 0
    for w in WINDOWS:
        sig = (px > px.rolling(w).mean()).astype(float)
        weight = (sig.where(month_end).ffill().shift(1).fillna(0)) / n
        assert (weight.sum(axis=1) <= 1 + 1e-9).all()
        # shortcut: weights are treated as reset daily; only signal changes cost money
        strat = (weight * ret).sum(axis=1) - weight.diff().abs().sum(axis=1).fillna(0) * COST
        bench = ret.mean(axis=1)
        strat, bench = strat.iloc[w + 1:], bench.iloc[w + 1:]
        mid = len(strat) // 2
        ok = True
        print(f"\nAverage over {w} days")
        for name, sl in [("first half", slice(0, mid)), ("second half", slice(mid, None))]:
            sy, sd = stats(strat.iloc[sl])
            by, bd = stats(bench.iloc[sl])
            good = (sd - bd >= MAX_DD_GAIN) and (by - sy <= MAX_RETURN_LAG)
            ok = ok and good
            print(f"  {name}: strategy {sy:+.1%}/yr, worst fall {sd:.0%} | "
                  f"benchmark {by:+.1%}/yr, worst fall {bd:.0%} -> {'ok' if good else 'fail'}")
        print("  =>", "PASS" if ok else "FAIL")
        passes += ok
    print(f"\n{passes} of {len(WINDOWS)} windows passed (need {MIN_PASSES}).")
    print("VERDICT:", "promising" if passes >= MIN_PASSES else "rejected")


if __name__ == "__main__":
    import yfinance as yf
    names = ["^NSEI", "GOLDBEES.NS", "^GSPC", "INR=X"]
    df = yf.download(names, period="max", auto_adjust=True, progress=False)["Close"]
    fx = df["INR=X"].ffill()
    px = pd.DataFrame({
        "Nifty": df["^NSEI"],
        "Gold": df["GOLDBEES.NS"],
        "S&P500 in INR": df["^GSPC"].ffill() * fx,
        "USD": fx,
    }).dropna()
    for c in df.columns:
        print(c, "first day:", df[c].first_valid_index().date())
    print(f"{len(px)} days used, {px.index[0].date()} to {px.index[-1].date()}")
    run_mix(px)