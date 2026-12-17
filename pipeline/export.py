"""Export dashboard data.json from model outputs.
Usage: python -I export.py <raw_dir> <data_dir> <out_dir>
"""
import sys, os, json, pickle, csv, math
from datetime import datetime, timezone
import numpy as np, pandas as pd

RAW, DATA, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
M = pickle.load(open(os.path.join(DATA, "model_out.pkl"), "rb"))
P, X, f, SETS, LAB = M["P"], M["X"], M["f"], M["SETS"], M["LAB"]
ros = pd.read_parquet(os.path.join(DATA, "rosters.parquet"))
pa = pd.read_parquet(os.path.join(DATA, "pa.parquet"))
lu = pd.read_parquet(os.path.join(DATA, "lineups.parquet"))
consts = pd.read_pickle(os.path.join(DATA, "consts.pkl"))
feats_all = pd.read_parquet(os.path.join(DATA, "features.parquet"))

NAME = ros.sort_values("season").drop_duplicates("pid", keep="last").set_index("pid").name.to_dict()
BATS = ros.sort_values("season").drop_duplicates("pid", keep="last").set_index("pid").bats.to_dict()
ump = {}
for y in (2025, 2026):
    with open(os.path.join(RAW, f"GL{y}.TXT"), encoding="latin-1") as fh:
        for r in csv.reader(fh):
            ump[r[77]] = r[78]
TEAM = {}
for y in (2026,):
    with open(os.path.join(RAW, f"TEAM{y}")) as fh:
        for r in csv.reader(fh):
            if r[1] in "AN" and r[0] not in ("ALS", "NLS"):
                TEAM[r[0]] = {"lg": r[1], "city": r[2], "name": r[3]}
ABBR = {"ANA": "LAA", "ATH": "ATH", "OAK": "ATH", "BAL": "BAL", "BOS": "BOS", "CHA": "CWS", "CLE": "CLE", "DET": "DET", "HOU": "HOU", "KCA": "KC",
        "MIN": "MIN", "NYA": "NYY", "SEA": "SEA", "TBA": "TB", "TEX": "TEX", "TOR": "TOR", "ARI": "ARI", "ATL": "ATL", "CHN": "CHC", "CIN": "CIN",
        "COL": "COL", "LAN": "LAD", "MIA": "MIA", "MIL": "MIL", "NYN": "NYM", "PHI": "PHI", "PIT": "PIT", "SDN": "SD", "SFN": "SF", "SLN": "STL", "WAS": "WSH"}
PARKNAME = {"ANA01": "Angel Stadium", "ARL03": "Globe Life Field", "ATL03": "Truist Park", "BAL12": "Camden Yards", "BOS07": "Fenway Park",
            "CHI11": "Wrigley Field", "CHI12": "Rate Field", "CIN09": "Great American Ball Park", "CLE08": "Progressive Field", "DEN02": "Coors Field",
            "DET05": "Comerica Park", "HOU03": "Daikin Park", "KAN06": "Kauffman Stadium", "LOS03": "Dodger Stadium", "MIA02": "loanDepot park",
            "MIL06": "American Family Field", "MIN04": "Target Field", "NYC20": "Citi Field", "NYC21": "Yankee Stadium", "PHI13": "Citizens Bank Park",
            "PHO01": "Chase Field", "PIT08": "PNC Park", "SAN02": "Petco Park", "SEA03": "T-Mobile Park", "SFO03": "Oracle Park", "STL10": "Busch Stadium",
            "STP01": "Tropicana Field", "TOR02": "Rogers Centre", "WAS11": "Nationals Park", "SAC01": "Sutter Health Park", "TAM02": "Steinbrenner Field",
            "OAK01": "Oakland Coliseum", "LON01": "London Stadium", "MEX02": "Estadio Alfredo Harp Helú", "TOK01": "Tokyo Dome", "SEO01": "Gocheok Sky Dome",
            "BRI01": "Bristol Motor Speedway", "WIL02": "Bowman Field", "DYE01": "Field of Dreams", "BIR01": "Rickwood Field", "SJU01": "Hiram Bithorn",
            "MNT01": "Estadio de Béisbol Monterrey", "SYD01": "Sydney Cricket Ground", "DUN01": "TD Ballpark", "BUF05": "Sahlen Field", "LAS02": "Las Vegas Ballpark"}
