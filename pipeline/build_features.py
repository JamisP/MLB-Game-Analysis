"""Build one row of pregame features per MLB regular-season game, 2014-2026.

Every feature uses only games played on earlier dates (strictly before the game's date).
Usage: python -I build_features.py <raw_dir> <data_dir>
"""
import sys, os, csv, math
import numpy as np
import pandas as pd

RAW, DATA = sys.argv[1], sys.argv[2]

# ---------------------------------------------------------------- game logs
GL_COLS = {0: "date", 1: "num", 3: "away", 6: "home", 9: "ar", 10: "hr", 11: "outs", 12: "dn", 16: "park",
           19: "aline", 20: "hline", 21 + 12: "a_sb", 21 + 13: "a_cs", 49 + 12: "h_sb", 49 + 13: "h_cs",
           43 + 2: "a_e", 71 + 2: "h_e", 77: "ump", 101: "asp", 103: "hsp"}
rows = []
for y in range(2010, 2027):
    fn = os.path.join(RAW, f"gl{y}.txt" if y == 2024 else f"GL{y}.TXT")
    with open(fn, encoding="latin-1") as f:
        for r in csv.reader(f):
            rows.append({v: r[k] for k, v in GL_COLS.items()})
gl = pd.DataFrame(rows)
for c in ["ar", "hr", "outs", "a_sb", "a_cs", "h_sb", "h_cs", "a_e", "h_e"]:
    gl[c] = pd.to_numeric(gl[c], errors="coerce").fillna(0)
gl["date"] = pd.to_datetime(gl.date, format="%Y%m%d")
gl["season"] = gl.date.dt.year
gl["gid"] = gl.home + gl.date.dt.strftime("%Y%m%d") + gl.num
gl = gl.sort_values(["date", "num", "gid"]).reset_index(drop=True)


def inn_runs(line):
    out, i = [], 0
    while i < len(line):
        c = line[i]
        if c == "(":
            j = line.index(")", i)
            out.append(int(line[i + 1:j])); i = j + 1
        else:
            out.append(int(c) if c.isdigit() else 0); i += 1
    return out


gl["a_f5"] = gl.aline.map(lambda s: sum(inn_runs(s)[:5]))
gl["h_f5"] = gl.hline.map(lambda s: sum(inn_runs(s)[:5]))
gl["a_i1"] = gl.aline.map(lambda s: inn_runs(s)[0] if s else 0)
gl["h_i1"] = gl.hline.map(lambda s: inn_runs(s)[0] if s else 0)

dates = np.sort(gl.date.unique())
DIDX = {d: i for i, d in enumerate(dates)}
gl["didx"] = gl.date.map(DIDX)

# ---------------------------------------------------------------- helpers

def ew_table(df, key, cols, hl):
    """df has key, didx and value columns (already summed per key/didx). Returns cumulative
    EW sums scaled so that value at query day d = S * 2**(-d/hl)."""
    df = df.sort_values([key, "didx"]).copy()
    w = np.power(2.0, df.didx.values / hl)
    for c in cols:
        df[c] = (df[c].values * w)
        df[c] = df.groupby(key)[c].cumsum()
    return df


def ew_query(tab, q, key_tab, key_q, cols, hl, prefix):
    """For each row of q (with key_q and didx), get EW sums using days strictly before didx."""
    t = tab[[key_tab, "didx"] + cols].rename(columns={key_tab: "_k", "didx": "_d"}).sort_values("_d")
    qq = q[[key_q, "didx"]].copy().reset_index().rename(columns={key_q: "_k"}).sort_values("didx")
    qq["_k"] = qq["_k"].fillna("__none__")
    m = pd.merge_asof(qq, t, left_on="didx", right_on="_d", by="_k", allow_exact_matches=False)
    dec = np.power(2.0, -m.didx.values / hl)
    out = pd.DataFrame(index=m["index"].values)
    for c in cols:
        out[prefix + c] = np.nan_to_num(m[c].values * dec)
    return out.sort_index()

