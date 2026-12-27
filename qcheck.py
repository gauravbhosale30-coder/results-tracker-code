"""Quarter check shared by the PDF fetch (fetch_queue.py) and the audio fetch (transcribe_audio.py).

A real Q2 call names Q2/H1 FY27 more often than Q1 FY27 (Q4 FY26: Q4 FY26 more often than Q3 FY26). Q1 calls also say "Q2 FY27"
(guidance), so a single mention is not enough: tested on the 468 Q1 transcripts,
"any mention" wrongly passed 83 of them, "Q2 mentions > Q1 mentions" passed 1.
"""
import re

Q2_RE = re.compile(r"Q2\s*-?\s*(FY|F\.Y\.)\s*'?(20)?27|H1\s*-?\s*(FY|F\.Y\.)\s*'?(20)?27|"
                   r"(second|2nd) quarter (and (the )?(first )?half[- ]year )?(of |for )?(the )?"
                   r"(fiscal|financial year|FY)\s*'?(20)?(27|2026-27)|"
                   r"(quarter|half[- ]?year|six months) (and (half[- ]year|six months) )?ended (on )?"
                   r"(30(th)? sep(tember|t)?\.?,? 2026|sep(tember|t)?\.? 30(th)?,? 2026)|"
                   r"[QH]2 (of )?(FY ?)?2026-27|Q2\s*(FY)?\s*2027|Q2'27", re.I)
Q1_RE = re.compile(r"Q1\s*-?\s*(FY|F\.Y\.)\s*'?(20)?27|(first|1st) quarter (of |for )?(the )?"
                   r"(fiscal|financial year|FY)\s*'?(20)?(27|2026-27)|"
                   r"quarter ended (on )?(30(th)? june,? 2026|june 30(th)?,? 2026)|"
                   r"Q1 (of )?(FY ?)?2026-27|Q1\s*(FY)?\s*2027|Q1'27", re.I)

# Calendar-year reporters (Castrol, Varun Beverages...): the Sep quarter is their Q3 / nine months.
CY_RE = re.compile(r"Q3\s*(CY|C\.Y\.)?\s*'?(20)?26\b|Q3 (of )?(CY|calendar year )?(20)?26|"
                   r"third quarter (of )?(20|CY ?|calendar year ?)?26|"
                   r"(nine|9) months ended (on )?(30(th)? sep|sep(tember|t)?\.? 30)", re.I)
# Weak fallback when a call never writes "FY27": bare Q2/H1 words must outnumber bare Q1 words.
# Tested on the 468 Q1 transcripts it wrongly passes 14 (3%), so files saved this way are flagged.
WEAK_THIS = re.compile(r"\b(Q2|H1|second quarter|first half|september quarter|sept?(ember)?[- ]quarter)\b", re.I)
WEAK_PREV = re.compile(r"\b(Q1|first quarter|june quarter)\b", re.I)

# ---------- Q4 FY26 (Jan-Mar 2026; calls Apr-Jun 2026) ----------
# A real Q4 call names Q4 FY26 / the year ended 31 Mar 2026 more often than Q3 FY26.
Q4_RE = re.compile(r"Q4\s*-?\s*(FY|F\.Y\.)\s*'?(20)?26\b|H2\s*-?\s*(FY|F\.Y\.)\s*'?(20)?26\b|"
                   r"(fourth|4th) quarter (and (the )?(full|financial|fiscal) year )?(of |for )?(the )?"
                   r"(fiscal|financial year|FY)\s*'?(20)?(26|2025-26)\b|"
                   r"(quarter|year|twelve months|financial year) (and (the )?(financial |full |fiscal )?year )?"
                   r"ended (on )?(31(st)? march,? 2026|march 31(st)?,? 2026)|"
                   r"Q4 (of )?(FY ?)?2025-26|Q4\s*(FY)?\s*2026\b(?!-)|Q4'26|"
                   r"(full|financial|fiscal) year (20)?26\b|FY ?'?(20)?26 (results|performance)", re.I)
