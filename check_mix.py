"""Data check for trend_mix.py: shows each asset's yearly return and its 3 biggest one-day moves."""
import pandas as pd
import yfinance as yf

names = ["^NSEI", "GOLDBEES.NS", "^GSPC", "INR=X"]
df = yf.download(names, start="2009-01-01", auto_adjust=True, progress=False)["Close"]
fx = df["INR=X"].ffill()
px = pd.DataFrame({
    "Nifty": df["^NSEI"],
    "Gold": df["GOLDBEES.NS"],
    "S&P500 in INR": df["^GSPC"].ffill() * fx,
    "USD": fx,
}).dropna()
ret = px.pct_change().dropna()
years = len(px) / 252
for c in px:
    print(f"\n{c}: {(px[c].iloc[-1] / px[c].iloc[0]) ** (1 / years) - 1:+.1%} a year")
    big = ret[c].abs().nlargest(3).index
    for d in sorted(big):
        print(f"   {d.date()}  one-day move {ret[c][d]:+.1%}  (price {px[c][d]:.2f})")