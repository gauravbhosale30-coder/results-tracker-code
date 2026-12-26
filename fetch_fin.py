"""Quarterly P&L, half-yearly balance sheets and cash flows for every NSE company, from its results XBRL.

Two NSE lists cover the filings: corporates-financial-results (Apr 2022 to Sep 2024 quarters) and
integrated-filing-results (Dec 2024 onwards). Each XBRL file is reduced to one row per period with the
columns in COLS, so the output stays small. Annual figures are built later from the four quarters
(or the year column of the March filing where one is given).

SHARD=i/n picks every n-th symbol of NSE's equity list.  CODES=A,B overrides the list.
Writes data/fin/<i>.csv: symbol, basis, start, end, (instant), then one column per metric.
"""
import csv, io, os, re, time
import xml.etree.ElementTree as ET
import requests

COLS = {  # our column: XBRL elements, first one found wins
    "sales": ["RevenueFromOperations", "TotalRevenueFromOperations", "InterestEarned"],
    "other_income": ["OtherIncome"],
    "total_income": ["Income", "TotalIncome"],
    "expenses": ["Expenses", "TotalExpenses"],
    "materials": ["CostOfMaterialsConsumed"],
    "purchases": ["PurchasesOfStockInTrade"],
    "inventory_change": ["ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade"],
    "employee": ["EmployeeBenefitExpense"],
    "interest": ["FinanceCosts", "InterestExpended"],
    "depreciation": ["DepreciationDepletionAndAmortisationExpense"],
    "other_exp": ["OtherExpenses"],
    "exceptional": ["ExceptionalItemsBeforeTax"],
    "pbt": ["ProfitBeforeTax", "ProfitLossBeforeTax", "ProfitLossFromOrdinaryActivitiesBeforeTax"],
    "op_profit_bank": ["OperatingProfitBeforeProvisionAndContingencies"],
    "provisions": ["ProvisionsOtherThanTaxAndContingencies"],
    "tax": ["TaxExpense"],
    "pat": ["ProfitLossForPeriod", "ProfitLossForThePeriod", "NetProfitLossForThePeriod"],
    "pat_owners": ["ProfitOrLossAttributableToOwnersOfParent"],
    "eps": ["BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations",
            "BasicEarningsLossPerShareFromContinuingOperations", "BasicEarningsPerShareAfterExtraordinaryItems"],
    "paid_up_capital": ["PaidUpValueOfEquityShareCapital", "EquityShareCapital", "Capital"],
    "face_value": ["FaceValueOfEquityShareCapital"],
    "other_equity": ["OtherEquity", "ReservesExcludingRevaluationReserves", "ReservesAndSurplus"],
    "equity": ["EquityAttributableToOwnersOfParent", "Equity"],
    "borrowings_nc": ["BorrowingsNoncurrent"],
    "borrowings_c": ["BorrowingsCurrent"],
    "borrowings": ["Borrowings"],
    "deposits": ["Deposits"],
    "advances": ["Advances"],
    "cash": ["CashAndCashEquivalents"],
    "bank_balances": ["BankBalanceOtherThanCashAndCashEquivalents"],
    "inventories": ["Inventories"],
    "receivables": ["TradeReceivablesCurrent", "TradeReceivables"],
    "ppe": ["PropertyPlantAndEquipment"],
    "cwip": ["CapitalWorkInProgress"],
    "total_assets": ["Assets"],
    "gross_npa": ["GrossNonPerformingAssets", "AmountOfGrossNonPerformingAssets"],
    "net_npa": ["NetNonPerformingAssets", "AmountOfNetNonPerformingAssets"],
    "gnpa_pct": ["PercentageOfGrossNpa", "PercentageOfGrossNonPerformingAssets"],
    "nnpa_pct": ["PercentageOfNpa", "PercentageOfNetNpa", "PercentageOfNetNonPerformingAssets"],
    "crar": ["CapitalAdequacyRatioBaselIII", "CapitalAdequacyRatio"],
    "cfo": ["CashFlowsFromUsedInOperatingActivities"],
    "cfi": ["CashFlowsFromUsedInInvestingActivities"],
    "cff": ["CashFlowsFromUsedInFinancingActivities"],
    "capex": ["PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"],
}
WANT = {e: c for c, els in COLS.items() for e in els}
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Referer": "https://www.nseindia.com/"}
s = requests.Session()
s.headers.update(H)


def api(path, params):
    for wait in (0, 15, 45):
        if wait or not s.cookies:
            time.sleep(wait)
            s.cookies.clear()
            try:
                s.get("https://www.nseindia.com/", timeout=30)
            except requests.RequestException:
                continue
        try:
            r = s.get("https://www.nseindia.com/api/" + path, params=params, timeout=60)
            if r.text.lstrip()[:1] in "[{":
                j = r.json()
                return j if isinstance(j, list) else j.get("data", [])
        except requests.RequestException:
            pass
    return None


