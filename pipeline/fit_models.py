"""Fit MLB sub-models A-D, ensemble E and early-lock E0; run model; F5 and first-inning models.
Train 2015-2023, choose regularisation on 2024, refit 2015-2024 and freeze; holdout 2025 and 2026.
Usage: python -I fit_models.py <data_dir>
"""
import sys, os, json, pickle
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression, PoissonRegressor
from sklearn.preprocessing import StandardScaler
from scipy.stats import nbinom

DATA = sys.argv[1]
f = pd.read_parquet(os.path.join(DATA, "features.parquet"))
f = f[(f.season >= 2015) & f.h_sp_woba.notna() & f.a_sp_woba.notna() & f.h_lu_woba.notna() & f.a_lu_woba.notna()].copy()
f = f[f.h_runs != f.a_runs].reset_index(drop=True)
for c in ["h_team_woba", "a_team_woba", "h_team_woba_allowed", "a_team_woba_allowed", "h_der", "a_der", "h_team_k_bb", "a_team_k_bb"]:
    f[c] = f[c].fillna(f[c].mean())

# ---------------------------------------------------------------- derived inputs (home minus away)
def comp(side):
    share = (f[f"{side}_sp_len"] / 38.0).clip(0.3, 0.8)
    return share * f[f"{side}_sp_woba"] + (1 - share) * f[f"{side}_pen_woba"]

X = pd.DataFrame(index=f.index)
X["elo_d"] = f.h_elo - f.a_elo
X["wpct_d"] = f.h_wpct - f.a_wpct
X["rd_d"] = f.h_rd_form - f.a_rd_form
X["pyth_d"] = f.h_pyth - f.a_pyth
X["off_d"] = f.h_team_woba - f.a_team_woba
X["prev_d"] = f.h_team_woba_allowed - f.a_team_woba_allowed
X["der_d"] = f.h_der - f.a_der
X["kbb_d"] = f.h_team_k_bb - f.a_team_k_bb
X["sbnet_d"] = f.h_sbnet - f.a_sbnet
X["pen_d"] = f.h_pen_woba - f.a_pen_woba
X["sp_d"] = f.h_sp_woba - f.a_sp_woba
X["spk_d"] = f.h_sp_k - f.a_sp_k
X["len_d"] = f.h_sp_len - f.a_sp_len
X["pitch_d"] = comp("h") - comp("a")
X["lu_d"] = f.h_lu_woba - f.a_lu_woba
X["lup_d"] = f.h_lu_proj - f.a_lu_proj
X["luk_d"] = f.h_lu_k - f.a_lu_k
X["fat_d"] = f.h_pen_p3 - f.a_pen_p3
X["fat1_d"] = f.h_pen_p1 - f.a_pen_p1
X["short_rest_d"] = (f.h_sp_rest < 4).astype(int) - (f.a_sp_rest < 4).astype(int)
X["rest_d"] = f.h_rest.clip(0, 3) - f.a_rest.clip(0, 3)
X["travel_a"] = f.a_travel / 1000
X["tz_a"] = f.a_tz.abs().clip(0, 3)
X["dan_d"] = f.h_dan - f.a_dan
X["g7_d"] = f.h_g7 - f.a_g7
X["series_g"] = f.h_series_g
X["day"] = f.day
X["cold"] = (f.temp < 55).astype(int)
X["neutral"] = f.neutral
X["new_d"] = f.h_lu_new - f.a_lu_new

LAB = {"elo_d": "Elo rating", "wpct_d": "Season win %", "rd_d": "Run differential form", "pyth_d": "Pythagorean record",
       "off_d": "Team offense (wOBA)", "prev_d": "Team pitching allowed (wOBA)", "der_d": "Defense (DER)", "kbb_d": "Staff K−BB%",
       "sbnet_d": "Baserunning (SB net)", "pen_d": "Bullpen quality", "sp_d": "Starting pitcher", "spk_d": "Starter strikeout rate",
       "len_d": "Starter length", "pitch_d": "Pitching blend (SP + pen by length)", "lu_d": "Lineup vs starter hand", "lup_d": "Projected lineup",
       "luk_d": "Lineup strikeout rate", "fat_d": "Bullpen fatigue (3 days)", "fat1_d": "Bullpen used yesterday", "short_rest_d": "Starter on short rest",
       "rest_d": "Team rest days", "travel_a": "Away travel", "tz_a": "Time zones crossed", "dan_d": "Day game after night",
       "g7_d": "Games in last 7 days", "series_g": "Series game number", "day": "Day game", "cold": "Cold (<55°F)", "neutral": "Neutral site",
       "new_d": "Rookies / new bats in lineup"}

