"""Map segments that changed between a year's Q2 and Q4 filings, then rebuild the four-quarter table.

FY=26 (default).
Reads  data/segments/FY<FY>_quarters.csv            (from combine_segments.py)
       data/segments/Q2FY<FY>/_log.csv, Q4FY<FY>/_log.csv   (filing links, for the source column)
       data/segments/segment_map_manual.csv         (optional: code,basis,segment_q2,segment_q4,type,note
                                                     - Gaurav's own calls; these win over anything below)
Writes data/segments/segment_map_FY<FY>.csv         one row per changed segment, with type and confidence
       data/segments/FY<FY>_quarters_mapped.csv     four quarters per segment with the mapping applied

How a pair is matched (revenue rows; the segment result follows the same mapping):
  name      one name contains the other, an acronym of the other, or shares its main words
  numbers   no name link, but it is the only assignment where every derived Q3 looks sane
Sane Q3: Q3 = FY - H1 - Q4 is positive and within 0.4x-2.5x of the average of Q2 and Q4.
A line with no revenue in any filing (held-for-sale, unallocable, zero rows) is marked zero_line and ignored.
A segment only in the Q4 filing is "new" (Q3 = FY - Q4, assuming nothing in H1: medium confidence, and only
when FY - Q4 is at most 1.5x Q4). If the Q2 filing had no segment table at all, it is "no_Q2_segment_table".
A segment only in the Q2 filing is "dropped" and needs Gaurav's call: it may have been merged into another.
The Q4 XBRL carries only Q4 and the full year, so restated H1 figures are not available from it.
"""
import csv, os, re
from itertools import permutations

FY = os.environ.get("FY") or "26"
D = "data/segments"
QCOLS = ["Q1", "Q2", "Q3", "Q4", "FY"]
STOP = {"and", "of", "the", "business", "segment", "division", "operations", "operation", "services",
        "service", "revenue", "products", "product", "in", "india", "including", "others", "other", "a", "i", "ii",
        "iii", "b", "c", "e", "p"}
ADMIN = re.compile(r"unalloca|held for sale|discontinu|other income|eliminat|corporate", re.I)
ENUM = re.compile(r"^\s*(\(?[a-z0-9]{1,4}[).]\s*)+", re.I)


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def words(name):
    n = ENUM.sub("", name.lower())
    n = re.sub(r"\(.*?\)", " ", n)                       # "(Non Ind AS - refer note b)"
    return [w for w in re.findall(r"[a-z]+", n) if w not in STOP]


def acronym(name):
    return "".join(w[0] for w in re.findall(r"[a-z]+", ENUM.sub("", name.lower())) if w not in {"and", "of", "the"})


def name_score(a, b):
    na, nb = " ".join(words(a)), " ".join(words(b))
    if na and nb and (na in nb or nb in na):
        return 1.0
    ab = re.sub(r"[^a-z]", "", b.lower())
    aa = re.sub(r"[^a-z]", "", a.lower())
    if (len(ab) >= 3 and acronym(a).startswith(ab)) or (len(aa) >= 3 and acronym(b).startswith(aa)):
        return 1.0
    wa, wb = set(words(a)), set(words(b))
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / min(len(wa), len(wb))


def zero(r):
    return all((num(r[c]) or 0) == 0 for c in QCOLS)


def q3_for(old, new):
    """Derived Q3 for an old (Q2-filing) segment paired with a new (Q4-filing) one, and whether it is sane."""
    q1, q2 = num(old["Q1"]), num(old["Q2"])
    q4, fy = num(new["Q4"]), num(new["FY"])
    if None in (q1, q2, q4, fy):
        return None, False
    q3 = fy - (q1 + q2) - q4
    avg = (q2 + q4) / 2
    return q3, (q3 > 0 and avg > 0 and 0.4 <= q3 / avg <= 2.5)


assert name_score("Banking, Financial Services and Insurance (BFSI)", "BFSI") == 1.0
assert name_score("Smart Meter (Non Ind AS - refer note b)", "Smart Meter") == 1.0
assert name_score("a) Offshore", "A. (i) (a) In India - E&P - Offshore") == 1.0
assert name_score("Animal Feed", "Animal Nutrition") == 0.5

rows = list(csv.DictReader(open(f"{D}/FY{FY}_quarters.csv", encoding="utf-8")))
src = {}
for q in ("Q2", "Q4"):
    p = f"{D}/{q}FY{FY}/_log.csv"
    if os.path.exists(p):
        for r in csv.DictReader(open(p, encoding="utf-8")):
            src[(q, r["code"])] = r.get("xbrl", "")
