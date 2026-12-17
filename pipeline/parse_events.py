"""Parse Retrosheet event files into plate-appearance and game tables.

Usage: python -I parse_events.py <raw_dir> <out_dir>
Outputs: pa.parquet (one row per completed plate appearance),
         games_ev.parquet (one row per game: info records, starters, lineups),
         rosters.parquet (player handedness by season).
"""
import sys, os, re, glob
import pandas as pd

RAW, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)

PITCH_CHARS = set("BCFHIKLMOPQRSTUVXY")
NON_PA = re.compile(r"^(SB|CS|PO|POCS|WP|PB|BK|DI|OA|NP|FLE|OBA)")


def classify(ev):
    """Return the PA outcome class for a Retrosheet event string, or None if not a PA end."""
    e = ev.split(".")[0]
    base = e.split("/")[0]
    if base.startswith("NP") or NON_PA.match(base):
        return None
    if base.startswith("K"):
        return "K"
    if base.startswith("IW") or (base.startswith("I") and not base.startswith("IN")):
        return "IBB"
    if base.startswith("W"):
        return "BB"
    if base.startswith("HP"):
        return "HBP"
    if base.startswith("HR") or re.match(r"^H(\d|$)", base):
        return "HR"
    if base.startswith("DGR") or re.match(r"^D\d?", base) and not base.startswith("DI"):
        return "2B"
    if re.match(r"^T\d?", base):
        return "3B"
    if re.match(r"^S\d?", base) and not base.startswith("SB"):
        return "1B"
    if base.startswith("C"):  # catcher interference
        return "CI"
    if base.startswith("E"):
        return "ROE"
    if base.startswith("FC"):
        return "FC"
    if base[:1].isdigit():
        return "OUT"
    return None


def bb_type(ev):
    mods = ev.split(".")[0].split("/")[1:]
    for m in mods:
        m0 = m.rstrip("+-#!?")
        if m0.startswith(("G", "BG")) and not m0.startswith("GDP") and m0 not in ("GTP",):
            return "G"
        if m0.startswith(("L", "BL")):
            return "L"
        if m0.startswith(("P", "BP")):
            return "P"
        if m0.startswith("F") and not m0.startswith(("FL", "FO", "FINT")):
            return "F"
    for m in mods:
        if m.startswith(("GDP", "GTP")):
            return "G"
    return ""


def npitches(seq):
    return sum(1 for c in seq if c in PITCH_CHARS)


pa_rows, game_rows = [], []
files = sorted(glob.glob(os.path.join(RAW, "*.EV[AN]")))
for fn in files:
    with open(fn, encoding="latin-1") as f:
        lines = f.read().splitlines()
    g = None
    pit = {}

    def flush():
        if g is not None:
            game_rows.append(g)

    for ln in lines:
        p = ln.split(",")
        t = p[0]
        if t == "id":
            flush()
            g = {"gid": p[1], "lineup0": [], "lineup1": [], "sp0": None, "sp1": None, "dh": None}
            pit = {}
            pidx = 0
        elif g is None:
            continue
        elif t == "info":
            g[p[1]] = ",".join(p[2:])
        elif t == "start":
            pid, team, order, pos = p[1], int(p[3]), int(p[4]), int(p[5])
            if order > 0:
                g[f"lineup{team}"].append((order, pid, pos))
            if pos == 1:
                # fielding team for pitcher with team flag `team`
                pit[team] = pid
                g[f"sp{team}"] = pid
        elif t == "sub":
            pid, team, pos = p[1], int(p[3]), int(p[5])
            if pos == 1:
                pit[team] = pid
        elif t == "play":
            inning, bteam, batter, count, seq, ev = int(p[1]), int(p[2]), p[3], p[4], p[5], ",".join(p[6:])
            cls = classify(ev)
            if cls is None:
                continue
            fteam = 1 - bteam
            pitcher = pit.get(fteam)
            pa_rows.append((g["gid"], inning, bteam, batter, pitcher, pitcher == g.get(f"sp{fteam}"),
                            cls, bb_type(ev) if cls in ("OUT", "1B", "2B", "3B", "HR", "ROE", "FC") else "",
                            npitches(seq), "GDP" in ev))
    flush()

pa = pd.DataFrame(pa_rows, columns=["gid", "inning", "bat_home", "batter", "pitcher", "vs_starter",
                                    "cls", "bb", "pitches", "gdp"])
pa["date"] = pd.to_datetime(pa.gid.str[3:11], format="%Y%m%d")
pa.to_parquet(os.path.join(OUT, "pa.parquet"))

keep = ["gid", "visteam", "hometeam", "site", "date", "number", "gametype", "starttime", "daynight", "usedh",
        "umphome", "temp", "winddir", "windspeed", "fieldcond", "precip", "sky", "timeofgame", "attendance",
        "sp0", "sp1", "lineup0", "lineup1"]
gm = pd.DataFrame(game_rows)
for k in keep:
    if k not in gm:
        gm[k] = None
gm = gm[keep].copy()
for s in (0, 1):
    gm[f"lineup{s}"] = gm[f"lineup{s}"].apply(lambda L: [x[1] for x in sorted(L)])
gm.to_parquet(os.path.join(OUT, "games_ev.parquet"))

ros = []
for fn in sorted(glob.glob(os.path.join(RAW, "*.ROS"))):
    season = int(os.path.basename(fn)[3:7])
    with open(fn, encoding="latin-1") as f:
        for ln in f:
            p = ln.strip().split(",")
            if len(p) >= 7:
                ros.append((season, p[0], f"{p[2]} {p[1]}", p[3], p[4], p[5], p[6]))
ros = pd.DataFrame(ros, columns=["season", "pid", "name", "bats", "throws", "team", "pos"]).drop_duplicates(["season", "pid", "team"])
ros.to_parquet(os.path.join(OUT, "rosters.parquet"))
print(len(pa), "PAs", len(gm), "games", len(ros), "roster rows")
print(pa.cls.value_counts())
