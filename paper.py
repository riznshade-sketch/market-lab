import sqlite3
import sys
from datetime import datetime

import pandas as pd

DB_FILE = "market.db"
TOP_N = 5
LOOKBACK = 4


def connect():
    conn = sqlite3.connect(DB_FILE)
    conn.execute("""CREATE TABLE IF NOT EXISTS paper_picks (
        signal_month TEXT, lookback INTEGER, ticker TEXT,
        signal_date TEXT, entry_date TEXT, entry_price REAL,
        exit_date TEXT, exit_price REAL, recorded_at TEXT,
        PRIMARY KEY (signal_month, lookback, ticker))""")
    return conn


def load_prices(conn):
    px = pd.read_sql_query("SELECT date, ticker, adj_close FROM prices", conn)
    px["date"] = pd.to_datetime(px["date"])
    return px.pivot(index="date", columns="ticker", values="adj_close").sort_index()


def record(conn, wide):
    months = wide.index.to_period("M")
    this = months.max()
    signal_month = this - 1          # last month that is fully finished
    key = str(signal_month)
    done = conn.execute("SELECT COUNT(*) FROM paper_picks WHERE signal_month=? AND lookback=?",
                        (key, LOOKBACK)).fetchone()[0]
    if done:
        print("Already recorded:", key)
        return
    upto = wide[months <= signal_month]   # only data up to the month-end: no peeking
    monthly = upto.groupby(upto.index.to_period("M")).last()
    if len(monthly) <= LOOKBACK:
        print("Not enough history yet.")
        return
    change = monthly.pct_change(LOOKBACK, fill_method=None).iloc[-1].dropna()
    picks = change.sort_values().head(TOP_N)
    signal_date = upto.index.max()
    entry_date = wide.index[months == this].min()   # first trading day after the month-end
    now = datetime.now().isoformat(timespec="seconds")
    for t in picks.index:
        price = wide.loc[entry_date, t]
        if pd.isna(price):
            print("No price on", entry_date.date(), "for", t, "- skipped")
            continue
        conn.execute("INSERT INTO paper_picks VALUES (?,?,?,?,?,?,NULL,NULL,?)",
                     (key, LOOKBACK, t, signal_date.date().isoformat(),
                      entry_date.date().isoformat(), float(price), now))
    conn.commit()
    print("Recorded", key, ":", ", ".join(picks.index))


def settle(conn, wide):
    open_rows = conn.execute("""SELECT signal_month, lookback, ticker FROM paper_picks
                                WHERE exit_price IS NULL""").fetchall()
    for sm, lb, t in open_rows:
        exit_period = pd.Period(sm, "M") + 2    # hold one month, sell on the next month's first day
        days = wide.index[wide.index.to_period("M") == exit_period]
        if len(days) == 0 or pd.isna(wide.loc[days.min(), t]):
            continue
        conn.execute("""UPDATE paper_picks SET exit_date=?, exit_price=?
                        WHERE signal_month=? AND lookback=? AND ticker=?""",
                     (days.min().date().isoformat(), float(wide.loc[days.min(), t]), sm, lb, t))
    conn.commit()


def report(conn, wide):
    df = pd.read_sql_query("SELECT * FROM paper_picks ORDER BY signal_month, ticker", conn)
    if df.empty:
        print("No picks recorded yet.")
        return
    for (sm, lb), g in df.groupby(["signal_month", "lookback"]):
        line = f"{sm} | picks: {', '.join(g['ticker'])} | bought {g['entry_date'].iloc[0]}"
        if g["exit_price"].isna().any():
            print(line, "| still open")
            continue
        ret = (g["exit_price"] / g["entry_price"] - 1).mean() * 100
        a = wide.loc[pd.Timestamp(g["entry_date"].iloc[0])]
        b = wide.loc[pd.Timestamp(g["exit_date"].iloc[0])]
        bench = (b / a - 1).dropna().mean() * 100
        print(line, f"| sold {g['exit_date'].iloc[0]} | picks {ret:+.1f}% | all stocks {bench:+.1f}%"
              f" | recorded {g['recorded_at'].iloc[0]}")
    print("Before costs and tax. A record made long after the buy date is weaker evidence.")


if __name__ == "__main__":
    conn = connect()
    wide = load_prices(conn)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd in ("record", "all"):
        record(conn, wide)
    if cmd in ("settle", "all"):
        settle(conn, wide)
    if cmd in ("report", "all"):
        report(conn, wide)
    conn.close()
