"""Fetch segment revenue/results from quarterly results filings (NSE XBRL), one quarter-end at a time.

Why filings, not decks: every company with more than one reportable segment must put a segment table
in its quarterly results (Ind AS 108), and a reclassification restates the comparison periods. A Q2
filing carries Q2 and Q1 (via H1), a Q4 filing carries Q4 and Q3 (via FY and 9M), so two filings a year
give all four quarters.

PERIOD_END=30-09-2025 (default: Q2 FY26).  CODES=A,B (blank = whole tracking list).  LIMIT=n.

Reads  data/value_chain_leaders.csv
       data/segments/<QUARTER>/facts.csv                    every segment fact (long format)
       data/segments/<QUARTER>/_log.csv                     one row per company: what was found
       data/segments/<QUARTER>/_api_sample.json             first API answer, for checking field names

Resumable: a company already logged as "saved" is skipped.
Facts are kept raw (element, period, segment member, value); the quarter split (Q1 = H1 - Q2, etc.)
and the segment-name mapping are done in a later step, so nothing here guesses.
"""
import csv, json, os, re, time
from datetime import datetime
import xml.etree.ElementTree as ET

import requests

PERIOD_END = os.environ.get("PERIOD_END") or "30-09-2025"
CODES = [c.strip() for c in (os.environ.get("CODES") or "").split(",") if c.strip()]
LIMIT = int(os.environ.get("LIMIT") or 0)


def quarter_label(end):
    d = datetime.strptime(end, "%d-%m-%Y")
    q = {6: 1, 9: 2, 12: 3, 3: 4}[d.month]
    fy = d.year + 1 if d.month >= 4 else d.year
    return f"Q{q}FY{fy % 100:02d}"


assert quarter_label("30-09-2025") == "Q2FY26"
assert quarter_label("31-03-2026") == "Q4FY26"
assert quarter_label("30-06-2025") == "Q1FY26"

QUARTER = quarter_label(PERIOD_END)
OUT = f"data/segments/{QUARTER}"
RAW = f"{OUT}/raw"
LOG = f"{OUT}/_log.csv"
FACTS = f"{OUT}/facts.csv"
LOG_FIELDS = ["code", "status", "basis", "filed", "xbrl", "segment_facts", "segments", "periods", "note"]
FACT_FIELDS = ["code", "basis", "element", "start", "end", "instant", "segment", "dims", "value", "unit", "context"]
END_DATE = datetime.strptime(PERIOD_END, "%d-%m-%Y").date()
END_DATES = {END_DATE.strftime(f) for f in ("%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d")}


def is_period(v):
    """True if a value names the period end, whatever date format NSE used (30-SEP-2025, 2025-09-30 ...)."""
    v = str(v or "").strip()[:11]
    for f in ("%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(v.title() if "%b" in f else v, f).date() == END_DATE
        except ValueError:
            pass
    return False



s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
                  "Accept": "application/json, text/plain, */*", "Referer": "https://www.nseindia.com/"})


PROBED = []