# ---------------------------------------------------------------- plate appearances
pa = pd.read_parquet(os.path.join(DATA, "pa.parquet"))
gev = pd.read_parquet(os.path.join(DATA, "games_ev.parquet"))
ros = pd.read_parquet(os.path.join(DATA, "rosters.parquet"))
gev = gev[gev.gametype.isin(["regular", None]) | gev.gametype.isna()]
pa = pa[pa.gid.isin(set(gev.gid))]
pa["didx"] = pa.date.map(DIDX)
pa = pa[pa.didx.notna()]
pa["didx"] = pa.didx.astype(int)
# fielding/batting team codes
team_of = gev.set_index("gid")[["visteam", "hometeam"]]
pa = pa.join(team_of, on="gid")
pa["bat_team"] = np.where(pa.bat_home == 1, pa.hometeam, pa.visteam)
pa["fld_team"] = np.where(pa.bat_home == 1, pa.visteam, pa.hometeam)

for c in ["K", "BB", "IBB", "HBP", "1B", "2B", "3B", "HR", "CI"]:
    pa["n_" + c] = (pa.cls == c).astype(np.int8)
pa["n_PA"] = 1
pa["n_BIP"] = 1 - pa[["n_K", "n_BB", "n_IBB", "n_HBP", "n_HR", "n_CI"]].sum(axis=1)
pa["n_H"] = pa[["n_1B", "n_2B", "n_3B"]].sum(axis=1)  # hits in play
pa["n_XB"] = pa[["n_2B", "n_3B"]].sum(axis=1)
pa["n_GB"] = (pa.bb == "G").astype(np.int8)
pa["n_BBT"] = pa.bb.isin(["G", "F", "L", "P"]).astype(np.int8) + (pa.cls == "HR").astype(np.int8) * (pa.bb == "")
pa["n_OUTBIP"] = ((pa.n_BIP == 1) & (pa.n_H == 0)).astype(np.int8)  # outs + ROE + FC on balls in play
pa["n_ROE"] = (pa.cls == "ROE").astype(np.int8)
NC = ["n_PA", "n_K", "n_BB", "n_IBB", "n_HBP", "n_HR", "n_BIP", "n_H", "n_XB", "n_GB", "n_BBT", "n_ROE"]

W = dict(BB=0.69, HBP=0.72, S=0.89, D=1.27, T=1.62, HR=2.10)


def woba_raw(d, p=""):
    den = d[p + "n_PA"] - d[p + "n_IBB"]
    num = (W["BB"] * d[p + "n_BB"] + W["HBP"] * d[p + "n_HBP"] + W["S"] * (d[p + "n_H"] - d[p + "n_XB"]) +
           W["D"] * d[p + "n_XB"] * 0.9 + W["T"] * d[p + "n_XB"] * 0.1 + W["HR"] * d[p + "n_HR"])
    return num / den.replace(0, np.nan)


# League EW prior (by day)
HL_LG = 200
lg = pa.groupby("didx")[NC].sum().reset_index()
lg["k"] = "LG"
lg_t = ew_table(lg, "k", NC, HL_LG)


def league_at(q):
    qq = q.copy(); qq["k"] = "LG"
    return ew_query(lg_t, qq, "k", "k", NC, HL_LG, "lg_")


SHR_B = dict(K=60, BB=120, HBP=240, HR=170, BABIP=820, XB=500)
SHR_P = dict(K=70, BB=170, HBP=640, HR=1300, BABIP=2000, XB=1500)


