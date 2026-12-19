"""Join a year's Q2 and Q4 segment tables into one row per segment with all four quarters.

FY=26 (default).
Reads  data/segments/Q2FY<FY>/segments.csv   Q2 and H1 (Q1 = H1 - Q2)
       data/segments/Q4FY<FY>/segments.csv   Q4 and full year
Writes data/segments/FY<FY>_quarters.csv     code, basis, segment, metric, Q1..Q4, FY, match

Q3 = FY - H1 - Q4. Segments are matched by name within a company (numbers can move between filings).
Names are matched after dropping list markers like "(a)"; near-identical names are paired as "name_fuzzy".
A segment found in only one filing is kept with match = "only_in_Q2" / "only_in_Q4": that is the
sign of a renamed, merged, split or dropped segment, and those quarters are left blank, not guessed.
"""
import csv, os, re
from difflib import SequenceMatcher

FY = os.environ.get("FY") or "26"
Q2F, Q4F = f"data/segments/Q2FY{FY}/segments.csv", f"data/segments/Q4FY{FY}/segments.csv"
OUT = f"data/segments/FY{FY}_quarters.csv"
METRICS = {"revenue", "result"}                 # flows only; assets/liabilities are point-in-time


ENUM = re.compile(r"^\s*(\(?[a-z0-9]{1,4}[).]\s*)+", re.I)   # "(a) ", "b) ", "A. (i) ", "1. "


def norm(name):
    n = ENUM.sub("", name)
    return re.sub(r"[^a-z0-9]+", " ", n.lower()).strip()


assert norm("(b) Aluminium upstream") == norm("Aluminium upstream") == "aluminium upstream"
assert norm("a.  Publishing Content") == "publishing content"


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def load(path, q, ytd):
    d = {}
    for r in csv.DictReader(open(path, encoding="utf-8")):
        if r["metric"] in METRICS and r["kind"] == "segment":
            d[(r["code"], r["basis"], r["metric"], norm(r["segment"]))] = (r["segment"], num(r[q]), num(r[ytd]))
    return d


h = load(Q2F, f"Q2FY{FY}", f"YTD_Q2FY{FY}")
y = load(Q4F, f"Q4FY{FY}", f"YTD_Q4FY{FY}")

# near-identical names in the same company ("Residual" / "Residuals"): pair them, marked as fuzzy
fuzzy = set()
for k in [k for k in h if k not in y]:
    cands = [j for j in y if j[:3] == k[:3] and j not in h]
    best = max(cands, key=lambda j: SequenceMatcher(None, k[3], j[3]).ratio(), default=None)
    if best and SequenceMatcher(None, k[3], best[3]).ratio() >= 0.85:
        y[k] = y.pop(best)
        fuzzy.add(k)
rows = []
for k in sorted(set(h) | set(y)):
    code, basis, metric, _ = k
    a, b = h.get(k), y.get(k)
    name = (b or a)[0]
    q2 = a[1] if a else None
    h1 = a[2] if a else None
    q1 = h1 - q2 if (h1 is not None and q2 is not None) else None
    q4 = b[1] if b else None
    fy = b[2] if b else None
    q3 = fy - h1 - q4 if (a and b and None not in (fy, h1, q4)) else None
    if q3 is not None and metric == "revenue" and q3 < 0:
        match += ";negative_Q3_check"                # FY restated vs H1, or a part-year segment
    match = ("name_fuzzy" if k in fuzzy else "both") if a and b else "only_in_Q2" if a else "only_in_Q4"
    rows.append(dict(code=code, basis=basis, segment=name, metric=metric, Q1=q1, Q2=q2, Q3=q3, Q4=q4, FY=fy,
                     match=match))
cols = ["code", "basis", "segment", "metric", "Q1", "Q2", "Q3", "Q4", "FY", "match"]
with open(OUT, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=[c if c in ("code", "basis", "segment", "metric", "FY", "match")
                                       else c for c in cols])
    w.writeheader()
    for r in rows:
        w.writerow({c: ("" if r[c] is None else r[c]) for c in cols})
full = {r["code"] for r in rows if r["match"].startswith(("both", "name_fuzzy")) and r["metric"] == "revenue"}
changed = {r["code"] for r in rows if r["match"].startswith("only_in")}
print(f"{len(rows)} rows; {len(full)} companies with all four quarters for at least one segment; "
      f"{len(changed)} with a segment in only one filing")