def nse_integrated(symbol):
    """Since the Dec 2024 quarter, results are filed as SEBI 'Integrated Filing (Financials)' and listed here,
    not in corporates-financial-results. Returns the list for this period, or None."""
    period = datetime.strptime(PERIOD_END, "%d-%m-%Y").strftime("%d-%b-%Y")
    base = {"index": "equities", "type": "Integrated Filing- Financials", "symbol": symbol}
    tries = [dict(base, page=1, size=50), dict(base)]   # period_ended answers an HTML page; filter here
    try:
        s.get("https://www.nseindia.com/", timeout=30)
        s.get(f"https://www.nseindia.com/companies-listing/corporate-integrated-filing?symbol={symbol}", timeout=30)
    except requests.RequestException as e:
        print(f"  {symbol}: integrated page failed: {e}", flush=True)
        return None
    blocked = True
    for params in tries:
        try:
            r = s.get("https://www.nseindia.com/api/integrated-filing-results", params=params, timeout=60)
        except requests.RequestException as e:
            print(f"  {symbol}: integrated {type(e).__name__}: {str(e)[:150]}", flush=True)
            continue
        for wait in (15, 45):                        # NSE's bot page: back off, refresh cookies, ask again
            if "html" not in r.headers.get("content-type", "") or params is not tries[0]:
                break
            time.sleep(wait)
            try:
                s.cookies.clear()
                s.get("https://www.nseindia.com/", timeout=30)
                s.get(f"https://www.nseindia.com/companies-listing/corporate-integrated-filing?symbol={symbol}",
                      timeout=30)
                r = s.get("https://www.nseindia.com/api/integrated-filing-results", params=params, timeout=60)
            except requests.RequestException:
                break
        try:
            j = r.json()
            blocked = False
        except json.JSONDecodeError:
            if len(PROBED) < 3:                      # show what came back instead of JSON, a few times
                PROBED.append(1)
                print(f"  {symbol}: integrated HTTP {r.status_code} {r.headers.get('content-type')} "
                      f"params={list(params)} body={r.text[:300]!r}", flush=True)
            continue
        items = j if isinstance(j, list) else j.get("data", []) if isinstance(j, dict) else []
        if items:
            if "period_ended" not in params:         # filter ourselves when NSE ignored the period
                seen = [x.get("qe_Date") for x in items[:6]]
                items = [x for x in items if is_period(x.get("qe_Date")) or
                         any(is_period(v) for v in x.values())]
                if not items and (len(PROBED) < 3 or CODES):
                    print(f"  {symbol}: no row for {PERIOD_END}; {len(j if isinstance(j, list) else j.get('data', []))} rows, "
                          f"first qe_Date values {seen}", flush=True)
            if len(PROBED) < 3:
                PROBED.append(1)
                print(f"  {symbol}: integrated ok params={list(params)} rows={len(items)} "
                      f"keys={list((j if isinstance(j, list) else j.get('data', [{}]))[0].keys())[:30]}", flush=True)
            if items:
                return items
    return "BLOCKED" if blocked else None


PDF = os.environ.get("PDF") == "1"
pdf_done = set()


def results_pdf(code, broadcast):
    """The results PDF itself: the integrated row's pdf_attach is usually empty, so look in the company's
    announcements on the day of the filing for 'financial results' / 'outcome of board meeting'."""
    try:
        d = datetime.strptime(broadcast[:11].title(), "%d-%b-%Y")
    except ValueError:
        print(f"  {code}: results PDF: cannot read filing date {broadcast!r}", flush=True)
        return ""
    day = d.strftime("%d-%m-%Y")
    try:
        r = s.get("https://www.nseindia.com/api/corporate-announcements",
                  params={"index": "equities", "symbol": code, "from_date": day, "to_date": day}, timeout=60)
        items = r.json() if r.ok else []
    except (requests.RequestException, json.JSONDecodeError) as e:
        print(f"  {code}: announcements for {day} failed: {type(e).__name__}", flush=True)
        return ""
    items = items if isinstance(items, list) else items.get("data", []) if isinstance(items, dict) else []
    print(f"  {code}: {len(items)} announcements on {day}: "
          f"{[str(f.get('desc', ''))[:40] for f in items][:6]}", flush=True)
    for pat in (r"integrated filing", r"financial result", r"outcome of board|results"):   # best source first
        for f in items:
            desc = f"{f.get('desc', '')} {f.get('attchmntText', '')}"
            url = f.get("attchmntFile") or ""
            if url.lower().endswith((".pdf", ".zip")) and re.search(pat, desc, re.I):
                return url
    return ""


