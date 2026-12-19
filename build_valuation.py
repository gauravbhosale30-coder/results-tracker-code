"""P/E, P/B and EV/EBITDA for every company, from our own filing figures and NSE's closing price.

shares      = paid-up equity capital / face value              (latest filing)
P/E         = market cap / net profit to owners, last 4 quarters
P/B         = market cap / (paid-up capital + other equity)    (latest balance sheet)
EV/EBITDA   = (market cap + borrowings - cash - bank balances) / EBITDA, last 4 quarters
EBITDA      = profit before tax + finance costs + depreciation - other income - exceptional items
Reads data/fin/*.csv and data/prices/latest.csv; writes data/valuation/latest.csv.
"""
import csv, glob
from datetime import date

f = lambda v: float(v) if v not in (None, "") else None
price = {r["symbol"]: r for r in csv.DictReader(open("data/prices/latest.csv"))}
rows = {}
for p in glob.glob("data/fin/*.csv"):
    if p.endswith("test.csv") and len(glob.glob("data/fin/*.csv")) > 1:
        continue
    for r in csv.DictReader(open(p, encoding="utf-8")):
        rows.setdefault((r["symbol"], r["basis"]), []).append(r)

out = []
for sym in sorted({k[0] for k in rows}):
    latest = lambda b: max((r["end"] for r in rows.get((sym, b), []) if r["instant"] == "0"), default="")
    basis = "consolidated" if latest("consolidated") >= latest("standalone") and (sym, "consolidated") in rows else "standalone"
    rs = rows[(sym, basis)]
    pr = price.get(sym)
    q = {}
    for r in rs:                                  # quarters: 3-month periods
        if r["instant"] == "0" and r["start"] and 85 <= (date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])).days <= 95:
            q[r["end"]] = r
    last4 = [q[k] for k in sorted(q)[-4:]]
    bs = sorted((r for r in rs if r["instant"] == "1" and f(r.get("other_equity")) is not None), key=lambda r: r["end"])
    cap = next((r for r in sorted(rs, key=lambda r: r["end"], reverse=True) if f(r.get("paid_up_capital")) and f(r.get("face_value"))), None)
    if not (pr and cap and len(last4) == 4):
        out.append(dict(symbol=sym, basis=basis, note="missing price, share capital or 4 quarters"))
        continue
    shares = f(cap["paid_up_capital"]) / f(cap["face_value"])
    mcap = f(pr["close"]) * shares
    pat = sum(f(r.get("pat_owners")) or f(r.get("pat")) or 0 for r in last4)   # filings tag owners' profit as 0 when not split
    ebitda = sum((f(r.get("pbt")) or 0) + (f(r.get("interest")) or 0) + (f(r.get("depreciation")) or 0)
                 - (f(r.get("other_income")) or 0) - (f(r.get("exceptional")) or 0) for r in last4)
    b = bs[-1] if bs else {}
    eq = (f(b.get("paid_up_capital")) or f(cap["paid_up_capital"])) + f(b["other_equity"]) if b else None
    debt = sum(f(b.get(k)) or 0 for k in ("borrowings_nc", "borrowings_c")) or (f(b.get("borrowings")) or 0)
    cash = (f(b.get("cash")) or 0) + (f(b.get("bank_balances")) or 0)
    ev = mcap + debt - cash
    sales4 = sum(f(r.get("sales")) or 0 for r in last4)
    lender = sales4 and sum(f(r.get("interest")) or 0 for r in last4) / sales4 > 0.3   # EV/EBITDA means little for lenders
    out.append(dict(symbol=sym, basis=basis, price=pr["close"], price_date=pr["date"], mcap_cr=round(mcap / 1e7, 1),
                    pe=round(mcap / pat, 1) if pat > 0 else "", pb=round(mcap / eq, 2) if eq and eq > 0 else "",
                    ev_ebitda=round(ev / ebitda, 1) if ebitda > 0 and not lender else "",
                    ttm_to=last4[-1]["end"], bs_date=b.get("end", ""), note=""))
import os
os.makedirs("data/valuation", exist_ok=True)
cols = ["symbol", "basis", "price", "price_date", "mcap_cr", "pe", "pb", "ev_ebitda", "ttm_to", "bs_date", "note"]
with open("data/valuation/latest.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=cols)
    w.writeheader()
    w.writerows(out)
print(len(out), "companies,", sum(1 for r in out if r.get("pe")), "with P/E")
