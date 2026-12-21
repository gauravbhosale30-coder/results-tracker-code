let BRF=null;
function brDraw(){const el=$('brf');if(!el)return;if(!BRF){el.innerHTML='<p class="s">No brief has been built yet.</p>';return}
 const b=BRF,t=b[MK]||b.in,pc=v=>v==null||isNaN(v)?'':`<b class="${cls(v)}">${v>0?'+':''}${(+v).toFixed(2)}%</b>`,
 lk=(u,x)=>url(u)?` <a href="${url(u)}" target="_blank" rel="noopener">${esc(x)} ↗</a>`:'',
 mt=L=>L.length?`<table class="cot stack"><thead><tr><th>Market</th><th>Close</th><th>Day</th><th>5 days</th><th>As of</th></tr></thead><tbody>${L.map(r=>`<tr><td>${esc(r.name)}</td><td>${esc(r.close)}</td><td>${pc(+r['1d%'])}</td><td>${pc(+r['5d%'])}</td><td>${esc(r.date)}</td></tr>`).join('')}</tbody></table>`:'',
 txt=s=>esc(String(s||'').replace(/\*\*/g,'').replace(/^\s*[*-]\s*/gm,'• ')).replace(/\n+/g,'<br>'),
 reads=L=>L.map(r=>`<li><b>${esc(r.src)}</b>${lk(r.u,r.t)}${r.note?` <span class="s">(${esc(r.note)})</span>`:''}<br>${txt(r.s)}</li>`).join(''),
 names=t.names.map(n=>{const it=[...n.filings.map(f=>`<li><b>Filing ${esc(f.d)}:</b> ${esc(f.s)}${lk(f.u,'NSE')}</li>`),...n.news.map(s=>`<li><b>News:</b> ${esc(s.h)}.${s.src.map(x=>lk(x.u,x.t)).join('')}</li>`)].join('');
  return `<div class="box"><h4>${esc(n.n)}${n.held?' · held':''}</h4><p style="margin:0">${n.close!=null?`${esc(n.close)} ${pc(n.d1)} <span class="s">${esc(n.date)}</span>`:'<span class="s">No price in tonight\'s data</span>'}</p>${it?`<ul class="news">${it}</ul>`:'<p class="s" style="margin:4px 0 0">Nothing new in filings or news.</p>'}</div>`}).join(''),
 mv=t.movers.map(m=>`<tr><td>${esc(m.name)}</td><td>${pc(+m['chg%'])}</td></tr>`).join(''),
 nw=t.news.map(s=>`<li><b>${esc(s.h)}</b> ${esc(s.s)}${s.src.map(x=>lk(x.u,x.t)).join('')}</li>`).join('');
 el.innerHTML=`<p class="s">Built from the scan of ${esc(b.date)}. Every figure links back to its source; news without an article link is left out (${b.dropped_news} items tonight).</p>`
 +blk('What changed','',`<ul class="news">${t.changed.map(c=>`<li>${esc(c)}</li>`).join('')}</ul>`)
 +blk(MK==='in'?'Your Indian names':'Your US names','',`<div class="two">${names}</div>`)
 +blk('Markets','',mt(t.markets)+'<h4>Global macro</h4>'+mt(b.macro.markets))
 +(mv?blk(MK==='in'?'Nifty 500 movers':'US movers (market cap over $0.3bn)','',`<table class="cot"><tbody>${mv}</tbody></table>`):'')
 +blk('From your podcasts, videos and newsletters','',(t.reads.length+b.macro.reads.length)?`<ul class="news">${reads(t.reads)}${reads(b.macro.reads)}</ul>`:'<p class="s">Nothing new was read overnight.</p>')
 +(nw?blk('News with a source link','',`<ul class="news">${nw}</ul>`):'');
 labelStack()}
