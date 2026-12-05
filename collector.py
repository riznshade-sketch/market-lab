import sys
import time
import sqlite3
from datetime import datetime

import pandas as pd
import yfinance as yf

DB_FILE = "market.db"

TICKERS = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
    "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "LT.NS", "AXISBANK.NS", "ASIANPAINT.NS", "MARUTI.NS", "SUNPHARMA.NS",
    "TITAN.NS", "ULTRACEMCO.NS", "NESTLEIND.NS", "WIPRO.NS", "HCLTECH.NS",
    "BAJFINANCE.NS", "M&M.NS", "NTPC.NS", "POWERGRID.NS", "ONGC.NS",
    "TATASTEEL.NS", "COALINDIA.NS", "TECHM.NS", "DRREDDY.NS", "CIPLA.NS",
]


def setup(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS prices (
        date TEXT, ticker TEXT,
        open REAL, high REAL, low REAL, close REAL, adj_close REAL, volume REAL,
        PRIMARY KEY (date, ticker))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS universe_log (
        date TEXT, ticker TEXT,
        PRIMARY KEY (date, ticker))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS runs (
        run_time TEXT, tickers_ok INTEGER, tickers_failed TEXT, rows_written INTEGER)""")
    conn.commit()


def fetch(ticker, period):
    df = yf.Ticker(ticker).history(period=period, interval="1d", auto_adjust=False)
    if df is None or df.empty:
        return []
    dates = df.index.strftime("%Y-%m-%d")
    adj = df["Adj Close"] if "Adj Close" in df.columns else df["Close"]
    rows = []
    for i in range(len(df)):
        rows.append((
            dates[i], ticker,
            float(df["Open"].iloc[i]), float(df["High"].iloc[i]),
            float(df["Low"].iloc[i]), float(df["Close"].iloc[i]),
            float(adj.iloc[i]), float(df["Volume"].iloc[i]),
        ))
    return rows


def collect(period="1mo"):
    conn = sqlite3.connect(DB_FILE)
    setup(conn)
    today = datetime.now().strftime("%Y-%m-%d")
    ok, failed, written = 0, [], 0

    for t in TICKERS:
        conn.execute("INSERT OR REPLACE INTO universe_log VALUES (?, ?)", (today, t))
        try:
            rows = fetch(t, period)
        except Exception as e:
            rows = []
            print("error for", t, ":", e)
        if rows:
            conn.executemany("INSERT OR REPLACE INTO prices VALUES (?,?,?,?,?,?,?,?)", rows)
            ok += 1
            written += len(rows)
        else:
            failed.append(t)
        time.sleep(0.5)

    conn.execute("INSERT INTO runs VALUES (?, ?, ?, ?)",
                 (datetime.now().isoformat(timespec="seconds"), ok, ",".join(failed), written))
    conn.commit()
    conn.close()
    print("done | tickers ok:", ok, "| failed:", failed, "| rows written:", written)


def status():
    conn = sqlite3.connect(DB_FILE)
    setup(conn)
    n, first, last, k = conn.execute(
        "SELECT COUNT(*), MIN(date), MAX(date), COUNT(DISTINCT ticker) FROM prices").fetchone()
    print("price rows:", n, "| tickers:", k, "| from", first, "to", last)
    print("days logged in universe_log:",
          conn.execute("SELECT COUNT(DISTINCT date) FROM universe_log").fetchone()[0])
    print("last 3 runs:")
    for r in conn.execute("SELECT * FROM runs ORDER BY run_time DESC LIMIT 3"):
        print(" ", r)
    conn.close()


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "1mo"
    if arg == "status":
        status()
    else:
        collect(arg)