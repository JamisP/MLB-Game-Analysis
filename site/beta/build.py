"""Build site/index.html (Beta layout) from the files in site/beta/.

  python3 site/beta/build.py

head.html  shared Beta head and CSS (same as the NFL and NBA dashboards; title and search text are set here)
parts.json the v1.0 section markup reused by the Power ratings, Pitchers, Hitters and How the model works tabs
app.js     Today, game verdicts, pitcher scratch scenarios, routing
reuse.js   the v1.0 render functions those tabs still use
build_body.py  the shared Beta page skeleton
"""
import json,re,os,sys
B=os.path.dirname(os.path.abspath(__file__))+os.sep
sys.path.insert(0,B)
from build_body import body
P=json.load(open(B+'parts.json'))
parts=P['parts']
head=open(B+'head.html').read()
head=head.replace('<title>NFL Game Intelligence Beta</title>','<title>MLB Game Intelligence Beta</title>')
head=re.sub(r'<meta name="claude:search" content="[^"]*">','<meta name="claude:search" content="MLB game prediction dashboard for the 2026 season. The home screen shows each game\'s win chance with a short breakdown of why the model leans, a scorecard against simple baselines, starting-pitcher scratch scenarios and tests of which factors really help. Clicking a game opens a written verdict with the top three reasons, then pitchers, lineups, team stats, park and weather. How the model works holds the full accuracy tables, model lab, test games, calibration and data sources.">',head)
head=head.replace('</style>','td.wrap{white-space:normal;min-width:16em}\n.result{font-size:13px;margin-top:6px}\n.datenav{display:flex;gap:6px;align-items:center}.datenav button{min-width:34px}\n.score.s3{grid-template-columns:minmax(0,1fr) auto auto auto}\n@media(max-width:600px){.score.s3{grid-template-columns:minmax(5em,1fr) auto auto auto;gap:6px 12px}.score.s3 b{font-size:12.5px!important;white-space:nowrap}}\n</style>')
sections=f'''
<section id="teams" hidden>{parts['teams']}</section>
<section id="pitchers" hidden>{parts['pitchers']}</section>
<section id="hitters" hidden>{parts['hitters']}</section>
'''
score=f'<div id="kpis" class="grid"></div>\n{P["rec"]}\n{P["mt"]}'.replace('(see Data center)','(see Data &amp; method)')
how_parts=[('score','Scorecard',score),('lab','Model lab',parts['lab']),('history','Test games',parts['history']),('perf','Inputs &amp; calibration',parts['performance']),('lessons','Lessons',parts['lessons']),('data','Data &amp; method',parts['data'])]
html=body('MLB','MLB Game Intelligence','Date','dateSel',
  'If the starting pitcher is scratched','Top 5 on this date',
  'Each scenario swaps the named starter for a spot starter (rating at the 90th percentile of all 2026 starts, about replacement level) and keeps everything else in our model the same. It is an approximation; a real scratch should trigger a fresh forecast.',
  'Each bar is how much that input on its own improves on home field alone across 4,859 test games in 2025–26.',
  [('teams','Power ratings'),('pitchers','Pitchers'),('hitters','Hitters')],sections,
  'Every 2026 game here is a retrospective replay from a model frozen at the end of 2024, using only what was known before each first pitch. These tabs hold the full scorecards, the model lab, every test game, which inputs earn their place, and where the data comes from.',
  how_parts,'MLB Game Intelligence Beta · Research model built on free Retrosheet data · Not betting advice')
html=html.replace('<label class="muted">Date <select id="dateSel" aria-label="Date"></select></label>','<div class="datenav"><button id="prevDay" aria-label="Previous day">‹</button><input type="date" id="dateSel" aria-label="Date"><button id="nextDay" aria-label="Next day">›</button></div>')
html=html.replace('<h2>Scorecard against the betting market</h2>','<h2 id="scoreTitle">Scorecard against simple baselines</h2>')
html=html.replace('<option value="gap">Biggest gap with the market</option>','<option value="gap">Most pitcher-dependent first</option>')
html=html.replace('<dt>Betting market (no-vig)</dt><dd>The sportsbook moneyline turned into a fair win chance by removing the bookmaker\'s margin.</dd>','<dt>Elo</dt><dd>A team rating that rises with wins and falls with losses, adjusted for margin and opponent.</dd><dt>Early lock (E0)</dt><dd>The forecast made in the morning, before lineups are posted, using each team\'s previous lineup.</dd>')
html=html.replace('<dt>95% range</dt><dd>The margin of error. If it includes zero, the model and the market are too close to call.</dd>','<dt>95% range</dt><dd>The margin of error. If it includes zero, the two forecasts are too close to call.</dd>')
html=html.replace('<dt>Paper bets</dt><dd>Practice bets tracked on paper to test the model; no money is placed.</dd>','')
assert 'prevDay' in html and 'scoreTitle' in html
reuse=open(B+'reuse.js').read()
app=open(B+'app.js').read()
out=head+html+"<script>\n"+app+"\n"+reuse+"\n}\n</script>\n</body>\n</html>\n"
open(B+'../index.html','w',encoding='utf-8').write(out)
print('wrote site/index.html',len(out.encode()),'bytes')
