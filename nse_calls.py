"""Nightly NSE check for the tracking list: results filed, call transcripts and call recordings.

Reads NSE's announcements for the last DAYS days (default 4, so a missed night is covered) and keeps the
"Analysts/Institutional Investor Meet/Con. Call Updates" filings of companies in data/value_chain_leaders.csv:
  transcript  -> its PDF goes into data/extra_sources.csv (fetch_queue.py reads it, quarter check decides)
  recording   -> the links inside the filing's PDF go into data/extra_sources.csv as recordings
                 (transcribe_audio.py downloads them, direct files or web pages through yt-dlp)
Also lists who filed this quarter's results (integrated filings, quarter end = CONFIG results_col).
Writes data/nse_calls/<QUARTER>.csv (every filing seen) and data/nse_calls/<QUARTER>_results.csv.
Only filings inside the quarter's call window count. Rows are added once; reruns are safe.
"""
import csv, os, re, subprocess, tempfile, time
from datetime import date, datetime, timedelta, timezone
import requests
import fetch_fin as F
from qcheck import CONFIGS, is_audio

QUARTER = os.environ.get("QUARTER") or "Q3FY27"
CONFIG = CONFIGS[QUARTER]
DAYS = int(os.environ.get("DAYS") or 4)
OUT = "data/nse_calls"
LOG, RES, EXTRA = f"{OUT}/{QUARTER}.csv", f"{OUT}/{QUARTER}_results.csv", "data/extra_sources.csv"
FIELDS = ["code", "filed", "kind", "pdf", "links", "text"]
NSE_REC = "NSE recording"                      # extra_sources note prefix: a recording page, not a PDF
GLUED = re.compile(r"(?<=[A-Za-z0-9/_-])(Please|Below|Kindly|You|We|This|The|For|And|Link|Click|Thanking|Thank|Regards|Yours)$")
SKIP_HOST = re.compile(r"nseindia|bseindia|sebi\.gov|mailto:|linkedin|twitter|facebook|instagram", re.I)


def read(p):
    return list(csv.DictReader(open(p, encoding="utf-8"))) if os.path.exists(p) else []


def write(p, rows, fields):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def live(u):
    """True if the link answers (a recording or page, not a 404)."""
    try:
        r = F.s.get(u, timeout=20, stream=True, allow_redirects=True)
        r.close()
        return r.status_code < 400
    except requests.RequestException:
        return False


def pdf_links(url):
    """Every web link in the filing's PDF (recording links are usually inside it). Clickable links are taken
    as they are; a link written as text can wrap onto the next line, so the joined form is kept when it answers."""
    try:
        r = F.s.get(url, timeout=60)
    except requests.RequestException:
        return None
    if not r.ok or r.content[:4] != b"%PDF":
        return None
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(r.content)
        f.flush()
        text = subprocess.run(["pdftotext", "-raw", f.name, "-"], capture_output=True, text=True, errors="replace").stdout
    clicks = [u.decode("latin-1").rstrip(".,;") for u in re.findall(rb"/URI\s*\((.*?)\)", r.content)]
    found = list(clicks)
    lines = text.splitlines()
    for i, line in enumerate(lines):
        for m in re.finditer(r"https?://[^\s<>\"')\]]+", line):
            u = m.group(0).rstrip(".,;")
            if m.end() >= len(line.rstrip()) and i + 1 < len(lines) and lines[i + 1].strip():
                nxt = re.match(r"[^\s<>\"')\]]+", lines[i + 1].strip())
                if nxt and not any(c.startswith(u) for c in clicks) and live(u + nxt.group(0).rstrip(".,;")):
                    u += nxt.group(0).rstrip(".,;")
            if not any(c.startswith(u) for c in found if c != u):
                found.append(u)
    out = []
    for u in found:
        u = GLUED.sub("", u)                     # "...mp3Please" -> "...mp3": next word stuck on in the PDF
        if u.startswith("http") and not SKIP_HOST.search(u) and u not in out:
            out.append(u)
    return out


