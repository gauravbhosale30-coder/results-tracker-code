"""Splits, bonuses and consolidations on NSE since 2016, so a month-end share count can be brought up to that date.

Each filing gives the share count at its quarter end (paid-up capital / face value). If a split or bonus goes ex
after that quarter end, the price has already moved but the count hasn't, so build_sectors multiplies the count by
`factor` for every action with ex_date between the quarter end and the month-end being valued.
Writes data/corp_actions.csv: symbol, ex_date (YYYY-MM-DD), factor, subject.
"""
import csv, os, re
from datetime import date, datetime
from fetch_fin import api


def factor(subj):
    t = subj.lower()
    if "ncrps" in t or "preference" in t:        # bonus preference shares: equity share count unchanged
        return None
    if "bonus" in t and (m := re.search(r"(\d+)\s*:\s*(\d+)", t)):
        return (int(m[1]) + int(m[2])) / int(m[2])
    if ("split" in t or "sub-division" in t or "consolidation" in t) and \
            (m := re.search(r"rs\.?\s*([\d.]+).*?to\s*(?:rs\.?|re\.?)\s*([\d.]+)", t)):
        return float(m[1]) / float(m[2])
    return None


EVENT = re.compile(r"demerg|amalgam|arrangement|merger|spin|capital reduction|reduction of capital", re.I)
rows, events = [], []
for y in range(2016, date.today().year + 1):
    for a, b in (("01-01", "30-06"), ("01-07", "31-12")):
        j = api("corporates-corporateActions", {"index": "equities", "from_date": f"{a}-{y}", "to_date": f"{b}-{y}"}) or []
        n = 0
        for x in j:
            if EVENT.search(x.get("subject", "")) and x.get("exDate", "-") != "-":   # history breaks, for build_sectors
                events.append(dict(symbol=x["symbol"], ex_date=datetime.strptime(x["exDate"], "%d-%b-%Y").date().isoformat(),
                                   subject=x["subject"].strip()))
            f = factor(x.get("subject", ""))
            if f and f != 1 and x.get("exDate", "-") != "-":
                rows.append(dict(symbol=x["symbol"], ex_date=datetime.strptime(x["exDate"], "%d-%b-%Y").date().isoformat(),
                                 factor=round(f, 6), subject=x["subject"].strip()))
                n += 1
        print(y, a, len(j), "actions,", n, "share-count changes")
os.makedirs("data", exist_ok=True)
rows = sorted({(r["symbol"], r["ex_date"], r["subject"].lower()): r for r in rows}.values()   # a split and a bonus can share an ex-date, key=lambda r: (r["symbol"], r["ex_date"]))
with open("data/corp_actions.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["symbol", "ex_date", "factor", "subject"])
    w.writeheader(); w.writerows(rows)
print(len(rows), "rows saved")
events = sorted({(r["symbol"], r["ex_date"], r["subject"]): r for r in events}.values(), key=lambda r: (r["symbol"], r["ex_date"]))
with open("data/corp_events.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=["symbol", "ex_date", "subject"])
    w.writeheader(); w.writerows(events)
print(len(events), "demerger/merger/arrangement events saved")
