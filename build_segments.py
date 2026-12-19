"""Turn raw segment facts from fetch_segments.py into one tidy table per filing quarter.

QUARTER=Q2FY26, or PERIOD_END=30-09-2025 (default Q2FY26).
Reads  data/segments/<QUARTER>/facts.csv
Writes data/segments/<QUARTER>/segments.csv   one row per company x basis x segment x metric
       data/segments/<QUARTER>/_checks.csv    segment revenue vs company revenue, per company

A Q2 filing tags two periods: the quarter (Jul-Sep) and the half year (Apr-Sep); Q1 = H1 - Q2.
A Q4 filing tags the quarter (Jan-Mar) and the year; Q3 needs the 9M figure from the Q3 filing.
Values are in rupees as filed. Segment names are kept exactly as filed; mapping across quarters
(renamed, merged, dropped segments) is a separate table.
"""
import csv, os, re
from collections import defaultdict

def label(end):                                   # dd-mm-yyyy quarter end -> Q2FY26
    d, m, yy = (int(x) for x in end.split("-"))
    return f"Q{ {6: 1, 9: 2, 12: 3, 3: 4}[m] }FY{(yy + (m >= 4)) % 100:02d}"


assert label("30-09-2025") == "Q2FY26" and label("31-03-2026") == "Q4FY26"
QUARTER = os.environ.get("QUARTER") or (label(os.environ["PERIOD_END"]) if os.environ.get("PERIOD_END") else "Q2FY26")
DIR = f"data/segments/{QUARTER}"
METRICS = {"SegmentRevenue": "revenue", "SegmentProfitLossBeforeTaxAndFinanceCosts": "result",
           "SegmentAssets": "assets", "SegmentLiabilities": "liabilities"}
q, fy = int(QUARTER[1]), int(QUARTER[-2:])
y = 2000 + fy
QTR = {1: (f"{y-1}-04-01", f"{y-1}-06-30"), 2: (f"{y-1}-07-01", f"{y-1}-09-30"),
       3: (f"{y-1}-10-01", f"{y-1}-12-31"), 4: (f"{y}-01-01", f"{y}-03-31")}[q]
YTD = (f"{y-1}-04-01", QTR[1])
PREV = f"Q{q-1}FY{fy:02d}" if q > 1 else None    # derived quarter: YTD - this quarter (exact only for Q2)


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


facts = list(csv.DictReader(open(f"{DIR}/facts.csv", encoding="utf-8")))
names, vals, totals = {}, defaultdict(dict), defaultdict(dict)
for f in facts:
    m = re.search(r"(ReportableSegments\d+Member)", f["dims"])
    per = "q" if (f["start"], f["end"]) == QTR else "ytd" if (f["start"], f["end"]) == YTD else None
    if not m:
        if not f["dims"] and per and f["element"] in ("RevenueFromOperations", "InterSegmentRevenue",
                                                      "SegmentRevenueFromOperations"):
            totals[(f["code"], f["basis"])][f"{f['element']}:{per}"] = num(f["value"])
        continue
    key = (f["code"], f["basis"], m.group(1))
    if f["element"] == "DescriptionOfReportableSegment" and f["value"]:
        names.setdefault(key, f["value"].strip())
    elif f["element"] in METRICS:
        p = per or ("q" if f["instant"] == QTR[1] else None)   # balances are as-at; never a Jan-Jun flow
        if p:
            vals[key + (METRICS[f["element"]],)][p] = num(f["value"])

ADJ = re.compile(r"^\s*(less|add)\b|unallocat|inter[- ]?segment|elimination|exceptional", re.I)
cols = ["code", "basis", "segment_no", "segment", "kind", "metric", QUARTER, f"YTD_{QUARTER}"] + ([PREV] if PREV else [])
rows = []
for (code, basis, member, metric), v in sorted(vals.items()):
    qv, yv = v.get("q"), v.get("ytd")
    r = {"code": code, "basis": basis, "segment_no": int(re.search(r"\d+", member).group()),
         "segment": names.get((code, basis, member), member), "metric": metric,
         "kind": "adjustment" if ADJ.search(names.get((code, basis, member), "")) else "segment", QUARTER: qv, f"YTD_{QUARTER}": yv}
    if PREV:
        r[PREV] = (yv - qv) if (q == 2 and metric != "assets" and metric != "liabilities"
                                and qv is not None and yv is not None) else ""
    rows.append(r)
rows.sort(key=lambda r: (r["code"], r["basis"], r["metric"], r["segment_no"]))
with open(f"{DIR}/segments.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=cols)
    w.writeheader()
    w.writerows(rows)

# check: segment revenue should be close to company revenue (a gap = inter-segment sales or unallocated)
seg_sum = defaultdict(float)
seg_n = defaultdict(int)
for r in rows:
    if r["metric"] == "revenue" and r[QUARTER] is not None and r["kind"] == "segment":
        seg_sum[(r["code"], r["basis"])] += r[QUARTER]
        seg_n[(r["code"], r["basis"])] += 1
codes = sorted({(f["code"], f["basis"]) for f in facts})
with open(f"{DIR}/_checks.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["code", "basis", "segments", "segment_revenue_sum", "inter_segment", "segment_total_filed",
                "company_revenue", "gap_pct", "net_gap_pct", "flag"])
    for k in codes:
        t = totals[k]
        tot = t.get("RevenueFromOperations:q")
        seg_total = t.get("SegmentRevenueFromOperations:q")        # the filing's own net segment total
        inter = abs(t.get("InterSegmentRevenue:q") or 0)
        n = seg_n.get(k, 0)
        s = seg_sum.get(k)
        gap = round(100 * (s - tot) / tot, 1) if (s and tot) else ""
        ref = seg_total or tot
        net = round(100 * (s - inter - ref) / ref, 1) if (s and ref) else ""
        if n == 0:
            flag = "single segment (no segment table)"
        elif gap != "" and abs(gap) <= 0.5 and net != "" and abs(net) > 2:
            flag = ("ties to reported revenue; the filing's segment total or inter-segment figure "
                    "is tagged differently (checked: segments add to revenue)")
        elif net != "" and abs(net) > 2:
            flag = ("check: segments minus inter-segment sales do not tie to the filing's segment total" if seg_total
                    else "check: segments differ from revenue by >2% (no segment total filed to tie to)")
        elif seg_total and tot and abs(seg_total - tot) / tot > 0.05:
            flag = ("ties; segment total differs from reported revenue by "
                    f"{round(100 * (seg_total - tot) / tot, 1)}% (gross of GST/excise, or unallocated income)")
        else:
            flag = ""
        w.writerow([k[0], k[1], n, s or "", inter or "", seg_total or "", tot or "", gap, net, flag])
print(f"{len(rows)} rows, {len({(r['code']) for r in rows})} companies with segments, of {len({k[0] for k in codes})}")
