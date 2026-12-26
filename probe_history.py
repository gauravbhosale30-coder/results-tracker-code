"""One-off probe: context structure of a pre-2022 NSE results XBRL."""
import re
import fetch_fin as F
j = F.api("corporates-financial-results", {"index": "equities", "symbol": "TATASTEEL", "period": "Quarterly"}) or []
x = next(x for x in j if x.get("toDate", "").endswith("2020") and str(x.get("xbrl", "")).endswith(".xml"))
t = F.s.get(x["xbrl"], timeout=60).text
ctx = re.findall(r"<[^>]*context[ >].*?</[^>]*context>", t, re.S)
print(len(ctx), "contexts")
for c in ctx[:4]:
    print(re.sub(r"\s+", " ", c)[:600])
m = re.search(r"<[^>]*RevenueFromOperations[^>]*>[^<]*<", t)
print("revenue tag:", m.group(0)[:300] if m else None)
