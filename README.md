# MLB Game Analysis · MLB Game Intelligence v1.0

Pregame win probabilities, projected scores, run line, first-five and first-inning forecasts for MLB regular-season games, built the same way as the NHL and NFL Game Intelligence models.

## Results (holdout: all 4,859 games of 2025 and 2026, coefficients frozen at the end of 2024)

| Model | Picks right | Brier |
|---|---|---|
| E · Ensemble (confirmed lineups) | 56.5% | 0.2432 |
| E0 · Early lock (previous-game lineup) | 56.2% | 0.2430 |
| C · Matchup (starters, lineups, bullpen) | 55.6% | 0.2437 |
| B · Team sabermetrics | 56.5% | 0.2440 |
| A · Traditional | 55.9% | 0.2446 |
| Elo only | 55.7% | 0.2454 |
| D · Context only | 53.6% | 0.2487 |
| Home field only | 53.6% | 0.2487 |

Lower Brier is better (0.250 = coin flip). No sportsbook comparison yet: no MLB odds history is loaded.

## Layout

- `scripts/fetch_retrosheet.sh` – downloads Retrosheet game logs (2010–2026) and play-by-play (2014–2026) into `raw/`
- `pipeline/parse_events.py` – event files → plate appearances, games, rosters
- `pipeline/build_features.py` – one row of pregame-only features per game (starters, lineups with platoon, bullpen quality and fatigue, Elo, form, park factors, weather, umpire, rest, travel)
- `pipeline/fit_models.py` – sub-models A–D, ensemble E, early-lock E0 (ridge logistic; train 2015–23, penalty chosen on 2024, refit 2015–24 and frozen), Poisson runs model, run line, F5, first inning
- `pipeline/export.py` – writes the dashboard data
- `site/` – the dashboard (`index.html` + `data.json`, `games2026.json`, `history.json`)

## Dashboard (Beta layout, Dec 2026)
`site/index.html` is the Beta layout of the dashboard:
- **Today:** each game's win chance with the three things pushing the model hardest, a scorecard of the model against simple baselines (Elo only, home team); no MLB odds history is loaded yet, starting-pitcher scratch scenarios, and a test of which factors really help.
- **Game page** (`#game-<id>`): a one-paragraph verdict and the top 3 reasons, the other side's case, then the detailed tabs.
- **How the model works** (`#how-<tab>`): every accuracy, method and data tab from v1.0.

It is built from the files in `site/beta/` (`python3 site/beta/build.py`) and reads `site/data.json`, `site/games2026.json` and `site/history.json`.

## Run

```bash
pip install -r requirements.txt
scripts/fetch_retrosheet.sh raw
python -I pipeline/parse_events.py raw data
python -I pipeline/build_features.py raw data
python -I pipeline/fit_models.py data
python -I pipeline/export.py raw data site
cd site && python -m http.server   # open http://localhost:8000
```

## Next steps

1. MLB odds history and live no-vig lines, to judge against the market.
2. Statcast and FanGraphs inputs (xwOBA, Stuff+, OAA, framing, sprint speed).
3. Live 2027 pipeline from the MLB Stats API: probable pitchers, lineups, injuries, weather forecasts; timestamped morning (E0) and pre-game (E) locks with a results audit.

## Data notice

The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

Research model only. Not betting advice.