def est_woba(s, lgv, shr, repl, krel, p):
    """Component-shrunk wOBA estimate. s: EW sums with prefix p, lgv: league sums (lg_)."""
    PA = s[p + "n_PA"]; lPA = lgv["lg_n_PA"]
    def rate(num, den, lnum, lden, k):
        return (s[p + num] + k * lgv["lg_" + lnum] / lgv["lg_" + lden]) / (s[p + den] + k)
    k = rate("n_K", "n_PA", "n_K", "n_PA", shr["K"])
    bb = rate("n_BB", "n_PA", "n_BB", "n_PA", shr["BB"])
    hbp = rate("n_HBP", "n_PA", "n_HBP", "n_PA", shr["HBP"])
    hr = rate("n_HR", "n_PA", "n_HR", "n_PA", shr["HR"])
    ibb = lgv["lg_n_IBB"] / lPA
    babip = rate("n_H", "n_BIP", "n_H", "n_BIP", shr["BABIP"])
    xb = rate("n_XB", "n_H", "n_XB", "n_H", shr["XB"])
    bip = (1 - k - bb - hbp - hr - ibb).clip(lower=0.3)
    h = bip * babip
    num = W["BB"] * bb + W["HBP"] * hbp + W["S"] * h * (1 - xb) + (W["D"] * 0.9 + W["T"] * 0.1) * h * xb + W["HR"] * hr
    w = num / (1 - ibb)
    w = w + repl * krel / (krel + PA)  # unknown players regress toward replacement level
    fip = (13 * hr + 3 * (bb + hbp) - 2 * k)
    return w, k, bb, hr, fip


# ---------------------------------------------------------------- per-game team rows
gm = gl[gl.season >= 2014].copy()
gm = gm.merge(gev[["gid", "site", "daynight", "usedh", "umphome", "temp", "winddir", "windspeed", "sky", "starttime",
                   "sp0", "sp1", "lineup0", "lineup1"]], on="gid", how="inner")
gm = gm.reset_index(drop=True)
print("games with events", len(gm))

feat = pd.DataFrame(index=gm.index)
feat["gid"] = gm.gid; feat["date"] = gm.date; feat["season"] = gm.season; feat["didx"] = gm.didx
feat["home"] = gm.home; feat["away"] = gm.away; feat["park"] = gm.park
lgq = league_at(gm[["didx"]].assign(k="LG"))

# ---- starting pitchers
HL_P = 150
pp = pa.groupby(["pitcher", "didx"])[NC].sum().reset_index()
pp_t = ew_table(pp, "pitcher", NC, HL_P)
hand = ros.sort_values("season").drop_duplicates("pid", keep="last").set_index("pid")
hand_season = ros.drop_duplicates(["season", "pid"]).set_index(["season", "pid"])

def throws(pid):
    return hand.throws.get(pid, "R") if isinstance(pid, str) else "R"

# starter length: BF per start, pitches per start
st = pa[pa.vs_starter].groupby(["gid", "pitcher", "didx"]).agg(bf=("n_PA", "sum"), pit=("pitches", "sum")).reset_index()
st["starts"] = 1
st_t = ew_table(st[["pitcher", "didx", "bf", "pit", "starts"]].groupby(["pitcher", "didx"]).sum().reset_index(),
                "pitcher", ["bf", "starts"], HL_P)
# last appearance for rest days and last start pitch count
app = pa.groupby(["pitcher", "didx"]).agg(pit=("pitches", "sum")).reset_index()
app["date"] = app.didx.map(lambda i: dates[i])

for side, col in (("h", "hsp"), ("a", "asp")):
    q = gm[[col, "didx"]].rename(columns={col: "pid"})
    s = ew_query(pp_t, q, "pitcher", "pid", NC, HL_P, "")
    w, k, bb, hr, fip = est_woba(s, lgq, SHR_P, 0.012, 300, "")
    feat[f"{side}_sp_woba"] = w; feat[f"{side}_sp_k"] = k; feat[f"{side}_sp_bb"] = bb; feat[f"{side}_sp_fip"] = fip
    feat[f"{side}_sp_bf_hist"] = s["n_PA"]
    L = ew_query(st_t, q, "pitcher", "pid", ["bf", "starts"], HL_P, "")
    feat[f"{side}_sp_len"] = (L.bf + 22.0 * 3) / (L.starts + 3)  # expected batters faced, shrunk to 22
    feat[f"{side}_sp_hand"] = q.pid.map(throws)
    feat[f"{side}_sp_id"] = q.pid
    # rest days
    a2 = app.rename(columns={"pitcher": "pid", "didx": "_d"})[["pid", "_d", "date", "pit"]].sort_values("_d")
    qq = q.reset_index().sort_values("didx")
    m = pd.merge_asof(qq, a2, left_on="didx", right_on="_d", by="pid", allow_exact_matches=False).set_index("index").sort_index()
    rest = (gm.date - m.date).dt.days
    feat[f"{side}_sp_rest"] = rest.clip(upper=30).fillna(30)
    feat[f"{side}_sp_lastpit"] = m.pit.fillna(0)