manual = {}
if os.path.exists(f"{D}/segment_map_manual.csv"):
    for r in csv.DictReader(open(f"{D}/segment_map_manual.csv", encoding="utf-8")):
        manual[(r["code"], r["basis"], r["segment_q2"])] = r

groups = {}
for r in rows:
    groups.setdefault((r["code"], r["basis"], r["metric"]), []).append(r)

maps, out = [], []
for (code, basis, metric), rs in sorted(groups.items()):
    keep = [r for r in rs if not r["match"].startswith("only_in")]
    a = [r for r in rs if r["match"] == "only_in_Q2"]
    b = [r for r in rs if r["match"] == "only_in_Q4"]
    source = f"Q2: {src.get(('Q2', code), '')} | Q4: {src.get(('Q4', code), '')}"

    def rec(old, new, typ, conf, note, q3=None):
        maps.append(dict(code=code, basis=basis, metric=metric, segment_q2=old["segment"] if old else "",
                         segment_q4=new["segment"] if new else "", type=typ, changed="between the Q2 and Q4 filings",
                         confidence=conf, derived_Q3=("" if q3 is None else round(q3)), note=note, source=source))

    no_q2_table = not any(r for r in rs if r["match"] != "only_in_Q4" and not zero(r))
    for side in (a, b):                                 # discontinued operations: shown apart, block nothing
        for r in list(side):
            if re.search(r"discontinu", r["segment"], re.I) and not zero(r):
                rec(r if side is a else None, r if side is b else None, "discontinued", "high",
                    "discontinued operations line, kept out of segment totals")
                side.remove(r)
    for side in (a, b):                                 # zero lines first: they block nothing
        for r in list(side):
            if zero(r) or (ADMIN.search(r["segment"]) and not num(r["FY"]) and not num(r["Q2"])):
                rec(r if side is a else None, r if side is b else None, "zero_line", "high", "no revenue reported")
                side.remove(r)
    pairs = []
    # manual calls first
    for old in list(a):
        m = manual.get((code, basis, old["segment"]))
        if m:
            new = next((x for x in b if x["segment"] == m["segment_q4"]), None)
            q3 = q3_for(old, new)[0] if new else None
            rec(old, new, m["type"], "gaurav", m.get("note", ""), q3)
            a.remove(old)
            if new:
                b.remove(new)
                pairs.append((old, new))
    # name matches, best score first
    cands = sorted(((name_score(o["segment"], n["segment"]), i, j) for i, o in enumerate(a) for j, n in enumerate(b)),
                   reverse=True)
    used_a, used_b = set(), set()
    for sc, i, j in cands:
        if sc < 0.5 or i in used_a or j in used_b:
            continue
        q3, ok = q3_for(a[i], b[j])
        if q3 is None and metric == "result":
            ok = True                                       # results follow revenue; checked there
        if ok or sc == 1.0:
            conf = "high" if (sc == 1.0 and ok) else "medium" if ok else "needs_call"
            note = "names match" + ("" if ok else "; derived Q3 looks off - check for a merge or restatement")
            rec(a[i], b[j], "rename", conf, note, q3)
            used_a.add(i)
            used_b.add(j)
            if conf != "needs_call":
                pairs.append((a[i], b[j]))
    a = [o for i, o in enumerate(a) if i not in used_a]
    b = [n for j, n in enumerate(b) if j not in used_b]
    # numbers only: small leftover sets where exactly one assignment is sane
    if a and b and len(a) == len(b) <= 4 and metric == "revenue":
        good = [p for p in permutations(range(len(b))) if all(q3_for(a[i], b[p[i]])[1] for i in range(len(a)))]
        if len(good) == 1:
            for i, j in enumerate(good[0]):
                rec(a[i], b[j], "rename_by_numbers", "needs_call", "names differ; only pairing where Q3 is sane",
                    q3_for(a[i], b[j])[0])
            a, b = [], []
    for o in a:
        rec(o, None, "dropped", "needs_call", "only in the Q2 filing: dropped, sold, or merged into another segment")
    for n in b:
        fy, q4 = num(n["FY"]), num(n["Q4"])
        if no_q2_table:
            rec(None, n, "no_Q2_segment_table", "needs_call",
                "the Q2 filing had no segment table (single segment then, or not yet listed); Q1-Q3 unknown")
        elif fy is not None and q4 is not None:
            ok = 0 <= fy - q4 <= 1.5 * max(q4, 0)       # at most Q3 + Q4: consistent with starting in H2
            rec(None, n, "new", "medium" if ok else "needs_call",
                "only in the Q4 filing; Q3 = FY - Q4 assumes nothing in H1" +
                ("" if ok else "; FY too large for a segment that started in H2 - may have moved from another"),
                fy - q4)
        else:
            rec(None, n, "new", "needs_call", "only in the Q4 filing, full-year figure missing")

    # rebuild rows: matched before, plus confident pairs; unresolved segments kept with blanks
    for r in keep:
        out.append(dict(r))
    for old, new in pairs:
        q3, _ = q3_for(old, new)
        out.append(dict(code=code, basis=basis, segment=new["segment"], metric=metric, Q1=old["Q1"], Q2=old["Q2"],
                        Q3="" if q3 is None else q3, Q4=new["Q4"], FY=new["FY"], match=f"mapped_from:{old['segment']}"))

