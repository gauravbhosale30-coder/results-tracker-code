"""Backfill older annual (and half-year balance sheet) figures from NSE's old-format results filings.

The integrated-filing endpoint only covers results from the Dec 2024 quarter, so a company page built
from it shows two annual years. NSE's older endpoint (corporates-financial-results) lists filings up to
early 2025, each with an XBRL file. This script saves every company-level fact (no dimensions) from
those files, so a later step can build FY history and check it against the newer filings where they overlap.

CODES=A,B   NSE symbols (required).   MAX_FILINGS=n per symbol and basis (default 40).
Writes data/annual/facts.csv (long format) and data/annual/_log.csv; data/annual/_api_sample.json.
"""
import csv, json, os, re, time
import xml.etree.ElementTree as ET

import requests

CODES = [c.strip() for c in (os.environ.get("CODES") or "").split(",") if c.strip()]
MAX_FILINGS = int(os.environ.get("MAX_FILINGS") or 40)
OUT = "data/annual"
FACTS, LOG = f"{OUT}/facts.csv", f"{OUT}/_log.csv"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
s = requests.Session()
s.headers.update({"User-Agent": UA, "Accept": "application/json, text/plain, */*",
                  "Accept-Language": "en-US,en;q=0.9", "Referer": "https://www.nseindia.com/"})


def local(tag):
    return tag.split("}", 1)[-1]


def warm():
    try:
        s.get("https://www.nseindia.com/", timeout=30)
        s.get("https://www.nseindia.com/companies-listing/corporate-filings-financial-results", timeout=30)
    except requests.RequestException as e:
        print("  warm-up failed:", e, flush=True)


def get_json(url, params):
    for wait in (0, 15, 45):
        if wait:
            time.sleep(wait)
            warm()
        try:
            r = s.get(url, params=params, timeout=60)
            if r.ok and r.text.lstrip()[:1] in "[{":
                return r.json()
            print(f"  HTTP {r.status_code}: {r.text[:120]!r}", flush=True)
        except (requests.RequestException, json.JSONDecodeError) as e:
            print(f"  {type(e).__name__}: {str(e)[:120]}", flush=True)
    return None


def filings(symbol):
    """Old-format results filings for a symbol: annual and quarterly lists, both bases."""
    out = []
    for period in ("Annual", "Quarterly", "Half-Yearly"):
        j = get_json("https://www.nseindia.com/api/corporates-financial-results",
                     {"index": "equities", "symbol": symbol, "period": period})
        items = j if isinstance(j, list) else (j or {}).get("data", []) if isinstance(j, dict) else []
        if items and not os.path.exists(f"{OUT}/_api_sample.json"):
            json.dump(items[:3], open(f"{OUT}/_api_sample.json", "w"), indent=1)
        for x in items:
            x["_period"] = period
        out += items
        time.sleep(2)
    return out


def parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    ctx = {}
    for c in root.iter():
        if local(c.tag) != "context":
            continue
        d = {"start": "", "end": "", "instant": "", "dims": 0}
        for e in c.iter():
            t = local(e.tag)
            if t in ("startDate", "endDate", "instant"):
                d[{"startDate": "start", "endDate": "end", "instant": "instant"}[t]] = (e.text or "").strip()
            elif t in ("explicitMember", "typedMember"):
                d["dims"] += 1
        ctx[c.get("id")] = d
    facts = []
    for e in root.iter():
        c = ctx.get(e.get("contextRef"))
        if not c or c["dims"]:
            continue
        v = (e.text or "").strip()
        if not re.fullmatch(r"-?\d+(\.\d+)?", v) and local(e.tag) not in ("NatureOfReportStandaloneConsolidated",
                                                                            "LevelOfRoundingUsedInFinancialStatements"):
            continue
        facts.append(dict(element=local(e.tag), start=c["start"], end=c["end"], instant=c["instant"],
                          value=v[:60], decimals=e.get("decimals", "")))
    return facts


os.makedirs(OUT, exist_ok=True)
old = list(csv.DictReader(open(FACTS, encoding="utf-8"))) if os.path.exists(FACTS) else []
old = [r for r in old if r["symbol"] not in CODES]          # named symbols are always refetched
log = [r for r in (csv.DictReader(open(LOG, encoding="utf-8")) if os.path.exists(LOG) else []) if r["symbol"] not in CODES]
new = []
warm()
for sym in CODES:
    items = filings(sym)
    seen, n = set(), 0
    for x in items:
        url = x.get("xbrl") or ""
        if not url.lower().endswith(".xml") or url in seen:
            continue
        seen.add(url)
        n += 1
        if n > MAX_FILINGS * 2:
            break
        basis = "consolidated" if "non" not in str(x.get("consolidated", "")).lower() else "standalone"
        try:
            r = s.get(url, timeout=60)
            facts = parse(r.content) if r.ok else []
        except (requests.RequestException, ET.ParseError) as e:
            print(f"  {sym} {url}: {type(e).__name__}", flush=True)
            facts = []
        for f in facts:
            f.update(symbol=sym, basis=basis, list_period=x["_period"], to_date=x.get("toDate", ""),
                     filed=x.get("broadCastDate") or x.get("filingDate") or "", xbrl=url)
        new += facts
        log.append(dict(symbol=sym, basis=basis, list_period=x["_period"], to_date=x.get("toDate", ""),
                        xbrl=url, facts=len(facts)))
        time.sleep(1.5)
    print(f"{sym}: {len(items)} listed, {len(seen)} xbrl files", flush=True)

cols = ["symbol", "basis", "list_period", "to_date", "filed", "element", "start", "end", "instant", "value",
        "decimals", "xbrl"]
with open(FACTS, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    w.writerows(old + new)
with open(LOG, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["symbol", "basis", "list_period", "to_date", "xbrl", "facts"])
    w.writeheader()
    w.writerows(log)
print("facts", len(new), "new rows")
