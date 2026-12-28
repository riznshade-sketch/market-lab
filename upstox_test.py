"""Check that the Upstox token works: fetch a few days of Reliance prices. Read-only."""
from pathlib import Path

import requests

env = Path(__file__).with_name(".env")
if not env.exists():
    raise SystemExit("No .env file found next to this script.")
token = ""
for line in env.read_text(encoding="utf-8-sig").splitlines():
    name, _, value = line.partition("=")
    if name.strip() == "UPSTOX_TOKEN":
        token = value.strip().strip("\"'")
if not token:
    raise SystemExit("The .env file has no line starting with UPSTOX_TOKEN=")

url = ("https://api.upstox.com/v3/historical-candle/"
       "NSE_EQ%7CINE002A01018/minutes/15/2026-12-24/2026-12-21")  # Reliance
r = requests.get(url, headers={"Accept": "application/json",
                               "Authorization": f"Bearer {token}"}, timeout=30)
if r.status_code != 200:
    raise SystemExit(f"Failed, code {r.status_code}: {r.text[:300]}")

candles = sorted(r.json()["data"]["candles"])
print(f"Connected. {len(candles)} fifteen-minute candles received.")
for c in candles[:2] + candles[-2:]:
    print(f"{c[0][:16]}  open {c[1]}  high {c[2]}  low {c[3]}  close {c[4]}")