def save_pdf_pages(code, basis, url):
    """With PDF=1: keep the text of the results PDF's segment pages, to check the XBRL against the filing itself."""
    import subprocess, tempfile
    try:
        r = s.get(url, timeout=90)
    except requests.RequestException as e:
        print(f"  {code}: results PDF download failed: {type(e).__name__} {url}", flush=True)
        return
    if not (r.ok and r.content[:4] == b"%PDF"):
        print(f"  {code}: results PDF not a PDF (HTTP {r.status_code}, starts {r.content[:8]!r}): {url}", flush=True)
        if r.ok and r.content[:2] == b"PK":                 # a zip holding the PDF
            import io, zipfile
            try:
                z = zipfile.ZipFile(io.BytesIO(r.content))
                name = next((n for n in z.namelist() if n.lower().endswith(".pdf")), None)
                if not name:
                    return
                content = z.read(name)
            except zipfile.BadZipFile:
                return
        else:
            return
    else:
        content = r.content
    with tempfile.TemporaryDirectory() as d:
        open(f"{d}/f.pdf", "wb").write(content)
        txt = subprocess.run(["pdftotext", "-layout", f"{d}/f.pdf", "-"], capture_output=True, text=True,
                             errors="replace").stdout
        raw = txt.split("\f")
        for i, p in enumerate(raw[:60]):            # scanned pages: OCR them (needs tesseract)
            if len(p.strip()) < 40:
                img = f"{d}/p{i}"
                subprocess.run(["pdftoppm", "-r", "200", "-png", "-f", str(i + 1), "-l", str(i + 1), "-singlefile",
                                f"{d}/f.pdf", img], capture_output=True)
                if os.path.exists(img + ".png"):
                    raw[i] = "[OCR]\n" + subprocess.run(["tesseract", img + ".png", "-", "--psm", "6"],
                                                         capture_output=True, text=True, errors="replace").stdout
    pages = [f"--- page {i + 1} ---\n{p}" for i, p in enumerate(raw) if re.search(r"segment", p, re.I)]
    print(f"  {code}: results PDF {len(raw)} pages, {len(pages)} with segment data: {url}", flush=True)
    os.makedirs(f"{OUT}/pdf", exist_ok=True)
    open(f"{OUT}/pdf/{code}{'_' + basis if basis else ''}.txt", "w", encoding="utf-8").write(f"Source: {url}\n\n" + "\n\n".join(pages))


def xml_links(x):
    """Every XBRL (.xml) link anywhere in an API row."""
    return [str(v) for v in x.values() if isinstance(v, str) and v.lower().startswith("http") and ".xml" in v.lower()]


def nse_results(symbol):
    """NSE's list of quarterly results filings for a symbol, or None if NSE refuses.
    Tries the plain call, then the dated form; prints why a call failed so a block shows in the log."""
    d = datetime.strptime(PERIOD_END, "%d-%m-%Y")
    frm, to = d.replace(day=1).strftime("01-%m-%Y"), datetime(d.year + (d.month + 3 > 12), (d.month + 3 - 1) % 12 + 1, 28)
    tries = [{"index": "equities", "symbol": symbol, "period": "Quarterly", "from_date": frm,   # the plain call
              "to_date": to.strftime("%d-%m-%Y")},                                         # lists only old filings
             {"index": "equities", "symbol": symbol, "period": "Quarterly"}]
    try:
        home = s.get("https://www.nseindia.com/", timeout=30)
        s.get("https://www.nseindia.com/companies-listing/corporate-filings-financial-results", timeout=30)
    except requests.RequestException as e:
        print(f"  {symbol}: home page failed: {e}", flush=True)
        return None
    for params in tries:
        try:
            r = s.get("https://www.nseindia.com/api/corporates-financial-results", params=params, timeout=60)
            if r.ok:
                j = r.json()
                items = j if isinstance(j, list) else j.get("data", []) if isinstance(j, dict) else []
                if any(x.get("toDate") in END_DATES for x in items) or params is tries[-1]:
                    return j
                continue
            print(f"  {symbol}: HTTP {r.status_code} (home {home.status_code}, cookies {len(s.cookies)}): "
                  f"{r.text[:150]!r}", flush=True)
        except (requests.RequestException, json.JSONDecodeError) as e:
            print(f"  {symbol}: {type(e).__name__}: {str(e)[:150]}", flush=True)
    return None


def pick(field_names, row):
    for k in field_names:
        if row.get(k):
            return str(row[k])
    return ""


def local(tag):
    return tag.rsplit("}", 1)[-1]


TOTALS = {"RevenueFromOperations", "Income", "ProfitBeforeTax"}   # company totals, to check segments add up