ab = lambda t: ABBR.get(t, t)

lgw = 0.315  # display scale anchor; recomputed below
r = lambda x, d=3: None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else round(float(x), d)

# scale helpers: wOBA allowed -> ERA-style, batter wOBA -> wRC+-style
s26 = pa[pa.date.dt.year == 2026]
def woba_of(d):
    c = d.cls.value_counts()
    num = .69 * c.get("BB", 0) + .72 * c.get("HBP", 0) + .89 * c.get("1B", 0) + 1.27 * c.get("2B", 0) + 1.62 * c.get("3B", 0) + 2.10 * c.get("HR", 0)
    den = len(d) - c.get("IBB", 0) - c.get("CI", 0)
    return num / den if den else np.nan
LGW26 = woba_of(s26)
LG_RPG26 = float((f[f.season == 2026].h_runs + f[f.season == 2026].a_runs).mean() / 2)
era_like = lambda w: 4.15 + (w - LGW26) / 1.2 * 38.5
wrc_like = lambda w: 100 + (w - LGW26) / 1.2 / 0.118 * 100

# ---------------------------------------------------------------- why-bars: grouped contributions to E's log-odds
sc, m = M["models"]["E"]
cols = SETS["E"]
Z = sc.transform(X[cols]); contrib = Z * m.coef_[0]
GROUP = {"Starting pitchers": ["sp_d", "spk_d", "len_d", "short_rest_d"], "Pitching blend": ["pitch_d"], "Lineups today": ["lu_d", "luk_d", "new_d"],
         "Bullpen": ["pen_d", "fat_d", "fat1_d"], "Team record & Elo": ["elo_d", "wpct_d", "rd_d", "pyth_d"],
         "Team offense/pitching": ["off_d", "prev_d", "kbb_d"], "Defense & running": ["der_d", "sbnet_d"],
         "Schedule & travel": ["rest_d", "travel_a", "tz_a", "dan_d", "g7_d", "series_g", "day", "cold", "neutral"]}
gidx = {g: [cols.index(c) for c in cs if c in cols] for g, cs in GROUP.items()}

# ---------------------------------------------------------------- 2026 game center rows
lu_ix = lu.set_index(["gi", "side"])
fa_index = feats_all.reset_index().set_index("gid")["index"]
games = []
m26 = (f.season == 2026).values
for i in np.where(m26)[0]:
    g = f.iloc[i]; p = P.iloc[i]
    gi = int(fa_index[g.gid])
    def lineup(side):
        try:
            d = lu_ix.loc[(gi, side)].sort_values("slot")
        except KeyError:
            return []
        return [[NAME.get(pid, pid), BATS.get(pid, "?"), r(wrc_like(w), 0), int(adv)] for pid, w, adv in zip(d.pid, d.woba, d.adv)]
    why = {k: r(contrib[i, ix].sum(), 3) for k, ix in gidx.items()}
    why["Home field"] = r(m.intercept_[0], 3)
    sp = lambda s: {"name": NAME.get(g[f"{s}_sp_id"], g[f"{s}_sp_id"]), "hand": g[f"{s}_sp_hand"], "era": r(era_like(g[f"{s}_sp_woba"]), 2),
                    "k": r(g[f"{s}_sp_k"], 3), "bb": r(g[f"{s}_sp_bb"], 3), "len": r(g[f"{s}_sp_len"] / 4.3, 1), "rest": int(g[f"{s}_sp_rest"]),
                    "lastpit": int(g[f"{s}_sp_lastpit"]), "bf": int(g[f"{s}_sp_bf_hist"])}
    tm = lambda s: {"elo": r(g[f"{s}_elo"], 0), "wpct": r(g[f"{s}_wpct"], 3), "gp": int(g[f"{s}_gp"]), "rd": r(g[f"{s}_rd_form"], 2),
                    "off": r(wrc_like(g[f"{s}_team_woba"]), 0), "prev": r(era_like(g[f"{s}_team_woba_allowed"]), 2), "der": r(g[f"{s}_der"], 3),
                    "pen": r(era_like(g[f"{s}_pen_woba"]), 2), "p3": int(g[f"{s}_pen_p3"]), "p1": int(g[f"{s}_pen_p1"]), "rest": int(g[f"{s}_rest"]),
                    "travel": int(g[f"{s}_travel"]), "tz": int(g[f"{s}_tz"]), "dan": int(g[f"{s}_dan"]), "lu": r(wrc_like(g[f"{s}_lu_woba"]), 0),
                    "lup": r(wrc_like(g[f"{s}_lu_proj"]), 0), "luk": r(g[f"{s}_lu_k"], 3)}
    fr = feats_all.loc[gi]
    games.append({"id": g.gid, "date": g.date.strftime("%Y-%m-%d"), "time": fr.starttime, "away": ab(g.away), "home": ab(g.home),
                  "park": PARKNAME.get(g.park, g.park), "pf": r(g.park_factor, 3), "ar": int(g.a_runs), "hr": int(g.h_runs),
                  "E": r(p.E, 4), "E0": r(p.E0, 4), "A": r(p.A, 4), "B": r(p.B, 4), "C": r(p.C, 4), "D": r(p.D, 4), "elo": r(p.elo, 4),
                  "mu_h": r(p.mu_h, 2), "mu_a": r(p.mu_a, 2), "rl": r(p.rl_home, 3), "f5h": r(p.f5_home, 3), "f5t": r(p.f5_tie, 3), "f5a": r(p.f5_away, 3),
                  "nrfi": r(p.nrfi, 3), "f5": [int(g.f5_a), int(g.f5_h)], "i1": [int(g.i1_a), int(g.i1_h)],
                  "temp": int(g.temp), "wind": f"{fr.wind_speed or ''} mph {fr.wind_dir or ''}".strip(), "sky": fr.sky, "dome": int(g.dome), "day": int(g.day),
                  "ump": ump.get(fr.ump_id, fr.ump_id), "ump_runs": r(g.ump_runs, 2),
                  "sp_h": sp("h"), "sp_a": sp("a"), "t_h": tm("h"), "t_a": tm("a"), "lu_h": lineup("h"), "lu_a": lineup("a"), "why": why,
                  "series_g": int(g.h_series_g)})