Q3FY26_RE = re.compile(r"Q3\s*-?\s*(FY|F\.Y\.)\s*'?(20)?26\b|9M\s*-?\s*(FY|F\.Y\.)\s*'?(20)?26\b|"
                       r"(third|3rd) quarter (of |for )?(the )?(fiscal|financial year|FY)\s*'?(20)?(26|2025-26)\b|"
                       r"(quarter|nine months) ended (on )?(31(st)? dec(ember)?,? 2025|dec(ember)?\.? 31(st)?,? 2025)|"
                       r"Q3 (of )?(FY ?)?2025-26|Q3'26", re.I)
# Calendar-year reporters: Jan-Mar 2026 is their Q1 CY26.
CY_Q1_RE = re.compile(r"Q1\s*(CY|C\.Y\.)\s*'?(20)?26\b|Q1 (of )?(CY|calendar year )(20)?26\b|"
                      r"Q1 2026\b(?!-)|first quarter (of )?(20|CY ?|calendar year ?)26\b", re.I)
WEAK_THIS_Q4 = re.compile(r"\b(Q4|H2|fourth quarter|second half|march quarter|full[- ]year)\b", re.I)
# Later calls (Q1/Q2 FY27) also quote Q4 FY26 for comparison, so their own quarter counts against too.
WEAK_PREV_Q4 = re.compile(r"\b(Q3|9M|third quarter|nine months|december quarter|"
                          r"Q1|Q2|H1|first quarter|second quarter|june quarter|september quarter)\b", re.I)
# AGM transcripts (some in June) talk about FY26 all through: reject when the title says AGM
# and does not say earnings/results call.
# ---------- Q1 FY26 (Apr-Jun 2025; calls Jul-Sep 2025) ----------
# A real Q1 FY26 call names Q1 FY26 / the quarter ended 30 Jun 2025 more often than Q4 FY25
# (later calls, Q2 FY26 and Q1/Q2 FY27, also quote Q1 FY26, so their own quarter counts against too).
Q1FY26_RE = re.compile(r"Q\s?[1Il]\s*-?\s*(of\s*)?(FY|F\.Y\.)\s*'?\s*(20)?26\b(?!-)|1Q\s*(FY|F\.Y\.)?\s*'?(20)?26\b(?!-)|"
                       r"(first|1st) quarter (of |for )?(the )?"
                       r"(fiscal|financial year|FY)\s*'?(20)?(26|2025-26)\b|"
                       r"(quarter|three months) ended (on )?(30(th)? june,? 2025|june 30(th)?,? 2025)|"
                       r"Q1 (of )?(FY ?)?2025-26|Q1\s*(FY)?\s*2026\b(?!-)|Q1'26", re.I)
Q4FY25_RE = re.compile(r"Q4\s*-?\s*(of\s*)?(FY|F\.Y\.)\s*'?\s*(20)?25\b|4Q\s*(FY|F\.Y\.)?\s*'?(20)?25\b|"
                       r"quarter 4 (of )?(the )?(financial year|fiscal|FY)\s*'?(20)?25\b|H2\s*-?\s*(FY|F\.Y\.)\s*'?(20)?25\b|"
                       r"(fourth|4th) quarter (of |for )?(the )?(fiscal|financial year|FY)\s*'?(20)?(25|2024-25)\b|"
                       r"(quarter|year|twelve months) ended (on )?(31(st)? march,? 2025|march 31(st)?,? 2025)|"
                       r"Q4 (of )?(FY ?)?2024-25|Q4'25", re.I)
Q2FY26_RE = re.compile(r"Q\s?2\s*-?\s*(of\s*)?(FY|F\.Y\.)\s*'?\s*(20)?26\b(?!-)|H1\s*-?\s*(of\s*)?(FY|F\.Y\.)\s*'?\s*(20)?26\b(?!-)|"
                       r"2Q\s*(FY|F\.Y\.)?\s*'?(20)?26\b(?!-)|"
                       r"(second|2nd) quarter (and (the )?(first )?half[- ]year )?(of |for )?(the )?(fiscal|financial year|FY)\s*'?(20)?(26|2025-26)\b|"
                       r"(quarter|half[- ]?year|six months) (and (half[- ]year|six months) )?ended (on )?(30(th)? sep(tember|t)?\.?,? 2025|sep(tember|t)?\.? 30(th)?,? 2025)|"
                       r"(Q2|H1) (of )?(FY ?)?2025-26|Q2\s*(FY)?\s*2026\b(?!-)|Q2'26", re.I)
