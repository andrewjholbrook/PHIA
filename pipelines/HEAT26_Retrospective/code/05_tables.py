"""05_tables.py -- SI tables for the heat chain and the joint flag (LaTeX, booktabs).

tex/tab_stations.tex    the stations: zones, sites assigned, distance, heat days, forecast flags, outcomes, NWS product days
tex/tab_skill.tex       skill by model and horizon over the analysis windows (MAE in F, MALE, coverage)
tex/tab_windows.tex     station-days by window (World Cup, Olympic, Paralympic): VERIFY, ACT, flags, products
tex/tab_products.tex    the NWS heat products of the summer that touched a station zone
tex/tab_events.tex      event days at or above VERIFY (heat or smoke) or flagged by the joint forecast
tex/tab_joint.tex       exposed site-days by window: heat, smoke, joint, compound, flags
tex/tab_games.tex       Olympic and Paralympic windows: venue-days by hazard
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from common import load_config, path, PROCESSED, TEX, provenance, fmt_day_short
from level_engine import MODELS, MODEL_NAMES, COMBOS, COMBO_NAMES, DISPLAY_ORDER

cfg = load_config(); hu = cfg["forecast"]["horizon_used"]
WINDOWS = cfg["period"]["analysis_windows"]
def in_win(d): return any(a <= d <= b for a, b in WINDOWS)
st = pd.read_csv(PROCESSED / "stations.csv"); sites = pd.read_csv(PROCESSED / "sites.csv"); ld = pd.read_csv(PROCESSED / "location_days.csv")
sd = pd.read_csv(PROCESSED / "site_days.csv"); evd = pd.read_csv(PROCESSED / "event_days.csv"); summ = json.load(open(PROCESSED / "summary.json"))
ev = pd.read_csv(PROCESSED / "nws_heat_events.csv")
def esc(s): return str(s).replace("&", "\\&").replace("%", "\\%")

ZREP = {"Los Angeles County Inland Coast including Downtown Los Angeles": "LA inland coast", "Los Angeles County Beaches": "LA beaches", "Los Angeles County San Gabriel Valley": "San Gabriel Valley",
        "Eastern San Fernando Valley": "E San Fernando Valley", "Western San Fernando Valley": "W San Fernando Valley", "Palos Verdes Hills": "Palos Verdes", "Orange County Inland": "Orange inland",
        "Orange County Coastal": "Orange coastal", "San Bernardino and Riverside County Valleys-The Inland Empire": "Inland Empire"}
zones_all = set(z for v in cfg["stations"]["zones"].values() for z in v)
# stations
rows = []
for s in st.itertuples():
    x = ld[ld.loc_id == s.station]; ss = sites[sites.station == s.station]
    rows.append([s.name, esc(", ".join(ZREP.get(z, z) for z in s.zones.split("; "))), len(ss), f"{ss.dist_km.median():.1f}" if len(ss) else "--", int((x.band_obs != "ROUTINE").sum()), int((x.band_obs == "ACT").sum()),
                 f"{x.y_obs.max():.0f}", int((x.band_fc != "ROUTINE").sum()), int((x.outcome == "hit").sum()), int((x.outcome == "false").sum()), int((x.outcome == "miss").sum()),
                 int((x.product_band != "ROUTINE").sum()), int((x.product_band == "ACT").sum())])
rows.sort(key=lambda r: -r[4])
L = ["\\begin{tabular}{@{}llrrrrrrrrrrr@{}}", "\\toprule",
     "Station & NWS zone & sites & km & $\\geq$VERIFY & ACT & max HI & flags & hits & false & miss & product days & warning days \\\\", "\\midrule"]
for r in rows: L.append(" & ".join(map(str, r)) + " \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_stations.tex", "w").write("\n".join(L))

# skill over the windows
fa = pd.read_csv(PROCESSED / "forecasts_all.csv.gz"); fa = fa[fa.target.notna() & fa.y_obs.notna()]; fa = fa[fa.target.astype(str).map(in_win)]
def row(model, name):
    out = [name]
    for h in [1, 2, 3]:
        r = fa[(fa.model == model) & (fa.h == h)]
        mae = np.mean(np.abs(r.yhat - r.y_obs)); male = np.mean(np.abs(np.log1p(r.yhat) - np.log1p(r.y_obs)))
        cov = np.mean((r.y_obs >= r.lo) & (r.y_obs <= r.hi)) * 100 if r.lo.notna().any() else np.nan
        rp = fa[(fa.model == "M1") & (fa.h == h)]
        relwis = r.wis_log.mean() / rp.wis_log.mean() if model != "M1" and r.wis_log.notna().any() else np.nan
        out += [f"{mae:.2f}", f"{male:.3f}", f"{relwis:.2f}" if not np.isnan(relwis) else "--", f"{cov:.0f}" if not np.isnan(cov) else "--"]
    return out
L = ["\\begin{tabular}{@{}lrrrrrrrrrrrr@{}}", "\\toprule", " & \\multicolumn{4}{c}{1 day} & \\multicolumn{4}{c}{2 days} & \\multicolumn{4}{c}{3 days} \\\\",
     "\\cmidrule(lr){2-5}\\cmidrule(lr){6-9}\\cmidrule(lr){10-13}", "Model & MAE & MALE & rel. WIS & cov. & MAE & MALE & rel. WIS & cov. & MAE & MALE & rel. WIS & cov. \\\\", "\\midrule"]
for m in DISPLAY_ORDER:
    L.append(" & ".join(row(m, f"{m} {esc(MODEL_NAMES[m])}")) + " \\\\")
    if m in ("M17", "M10", "M22"): L.append("\\addlinespace[2pt]")
L.append("\\midrule")
for c in COMBOS: L.append(" & ".join(row(c, esc(COMBO_NAMES[c]))) + " \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_skill.tex", "w").write("\n".join(L))

# by window
wins = [("World Cup, 11 June--19 July", cfg["period"]["world_cup"]), ("Olympic dates, 14--30 July", cfg["period"]["games_window_2026"]), ("Paralympic dates, 15--27 August", cfg["period"]["paralympic_window_2026"]), ("All analysis days", None)]
L = ["\\begin{tabular}{@{}lrrrrrrrrr@{}}", "\\toprule", "Window & station-days & $\\geq$VERIFY & ACT & days with heat & max HI & flags & hits & misses & product days \\\\", "\\midrule"]
for name, w in wins:
    x = ld if w is None else ld[(ld.target >= w[0]) & (ld.target <= w[1])]
    L.append(f"{name} & {len(x)} & {int((x.band_obs != 'ROUTINE').sum())} & {int((x.band_obs == 'ACT').sum())} & {x[x.band_obs != 'ROUTINE'].target.nunique()} of {x.target.nunique()} & {x.y_obs.max():.0f} & {int((x.band_fc != 'ROUTINE').sum())} & {int((x.outcome == 'hit').sum())} & {int((x.outcome == 'miss').sum())} & {int((x.product_band != 'ROUTINE').sum())} \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_windows.tex", "w").write("\n".join(L))

# NWS products of the summer touching a station zone
e = ev[(ev.issue >= "2026-06-01") & (ev.issue < "2026-09-01")].copy()
e = e[e.zones.apply(lambda z: bool(set(z.split("; ")) & zones_all))].sort_values("issue")
names = {"HT.Y": "Heat Advisory", "XH.A": "Extreme Heat Watch", "XH.W": "Extreme Heat Warning"}
def zshort(z):
    zz = [x for x in z.split("; ") if x in zones_all]
    return esc(", ".join(ZREP.get(x, x) for x in zz))
off = cfg["period"]["timezone_offset_hours"]
def loc(ts):  # UTC timestamp string -> local (PDT) "d Mon HH:MM"
    t = pd.Timestamp(ts) + pd.Timedelta(hours=off)
    return f"{fmt_day_short(str(t.date()))} {t.strftime('%H:%M')}"
L = ["\\begin{tabular}{@{}lllllp{7.2cm}@{}}", "\\toprule", "Office & Product & Issued (PDT) & In effect from & Until & Station zones named \\\\", "\\midrule"]
for r in e.itertuples():
    L.append(f"{r.wfo} & {names[r.code]} & {loc(r.product_issue)} & {loc(r.issue)} & {loc(r.expire)} & {zshort(r.zones)} \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_products.tex", "w").write("\n".join(L))

# events at or above VERIFY or flagged
x = evd[(evd.joint_obs != "ROUTINE") | (evd.joint_fc != "ROUTINE") | (evd.product_band != "ROUTINE")].sort_values(["date", "site_name"])
L = ["\\begin{tabular}{@{}llllrrllll@{}}", "\\toprule", "Date & Site & Event & Station & HI max & HI 17--22h & heat fc / obs & smoke fc / obs & NWS product & joint outcome \\\\", "\\midrule"]
for r in x.itertuples():
    L.append(f"{fmt_day_short(r.date)} & {esc(r.site_name)} & {esc(r.kind)} & {r.station} & {r.hi_obs:.0f} & {('%.0f' % r.hi_eve) if not np.isnan(r.hi_eve) else '--'} & {r.heat_fc} / {r.heat_obs} & {r.smoke_fc} / {r.smoke_obs} & {r.product_band if r.product_band != 'ROUTINE' else '--'} & {r.outcome_joint} \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_events.tex", "w").write("\n".join(L))

# joint by window (exposed sites)
ex = sd[sd.exposed == 1]
L = ["\\begin{tabular}{@{}lrrrrrrrrr@{}}", "\\toprule", "Window & site-days & heat $\\geq$VERIFY & smoke $\\geq$VERIFY & either & both & joint flags & hits & false & misses \\\\", "\\midrule"]
for name, w in wins:
    y = ex if w is None else ex[(ex.target >= w[0]) & (ex.target <= w[1])]
    L.append(f"{name} & {len(y)} & {int((y.heat_obs != 'ROUTINE').sum())} & {int((y.smoke_obs != 'ROUTINE').sum())} & {int((y.joint_obs != 'ROUTINE').sum())} & {int(y.compound.sum())} & {int((y.joint_fc != 'ROUTINE').sum())} & {int((y.outcome_joint == 'hit').sum())} & {int((y.outcome_joint == 'false').sum())} & {int((y.outcome_joint == 'miss').sum())} \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_joint.tex", "w").write("\n".join(L))

# games windows
g = summ["games"]
L = ["\\begin{tabular}{@{}lrr@{}}", "\\toprule", " & Olympic dates (14--30 July) & Paralympic dates (15--27 August) \\\\", "\\midrule"]
for lab, key in [("Venues (outdoor or covered)", "venues"), ("Venue-days", "venue_days"), ("Venue-days with heat index $\\geq$ 90 at the nearest station", "heat_obs"), ("\\quad of which $\\geq$ 103", "heat_act"),
                 ("Venues with at least one such day", "venues_with_heat"), ("Days with at least one such venue", "days_with_heat"), ("Venue-days flagged by the two-day heat forecast", "heat_fc"),
                 ("Venue-days under an NWS heat product", "heat_product"), ("Venue-days with smoke $\\geq$ sensitive groups", "smoke_obs"), ("Venue-days with both hazards", "compound"), ("Maximum heat index at a venue's station", "max_hi")]:
    fo = lambda v: f"{v:.0f}" if isinstance(v, float) else str(v)
    L.append(f"{lab} & {fo(g['olympic'][key])} & {fo(g['paralympic'][key])} \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_games.tex", "w").write("\n".join(L))
print("tables written:", len(x), "event rows;", len(e), "products")
provenance("code/05_tables.py", [f"tex/{f}" for f in ["tab_stations.tex", "tab_skill.tex", "tab_windows.tex", "tab_products.tex", "tab_events.tex", "tab_joint.tex", "tab_games.tex"]])