def filings(sym):
    old = api("corporates-financial-results", {"index": "equities", "symbol": sym, "period": "Quarterly"}) or []
    new = api("integrated-filing-results", {"index": "equities", "type": "Integrated Filing- Financials",
                                            "symbol": sym, "page": 1, "size": 60}) or []
    out = {}
    if os.environ.get("OLD"):  # 10-year backfill: only the filings before Apr 2022, which data/fin lacks
        old, new = [x for x in old if x.get("toDate", "")[-4:] < "2022" or x.get("toDate", "")[3:] in ("Mar-2022",)], []
    for x in old + new:
        url = x.get("xbrl") or ""
        if url.lower().endswith(".xml"):
            cons = str(x.get("consolidated", "")).lower()
            out[url] = "standalone" if ("non" in cons or "stand" in cons) else "consolidated"
    return out


def local(t):
    return t.split("}", 1)[-1]


def parse(raw, dump=False):
    root = ET.fromstring(raw)
    if dump:
        print("  elements:", " ".join(sorted({local(e.tag) for e in root.iter() if e.get("contextRef")}))[:6000])
    ctx = {}
    for c in root.iter():
        if local(c.tag) == "context":
            d = {local(e.tag): (e.text or "").strip() for e in c.iter()}
            if "explicitMember" not in d and "typedMember" not in d:
                ctx[c.get("id")] = (d.get("startDate", ""), d.get("endDate", "") or d.get("instant", ""),
                                    "instant" in d)
    # Pre-2022 NSE files (BSE taxonomy) leave their main contexts undefined: OneD = the quarter, FourD = year to date,
    # OneI = quarter-end instant. Their dates sit in the file's own date elements.
    dates = {local(e.tag): (e.text or "").strip()[:10] for e in root.iter()
             if local(e.tag) in ("DateOfStartOfReportingPeriod", "DateOfEndOfReportingPeriod", "DateOfStartOfFinancialYear")}
    q1, fy0 = dates.get("DateOfEndOfReportingPeriod", ""), dates.get("DateOfStartOfFinancialYear", "")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", q1):  # their "reporting period" start is the year start, so the quarter is the 3 months to q1
        y, m = int(q1[:4]), int(q1[5:7]) - 2
        q0 = f"{y if m > 0 else y - 1}-{(m if m > 0 else m + 12):02d}-01"
        for cid, k in (("OneD", (q0, q1, False)), ("OneI", ("", q1, True)), ("FourD", (fy0, q1, False))):
            if cid not in ctx and (k[2] or k[0]):
                ctx[cid] = k
    rows = {}
    for e in root.iter():
        col = WANT.get(local(e.tag))
        k = ctx.get(e.get("contextRef"))
        if not col or not k or not re.fullmatch(r"-?\d+(\.\d+)?", (e.text or "").strip()):
            continue
        row = rows.setdefault(k, {})
        if col not in row or COLS[col].index(local(e.tag)) < row["_" + col]:
            row[col], row["_" + col] = e.text.strip(), COLS[col].index(local(e.tag))
    return rows


def main():
    codes = [c for c in (os.environ.get("CODES") or "").split(",") if c]
    shard = os.environ.get("SHARD") or "0/1"
    i, n = map(int, shard.split("/"))
    if not codes:
        r = requests.get("https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv", headers=H, timeout=60)
        codes = [x["SYMBOL"] for x in csv.DictReader(io.StringIO(r.text))][i::n]
    out = []
    for k, sym in enumerate(codes):
        files = filings(sym)
        merged = {}
        for url, basis in files.items():
            try:
                rows = parse(s.get(url, timeout=60).content, dump=os.environ.get("DUMP") and url == list(files)[-1])
            except (requests.RequestException, ET.ParseError):
                continue
            for (start, end, inst), vals in rows.items():
                key = (basis, start, end, inst)
                merged.setdefault(key, {}).update({c: v for c, v in vals.items() if not c.startswith("_")})
            time.sleep(0.7)
        for (basis, start, end, inst), vals in merged.items():
            out.append(dict(symbol=sym, basis=basis, start=start, end=end, instant=int(inst), **vals))
        print(f"{k + 1}/{len(codes)} {sym}: {len(files)} filings, {len(merged)} periods", flush=True)
    outdir = "data/fin_old" if os.environ.get("OLD") else "data/fin"
    os.makedirs(outdir, exist_ok=True)
    path = f"{outdir}/{os.environ.get('OUTNAME') or i}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["symbol", "basis", "start", "end", "instant", *COLS])
        w.writeheader()
        w.writerows(sorted(out, key=lambda r: (r["symbol"], r["basis"], r["end"], r["start"])))
    print(path, len(out), "rows")


if __name__ == "__main__":
    main()