# ---------------------------------------------------------------- holdout history (2025-26)
hist = []
for i in np.where((f.season >= 2025).values)[0]:
    g = f.iloc[i]; p = P.iloc[i]
    hist.append([g.date.strftime("%Y-%m-%d"), ab(g.away), ab(g.home), int(g.a_runs), int(g.h_runs), r(p.E, 3), r(p.elo, 3),
                 NAME.get(g.a_sp_id, ""), NAME.get(g.h_sp_id, "")])

# ---------------------------------------------------------------- standing records by model
def rec(mask, k):
    pp = P.loc[mask, k].values; yy = f.home_win.values[mask]
    if not len(pp):
        return None
    return {"w": int(((pp >= .5) == yy).sum()), "l": int(((pp >= .5) != yy).sum()), "brier": r(np.mean((pp - yy) ** 2), 4)}
last_d = f[f.season == 2026].date.max()
records = []
for k in ["E", "E0", "A", "B", "C", "D", "elo", "home"]:
    records.append({"key": k, "model": M["NAMES"][k], "s2026": rec((f.season == 2026).values, k), "s2025": rec((f.season == 2025).values, k),
                    "last30": rec(((f.date > last_d - pd.Timedelta(days=30)) & (f.season == 2026)).values, k),
                    "sept": rec(((f.date.dt.month >= 9) & (f.season == 2026)).values, k)})

