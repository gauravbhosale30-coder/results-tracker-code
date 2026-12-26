"""One-off probe: context structure of a pre-2022 NSE results XBRL."""
import re
import fetch_fin as F
j = F.api("corporates-financial-results", {"index": "equities", "symbol": "TATASTEEL", "period": "Quarterly"}) or []
x = next(x for x in j if x.get("toDate", "").endswith("2020") and str(x.get("xbrl", "")).endswith(".xml"))
t = F.s.get(x["xbrl"], timeout=60).text
ctx = re.findall(r"<[^>]*context[ >].*?</[^>]*context>", t, re.S)
print(len(ctx), "contexts")
for c in [c for c in ctx if 'id="OneD"' in c or 'id="OneI"' in c][:2] + ctx[:0]:
    print(re.sub(r"\s+", " ", c)[:600])
m = re.search(r"<[^>]*RevenueFromOperations[^>]*>[^<]*<", t)
print("revenue tag:", m.group(0)[:300] if m else None)

rows = F.parse(t.encode())
print("parsed periods", len(rows))
import xml.etree.ElementTree as ET
root = ET.fromstring(t.encode())
c = [c for c in root.iter() if F.local(c.tag) == "context" and c.get("id") == "OneD"]
print("OneD found", len(c), [ (F.local(e.tag), (e.text or "").strip()[:20]) for e in c[0].iter()] if c else None)
