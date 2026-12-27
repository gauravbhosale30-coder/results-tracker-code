"""Sector rotation tracker: where each of the 15 value chains (and their sub-industries) stands today.

Two separate reads per sector, built from EVERY listed company we track in it, not only the ones whose calls we read:
  Cheap or dear  - the sector's median multiple against its own 3-year history, and how many of its companies trade
                   below their own 3-year median. The multiple follows macro/valuation_basis.csv (P/E, P/B, EV/EBITDA
                   or Mcap/Sales by chain, with sub-industry overrides). Multiples come from our own filing figures
                   (data/fin) and NSE closing prices (data/prices), same formulas as build_valuation.py.
  Trend          - equal-weight price index of the sector's companies against the whole tracked universe: 200-day
                   average, relative strength, breadth (share of companies above their 50/200-day averages) and
                   52-week highs vs lows. Returns use NSE's adjusted previous close, so splits and bonuses don't
                   show as crashes.
Added where we have them: concall demand and margin scores (analysis/*company_scores.json), the 10-year valuation
percentile of the companies we read, and each sub-industry's peak and trough signs from sector_rules.csv.
US: the 11 S&P 500 sector ETFs against SPY (trend only), if yfinance is installed.

Run from the folder holding data/: python build_sectors.py  ->  data/sectors/<date>.json and data/sectors/latest.json
"""
import csv, glob, json, os, re, statistics as st
from datetime import date, timedelta

D = "data"
CYCLE = os.environ.get("CYCLE")                # 1 = sector-cycle preview: 10-year history, writes sectors/cycle.json
HOLD = ("Investment Company", "Holding Company")   # preview only: one Financials sub-industry, valued on P/B
num = lambda v: float(v) if v not in (None, "") else None
med = lambda xs: st.median(xs) if xs else None


def pctile(x, xs):
    return round(100 * sum(v <= x for v in xs) / len(xs)) if xs and x is not None else None


# ---------- membership: universe industry -> sector_rules sub-industry -> value chain ----------
rules = {r["Sub-industry"]: r for r in csv.DictReader(open(f"{D}/sector_rules.csv", encoding="utf-8"))}
members = {}                                   # NSE symbol -> dict(name, chain, sub)
unmapped = 0
for r in csv.DictReader(open(f"{D}/universe.csv", encoding="utf-8")):
    sym, rule = r["NSE Code"].strip(), rules.get(r["Industry"].strip())
    if CYCLE and r["Industry"].strip() in HOLD:
        rule = {"Value chain": "10 Financials", "Sub-industry": "Holding & Investment Companies", "Type": "Holding"}
    if not sym:
        continue
    if not rule:
        unmapped += 1
        continue
    members[sym] = dict(name=r["Name"], chain=rule["Value chain"], sub=rule["Sub-industry"])

basis_chain, basis_sub = {}, {}
for r in csv.DictReader(open(f"{D}/macro/valuation_basis.csv", encoding="utf-8")):
    (basis_chain if r["scope"] == "chain" else basis_sub)[r["match"]] = (r["basis"], r["second"])
if CYCLE:
    basis_sub["Holding & Investment Companies"] = ("pb", "pe")
LABEL = dict(pe="P/E", pb="P/B", ev_ebitda="EV/EBITDA", mcap_sales="Mcap/Sales")


def basis_for(chain, sub):
    b = basis_sub.get(sub) or basis_chain.get(chain) or ("pe", "pb")
    return [x for x in b if x in LABEL] or ["pe"]


# ---------- filings ----------
fin = {}
for p in sorted(glob.glob(f"{D}/fin/*.csv")) + (glob.glob(f"{D}/fin_old/*.csv") if CYCLE else []):
    if p.endswith("test.csv"):
        continue
    for r in csv.DictReader(open(p, encoding="utf-8")):
        if r["symbol"] in members:
            fin.setdefault((r["symbol"], r["basis"]), []).append(r)


PL = ("sales", "other_income", "total_income", "expenses", "interest", "depreciation", "exceptional", "pbt", "tax", "pat", "pat_owners")


