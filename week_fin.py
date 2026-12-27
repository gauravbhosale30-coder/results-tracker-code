"""Results filed in the last DAYS days (default 8), for the Saturday sectors refresh.

Reads NSE's integrated-filing list by date (every company that filed, revisions included) and parses only
those XBRL files, so late filers are picked up each week without refetching every company.
Writes data/fin/w_<IST date>.csv in fetch_fin.py's format. The build reads data/fin/*.csv in name order,
so these weekly files come after the full-run files and their rows win for the same period.
"""
import csv, os, time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
import requests
import fetch_fin as F

DAYS = int(os.environ.get("DAYS") or 8)
today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
fd, td = (today - timedelta(days=DAYS)).strftime("%d-%m-%Y"), today.strftime("%d-%m-%Y")
files = {}
for page in range(1, 80):
    rows = F.api("integrated-filing-results", {"index": "equities", "type": "Integrated Filing- Financials",
                                               "from_date": fd, "to_date": td, "page": page, "size": 100}) or []
    for x in rows:
        url, sym = x.get("xbrl") or "", x.get("symbol") or ""
        if sym and url.lower().endswith(".xml"):
            cons = str(x.get("consolidated", "")).lower()
            files[url] = (sym, "standalone" if ("non" in cons or "stand" in cons) else "consolidated")
    if len(rows) < 100:
        break
    time.sleep(1)
print(f"{fd} to {td}: {len(files)} result files from {len({v[0] for v in files.values()})} companies", flush=True)

merged = {}
for k, (url, (sym, basis)) in enumerate(sorted(files.items(), key=lambda kv: kv[1])):
    try:
        rows = F.parse(F.s.get(url, timeout=60).content)
    except (requests.RequestException, ET.ParseError):
        continue
    for (start, end, inst), vals in rows.items():
        merged.setdefault((sym, basis, start, end, inst), {}).update({c: v for c, v in vals.items() if not c.startswith("_")})
    time.sleep(0.7)
    if (k + 1) % 100 == 0:
        print(f"{k + 1}/{len(files)}", flush=True)

out = [dict(symbol=s, basis=b, start=a, end=e, instant=int(i), **v) for (s, b, a, e, i), v in merged.items()]
os.makedirs("data/fin", exist_ok=True)
path = f"data/fin/w_{today.isoformat()}.csv"
with open(path, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["symbol", "basis", "start", "end", "instant", *F.COLS])
    w.writeheader()
    w.writerows(sorted(out, key=lambda r: (r["symbol"], r["basis"], r["end"], r["start"])))
print(path, len(out), "rows")
