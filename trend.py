"""Trend test: hold the Nifty 50 index only while it is above its own average.

RULES (fixed before any result was seen - do not change after running):
- WINDOWS: the average is taken over 150, 200 and 250 trading days.
- Signal at the end of a day decides the NEXT day (one-day delay).
- Above the average = hold the index. Below = cash (earns 0).
- COST: 0.2% charged every time we switch between hold and cash.
- Both halves of the history are judged separately.
- A window PASSES if, in BOTH halves, the strategy's worst fall is at least
  10 points smaller than buy-and-hold's AND its yearly return is no more
  than 3 points below buy-and-hold's.
- The idea is promising only if at least 2 of the 3 windows pass.
"""
import pandas as pd

TICKER = "^NSEI"
WINDOWS = [150, 200, 250]
COST = 0.002
MAX_DD_GAIN = 0.10
MAX_RETURN_LAG = 0.03
MIN_PASSES = 2


def stats(daily):
    equity = (1 + daily).cumprod()
    years = len(daily) / 252
    yearly = equity.iloc[-1] ** (1 / years) - 1
    worst_fall = (equity / equity.cummax() - 1).min()
    return yearly, worst_fall


def run_trend(close):
    passes = 0
    for w in WINDOWS:
        ret = close.pct_change().fillna(0)
        hold = (close > close.rolling(w).mean()).shift(1).fillna(False).astype(float)
        strat = hold * ret - hold.diff().abs().fillna(0) * COST
        ret, strat = ret.iloc[w + 1:], strat.iloc[w + 1:]
        mid = len(ret) // 2
        ok = True
        print(f"\nAverage over {w} days")
        for name, sl in [("first half", slice(0, mid)), ("second half", slice(mid, None))]:
            sy, sd = stats(strat.iloc[sl])
            by, bd = stats(ret.iloc[sl])
            good = (sd - bd >= MAX_DD_GAIN) and (by - sy <= MAX_RETURN_LAG)
            ok = ok and good
            print(f"  {name}: strategy {sy:+.1%}/yr, worst fall {sd:.0%} | "
                  f"buy-and-hold {by:+.1%}/yr, worst fall {bd:.0%} -> {'ok' if good else 'fail'}")
        print("  =>", "PASS" if ok else "FAIL")
        passes += ok
    print(f"\n{passes} of {len(WINDOWS)} windows passed (need {MIN_PASSES}).")
    print("VERDICT:", "promising" if passes >= MIN_PASSES else "rejected")


if __name__ == "__main__":
    import yfinance as yf
    df = yf.download(TICKER, period="max", auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    close = df["Close"].dropna()
    print(f"{len(close)} days, {close.index[0].date()} to {close.index[-1].date()}")
    run_trend(close)