def parse_xbrl(xml_bytes):
    """Every fact about a segment (element name has 'segment', or its context has a dimension), plus TOTALS."""
    root = ET.fromstring(xml_bytes)
    ctx = {}
    for c in root.iter():
        if local(c.tag) != "context":
            continue
        start = end = instant = ""
        dims, member = [], ""
        for e in c.iter():
            t = local(e.tag)
            if t == "startDate":
                start = (e.text or "").strip()
            elif t == "endDate":
                end = (e.text or "").strip()
            elif t == "instant":
                instant = (e.text or "").strip()
            elif t in ("explicitMember", "typedMember"):
                val = (e.text or "").strip() or " ".join((x.text or "").strip() for x in e.iter() if x is not e)
                dims.append(f"{local(e.get('dimension', ''))}={val}")
                member = member or val
        ctx[c.get("id")] = dict(start=start, end=end, instant=instant, dims=";".join(dims), segment=member)
    names = {}                                   # segment names reported as text facts per context
    facts = []
    for e in root.iter():
        cref = e.get("contextRef")
        if not cref or cref not in ctx:
            continue
        el = local(e.tag)
        c = ctx[cref]
        # keep segment-table facts only: the reportable-segment axis, and company totals for checking.
        # (Other dimensions - OCI items, other-expense lines - made the file too big for GitHub.)
        if not ("ReportableSegment" in c["dims"] or (not c["dims"] and (el in TOTALS or "egment" in el))):
            continue
        v = (e.text or "").strip()
        if re.search(r"description|name", el, re.I) and "segment" in el.lower():
            names[cref] = v
        facts.append(dict(element=el, start=c["start"], end=c["end"], instant=c["instant"],
                          segment=c["segment"], dims=c["dims"], value=v[:300], unit=e.get("unitRef", ""),
                          context=cref))
    for f in facts:                              # fill a readable segment name where the filing gives one
        if f["context"] in names and not f["segment"]:
            f["segment"] = names[f["context"]]
    return facts


# ---------- run ----------
rows = list(csv.DictReader(open("data/value_chain_leaders.csv", encoding="utf-8")))
targets = [r for r in rows if r["Code"] in CODES] if CODES else rows
if LIMIT:
    targets = targets[:LIMIT]
os.makedirs(OUT, exist_ok=True)

log = {}
if os.path.exists(LOG):
    log = {r["code"]: r for r in csv.DictReader(open(LOG, encoding="utf-8"))}
old_facts = []
if os.path.exists(FACTS):
    old_facts = list(csv.DictReader(open(FACTS, encoding="utf-8")))
new_facts = []
done_now = set()
sample_saved = os.path.exists(f"{OUT}/_api_sample.json")
refusals = 0

INTEGRATED_ERA = END_DATE >= datetime(2024, 12, 31).date()   # results filed as integrated filings
DONE = {"saved", "single_segment_or_none", "not_on_nse"}