# Calendar-year reporters: Jul-Sep 2025 is their Q3 CY25 / nine months.
CY_Q3_25_RE = re.compile(r"Q3\s*(CY|C\.Y\.)\s*'?(20)?25\b|3Q\s*(CY|C\.Y\.)?\s*'?(20)?25\b|Q3 (of )?(CY|calendar year )(20)?25\b|"
                         r"Q3 2025\b(?!-)|third quarter (of )?(20|CY ?|calendar year ?)25\b|"
                         r"(nine|9) months ended (on )?(30(th)? sep(tember|t)?\.?,? 2025|sep(tember|t)?\.? 30(th)?,? 2025)", re.I)
# Calendar-year reporters: Apr-Jun 2025 is their Q2 CY25 / first half.
CY_Q2_25_RE = re.compile(r"Q2\s*(CY|C\.Y\.)\s*'?(20)?25\b|2Q\s*(CY|FY|C\.Y\.)?\s*'?(20)?25\b|Q2 (of )?(CY|calendar year )(20)?25\b|"
                         r"Q2 2025\b(?!-)|second quarter (of )?(20|CY ?|calendar year ?)25\b|"
                         r"(six months|half[- ]?year) ended (on )?(30(th)? june,? 2025|june 30(th)?,? 2025)", re.I)
# ---------- Q3 FY26 (Oct-Dec 2025; calls Jan-Mar 2026) ----------
# Title-page tolerant Q3 FY26 forms (QIII is rare; 3Q / 9M / "third quarter and nine months").
Q3FY26X_RE = re.compile(r"Q\s?3\s*-?\s*(of\s*)?(FY|F\.Y\.)\s*'?\s*(20)?26\b(?!-)|3Q\s*(FY|F\.Y\.)?\s*'?(20)?26\b(?!-)|"
                        r"9M\s*-?\s*(of\s*)?(FY|F\.Y\.)\s*'?\s*(20)?26\b(?!-)|"
                        r"(third|3rd) quarter (and (the )?nine months )?(of |for )?(the )?(fiscal|financial year|FY)\s*'?(20)?(26|2025-26)\b|"
                        r"(quarter|three months|nine months) (and (the )?nine months )?ended (on )?"
                        r"(31(st)? dec(ember)?\.?,? 2025|dec(ember)?\.? 31(st)?,? 2025)|"
                        r"(Q3|9M) (of )?(FY ?)?2025-26|Q3\s*(FY)?\s*2026\b(?!-)|Q3'26", re.I)
# Calendar-year reporters: Oct-Dec 2025 is their Q4 CY25 / full year 2025.
CY_Q4_25_RE = re.compile(r"Q4\s*(CY|C\.Y\.)\s*'?(20)?25\b|4Q\s*(CY|C\.Y\.)?\s*'?(20)?25\b|Q4 (of )?(CY|calendar year )(20)?25\b|"
                         r"Q4 2025\b(?!-)|fourth quarter (of )?(20|CY ?|calendar year ?)25\b|"
                         r"(year|twelve months) ended (on )?(31(st)? dec(ember)?\.?,? 2025|dec(ember)?\.? 31(st)?,? 2025)", re.I)
# Q3 calls guide on Q4 FY26: only the short Q4 forms count against (not "full year FY26").
Q4FY26_SHORT_RE = re.compile(r"Q4\s*-?\s*(of\s*)?(FY|F\.Y\.)\s*'?\s*(20)?26\b(?!-)|4Q\s*(FY|F\.Y\.)?\s*'?(20)?26\b(?!-)|"
                             r"(quarter|three months) ended (on )?(31(st)? march,? 2026|march 31(st)?,? 2026)", re.I)
