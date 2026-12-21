"""Daily Brief for the research site: India and US tabs, from the nightly digest and the night's reading.

Inputs: market-tracker digest (data/digest/<date>.md), the site's data.json (holdings, watchlist, market tags),
NSE closing prices (results-tracker-data prices/latest.csv) and the Substack reader's JSON for the night.
Rules: every figure comes from a source file; NSE closes are checked against the digest's prices; news whose
only link is a site's home page is left out (can't be checked); Indian stocks, dual-listed ones too, go in India.

python build_brief.py <digest.md> <data.json> <prices.csv> [substack.json ...] > brief.json
"""
import csv, json, re, sys
from urllib.parse import urlparse

md, site = open(sys.argv[1], encoding="utf-8").read(), json.load(open(sys.argv[2]))
nse = {r["symbol"]: r for r in csv.DictReader(open(sys.argv[3]))}
subs = [x for p in sys.argv[4:] for x in json.load(open(p))]
num = lambda v: float(v) if re.fullmatch(r"-?\d+(\.\d+)?", str(v or "").strip()) else None
IN_WORDS = re.compile(r"\b(India|Indian|RBI|SEBI|Nifty|Sensex|rupee|crore|lakh|NSE|BSE|Modi|GST)\b|₹", re.I)
IN_SRC = re.compile(r"soic|zerodha|tambade|moneycontrol|business ?standard|businessline|mint|economic times", re.I)
US_SRC = re.compile(r"amit|appeconomy|app economy|compounding|transcript|not ?boring|tmt|growth ?stock|burry", re.I)


def section(title):
    m = re.search(rf"^#+ {re.escape(title)}.*?$(.*?)(?=^#+ |\Z)", md, re.M | re.S)
    return m.group(1) if m else ""


def table(title):
    lines = [l for l in section(title).splitlines() if l.startswith("|")]
    head = [h.strip() for h in lines[0].strip("|").split("|")] if lines else []
    return [dict(zip(head, [c.strip() for c in l.strip("|").split("|")])) for l in lines[2:]]


def news(title):
    out = []
    for l in section(title).splitlines():
        m = re.match(r"- \*\*(.+?)\*\*:?\s*(.*)", l.strip())
        if not m:
            continue
        src = [{"t": t, "u": u} for t, u in re.findall(r"\[([^\]]+)\]\((https://[^)\s]+)\)", m.group(2))
               if urlparse(u).path.strip("/")]                       # article links only
        if src:
            text = re.sub(r"\s*\[[^\]]+\]\([^)]+\)(\s*/\s*)?", "", m.group(2)).strip()
            out.append({"h": m.group(1), "s": text, "src": src, "rg": "in" if IN_WORDS.search(m.group(1) + text) else "us"})
    return out


def research():
    out, block = [], section("New posts and episodes")
    for m in re.finditer(r"\*\*(.+?): \[(.+?)\]\((https://[^)]+)\)\*\*\n(.*?)(?=\n\*\*|\Z)", block, re.S):
        src, title, url, body = m.groups()
        if body.strip().startswith("(not summarized"):
            continue                                                  # only what was actually read
        out.append({"src": src, "t": title, "u": url, "s": body.strip()[:1200]})
    out += [{"src": x["pub"], "t": x["title"], "u": x.get("gmail", ""), "s": x["summary"] + " " + x.get("why", ""),
             "note": "preview only" if x.get("preview_only") else ""} for x in subs]
    for r in out:
        r["rg"] = "in" if IN_SRC.search(r["src"]) else "us" if US_SRC.search(r["src"]) else "macro"
    return out


MK = {"in": ["Nifty 50", "Sensex", "Nifty Midcap 50", "Nifty Bank", "Nifty IT", "India VIX"],
      "us": ["S&P 500", "Nasdaq", "Russell 2000", "VIX", "US tech", "Semis", "US financials", "US energy"],
      "macro": ["US 10Y yield", "Dollar index", "USD/INR", "Brent", "Gold", "Copper", "Bitcoin", "Ether"]}
mk = {r["name"]: r for r in table("Markets")}
moves = {r["symbol"].split(".")[0].upper(): r for r in table("Holdings and watch")}
filings = table("NSE filings, last 7 days")
stories = news("Top stories") + news("India today")
reads = research()
date = re.search(r"Market digest (\d{4}-\d{2}-\d{2})", md).group(1)

