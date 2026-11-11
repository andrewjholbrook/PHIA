"""05_tables.py -- SI tables (LaTeX, booktabs).

tex/tab_skill.tex        skill by model and horizon over the analysis period: MALE, WIS relative to persistence, 80 % coverage (static / adaptive)
tex/tab_plants.tex       the plants: county, population, samples, weeks, outcomes of the two-week forecast
tex/tab_windows.tex      the Los Angeles County plants week by week, two weeks before the World Cup to the end of the Paralympic weeks
tex/tab_sensitivity.tex  outcomes under the threshold rules: preceding year (the paper), preceding quarter, fixed 2023-2024, and the escalation rule
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from common import load_config, PROCESSED, TEX, provenance, fmt_day_short
from level_engine import MODELS, MODEL_NAMES, COMBOS, COMBO_NAMES, DISPLAY_ORDER

cfg = load_config(); S = cfg["source"]; P = cfg["period"]; B = cfg["decision_bands"]
sk = pd.read_csv(PROCESSED / "skill.csv"); skp = pd.read_csv(PROCESSED / "skill_pmmov.csv")
pw = pd.read_csv(PROCESSED / "plant_weeks.csv"); plants = pd.read_csv(PROCESSED / "plants.csv"); summ = json.load(open(PROCESSED / "summary.json"))
def esc(s): return str(s).replace("&", "\\&").replace("%", "\\%")

# skill
def row(model, name):
    out = [name]
    for h in [1, 2, 3]:
        r = sk[(sk.model == model) & (sk.h == h)].iloc[0]
        out += [f"{r.MALE:.2f}", f"{r.relWIS:.2f}" if model != "M1" else "--", f"{100*r['cov']:.0f} / {100*r.cov_aci:.0f}" if not np.isnan(r.cov_aci) else f"{100*r['cov']:.0f}"]
    return out
L = ["\\begin{tabular}{@{}lrrrrrrrrr@{}}", "\\toprule", " & \\multicolumn{3}{c}{1 week} & \\multicolumn{3}{c}{2 weeks} & \\multicolumn{3}{c}{3 weeks} \\\\",
     "\\cmidrule(lr){2-4}\\cmidrule(lr){5-7}\\cmidrule(lr){8-10}", "Model & MALE & rel. WIS & cov. & MALE & rel. WIS & cov. & MALE & rel. WIS & cov. \\\\", "\\midrule"]
for m in DISPLAY_ORDER:
    L.append(" & ".join(row(m, f"{m} {esc(MODEL_NAMES[m])}")) + " \\\\")
    if m in ("M17", "M10", "M22"): L.append("\\addlinespace[2pt]")
L.append("\\midrule")
for c in COMBOS: L.append(" & ".join(row(c, esc(COMBO_NAMES[c]))) + " \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_skill.tex", "w").write("\n".join(L))

# plants
sc = pw[pw.filled == 0]
L = ["\\begin{tabular}{@{}llrrrrrrrrr@{}}", "\\toprule", "Plant & County & served & samples & weeks & $\\geq$VERIFY & ACT & flags & hits & false & misses \\\\", "\\midrule"]
for k in ["hyperion", "jwpcp", "pointloma", "ontario", "riverside", "indio"]:
    r = plants[plants.plant == k].iloc[0]; x = sc[sc.plant == k]; oc = x.outcome.value_counts()
    L.append(f"{esc(r['name'])} & {r.county} & {r.population/1e6:.2f} M & {r.samples} & {len(x)} & {int((x.band_obs != 'ROUTINE').sum())} & {int((x.band_obs == 'ACT').sum())} & {int((x.band_fc != 'ROUTINE').sum())} & {oc.get('hit', 0)} & {oc.get('false', 0)} & {oc.get('miss', 0)} \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_plants.tex", "w").write("\n".join(L))

# LA plants week by week over the summer windows
w0 = (pd.Timestamp(P["world_cup"][0]) - pd.Timedelta(days=14)).strftime("%Y-%m-%d"); w1 = (pd.Timestamp(P["paralympic_2026"][1]) + pd.Timedelta(days=7)).strftime("%Y-%m-%d")
def win_of(w):
    tags = []
    if P["world_cup"][0] <= w <= P["world_cup"][1]: tags.append("WC")
    if P["olympic_2026"][0] <= w <= P["olympic_2026"][1]: tags.append("Oly")
    if P["paralympic_2026"][0] <= w <= P["paralympic_2026"][1]: tags.append("Para")
    return ", ".join(tags) if tags else "--"
L = ["\\begin{tabular}{@{}llrrrrrrllll@{}}", "\\toprule", "Plant & Week of & window & forecast & 80\\% lo & 80\\% hi & observed & VERIFY thr. & ACT thr. & band fc & band obs & outcome \\\\", "\\midrule"]
for k in S["la_plants"]:
    x = pw[(pw.plant == k) & (pw.target >= w0) & (pw.target <= w1)].sort_values("target")
    for r in x.itertuples():
        L.append(f"{esc(S['plants'][k]['short'])} & {fmt_day_short(r.target)} & {win_of(r.target)} & {r.yhat/1e6:.1f} & {r.lo/1e6:.1f} & {r.hi/1e6:.1f} & {r.y_obs/1e6:.1f} & {r.thr_verify/1e6:.1f} & {r.thr_act/1e6:.1f} & {r.band_fc} & {r.band_obs} & {r.outcome} \\\\")
L += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_windows.tex", "w").write("\n".join(L))

# sensitivity
def rec(x, suffix):
    o = x["outcome" + suffix]; bo = x["band_obs" + suffix] if ("band_obs" + suffix) in x else x["band_obs"]
    return [int((bo != "ROUTINE").sum()), int((o == "hit").sum()), int((o == "false").sum()), int((o == "miss").sum())]
groups = [("All plants", sc), ("Los Angeles County plants", sc[sc.plant.isin(S["la_plants"])]), (S["plants"][S["focus_plant"]]["name"], sc[sc.plant == S["focus_plant"]])]
L = ["\\begin{tabular}{@{}llrrrr@{}}", "\\toprule", "Plants & Rule & weeks $\\geq$VERIFY & hits & false alarms & misses \\\\", "\\midrule"]
for gname, g in groups:
    for rname, suf in [(f"percentiles of the preceding {B['lookback_weeks']} weeks (the paper)", ""), (f"percentiles of the preceding {B['short_lookback_weeks']} weeks", "_short"),
                       ("percentiles of 2023--2024, held fixed", "_fixed"), ("preceding year, escalation rule (upper 80\\% bound raises the band)", "_esc")]:
        v = rec(g, suf); L.append(f"{esc(gname)} & {rname} & {v[0]} & {v[1]} & {v[2]} & {v[3]} \\\\")
    L.append("\\midrule")
L[-1] = "\\bottomrule"; L.append("\\end{tabular}")
open(TEX / "tab_sensitivity.tex", "w").write("\n".join(L))
print("tables written")
provenance("code/05_tables.py", ["tex/tab_skill.tex", "tex/tab_plants.tex", "tex/tab_windows.tex", "tex/tab_sensitivity.tex"])
