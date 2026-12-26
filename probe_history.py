"""One-off probe: can our XBRL reader parse NSE's pre-2022 results filings? Prints counts only."""
import time
import fetch_fin as F

for sym in ("INFY", "TATASTEEL", "ASIANPAINT", "HDFCBANK"):
    j = F.api("corporates-financial-results", {"index": "equities", "symbol": sym, "period": "Quarterly"}) or []
    xs = [x for x in j if str(x.get("xbrl", "")).lower().endswith(".xml")]
    by = {}
    for x in xs:
        by.setdefault(x.get("toDate", "")[-4:], []).append(x)
    print(sym, "xml filings by year:", {y: len(v) for y, v in sorted(by.items())})
    for y in ("2015", "2016", "2018", "2020", "2021"):
        if y not in by:
            continue
        x = by[y][0]
        try:
            r = F.s.get(x["xbrl"], timeout=60)
            rows = F.parse(r.content)
            best = max(rows.items(), key=lambda kv: len(kv[1]), default=(None, {}))
            print(" ", y, x.get("toDate"), x.get("consolidated"), r.status_code, len(r.content), "periods", len(rows),
                  "cols", sorted(k for k in best[1] if not k.startswith("_"))[:12], best[0])
            if not rows:
                import xml.etree.ElementTree as ET
                root = ET.fromstring(r.content)
                print("   elements:", " ".join(sorted({F.local(e.tag) for e in root.iter() if e.get("contextRef")}))[:1500])
        except Exception as e:
            print(" ", y, "error", type(e).__name__, str(e)[:100])
        time.sleep(1)