def prep(sym):
    """Quarters, balance sheets and share capital for one company, on its main basis (as build_valuation.py)."""
    def latest(b):
        return max((r["end"] for r in fin.get((sym, b), []) if r["instant"] == "0"), default="")
    b = "consolidated" if (sym, "consolidated") in fin and latest("consolidated") >= latest("standalone") else "standalone"
    rs = fin.get((sym, b), [])
    q = {}
    for r in rs:
        if r["instant"] == "0" and r["start"] and 85 <= (date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])).days <= 95:
            q[r["end"]] = r
    if CYCLE:                                  # quarter not filed on its own (often Q4): year-to-date minus the one before
        per = {(r["start"], r["end"]): r for r in rs if r["instant"] == "0" and r["start"]}

        def back3(e):                          # the month-end three months before e
            ed = date.fromisoformat(e)
            return ((date(ed.year, ed.month - 2, 1) if ed.month > 2 else date(ed.year - 1, ed.month + 10, 1)) - timedelta(days=1)).isoformat()

        def minus(r, prev, start, end=None):
            d = dict(r, start=start, end=end or r["end"])
            for k in PL:
                x, y = num(r.get(k)), num(prev.get(k))
                d[k] = "" if x is None or y is None else str(x - y)
            return d
        for (a, e), r in list(per.items()):    # missing first quarter of a pair: half-year minus its second quarter
            pe_ = back3(e)
            if (date.fromisoformat(e) - date.fromisoformat(a)).days > 170 and e in q and (a, pe_) not in per:
                per[(a, pe_)] = minus(r, q[e], a, pe_)
                if pe_ not in q and 85 <= (date.fromisoformat(pe_) - date.fromisoformat(a)).days <= 95:
                    q[pe_] = per[(a, pe_)]
        for (a, e), r in per.items():
            if e in q or (date.fromisoformat(e) - date.fromisoformat(a)).days < 170:
                continue
            pe_ = back3(e)
            if (prev := per.get((a, pe_))):
                q[e] = minus(r, prev, (date.fromisoformat(pe_) + timedelta(days=1)).isoformat())
    if CYCLE and len(q) >= 3:                  # drop a quarter filed in the wrong units: sales 10x both neighbours
        ks = sorted(q)
        sv = [num(q[k].get("sales")) or 0 for k in ks]
        bad = {ks[i] for i in range(1, len(ks) - 1) if sv[i - 1] > 0 and sv[i + 1] > 0 and sv[i] > 10 * max(sv[i - 1], sv[i + 1])}
        q = {k: r for k, r in q.items() if k not in bad}
    bs = sorted((r for r in rs if r["instant"] == "1" and num(r.get("other_equity")) is not None), key=lambda r: r["end"])
    cap = sorted((r for r in rs if num(r.get("paid_up_capital")) and num(r.get("face_value"))), key=lambda r: r["end"])
    return dict(q=[q[k] for k in sorted(q)], bs=bs, cap=cap, basis=b)


F = {s: prep(s) for s in {k[0] for k in fin}}

# Screener's annual tables (Rs crore), CYCLE only: P&L for years before the filings' quarters, balance sheets for all years
ANN = {}                                       # (symbol, basis) -> {year-end date: dict}
MON = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
AMAP = {"Sales": "sales", "Revenue": "sales", "Operating Profit": "ebitda", "Financing Profit": "ebitda",
        "Other Income": "other_income", "Interest": "interest", "Depreciation": "depreciation", "Net Profit": "pat",
        "Equity Capital": "eqcap", "Reserves": "reserves", "Borrowings": "debt", "Borrowing": "debt"}
if CYCLE:
    import calendar
    for p in glob.glob(f"{D}/annual/screener_full/*.csv"):
        for r in csv.DictReader(open(p, encoding="utf-8")):
            k, m = AMAP.get(r["row"]), re.fullmatch(r"([A-Z][a-z]{2}) (\d{4})", r["period"])
            if r["table"] not in ("profit-loss", "balance-sheet") or not k or not m or r["symbol"] not in members:
                continue
            y, mo = int(m[2]), MON[m[1]]
            end = f"{y}-{mo:02d}-{calendar.monthrange(y, mo)[1]:02d}"
            ANN.setdefault((r["symbol"], r["basis"]), {}).setdefault(end, {})[k] = float(r["value"]) * 1e7