# ---------------------------------------------------------------- team table: end of 2026 and 2027 preseason
elo_final = pd.read_pickle(os.path.join(DATA, "elo_final.pkl"))["elo_final"]
gl26 = f[f.season == 2026]
teams = []
pa26 = s26.copy()
gev = pd.read_parquet(os.path.join(DATA, "games_ev.parquet")).set_index("gid")
pa26 = pa26.join(gev[["visteam", "hometeam"]], on="gid")
pa26["bat_team"] = np.where(pa26.bat_home == 1, pa26.hometeam, pa26.visteam)
pa26["fld_team"] = np.where(pa26.bat_home == 1, pa26.visteam, pa26.hometeam)
for t in sorted(TEAM):
    hg = gl26[gl26.home == t]; ag = gl26[gl26.away == t]
    w = int((hg.h_runs > hg.a_runs).sum() + (ag.a_runs > ag.h_runs).sum()); l = len(hg) + len(ag) - w
    rs = int(hg.h_runs.sum() + ag.a_runs.sum()); ra = int(hg.a_runs.sum() + ag.h_runs.sum())
    off = woba_of(pa26[pa26.bat_team == t]); allowed = woba_of(pa26[pa26.fld_team == t])
    sp_ = woba_of(pa26[(pa26.fld_team == t) & pa26.vs_starter]); pen_ = woba_of(pa26[(pa26.fld_team == t) & ~pa26.vs_starter])
    e = elo_final.get(t, 1500)
    teams.append({"team": ab(t), "name": ("Los Angeles" if t == "ANA" else TEAM[t]['city']) + " " + TEAM[t]['name'], "lg": TEAM[t]["lg"], "w": w, "l": l, "rs": rs, "ra": ra,
                  "pyth": r(rs ** 1.83 / (rs ** 1.83 + ra ** 1.83), 3), "elo": r(e, 0), "elo27": r(1500 + (e - 1500) * 0.67, 0),
                  "off": r(wrc_like(off), 0), "prev": r(era_like(allowed), 2), "sp": r(era_like(sp_), 2), "pen": r(era_like(pen_), 2),
                  "pf": r(consts["pf2027"].get({"ANA": "ANA01", "ARI": "PHO01", "ATH": "SAC01", "ATL": "ATL03", "BAL": "BAL12", "BOS": "BOS07", "CHA": "CHI12",
                          "CHN": "CHI11", "CIN": "CIN09", "CLE": "CLE08", "COL": "DEN02", "DET": "DET05", "HOU": "HOU03", "KCA": "KAN06", "LAN": "LOS03",
                          "MIA": "MIA02", "MIL": "MIL06", "MIN": "MIN04", "NYA": "NYC21", "NYN": "NYC20", "PHI": "PHI13", "PIT": "PIT08", "SDN": "SAN02",
                          "SEA": "SEA03", "SFN": "SFO03", "SLN": "STL10", "TBA": "STP01", "TEX": "ARL03", "TOR": "TOR02", "WAS": "WAS11"}[t], 1.0), 3)})
rank = lambda key, rev=True: {t["team"]: i + 1 for i, t in enumerate(sorted(teams, key=lambda x: x[key], reverse=rev))}
for key, rev in (("elo", True), ("off", True), ("prev", False), ("sp", False), ("pen", False)):
    rk = rank(key, rev)
    for t in teams:
        t[key + "_rk"] = rk[t["team"]]

# ---------------------------------------------------------------- players 2026
def agg(d, key):
    c = d.groupby(key).cls.value_counts().unstack(fill_value=0)
    for k in ["K", "BB", "IBB", "HBP", "1B", "2B", "3B", "HR", "OUT", "ROE", "FC", "CI"]:
        if k not in c:
            c[k] = 0
    c["PA"] = c.sum(axis=1)
    c["AB"] = c.PA - c.BB - c.IBB - c.HBP - c.CI
    c["H"] = c["1B"] + c["2B"] + c["3B"] + c.HR
    c["woba"] = (.69 * c.BB + .72 * c.HBP + .89 * c["1B"] + 1.27 * c["2B"] + 1.62 * c["3B"] + 2.1 * c.HR) / (c.PA - c.IBB - c.CI)
    gb = d[d.bb != ""].groupby(key).bb.apply(lambda s: (s == "G").mean())
    c["gb"] = gb
    return c
hb = agg(s26, "batter")
hb = hb[hb.PA >= 250]
team_of = pa26.groupby("batter").bat_team.agg(lambda s: s.value_counts().index[0])
hitters = []
for pid, c in hb.iterrows():
    hitters.append({"name": NAME.get(pid, pid), "team": ab(team_of.get(pid, "")), "bats": BATS.get(pid, "?"), "pa": int(c.PA), "hr": int(c.HR),
                    "avg": r(c.H / c.AB, 3), "obp": r((c.H + c.BB + c.IBB + c.HBP) / (c.PA - c.ROE * 0), 3),
                    "slg": r((c["1B"] + 2 * c["2B"] + 3 * c["3B"] + 4 * c.HR) / c.AB, 3), "woba": r(c.woba, 3), "wrc": r(wrc_like(c.woba), 0),
                    "k": r(c.K / c.PA, 3), "bb": r((c.BB + c.IBB) / c.PA, 3), "iso": r((c["2B"] + 2 * c["3B"] + 3 * c.HR) / c.AB, 3), "gb": r(c.gb, 3)})