SETS = {
    "A": ["elo_d", "wpct_d", "rd_d", "pyth_d"],
    "B": ["off_d", "prev_d", "der_d", "kbb_d", "sbnet_d", "pen_d"],
    "C": ["sp_d", "spk_d", "len_d", "pitch_d", "lu_d", "luk_d", "pen_d", "fat_d", "fat1_d", "short_rest_d", "new_d"],
    "D": ["rest_d", "travel_a", "tz_a", "dan_d", "g7_d", "series_g", "day", "cold", "neutral"],
}
SETS["E"] = sorted(set(sum(SETS.values(), [])), key=list(LAB).index)
SETS["E0"] = [c if c != "lu_d" else "lup_d" for c in SETS["E"]]
NAMES = {"A": "A · Traditional", "B": "B · Team sabermetrics", "C": "C · Matchup (SP, lineup, bullpen)", "D": "D · Context only",
         "E": "E · Ensemble (confirmed lineups)", "E0": "E0 · Early lock (projected lineups)", "elo": "Elo only", "home": "Home field only", "rec": "Better record"}

y = f.home_win.values
tr = (f.season <= 2023).values; va = (f.season == 2024).values
trf = (f.season <= 2024).values; ho = (f.season >= 2025).values

def brier(p, yy): return float(np.mean((p - yy) ** 2))
def ll(p, yy): p = np.clip(p, 1e-6, 1 - 1e-6); return float(-np.mean(yy * np.log(p) + (1 - yy) * np.log(1 - p)))

def fit(cols, mask, C):
    sc = StandardScaler().fit(X.loc[mask, cols])
    m = LogisticRegression(C=C, max_iter=2000).fit(sc.transform(X.loc[mask, cols]), y[mask])
    return sc, m

def pred(sc, m, cols, mask=None):
    Z = sc.transform(X[cols] if mask is None else X.loc[mask, cols])
    return m.predict_proba(Z)[:, 1]

GRID = [0.00005, 0.0001, 0.0002, 0.0005, 0.001, 0.003, 0.01, 0.03, 0.1, 1.0]
models, chosen, valid = {}, {}, []
for k, cols in SETS.items():
    best = None
    for C in GRID:
        sc, m = fit(cols, tr, C)
        b = brier(pred(sc, m, cols, va), y[va])
        if best is None or b < best[0]:
            best = (b, C, pred(sc, m, cols, va))
    chosen[k] = best[1]
    valid.append({"key": k, "n": int(va.sum()), "acc": float(np.mean((best[2] >= .5) == y[va])), "brier": best[0], "C": best[1]})
    models[k] = fit(cols, trf, best[1])
    print(k, "C", best[1], "valid brier", round(best[0], 4))

P = pd.DataFrame(index=f.index)
for k, cols in SETS.items():
    sc, m = models[k]; P[k] = pred(sc, m, cols)
home_rate = y[trf].mean()
P["home"] = home_rate
P["elo"] = 1 / (1 + 10 ** (-(X.elo_d + 24) / 400))
P["rec"] = np.where(X.wpct_d > 0, 0.56, np.where(X.wpct_d < 0, 0.44, home_rate))
print("home rate prior", home_rate)