def ann(sym, cutoff):
    """Latest Screener year that ended at least 60 days before `cutoff`'s month-end, on the company's main basis."""
    b = (F.get(sym) or {}).get("basis") or "consolidated"
    a = ANN.get((sym, b)) or ANN.get((sym, "consolidated" if b == "standalone" else "standalone")) or {}
    ends = [e for e in a if e <= cutoff]
    if not ends or (date.fromisoformat(cutoff) - date.fromisoformat(max(ends))).days > 400:
        return None                            # no year, or the latest is too old to stand for "now"
    return a[max(ends)]

CA = {}                                        # symbol -> [(ex_date, factor)]: splits/bonuses since each filing
if CYCLE and os.path.exists(f"{D}/corp_actions.csv"):
    for r in csv.DictReader(open(f"{D}/corp_actions.csv")):
        CA.setdefault(r["symbol"], []).append((r["ex_date"], float(r["factor"])))


def multiples(sym, price, cutoff=None, on=None):
    """All multiples for one company at a price, using filings that ended on or before `cutoff` (None = all filed)."""
    f = F.get(sym)
    if not f or price is None:
        return None
    ok = lambda r: cutoff is None or r["end"] <= cutoff
    q4 = [r for r in f["q"] if ok(r)][-4:]
    cap = next((r for r in reversed(f["cap"]) if ok(r)), None)
    full = len(q4) == 4 and (date.fromisoformat(q4[-1]["end"]) - date.fromisoformat(q4[0]["end"])).days <= 300
    a = ann(sym, (date.fromisoformat(cutoff) - timedelta(days=10)).isoformat()) if CYCLE and cutoff else None
    if not full and not (a and "sales" in a):
        return None
    if not cap and CYCLE and f["cap"]:         # before the first filing: its share count, undone for later splits/bonuses
        cap0 = f["cap"][0]
        mcap = price * num(cap0["paid_up_capital"]) / num(cap0["face_value"])
        for ex, fac in CA.get(sym, []):
            if (on or "") < ex <= cap0["end"]:
                mcap /= fac
    elif cap:
        mcap = price * num(cap["paid_up_capital"]) / num(cap["face_value"])
        for ex, fac in CA.get(sym, []):        # share count moved after that quarter end, price already did
            if cap["end"] < ex <= (on or "9999"):
                mcap *= fac
    else:
        return None
    if full:
        g = lambda k: sum(num(r.get(k)) or 0 for r in q4)
        pat = sum(num(r.get("pat_owners")) or num(r.get("pat")) or 0 for r in q4)
        pat -= 0.75 * g("exceptional")        # one-off gains/losses out of P/E (taxed at ~25%)
        ebitda = g("pbt") + g("interest") + g("depreciation") - g("other_income") - g("exceptional")
        sales = g("sales")
    else:                                      # Screener's latest full year (CYCLE, before the quarters start)
        g = lambda k: a.get(k) or 0
        pat, ebitda, sales = g("pat"), g("ebitda"), g("sales")
    b = next((r for r in reversed(f["bs"]) if ok(r)), None)
    if CYCLE and a and "eqcap" in a:           # one balance-sheet source across the years: Screener's
        b = dict(paid_up_capital=a["eqcap"], other_equity=a.get("reserves") or 0, borrowings=a.get("debt") or 0)
    out = dict(mcap_cr=mcap / 1e7)
    if pat > 0:
        out["pe"] = mcap / pat
    if sales > 0:
        out["mcap_sales"] = mcap / sales
    if b:
        eq = (num(b.get("paid_up_capital")) or num((cap or {}).get("paid_up_capital")) or 0) + (num(b.get("other_equity")) or 0)
        if eq > 0:
            out["pb"] = mcap / eq
        debt = sum(num(b.get(k)) or 0 for k in ("borrowings_nc", "borrowings_c")) or (num(b.get("borrowings")) or 0)
        cash = 0 if CYCLE else (num(b.get("cash")) or 0) + (num(b.get("bank_balances")) or 0)   # Screener has no cash line
        lender = sales and g("interest") / sales > 0.3
        if ebitda > 0 and not lender:
            out["ev_ebitda"] = (mcap + debt - cash) / ebitda
    return out


