 brief(d,i){setTimeout(()=>BRF?brDraw():fetch('brief.json',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(j=>{BRF=j;brDraw()}).catch(()=>brDraw()));
  return head(i,'Daily Brief','What changed overnight and what we read, from the night\'s scan. India and US follow the switch at the top.')+'<div id="brf"><p class="s">Loading the brief…</p></div>'},
