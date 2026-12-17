"""Shows whether clean() catches the bad gold price on the real data."""
import pandas as pd
import yfinance as yf
from trend_mix import clean

df = yf.download(["^NSEI", "GOLDBEES.NS", "^GSPC", "INR=X"], period="max", auto_adjust=True, progress=False)["Close"]
fx = df["INR=X"].ffill()
px = pd.DataFrame({
    "Nifty": df["^NSEI"],
    "Gold": df["GOLDBEES.NS"],
    "S&P500 in INR": df["^GSPC"].ffill() * fx,
    "USD": fx,
}).dropna()
print("Gold around 2019-12-19 BEFORE clean:")
print(px["Gold"]["2019-12-16":"2019-12-26"])
c = clean(px)
print("Gold around 2019-12-19 AFTER clean:")
print(c["Gold"]["2019-12-16":"2019-12-26"])
print("Gold lowest price before:", round(px["Gold"].min(), 2), " after:", round(c["Gold"].min(), 2))