# ---------------------------------------------------------------- walk-forward E by season (train only on earlier seasons)
wf = []
for s in range(2018, 2027):
    m_tr = (f.season < s).values; m_te = (f.season == s).values
    sc, m = fit(SETS["E"], m_tr, chosen["E"])
    p = pred(sc, m, SETS["E"], m_te)
    hr = y[m_tr].mean()
    pe = 1 / (1 + 10 ** (-(X.loc[m_te, "elo_d"] + 24) / 400))
    wf.append({"season": s, "n": int(m_te.sum()), "E_acc": float(np.mean((p >= .5) == y[m_te])), "E_brier": brier(p, y[m_te]),
               "elo_acc": float(np.mean((pe >= .5) == y[m_te])), "elo_brier": brier(pe.values, y[m_te]),
               "home_brier": brier(np.full(m_te.sum(), hr), y[m_te]), "home_win_rate": float(y[m_te].mean())})

# ---------------------------------------------------------------- holdout evaluation
rng = np.random.default_rng(7)
H = np.where(ho)[0]
boot = [rng.choice(H, len(H)) for _ in range(1000)]
def gap_ci(a, b):
    d = (P[a].values - y) ** 2 - (P[b].values - y) ** 2
    g = [d[i].mean() for i in boot]
    return float(d[H].mean()), float(np.percentile(g, 2.5)), float(np.percentile(g, 97.5))

hold = []
for k in ["A", "B", "C", "D", "E0", "E", "elo", "rec", "home"]:
    p = P.loc[ho, k].values; yy = y[ho]
    g, lo, hi = gap_ci(k, "home")
    ge, loe, hie = gap_ci(k, "elo") if k != "elo" else (None, None, None)
    hold.append({"key": k, "model": NAMES[k], "n": int(ho.sum()), "wins": int(((p >= .5) == yy).sum()), "losses": int(((p >= .5) != yy).sum()),
                 "acc": float(np.mean((p >= .5) == yy)), "brier": brier(p, yy), "logloss": ll(p, yy),
                 "gap_home": g, "gap_home_lo": lo, "gap_home_hi": hi, "gap_elo": ge, "gap_elo_lo": loe, "gap_elo_hi": hie})
for h in hold: print(h["key"], round(h["acc"], 4), round(h["brier"], 4), round(h["gap_home"] * 1000, 2))

seasons = []
for s in (2025, 2026):
    m_ = (f.season == s).values
    for k in ["A", "B", "C", "D", "E0", "E", "elo", "home"]:
        p = P.loc[m_, k].values
        seasons.append({"season": s, "key": k, "n": int(m_.sum()), "acc": float(np.mean((p >= .5) == y[m_])), "brier": brier(p, y[m_])})

# calibration E holdout (favourite's chance)
pe = P.loc[ho, "E"].values; yy = y[ho]
fav = np.maximum(pe, 1 - pe); won = np.where(pe >= .5, yy, 1 - yy)
calib = []
for lo_, hi_ in [(.5, .55), (.55, .6), (.6, .65), (.65, .7), (.7, 1.0)]:
    m_ = (fav >= lo_) & (fav < hi_)
    if m_.sum():
        calib.append({"bin": f"{int(lo_*100)}–{int(hi_*100) if hi_ < 1 else 100}%", "n": int(m_.sum()), "pred": float(fav[m_].mean()), "actual": float(won[m_].mean())})

# factor test: alone gain vs home-only, drop cost from E
PRIOR = {"sp_d": "Tier 1", "spk_d": "Tier 1", "len_d": "Tier 1", "pitch_d": "Tier 1", "lu_d": "Tier 1", "luk_d": "Tier 1", "pen_d": "Tier 1",
         "fat_d": "Tier 1", "fat1_d": "Tier 1", "off_d": "Tier 1", "prev_d": "Tier 1", "elo_d": "custom", "wpct_d": "Tier 1", "rd_d": "Tier 1",
         "pyth_d": "Tier 1", "der_d": "Tier 2", "kbb_d": "Tier 1", "sbnet_d": "Tier 2", "short_rest_d": "Tier 1", "rest_d": "Tier 3",
         "travel_a": "Tier 3", "tz_a": "Tier 3", "dan_d": "Tier 3", "g7_d": "Tier 3", "series_g": "Tier 3", "day": "Tier 2", "cold": "Tier 2",
         "neutral": "context", "new_d": "Tier 2", "lup_d": "Tier 1"}