def kind(t):
    if re.search(r"transcript", t, re.I):
        return "transcript"
    if re.search(r"recording|audio|video|webcast", t, re.I):
        return "recording"
    return "schedule"


def main():
    track = {c["Code"]: c for c in read("data/value_chain_leaders.csv") if c["Read wave"] in CONFIG["waves"]}
    w0, w1 = CONFIG["window"]
    today = (date.fromisoformat(os.environ["END"]) if os.environ.get("END")          # test: an earlier day
             else datetime.now(timezone(timedelta(hours=5, minutes=30))).date())
    start = max(today - timedelta(days=DAYS), date.fromisoformat(w0 + "-01"))
    if start > today:
        print(f"{QUARTER}: call window starts {w0}; nothing to check yet")
        return
    fd, td = start.strftime("%d-%m-%Y"), today.strftime("%d-%m-%Y")

    # ---- results filed for this quarter ----
    qe = datetime.strptime(CONFIG["results_col"], "%b %Y")
    qe_txt = {3: "31-MAR", 6: "30-JUN", 9: "30-SEP", 12: "31-DEC"}[qe.month] + f"-{qe.year}"
    res = {r["code"]: r for r in read(RES)}
    for page in range(1, 40):
        rows = F.api("integrated-filing-results", {"index": "equities", "type": "Integrated Filing- Financials",
                                                   "from_date": fd, "to_date": td, "page": page, "size": 100}) or []
        for x in rows:
            c = x.get("symbol", "")
            if c in track and (x.get("qe_Date") or "").upper() == qe_txt and c not in res:
                res[c] = dict(code=c, filed=(x.get("broadcast_Date") or x.get("creation_Date") or "")[:11])
        if len(rows) < 100:
            break
        time.sleep(1)
    write(RES, sorted(res.values(), key=lambda r: r["code"]), ["code", "filed"])

    # ---- call filings ----
    log = read(LOG)
    seen = {(r["code"], r["pdf"]) for r in log}
    extra = read(EXTRA)
    have = {(r["code"], r["url"]) for r in extra}
    d = start
    while d <= today:
        day = d.strftime("%d-%m-%Y")
        for x in F.api("corporate-announcements", {"index": "equities", "from_date": day, "to_date": day}) or []:
            c, pdf = x.get("symbol", ""), x.get("attchmntFile") or ""
            if c not in track or "Con. Call" not in (x.get("desc") or "") or (c, pdf) in seen or not pdf:
                continue
            t = x.get("attchmntText") or ""
            k = kind(t)
            row = dict(code=c, filed=(x.get("an_dt") or "")[:11], kind=k, pdf=pdf, links="", text=t[:200])
            if k == "transcript" and (c, pdf) not in have:
                extra.append(dict(code=c, quarter=QUARTER, url=pdf, note=f"NSE transcript filing {row['filed']} (auto)"))
                have.add((c, pdf))
            elif k == "recording":
                links = pdf_links(pdf)
                if links is None:
                    row["links"] = "pdf_unreadable"
                else:
                    row["links"] = " ".join(links) or "no_link_in_pdf"
                    for u in links:
                        if (c, u) not in have:
                            note = ("NSE audio" if is_audio(u) else NSE_REC) + f" filing {row['filed']} (auto)"
                            extra.append(dict(code=c, quarter=QUARTER, url=u, note=note))
                            have.add((c, u))
                time.sleep(1)
            log.append(row)
            seen.add((c, pdf))
        d += timedelta(days=1)
        time.sleep(1)
    write(LOG, log, FIELDS)
    write(EXTRA, extra, ["code", "quarter", "url", "note"])
    by = {k: sum(r["kind"] == k for r in log) for k in ("transcript", "recording", "schedule")}
    print(f"{QUARTER} {fd} to {td}: results filed {len(res)}, call filings {by}")


if __name__ == "__main__":
    main()
