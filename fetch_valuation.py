"""Valuation snapshot for the tracking list, from Screener.

Reads  data/value_chain_leaders.csv
Writes data/valuation/<YYYY-MM-DD>.csv  one row per company

Per company: top ratios and compounded growth from the company page, plus
four valuation series from Screener's chart API (10 years): P/E, P/B,
EV/EBITDA and Market cap/Sales. Each series gives current, 5y and 10y median
and where the current value sits in its 10-year range (percentile).
Different sectors are valued on different bases; the report picks the basis,
this file just carries all four.

CODES (comma list) limits the run; blank = all companies.
"""
import csv, json, os, re, statistics, time
from datetime import date, timedelta
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

LIST = os.environ.get("LIST") or "data/value_chain_leaders.csv"
OUT = os.environ.get("OUT_FILE") or f"data/valuation/{date.today()}.csv"
CODES = [c.strip() for c in os.environ.get("CODES", "").split(",") if c.strip()]

SERIES = {  # short name -> Screener chart query
    "pe": "Price to Earning-Median PE-EPS",
    "pb": "Price to book value-Median PBV-Book value",
    "ev_ebitda": "EV Multiple-Median EV Multiple-EBITDA",
    "mcap_sales": "Market Cap to Sales-Median Market Cap to Sales-Sales",
}
RATIOS = {"Market Cap": "mcap_cr", "Current Price": "price", "Stock P/E": "pe_page",
          "Book Value": "book_value", "Dividend Yield": "div_yield",
          "ROCE": "roce", "ROE": "roe"}
GROWTH = {"Compounded Sales Growth": "sales_g", "Compounded Profit Growth": "profit_g",
          "Return on Equity": "roe_hist"}

s = requests.Session()
s.headers["User-Agent"] = "Mozilla/5.0"


def get(url):
    for attempt in range(4):
        try:
            r = s.get(url, timeout=30)
        except requests.RequestException:
            time.sleep(10)
            continue
        if r.status_code == 429:
            time.sleep(60 * (attempt + 1))
            continue
        return r
    return None


def num(t):
    m = re.search(r"-?\d[\d,]*\.?\d*", t or "")
    return float(m.group().replace(",", "")) if m else None


def stats(values, today=None):
    """values: [(iso_date, float)] -> current, 5y median, 10y median, 10y percentile."""
    today = today or date.today()
    v10 = [x for _, x in values]
    v5 = [x for d, x in values if d >= str(today - timedelta(days=1826))]
    if not v10:
        return {}
    cur = v10[-1]
    return {"cur": round(cur, 2),
            "med5": round(statistics.median(v5), 2) if v5 else None,
            "med10": round(statistics.median(v10), 2),
            "pct10": round(100 * sum(x <= cur for x in v10) / len(v10))}


def chart(cid, q, consolidated):
    url = (f"https://www.screener.in/api/company/{cid}/chart/?q={quote(q)}&days=3650"
           + ("&consolidated=true" if consolidated else ""))
    r = get(url)
    if r is None or not r.ok:
        return []
    try:
        sets = r.json()["datasets"]
    except (ValueError, KeyError):
        return []
    want = q.split("-")[0].lower()  # the chart also returns the median and base series
    ds = next((d["values"] for d in sets if str(d.get("metric", "")).lower() == want), None)
    if ds is None:
        print("  chart", q, "returned", [d.get("metric") for d in sets], flush=True)
        return []
    out = []
    for d, v in ds:
        try:
            x = float(v)
        except (TypeError, ValueError):
            continue
        if x > 0:  # negative P/E or EV multiple means losses; not a valuation level
            out.append((d, x))
    return out


def company(code):
    row = {"code": code}
    for path, cons in ((f"{quote(code)}/consolidated/", True), (f"{quote(code)}/", False)):
        r = get(f"https://www.screener.in/company/{path}")
        if r is not None and r.ok and "top-ratios" in r.text:
            break
    else:
        row["status"] = "page not found"
        return row
    soup = BeautifulSoup(r.text, "html.parser")
    row["basis"] = "consolidated" if cons else "standalone"
    for li in soup.select("#top-ratios li"):
        name = li.select_one(".name")
        key = RATIOS.get(name.get_text(strip=True)) if name else None
        if key:
            row[key] = num(li.select_one(".value").get_text(" ", strip=True))
    for t in soup.select("table.ranges-table"):
        key = GROWTH.get(t.select_one("th").get_text(strip=True) if t.select_one("th") else "")
        for tr in t.select("tr")[1:] if key else []:
            tds = [td.get_text(strip=True) for td in tr.select("td")]
            if len(tds) == 2:
                period = {"3 Years:": "3y", "5 Years:": "5y", "TTM:": "ttm",
                          "Last Year:": "1y"}.get(tds[0])
                if period:
                    row[f"{key}_{period}"] = num(tds[1])
    info = soup.select_one("[data-company-id]")
    if not info:
        row["status"] = "no company id"
        return row
    cid = info["data-company-id"]
    got = 0
    for short, q in SERIES.items():
        vals = chart(cid, q, cons)
        if not vals and cons:  # some companies keep chart history only on the standalone basis
            vals = chart(cid, q, False)
            row["chart_basis"] = "standalone"
        st = stats(vals)
        got += bool(st)
        for k, v in st.items():
            row[f"{short}_{k}"] = v
        time.sleep(1)
    row["status"] = "ok" if got == len(SERIES) else f"charts {got}/{len(SERIES)}"
    return row


def self_check():
    vals = [(f"20{y:02d}-01-01", float(y)) for y in range(17, 27)]
    st = stats(vals, today=date(2026, 12, 16))
    assert st == {"cur": 26.0, "med5": 24.0, "med10": 21.5, "pct10": 100}, st
    assert num("₹ 1,23,456.7 Cr.") == 123456.7


def main():
    self_check()
    rows = list(csv.DictReader(open(LIST)))
    codes = [r["Code"] for r in rows if not CODES or r["Code"] in CODES]
    meta = {r["Code"]: r for r in rows}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out = []
    for i, code in enumerate(codes, 1):
        row = company(code)
        m = meta[code]
        row.update({"value_chain": m["Value chain"], "sub_industry": m["Sub-industry"],
                    "read_mode": m["Read mode"]})
        out.append(row)
        print(i, code, row.get("status"), flush=True)
        if i % 50 == 0 or i == len(codes):
            write(out)
        time.sleep(1)


def write(out):
    # a rerun for some codes replaces only their rows in today's file
    done = {r["code"] for r in out}
    old = [r for r in csv.DictReader(open(OUT))] if os.path.exists(OUT) else []
    out = [r for r in old if r["code"] not in done] + out
    first = ["code", "value_chain", "sub_industry", "read_mode", "status", "basis"]
    rest = sorted({k for r in out for k in r} - set(first))
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=first + rest)
        w.writeheader()
        w.writerows(out)


if __name__ == "__main__":
    main()