base_b = brier(np.full(ho.sum(), home_rate), y[ho])
E_b = brier(P.loc[ho, "E"].values, y[ho])
factors = []
for c in SETS["E"]:
    sc, m = fit([c], trf, 1.0)
    pa_ = pred(sc, m, [c], ho)
    cols = [x for x in SETS["E"] if x != c]
    sc2, m2 = fit(cols, trf, chosen["E"])
    pd_ = pred(sc2, m2, cols, ho)
    factors.append({"key": c, "factor": LAB[c], "prior": PRIOR.get(c), "alone_gain": base_b - brier(pa_, y[ho]), "drop_cost": brier(pd_, y[ho]) - E_b})
factors.sort(key=lambda r: -r["alone_gain"])

# coefficients (standardised) for E and E0
coefs = {}
for k in ("E", "E0"):
    sc, m = models[k]
    coefs[k] = {c: float(v) for c, v in zip(SETS[k], m.coef_[0])}
    coefs[k]["_intercept"] = float(m.intercept_[0])

# ---------------------------------------------------------------- runs model (Poisson), run line, F5, first inning
def side_frame(bat, fld, is_home):
    d = pd.DataFrame({
        "lu": f[f"{bat}_lu_woba"], "team_off": f[f"{bat}_team_woba"], "sp": f[f"{fld}_sp_woba"], "spk": f[f"{fld}_sp_k"],
        "splen": f[f"{fld}_sp_len"], "pen": f[f"{fld}_pen_woba"], "fat": f[f"{fld}_pen_p3"] / 100, "der": f[f"{fld}_der"],
        "pf": np.log(f.park_factor), "temp": (f.temp - 72) / 10, "wind": f.wind_out / 10, "ump": f.ump_runs, "dome": f.dome,
        "home": is_home, "sbnet": f[f"{bat}_sbnet"]})
    return d
RCOLS = ["lu", "team_off", "sp", "spk", "splen", "pen", "fat", "der", "pf", "temp", "wind", "ump", "dome", "home", "sbnet"]
Rh = side_frame("h", "a", 1); Ra = side_frame("a", "h", 0)
Rall = pd.concat([Rh[trf], Ra[trf]]); yall = np.concatenate([f.h_runs.values[trf], f.a_runs.values[trf]])
rsc = StandardScaler().fit(Rall[RCOLS])
pr = PoissonRegressor(alpha=1e-4, max_iter=1000).fit(rsc.transform(Rall[RCOLS]), yall)
mu_h = pr.predict(rsc.transform(Rh[RCOLS])); mu_a = pr.predict(rsc.transform(Ra[RCOLS]))
P["mu_h"] = mu_h; P["mu_a"] = mu_a
# dispersion
resid_var = np.var(yall - pr.predict(rsc.transform(Rall[RCOLS])))
mbar = yall.mean(); r_nb = mbar ** 2 / max(resid_var - mbar, 0.1)
print("NB r", r_nb, "runs MAE holdout", np.mean(np.abs(np.r_[mu_h[ho] - f.h_runs[ho], mu_a[ho] - f.a_runs[ho]])))
K_ = np.arange(0, 31)
def nb_pmf(mu):
    p = r_nb / (r_nb + mu)
    return nbinom.pmf(K_[None, :], r_nb, p[:, None])