# ---------- prices ----------
files = sorted(p for p in glob.glob(f"{D}/prices/*.csv") if os.path.basename(p)[:4].isdigit())
close, prev = {}, {}                           # date -> {sym: close}, {sym: adjusted prev close}
for p in files:
    dt = os.path.basename(p)[:10]
    c, pc = {}, {}
    for r in csv.DictReader(open(p, encoding="utf-8")):
        if r["symbol"] in members and num(r["close"]):
            c[r["symbol"]], pc[r["symbol"]] = num(r["close"]), num(r["prev_close"])
    close[dt], prev[dt] = c, pc
dates = sorted(close)
asof = dates[-1]

# trailing run of consecutive trading days (month-end-only files further back are for valuation history)
daily = [asof]
for d in reversed(dates[:-1]):
    if (date.fromisoformat(daily[0]) - date.fromisoformat(d)).days > 6:
        break
    daily.insert(0, d)

# month-end dates for valuation history (last file of each month, 3 years back, excluding the current month)
month_last = {}
for d in dates:
    if d[:7] < asof[:7] and d >= (date.fromisoformat(asof) - timedelta(days=3700 if CYCLE else 1100)).isoformat():
        month_last[d[:7]] = d
hist_dates = sorted(month_last.values())


def lag(d, days=50):                           # results are filed up to ~45 days after the quarter ends
    return (date.fromisoformat(d) - timedelta(days=days)).isoformat()


# adjusted daily returns per company
ret = {s: {} for s in members}
for i, d in enumerate(daily[1:], 1):
    for s, c in close[d].items():
        pc = prev[d].get(s)
        if pc and close[daily[i - 1]].get(s) is not None:
            ret[s][d] = max(min(c / pc - 1, 0.25), -0.25)


def adj_series(s):
    lvl, out = 1.0, []
    for d in daily:
        if d in ret[s]:
            lvl *= 1 + ret[s][d]
        out.append(lvl if (d in close and s in close[d]) else None)
    return out


ADJ = {s: adj_series(s) for s in members}


def ew_index(syms):
    lvl, out = 1.0, [1.0]
    for d in daily[1:]:
        rs = [ret[s][d] for s in syms if d in ret[s]]
        lvl *= 1 + (st.mean(rs) if rs else 0)
        out.append(lvl)
    return out


def sma(xs, n):
    xs = [x for x in xs[-n:] if x is not None]
    return sum(xs) / len(xs) if xs else None


def breadth(syms, n, back=0):
    above = tot = 0
    for s in syms:
        a = ADJ[s][: len(daily) - back] if back else ADJ[s]
        pts = [x for x in a[-n:] if x is not None]
        if len(pts) >= n * 0.8 and a[-1] is not None:
            tot += 1
            above += a[-1] > sum(pts) / len(pts)
    return round(100 * above / tot) if tot else None


def highs_lows(syms, window=10):
    hi = lo = 0
    for s in syms:
        a = [x for x in ADJ[s] if x is not None]
        if len(a) < 200:
            continue
        for k in range(1, window + 1):
            past = a[-250 - k + 1: len(a) - k + 1]
            if past and past[-1] >= max(past):
                hi += 1
                break
        for k in range(1, window + 1):
            past = a[-250 - k + 1: len(a) - k + 1]
            if past and past[-1] <= min(past):
                lo += 1
                break
    return hi, lo


UNI = ew_index(list(members))


def chg(xs, n):
    return round(100 * (xs[-1] / xs[-1 - n] - 1), 1) if len(xs) > n and xs[-1 - n] else None


def trend(syms):
    n = len(daily)
    if n < 60:
        return dict(label="Not enough price history yet", days=n)
    idx = ew_index(syms)
    rs = [a / b for a, b in zip(idx, UNI)]
    long = min(200, n)
    t = dict(days=n, idx_1m=chg(idx, 21), idx_3m=chg(idx, 63), rs_1m=chg(rs, 21), rs_3m=chg(rs, 63),
             above_200=idx[-1] > sma(idx, long), rs_above_200=rs[-1] > sma(rs, long),
             rs_3m_high=rs[-1] >= 0.99 * max(rs[-63:]),
             breadth_50=breadth(syms, 50), breadth_50_prev=breadth(syms, 50, back=20), breadth_200=breadth(syms, long))
    t["highs"], t["lows"] = highs_lows(syms) if n >= 200 else (None, None)
    up = sum([t["above_200"], t["rs_above_200"], (t["breadth_200"] or 0) >= 50, (t["highs"] or 0) > (t["lows"] or 0)])
    db = (t["breadth_50"] or 0) - (t["breadth_50_prev"] or 0)
    t["breadth_50_change"] = db
    b50, b200, rs1 = t["breadth_50"] or 0, t["breadth_200"] or 0, t["rs_1m"] or 0
    if not t["above_200"] and rs1 > 0 and (db >= 10 or b50 >= b200 + 10):
        t["label"] = "Bottoming"               # still below its 200-day line, but more stocks turning up and beating the market
    elif t["above_200"] and rs1 < 0 and db <= -10:
        t["label"] = "Topping"
    elif t["above_200"] and t["rs_above_200"] and b200 >= 50:
        t["label"] = "Trending up"
    elif not t["above_200"] and not t["rs_above_200"] and b200 < 40:
        t["label"] = "Trending down"
    else:
        t["label"] = "Mixed"
    t["score_up"] = up
    if n < 200:
        t["note"] = f"only {n} trading days of prices; 200-day figures use {n}"
    return t


