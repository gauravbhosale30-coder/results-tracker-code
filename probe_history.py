"""One-off probe: how far back BSE's results archive has XBRL files, and what they hold."""
import collections, json, xml.etree.ElementTree as ET
import requests
import fetch_fin as F
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
                  "Origin": "https://www.bseindia.com", "Referer": "https://www.bseindia.com/", "Accept": "application/json"})
try:
    print("home", S.get("https://www.bseindia.com/", timeout=30).status_code)
except Exception as e:
    print("home failed", type(e).__name__)
for name, code in (("RELIANCE", 500325), ("INFY", 500209), ("TATASTEEL", 500470), ("HDFCBANK", 500180), ("ASIANPAINT", 500820)):
    try:
        r = S.get("https://api.bseindia.com/BseIndiaAPI/api/Result_Arch_ng/w", params={"scrip_cd": code}, timeout=60)
    except Exception as e:
        print(name, "api failed", type(e).__name__); continue
    print(name, r.status_code, r.headers.get("content-type"), len(r.content))
    try:
        j = r.json()
    except Exception:
        print(" not json:", r.text[:200].replace("\n", " ")); continue
    rows = j.get("Table") or (j if isinstance(j, list) else [])
    print(" keys", list(rows[0].keys()) if rows else j.keys() if isinstance(j, dict) else None, "rows", len(rows))
    have = [x for x in rows if x.get("stand_xbrl_link") or x.get("conso_xbrl_link")]
    print(" with xbrl", len(have))
    for x in rows[-3:]:
        print("  ", json.dumps(x)[:400])
    old = [x for x in have if any(str(v).find(y) >= 0 for v in x.values() for y in ("2015", "2016", "2017"))]
    print(" pre-2018 with xbrl", len(old))
    for x in (old or have)[-1:]:
        link = x.get("conso_xbrl_link") or x.get("stand_xbrl_link")
        url = link if link.startswith("http") else "https://www.bseindia.com" + ("" if link.startswith("/") else "/") + link
        f = S.get(url, timeout=60)
        print("  file", f.status_code, len(f.content), f.content[:150])
        try:
            per = F.parse(f.content)
            print("  parsed periods", len(per), [(p.get("start"), p.get("end"), p.get("instant"), p.get("sales"), p.get("pat"), p.get("other_equity")) for p in per][:6])
            root = ET.fromstring(f.content)
            print("  OneI tags", [F.local(e.tag) for e in root.iter() if e.get("contextRef") in ("OneI", "I")][:40])
        except Exception as e:
            print("  parse failed", type(e).__name__, str(e)[:100])
