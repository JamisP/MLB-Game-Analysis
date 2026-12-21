{
const COL={ARI:'#A71930',ATL:'#13274F',BAL:'#DF4601',BOS:'#BD3039',CHC:'#0E3386',CWS:'#27251F',CIN:'#C6011F',CLE:'#00385D',COL:'#33006F',DET:'#0C2340',HOU:'#EB6E1F',KC:'#004687',LAA:'#BA0021',LAD:'#005A9C',MIA:'#00A3E0',MIL:'#12284B',MIN:'#002B5C',NYM:'#002D72',NYY:'#0C2340',ATH:'#003831',PHI:'#E81828',PIT:'#27251F',SD:'#2F241D',SF:'#FD5A1E',SEA:'#0C2C56',STL:'#C41E3A',TB:'#092C5C',TEX:'#003278',TOR:'#134A8E',WSH:'#AB0003'};
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct=(x,d=0)=>x==null?'—':(x*100).toFixed(d)+'%';
const n=(x,d=3)=>x==null?'—':(+x).toFixed(d);
const sgn=(x,d=1)=>x==null?'—':(x>0?'+':'')+(+x).toFixed(d);
const barCol=t=>{const c=COL[t]||'#6d8299';const v=parseInt(c.slice(1),16),l=(v>>16)*.3+((v>>8)&255)*.59+(v&255)*.11;return l<70?'#8fb4d6':c};
const badge=(t,c='')=>`<span class="badge ${c}" style="background:${COL[t]||'#334'}">${esc(t)}</span>`;
const fmtDate=d=>new Date(d+'T12:00:00').toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric'});
const logit=p=>Math.log(p/(1-p)), inv=x=>1/(1+Math.exp(-x));
const ord=k=>k+(['th','st','nd','rd'][(k%100-20)%10]||['th','st','nd','rd'][k%100]||'th');
const NAME={'Starting pitchers':'Starting pitchers','Pitching blend':'Pitching for this game','Lineups today':'Lineups today','Bullpen':'Bullpen','Team record & Elo':'Season record','Team offense/pitching':'Team hitting and pitching','Defense & running':'Defense and baserunning','Schedule & travel':'Schedule and travel','Home field':'Home field'};
const nm=k=>NAME[k]||k;
const size=v=>{v=Math.abs(v);return v>=.2?'Big edge':v>=.08?'Clear edge':v>=.03?'Small edge':'Slight edge'};
let D,G=[],HIST=[],dates=[],day,sortBy='time',cur=null,gameTab='why',howTab='score',T={},FORM={},K=0.239,REPL=4.75;
const byDate={};
Promise.all([fetch('data.json').then(r=>r.json()),fetch('games2026.json').then(r=>r.json())]).then(([d,g])=>{D=d;G=g;init()}).catch(e=>{$('chips').innerHTML=`<span class="chip alert">Could not load data: ${esc(e.message)}</span>`});
fetch('history.json').then(r=>r.json()).then(h=>{HIST=h;if(D)renderHistory()}).catch(()=>{});

function init(){
  T=Object.fromEntries(D.teams.map(t=>[t.team,t]));
  G.forEach(g=>(byDate[g.date]??=[]).push(g)); dates=Object.keys(byDate).sort();
  // Starting-pitcher scale: the model's pitcher push per point of ERA-style rating
  const xs=G.map(g=>[g.why['Starting pitchers']+g.why['Pitching blend'],g.sp_a.era-g.sp_h.era]).filter(x=>Math.abs(x[1])>.3);
  if(xs.length){let a=0,b=0;xs.forEach(([y,x])=>{a+=x*y;b+=x*x});K=a/b}
  const eras=G.flatMap(g=>[g.sp_h.era,g.sp_a.era]).sort((a,b)=>a-b);REPL=eras[Math.floor(eras.length*.9)];
  $('chips').innerHTML=[`Built ${esc(D.stamp.replace(' UTC',' UTC'))}`,`2026 season complete (ended ${fmtDate(D.season_end)})`,['No MLB betting lines loaded yet',1],['Live locked forecasts start on 2027 Opening Day',1]].map(c=>Array.isArray(c)?`<span class="chip alert">${esc(c[0])}</span>`:`<span class="chip">${esc(c)}</span>`).join('');
  day=dates[dates.length-1];
  $('dateSel').min=dates[0];$('dateSel').max=dates[dates.length-1];
  $('dateSel').addEventListener('change',e=>{const v=e.target.value;day=dates.find(d=>d>=v)||dates[dates.length-1];renderToday()});
  $('prevDay').addEventListener('click',()=>{const i=dates.indexOf(day);if(i>0){day=dates[i-1];renderToday()}});
  $('nextDay').addEventListener('click',()=>{const i=dates.indexOf(day);if(i<dates.length-1){day=dates[i+1];renderToday()}});
  $('sortSel').addEventListener('change',e=>{sortBy=e.target.value;renderCards()});
  document.querySelectorAll('.nav button').forEach(b=>b.addEventListener('click',()=>go(b.dataset.tab)));
  document.querySelectorAll('[data-go]').forEach(b=>b.addEventListener('click',()=>{const[v,s]=b.dataset.go.split(':');howTab=s;go(v)}));
  document.querySelectorAll('[data-how]').forEach(b=>b.addEventListener('click',()=>{howTab=b.dataset.how;renderHowTab();history.replaceState(null,'','#how-'+howTab)}));
  $('backBtn').addEventListener('click',()=>go('today'));
  addEventListener('hashchange',route);
  $('platoon').textContent=n(D.platoon,3);
  renderScoreTables(); renderToday(); renderTeams(); renderPlayers(); renderHistory(); renderPerf(); renderLessons(); renderData();
  $('teamSort').addEventListener('change',renderTeams);$('pQ').addEventListener('input',renderPlayers);$('hQ').addEventListener('input',renderPlayers);
  $('histQ').addEventListener('input',renderHistory);$('histSeason').addEventListener('change',renderHistory);$('copyLab').addEventListener('click',copyLab);
  route();
  addEventListener('claude:export',e=>e.detail.setRows('#cards',(byDate[day]||[]).map(g=>{const f=fav(g);return {Date:g.date,Game:`${g.away} at ${g.home}`,'Away SP':g.sp_a.name,'Home SP':g.sp_h.name,Favorite:f.t,'Win chance':pct(f.p,1),'Proj score':`${g.away} ${g.mu_a} – ${g.home} ${g.mu_h}`,Final:`${g.away} ${g.ar} – ${g.home} ${g.hr}`,'Top reasons':top(g,3).map(([k,v])=>`${nm(k)} (${v>=0?g.home:g.away})`).join('; ')}})));
}

// ---------- routing ----------
const OLD={slate:'today',lab:'how-lab',history:'how-history',performance:'how-perf',lessons:'how-lessons',data:'how-data'};
const gid=g=>'game-'+g.id.toLowerCase();
function route(){
  let h=location.hash.slice(1)||'today'; h=OLD[h]||h;
  if(h.startsWith('game-')){const g=G.find(x=>gid(x)===h);if(g){cur=g.id;day=g.date;show('game');renderGame();return}h='today'}
  if(h.startsWith('how-')){howTab=h.slice(4);h='how'}
  show($(h)?h:'today');
}
function go(v){if(v==='how'){show('how');history.replaceState(null,'','#how-'+howTab)}else{show(v);history.replaceState(null,'','#'+v)}scrollTo({top:0})}
function show(v){
  ['today','game','teams','pitchers','hitters','how'].forEach(s=>$(s).hidden=s!==v);
  document.querySelectorAll('.nav button').forEach(b=>b.classList.toggle('active',b.dataset.tab===v||(v==='game'&&b.dataset.tab==='today')));
  if(v==='how')renderHowTab();
}
function renderHowTab(){
  if(!document.querySelector(`[data-hp="${howTab}"]`))howTab='score';
  document.querySelectorAll('[data-hp]').forEach(p=>p.hidden=p.dataset.hp!==howTab);
  document.querySelectorAll('[data-how]').forEach(b=>{b.classList.toggle('active',b.dataset.how===howTab);b.setAttribute('aria-pressed',b.dataset.how===howTab)});
}

// ---------- helpers ----------
const fav=g=>g.E>=.5?{t:g.home,p:g.E,o:g.away,home:1}:{t:g.away,p:1-g.E,o:g.home,home:0};
const won=(g,p)=>(p>=.5)===(g.hr>g.ar);
const label=p=>p>=.62?{t:'Strong favorite',c:'strong'}:p>=.54?{t:'Lean',c:'lean'}:{t:'Toss-up',c:''};
const top=(g,k)=>Object.entries(g.why).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1])).slice(0,k);
const rec=t=>T[t]?`${T[t].w}-${T[t].l}`:'';
function scenario(g,side){
  const sp=side==='h'?g.sp_h:g.sp_a, team=side==='h'?g.home:g.away;
  if(sp.era>=REPL)return {team,sp,now:side==='h'?g.E:1-g.E,ifOut:side==='h'?g.E:1-g.E,swing:0};
  const d=(REPL-sp.era)*K*(side==='h'?-1:1), pn=inv(logit(g.E)+d);
  return {team,sp,now:side==='h'?g.E:1-g.E,ifOut:side==='h'?pn:1-pn,swing:(side==='h'?g.E-pn:pn-g.E)};
}