# ---------- valuation: now and month-end history ----------
now_px = close[asof]
VAL_NOW = {s: multiples(s, now_px.get(s), on=asof) for s in members}
VAL_HIST = {d: {s: multiples(s, close[d].get(s), lag(d), d) for s in members} for d in hist_dates}


def valuation(syms, chain, sub):
    bases = basis_for(chain, sub)
    # use the first basis that at least half the companies have now, else the second
    m = next((b for b in bases if sum(1 for s in syms if (VAL_NOW[s] or {}).get(b)) >= max(2, len(syms) / 2)), bases[0])
    cur = {s: VAL_NOW[s][m] for s in syms if (VAL_NOW[s] or {}).get(m)}
    hist = []                                  # skip early months where filings cover too few of today's companies
    for d in hist_dates:
        xs = [v[m] for s in syms if (v := VAL_HIST[d][s]) and v.get(m)]
        if xs and len(xs) >= 0.6 * len(cur):
            hist.append(med(xs))
    now = med(list(cur.values()))
    below_own = n_own = 0
    for s, v in cur.items():
        own = [VAL_HIST[d][s][m] for d in hist_dates if VAL_HIST[d][s] and VAL_HIST[d][s].get(m)]
        if len(own) >= 12:
            n_own += 1
            below_own += v < st.median(own)
    sector_hist_med = med(hist)
    below_sector_hist = sum(v < sector_hist_med for v in cur.values()) if sector_hist_med else None
    pct = pctile(now, hist) if len(hist) >= 12 else None
    label = ("Not enough valuation history yet" if pct is None else
             "Cheap" if pct <= 30 else "Dear" if pct >= 70 else "Fair")
    return dict(basis=m, basis_label=LABEL[m], n_valued=len(cur), median_now=round(now, 2) if now else None,
                median_3y=round(sector_hist_med, 2) if sector_hist_med else None, pct_3y=pct, months=len(hist),
                below_own_3y=below_own, n_own_3y=n_own, below_sector_3y=below_sector_hist, label=label)


# ---------- concall scores and 10-year percentiles for the companies we read ----------
sc_path = sorted(glob.glob(f"{D}/analysis/*company_scores.json"))
SC = {r["code"]: r for r in json.load(open(sc_path[-1]))} if sc_path else {}
QS = sorted({k for r in SC.values() for k in r.get("sc", {}) if "_" not in k},
            key=lambda k: (k[-2:], k[1]))   # Q1FY26.. -> sort by FY then quarter


def concall(syms):
    rs = [SC[s] for s in syms if s in SC]
    if not rs or len(QS) < 2:
        return None
    a, b = QS[-1], QS[-2]
    avg = lambda key: round(st.mean(v), 2) if (v := [r["sc"][key] for r in rs if r.get("sc", {}).get(key) is not None]) else None
    p10 = [r["pct"] for r in rs if r.get("pct") is not None]
    return dict(n=len(rs), quarter=a, prev=b, demand=avg(f"{a}_D"), demand_prev=avg(f"{b}_D"),
                margin=avg(f"{a}_M"), margin_prev=avg(f"{b}_M"), total=avg(a), total_prev=avg(b),
                pct10_median=round(st.median(p10)) if p10 else None, pct10_n=len(p10))


