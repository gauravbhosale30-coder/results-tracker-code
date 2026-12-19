"""Daily Brief for the research site, from the nightly market digest (market-tracker data/digest/<date>.md).

Three parts: market moves and the day's top stories; one line per holding and watchlist name (what changed,
or that nothing did); other items from the sources (episodes, posts). Every news line keeps its link, and a
line whose link is only a site's home page is marked unchecked, since the article itself can't be opened.

python build_brief.py <digest.md> <holdings,watch JSON from data.json> > brief.json
"""
import json, re, sys
from urllib.parse import urlparse

md, site = open(sys.argv[1], encoding="utf-8").read(), json.load(open(sys.argv[2]))


def section(title):
    m = re.search(rf"^#+ {re.escape(title)}.*?$(.*?)(?=^#+ |\Z)", md, re.M | re.S)
    return m.group(1) if m else ""


def table(txt):
    lines = [l for l in txt.splitlines() if l.startswith("|")]
    if len(lines) < 3:
        return []
    head = [h.strip() for h in lines[0].strip("|").split("|")]
    return [dict(zip(head, [c.strip() for c in l.strip("|").split("|")])) for l in lines[2:]]


def links(txt):
    out = []
    for t, u in re.findall(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", txt):
        deep = len(urlparse(u).path.strip("/")) > 0
        out.append({"t": t, "u": u, "deep": deep})
    return out


def bullets(txt):
    out = []
    for l in txt.splitlines():
        m = re.match(r"- \*\*(.+?)\*\*:?\s*(.*)", l.strip())
        if m:
            src = links(m.group(2))
            text = re.sub(r"\s*\[[^\]]+\]\([^)]+\)(\s*/\s*)?", "", m.group(2)).strip()
            out.append({"h": m.group(1), "s": text, "src": src, "checked": any(x["deep"] for x in src)})
    return out


date = re.search(r"Market digest (\d{4}-\d{2}-\d{2})", md).group(1)
markets = [r for r in table(section("Markets")) if r.get("name")]
moves = table(section("Holdings and watch"))
filings = table(section("NSE filings, last 7 days"))
stories = bullets(section("Top stories"))
policy = bullets(section("Policy and official"))

names = []
for h in site.get("holdings", []) + site.get("watch", []):
    name, tk = h.get("name") or h.get("n"), (h.get("tk") or "")
    key = (tk or name).upper()
    mv = next((m for m in moves if m["symbol"].split(".")[0].upper() == key or
               (not tk and name.upper().startswith(m["symbol"].split(".")[0][:4]))), None)
    fl = [f for f in filings if f["symbol"].upper() == key or (not tk and name.split()[0].upper() in f["symbol"].upper())]
    words = [w for w in re.split(r"\W+", name) if len(w) > 2 and w.lower() not in ("ltd", "limited", "the")]
    news = [s for s in stories if words and words[0].lower() in (s["h"] + s["s"]).lower()]
    names.append({"n": name, "tk": tk, "held": h in site.get("holdings", []),
                  "move": mv and {"close": mv["close"], "d1": mv["1d%"], "d5": mv["5d%"], "date": mv["date"]},
                  "filings": [{"d": f["date"][:11], "t": f["subject"], "s": f["detail"], "u": f["file"]} for f in fl],
                  "news": news})

eps = section("New posts and episodes").strip()
print(json.dumps({"date": date, "markets": markets, "stories": stories, "policy": policy, "names": names,
                  "other": [] if "_nothing new_" in eps else bullets(eps)}, ensure_ascii=False, indent=1))
