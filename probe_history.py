"""One-off probe: context ids in a pre-2022 NSE results XBRL."""
import re, xml.etree.ElementTree as ET
import fetch_fin as F
j = F.api("corporates-financial-results", {"index": "equities", "symbol": "TATASTEEL", "period": "Quarterly"}) or []
x = next(x for x in j if x.get("toDate", "").endswith("2020") and str(x.get("xbrl", "")).endswith(".xml"))
r = F.s.get(x["xbrl"], timeout=60)
t = r.content
root = ET.fromstring(t)
ids = [c.get("id") for c in root.iter() if F.local(c.tag) == "context"]
print("ids", len(ids), ids[:80])
refs = sorted({e.get("contextRef") for e in root.iter() if e.get("contextRef")})
print("refs", len(refs), refs[:40])
print("tail", t[-300:])
print("head", t[:400])