# ---- batters / lineups
HL_B = 180
bp = pa.groupby(["batter", "didx"])[NC].sum().reset_index()
bp_t = ew_table(bp, "batter", NC, HL_B)
# platoon effects from data (all seasons; small leakage acceptable as a league constant, but use pre-2025 only)
pab = pa[pa.date < "2025-01-01"][["batter", "pitcher"] + NC].copy()
pab["bh"] = pab.batter.map(hand.bats); pab["ph"] = pab.pitcher.map(hand.throws)
pab["adv"] = np.where(pab.bh == "B", 1, np.where(pab.bh != pab.ph, 1, 0))
pl = pab.groupby("adv")[NC].sum(); pl_w = woba_raw(pl)
PLATOON = float(pl_w.loc[1] - pl_w.loc[0])
share_adv = pab.adv.mean()
print("platoon wOBA gap", round(PLATOON, 4), "adv share", round(share_adv, 3))
SLOT_W = np.array([4.65, 4.55, 4.45, 4.35, 4.25, 4.13, 4.01, 3.90, 3.77]); SLOT_W = SLOT_W / SLOT_W.sum()

# explode lineups
lu = []
for i, r in gm.iterrows():
    for side, L in (("a", r.lineup0), ("h", r.lineup1)):
        for j, pid in enumerate(list(L)[:9]):
            lu.append((i, side, j, pid, r.didx))
lu = pd.DataFrame(lu, columns=["gi", "side", "slot", "pid", "didx"])
s = ew_query(bp_t, lu, "batter", "pid", NC, HL_B, "")
lgl = league_at(lu[["didx"]].assign(k="LG"))
lgl.index = lu.index
w, k, bb, hr, _ = est_woba(s, lgl, SHR_B, -0.025, 250, "")
lu["woba"] = w.values; lu["k"] = k.values; lu["pa_hist"] = s.n_PA.values
lu["bats"] = lu.pid.map(hand.bats).fillna("R")
opp_hand = np.where(lu.side == "h", feat.loc[lu.gi, "a_sp_hand"].values, feat.loc[lu.gi, "h_sp_hand"].values)
lu["adv"] = np.where(lu.bats == "B", 1, np.where(lu.bats != opp_hand, 1, 0))
lu["woba_pl"] = lu.woba + PLATOON * (lu.adv - share_adv)
lu["w"] = SLOT_W[lu.slot.values]
for side in ("h", "a"):
    x = lu[lu.side == side]
    g = x.groupby("gi")
    feat[f"{side}_lu_woba"] = g.apply(lambda d: np.average(d.woba_pl, weights=d.w), include_groups=False)
    feat[f"{side}_lu_woba_raw"] = g.apply(lambda d: np.average(d.woba, weights=d.w), include_groups=False)
    feat[f"{side}_lu_k"] = g.apply(lambda d: np.average(d.k, weights=d.w), include_groups=False)
    feat[f"{side}_lu_adv"] = g.adv.mean()
    feat[f"{side}_lu_new"] = g.pa_hist.apply(lambda v: (v < 100).sum())
lu.to_parquet(os.path.join(DATA, "lineups.parquet"))

# projected lineup (what an early forecast would use): the team's previous game lineup, re-scored for today's opposing starter
prev_gi = {}
last = {}
for i, r in gm.iterrows():
    for side, t in (("h", r.home), ("a", r.away)):
        prev_gi[(i, side)] = last.get(t)
    last[r.home] = (i, "h"); last[r.away] = (i, "a")
