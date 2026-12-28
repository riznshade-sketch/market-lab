"""Gap-down bounce test on the candles breakout.py already downloaded (intraday.db).

Fixed before testing: a stock opens 2% or more below the previous day's last close (worse than
20% is skipped as a likely split), buy the 09:30 open, sell the 15:15 open, 0.15% cost.
Pass = average trade above zero in BOTH halves AND above at least 95% of 300 random trials
(random stock, same day, same times).
"""
import sqlite3
from pathlib import Path

import numpy as np

SPLIT, COST, TRIALS = "2024-07-01", 0.0015, 300

db = sqlite3.connect((Path(__file__).with_name("intraday.db")).as_uri() + "?mode=ro", uri=True)
days = {}  # ticker -> {day: {time: (open, close)}}
for ticker, day, at, o, c in db.execute("select ticker, day, at, open, close from candles"):
    days.setdefault(ticker, {}).setdefault(day, {})[at] = (o, c)

pools, trades = {}, []  # pools: day -> every stock's return that day; trades: (day, return)
for stock in days.values():
    previous = None
    for day in sorted(stock):
        bars = stock[day]
        if "09:30" in bars and "15:15" in bars:
            result = bars["15:15"][0] / bars["09:30"][0] - 1 - COST
            pools.setdefault(day, []).append(result)
            if previous and "09:15" in bars and -0.20 < bars["09:15"][0] / previous - 1 <= -0.02:
                trades.append((day, result))
        previous = bars[max(bars)][1]
if not trades:
    raise SystemExit("No trades found.")

real = np.array([r for _, r in trades])
halves = [np.array([r for d, r in trades if (d >= SPLIT) == late]) for late in (False, True)]
rng = np.random.default_rng(0)
randoms = np.array([np.mean([rng.choice(pools[d]) for d, _ in trades]) for _ in range(TRIALS)])
beat = (real.mean() > randoms).mean()

print(f"Trades: {len(real):,} on {len({d for d, _ in trades}):,} different days   won: {(real > 0).mean():.1%}")
print(f"Average trade after cost: {real.mean():+.3%}   before cost: {real.mean() + COST:+.3%}")
for label, h in zip(("2022 to Jun 2024", "Jul 2024 to 2026"), halves):
    print(f"  {label}: {len(h):,} trades, average {h.mean() if len(h) else float('nan'):+.3%}")
print(f"Random stock average: {randoms.mean():+.3%}   strategy beat {beat:.0%} of {TRIALS} trials")
print("RESULT:", "PASS" if all(len(h) and h.mean() > 0 for h in halves) and beat >= 0.95 else "FAIL")