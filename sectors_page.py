"""Preview page for the sector tracker: python sectors_page.py data/sectors/latest.json > sectors.html"""
import html, json, sys

d = json.load(open(sys.argv[1]))
e = lambda s: html.escape(str(s if s is not None else ""))
TONE = {"Cheap": "up", "Dear": "dn", "Trending up": "up", "Bottoming": "up", "Trending down": "dn", "Topping": "dn"}


def tag(label):
    return f'<span class="tag {TONE.get(label, "mut")}">{e(label)}</span>'


def val_cell(v):
    if not v or v.get("median_now") is None:
        return '<span class="mut">no data</span>'
    s = f'{e(v["basis_label"])} {v["median_now"]}x'
    if v.get("pct_3y") is not None:
        s += (f'<br><small>{v["pct_3y"]}th pct of 3 yrs; {v["below_own_3y"]}/{v["n_own_3y"]} below own 3-yr median; '
              f'{v["below_sector_3y"]}/{v["n_valued"]} below sector 3-yr median</small>')
    return f'{tag(v["label"])}<br>{s}'


def trend_cell(t):
    if t.get("breadth_50") is None:
        return tag(t.get("label", "")) + f'<br><small>{t.get("days", 0)} days of prices</small>'
    return (f'{tag(t["label"])}<br><small>{t["breadth_50"]}% above 50-day ({t["breadth_50_change"]:+d}), '
            f'RS 1m {t.get("rs_1m")}%</small>')


def cc_cell(c):
    if not c or c.get("demand") is None:
        return '<span class="mut">no calls read</span>'
    arrow = lambda a, b: "mut" if a is None or b is None else "up" if a > b else "dn" if a < b else "mut"
    return (f'<span class="{arrow(c["demand"], c["demand_prev"])}">D {c["demand_prev"]}→{c["demand"]}</span> '
            f'<span class="{arrow(c["margin"], c["margin_prev"])}">M {c["margin_prev"]}→{c["margin"]}</span>'
            f'<br><small>{c["n"]} calls, {e(c["quarter"])}'
            + (f'; 10-yr valuation pct {c["pct10_median"]} ({c["pct10_n"]} cos)' if c.get("pct10_median") is not None else "")
            + '</small>')


rows = ""
for c in d["india"]:
    subs = "".join(
        f'<tr class="sub"><td>{e(s["sub"])} <small>({s["n"]})</small></td><td>{val_cell(s["valuation"])}</td>'
        f'<td>{trend_cell(s["trend"])}</td><td>{cc_cell(s["concall"])}</td>'
        f'<td><small><b>Trough signs:</b> {e(s["trough_signs"])}<br><b>Peak signs:</b> {e(s["peak_signs"])}</small></td></tr>'
        for s in c["subs"])
    rows += (f'<tbody><tr class="ch"><td><b>{e(c["chain"])}</b> <small>({c["n"]} cos)</small></td>'
             f'<td>{val_cell(c["valuation"])}</td><td>{trend_cell(c["trend"])}</td><td>{cc_cell(c["concall"])}</td>'
             f'<td><small>{e(c["read"])}</small></td></tr>{subs}</tbody>')

us = d.get("us", {})
usrows = "".join(
    f'<tr><td><b>{e(s["sector"])}</b> <small>{e(s["ticker"])}</small></td><td>{tag(s["label"])}</td>'
    f'<td>{s["r_1m"]}% / {s["r_3m"]}%</td><td>{s["rs_1m"]}% / {s["rs_3m"]}%</td>'
    f'<td>{"yes" if s["above_200"] else "no"}</td></tr>' for s in us.get("sectors", []))
us_html = (f'<p class="mut">ETF closes to {e(us.get("asof"))}. Relative strength (RS) is against SPY. '
           f'Valuation for US sectors is not in this version.</p><table><tr><th>Sector</th><th>Trend</th>'
           f'<th>Return 1m / 3m</th><th>RS 1m / 3m</th><th>Above 200-day</th></tr>{usrows}</table>'
           if usrows else f'<p class="mut">{e(us.get("note", "No US data in this run."))}</p>')

print(f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sector Rotation preview</title>
<meta name="claude:search" content="Sector rotation tracker for Indian value chains and US sector ETFs: cheap or dear against 3-year history, price trend and breadth, concall demand and margin scores.">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@600;700&family=Inter:wght@400;600&display=swap">
<style>:root{{color-scheme:light dark;--bg:light-dark(#f7f4ec,#0e1a2e);--ink:light-dark(#152238,#ece6d6);--gold:light-dark(#8a6a1f,#d4b46a);--line:light-dark(#d9d1bd,#2a3a55);--mut:light-dark(#6b6b6b,#9aa3b2)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Inter,sans-serif}}main{{max-width:1200px;margin:auto;padding:24px 16px 60px}}
h1{{font:700 40px/1.05 "Cormorant Garamond",serif;margin:0 0 6px}}h2{{font:700 26px "Cormorant Garamond",serif;color:var(--gold);border-top:2px solid var(--gold);padding-top:14px;margin:30px 0 10px}}
.mut{{color:var(--mut)}}.up{{color:#2e8b57}}.dn{{color:#c0392b}}small{{color:var(--mut)}}
.tag{{font-weight:600}}.wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%}}th{{text-align:left;color:var(--gold);font-weight:600;padding:6px 8px}}
td{{padding:7px 8px;border-top:1px solid var(--line);vertical-align:top}}tr.sub td{{font-size:13px;padding-left:22px;background:light-dark(#f1ede2,#12213a)}}
tr.sub{{display:none}}tbody.open tr.sub{{display:table-row}}tr.ch{{cursor:pointer}}tr.ch:hover td{{background:light-dark(#efe9da,#15263f)}}
</style></head><body><main>
<h1>Sector Rotation, {e(d["asof"])}</h1>
<p class="mut">Preview, not on the research site yet. {d["companies"]} companies in 15 value chains; {d["daily_days"]} trading days of prices;
{d["valuation_months"]} month-ends of valuation history; concall scores to {e(d["concall_quarter"])}. Tap a chain to see its sub-industries.</p>
<p><b>Cheap or dear</b> and <b>trend</b> are separate reads: a low multiple says cheap, not turning. A sector that is cheap and bottoming is the one to look at.</p>
<h2>India</h2><div class="wrap"><table><tr><th>Value chain</th><th>Cheap or dear</th><th>Trend</th><th>Concall demand / margin</th><th>Why</th></tr>{rows}</table></div>
<h2>US</h2><div class="wrap">{us_html}</div>
<h2>How it is worked out</h2><p class="mut">{e(d["method"])}</p>
<script>document.querySelectorAll("tr.ch").forEach(r=>r.onclick=()=>r.parentElement.classList.toggle("open"))</script>
</main></body></html>''')