ph, pa_ = nb_pmf(mu_h), nb_pmf(mu_a)
joint = ph[:, :, None] * pa_[:, None, :]
diff = K_[:, None] - K_[None, :]
cover_raw = (joint * (diff >= 2)[None]).sum(axis=(1, 2))
away_cover_raw = (joint * (diff <= 1)[None]).sum(axis=(1, 2))  # away +1.5
from sklearn.linear_model import LogisticRegression as LR
lg = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
cov_y = ((f.h_runs - f.a_runs) >= 2).astype(int).values
rl = LR(C=10).fit(np.c_[lg(cover_raw), lg(P.E.values)][trf], cov_y[trf])
P["rl_home"] = rl.predict_proba(np.c_[lg(cover_raw), lg(P.E.values)])[:, 1]
tot = f.h_runs + f.a_runs
P["total"] = mu_h + mu_a
# F5 three-way and first inning
f5y = np.sign(f.f5_h - f.f5_a).astype(int).values
F5C = ["sp_d", "spk_d", "lu_d", "luk_d"]
f5sc = StandardScaler().fit(X.loc[trf, F5C])
f5m = LogisticRegression(C=0.1, max_iter=2000).fit(f5sc.transform(X.loc[trf, F5C]), f5y[trf])
f5p = f5m.predict_proba(f5sc.transform(X[F5C]))
cls = list(f5m.classes_)
P["f5_home"] = f5p[:, cls.index(1)]; P["f5_tie"] = f5p[:, cls.index(0)]; P["f5_away"] = f5p[:, cls.index(-1)]
i1y = ((f.i1_h + f.i1_a) == 0).astype(int).values
I1 = pd.DataFrame({"sp": f.h_sp_woba + f.a_sp_woba, "lu": f.h_lu_woba + f.a_lu_woba, "pf": np.log(f.park_factor), "temp": f.temp, "wind": f.wind_out, "ump": f.ump_runs})
i1sc = StandardScaler().fit(I1[trf]); i1m = LogisticRegression(C=0.1, max_iter=2000).fit(i1sc.transform(I1[trf]), i1y[trf])
P["nrfi"] = i1m.predict_proba(i1sc.transform(I1))[:, 1]

aux = {}
yy = y[ho]
aux["runs_mae"] = float(np.mean(np.abs(np.r_[mu_h[ho] - f.h_runs.values[ho], mu_a[ho] - f.a_runs.values[ho]])))
aux["runs_mae_naive"] = float(np.mean(np.abs(np.r_[f.h_runs.values[trf].mean() - f.h_runs.values[ho], f.a_runs.values[trf].mean() - f.a_runs.values[ho]])))
aux["total_mae"] = float(np.mean(np.abs(P.total.values[ho] - tot.values[ho])))
aux["total_mae_naive"] = float(np.mean(np.abs(tot.values[trf].mean() - tot.values[ho])))
aux["total_corr"] = float(np.corrcoef(P.total.values[ho], tot.values[ho])[0, 1])
aux["rl_brier"] = brier(P.rl_home.values[ho], cov_y[ho]); aux["rl_base"] = brier(np.full(ho.sum(), cov_y[trf].mean()), cov_y[ho])
aux["rl_rate"] = float(cov_y[ho].mean())
f5h = (f5y == 1).astype(int); aux["f5_brier"] = brier(P.f5_home.values[ho], f5h[ho]); aux["f5_base"] = brier(np.full(ho.sum(), f5h[trf].mean()), f5h[ho])
aux["f5_tie_rate"] = float((f5y[ho] == 0).mean())
aux["nrfi_brier"] = brier(P.nrfi.values[ho], i1y[ho]); aux["nrfi_base"] = brier(np.full(ho.sum(), i1y[trf].mean()), i1y[ho]); aux["nrfi_rate"] = float(i1y[ho].mean())
# total over/under at the median: does the model separate high and low scoring games?
q = pd.qcut(P.total.values[ho], 5, labels=False)
aux["total_quint"] = [{"q": int(i) + 1, "pred": float(P.total.values[ho][q == i].mean()), "actual": float(tot.values[ho][q == i].mean())} for i in range(5)]
print(json.dumps(aux, indent=1))

# early-lock lesson: how much does using projected (previous-game) lineups cost?
aux["lineup_changed_share"] = None

out = {"P": P, "X": X, "f": f, "SETS": SETS, "LAB": LAB, "NAMES": NAMES, "hold": hold, "seasons": seasons, "valid": valid, "wf": wf,
       "calib": calib, "factors": factors, "coefs": coefs, "aux": aux, "chosen": chosen, "home_rate": home_rate, "n_train": int(trf.sum()),
       "models": models, "rsc": rsc, "pr": pr, "r_nb": r_nb, "RCOLS": RCOLS}
with open(os.path.join(DATA, "model_out.pkl"), "wb") as fh:
    pickle.dump(out, fh)
print(json.dumps({"valid": valid, "wf": wf, "calib": calib}, indent=0)[:3000])
for r in factors: print(f"{r['factor']:40s} alone {r['alone_gain']*1000:6.2f} drop {r['drop_cost']*1000:6.2f}")