WEAK_THIS_Q3 = re.compile(r"\b(Q3|9M|third quarter|nine months|december quarter|dec(ember)?[- ]quarter)\b", re.I)
# Q3 calls talk about FY27 a lot (next-year outlook), so FY27 does not count against; FY28 does.
WEAK_PREV_Q3 = re.compile(r"\b(Q2|H1|second quarter|first half|september quarter)\b|\b(FY|F\.Y\.)\s*'?(20)?28\b|2027-28", re.I)

# ---------- Q3 FY27 (Oct-Dec 2026; calls Jan-Mar 2027) ----------
Q3FY27_RE = re.compile(r"Q\s?3\s*-?\s*(of\s*)?(FY|F\.Y\.)\s*'?\s*(20)?27\b(?!-)|3Q\s*(FY|F\.Y\.)?\s*'?(20)?27\b(?!-)|"
                       r"9M\s*-?\s*(of\s*)?(FY|F\.Y\.)\s*'?\s*(20)?27\b(?!-)|"
                       r"(third|3rd) quarter (and (the )?nine months )?(of |for )?(the )?(fiscal|financial year|FY)\s*'?(20)?(27|2026-27)\b|"
                       r"(quarter|three months|nine months) (and (the )?nine months )?ended (on )?"
                       r"(31(st)? dec(ember)?\.?,? 2026|dec(ember)?\.? 31(st)?,? 2026)|"
                       r"(Q3|9M) (of )?(FY ?)?2026-27|Q3\s*(FY)?\s*2027\b(?!-)|Q3'27", re.I)
# Calendar-year reporters: Oct-Dec 2026 is their Q4 CY26 / full year 2026.
CY_Q4_26_RE = re.compile(r"Q4\s*(CY|C\.Y\.)\s*'?(20)?26\b|4Q\s*(CY|C\.Y\.)?\s*'?(20)?26\b|Q4 (of )?(CY|calendar year )(20)?26\b|"
                         r"Q4 2026\b(?!-)|fourth quarter (of )?(20|CY ?|calendar year ?)26\b|"
                         r"(year|twelve months) ended (on )?(31(st)? dec(ember)?\.?,? 2026|dec(ember)?\.? 31(st)?,? 2026)", re.I)
# Q3 calls guide on Q4 FY27: only the short Q4 forms count against.
Q4FY27_SHORT_RE = re.compile(r"Q4\s*-?\s*(of\s*)?(FY|F\.Y\.)\s*'?\s*(20)?27\b(?!-)|4Q\s*(FY|F\.Y\.)?\s*'?(20)?27\b(?!-)|"
                             r"(quarter|three months) ended (on )?(31(st)? march,? 2027|march 31(st)?,? 2027)", re.I)
# Q3 FY27 calls talk about FY28 (next-year outlook), so FY28 does not count against; FY29 does.
WEAK_PREV_Q3_27 = re.compile(r"\b(Q2|H1|second quarter|first half|september quarter)\b|\b(FY|F\.Y\.)\s*'?(20)?29\b|2028-29", re.I)

WEAK_THIS_Q1 = re.compile(r"\b(Q1|first quarter|june quarter)\b", re.I)
WEAK_PREV_Q1 = re.compile(r"\b(Q4|fourth quarter|march quarter)\b", re.I)

AGM_RE = re.compile(r"annual general meeting|\bAGM\b", re.I)
CALL_RE = re.compile(r"earnings|results?\s+(conference\s+)?call|conference call|concall", re.I)

# Audio: spoken forms Whisper writes that the PDF patterns miss ("Q2 of FY27", "first half of FY27")
FYS = r"(FY|F ?by|F5|AY|F\.Y\.|F Y|fiscal( year)?|financial year)"     # how Whisper writes "FY"