def read_line(v, t, c):
    bits = []
    if v.get("pct_3y") is not None:
        bits.append(f"median {v['basis_label']} {v['median_now']}x, {v['pct_3y']}th percentile of its 3-year range; "
                    f"{v['below_own_3y']} of {v['n_own_3y']} companies below their own 3-year median")
    elif v.get("median_now"):
        bits.append(f"median {v['basis_label']} {v['median_now']}x (history still filling)")
    if t.get("breadth_50") is not None:
        bits.append(f"{t['breadth_50']}% of companies above their 50-day average ({t['breadth_50_change']:+d} pts in 20 days), "
                    f"relative strength {t["rs_1m"] if t.get("rs_1m") is not None else "n/a"}% over 1 month")
    if c and c.get("demand") is not None and c.get("demand_prev") is not None:
        bits.append(f"concall demand {c['demand_prev']} to {c['demand']}, margin {c['margin_prev']} to {c['margin']} "
                    f"({c['n']} calls)")
    return "; ".join(bits)


def block(syms, chain, sub=None):
    v, t, c = valuation(syms, chain, sub), trend(syms), concall(syms)
    return dict(n=len(syms), valuation=v, trend=t, concall=c, read=read_line(v, t, c))


chains = {}
for s, m in members.items():
    chains.setdefault(m["chain"], {}).setdefault(m["sub"], []).append(s)

out_chains = []
for ch in sorted(chains, key=lambda c: int(c.split()[0])):
    subs = chains[ch]
    allsyms = [s for v in subs.values() for s in v]
    row = dict(chain=ch, **block(allsyms, ch), subs=[])
    for sub in sorted(subs):
        if len(subs[sub]) >= 3:
            r = rules.get(sub, {})
            row["subs"].append(dict(sub=sub, type=r.get("Type", ""), peak_signs=r.get("Peak signs", ""),
                                    trough_signs=r.get("Trough signs", ""), **block(subs[sub], ch, sub)))
    out_chains.append(row)


# ---------- sector-cycle preview (CYCLE=1): where each sector sits in its own history ----------
def pos(x, xs):                                # 0 = bottom of its own range, 1 = top
    lo, hi = min(xs), max(xs)
    return round((x - lo) / (hi - lo), 3) if hi > lo else 0.5


def ttm(sym, qe):
    f = F.get(sym)
    q4 = [r for r in f["q"] if r["end"] <= qe][-4:] if f else []
    if len(q4) < 4 or q4[-1]["end"] != qe or (date.fromisoformat(qe) - date.fromisoformat(q4[0]["end"])).days > 300:
        a = (ANN.get((sym, f["basis"])) or {}).get(qe) if f else None   # a Screener year ending here
        if a and a.get("sales"):
            return dict(sales=a["sales"], ti=a["sales"] + (a.get("other_income") or 0), pat=a.get("pat") or 0,
                        ebitda=a.get("ebitda") or 0)
        return None
    g = lambda k: sum(num(r.get(k)) or 0 for r in q4)
    return dict(sales=g("sales"), ti=g("total_income") or g("sales") + g("other_income"),
                pat=sum(num(r.get("pat_owners")) or num(r.get("pat")) or 0 for r in q4) - 0.75 * g("exceptional"),
                ebitda=g("pbt") + g("interest") + g("depreciation") - g("other_income") - g("exceptional"))


