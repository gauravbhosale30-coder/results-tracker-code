"""Daily closing prices for every NSE equity, from NSE's end-of-day bhavcopy.

Feeds the valuation ratios on the research site (P/E, P/B, EV/EBITDA), which are worked out from our own
results-filing figures rather than taken from a third-party site.

DATE=YYYYMMDD (default: the latest trading day found, looking back up to 7 days).
Writes data/prices/<YYYY-MM-DD>.csv (symbol, series, close, prev_close, volume, isin) and data/prices/latest.csv.
"""
import csv, io, os, zipfile
from datetime import datetime, timedelta, timezone

import requests

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/124.0 Safari/537.36", "Referer": "https://www.nseindia.com/"}
URL = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{d}_F_0000.csv.zip"


def fetch(d):
    r = requests.get(URL.format(d=d), headers=H, timeout=60)
    if not r.ok or r.content[:2] != b"PK":
        return None
    z = zipfile.ZipFile(io.BytesIO(r.content))
    return list(csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8")))


want = os.environ.get("DATE")
ist = datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)
days = [want] if want else [(ist - timedelta(days=i)).strftime("%Y%m%d") for i in range(8)]
rows = day = None
for d in days:
    rows = fetch(d)
    if rows:
        day = d
        break
    print("no bhavcopy for", d)
if not rows:
    raise SystemExit("No bhavcopy found")

out = [dict(symbol=r["TckrSymb"], series=r["SctySrs"], close=r["ClsPric"], prev_close=r["PrvsClsgPric"],
            volume=r.get("TtlTradgVol", ""), isin=r.get("ISIN", "")) for r in rows
       if r.get("SctySrs") in ("EQ", "BE", "BZ", "SM", "ST")]
os.makedirs("data/prices", exist_ok=True)
iso = f"{day[:4]}-{day[4:6]}-{day[6:]}"
for path in (f"data/prices/{iso}.csv", "data/prices/latest.csv"):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "symbol", "series", "close", "prev_close", "volume", "isin"])
        w.writeheader()
        w.writerows(dict(r, date=iso) for r in out)
print(iso, len(out), "equities")