// ---------- Today ----------
function renderToday(){
  const gs=byDate[day]||[];
  $('dateSel').value=day; $('slateTitle').textContent=fmtDate(day)+', 2026 · '+gs.length+' games'; $('labDate').textContent=fmtDate(day)+', 2026';
  renderGlance(gs); renderScoreCard(); renderCards(); renderStarters(gs); renderFactors(); renderLab();
}
function renderGlance(gs){
  if(!gs.length){$('glance').innerHTML='<li>No games on this date.</li>';return}
  const fs=gs.map(g=>[g,fav(g)]).sort((a,b)=>b[1].p-a[1].p), out=[];
  out.push(`The 2026 season is over, so this is a look back. Use the arrows to browse any day; live forecasts return on 2027 Opening Day.`);
  const right=gs.filter(g=>won(g,g.E)).length; out.push(`On this date our model picked <b>${right} of ${gs.length}</b> winners.`);
  const [g1,f1]=fs[0]; out.push(`Most confident pick: <b>${esc(f1.t)}</b> ${f1.home?'vs':'at'} ${esc(f1.o)}, ${pct(f1.p)}. ${won(g1,g1.E)?'It won':'It lost'} ${Math.max(g1.ar,g1.hr)}–${Math.min(g1.ar,g1.hr)}.`);
  const sc=gs.flatMap(g=>['a','h'].map(s=>scenario(g,s))).sort((a,b)=>b.swing-a.swing)[0];
  if(sc&&sc.swing>.01)out.push(`Most pitcher-dependent: <b>${esc(sc.sp.name)}</b> (${esc(sc.team)}). A spot starter would drop ${esc(sc.team)} from ${pct(sc.now)} to ${pct(sc.ifOut)}.`);
  $('glance').innerHTML=out.map(x=>`<li>${x}</li>`).join('');
}
function renderScoreCard(){
  const E=D.records.find(r=>r.key==='E'), L=D.records.find(r=>r.key==='elo'), Hm=D.records.find(r=>r.key==='home'), H=D.eval.hold.find(r=>r.key==='E');
  const wp=r=>r.w/(r.w+r.l);
  const row=(l,a,b,c)=>`<span>${l}</span><b>${a}</b><b style="font-size:20px;opacity:.8">${b}</b><b style="font-size:20px;opacity:.6">${c}</b>`;
  $('scoreTitle').textContent='Scorecard against simple baselines';
  $('score').innerHTML=`<div class="score s3"><span class="h"></span><span class="h">Our model</span><span class="h">Elo only</span><span class="h">Home team</span>
  ${row('2026 season, picks right',`${E.s2026.w}–${E.s2026.l}`,`${L.s2026.w}–${L.s2026.l}`,`${Hm.s2026.w}–${Hm.s2026.l}`)}
  ${row('Win rate',pct(wp(E.s2026),1),pct(wp(L.s2026),1),pct(wp(Hm.s2026),1))}
  ${row('September',`${E.sept.w}–${E.sept.l}`,`${L.sept.w}–${L.sept.l}`,`${Hm.sept.w}–${Hm.sept.l}`)}
  ${row('<abbr title="Brier score: 0.25 is a coin flip, lower is better">Accuracy score</abbr> (lower is better)',n(E.s2026.brier),n(L.s2026.brier),n(Hm.s2026.brier))}</div>
  <div class="verdict">Across ${H.n.toLocaleString()} test games in 2025–26, our model was ${H.gap_elo_hi<0?'clearly':'slightly'} more accurate than Elo alone and ${H.gap_home_hi<0?'clearly':'slightly'} better than always picking the home team. Baseball is close to a coin flip: even good models pick about 56% of winners.</div>
  <p class="muted" style="margin:8px 0 0"><b style="color:var(--ink)">Not yet against the betting market:</b> no MLB odds history could be loaded, so there is no market comparison yet. The model was frozen before 2025, so every game here is an honest test; timestamped locks before first pitch start on 2027 Opening Day.</p>`;
}
function card(g){
  const f=fav(g), L=label(f.p), why=top(g,3), mx=Math.max(.15,...why.map(x=>Math.abs(x[1]))), ok=won(g,g.E);
  const tags=`<span class="lbl ${L.c}">${L.t}</span> <span class="lbl ${ok?'':'gap'}">${ok?'Pick right':'Pick wrong'} · ${g.ar}–${g.hr}</span>`;
  return `<button class="card${L.c?'':' quiet'}" data-g="${g.id}" aria-label="Open ${esc(g.away)} at ${esc(g.home)}">
  <div class="ctop"><span>${esc(g.time||'')} · ${esc(g.park)}</span><span>${tags}</span></div>
  <div class="teams"><span class="tm">${badge(g.away,'sm')}<span>${esc(g.away)} <small>${esc(g.sp_a.name.split(' ').slice(-1)[0])}</small></span></span><span class="muted">at</span><span class="tm r"><span>${esc(g.home)} <small>${esc(g.sp_h.name.split(' ').slice(-1)[0])}</small></span>${badge(g.home,'sm')}</span></div>
  <div class="teams"><span class="big" style="opacity:${g.E<.5?1:.55}">${pct(1-g.E)}</span><span class="muted">${n(g.mu_a,1)}–${n(g.mu_h,1)}</span><span class="big" style="text-align:right;opacity:${g.E>=.5?1:.55}">${pct(g.E)}</span></div>
  <div class="probbar"><span style="width:${(1-g.E)*100}%;background:${barCol(g.away)}"></span><span style="flex:1;background:${barCol(g.home)}"></span></div>
  <div class="muted" style="margin-top:2px">Why the model leans</div>
  <div class="mini">${why.map(([k,v])=>{const t=v>=0?g.home:g.away;return `<span>${esc(nm(k))}</span><span class="t"><i style="width:${Math.abs(v)/mx*100}%;background:${barCol(t)}"></i></span><span style="text-align:right">${esc(t)}</span>`}).join('')}</div>
  </button>`;
}
function renderCards(){
  let gs=byDate[day]||[];
  if(sortBy==='conf')gs=[...gs].sort((a,b)=>fav(b).p-fav(a).p);
  if(sortBy==='gap')gs=[...gs].sort((a,b)=>Math.max(...['a','h'].map(s=>scenario(b,s).swing))-Math.max(...['a','h'].map(s=>scenario(a,s).swing)));
  $('cards').innerHTML=gs.length?gs.map(card).join(''):'<p class="muted">No games on this date.</p>';
  $('cards').querySelectorAll('[data-g]').forEach(b=>b.addEventListener('click',()=>openGame(b.dataset.g)));
}
function openGame(id){cur=id;gameTab='why';const g=G.find(x=>x.id===id);history.replaceState(null,'','#'+gid(g));show('game');renderGame();scrollTo({top:0})}
const srow=(s,g)=>`<div class="srow">${badge(s.team,'sm')}<div><b>${esc(s.sp.name)}</b> <span class="muted">rating ${n(s.sp.era,2)}</span><div class="muted">${esc(g.away)} at ${esc(g.home)} · if scratched for a spot starter (${n(REPL,2)})</div></div><div style="text-align:right"><span class="delta">${pct(s.now)} → ${pct(s.ifOut)}</span><div class="muted">${esc(s.team)} win chance</div></div></div>`;
function renderStarters(gs){
  const all=gs.flatMap(g=>['a','h'].map(s=>[scenario(g,s),g])).sort((a,b)=>b[0].swing-a[0].swing).slice(0,5);
  $('starters').innerHTML=`<p class="muted" style="margin:0">Games that lean hardest on the starting pitcher</p>${all.map(([s,g])=>srow(s,g)).join('')}`;
}
function renderFactors(){
  const F=[...D.eval.factors].sort((a,b)=>b.alone_gain-a.alone_gain), mx=F[0].alone_gain;
  const word=x=>x>=mx*.5?'Helps a lot':x>=mx*.2?'Helps some':x>mx*.03?'Helps a little':'Barely registers';
  const cap={'Helps a lot':5,'Helps some':3,'Helps a little':2,'Barely registers':3}, cnt={}, shown=[];
  F.forEach(f=>{const w=word(f.alone_gain);cnt[w]=(cnt[w]||0)+1;if(cnt[w]<=cap[w])shown.push(f)});
  $('factors').innerHTML=`<div class="hbar">${shown.map(f=>`<span>${esc(f.factor)}</span><span class="t"><i style="width:${Math.max(1,f.alone_gain/mx*100)}%"></i></span><span class="muted" style="text-align:right">${word(f.alone_gain)}</span>`).join('')}</div>
  <p class="muted" style="margin:10px 0 0">Showing ${shown.length} of ${F.length} inputs. Pitching (starter plus bullpen), run prevention and results-based team strength carry the signal, and they overlap, so dropping any one of them costs little. Rest, travel, time zones and day-after-night barely register; they stay in the model at tiny weights.</p>`;
}