def cycle(syms, chain, sub=None, force=None):
    v = valuation(syms, chain, sub)
    m = force or v["basis"]
    if force:                                  # P/E view for sectors whose own basis needs a balance sheet (2022 on)
        cur = [x[m] for s in syms if (x := VAL_NOW[s]) and x.get(m)]
        v = dict(v, n_valued=len(cur), median_now=round(med(cur), 2) if cur else None)
    ser = []
    for d in hist_dates:
        xs = [x[m] for s in syms if (x := VAL_HIST[d][s]) and x.get(m)]
        if xs and len(xs) >= max(3, 0.5 * sum(1 for s in syms if s in close[d])):   # half of those listed then
            ser.append((d[:7], round(med(xs), 2)))
    now = v["median_now"]
    out = dict(n=len(syms), basis=m, basis_label=LABEL[m], n_valued=v["n_valued"], now=now, series=ser)
    if now and len(ser) >= 24:
        xs = [x for _, x in ser] + [now]
        hs = sorted(x for _, x in ser)
        out.update(pos=pos(now, xs), lo=min(xs), hi=max(xs), years=round(len(ser) / 12, 1), pct=pctile(now, hs),
                   p20=hs[int(0.2 * (len(hs) - 1))], p80=hs[int(0.8 * (len(hs) - 1))],
                   avg={f"{k}y": round(st.mean(xs[-12 * k - 1:-1]), 2) for k in (3, 5, 10) if len(ser) >= 12 * k})
        first = ser[0][0]
        d0 = next(d for d in hist_dates if d[:7] == first)
        out["full_history"] = sum(1 for s in syms if (VAL_NOW[s] or {}).get(m) and (VAL_HIST[d0][s] or {}).get(m))
        out["history_from"] = first
        out["zone"] = "hot" if out["pct"] >= 80 else "bottom" if out["pct"] <= 20 else "mid"   # vs its own past months
    if force:
        return out
    if m != "pe" and sub is None:
        a = cycle(syms, chain, sub, "pe")
        out["alt"] = {k: a.get(k) for k in ("basis_label", "now", "pos", "pct", "years", "series", "full_history", "history_from", "zone")}
    # earnings: margin and growth from the same companies' trailing 12 months
    fin_chain = chain.startswith("10 ")
    margin_s, growth_s, pat_g = [], [], []
    for i, qe in enumerate(QE):
        cur = {s: t for s in syms if (t := TT[qe].get(s))}
        if len(cur) < max(3, 0.5 * NQ.get(chain if sub is None else sub, 0)):
            continue
        ms = [t["pat" if fin_chain else "ebitda"] / d for t in cur.values() if (d := t["ti" if fin_chain else "sales"]) > 0]
        if ms:                                 # median company margin, so one giant doesn't set the sector's line
            margin_s.append((qe[:7], round(100 * med(ms), 1)))
        if i >= 4:
            both = [s for s in cur if TT[QE[i - 4]].get(s)]
            a = sum(cur[s]["sales"] for s in both); b = sum(TT[QE[i - 4]][s]["sales"] for s in both)
            pg = [cur[s]["pat"] / TT[QE[i - 4]][s]["pat"] - 1 for s in both if cur[s]["pat"] > 0 and TT[QE[i - 4]][s]["pat"] > 0]
            if b > 0:
                growth_s.append((qe[:7], round(100 * (a / b - 1), 1), len(both)))
            if pg:                             # median company: a demerger gain or one giant can't swing it
                pat_g.append((qe[:7], round(100 * med(pg), 1), len(pg)))
    out["margin_label"] = "PAT / total income" if fin_chain else "EBITDA margin"
    out["margin"] = margin_s
    if len(margin_s) >= 8:
        xs = [x for _, x in margin_s]
        out["margin_pos"] = pos(xs[-1], xs)
    out["sales_growth"] = growth_s
    out["profit_growth"] = pat_g
    out["concall"] = concall(syms)
    return out


if CYCLE:
    QE = sorted({r["end"] for f in F.values() for r in f["q"] if r["end"][5:] in ("03-31", "06-30", "09-30", "12-31")}
                | {e for a in ANN.values() for e in a if e[5:] in ("03-31", "06-30", "09-30", "12-31")})
    TT = {qe: {s: ttm(s, qe) for s in members} for qe in QE}
    NQ = {}                                    # companies with trailing figures at the latest full quarter
    lastq = max((qe for qe in QE if sum(1 for t in TT[qe].values() if t) >= 0.5 * len(members)), default=QE[-1])
    for ch, subs in chains.items():
        NQ[ch] = sum(1 for v in subs.values() for s in v if TT[lastq].get(s))
        for sub, v in subs.items():
            NQ[sub] = sum(1 for s in v if TT[lastq].get(s))
    rows = []
    for ch in sorted(chains, key=lambda c: int(c.split()[0])):
        subs = chains[ch]
        allsyms = [s for v in subs.values() for s in v]
        row = dict(chain=ch, **cycle(allsyms, ch), subs=[], companies=[])
        for sub in sorted(subs, key=lambda k: -len(subs[k])):
            c = cycle(subs[sub], ch, sub) if len(subs[sub]) >= 3 else dict(n=len(subs[sub]))
            c.pop("concall", None)
            row["subs"].append(dict(sub=sub, **{k: c.get(k) for k in ("n", "basis_label", "now", "pos", "pct", "zone", "years", "n_valued")}))
        for s in allsyms:
            vv = VAL_NOW[s] or {}
            b = basis_for(ch, members[s]["sub"])[0]
            row["companies"].append(dict(sym=s, name=members[s]["name"], sub=members[s]["sub"], basis=LABEL[b],
                                         value=round(vv[b], 1) if vv.get(b) else None, mcap_cr=round(vv.get("mcap_cr") or 0)))
        row["companies"].sort(key=lambda r: -r["mcap_cr"])
        rows.append(row)
    res = dict(asof=asof, built=date.today().isoformat(), companies=len(members), unmapped=unmapped,
               months=len(hist_dates), first_month=hist_dates[0] if hist_dates else None, last_quarter=lastq,
               concall_quarter=QS[-1] if QS else None, india=rows)
    os.makedirs(f"{D}/sectors", exist_ok=True)
    json.dump(res, open(f"{D}/sectors/cycle.json", "w", encoding="utf-8"), indent=1, default=str)
    for r in rows:
        print(r["chain"], r["n"], r.get("zone"), r.get("pct"), r.get("pos"), r.get("full_history"), r.get("history_from"), r.get("margin_pos"), (r.get("alt") or {}).get("pct"))
    raise SystemExit