names, checks = [], []
for h in site.get("holdings", []) + site.get("watch", []):
    name, tk, rg = h.get("name") or h.get("n"), (h.get("tk") or h.get("name") or "").upper(), h.get("rg", "us")
    mv = moves.get(tk) or next((m for k, m in moves.items() if name.upper().startswith(k[:4])), None)
    sym = (mv or {}).get("symbol", tk).split(".")[0]
    close, d1, d5, day = num((mv or {}).get("close")), num((mv or {}).get("1d%")), num((mv or {}).get("5d%")), (mv or {}).get("date", "")
    if rg == "in" and sym in nse:                                    # NSE's own close beats Yahoo's (often a day late)
        checks.append({"tk": sym, "digest": close, "digest_date": day, "nse": num(nse[sym]["close"]), "nse_date": nse[sym]["date"]})
        p, prev = num(nse[sym]["close"]), num(nse[sym]["prev_close"])
        close, d1, d5, day = p, round(100 * (p / prev - 1), 2) if prev else None, None, nse[sym]["date"]
    words = [w for w in re.split(r"\W+", name) if len(w) > 2 and w.lower() not in ("ltd", "limited", "the")]
    hit = lambda t, w=words: bool(w) and re.search(rf"\b{re.escape(w[0])}\b", t, re.I)
    names.append({"n": name, "tk": sym, "rg": rg, "held": h in site.get("holdings", []),
                  "close": close, "d1": d1, "d5": d5, "date": day,
                  "filings": [{"d": f["date"][:11], "t": f["subject"], "s": f["detail"], "u": f["file"]}
                              for f in filings if f["symbol"].upper() == sym],
                  "news": [s for s in stories if hit(s["h"] + " " + s["s"])],
                  "reads": [r["t"] for r in reads if hit(r["t"] + " " + r["s"])]})


def changed(rg):
    """What moved: the biggest index moves, names that moved 3%+, filings, flows, top movers, what was read."""
    out = []
    idx = sorted((mk[n] for n in MK[rg] + MK["macro"] if n in mk and num(mk[n]["1d%"]) is not None),
                 key=lambda r: -abs(num(r["1d%"])))[:4]
    out += [f"{r['name']} {num(r['1d%']):+.2f}% to {r['close']} ({r['date']})" for r in idx]
    out += [f"{n['n']} {n['d1']:+.2f}% to {n['close']} ({n['date']})" for n in names
            if n["rg"] == rg and n["d1"] is not None and abs(n["d1"]) >= 3]
    fl = sum(len(n["filings"]) for n in names if n["rg"] == rg)
    if fl:
        out.append(f"{fl} NSE filings across your names in the last 7 days")
    if rg == "in":
        out += [f"{f['category']} net ₹{num(f['netValue']):,.0f} cr on {f['date']}" for f in table("India flows")]
        mv = table("India: Nifty 500 movers")
        if mv:
            out.append(f"Top Nifty 500 move: {mv[0]['name']} {num(mv[0]['chg%']):+.2f}%")
    else:
        mv = table("US movers")
        if mv:
            out.append(f"Top US move (mcap > $0.3bn): {mv[0]['name']} {num(mv[0]['chg%']):+.2f}%")
    out.append(f"{sum(1 for r in reads if r['rg'] in (rg, 'macro'))} podcasts, videos and newsletters read overnight")
    return out


def tab(rg):
    mv = table("India: Nifty 500 movers") if rg == "in" else table("US movers")
    return {"changed": changed(rg), "markets": [mk[n] for n in MK[rg] if n in mk],
            "names": [n for n in names if n["rg"] == rg], "movers": mv[:10],
            "news": [s for s in stories if s["rg"] == rg], "reads": [r for r in reads if r["rg"] == rg]}


all_news = len(re.findall(r"^- \*\*", section("Top stories") + section("India today"), re.M))
print(json.dumps({"date": date, "macro": {"markets": [mk[n] for n in MK["macro"] if n in mk],
                                           "reads": [r for r in reads if r["rg"] == "macro"]},
                  "in": tab("in"), "us": tab("us"), "checks": checks, "dropped_news": all_news - len(stories)},
                 ensure_ascii=False, indent=1))
