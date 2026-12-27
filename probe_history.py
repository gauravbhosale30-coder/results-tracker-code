"""One-off probe: can NSE's filing lists be read by date range (results, concall audio, transcripts)?"""
import collections, json, re
import fetch_fin as F

def show(name, rows, n=3):
    print(f"\n== {name}: {None if rows is None else len(rows)} rows")
    for x in (rows or [])[:n]:
        print(json.dumps(x)[:700])

show("integrated results 19-26 Dec", F.api("integrated-filing-results", {"index": "equities", "type": "Integrated Filing- Financials",
     "from_date": "19-12-2026", "to_date": "26-12-2026", "page": 1, "size": 100}))
show("integrated results 01-10 Nov", F.api("integrated-filing-results", {"index": "equities", "type": "Integrated Filing- Financials",
     "from_date": "01-11-2026", "to_date": "10-11-2026", "page": 1, "size": 100}))
show("old results list 01-10 Nov", F.api("corporates-financial-results", {"index": "equities", "period": "Quarterly",
     "from_date": "01-11-2026", "to_date": "10-11-2026"}))
ann = F.api("corporate-announcements", {"index": "equities", "from_date": "05-11-2026", "to_date": "07-11-2026"})
show("announcements 05-07 Nov", ann, 2)
if ann:
    c = collections.Counter(x.get("desc", "") for x in ann)
    print("top desc:", c.most_common(25))
    hit = [x for x in ann if re.search(r"audio|recording|transcript|webcast|con\.? ?call|earnings call", json.dumps(x), re.I)]
    print("audio/transcript hits:", len(hit))
    for x in hit[:15]:
        print(" ", x.get("symbol"), "|", x.get("desc"), "|", (x.get("attchmntText") or "")[:200], "|", x.get("attchmntFile"))
