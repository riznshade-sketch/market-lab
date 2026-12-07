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


st.subheader("What the reversal strategy would pick now (demonstration only)")
st.caption(
    "Monthly reversal: rank stocks by how much they fell over the chosen number of months and "
    "list the 5 biggest losers. This idea passed on two large Indian stock lists but failed on "
    "mid-sized Indian and US stocks, so it is NOT ready for real money. Not financial advice."
)

lookback = st.selectbox("Months to look back", [1, 2, 3, 4], index=3)

px = query("SELECT date, ticker, adj_close FROM prices")
px["date"] = pd.to_datetime(px["date"])
wide = px.pivot(index="date", columns="ticker", values="adj_close").sort_index()
monthly = wide.groupby(wide.index.to_period("M")).last()

if len(monthly) <= lookback:
    st.warning("Not enough history for this lookback yet.")
else:
    change = monthly.pct_change(lookback, fill_method=None).iloc[-1].dropna()
    picks = change.sort_values().head(5)
    table = pd.DataFrame({
        "Stock": picks.index,
        f"Change over {lookback} months (%)": (picks.values * 100).round(1),
    })
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption(
        f"Based on prices up to {wide.index.max().date()}. The strategy acts on month-end "
        "prices, so a mid-month list is a preview, not an instruction."
    )