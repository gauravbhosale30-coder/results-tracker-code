"""One-off probe: which facts carry the balance sheet in a pre-2022 NSE results XBRL."""
import collections, xml.etree.ElementTree as ET
import fetch_fin as F
for sym, end in (("TATASTEEL", "30-Sep-2020"), ("HDFCBANK", "30-Sep-2020")):
    j = F.api("corporates-financial-results", {"index": "equities", "symbol": sym, "period": "Quarterly"}) or []
    for x in [x for x in j if x.get("toDate") == end and str(x.get("xbrl", "")).endswith(".xml")][:2]:
        root = ET.fromstring(F.s.get(x["xbrl"], timeout=60).content)
        c = collections.Counter(e.get("contextRef") for e in root.iter() if e.get("contextRef"))
        print(sym, x.get("consolidated"), dict(c.most_common(8)))
        print(" OneI:", [F.local(e.tag) for e in root.iter() if e.get("contextRef") == "OneI"][:60])