conf_new = {(m["code"], m["basis"], m["metric"], m["segment_q4"]): m for m in maps if m["type"] == "new"}
for r in rows:                                          # new segments: fill Q3 = FY - Q4 when confident
    m = conf_new.get((r["code"], r["basis"], r["metric"], r["segment"]))
    if m and m["confidence"] == "medium" and not zero(r):
        out.append(dict(r, Q3=num(r["FY"]) - num(r["Q4"]), match="new_in_H2"))

# Calendar-year reporters (Jan-Dec: ABB, Rain, R Systems ...): their Q2 filing's year-to-date is Jan-Sep and the Q4
# filing is their first quarter, so H1/FY arithmetic does not apply. Take each quarter's own figure from the
# Jun, Sep, Dec and Mar filings instead (fetch those periods for these companies).
CAL = set()
p2 = f"{D}/Q2FY{FY}/facts.csv"
if os.path.exists(p2):
    starts = {}
    for f in csv.DictReader(open(p2, encoding="utf-8")):
        if f["start"]:
            starts.setdefault(f["code"], set()).add(f["start"][5:])
    CAL = {c for c, st in starts.items() if "04-01" not in st}
if CAL:
    per_q = {}
    for qn in (1, 2, 3, 4):
        path = f"{D}/Q{qn}FY{FY}/segments.csv"
        if not os.path.exists(path):
            continue
        for r in csv.DictReader(open(path, encoding="utf-8")):
            if r["code"] in CAL and r["metric"] in ("revenue", "result") and r["kind"] == "segment":
                k = (r["code"], r["basis"], r["metric"], " ".join(words(r["segment"])) or r["segment"].lower())
                per_q.setdefault(k, {"segment": r["segment"]})[f"Q{qn}"] = num(r[f"Q{qn}FY{FY}"])
    out = [r for r in out if r["code"] not in CAL]
    maps = [m for m in maps if m["code"] not in CAL or m["type"] in ("zero_line",)]
    for (code, basis, metric, _), v in sorted(per_q.items()):
        qs = [v.get(f"Q{i}") for i in (1, 2, 3, 4)]
        full = all(x is not None for x in qs)
        out.append(dict(code=code, basis=basis, segment=v["segment"], metric=metric,
                        **{f"Q{i}": ("" if qs[i - 1] is None else qs[i - 1]) for i in (1, 2, 3, 4)},
                        FY=sum(qs) if full else "", match="calendar_year_direct" if full else "calendar_year_partial"))
        if not full and metric == "revenue":
            maps.append(dict(code=code, basis=basis, metric=metric, segment_q2=v["segment"], segment_q4="",
                             type="calendar_year_gap", changed="", confidence="needs_call", derived_Q3="",
                             note="Jan-Dec reporter; segment missing in some quarter's filing (renamed or regrouped)",
                             source=""))

cols = ["code", "basis", "metric", "segment_q2", "segment_q4", "type", "changed", "confidence", "derived_Q3", "note",
        "source"]
with open(f"{D}/segment_map_FY{FY}.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=cols)
    w.writeheader()
    w.writerows(sorted(maps, key=lambda m: (m["code"], m["basis"], m["metric"], m["type"])))
with open(f"{D}/FY{FY}_quarters_mapped.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=["code", "basis", "segment", "metric"] + QCOLS + ["match"])
    w.writeheader()
    w.writerows(sorted(out, key=lambda r: (r["code"], r["basis"], r["metric"], r["segment"])))
print(f"{len(maps)} mapping rows; {len(out)} segment rows after mapping")
