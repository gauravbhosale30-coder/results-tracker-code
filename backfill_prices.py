"""One-off (re-runnable) backfill of NSE closing prices for the sector tracker.

Fetches NSE end-of-day bhavcopies that are not yet in data/prices/ and saves each as data/prices/<YYYY-MM-DD>.csv,
in the same format as fetch_prices.py (latest.csv is never touched).

DAYS=n         trading days back from today to fill daily (default 300, enough for 200-day averages and 52-week highs)
MONTH_ENDS=n   also fill the last trading day of each of the past n months (default 40, for 3-year valuation history)
"""
import calendar, csv, io, os, time, zipfile
from datetime import date, datetime, timedelta, timezone

import requests

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/124.0 Safari/537.36", "Referer": "https://www.nseindia.com/"}
URL = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{d}_F_0000.csv.zip"
OLD_URL = "https://nsearchives.nseindia.com/content/historical/EQUITIES/{y}/{m}/cm{d}bhav.csv.zip"  # before Jul 2024
OLD_COLS = dict(TckrSymb="SYMBOL", SctySrs="SERIES", ClsPric="CLOSE", PrvsClsgPric="PREVCLOSE", TtlTradgVol="TOTTRDQTY", ISIN="ISIN")
SERIES = ("EQ", "BE", "BZ", "SM", "ST")
OUT = "data/prices"
S = requests.Session()


def fetch(d):
    rows = get(URL.format(d=d.strftime("%Y%m%d")))
    if rows is None and d < date(2024, 7, 8):
        old = get(OLD_URL.format(y=d.year, m=d.strftime("%b").upper(), d=d.strftime("%d%b%Y").upper()))
        rows = [{k: (r.get(v) or "").strip() for k, v in OLD_COLS.items()} for r in old] if old else None
    return rows


def get(url):
    for _ in range(3):
        try:
            r = S.get(url, headers=H, timeout=60)
        except requests.RequestException:
            time.sleep(3)
            continue
        if r.status_code == 404 or (r.ok and r.content[:2] != b"PK"):
            return None
        if r.ok:
            z = zipfile.ZipFile(io.BytesIO(r.content))
            return list(csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8")))
        time.sleep(3)
    return None


def save(d, rows):
    iso = d.isoformat()
    with open(f"{OUT}/{iso}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["date", "symbol", "series", "close", "prev_close", "volume", "isin"])
        w.writeheader()
        w.writerows(dict(date=iso, symbol=r["TckrSymb"], series=r["SctySrs"], close=r["ClsPric"],
                         prev_close=r["PrvsClsgPric"], volume=r.get("TtlTradgVol", ""), isin=r.get("ISIN", ""))
                    for r in rows if r.get("SctySrs") in SERIES)


os.makedirs(OUT, exist_ok=True)
have = {p[:10] for p in os.listdir(OUT) if p[:4].isdigit()}
today = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).date()
days, month_ends = int(os.environ.get("DAYS") or 300), int(os.environ.get("MONTH_ENDS") or 40)

got = missed = 0
# daily: walk back over weekdays until `days` trading days are on disk
d, found = today, 0
while found < days and (today - d).days < days * 2:
    if d.weekday() < 5:
        if d.isoformat() in have:
            found += 1
        else:
            rows = fetch(d)
            if rows:
                save(d, rows); have.add(d.isoformat()); found += 1; got += 1
            else:
                missed += 1              # holiday or not published
            time.sleep(0.6)
    d -= timedelta(days=1)

# month ends: last trading day of each month
y, m = today.year, today.month
for _ in range(month_ends):
    m -= 1
    if m == 0:
        y, m = y - 1, 12
    d = date(y, m, calendar.monthrange(y, m)[1])
    for _ in range(7):
        if d.weekday() < 5:
            if d.isoformat() in have:
                break
            rows = fetch(d)
            time.sleep(0.6)
            if rows:
                save(d, rows); have.add(d.isoformat()); got += 1
                break
        d -= timedelta(days=1)

print(f"saved {got} new trading days, {missed} weekdays with no bhavcopy; {len(have)} days on disk")
