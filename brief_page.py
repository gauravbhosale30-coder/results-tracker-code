import json,html,sys
b=json.load(open(sys.argv[1]));e=lambda s:html.escape(str(s or ''))
pick=['S&P 500','Nasdaq','Nifty 50','Sensex','Nifty Midcap 50','India VIX','US 10Y yield','USD/INR','Brent','Gold','Bitcoin','Nifty IT']
def pct(v):
    try: v=float(v)
    except: return ''
    return f'<span class="{"up" if v>0 else "dn" if v<0 else ""}">{"+" if v>0 else ""}{v:.2f}%</span>'
mk=''.join(f'<tr><td>{e(m["name"])}</td><td>{e(m["close"])}</td><td>{pct(m["1d%"])}</td><td>{pct(m["5d%"])}</td></tr>' for m in b['markets'] if m['name'] in pick)
def src(s): return ' '.join(f'<a href="{e(x["u"])}" target="_blank" rel="noopener">{e(x["t"])}</a>' for x in s['src'] if x['u'].startswith('https://'))
names=''
for n in b['names']:
    mv=n['move'];m=f'{pct(mv["d1"])} on the day, {pct(mv["d5"])} over 5 days' if mv else '<span class="mut">no price in the digest</span>'
    items=''.join(f'<li><b>Filing, {e(f["d"])}:</b> {e(f["s"])} <a href="{e(f["u"])}" target="_blank" rel="noopener">NSE filing</a></li>' for f in n['filings'])
    items+=''.join(f'<li><b>News:</b> {e(s["h"])}. {src(s)}{"" if s["checked"] else " <span class=mut>(source link is a home page, not checked)</span>"}</li>' for s in n['news'])
    names+=f'<div class="nm"><h4>{e(n["n"])} {"<small>held</small>" if n["held"] else ""}</h4><p>{m}</p>{"<ul>"+items+"</ul>" if items else "<p class=mut>Nothing new in filings or news.</p>"}</div>'
st=''.join(f'<li><b>{e(s["h"])}</b> {e(s["s"])} {src(s)}{"" if s["checked"] else " <span class=mut>(home-page link only, not checked)</span>"}</li>' for s in b['stories'])
oth=''.join(f'<li><b>{e(s["h"])}</b> {e(s["s"])} {src(s)}</li>' for s in b['other']) or '<li class="mut">No new podcast episodes, videos or posts were picked up in this run.</li>'
nchk=sum(s['checked'] for s in b['stories'])
print(f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Daily Brief preview</title>
<meta name="claude:search" content="A one-page morning brief of the previous day's markets, news on each held and watched stock, and items from followed podcasts and newsletters, each with its source link. Navy and gold styling like an engraved certificate.">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@600;700&family=Inter:wght@400;600&display=swap">
<style>:root{{color-scheme:light dark;--bg:light-dark(#f7f4ec,#0e1a2e);--ink:light-dark(#152238,#ece6d6);--gold:light-dark(#8a6a1f,#d4b46a);--line:light-dark(#d9d1bd,#2a3a55);--mut:light-dark(#6b6b6b,#9aa3b2)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,sans-serif}}main{{max-width:980px;margin:auto;padding:24px 16px 60px}}
h1{{font:700 44px/1.05 "Cormorant Garamond",serif;margin:0 0 6px}}h2{{font:700 26px "Cormorant Garamond",serif;color:var(--gold);border-top:2px solid var(--gold);padding-top:14px;margin:34px 0 10px}}
h4{{margin:0;font-size:16px}}small{{color:var(--gold);font-weight:600;margin-left:6px}}.mut{{color:var(--mut)}}.up{{color:#2e8b57}}.dn{{color:#c0392b}}
table{{border-collapse:collapse;width:100%}}td{{padding:6px 8px;border-top:1px solid var(--line)}}td:not(:first-child){{text-align:right}}
.nms{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px}}.nm{{border:1px solid var(--line);padding:12px}}.nm p{{margin:4px 0}}
ul{{padding-left:18px;margin:6px 0}}li{{margin:6px 0}}a{{color:var(--gold)}}</style></head><body><main>
<h1>Daily Brief, {e(b["date"])}</h1><p class="mut">Preview built from the nightly digest. Not on the research site yet.</p>
<h2>Your holdings and watchlist</h2><div class="nms">{names}</div>
<h2>Markets</h2><table><tr><td><b>Market</b></td><td><b>Close</b></td><td><b>Day</b></td><td><b>5 days</b></td></tr>{mk}</table>
<h2>Top stories</h2><p class="mut">{nchk} of {len(b["stories"])} stories link to the article itself; the rest link only to a site's home page.</p><ul>{st}</ul>
<h2>From your podcasts, videos and newsletters</h2><ul>{oth}</ul></main></body></html>''')
