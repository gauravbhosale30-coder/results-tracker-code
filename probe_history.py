"""One-off probe: how far back NSE's price files, results filings and corporate actions go. Prints counts only."""
import io, time, zipfile
import requests

H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Referer": "https://www.nseindia.com/"}
s = requests.Session(); s.headers.update(H)
s.get("https://www.nseindia.com/", timeout=30)

for d, url in (("2016-01-29", "https://nsearchives.nseindia.com/content/historical/EQUITIES/2016/JAN/cm29JAN2016bhav.csv.zip"),
               ("2020-06-30", "https://nsearchives.nseindia.com/content/historical/EQUITIES/2020/JUN/cm30JUN2020bhav.csv.zip"),
               ("2024-06-28", "https://nsearchives.nseindia.com/content/historical/EQUITIES/2024/JUN/cm28JUN2024bhav.csv.zip"),
               ("2016-01-29 new", "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20160129_F_0000.csv.zip")):
    try:
        r = s.get(url, timeout=60)
        ok = r.ok and r.content[:2] == b"PK"
        head = zipfile.ZipFile(io.BytesIO(r.content)).open(zipfile.ZipFile(io.BytesIO(r.content)).namelist()[0]).readline()[:120] if ok else b""
        print("bhav", d, r.status_code, ok, len(r.content), head)
    except Exception as e:
        print("bhav", d, "error", type(e).__name__)
    time.sleep(1)


def api(path, params):
    try:
        r = s.get("https://www.nseindia.com/api/" + path, params=params, timeout=60)
        j = r.json()
        return j if isinstance(j, list) else j.get("data", j)
    except Exception as e:
        return f"error {type(e).__name__}"


for sym in ("INFY", "TATASTEEL", "ASIANPAINT"):
    for params in ({"index": "equities", "symbol": sym, "period": "Quarterly"},
                   {"index": "equities", "symbol": sym, "period": "Quarterly", "from_date": "01-01-2015", "to_date": "31-12-2021"},
                   {"index": "equities", "symbol": sym, "period": "Annual"}):
        j = api("corporates-financial-results", params)
        if isinstance(j, list):
            ends = sorted(x.get("toDate", "") or x.get("to_date", "") for x in j)
            xb = sum(1 for x in j if str(x.get("xbrl", "")).lower().endswith(".xml"))
            print("results", sym, params.get("period"), params.get("from_date", ""), len(j), "xml", xb, ends[:2], ends[-2:],
                  sorted(j[0].keys())[:12] if j else "")
        else:
            print("results", sym, params, str(j)[:120])
        time.sleep(2)
    j = api("corporates-corporateActions", {"index": "equities", "symbol": sym, "from_date": "01-01-2014", "to_date": "26-12-2026"})
    if isinstance(j, list):
        print("actions", sym, len(j), [x.get("subject", "")[:60] + " " + x.get("exDate", "") for x in j if any(w in x.get("subject", "").lower() for w in ("split", "bonus", "sub-div"))][:6])
    else:
        print("actions", sym, str(j)[:120])
    time.sleep(2)
