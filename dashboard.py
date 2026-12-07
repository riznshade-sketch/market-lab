import sqlite3
from datetime import date

import pandas as pd
import streamlit as st

DB_FILE = "market.db"

st.set_page_config(page_title="market-lab", layout="wide")
st.title("market-lab: data status")
st.caption("Local page. It only reads your database and cannot place orders.")


def query(sql):
    conn = sqlite3.connect(DB_FILE)
    try:
        return pd.read_sql_query(sql, conn)
    finally:
        conn.close()


try:
    summary = query("""SELECT COUNT(*) AS rows_total, COUNT(DISTINCT ticker) AS tickers,
                       MIN(date) AS first_date, MAX(date) AS last_date FROM prices""")
    days_logged = query("SELECT COUNT(DISTINCT date) AS n FROM universe_log")["n"][0]
    runs = query("SELECT * FROM runs ORDER BY run_time DESC LIMIT 10")
    per_ticker = query("""SELECT ticker, COUNT(*) AS rows_stored, MAX(date) AS latest_date
                          FROM prices GROUP BY ticker ORDER BY ticker""")
except Exception as e:
    st.error("Could not read market.db. Run 'python collector.py 10y' first. Details: " + str(e))
    st.stop()

if summary["rows_total"][0] == 0:
    st.warning("The database is empty. Run 'python collector.py 10y' first.")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Price rows", f"{int(summary['rows_total'][0]):,}")
c2.metric("Stocks", int(summary["tickers"][0]))
c3.metric("Data from", summary["first_date"][0])
c4.metric("Data to", summary["last_date"][0])

last = pd.to_datetime(summary["last_date"][0]).date()
age = (date.today() - last).days
if age <= 3:
    st.success(f"Data is fresh: latest day is {last} ({age} day(s) ago).")
else:
    st.warning(f"Data is {age} days old (latest day {last}). Run 'python collector.py'.")

st.metric("Days recorded in the stock-list log", int(days_logged))

st.subheader("Last runs of the collector")
if len(runs) == 0:
    st.write("No runs recorded yet.")
else:
    runs = runs.rename(columns={"run_time": "When", "tickers_ok": "Stocks OK",
                                "tickers_failed": "Failed", "rows_written": "Rows written"})
    st.dataframe(runs, hide_index=True, width="stretch")
    if runs["Failed"].iloc[0]:
        st.warning("The latest run had failures: " + runs["Failed"].iloc[0])

st.subheader("Each stock")
latest = per_ticker["latest_date"].max()
per_ticker["behind"] = per_ticker["latest_date"] != latest
st.dataframe(per_ticker.rename(columns={"ticker": "Stock", "rows_stored": "Rows",
                                        "latest_date": "Latest day", "behind": "Behind?"}),
             hide_index=True, width="stretch")