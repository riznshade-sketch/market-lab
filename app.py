"""market-lab app, step 5: a side menu with Overview (with an update button), Picks, Paper log, Strategy lab and Options calculator pages.
Run with:  streamlit run app.py
It only reads market.db and cannot place orders. The old dashboard.py is unchanged.
"""
import sqlite3
import subprocess
import sys
from datetime import date

import pandas as pd
import streamlit as st

DB_FILE = "market.db"

st.set_page_config(page_title="market-lab", layout="wide")


def query(sql):
    conn = sqlite3.connect(DB_FILE)
    try:
        return pd.read_sql_query(sql, conn)
    finally:
        conn.close()


def update_data():
    st.session_state["update_result"] = None
    try:
        r = subprocess.run([sys.executable, "collector.py"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600)
        st.session_state["update_result"] = (r.returncode == 0, (r.stdout + r.stderr).strip())
    except Exception as e:  # e.g. timeout or collector.py not found
        st.session_state["update_result"] = (False, str(e))


def overview():
    st.title("Overview")
    st.caption("Is your data up to date? This page only reads your database and cannot place orders.")
    st.button("Update prices now", on_click=update_data,
              help="Runs 'python collector.py' for you. Best after 3:30 PM IST on a trading day. "
                   "A run before the close saves a partly finished day; the next run fixes it.")
    result = st.session_state.get("update_result")
    if result:
        ok, log = result
        (st.success if ok else st.error)("Prices updated." if ok else "The update failed. Details below.")
        with st.expander("What the collector printed"):
            st.code(log or "(nothing)")
    try:
        s = query("""SELECT COUNT(*) AS n, COUNT(DISTINCT ticker) AS tickers,
                     MIN(date) AS first_date, MAX(date) AS last_date FROM prices""").iloc[0]
        runs = query("SELECT * FROM runs ORDER BY run_time DESC LIMIT 10")
        per = query("SELECT ticker, COUNT(*) AS rows_stored, MAX(date) AS latest FROM prices GROUP BY ticker ORDER BY ticker")
    except Exception as e:
        st.error("Could not read market.db. Run 'python collector.py 10y' first. Details: " + str(e))
        return
    if s["n"] == 0:
        st.warning("The database is empty. Run 'python collector.py 10y' first.")
        return

    last = pd.to_datetime(s["last_date"]).date()
    age = (date.today() - last).days
    if age <= 3:
        st.success(f"Your data is up to date. The newest prices are from {last}.")
    else:
        st.warning(f"Your data is {age} days old (newest prices: {last}). "
                   "After 3:30 PM IST on a trading day, run 'python collector.py' in the terminal.")

    c1, c2, c3 = st.columns(3)
    c1.metric("Stocks tracked", int(s["tickers"]), help="How many companies are in your watch list.")
    c2.metric("Price rows saved", f"{int(s['n']):,}", help="One row is one stock on one day.")
    c3.metric("History", f"{s['first_date']} to {s['last_date']}", help="First and last day stored.")

    behind = per[per["latest"] != per["latest"].max()]
    if len(behind):
        st.warning("These stocks are behind the others: " + ", ".join(behind["ticker"]))
    else:
        st.write("All stocks have prices up to the same day.")

    st.subheader("Recent collector runs")
    st.caption("Each time you run 'python collector.py', one line is added here.")
    runs = runs.rename(columns={"run_time": "When", "tickers_ok": "Stocks OK",
                                "tickers_failed": "Failed", "rows_written": "Rows written"})
    st.dataframe(runs, hide_index=True, width="stretch")
    if len(runs) and runs["Failed"].iloc[0]:
        st.warning("The latest run had failures: " + runs["Failed"].iloc[0])

    with st.expander("Details for each stock"):
        st.dataframe(per.rename(columns={"ticker": "Stock", "rows_stored": "Rows", "latest": "Latest day"}),
                     hide_index=True, width="stretch")


def wide_prices():
    px = query("SELECT date, ticker, adj_close FROM prices")
    px["date"] = pd.to_datetime(px["date"])
    return px.pivot(index="date", columns="ticker", values="adj_close").sort_index()


def paper_log():
    st.title("Paper log")
    st.caption("Pretend trades, no real money. Each month the 4-month reversal picks are saved, 'bought' on the "
               "first trading day of the next month, and 'sold' a month later. Run 'python paper.py' after "
               "'python collector.py' on the first trading day of each month to add a month.")
    try:
        df = query("SELECT * FROM paper_picks ORDER BY signal_month, ticker")
    except Exception:
        df = pd.DataFrame()
    if df.empty:
        st.info("Nothing recorded yet. Run 'python paper.py' in the terminal.")
        return
    wide = wide_prices()
    rows = []
    for sm, g in df.groupby("signal_month"):
        entry = pd.Timestamp(g["entry_date"].iloc[0])
        late = (pd.Timestamp(g["recorded_at"].iloc[0][:10]) - entry).days > 3
        row = {"Month": sm, "Picks": ", ".join(g["ticker"].str.replace(".NS", "", regex=False)),
               "Bought": g["entry_date"].iloc[0], "Status": "Still open", "Picks %": None, "All stocks %": None,
               "Note": "Recorded late: only proves the script runs" if late else ""}
        if not g["exit_price"].isna().any():
            exit_ = pd.Timestamp(g["exit_date"].iloc[0])
            row.update({"Status": f"Sold {g['exit_date'].iloc[0]}",
                        "Picks %": round(((g["exit_price"] / g["entry_price"] - 1).mean()) * 100, 1),
                        "All stocks %": round(((wide.loc[exit_] / wide.loc[entry] - 1).dropna().mean()) * 100, 1)})
        rows.append(row)
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("Before costs and tax. 'All stocks' is an equal mix of the whole watch list, the fair comparison. "
               "A few months say very little about whether an idea works.")


def picks():
    st.title("Picks")
    st.warning("Demonstration only. This idea passed on two large Indian stock lists but failed on "
               "mid-sized Indian and US stocks, so it is NOT ready for real money. Not financial advice.")
    st.caption("Monthly reversal: list the 5 stocks that fell the most over the chosen number of months.")
    lookback = st.selectbox("Months to look back", [1, 2, 3, 4], index=3,
                            help="Paper trading uses 4 and it must not be changed after seeing results.")
    wide = wide_prices()
    monthly = wide.groupby(wide.index.to_period("M")).last()
    if len(monthly) <= lookback:
        st.warning("Not enough history for this lookback yet.")
        return
    picks_ = monthly.pct_change(lookback, fill_method=None).iloc[-1].dropna().sort_values().head(5)
    st.dataframe(pd.DataFrame({"Stock": picks_.index,
                               f"Change over {lookback} months (%)": (picks_.values * 100).round(1)}),
                 hide_index=True, width="stretch")
    st.caption(f"Based on prices up to {wide.index.max().date()}. The strategy acts on month-end "
               "prices, so a mid-month list is a preview, not an instruction.")


# Lot sizes in force from 2025-12-30 (from HANDOFF.md research; check the NSE site before relying on them).
LOT = {"Nifty 50": 65, "Bank Nifty": 30, "FinNifty": 60, "Midcap Select": 120}
BUDGET = 1000
BROKERAGE = 20  # Dhan, flat per order; taxes and other charges are NOT included


def options_calc():
    st.title("Options and futures calculator")
    st.warning("Learning tool only, no prices are fetched and nothing is traded. In SEBI's FY26 study about 87.7% of "
               "individual F&O traders lost money, and options caused about 92% of individual losses.")
    kind = st.radio("What do you want to see?", ["Buy a call", "Buy a put", "Sell a call", "Sell a put", "Buy a future"],
                    horizontal=True)
    c1, c2, c3 = st.columns(3)
    index = c1.selectbox("Index", list(LOT))
    lot = LOT[index]
    level = c2.number_input("Index level now", min_value=1.0, value=25000.0, step=100.0)
    if kind == "Buy a future":
        premium, strike = 0.0, level
    else:
        strike = c3.number_input("Strike price", min_value=1.0, value=float(round(level / 100) * 100), step=100.0)
        premium = st.number_input("Premium (price per unit)", min_value=0.0, value=150.0, step=5.0,
                                  help="Price quoted in the option chain. You pay or receive premium x lot size.")
    sign = 1 if kind.startswith("Buy") else -1
    xs = [level * (0.85 + 0.003 * i) for i in range(101)]
    def pnl(x):
        if kind == "Buy a future":
            return (x - level) * lot
        intrinsic = max(x - strike, 0) if "call" in kind else max(strike - x, 0)
        return sign * (intrinsic - premium) * lot
    ys = [pnl(x) - 2 * BROKERAGE for x in xs]  # one order to open, one to close
    cost = premium * lot
    m1, m2, m3 = st.columns(3)
    m1.metric("One lot is", f"{lot} units")
    m2.metric("Premium for one lot" if kind != "Buy a future" else "Contract value", f"₹{(cost if kind != 'Buy a future' else level * lot):,.0f}")
    m3.metric("Your budget", f"₹{BUDGET:,}")
    if kind.startswith("Buy") and kind != "Buy a future" and cost > BUDGET:
        st.error(f"One lot costs ₹{cost:,.0f}, more than your ₹{BUDGET:,} budget. You cannot place this trade.")
    elif kind.startswith("Sell") or kind == "Buy a future":
        st.error("Selling options and trading futures need margin of lakhs of rupees, far above a ₹1,000 budget, "
                 "and selling options can lose many times the premium received.")
    st.line_chart(pd.DataFrame({"Index level at expiry": [round(x) for x in xs], "Profit or loss (₹)": ys}),
                  x="Index level at expiry", y="Profit or loss (₹)")
    st.caption(f"Profit or loss at expiry for one lot, after ₹{2 * BROKERAGE} brokerage for opening and closing. "
               "STT, exchange fees, GST and tax are not included, so real results are lower. "
               f"Worst case on this chart: ₹{min(ys):,.0f}. Best case on this chart: ₹{max(ys):,.0f}.")


# Update this list by hand after every new test (results come from HANDOFF.md).
IDEAS = [
    ("Moving-average crossover", "Buy when a short average of the price rises above a long one, sell when it falls below.",
     "Lost to buy-and-hold in 7 of 8 tests over 5 years", "Rejected"),
    ("Daily machine-learning model", "A model that guesses tomorrow's direction from past prices and volume.",
     "Right 47.9% of the time on new data; always guessing one answer scores 51.8%", "Rejected"),
    ("Monthly momentum", "Buy last months' biggest winners.", "Passed 0 of 12 checks", "Rejected"),
    ("Low volatility", "Buy the calmest stocks.", "Passed 0 of 12 checks", "Rejected"),
    ("Breakout, RSI bounce, Bollinger", "Three common chart rules.", "Passed 0 of 36 checks", "Rejected"),
    ("Trend rule on the Nifty index", "Hold the index only while it is above its 150, 200 or 250-day average, else cash.",
     "0 of 3. It cut the worst fall but earned 4 to 6 points a year less than holding", "Rejected"),
    ("Trend rule on a 4-asset mix", "Same rule on Nifty, gold, S&P 500 and the dollar, all in rupees.",
     "0 of 3. About 3 to 4 points a year behind holding all four", "Rejected"),
    ("Buy stocks near their high", "Each month hold the 5 stocks closest to their own highest price of the last 3 to 12 months.",
     "0 of 4. Earned 2 to 6% a year against 16 to 17% for all stocks; random picks did better in about 9 of 10 trials", "Rejected"),
    ("Monthly reversal", "Buy the 5 stocks that fell the most over the last few months, hold one month.",
     "Passed on two large Indian lists, failed on mid-sized Indian and US stocks. Demonstration only", "Mixed"),
]


def strategy_lab():
    st.title("Strategy lab")
    st.caption("Every idea we tested, judged by rules written down before looking at results. "
               "Rejected ideas are useful results: they tell us what not to risk money on.")
    st.warning("No idea is ready for real money. Reversal is still affected by survivorship bias "
               "(the lists contain only today's survivors), 20% tax on short-term gains and fixed selling fees.")
    st.dataframe(pd.DataFrame(IDEAS, columns=["Idea", "What it does", "What we found", "Verdict"]),
                 hide_index=True, width="stretch")
    st.caption("Next ideas to test: value and quality stocks, post-earnings drift, pairs, options selling.")


pages = [
    st.Page(overview, title="Overview", default=True),
    st.Page(picks, title="Picks"),
    st.Page(paper_log, title="Paper log"),
    st.Page(strategy_lab, title="Strategy lab"),
    st.Page(options_calc, title="Options calculator"),
]
st.navigation(pages).run()