lu_idx = lu.set_index(["gi", "side"])
for side in ("h", "a"):
    vals = []
    opp = "a" if side == "h" else "h"
    for i in gm.index:
        pv = prev_gi[(i, side)]
        if pv is None:
            vals.append(np.nan); continue
        try:
            d = lu_idx.loc[pv]
        except KeyError:
            vals.append(np.nan); continue
        oh = feat.at[i, f"{opp}_sp_hand"]
        adv = np.where(d.bats == "B", 1, np.where(d.bats != oh, 1, 0))
        vals.append(np.average(d.woba + PLATOON * (adv - share_adv), weights=d.w))
    feat[f"{side}_lu_proj"] = vals
    feat[f"{side}_lu_proj"] = feat[f"{side}_lu_proj"].fillna(feat[f"{side}_lu_woba"])

# ---- team-level offense, run prevention, bullpen, defence (EW)
HL_T = 60
for name, keycol, sub in (("off", "bat_team", None), ("pit", "fld_team", None), ("pen", "fld_team", False)):
    d = pa if sub is None else pa[pa.vs_starter == sub]
    t = d.groupby([keycol, "didx"])[NC].sum().reset_index()
    tt = ew_table(t, keycol, NC, HL_T)
    for side, col in (("h", "home"), ("a", "away")):
        s = ew_query(tt, gm[[col, "didx"]], keycol, col, NC, HL_T, "")
        w = woba_raw(s)
        if name == "off":
            feat[f"{side}_team_woba"] = w
        elif name == "pit":
            feat[f"{side}_team_woba_allowed"] = w
            feat[f"{side}_der"] = 1 - s.n_H / s.n_BIP
            feat[f"{side}_team_k_bb"] = (s.n_K - s.n_BB) / s.n_PA
        else:
            ww, kk, bb_, hr_, fip = est_woba(s, lgq, dict(K=150, BB=300, HBP=900, HR=1500, BABIP=2500, XB=2000), 0.0, 1, "")
            feat[f"{side}_pen_woba"] = ww
            feat[f"{side}_pen_fip"] = fip

# ---- bullpen fatigue: relief pitches in previous 1..3 calendar days, relievers used yesterday
rel = pa[~pa.vs_starter].groupby(["fld_team", "date"]).agg(rp=("pitches", "sum"), nrel=("pitcher", "nunique")).reset_index()
rel_ix = {(t, d): (rp,) for t, d, rp in zip(rel.fld_team, rel.date, rel.rp)}
for side, col in (("h", "home"), ("a", "away")):
    p3 = []; y1 = []
    for t, dte in zip(gm[col], gm.date):
        tot = 0; yy = 0
        for k_ in (1, 2, 3):
            key = (t, dte - pd.Timedelta(days=k_))
            if key in rel_ix:
                v = rel_ix[key][0]
                tot += float(v)
                if k_ == 1:
                    yy = float(v)
        p3.append(tot); y1.append(yy)
    feat[f"{side}_pen_p3"] = p3; feat[f"{side}_pen_p1"] = y1

# ---------------------------------------------------------------- results-based team strength (game logs 2010+)
elo = {}; ELO_K = 4.0; HFA_ELO = 24
season_seen = {}
elo_pre_h, elo_pre_a = [], []
for r in gl.itertuples():
    for t in (r.home, r.away):
        if season_seen.get(t) != r.season:
            elo[t] = 1500 + (elo.get(t, 1500) - 1500) * 0.67 if t in elo else 1500
            season_seen[t] = r.season
    eh, ea = elo[r.home], elo[r.away]
    elo_pre_h.append(eh); elo_pre_a.append(ea)
    exp_h = 1 / (1 + 10 ** (-(eh + HFA_ELO - ea) / 400))
    res = 1.0 if r.hr > r.ar else 0.0
    mov = math.log(abs(r.hr - r.ar) + 1) * 2.2 / ((abs(eh - ea) * 0.001) + 2.2)
    elo[r.home] += ELO_K * mov * (res - exp_h) * 1.6
    elo[r.away] -= ELO_K * mov * (res - exp_h) * 1.6