CONFIGS = {
    # Every Oct-Dec call must pass the Q2 check (Oct-Nov also hold investor meets).
    # "Not read" = the 11 names with no Q1 call: try again for a first baseline.
    # results_col = the Screener quarterly-results column used by the audio number check.
    # baseline = put the previous quarter's record (promises, scores) on top of each transcript.
    "Q2FY27": dict(window=("2026-10", "2026-12"), this=(Q2_RE, CY_RE), prev=Q1_RE,
                   weak_this=WEAK_THIS, weak_prev=WEAK_PREV,
                   waves=("Wave 1", "Wave 2", "Not read"), results_col="Sep 2026",
                   label="Q2 FY27", baseline=True, annual_call=False,
                   audio_this=(re.compile(r"\b[QH]2,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?27\b|"
                                          r"\b(first half|H1) (of )?(the )?(FY|fiscal( year)?|financial year) ?'?(20)?27\b", re.I),
                               # spoken period without the day: "the quarter ended September 2026"
                               re.compile(r"(quarter|half[- ]?year|six months) ended (on )?(30(th)? )?sep(tember|t)?\.?,? 2026", re.I)),
                   audio_prev=re.compile(r"\bQ1,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?27\b|"
                                         r"(quarter|three months) ended (on )?(30(th)? )?june,? 2026", re.I),
                   prompt="Q2 FY27, H1 FY27, Q1 FY27"),
    # Q4 FY26: the annual-results call (full year + FY27 guidance). Earliest quarter, so no baseline
    # on top. Wealth First's annual call is read here.
    "Q4FY26": dict(window=("2026-04", "2026-06"), this=(Q4_RE, CY_Q1_RE),
                   prev=re.compile(f"(?:{Q3FY26_RE.pattern})|(?:{Q1_RE.pattern})|(?:{Q2_RE.pattern})", re.I),
                   weak_this=WEAK_THIS_Q4, weak_prev=WEAK_PREV_Q4,
                   waves=("Wave 1", "Wave 2", "Not read"), results_col="Mar 2026",
                   label="Q4 FY26", baseline=False, annual_call=True, exclude=(AGM_RE, CALL_RE),
                   audio_this=(re.compile(r"\bQ4,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?26\b|"
                                          r"\b(second half|H2) (of )?(the )?(FY|fiscal( year)?|financial year) ?'?(20)?26\b", re.I),
                               re.compile(r"(quarter|year) ended (on )?(31(st)? )?march,? 2026", re.I)),
                   audio_prev=re.compile(r"\bQ3,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?26\b|"
                                         r"(quarter|three months|nine months) ended (on )?(31(st)? )?december,? 2025", re.I),
                   prompt="Q4 FY26, FY26, FY27 guidance, Q3 FY26"),
    # Q1 FY26: year-ago base for Q1 FY27. Now the earliest quarter, so no baseline on top.
    # Wealth First (annual call only) is skipped here.
    "Q1FY26": dict(window=("2025-07", "2025-09"), this=(Q1FY26_RE, CY_Q2_25_RE),
                   prev=re.compile(f"(?:{Q4FY25_RE.pattern})|(?:{Q2FY26_RE.pattern})|(?:{Q1_RE.pattern})|(?:{Q2_RE.pattern})", re.I),
                   weak_this=WEAK_THIS_Q1, weak_prev=WEAK_PREV_Q1,
                   waves=("Wave 1", "Wave 2", "Not read"), results_col="Jun 2025",
                   label="Q1 FY26", baseline=False, annual_call=False, exclude=(AGM_RE, CALL_RE),
                   title_chars=4000,    # cover + title page: names this quarter and no other -> accept
                   audio_this=(re.compile(r"\bQ1,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?26\b", re.I),
                               re.compile(r"(quarter|three months) ended (on )?(30(th)? )?june,? 2025", re.I)),
                   audio_prev=re.compile(r"\bQ4,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?25\b|"
                                         r"(quarter|year) ended (on )?(31(st)? )?march,? 2025", re.I),
                   prompt="Q1 FY26, FY26 guidance, Q4 FY25, FY25"),
    # Q2 FY26 (Jul-Sep 2025; calls Oct-Dec 2025): back-quarter between Q1 FY26 and Q4 FY26.
    # Later calls (Q3/Q4 FY26, Q1/Q2 FY27) quote Q2 FY26 for comparison, so their own quarter counts against.
    "Q2FY26": dict(window=("2025-10", "2025-12"), this=(Q2FY26_RE, CY_Q3_25_RE),
                   prev=re.compile(f"(?:{Q1FY26_RE.pattern})|(?:{Q3FY26_RE.pattern})|(?:{Q1_RE.pattern})|(?:{Q2_RE.pattern})", re.I),
                   # weak path: a call that keeps naming FY27 / 2026-27 is a later year's call
                   weak_this=WEAK_THIS, weak_prev=re.compile(f"(?:{WEAK_PREV.pattern})|\\b(FY|F\\.Y\\.)\\s*'?(20)?27\\b|2026-27", re.I),
                   waves=("Wave 1", "Wave 2", "Not read"), results_col="Sep 2025",
                   label="Q2 FY26", baseline=False, annual_call=False, exclude=(AGM_RE, CALL_RE),
                   title_chars=4000,
                   audio_this=(re.compile(r"\bQ2,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?26\b|"
                                          r"\b(first half|H1) (of )?(the )?(FY|fiscal( year)?|financial year) ?'?(20)?26\b", re.I),
                               re.compile(r"(quarter|half[- ]?year|six months) ended (on )?(30(th)? )?sep(tember|t)?\.?,? 2025", re.I)),
                   audio_prev=re.compile(r"\bQ1,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?26\b|"
                                         r"(quarter|three months) ended (on )?(30(th)? )?june,? 2025", re.I),
                   prompt="Q2 FY26, H1 FY26, Q1 FY26"),
    # Q3 FY26 (Oct-Dec 2025; calls Jan-Mar 2026): back-quarter between Q2 FY26 and Q4 FY26.
    # Q3 FY26 / 9M FY26 or Q4 CY25 must outnumber Q2 FY26, Q1 FY26, Q4 FY26 (short forms) and FY27 quarters.
    # No baseline block: the reader opens the company's Q2 FY26 record directly.
    "Q3FY26": dict(window=("2026-01", "2026-03"), this=(Q3FY26X_RE, CY_Q4_25_RE),
                   prev=re.compile(f"(?:{Q2FY26_RE.pattern})|(?:{Q1FY26_RE.pattern})|(?:{Q4FY26_SHORT_RE.pattern})|"
                                   f"(?:{Q1_RE.pattern})|(?:{Q2_RE.pattern})", re.I),
                   weak_this=WEAK_THIS_Q3, weak_prev=WEAK_PREV_Q3,
                   waves=("Wave 1", "Wave 2", "Not read"), results_col="Dec 2025",
                   label="Q3 FY26", baseline=False, annual_call=False, exclude=(AGM_RE, CALL_RE),
                   title_chars=4000,
                   audio_this=(re.compile(r"\bQ3,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?26\b|"
                                          r"\b(nine months|9 months|9M) (of )?(the )?(FY|fiscal( year)?|financial year) ?'?(20)?26\b", re.I),
                               re.compile(r"(quarter|three months|nine months) ended (on )?(31(st)? )?december,? 2025", re.I)),
                   audio_prev=re.compile(r"\bQ2,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?26\b|"
                                         r"(quarter|half[- ]?year|six months) ended (on )?(30(th)? )?sep(tember|t)?\.?,? 2025", re.I),
                   prompt="Q3 FY26, 9M FY26, Q2 FY26, FY27"),
    # Q1 FY27 (Apr-Jun 2026; calls Jul-Sep 2026): added 16 Dec 2026 for late hand-uploaded audio (ADANIENT).
    # Q1 FY27 or Q2 CY26 must outnumber short Q4 FY26 forms and Q2 FY27.
    "Q1FY27": dict(window=("2026-07", "2026-09"),
                   this=(Q1_RE, re.compile(CY_Q2_25_RE.pattern.replace("25", "26"), re.I)),
                   prev=re.compile(f"(?:{Q4FY26_SHORT_RE.pattern})|(?:{Q2_RE.pattern})", re.I),
                   weak_this=WEAK_THIS_Q1, weak_prev=WEAK_PREV_Q1,
                   waves=("Wave 1", "Wave 2", "Not read"), results_col="Jun 2026",
                   label="Q1 FY27", baseline=False, annual_call=False, exclude=(AGM_RE, CALL_RE),
                   title_chars=4000,
                   audio_this=(re.compile(r"\bQ1,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?27\b", re.I),
                               re.compile(r"(quarter|three months) ended (on )?(30(th)? )?june,? 2026", re.I)),
                   audio_prev=re.compile(r"\bQ4,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?26\b|"
                                         r"(quarter|year) ended (on )?(31(st)? )?march,? 2026", re.I),
                   prompt="Q1 FY27, FY27 guidance, Q4 FY26, FY26"),
    # Q3 FY27 (Oct-Dec 2026; calls Jan-Mar 2027). Every company on the list is read (Gaurav, 27 Dec 2026:
    # "read all calls, not the priority one"), so "Numbers only" is in the waves too.
    # Baseline: the company's Q2 FY27 record on top of each file.
    "Q3FY27": dict(window=("2027-01", "2027-03"), this=(Q3FY27_RE, CY_Q4_26_RE),
                   prev=re.compile(f"(?:{Q2_RE.pattern})|(?:{Q1_RE.pattern})|(?:{Q4FY27_SHORT_RE.pattern})", re.I),
                   weak_this=WEAK_THIS_Q3, weak_prev=WEAK_PREV_Q3_27,
                   waves=("Wave 1", "Wave 2", "Not read", "Numbers only"), results_col="Dec 2026",
                   label="Q3 FY27", baseline=True, base_q="Q2FY27", base_label="Q2 FY27",
                   annual_call=False, exclude=(AGM_RE, CALL_RE), title_chars=4000,
                   audio_this=(re.compile(r"\bQ3,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?27\b|"
                                          r"\b(nine months|9 months|9M) (of )?(the )?(FY|fiscal( year)?|financial year) ?'?(20)?27\b", re.I),
                               re.compile(r"(quarter|three months|nine months) ended (on )?(31(st)? )?december,? 2026", re.I)),
                   audio_prev=re.compile(r"\bQ2,? ?(of )?(the )?" + FYS + r" ?[-']?(20)?27\b|"
                                         r"(quarter|half[- ]?year|six months) ended (on )?(30(th)? )?sep(tember|t)?\.?,? 2026", re.I),
                   prompt="Q3 FY27, 9M FY27, Q2 FY27, FY28"),
}