// ---------- Game page ----------
const blend=s=>s.len;
function reasonText(k,g,t){
  const o=t===g.home?g.away:g.home, home=t===g.home, sA=home?g.sp_h:g.sp_a, sB=home?g.sp_a:g.sp_h, A=home?g.t_h:g.t_a, B=home?g.t_a:g.t_h;
  const mix=(s,tm)=>(s.era*s.len+tm.pen*(9-s.len))/9;
  switch(k){
    case 'Starting pitchers':return `${sA.name} (rating ${n(sA.era,2)}, ${pct(sA.k,0)} strikeouts) outclasses ${sB.name} (${n(sB.era,2)}, ${pct(sB.k,0)}). Ratings are ERA-style: lower is better.`;
    case 'Pitching blend':return `Counting each starter's expected innings (${n(sA.len,1)} vs ${n(sB.len,1)}) and the bullpen for the rest, ${t}'s staff projects to allow ${n(mix(sA,A),2)} runs per nine against ${n(mix(sB,B),2)} for ${o}.`;
    case 'Lineups today':return `${t}'s lineup today rates ${n(A.lu,0)} (100 is league average) against ${o}'s ${n(B.lu,0)}, after the platoon matchup with the opposing starter.`;
    case 'Bullpen':return `${t}'s bullpen rates ${n(A.pen,2)} (ERA-style) to ${o}'s ${n(B.pen,2)}${B.p3>A.p3+40?`, and ${o}'s pen threw ${B.p3} pitches in the last three days`:''}.`;
    case 'Team record & Elo':return `${t} has been the stronger team: Elo ${Math.round(A.elo)} and a ${pct(A.wpct,1)} win rate, against ${Math.round(B.elo)} and ${pct(B.wpct,1)} for ${o}.`;
    case 'Team offense/pitching':return `${t} hits better and prevents more runs: offense ${n(A.off,0)} and run prevention ${n(A.prev,2)}, against ${n(B.off,0)} and ${n(B.prev,2)} for ${o}.`;
    case 'Defense & running':return `${t}'s defense turns ${pct(A.der,1)} of balls in play into outs, against ${pct(B.der,1)} for ${o}.`;
    case 'Schedule & travel':return `${t} has the schedule edge${B.travel?`: ${o} travelled ${Math.round(B.travel).toLocaleString()} km${B.tz?` across ${Math.abs(B.tz)} time zone${Math.abs(B.tz)>1?'s':''}`:''}`:''}${B.dan?`, and ${o} plays a day game after a night game`:''}.`;
    case 'Home field':return `${g.home} bats last at home in ${g.park}.`;
  }
  return `${nm(k)} favors ${t}.`;
}
function verdict(g){
  const f=fav(g), F=f.t, O=f.o, p=f.p, fs=F===g.home?g.mu_h:g.mu_a, os=F===g.home?g.mu_a:g.mu_h;
  const strength=p>=.62?'a strong favorite by baseball standards':p>=.54?'a modest favorite':'a slight favorite in what is close to a coin flip';
  const pro=Object.entries(g.why).filter(([k,v])=>(v>=0)===(F===g.home)).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1]));
  const con=Object.entries(g.why).filter(([k,v])=>(v>=0)!==(F===g.home)).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1]));
  const sF=scenario(g,F===g.home?'h':'a');
  const sp=sF.swing>.01?`If ${sF.sp.name} had been scratched for a spot starter, ${F} would drop to about ${pct(sF.ifOut)}.`:'';
  const ok=won(g,g.E), res=`Result: ${g.hr>g.ar?g.home:g.away} won ${Math.max(g.ar,g.hr)}–${Math.min(g.ar,g.hr)}, so the pick was ${ok?'right':'wrong'}.`;
  const counter=con.length&&Math.abs(con[0][1])>=.03?` ${O}'s best counter was ${nm(con[0][0]).toLowerCase()}.`:'';
  const list=pro.slice(0,3).map(x=>nm(x[0]).toLowerCase()).join(', ').replace(/, ([^,]*)$/,' and $1');
  return {F,O,p,pro,con,text:`Our model made ${F} ${strength} ${f.home?'at home against':'at'} ${O}, winning about ${pct(p)} of the time, with a projected score of ${F} ${n(fs,1)}, ${O} ${n(os,1)}. The pitching matchup was ${g.sp_a.name} for ${g.away} against ${g.sp_h.name} for ${g.home}. Most of the edge came from ${list}.${counter} ${sp} ${res}`};
}
const tile=(l,v,s='')=>`<div class="tile"><span class="muted">${l}</span><strong>${v}</strong>${s?`<span class="muted">${s}</span>`:''}</div>`;
function renderGame(){
  const g=G.find(x=>x.id===cur); if(!g)return;
  const V=verdict(g), mxp=Math.max(.15,...V.pro.slice(0,3).map(x=>Math.abs(x[1])));
  const tabs=[['why','All factors'],['sp','Starting pitchers'],['lu','Lineups'],['team','Teams & bullpens'],['ctx','Park, weather & umpire'],['out','Run line, totals, F5']];
  let body='';
  if(gameTab==='why'){
    const w=Object.entries(g.why),mx=Math.max(.15,...w.map(x=>Math.abs(x[1])));
    body=`<p class="muted">Each bar is that group's push on our model, toward ${esc(g.home)} (right) or ${esc(g.away)} (left). Home field is the fixed multi-season prior.</p><div class="why">${w.map(([k,v])=>`<span>${esc(nm(k))}</span><span class="track"><span class="mid"></span><i style="${v>=0?`left:50%;width:${v/mx*50}%`:`right:50%;width:${-v/mx*50}%`};background:${barCol(v>=0?g.home:g.away)}"></i></span><span style="text-align:right">${v>=0?esc(g.home):esc(g.away)} ${Math.abs(v).toFixed(2)}</span>`).join('')}</div>
    <div class="statgrid">${[['Our model',`${esc(g.home)} ${pct(g.E,1)}`],['Early lock (projected lineups)',`${esc(g.home)} ${pct(g.E0,1)}`],['Elo only',`${esc(g.home)} ${pct(g.elo,1)}`],['Sub-models A/B/C/D',`${pct(g.A)} · ${pct(g.B)} · ${pct(g.C)} · ${pct(g.D)}`]].map(x=>tile(x[0],x[1])).join('')}</div>`;
  } else if(gameTab==='sp'){
    const c=(t,s,side)=>{const sc=scenario(g,side);return `<div class="tile"><span class="muted">${esc(t)} starter · throws ${esc(s.hand)}</span><strong>${esc(s.name)}</strong>
      <div class="statgrid" style="grid-template-columns:repeat(2,minmax(0,1fr))">${[['Model rating (ERA-style)',n(s.era,2)],['Strikeout rate',pct(s.k,1)],['Walk rate',pct(s.bb,1)],['Expected innings',n(s.len,1)],['Days since last outing',s.rest>=30?'30+':s.rest],['Pitches last outing',s.lastpit||'—']].map(x=>tile(x[0],x[1])).join('')}</div>
      ${s.bf<150?'<span class="pill alert">Limited history: rating pulled toward replacement level</span>':''}${s.rest<4?' <span class="pill alert">Short rest</span>':''}
      <div style="margin-top:10px;font-size:14px">With ${esc(s.name)}: <b>${esc(t)} ${pct(sc.now)}</b><br>If scratched for a spot starter (rating ${n(REPL,2)}): <b>${esc(t)} ${pct(sc.ifOut)}</b></div></div>`};
    body=`<div class="two">${c(g.away,g.sp_a,'a')}${c(g.home,g.sp_h,'h')}</div><p class="muted">Probable pitchers are announced days ahead, so this input is reliable for the early lock. Scenarios swap only the starter's rating in our model (approximate); a late scratch should trigger a re-run.</p>`;
  } else if(gameTab==='lu'){
    const t=(team,L,sp)=>`<div><h3>${badge(team)} ${esc(team)} vs ${esc(sp.name)} (${esc(sp.hand)}HP)</h3><div class="scroll"><table><thead><tr><th>#</th><th class="l">Batter</th><th class="l">Bats</th><th>Rating</th><th class="l">Platoon</th></tr></thead><tbody>${L.map((b,i)=>`<tr><td>${i+1}</td><td class="l">${esc(b[0])}</td><td class="l">${esc(b[1])}</td><td class="${b[2]>=115?'good':b[2]<=85?'bad':''}">${n(b[2],0)}</td><td class="l">${b[3]?'<span class="pill on">edge</span>':''}</td></tr>`).join('')}</tbody></table></div></div>`;
    body=`<div class="two">${t(g.away,g.lu_a,g.sp_h)}${t(g.home,g.lu_h,g.sp_a)}</div><div class="statgrid">${[[`${esc(g.away)} lineup (confirmed)`,n(g.t_a.lu,0)],[`${esc(g.away)} projected (last game's)`,n(g.t_a.lup,0)],[`${esc(g.home)} lineup (confirmed)`,n(g.t_h.lu,0)],[`${esc(g.home)} projected (last game's)`,n(g.t_h.lup,0)]].map(x=>tile(x[0],x[1])).join('')}</div><p class="muted">Ratings are wRC+ style, before the platoon edge. Lineup strength weights each slot by its expected plate appearances.</p>`;
  } else if(gameTab==='team'){
    const rows=[['Elo','elo',0],['Season win % (shrunk)','wpct',3],['Games played','gp',0],['Run differential form (per game)','rd',2],['Offense (wRC+ style)','off',0],['Run prevention (ERA-style)','prev',2],['Defense: outs on balls in play','der',3],['Bullpen quality (ERA-style)','pen',2],['Bullpen pitches, last 3 days','p3',0],['Bullpen pitches yesterday','p1',0],['Days since last game','rest',0],['Travel since last game (km)','travel',0],['Time zones moved','tz',0],['Day game after night game','dan',0]];
    body=`<div class="scroll"><table><thead><tr><th>Stat</th><th>${esc(g.away)}</th><th>${esc(g.home)}</th></tr></thead><tbody>${rows.map(([l,k,d])=>`<tr><td>${l}</td><td>${k==='dan'?(g.t_a[k]?'Yes':'No'):n(g.t_a[k],d)}</td><td>${k==='dan'?(g.t_h[k]?'Yes':'No'):n(g.t_h[k],d)}</td></tr>`).join('')}</tbody></table></div><p class="muted">All values as of the morning of the game.</p>`;
  } else if(gameTab==='ctx'){
    body=`<div class="statgrid" style="grid-template-columns:repeat(2,minmax(0,1fr))">${[['Ballpark',esc(g.park)],['Park run factor',`${n(g.pf,3)} <span class="muted" style="font-size:13px">${g.pf>1.02?'hitter friendly':g.pf<.98?'pitcher friendly':'neutral'}</span>`],['First pitch',`${esc(g.time||'—')} · ${g.day?'day':'night'}`],['Temperature',g.dome?'Roof closed / dome':`${g.temp}°F`],['Wind',g.dome?'—':esc(g.wind.replace('tolf','out to left').replace('tocf','out to center').replace('torf','out to right').replace('fromlf','in from left').replace('fromcf','in from center').replace('fromrf','in from right').replace('ltor','left to right').replace('rtol','right to left'))],['Sky',esc(g.sky||'—')],['Home plate umpire',esc(g.ump||'—')],['Umpire run tendency',`${sgn(g.ump_runs,2)} runs/game vs expected`]].map(x=>tile(x[0],`<span style="font-size:17px">${x[1]}</span>`)).join('')}</div><p class="muted">Weather is the game-time reading Retrosheet records. Live forecasts will use a forecast at lock time instead.</p>`;
  } else {
    body=`<div class="statgrid">${[['Projected total',n(g.mu_a+g.mu_h,1),`actual ${g.ar+g.hr}`],[`${esc(g.home)} −1.5 covers`,pct(g.rl,1),`${esc(g.away)} +1.5 ${pct(1-g.rl,1)}`],['First five innings',`${esc(g.away)} ${pct(g.f5a)} · tie ${pct(g.f5t)} · ${esc(g.home)} ${pct(g.f5h)}`,`actual ${g.f5[0]}–${g.f5[1]}`],['No run in 1st inning',pct(g.nrfi,1),`actual ${g.i1[0]+g.i1[1]?'run scored':'no run'}`]].map(x=>tile(x[0],`<span style="font-size:18px">${x[1]}</span>`,x[2])).join('')}</div><p class="muted">Scores come from a Poisson model of each team's runs (lineup, opposing starter and bullpen, park, temperature, wind, umpire), with negative-binomial spread for the run line. See How the model works for how much these beat naive baselines.</p>`;
  }
  const reasons=V.pro.slice(0,3).map(([k,v],i)=>`<div class="reason"><div class="n">Reason ${i+1} · ${size(v)}</div><h3>${esc(nm(k))}</h3><div class="push"><i style="width:${Math.abs(v)/mxp*100}%;background:${barCol(V.F)}"></i></div><div style="font-size:14px">${esc(reasonText(k,g,V.F))}</div></div>`).join('');
  const L=label(V.p), ok=won(g,g.E);
  $('gameBody').innerHTML=`<div class="hero" style="--away:${COL[g.away]||'#345'};--home:${COL[g.home]||'#345'}"><div class="h2h"><div class="crest">${badge(g.away,'big')}<strong>${pct(1-g.E)}</strong><span>${esc(g.away)} ${rec(g.away)} · ${esc(g.sp_a.name)}</span><span class="form">Final ${g.ar}</span></div><div class="muted" style="color:#d3e2ef">at<br>${esc(fmtDate(g.date))}, 2026<br>${esc(g.time||'')} · ${esc(g.park)}</div><div class="crest">${badge(g.home,'big')}<strong>${pct(g.E)}</strong><span>${esc(g.home)} ${rec(g.home)} · ${esc(g.sp_h.name)}</span><span class="form">Final ${g.hr}</span></div></div></div>
  <div class="panel"><div class="sectionhead"><h2>Verdict: ${esc(V.F)} ${pct(V.p)}</h2><span><span class="lbl ${L.c}">${L.t}</span> <span class="lbl ${ok?'':'gap'}">${ok?'Pick right':'Pick wrong'}</span></span></div>
  <p class="vtext">${esc(V.text)}</p>
  <h3 style="margin-top:16px">Top 3 reasons ${esc(V.F)} could win</h3><div class="reasons">${reasons}</div>
  ${V.con.length?`<p class="muted" style="margin:0"><b style="color:var(--ink)">${esc(V.O)}'s case:</b> ${esc(reasonText(V.con[0][0],g,V.O))}</p>`:''}
  <p class="muted" style="margin:8px 0 0">Records are 2026 final standings. Retrospective test forecast from the model frozen before 2025; not betting advice.</p></div>
  <div class="tabs" role="tablist">${tabs.map(t=>`<button data-dt="${t[0]}" class="${t[0]===gameTab?'active':''}" aria-pressed="${t[0]===gameTab}">${t[1]}</button>`).join('')}</div>${body}`;
  $('gameBody').querySelectorAll('[data-dt]').forEach(b=>b.addEventListener('click',()=>{gameTab=b.dataset.dt;renderGame()}));
}

// ---------- How the model works ----------
function renderScoreTables(){
  const ev=D.eval,H=Object.fromEntries(ev.hold.map(r=>[r.key,r]));
  const E=D.records.find(r=>r.key==='E');
  const k=[['2026 record · model E',`${E.s2026.w}-${E.s2026.l}`,pct(E.s2026.w/(E.s2026.w+E.s2026.l),1)+' of games'],
    ['Test-game Brier · E',n(H.E.brier,4),`Elo ${n(H.elo.brier,4)} · home field ${n(H.home.brier,4)}`],
    ['Test games',H.E.n.toLocaleString(),'2025 + 2026 regular seasons'],
    ['Early lock vs confirmed lineups',sgn((H.E0.brier-H.E.brier)*1000,1),'Brier ×1000; negative = early lock as good']];
  $('kpis').innerHTML=k.map(x=>`<div class="tile"><span class="muted">${x[0]}</span><strong>${esc(x[1])}</strong><span class="muted">${esc(x[2])}</span></div>`).join('');
  const rc=r=>r&&r.w+r.l?`${r.w}-${r.l}`:'—',wp=r=>r&&r.w+r.l?r.w/(r.w+r.l):null;
  $('recBody').innerHTML=D.records.map(r=>`<tr><td><strong>${esc(r.model)}</strong></td><td>${rc(r.s2026)}</td><td><span class="bar"><span style="width:${(wp(r.s2026)||0)*100}%"></span></span> ${pct(wp(r.s2026),1)}</td><td>${rc(r.last30)}</td><td>${rc(r.sept)}</td><td>${n(r.s2026.brier,4)}</td><td>${rc(r.s2025)}</td><td>${n(r.s2025.brier,4)}</td></tr>`).join('');
  $('mtSub').textContent=`Test games: all ${H.E.n.toLocaleString()} games of 2025–26`;
  const gapc=(g,lo,hi)=>g==null?'—':`${sgn(g*1000,2)}<div class="muted">95% ${sgn(lo*1000,2)} to ${sgn(hi*1000,2)}</div><div class="${hi<0?'good':lo>0?'bad':'muted'}" style="font-size:12px">${hi<0?'clearly better':lo>0?'clearly worse':'no clear difference'}</div>`;
  $('mtBody').innerHTML=ev.hold.map(r=>`<tr><td><strong>${esc(r.model)}</strong></td><td>${r.wins}-${r.losses}<div class="muted">${pct(r.acc,1)}</div></td><td>${n(r.brier,4)}</td><td>${r.key==='home'?'—':gapc(r.gap_home,r.gap_home_lo,r.gap_home_hi)}</td><td>${r.key==='elo'||r.key==='home'?'—':gapc(r.gap_elo,r.gap_elo_lo,r.gap_elo_hi)}</td><td>${n(r.logloss,4)}</td></tr>`).join('');
}
