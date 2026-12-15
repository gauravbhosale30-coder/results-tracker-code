"""Fetch quarterly investor presentations (PPTs) for the numbers-only companies. No Screener.

Sources, in order:
  1. NSE corporate announcements (filings described as investor presentation / analyst meet).
  2. Hand links in data/ppt_sources.csv  (code,quarter,url)  e.g. company website PDFs.
(BSE is not used: it refuses GitHub's servers, see fetch_queue.py.)

Reads  data/value_chain_leaders.csv  (companies whose Read mode is not "Full read"; CODES overrides)
Writes data/ppt/<QUARTER>/<CODE>.txt        numbers pages only (segments, market share, volumes...)
       data/ppt/<QUARTER>/_full/<CODE>.txt  every page, for when the short file is not enough
       data/ppt/_log.csv                    one row per company x quarter

Resumable: a quarter already saved for a company is skipped.
"""
import csv, json, os, re, subprocess, tempfile, time
from datetime import datetime

import requests

QUARTERS = (os.environ.get("QUARTERS") or "Q1FY26,Q2FY26,Q3FY26,Q4FY26,Q1FY27,Q2FY27").split(",")
CODES = [c.strip() for c in (os.environ.get("CODES") or "").split(",") if c.strip()]
OUT = "data/ppt"
LOG = f"{OUT}/_log.csv"
LOG_FIELDS = ["code", "quarter", "status", "filed", "source", "pages_kept", "pages_total", "note"]
KEEP_WORDS = re.compile(r"market share|segment|volume|order book|order inflow|capacity|utili[sz]ation|"
                        r"realisation|realization|ebitda|revenue|guidance|outlook", re.I)
MIN_PAGES = 4                                # fewer = cover letter or meeting notice, not a deck
# Decks are filed under many headings ("Investor Presentation", "Updates", "Analysts/Institutional Investor Meet"),
# so match the heading, the summary text and the file name.
PPT_DESC = re.compile(r"presentation|\bppt\b|analysts?/institutional investor meet", re.I)


def quarter_of(filed):
    """Results (and their PPT) for a quarter are filed in the 3 months after it ends.
    shortcut: a late filing (e.g. Q4 results in early July) lands one quarter late; check the log's filed date."""
    m, y = filed.month, filed.year
    fy = y + 1 if m >= 4 else y              # Indian FY: Apr-Mar
    q = {7: 1, 8: 1, 9: 1, 10: 2, 11: 2, 12: 2, 1: 3, 2: 3, 3: 3, 4: 4, 5: 4, 6: 4}[m]
    if q == 4:
        fy -= 1                              # Apr-Jun filings are Q4 of the year that just ended
    return f"Q{q}FY{fy % 100:02d}"


assert quarter_of(datetime(2025, 8, 12)) == "Q1FY26"
assert quarter_of(datetime(2025, 11, 5)) == "Q2FY26"
assert quarter_of(datetime(2026, 2, 3)) == "Q3FY26"
assert quarter_of(datetime(2026, 5, 20)) == "Q4FY26"
assert quarter_of(datetime(2026, 10, 30)) == "Q2FY27"


def quarter_hits(text, quarter):
    """How often the text names this quarter: Q1 FY26 / Q1FY26 / Q1 FY'26 / Q1 FY2025-26, or its end date."""
    q, fy = int(quarter[1]), int(quarter[-2:])
    mon = ["Jun", "Sep", "Dec", "Mar"][q - 1]
    yy = fy if q == 4 else fy - 1                       # calendar year the quarter ends in
    pats = [rf"\bQ{q}\s*[-']?\s*FY\s*'?\s*(?:20)?(?:{fy - 1}\s*[-/]\s*)?(?:20)?{fy}\b",
            rf"\b{mon}\w*\W{{0,4}}(?:\d{{1,2}}\w{{0,2}}\W{{0,3}})?(?:20)?{yy}\b"]  # (30th) September (30,) 2025 / Sep'25
    return sum(len(re.findall(p, text, re.I)) for p in pats)