AUDIO_EXT = re.compile(r"\.(mp3|mp4|m4a|wav|aac|ogg|webm|wma|m3u8)(\?|$)", re.I)


def is_audio(url):
    """A link to a recording rather than a PDF (by file type or a known video host)."""
    return bool(AUDIO_EXT.search(url or "")) or any(h in (url or "") for h in ("youtube.com", "youtu.be"))


def score(text, config):
    """(strength, score): 2 = names the quarter (FY27 or calendar-year wording) more than Q1 FY27;
    1 = never names it but bare Q2/H1 words outnumber bare Q1 words (weak: flagged); 0 = reject."""
    if config.get("title_chars"):          # curly quotes -> straight, so FY’26 reads as FY'26
        text = re.sub("[\u2018\u2019\u02bc`\u00b4]", "'", text)
    head = text[:20000]
    if config.get("exclude"):              # e.g. an AGM transcript, not a results call
        bad, ok = config["exclude"]
        if bad.search(text[:1500]) and not ok.search(text[:1500]):
            return (0, 0)
    hits = sum(len(r.findall(head)) for r in config["this"])
    if config.get("title_chars"):          # the title page decides when it is clear
        top = text[:config["title_chars"]]
        if any(r.search(top) for r in config["this"]) and not config["prev"].search(top):
            return (2, max(hits - len(config["prev"].findall(head)), 1))
    if hits:
        sc = hits - len(config["prev"].findall(head))
        return (2, sc) if sc > 0 else (0, sc)
    a, b = len(config["weak_this"].findall(text)), len(config["weak_prev"].findall(text))
    return (1, a - b) if a >= 3 and a > b else (0, a - b)