# ---------- US sectors ----------
US = dict(XLK="Technology", XLF="Financials", XLE="Energy", XLV="Health Care", XLI="Industrials",
          XLY="Consumer Discretionary", XLP="Consumer Staples", XLB="Materials", XLU="Utilities",
          XLRE="Real Estate", XLC="Communication Services")


def us_sectors():
    try:
        import yfinance as yf
    except ImportError:
        return dict(note="yfinance not installed; US sectors skipped")
    import time
    px = None
    for _ in range(3):                         # Yahoo sometimes answers empty; try again before giving up
        try:
            px = yf.download(["SPY", *US], period="2y", interval="1d", auto_adjust=True, progress=False)["Close"]
        except Exception:
            px = None
        if px is not None and len(px.dropna(how="all")) > 250:
            break
        time.sleep(20)
    else:
        return dict(note="Yahoo returned no US prices this run; US sectors will show on the next run")
    rows = []
    for tk, name in US.items():
        both = px[["SPY", tk]].dropna()
        if len(both) < 250:
            continue
        p, spy = list(both[tk]), list(both["SPY"])
        rs = [a / b for a, b in zip(p, spy)]
        t = dict(ticker=tk, sector=name, close=round(p[-1], 2), r_1m=chg(p, 21), r_3m=chg(p, 63),
                 rs_1m=chg(rs, 21), rs_3m=chg(rs, 63), above_200=p[-1] > sma(p, 200),
                 rs_above_200=rs[-1] > sma(rs, 200), rs_3m_high=rs[-1] >= 0.99 * max(rs[-63:]),
                 high_52w=p[-1] >= 0.98 * max(p[-252:]))
        t["label"] = ("Bottoming" if not t["above_200"] and (t["rs_1m"] or 0) >= 2 else
                      "Topping" if t["above_200"] and (t["rs_1m"] or 0) <= -3 and not t["rs_3m_high"] else
                      "Trending up" if t["above_200"] and t["rs_above_200"] else
                      "Trending down" if not t["above_200"] and not t["rs_above_200"] else "Mixed")
        rows.append(t)
    return dict(asof=str(px.dropna(how="all").index[-1].date()), sectors=rows)


result = dict(asof=asof, built=date.today().isoformat(), companies=len(members), unmapped_industries=unmapped,
              daily_days=len(daily), valuation_months=len(hist_dates), concall_quarter=QS[-1] if QS else None,
              method=__doc__.split("\n\n")[1].strip(), india=out_chains, us=us_sectors())
os.makedirs(f"{D}/sectors", exist_ok=True)
for p in (f"{D}/sectors/{asof}.json", f"{D}/sectors/latest.json"):
    json.dump(result, open(p, "w", encoding="utf-8"), indent=1, default=lambda x: bool(x) if isinstance(x, bool) else str(x))
print(f"{asof}: {len(members)} companies in {len(out_chains)} chains; {len(daily)} daily price days, "
      f"{len(hist_dates)} month-ends for valuation history")