gl["elo_h"] = elo_pre_h; gl["elo_a"] = elo_pre_a
ELO_FINAL = dict(elo)

# team game rows for rolling form
tg = pd.concat([
    pd.DataFrame({"team": gl.home, "didx": gl.didx, "season": gl.season, "rs": gl.hr, "ra": gl.ar, "w": (gl.hr > gl.ar).astype(int),
                  "sb": gl.h_sb, "cs": gl.h_cs, "e": gl.h_e, "g": 1, "date": gl.date, "site": gl.park, "dn": gl.dn, "num": gl.num, "home": 1, "opp": gl.away}),
    pd.DataFrame({"team": gl.away, "didx": gl.didx, "season": gl.season, "rs": gl.ar, "ra": gl.hr, "w": (gl.ar > gl.hr).astype(int),
                  "sb": gl.a_sb, "cs": gl.a_cs, "e": gl.a_e, "g": 1, "date": gl.date, "site": gl.park, "dn": gl.dn, "num": gl.num, "home": 0, "opp": gl.home})])
tg_day = tg.groupby(["team", "didx"])[["rs", "ra", "w", "sb", "cs", "e", "g"]].sum().reset_index()
HL_F = 40
tg_t = ew_table(tg_day, "team", ["rs", "ra", "w", "sb", "cs", "e", "g"], HL_F)
# season-to-date record
tg_s = tg_day.merge(tg[["team", "didx", "season"]].drop_duplicates(), on=["team", "didx"])
tg_s["key"] = tg_s.team + tg_s.season.astype(str)
tg_st = ew_table(tg_s[["key", "didx", "w", "g", "rs", "ra"]], "key", ["w", "g", "rs", "ra"], 1e9)
glx = gl.set_index("gid")
for side, col in (("h", "home"), ("a", "away")):
    s = ew_query(tg_t, gm[[col, "didx"]], "team", col, ["rs", "ra", "w", "sb", "cs", "e", "g"], HL_F, "")
    feat[f"{side}_rd_form"] = (s.rs - s.ra) / (s.g + 5)
    feat[f"{side}_pyth"] = (s.rs ** 1.83) / (s.rs ** 1.83 + s.ra ** 1.83 + 1e-9)
    feat[f"{side}_sbnet"] = (s.sb - 2 * s.cs) / (s.g + 5)
    feat[f"{side}_err"] = s.e / (s.g + 5)
    q = gm[[col, "didx", "season"]].copy(); q["key"] = q[col] + q.season.astype(str)
    s2 = ew_query(tg_st, q, "key", "key", ["w", "g", "rs", "ra"], 1e9, "")
    feat[f"{side}_wpct"] = (s2.w + 10) / (s2.g + 20)
    feat[f"{side}_gp"] = s2.g
    feat[f"{side}_elo"] = glx.loc[gm.gid, "elo_h" if side == "h" else "elo_a"].values

# ---------------------------------------------------------------- park factors (prior seasons only)
pf = {}
for y in range(2014, 2028):
    prior = gl[(gl.season < y) & (gl.season >= y - 3) & (gl.season != 2020)]
    out = {}
    for t, d in prior.groupby("home"):
        main = d.park.value_counts().idxmax()
        dm = d[d.park == main]
        road = gl[(gl.season.isin(dm.season.unique())) & (gl.away == t)]
        if len(dm) < 60 or len(road) < 60:
            continue
        hr_ = (dm.hr + dm.ar).mean(); rr = (road.hr + road.ar).mean()
        n = len(dm)
        raw = hr_ / rr
        out[main] = 1 + (raw - 1) * n / (n + 160)  # regress
    pf[y] = out
feat["park_factor"] = [pf.get(y, {}).get(p, 1.0) for y, p in zip(gm.season, gm.park)]
PARK_FACTORS_2027 = pf[2027]

