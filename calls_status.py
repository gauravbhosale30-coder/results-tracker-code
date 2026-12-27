"""Morning status of this quarter's calls, for the 8:30 AM IST update.

Reads (private data repo, checked out into ./data):
  data/value_chain_leaders.csv             the companies we read
  data/queue/<QUARTER>/                     saved calls (PDF transcript or audio) and the fetch logs
  data/nse_calls/<QUARTER>*.csv             what NSE filings showed (results, transcripts, recordings)
Writes, in this public repo, status/<QUARTER>.md (counts, plus names only of calls that failed and need a
hand). Each company's state, so the next morning can say what is new, stays in the private repo.
No transcript text, scores or other company lists go into the public files.
"""
import csv, json, os
from datetime import datetime, timedelta, timezone
from qcheck import CONFIGS

QUARTER = os.environ.get("QUARTER") or "Q3FY27"
CONFIG = CONFIGS[QUARTER]
Q = f"data/queue/{QUARTER}"
OUT = "status"
STATE = f"data/nse_calls/{QUARTER}_state.json"   # every company's state: private repo only
FAIL_WHY = {"download_failed": "recording or transcript link would not download",
            "transcribe_failed": "recording would not decode", "no_speech": "recording has no speech",
            "too_long": "recording is too long to decode here", "not_quarter_call": "file is not this quarter's call",
            "no_text": "transcript PDF has no readable text", "audio_failed": "recording would not decode",
            "pdf_unreadable": "NSE recording filing would not open", "no_link_in_pdf": "NSE recording filing has no link in it"}


def read(p):
    return list(csv.DictReader(open(p, encoding="utf-8"))) if os.path.exists(p) else []


def main():
    ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    names = {c["Code"]: c["Company"] for c in read("data/value_chain_leaders.csv") if c["Read wave"] in CONFIG["waves"]}
    files = {f[:-4] for f in os.listdir(Q) if f.endswith(".txt")} if os.path.isdir(Q) else set()
    audio_only = {c for c in files if "Source type: audio" in open(f"{Q}/{c}.txt", encoding="utf-8").read(2000)}
    fetch = {r["code"]: r["status"] for r in read(f"{Q}/_log.csv")}
    alog = {}
    for r in read(f"{Q}/_audio_log.csv"):                       # last result per company
        alog[r["code"]] = r["status"]
    nse = {}
    for r in read(f"data/nse_calls/{QUARTER}.csv"):
        nse.setdefault(r["code"], []).append(r)
    results = {r["code"] for r in read(f"data/nse_calls/{QUARTER}_results.csv")}

    state = {}
    for c in names:
        if c in files:
            state[c] = ("transcript" if c not in audio_only else
                        "audio_fix_ready" if os.path.exists(f"{Q}/_transcript_update/{c}.txt") else "audio_transcript_pending")
        elif fetch.get(c) == "no_call_held":
            state[c] = "no_call_held"
        else:
            bad = [r["links"] for r in nse.get(c, []) if r["kind"] == "recording" and r["links"] in FAIL_WHY]
            why = alog.get(c) if alog.get(c) in FAIL_WHY else fetch.get(c) if fetch.get(c) in FAIL_WHY else (bad[0] if bad else "")
            if why:
                state[c] = "failed:" + why
            elif nse.get(c) or fetch.get(c) == "call_done_transcript_pending":
                state[c] = "call_held_waiting"
            elif c in results:
                state[c] = "results_out_no_call_yet"
            else:
                state[c] = "not_yet"

    os.makedirs(OUT, exist_ok=True)
    prev = {}
    if os.path.exists(STATE):
        prev = json.load(open(STATE)).get("state", {})
    done = {"transcript", "audio_transcript_pending", "audio_fix_ready"}
    new_read = [c for c in state if state[c] in done and prev.get(c) not in done]
    upgraded = [c for c in state if state[c] in ("transcript", "audio_fix_ready") and prev.get(c) == "audio_transcript_pending"]
    failed = sorted((c for c in state if state[c].startswith("failed:")), key=lambda c: names[c])
    n = lambda k: sum(v == k for v in state.values())
    lines = [f"# {CONFIG['label']} calls: morning status {ist:%d %b %Y}", "",
             f"- New overnight: {len(new_read)} call(s) ready to read "
             f"({sum(state[c] == 'transcript' for c in new_read)} transcript, {sum(state[c] != 'transcript' for c in new_read)} from audio)",
             f"- Official transcript arrived for {len(upgraded)} call(s) first read from audio",
             f"- Failed, need a hand: {len(failed)}",
             f"- Totals: {n('transcript')} transcripts, {n('audio_transcript_pending')} audio (transcript pending), "
             f"{n('audio_fix_ready')} audio read waiting to be fixed from the transcript, "
             f"{n('call_held_waiting')} call held but nothing to read yet, {n('results_out_no_call_yet')} results out with no call yet, "
             f"{n('no_call_held')} held no call, {n('not_yet')} not reported, out of {len(names)} companies", ""]
    if failed:
        lines += ["## Failed"] + [f"- {names[c]} ({c}): {FAIL_WHY[state[c][7:]]}" for c in failed]
    open(f"{OUT}/{QUARTER}.md", "w").write("\n".join(lines) + "\n")
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump({"date": f"{ist:%Y-%m-%d}", "state": state}, open(STATE, "w"), indent=0, sort_keys=True)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