def run_one(n, c):
    global refusals, new_facts, sample_saved
    code = c["Code"]
    if code.isdigit():
        log[code] = dict(code=code, status="not_on_nse", note="BSE-only code; NSE has no filings")
        return
    data = nse_integrated(code)
    if data == "BLOCKED":
        log[code] = dict(code=code, status="nse_blocked", note="NSE answered its bot page; rerun picks it up")
        print(f"{n}/{len(targets)} {code}: NSE blocked", flush=True)
        return
    integrated = bool(data)
    if not integrated:
        if INTEGRATED_ERA:
            log[code] = dict(code=code, status="no_filing", note=f"no integrated filing for {PERIOD_END}")
            print(f"{n}/{len(targets)} {code}: no filing", flush=True)
            return
        data = None if refusals >= 3 else nse_results(code)
    refusals = refusals + 1 if data is None else 0
    if data is None:
        log[code] = dict(code=code, status="nse_refused", note="NSE refused or answered non-JSON")
        print(f"{n}/{len(targets)} {code}: NSE refused", flush=True)
        return
    items = data if isinstance(data, list) else data.get("data", []) if isinstance(data, dict) else []
    if integrated and not os.path.exists(f"{OUT}/_api_sample_integrated.json"):
        json.dump(items[:3], open(f"{OUT}/_api_sample_integrated.json", "w"), indent=1)
    if not sample_saved and items:
        json.dump(items[:3], open(f"{OUT}/_api_sample.json", "w"), indent=1)
        sample_saved = True
    if integrated:       # the API already filtered by period; keep rows that name it if any do
        dated = [x for x in items if is_period(x.get("qe_Date")) or any(is_period(v) for v in x.values())]
        hits = dated or items
    else:
        hits = [x for x in items if pick(["toDate", "to_date", "period_end"], x) in END_DATES]
    if not hits:
        log[code] = dict(code=code, status="no_filing", note=f"{len(items)} filings listed, none for {PERIOD_END}")
        print(f"{n}/{len(targets)} {code}: no filing", flush=True)
        return
    got = []
    for x in hits:
        cons = pick(["consolidated", "Consolidated"], x) or " ".join(
            str(v) for k, v in x.items() if "onsolid" in str(k) or "onsolid" in str(v))
        basis = "std" if re.search(r"non|stand", cons, re.I) else "cons"
        url = pick(["xbrl", "xbrlFile", "xbrl_url"], x) or next(iter(xml_links(x)), "")
        if not url.lower().startswith("http") or any(g[0] == basis for g in got):
            continue
        try:
            r = s.get(url, timeout=90)
            body = r.content if r.ok else b""
        except requests.RequestException:
            body = b""
        if not body.lstrip().startswith(b"<"):
            continue
        pdf = x.get("pdf_attach") or ""
        if not isinstance(pdf, str) or pdf.lower().endswith("/null") or not pdf.lower().endswith((".pdf", ".zip")):
            pdf = ""                                     # NSE fills an empty attachment as ".../corporate/null"
        if PDF and not pdf:
            pdf = results_pdf(code, x.get("broadcast_Date") or "")
        if PDF and pdf and code not in pdf_done:
            save_pdf_pages(code, "", pdf)
            pdf_done.add(code)
        try:
            fs = parse_xbrl(body)
        except ET.ParseError as e:
            log[code] = dict(code=code, status="xbrl_bad", basis=basis, xbrl=url, note=str(e)[:120])
            continue
        for f in fs:
            f.update(code=code, basis=basis)
        new_facts += fs
        got.append((basis, pick(["filingDate", "broadCastDate", "exchdisstime"], x), url, fs))
    if not got:
        if log.get(code, {}).get("status") != "xbrl_bad":
            log[code] = dict(code=code, status="no_xbrl", note=f"{len(hits)} filings for {PERIOD_END}, no XBRL link")
        print(f"{n}/{len(targets)} {code}: no XBRL", flush=True)
        return
    done_now.add(code)
    basis, filed, url, fs = next((g for g in got if g[0] == "cons"), got[0])
    segs = sorted({f["segment"] for f in fs if f["segment"]})
    periods = sorted({f"{f['start']}..{f['end']}" for f in fs if f["end"]})
    log[code] = dict(code=code, status="saved" if fs else "single_segment_or_none", basis="+".join(g[0] for g in got),
                     filed=filed, xbrl=url, segment_facts=len(fs), segments=" | ".join(segs)[:400],
                     periods=" | ".join(periods)[:300], note="")
    print(f"{n}/{len(targets)} {code}: {len(fs)} segment facts, {len(segs)} segments", flush=True)
    time.sleep(2)



for n, c in enumerate(targets, 1):
    if CODES or log.get(c["Code"], {}).get("status") not in DONE:      # named codes are always refetched
        run_one(n, c)
again = [c for c in targets if log.get(c["Code"], {}).get("status") == "nse_blocked"]
if again:                                            # second, slower pass over the ones NSE turned away
    print(f"Second pass: {len(again)} companies", flush=True)
    time.sleep(60)
    for n, c in enumerate(again, 1):
        run_one(n, c)
        time.sleep(4)

keep = [f for f in old_facts if f["code"] not in done_now] + new_facts
with open(FACTS, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=FACT_FIELDS, extrasaction="ignore")
    w.writeheader()
    w.writerows(sorted(keep, key=lambda f: (f["code"], f["basis"], f["element"], f["segment"], f["end"])))
with open(LOG, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=LOG_FIELDS, extrasaction="ignore")
    w.writeheader()
    w.writerows(sorted(log.values(), key=lambda r: r["code"]))
print("Saved:", sum(1 for r in log.values() if r.get("status") == "saved"), "of", len(log))