# model rating at season end: last lineup appearance estimate
last_lu = lu.merge(feats_all[["season"]], left_on="gi", right_index=True)
last_lu = last_lu[last_lu.season == 2026].sort_values("didx").drop_duplicates("pid", keep="last").set_index("pid")
for h in hitters:
    pass
pid_by_name = {}
for pid, c in hb.iterrows():
    pid_by_name[NAME.get(pid, pid)] = pid
for h in hitters:
    pid = pid_by_name[h["name"]]
    h["rating"] = r(wrc_like(last_lu.woba.get(pid, np.nan)), 0) if pid in last_lu.index else None
hitters.sort(key=lambda x: -(x["rating"] or 0))

pb = agg(s26, "pitcher")
st = s26[s26.vs_starter].groupby("pitcher").gid.nunique()
pb["gs"] = st.reindex(pb.index).fillna(0)
pb = pb[(pb.gs >= 10) & (pb.PA >= 250)]
st_bf = s26[s26.vs_starter].groupby("pitcher").size()
team_p = pa26.groupby("pitcher").fld_team.agg(lambda s: s.value_counts().index[0])
pitches = s26.groupby("pitcher").pitches.sum()
# season-end model rating from features (last start)
last_sp = []
for s in ("h", "a"):
    d = feats_all[feats_all.season == 2026][["didx", f"{s}_sp_id", f"{s}_sp_woba", f"{s}_sp_len"]]
    d.columns = ["didx", "pid", "woba", "len"]; last_sp.append(d)
last_sp = pd.concat(last_sp).sort_values("didx").drop_duplicates("pid", keep="last").set_index("pid")
pitchers = []
for pid, c in pb.iterrows():
    pitchers.append({"name": NAME.get(pid, pid), "team": ab(team_p.get(pid, "")), "throws": ros.set_index("pid").throws.get(pid, "?") if False else None,
                     "gs": int(c.gs), "bf": int(c.PA), "k": r(c.K / c.PA, 3), "bb": r((c.BB + c.IBB) / c.PA, 3), "kbb": r((c.K - c.BB - c.IBB) / c.PA, 3),
                     "hr": r(c.HR / c.PA, 3), "woba": r(c.woba, 3), "era_like": r(era_like(c.woba), 2), "gb": r(c.gb, 3),
                     "bf_gs": r(st_bf.get(pid, 0) / max(c.gs, 1), 1), "pit": int(pitches.get(pid, 0)),
                     "rating": r(era_like(last_sp.woba.get(pid, np.nan)), 2) if pid in last_sp.index else None})
TH = ros.sort_values("season").drop_duplicates("pid", keep="last").set_index("pid").throws.to_dict()
for p_, (pid, c) in zip(pitchers, pb.iterrows()):
    p_["throws"] = TH.get(pid, "?")
pitchers.sort(key=lambda x: x["rating"] if x["rating"] is not None else 99)

# ---------------------------------------------------------------- write
ev = {k: M[k] for k in ("hold", "seasons", "valid", "wf", "calib", "factors", "aux")}
ev["coefs"] = {k: {LAB.get(c, c): v for c, v in d.items()} for k, d in M["coefs"].items()}
ev["n_train"] = M["n_train"]; ev["home_rate"] = M["home_rate"]; ev["chosen"] = M["chosen"]
out = {"stamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "season_end": last_d.strftime("%Y-%m-%d"),
       "lg_woba26": r(LGW26, 3), "lg_rpg26": r(LG_RPG26, 2), "platoon": r(consts["platoon"], 4),
       "records": records, "eval": ev, "teams": teams, "hitters": hitters, "pitchers": pitchers, "sets": {k: [LAB[c] for c in v] for k, v in SETS.items()}}
json.dump(out, open(os.path.join(OUT, "data.json"), "w"), separators=(",", ":"))
json.dump(games, open(os.path.join(OUT, "games2026.json"), "w"), separators=(",", ":"))
json.dump(hist, open(os.path.join(OUT, "history.json"), "w"), separators=(",", ":"))
for fn in ("data.json", "games2026.json", "history.json"):
    print(fn, os.path.getsize(os.path.join(OUT, fn)) // 1024, "KB")
print(len(games), "games", len(hitters), "hitters", len(pitchers), "pitchers", "lgwoba", LGW26)