def linked_pdf(text):
    """A cover letter that only points to the deck on the company website: return that link."""
    m = re.search(r"https?://\S+?\.pdf", re.sub(r"-\s*\n\s*", "-", text), re.I)
    return m.group(0) if m else None


assert quarter_hits("Investor Presentation Q2 FY 2025-26", "Q2FY26") == 1
assert quarter_hits("quarter ended 30th September 2025", "Q2FY26") == 1
assert quarter_hits("Q3FY26 results, December 31, 2025", "Q3FY26") == 2
assert quarter_hits("Q3FY26", "Q2FY26") == 0
assert linked_pdf("at https://docs.trent-\n    tata.com/Investor_Presentation_Q3FY26.pdf\nThanks") == \
    "https://docs.trent-tata.com/Investor_Presentation_Q3FY26.pdf"


s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
                  "Accept": "application/json, text/plain, */*", "Referer": "https://www.nseindia.com/"})


def nse_filings(symbol):
    """All NSE announcements for a symbol since Jul 2025, or None if NSE refuses us."""
    try:
        s.get("https://www.nseindia.com/", timeout=30)   # sets the cookies the API needs
        r = s.get("https://www.nseindia.com/api/corporate-announcements",
                  params={"index": "equities", "symbol": symbol, "from_date": "01-07-2025",
                          "to_date": datetime.now().strftime("%d-%m-%Y")}, timeout=60)
        return r.json() if r.ok else None
    except (requests.RequestException, json.JSONDecodeError):
        return None


def pdf_pages(url):
    """Text of each page; image-only pages are OCRed. None if the file is not a PDF."""
    for _ in range(3):
        try:
            r = s.get(url, timeout=90)
        except requests.RequestException:
            time.sleep(5)
            continue
        if not (r.ok and r.content[:4] == b"%PDF"):
            return None
        with tempfile.TemporaryDirectory() as d:
            pdf = f"{d}/f.pdf"
            open(pdf, "wb").write(r.content)
            out = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True, errors="replace")
            pages = out.stdout.split("\f")
            for i, p in enumerate(pages):
                if len(p.strip()) < 40:      # slide is a picture: OCR it
                    img = f"{d}/p{i}"
                    subprocess.run(["pdftoppm", "-r", "150", "-png", "-f", str(i + 1), "-l", str(i + 1),
                                    "-singlefile", pdf, img], capture_output=True)
                    if os.path.exists(img + ".png"):
                        ocr = subprocess.run(["tesseract", img + ".png", "-"], capture_output=True,
                                             text=True, errors="replace")
                        pages[i] = "[OCR]\n" + ocr.stdout
            return [p for p in pages if p.strip()]
    return None


def is_transcript(url, pages):
    return bool(re.search(r"transcript|concall", url, re.I)) or \
        sum(p.lower().count("moderator") for p in pages) >= 3


assert is_transcript("x/VIL_Concall_Transcript.pdf", ["a"])
assert is_transcript("x/deck.pdf", ["Moderator: hi", "Moderator: next", "Moderator: bye"])
assert not is_transcript("x/InvestorPresentationQ2FY26.pdf", ["Revenue 100"])


def keep(page):
    digits = len(re.findall(r"\d[\d,.]*%?", page))
    return digits >= 15 or (digits >= 5 and KEEP_WORDS.search(page))


def save(c, quarter, filed, url, pages):
    kept = [f"--- page {i + 1} ---\n{p.strip()}" for i, p in enumerate(pages) if keep(p)]
    head = (f"Company: {c['Company']}\nCode: {c['Code']}\nValue chain: {c['Value chain']}\n"
            f"Sub-industry: {c['Sub-industry']}\nQuarter: {quarter}\nFiled: {filed}\nSource: {url}\n"
            f"Pages kept: {len(kept)} of {len(pages)}\n\n")
    os.makedirs(f"{OUT}/{quarter}/_full", exist_ok=True)
    open(f"{OUT}/{quarter}/{c['Code']}.txt", "w", encoding="utf-8").write(head + "\n\n".join(kept))
    full = "\n\n".join(f"--- page {i + 1} ---\n{p.strip()}" for i, p in enumerate(pages))
    open(f"{OUT}/{quarter}/_full/{c['Code']}.txt", "w", encoding="utf-8").write(head + full)
    return len(kept)


