import json,sys
def body(sport,title,selLabel,selId,starterTitle,starterSub,starterNote,factorIntro,nav_tabs,sections,how_intro,how_parts,footer):
    nav=''.join(f'<button data-tab="{k}">{v}</button>' for k,v in nav_tabs)
    howtabs=''.join(f'<button data-how="{k}"{" class=\"active\"" if i==0 else ""}>{v}</button>' for i,(k,v,_) in enumerate(how_parts))
    hp=''.join(f'<div data-hp="{k}"{" hidden" if i else ""}>{h}</div>\n' for i,(k,_,h) in enumerate(how_parts))
    return f'''<body>
<header>
<div class="eyebrow">Sports predictions / {sport}</div>
<h1>{title}<span class="tag">Beta</span></h1>
<div class="chips" id="chips"><span class="chip">Loading model data…</span></div>
</header>
<main>
<nav class="nav" aria-label="Sections">
<button data-tab="today" class="active">Today</button>{nav}<button data-tab="how" class="how">How the model works</button>
</nav>

<section id="today">
<div class="sectionhead"><h2 id="slateTitle">Today</h2><label class="muted">{selLabel} <select id="{selId}" aria-label="{selLabel}"></select></label></div>
<div class="two">
<div class="panel"><h2>At a glance</h2><ul class="glance" id="glance"></ul></div>
<div class="panel"><div class="sectionhead"><h2>Scorecard against the betting market</h2><button class="link" data-go="how:score">Full scorecard</button></div><div id="score"></div></div>
</div>
<div class="sectionhead" style="margin-top:22px"><h2>Games, with why the model leans</h2><label class="muted">Sort <select id="sortSel" aria-label="Sort games"><option value="time">Start time</option><option value="conf">Most confident first</option><option value="gap">Biggest gap with the market</option></select></label></div>
<p class="muted" style="margin:0">Each card shows our model's win chance and the three inputs pushing it hardest. Tap a game for the full verdict.</p>
<div class="cards" id="cards"></div>
<div class="two" style="margin-top:6px">
<div class="panel"><div class="sectionhead"><h2>{starterTitle}</h2><span class="muted">{starterSub}</span></div><div id="starters"></div><p class="muted" style="margin:8px 0 0">{starterNote}</p></div>
<div class="panel"><div class="sectionhead"><h2>Which factors really help</h2><button class="link" data-go="how:perf">Full test</button></div><p class="muted" style="margin:0 0 10px">{factorIntro}</p><div id="factors"></div></div>
</div>
</section>

<section id="game" hidden>
<button class="back" id="backBtn">← All games</button>
<div id="gameBody"></div>
</section>
{sections}
<section id="how" hidden>
<div class="panel"><h2>How the model works</h2>
<p style="margin:0 0 6px">{how_intro}</p>
<details><summary class="muted" style="cursor:pointer">Words used on these pages</summary>
<dl class="gloss">
<dt>Accuracy score (Brier)</dt><dd>Average squared miss of the win chance: 0.25 is a coin flip, lower is better.</dd>
<dt>Log loss</dt><dd>Another accuracy score that punishes confident misses harder. Lower is better.</dd>
<dt>Betting market (no-vig)</dt><dd>The sportsbook moneyline turned into a fair win chance by removing the bookmaker's margin.</dd>
<dt>Holdout / test games</dt><dd>Games the model never saw while it was being built.</dd>
<dt>Locked forecast</dt><dd>A forecast saved with a timestamp before the game starts and never edited afterwards.</dd>
<dt>95% range</dt><dd>The margin of error. If it includes zero, the model and the market are too close to call.</dd>
<dt>Paper bets</dt><dd>Practice bets tracked on paper to test the model; no money is placed.</dd>
</dl></details>
</div>
<div class="tabs" id="howTabs">{howtabs}</div>
{hp}</section>

<footer>{footer}</footer>
</main>
'''
