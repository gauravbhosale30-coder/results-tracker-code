"""Public copy of the sector-cycle numbers for the research site's Sectors tab.

Reads data/sectors/cycle.json (build_sectors.py, CYCLE=1) and writes public/sectors/cycle.json without
the concall scores (Gaurav's own reads stay in the private data repo; the site keeps them in its own file).
"""
import json, os

d = json.load(open("data/sectors/cycle.json", encoding="utf-8"))
for k in ("concall_quarter", "method"):
    d.pop(k, None)
for s in d["india"]:
    for k in ("concall", "news"):
        s.pop(k, None)
    for x in s.get("subs", []):
        x.pop("concall", None)
os.makedirs("public/sectors", exist_ok=True)
json.dump(d, open("public/sectors/cycle.json", "w", encoding="utf-8"), separators=(",", ":"), default=str)
print("public/sectors/cycle.json:", len(d["india"]), "sectors, prices to", d.get("asof"))
