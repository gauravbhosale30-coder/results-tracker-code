"""Older annual P&L and balance sheet for companies whose NSE filings start late (BSE-only before).

NSE's filings give these companies two years at most, and BSE refuses GitHub's servers. Screener
compiles each company's annual results; we take its tables only as a candidate source and check
them against our own NSE filing figures for the years both cover before anything goes on the site.

CODES=A,B  NSE symbols.  Writes data/annual/screener.csv (symbol, basis, table, row, period, value).
"""
import csv, os, re, time

import requests
from bs4 import BeautifulSoup

CODES = [c.strip() for c in (os.environ.get("CODES") or "").split(",") if c.strip()]
OUT = "data/annual/screener.csv"
if not CODES and os.environ.get("OF"):        # full run: every universe company with an NSE code, split into OF shards
    syms = sorted({r["NSE Code"].strip() for r in csv.DictReader(open("data/universe.csv", encoding="utf-8")) if r["NSE Code"].strip()})
    i, of = int(os.environ["SHARD"]), int(os.environ["OF"])
    CODES = syms[i::of]
    OUT = f"out/screener_{i}.csv"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/124.0 Safari/537.36"}


def num(t):
    t = t.replace(",", "").replace("%", "").strip()
    return t if re.fullmatch(r"-?\d+(\.\d+)?", t) else ""


rows = []
for sym in CODES:
    for basis, path in (("consolidated", "consolidated/"), ("standalone", "")):
        url = f"https://www.screener.in/company/{sym}/{path}"
        r = None
        for wait in (0, 30, 90):                # back off if Screener asks us to slow down
            time.sleep(wait)
            try:
                r = requests.get(url, headers=H, timeout=40)
            except requests.RequestException as e:
                print(sym, basis, "failed", type(e).__name__)
                r = None
                continue
            if r.status_code != 429:
                break
        if r is None:
            continue
        print(sym, basis, r.status_code, flush=True)
        if not r.ok:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        for table_id in ("quarters", "profit-loss", "balance-sheet", "cash-flow"):
            sec = soup.find("section", id=table_id)
            tbl = sec.find("table") if sec else None
            if not tbl:
                continue
            heads = [th.get_text(strip=True) for th in tbl.find("thead").find_all("th")][1:]
            for tr in tbl.find("tbody").find_all("tr"):
                cells = tr.find_all("td")
                if not cells:
                    continue
                name = re.sub(r"\s*\+\s*$", "", cells[0].get_text(" ", strip=True))
                for h, td in zip(heads, cells[1:]):
                    v = num(td.get_text(strip=True))
                    if v != "":
                        rows.append(dict(symbol=sym, basis=basis, table=table_id, row=name, period=h, value=v,
                                         source=url))
        time.sleep(3)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
old = [r for r in csv.DictReader(open(OUT, encoding="utf-8"))] if os.path.exists(OUT) else []
old = [r for r in old if r["symbol"] not in CODES]
with open(OUT, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["symbol", "basis", "table", "row", "period", "value", "source"])
    w.writeheader()
    w.writerows(old + rows)
print(len(rows), "values")
