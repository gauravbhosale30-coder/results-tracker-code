let BRF=null,BRS=localStorage.getItem('brs')||'read';
function brGet(f){BRF?f():fetch('brief.json',{cache:'no-store'}).then(r=>r.json()).then(j=>{BRF=j;f()}).catch(()=>{})}
const brPc=v=>v==null||v===''||isNaN(v)?'':`<b class="${cls(+v)}">${+v>0?'+':''}${(+v).toFixed(2)}%</b>`;
function brMk(L){return L.length?`<table class="cot stack"><thead><tr><th>Market</th><th>Close</th><th>Day</th><th>5 days</th><th>As of</th></tr></thead><tbody>${L.map(r=>`<tr><td>${esc(r.name)}</td><td>${esc(r.close)}</td><td>${brPc(r['1d%'])}</td><td>${brPc(r['5d%'])}</td><td>${esc(r.date)}</td></tr>`).join('')}</tbody></table>`:''}
function brMarkets(b){return `<h4>India</h4>${brMk(b.in.markets)}<h4>US</h4>${brMk(b.us.markets)}<h4>Rates, currency, commodities, crypto</h4>${brMk(b.macro.markets)}`}
function brHome(){const el=$('hmk');if(!el||!BRF)return;el.innerHTML=`<p class="s">From the scan of ${esc(BRF.date)}; each row shows the day its close is from. More in <a href="#brief">Daily Brief</a>.</p>`+brMarkets(BRF);labelStack()}
function brDraw(){const el=$('brf');if(!el)return;if(!BRF){el.innerHTML='<p class="s">No brief has been built yet.</p>';return}
 const b=BRF,t=b[MK]||b.in,
 lk=(u,x)=>url(u)?` <a href="${url(u)}" target="_blank" rel="noopener">${esc(x)} ↗</a>`:'',
 name=s=>esc(String(s).replace(/^www\./,'').replace(/\.(substack\.com|com|net)$/,'')),
 reads=[...t.reads,...b.macro.reads],src={};reads.forEach(r=>src[r.src]=r);
 const sx=s=>src[s]?`<a href="${url(src[s].u)}" target="_blank" rel="noopener">${name(s)}</a>`:name(s);
 const secs=[['read','Overnight reading',reads.length],['chg','What changed',t.changed.length],['wl','Watchlist moves',t.names.length],['mk','Markets',1]];
 if(t.news.length)secs.push(['news','News',t.news.length]);
 if(!secs.some(x=>x[0]===BRS))BRS='read';
 const card=c=>`<div class="brc"><span>${esc(c.k)}</span><b class="${cls(c.tone||0)}">${esc(c.v)}</b><small>${esc(c.d)}</small>${c.why?`<p>${esc(c.why)}</p>`:''}</div>`;
 const body={
  read:()=>reads.length?(b.dots&&b.dots.length?`<h3 class="brh">Connecting the dots</h3>${b.dots.map(d=>`<div class="brd"><b>${esc(d.h)}</b><ul>${d.by.map(x=>`<li><span class="brs">${sx(x.src)}</span> ${esc(x.s)}</li>`).join('')}</ul></div>`).join('')}`:'')
   +(t.themes.length?`<h3 class="brh">Themes across sources</h3><div class="brt">${t.themes.map(h=>`<div class="brd"><b>${esc(h.t)} <span class="s">· ${h.by.length} source${h.by.length>1?'s':''}</span></b><ul>${h.by.map(x=>`<li><span class="brs">${sx(x.src)}</span> ${esc(x.s)}</li>`).join('')}</ul></div>`).join('')}</div>`:'')
   +`<h3 class="brh">Each source</h3>${reads.map(r=>`<div class="brd"><b>${esc(r.t)}</b> <span class="s">· ${sx(r.src)}${lk(r.u,'read')}</span>${r.p.claims.length?`<ul>${r.p.claims.map(c=>`<li>${esc(c)}</li>`).join('')}</ul>`:`<p>${esc(r.s)}</p>`}${r.p.check?`<p class="s"><b>Worth checking:</b> ${esc(r.p.check)}</p>`:''}</div>`).join('')}`
   :'<p class="s">Nothing new was read overnight.</p>',
  chg:()=>`<div class="brg">${t.changed.map(card).join('')}</div>`,
  wl:()=>t.names.length?`<div class="brg">${t.names.map(n=>`<div class="brc"><span>${esc(n.n)}${n.held?' · held':''}</span><b class="${cls(n.d1||0)}">${n.d1!=null?(n.d1>0?'+':'')+n.d1.toFixed(2)+'%':'–'}</b><small>${n.close!=null?esc(n.close)+' on '+esc(n.date):'No price tonight'}</small>${[...n.filings.map(f=>`<p><b>Filing:</b> ${esc(f.s)}${lk(f.u,'NSE')}</p>`),...n.news.map(s=>`<p><b>News:</b> ${esc(s.h)}${s.src.map(x=>lk(x.u,x.t)).join('')}</p>`),...n.reads.map(x=>`<p><b>Mentioned in:</b> ${esc(x)}</p>`)].join('')}</div>`).join('')}</div>`:'<p class="s">No watchlist name had a filing, news or a 3% move.</p>',
  mk:()=>brMarkets(b)+(t.movers.length?`<h4>${MK==='in'?'Nifty 500 movers':'US movers (market cap over $0.3bn)'}</h4><table class="cot"><tbody>${t.movers.map(m=>`<tr><td>${esc(m.name)}</td><td>${brPc(m['chg%'])}</td></tr>`).join('')}</tbody></table>`:''),
  news:()=>`<ul class="news">${t.news.map(s=>`<li><b>${esc(s.h)}</b> ${esc(s.s)}${s.src.map(x=>lk(x.u,x.t)).join('')}</li>`).join('')}</ul>`};
 el.innerHTML=`<style>.brb{display:flex;gap:8px;overflow-x:auto;padding:4px 0 14px;-webkit-overflow-scrolling:touch}.brb button{flex:0 0 auto;font:inherit;font-size:14px;padding:9px 14px;border:1px solid var(--line);background:var(--card);color:var(--ink);border-radius:20px;cursor:pointer}.brb button[aria-pressed=true]{background:var(--ink);color:var(--paper);border-color:var(--ink)}.brb i{font-style:normal;opacity:.6;margin-left:4px}
.brg{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}.brc{border:1px solid var(--line);background:var(--card);padding:12px;border-radius:10px;display:flex;flex-direction:column;gap:2px}.brc span{font-size:13px;color:var(--mut)}.brc b{font-size:22px}.brc small{color:var(--mut);font-size:12px}.brc p{margin:6px 0 0;font-size:13px}
.brh{margin:18px 0 8px;font-size:17px}.brd{border-left:3px solid var(--gold);background:var(--card);padding:10px 14px;margin:0 0 10px;border-radius:0 8px 8px 0}.brd ul{margin:6px 0 0;padding-left:18px}.brd li{margin:4px 0;line-height:1.45}.brs{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.03em;color:var(--mut);margin-right:4px}.brd .brs a{color:inherit}</style>
<p class="s">Scan of ${esc(b.date)}. Reading is summarised from each source and links back to it.</p><div class="brb" role="group" aria-label="Brief sections">${secs.map(([k,l,n])=>`<button data-brs="${k}" aria-pressed="${k===BRS}">${l}${k!=='mk'?`<i>${n}</i>`:''}</button>`).join('')}</div><div id="brbody">${body[BRS]()}</div>`;
 el.querySelectorAll('[data-brs]').forEach(x=>x.onclick=()=>{BRS=x.dataset.brs;localStorage.setItem('brs',BRS);brDraw();el.scrollIntoView({block:'start'})});
 labelStack()}
