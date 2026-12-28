"""Opening range breakout test on 15-minute candles from Upstox. Read-only, places no orders.

Fixed before seeing data: buy the next candle's open after a close above the 09:15 candle's
high (entry no later than 14:00), sell at the 15:15 open, 0.15% cost per trade.
Pass = average trade above zero in BOTH halves AND above at least 95% of 300 random trials
(random stock, same day, same entry time, same exit).
"""
import gzip
import json
import sqlite3
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import requests

HERE = Path(__file__).parent
START, END, SPLIT = date(2022, 1, 1), date(2026, 12, 24), "2024-07-01"
COST, TRIALS = 0.0015, 300


def get(url, headers=None):
    for _ in range(4):
        try:
            r = requests.get(url, headers=headers, timeout=60)
        except requests.ConnectionError:
            time.sleep(10)
            continue
        if r.status_code != 429:  # 429 = too many requests
            break
        time.sleep(60)
    else:
        raise SystemExit("Upstox not answering. Wait a few minutes and run again.")
    if r.status_code != 200:
        raise SystemExit(f"Failed, code {r.status_code}: {r.text[:300]}")
    return r


def download(db, tickers):
    token = ""
    for line in (HERE / ".env").read_text(encoding="utf-8-sig").splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "UPSTOX_TOKEN":
            token = value.strip().strip("\"'")
    head = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    listing = get("https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz")
    keys = {i["trading_symbol"]: i["instrument_key"]
            for i in json.loads(gzip.decompress(listing.content))
            if i.get("segment") == "NSE_EQ" and i.get("instrument_type") == "EQ"}
    for n, ticker in enumerate(tickers, 1):
        symbol = ticker.removesuffix(".NS")
        if symbol not in keys:
            print(f"{symbol}: not found on Upstox, skipped")
            continue
        key = keys[symbol].replace("|", "%7C")
        first = START
        while first <= END:  # one request per month is the API's limit
            last = min((first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1), END)
            month = first.strftime("%Y-%m")
            if not db.execute("select 1 from done where ticker=? and month=?", (ticker, month)).fetchone():
                url = f"https://api.upstox.com/v3/historical-candle/{key}/minutes/15/{last}/{first}"
                rows = [(ticker, c[0][:10], c[0][11:16], c[1], c[2], c[4])
                        for c in get(url, head).json()["data"]["candles"]]
                db.executemany("insert or replace into candles values (?,?,?,?,?,?)", rows)
                db.execute("insert into done values (?,?)", (ticker, month))
                db.commit()
                time.sleep(0.2)
            first = last + timedelta(days=1)
        print(f"{n}/{len(tickers)} {symbol} saved", flush=True)


def test(db):
    days = {}  # (day, ticker) -> {time: (open, high, close)}
    for ticker, day, at, o, h, c in db.execute("select * from candles"):
        days.setdefault((day, ticker), {})[at] = (o, h, c)
    exits = {}  # (day, entry time) -> returns of every stock entered then, sold at 15:15
    for (day, _), bars in days.items():
        if "15:15" in bars:
            for at, bar in bars.items():
                if "09:45" <= at <= "14:00":
                    exits.setdefault((day, at), []).append(bars["15:15"][0] / bar[0] - 1 - COST)
    trades = []  # (day, entry time, return after cost)
    for (day, _), bars in days.items():
        if "09:15" not in bars or "15:15" not in bars:
            continue
        times = sorted(bars)
        for signal, entry in zip(times[1:], times[2:]):
            if entry > "14:00":
                break
            if bars[signal][2] > bars["09:15"][1]:
                trades.append((day, entry, bars["15:15"][0] / bars[entry][0] - 1 - COST))
                break
    if not trades:
        raise SystemExit("No trades found.")
    real = np.array([t[2] for t in trades])
    halves = [np.array([t[2] for t in trades if (t[0] >= SPLIT) == late]) for late in (False, True)]
    rng = np.random.default_rng(0)
    pools = [np.array(exits[t[:2]]) for t in trades]
    sizes = np.array([len(p) for p in pools])
    flat, starts = np.concatenate(pools), np.concatenate([[0], np.cumsum(sizes)[:-1]])
    randoms = np.array([flat[starts + rng.integers(sizes)].mean() for _ in range(TRIALS)])
    beat = (real.mean() > randoms).mean()

    print(f"\nTrades: {len(real):,}   won: {(real > 0).mean():.1%}")
    print(f"Average trade after cost: {real.mean():+.3%}   before cost: {real.mean() + COST:+.3%}")
    for label, h in zip(("2022 to Jun 2024", "Jul 2024 to 2026"), halves):
        print(f"  {label}: {len(h):,} trades, average {h.mean() if len(h) else float('nan'):+.3%}")
    print(f"Random stock average: {randoms.mean():+.3%}   strategy beat {beat:.0%} of {TRIALS} trials")
    passed = all(len(h) and h.mean() > 0 for h in halves) and beat >= 0.95
    print("RESULT:", "PASS" if passed else "FAIL")


if __name__ == "__main__":
    db = sqlite3.connect(HERE / "intraday.db")
    db.execute("create table if not exists candles (ticker, day, at, open, high, close, primary key (ticker, day, at))")
    db.execute("create table if not exists done (ticker, month, primary key (ticker, month))")
    tickers = [r[0] for r in sqlite3.connect(HERE / "market.db").execute(
        "select distinct ticker from prices order by ticker")]
    download(db, tickers)
    print(f"\nStock-days saved: {db.execute('select count(*) from (select distinct ticker, day from candles)').fetchone()[0]:,}")
    test(db)