# ---------------------------------------------------------------- weather, umpire, schedule context
def num(x, default):
    try:
        v = float(x)
        return v if v > 0 else default
    except Exception:
        return default
dome = (gm.sky.fillna("").str.lower() == "dome")
feat["temp"] = [72.0 if d else num(t, 72.0) for t, d in zip(gm.temp, dome)]
wdir = gm.winddir.fillna("unknown").str.lower(); wsp = gm.windspeed.map(lambda v: num(v, 0.0))
feat["wind_out"] = np.where(wdir.str.startswith("to") & ~dome, wsp, np.where(wdir.str.startswith("from") & ~dome, -wsp, 0.0))
feat["dome"] = dome.astype(int)
feat["day"] = (gm.dn == "D").astype(int)

# umpire run environment: runs per game in HP ump's prior games relative to park-adjusted league mean
gm["tot"] = gm.hr + gm.ar
gm["pf"] = feat.park_factor
lg_rpg = gm.groupby("season").tot.mean()
gm["exp_tot"] = gm.season.map(lg_rpg) * gm.pf
u = gm[["umphome", "didx", "tot", "exp_tot"]].copy(); u["resid"] = u.tot - u.exp_tot; u["n"] = 1
u_t = ew_table(u.groupby(["umphome", "didx"])[["resid", "n"]].sum().reset_index(), "umphome", ["resid", "n"], 600)
s = ew_query(u_t, gm[["umphome", "didx"]], "umphome", "umphome", ["resid", "n"], 600, "")
feat["ump_runs"] = s.resid / (s.n + 120)
feat["ump_id"] = gm.umphome

# travel, rest, schedule
SITES = {  # lat, lon, utc offset (standard)
 "ANA01": (33.80, -117.88, -8), "ARL02": (32.75, -97.08, -6), "ARL03": (32.75, -97.08, -6), "ATL02": (33.73, -84.39, -5), "ATL03": (33.89, -84.47, -5),
 "BAL12": (39.28, -76.62, -5), "BOS07": (42.35, -71.10, -5), "CHI11": (41.95, -87.66, -6), "CHI12": (41.83, -87.63, -6), "CIN09": (39.10, -84.51, -5),
 "CLE08": (41.50, -81.69, -5), "DEN02": (39.76, -104.99, -7), "DET05": (42.34, -83.05, -5), "HOU03": (29.76, -95.36, -6), "KAN06": (39.05, -94.48, -6),
 "LOS03": (34.07, -118.24, -8), "MIA02": (25.78, -80.22, -5), "MIL06": (43.03, -87.97, -6), "MIN04": (44.98, -93.28, -6), "NYC20": (40.76, -73.85, -5),
 "NYC21": (40.83, -73.93, -5), "OAK01": (37.75, -122.20, -8), "PHI13": (39.91, -75.17, -5), "PHO01": (33.45, -112.07, -7), "PIT08": (40.45, -80.01, -5),
 "SAN02": (32.71, -117.16, -8), "SEA03": (47.59, -122.33, -8), "SFO03": (37.78, -122.39, -8), "STL10": (38.62, -90.19, -6), "STP01": (27.77, -82.65, -5),
 "TOR02": (43.64, -79.39, -5), "WAS11": (38.87, -77.01, -5), "SAC01": (38.58, -121.51, -8), "TAM02": (27.98, -82.51, -5), "BUF05": (42.88, -78.87, -5),
 "DUN01": (28.00, -82.79, -5), "LAS02": (36.17, -115.14, -8), "LON01": (51.54, -0.02, 0), "MEX02": (19.40, -99.15, -6), "MNT01": (25.67, -100.31, -6),
 "SEO01": (37.50, 127.07, 9), "TOK01": (35.71, 139.75, 9), "SYD01": (-33.85, 151.06, 10), "SJU01": (18.41, -66.06, -4), "WIL02": (41.24, -77.00, -5),
 "DYE01": (42.50, -91.14, -6), "OMA01": (41.27, -95.93, -6), "FTB01": (36.27, -82.17, -5), "BIR01": (33.49, -86.86, -6), "BRI01": (36.52, -82.26, -5)}