# ---------- run ----------
rows = list(csv.DictReader(open("data/value_chain_leaders.csv", encoding="utf-8")))
targets = [r for r in rows if (r["Code"] in CODES if CODES else r.get("Read mode", "") != "Full read")]
hand = {}
if os.path.exists("data/ppt_sources.csv"):
    for r in csv.DictReader(open("data/ppt_sources.csv", encoding="utf-8")):
        hand[(r["code"].strip(), r["quarter"].strip())] = r["url"].strip()

os.makedirs(OUT, exist_ok=True)
log = {}
if os.path.exists(LOG):
    for r in csv.DictReader(open(LOG, encoding="utf-8")):
        log[(r["code"], r["quarter"])] = r

nse_refusals = 0                          # two refusals in a row: NSE blocks GitHub, stop asking
for n, c in enumerate(targets, 1):
    code = c["Code"]
    todo = [q for q in QUARTERS if not os.path.exists(f"{OUT}/{q}/{code}.txt")]
    if not todo:
        continue
    filings = None if nse_refusals >= 2 else nse_filings(code)
    nse_refusals = nse_refusals + 1 if filings is None else 0
    if nse_refusals == 2:
        print("NSE refused twice; using hand links only.", flush=True)
    by_q = {}
    for f in filings or []:
        url = f.get("attchmntFile") or ""
        desc = f"{f.get('desc', '')} {f.get('attchmntText', '')} {url.rsplit('/', 1)[-1]}"
        if not (PPT_DESC.search(desc) and url.lower().endswith(".pdf")):
            continue
        try:
            filed = datetime.strptime(f["an_dt"], "%d-%b-%Y %H:%M:%S")
        except (KeyError, ValueError):
            continue
        by_q.setdefault(quarter_of(filed), []).append((filed, url))
    for q in todo:
        cands = [(f"{d:%Y-%m-%d}", u) for d, u in sorted(by_q.get(q, []))]
        if (code, q) in hand:
            cands.insert(0, ("hand", hand[(code, q)]))
        best, status, note = None, "no_ppt_found", "" if filings is not None else "NSE refused; no hand link"
        for filed, url in cands:
            pages = pdf_pages(url)
            if pages and len(pages) < MIN_PAGES and linked_pdf("\n".join(pages)):
                url = linked_pdf("\n".join(pages))  # letter points to the deck on the company site
                pages = pdf_pages(url)
            if not pages or len(pages) < MIN_PAGES:
                note = f"no deck (letter/notice or download failed): {url}"
                continue
            if is_transcript(url, pages):     # calls are read from transcripts elsewhere, not here
                note = f"call transcript, not a deck: {url}"
                continue
            hits = quarter_hits("\n".join(pages), q)
            if best is None or (hits, len(pages)) > (best[0], len(best[3])):
                best = (hits, filed, url, pages)
        if best:
            hits, filed, url, pages = best
            kept = save(c, q, filed, url, pages)
            status = "saved" if hits else "saved_check_quarter"   # deck never names the quarter
            note = "" if hits else "quarter not named in deck - check"
            log[(code, q)] = dict(code=code, quarter=q, status=status, filed=filed, source=url,
                                  pages_kept=kept, pages_total=len(pages), note=note)
        else:
            log[(code, q)] = dict(code=code, quarter=q, status=status, filed="", source="",
                                  pages_kept=0, pages_total=0, note=note)
        print(f"{n}/{len(targets)} {code} {q}: {log[(code, q)]['status']}", flush=True)
    time.sleep(1)

with open(LOG, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
    w.writeheader()
    w.writerows(sorted(log.values(), key=lambda r: (r["code"], r["quarter"])))
print("Saved:", sum(1 for r in log.values() if r["status"].startswith("saved")), "of", len(log))