def hav(a, b):
    if a not in SITES or b not in SITES:
        return 0.0
    la1, lo1, _ = SITES[a]; la2, lo2, _ = SITES[b]
    p1, p2 = math.radians(la1), math.radians(la2); dl = math.radians(lo2 - lo1); dp = p2 - p1
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


tg = tg.sort_values(["team", "date", "num"]).reset_index(drop=True)
tg["prev_date"] = tg.groupby("team").date.shift(); tg["prev_site"] = tg.groupby("team").site.shift(); tg["prev_dn"] = tg.groupby("team").dn.shift()
tg["prev_opp"] = tg.groupby("team").opp.shift()
tg["rest"] = (tg.date - tg.prev_date).dt.days.fillna(4).clip(upper=4)
tg["travel"] = [hav(a, b) if isinstance(a, str) else 0.0 for a, b in zip(tg.prev_site, tg.site)]
tg["tz"] = [(SITES.get(b, (0, 0, 0))[2] - SITES.get(a, (0, 0, 0))[2]) if isinstance(a, str) and a in SITES and b in SITES else 0 for a, b in zip(tg.prev_site, tg.site)]
tg["dan"] = ((tg.prev_dn == "N") & (tg.dn == "D") & (tg.rest == 1)).astype(int)
tg["dh2"] = ((tg.rest == 0)).astype(int)
# series game number and games in last 7 days
tg["new_series"] = (tg.opp != tg.prev_opp) | (tg.rest > 1)
tg["series_g"] = tg.groupby((tg.new_series).cumsum()).cumcount() + 1
tg["g7"] = tg.groupby("team").date.transform(lambda s: s.map(lambda d: ((s < d) & (s >= d - pd.Timedelta(days=7))).sum()))
tg["gid"] = tg.team.where(tg.home == 1, tg.opp) + tg.date.dt.strftime("%Y%m%d") + tg.num
tgi = tg.set_index(["gid", "home"])
for side, hflag in (("h", 1), ("a", 0)):
    sub = tgi.xs(hflag, level="home").reindex(gm.gid)
    for c in ["rest", "travel", "tz", "dan", "dh2", "g7"]:
        feat[f"{side}_{c}"] = sub[c].values
    feat[f"{side}_series_g"] = sub.series_g.values
feat["neutral"] = (~gm.park.isin([k for k in SITES if k not in ("LON01", "MEX02", "MNT01", "SEO01", "TOK01", "SYD01", "SJU01", "WIL02", "DYE01", "OMA01", "FTB01", "BIR01", "BRI01", "BUF05", "DUN01", "LAS02")])).astype(int)

# ---------------------------------------------------------------- targets
feat["h_runs"] = gm.hr.values; feat["a_runs"] = gm.ar.values
feat["home_win"] = (gm.hr > gm.ar).astype(int).values
feat["f5_h"] = gm.h_f5.values; feat["f5_a"] = gm.a_f5.values
feat["i1_h"] = gm.h_i1.values; feat["i1_a"] = gm.a_i1.values
feat["ump_name"] = gm.umphome
feat["starttime"] = gm.starttime
feat["lineup_h"] = gm.lineup1.map(list); feat["lineup_a"] = gm.lineup0.map(list)
feat["wind_dir"] = gm.winddir; feat["wind_speed"] = gm.windspeed; feat["sky"] = gm.sky
feat.to_parquet(os.path.join(DATA, "features.parquet"))
pd.Series({"elo_final": ELO_FINAL}).to_pickle(os.path.join(DATA, "elo_final.pkl"))
pd.to_pickle({"pf2027": PARK_FACTORS_2027, "platoon": PLATOON, "share_adv": share_adv, "sites": SITES}, os.path.join(DATA, "consts.pkl"))
print(feat.shape)
print(feat.describe().T.to_string())
