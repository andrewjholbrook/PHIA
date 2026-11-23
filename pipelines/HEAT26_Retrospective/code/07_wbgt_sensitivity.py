"""07_wbgt_sensitivity.py -- sensitivity analysis: the summer read in an estimated wet-bulb globe temperature (WBGT).

The chain's bands are heat-index categories, from airport observations, for a person in the shade. Guidance for outdoor
work and for sport is written in the WBGT, which adds radiant heat and air movement. The station files hold neither, so
this step brackets the WBGT under stated assumptions and counts how the two readings of the same day differ:

  full shade   0.7 Tw + 0.3 Ta, with the psychrometric wet bulb and a globe at air temperature: no sun, and no
               assumption about wind. The lower bound.
  sun          the heat-balance model of Liljegren et al. (2008) (code/wbgt.py) under a cloudless sky (Haurwitz clear-sky
               irradiance at the station's position and the observation's time) with an assumed wind at 2 m (config.yaml,
               `wbgt`: 2 m/s, with 1 and 4 m/s as its range). The upper bound for the sun: cloud lowers it.

Inputs   data/processed/hourly.csv, daily.csv, location_days.csv, site_days.csv; data/external/wbgt_reference.csv
Outputs  data/processed/wbgt_daily.csv           station x day: the daily maximum of each estimate and the hour of the maxima
         data/processed/wbgt_location_days.csv   the station-days of the analysis windows, the heat-index band beside the estimates
         data/processed/wbgt_summary.json, tex/numbers_wbgt.tex (macros \\heatwbgt...), tex/tab_wbgt.tex, figures/heat_wbgt.pdf
Rules    The daily maximum is taken over the local day's observations on the days that 01_build_series.py accepted (at
         least six observations between 10:00 and 20:00); the other days are interpolated, as the heat index is. Counts
         are of daily maxima, rounded to 0.1 C, at or above a level. Before anything else, code/wbgt.py must reproduce the
         reference values (computed with the reference program, WBGT version 1.1) within the configured tolerance.
"""
from __future__ import annotations
import json
import math
import pathlib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
import wbgt as W
from common import load_config, path, PROCESSED, TEX, FIGURES, fmt_day, provenance

cfg = load_config(); C = cfg["wbgt"]; B = cfg["decision_bands"]; S = cfg["stations"]; off = cfg["period"]["timezone_offset_hours"]
WIND = C["wind_ms"]; P0 = C["pressure_mb"]; LEVELS = C["levels_c"]; MAIN = C["level_main_c"]
assert MAIN in LEVELS and len(LEVELS) == 3

# ---------------- the check of code/wbgt.py against the reference program ---------------------------------------------
ref = pd.read_csv(path(C["reference"]))
cza, dist = W.solar_position(pd.to_datetime(ref.utc).values, ref.lat.values, ref.lon.values)
sol, fdir = W.solar_parameters(ref.solar_wm2.values, cza, dist)
rw, rtg, rtn, rtp = W.wbgt(ref.tair_c.values, ref.relhum_pct.values, ref.speed_ms.values, sol, fdir, cza, ref.pres_mb.values)
ref_diff = {"cza": float(np.abs(cza - ref.cza).max()), "fdir": float(np.abs(fdir - ref.fdir).max()), "tg": float(np.abs(rtg - ref.tg_c).max()),
            "tnwb": float(np.abs(rtn - ref.tnwb_c).max()), "tpsy": float(np.abs(rtp - ref.tpsy_c).max()), "wbgt": float(np.abs(rw - ref.wbgt_c).max())}
print("reference check:", len(ref), "cases; largest differences", {k: round(v, 5) for k, v in ref_diff.items()})
assert max(ref_diff["tg"], ref_diff["tnwb"], ref_diff["tpsy"], ref_diff["wbgt"]) <= C["reference_tolerance_c"] and ref_diff["cza"] < 1e-6 and ref_diff["fdir"] < 1e-6, \
    "code/wbgt.py does not reproduce the reference values"

# ---------------- hourly estimates ------------------------------------------------------------------------------------
h = pd.read_csv(PROCESSED / "hourly.csv", parse_dates=["valid_utc", "local"])
h = h[h.tmpf.notna() & h.rh_used.notna()].reset_index(drop=True)
ta = (h.tmpf.values - 32.0) * 5.0 / 9.0; rh = h.rh_used.values
cza, dist = W.solar_position(h.valid_utc.values, h.lat.values, h.lon.values)
ghi = W.clear_sky_ghi(cza, *C["clear_sky"])
sol, fdir = W.solar_parameters(ghi, cza, dist)
h["cza"] = cza; h["ghi_clear"] = sol
h["shade"] = W.wbgt_shade(ta, rh, P0)[0]
for k, v in WIND.items():
    h[f"sun_{k}"] = W.wbgt(ta, rh, v, sol, fdir, cza, P0)[0]
h["sun_central_lowp"] = W.wbgt(ta, rh, WIND["central"], sol, fdir, cza, C["pressure_check_mb"])[0]
h["shade_lowp"] = W.wbgt_shade(ta, rh, C["pressure_check_mb"])[0]
EST = ["shade", "sun_high", "sun_central", "sun_low"]                    # in rising order
ALLCOLS = EST + ["sun_central_lowp", "shade_lowp"]
assert h[ALLCOLS].notna().all().all()
h["date"] = h.local.dt.date.astype(str); h["hour"] = h.local.dt.hour + h.local.dt.minute / 60.0

# ---------------- daily maxima, on the days the heat index accepted ---------------------------------------------------
daily = pd.read_csv(PROCESSED / "daily.csv")
g = h.groupby(["station", "date"])
mx = g[ALLCOLS].max().reset_index()
at = h.loc[g["sun_central"].idxmax(), ["station", "date", "hour", "ghi_clear"]].rename(columns={"hour": "hour_sun", "ghi_clear": "ghi_at_max"})
ath = h.loc[g["hi"].idxmax(), ["station", "date", "hour"]].rename(columns={"hour": "hour_hi"})
d = daily[["station", "date", "hi_max", "qc_ok", "filled"]].merge(mx, on=["station", "date"], how="left").merge(at, on=["station", "date"], how="left").merge(ath, on=["station", "date"], how="left")
d.loc[d.qc_ok == 0, ALLCOLS + ["hour_sun", "ghi_at_max", "hour_hi"]] = np.nan
for sid in S["ids"]:
    m_ = d.station == sid
    for c in ALLCOLS:
        d.loc[m_, c] = d.loc[m_, c].interpolate(limit_direction="both").values
d[ALLCOLS] = d[ALLCOLS].round(1); d[["hour_sun", "hour_hi"]] = d[["hour_sun", "hour_hi"]].round(2); d["ghi_at_max"] = d["ghi_at_max"].round(0)
d.to_csv(PROCESSED / "wbgt_daily.csv", index=False)

# ---------------- the station-days of the analysis windows ------------------------------------------------------------
ld = pd.read_csv(PROCESSED / "location_days.csv")[["loc_id", "target", "name", "y_obs", "band_obs", "band_fc", "product_band"]]
x = ld.merge(d.drop(columns=["hi_max"]), left_on=["loc_id", "target"], right_on=["station", "date"], how="left").drop(columns=["station", "date"])
assert len(x) == len(ld) and x[EST].notna().all().all()
x.to_csv(PROCESSED / "wbgt_location_days.csv", index=False)
n = len(x); routine = x.band_obs == "ROUTINE"; hot = ~routine
def at_or_above(frame, col, level): return int((frame[col] >= level).sum())
counts = {c: {str(L): at_or_above(x, c, L) for L in LEVELS} for c in EST}
days = {c: int(x[x[c] >= MAIN].target.nunique()) for c in EST}
imax = x.sun_central.idxmax(); smax = x.shade.idxmax()
valid = x[x.qc_ok == 1]
venues = pd.read_csv(PROCESSED / "site_days.csv")
venues = venues[(venues.kind == "LA28 venue") & (venues.exposed == 1)].merge(d[["station", "date"] + EST], left_on=["station", "target"], right_on=["station", "date"], how="left")
def window(frame, key): w0, w1 = cfg["period"][key]; return frame[(frame.target >= w0) & (frame.target <= w1)]
oly = window(venues, "games_window_2026"); par = window(venues[venues.paralympic.fillna("") != ""], "paralympic_window_2026")
rank = lambda s: s.rank().values
SUM = dict(
    n_station_days=n, n_days=int(x.target.nunique()), wind=WIND, pressure_mb=P0, levels_c=LEVELS, level_main_c=MAIN,
    reference_cases=len(ref), reference_max_abs_diff=ref_diff,
    counts=counts, days_at_main=days,
    median={c: float(x[c].median()) for c in EST}, maximum={c: float(x[c].max()) for c in EST},
    sun_max=dict(value=float(x.sun_central[imax]), station=str(x.name[imax]), day=str(x.target[imax]), heat_index=float(x.y_obs[imax])),
    shade_max=dict(value=float(x.shade[smax]), station=str(x.name[smax]), day=str(x.target[smax])),
    sun_minus_shade=dict(median=float((x.sun_central - x.shade).median()), min=float((x.sun_central - x.shade).min()), max=float((x.sun_central - x.shade).max())),
    low_wind_delta=dict(median=float((x.sun_low - x.sun_central).median()), max=float((x.sun_low - x.sun_central).max())),
    high_wind_delta=dict(median=float((x.sun_central - x.sun_high).median()), max=float((x.sun_central - x.sun_high).max())),
    wind_span_median=float((x.sun_low - x.sun_high).median()),
    pressure_delta_max=float(max((x.sun_central - x.sun_central_lowp).abs().max(), (x.shade - x.shade_lowp).abs().max())),
    n_routine=int(routine.sum()), n_verify=int(hot.sum()),
    routine={c: {str(L): at_or_above(x[routine], c, L) for L in LEVELS} for c in EST},
    verify={c: {str(L): at_or_above(x[hot], c, L) for L in LEVELS} for c in EST},
    verify_below_main_sun=int((x[hot].sun_central < MAIN).sum()),
    rank_corr_sun=float(np.corrcoef(rank(x.y_obs), rank(x.sun_central))[0, 1]), rank_corr_shade=float(np.corrcoef(rank(x.y_obs), rank(x.shade))[0, 1]),
    hour_sun_median=float(valid.hour_sun.median()), hour_hi_median=float(valid.hour_hi.median()), ghi_at_max_median=float(valid.ghi_at_max.median()),
    product_days_at_main_sun=int(((x.sun_central >= MAIN) & (x.product_band != "ROUTINE")).sum()),
    olympic=dict(venue_days=len(oly), **{c: {str(L): at_or_above(oly, c, L) for L in LEVELS} for c in EST}),
    paralympic=dict(venue_days=len(par), **{c: {str(L): at_or_above(par, c, L) for L in LEVELS} for c in EST}),
    filled_station_days=int((x.qc_ok == 0).sum()),
)
json.dump(SUM, open(PROCESSED / "wbgt_summary.json", "w"), indent=1)
print(json.dumps(SUM, indent=1))

# ---------------- macros ----------------------------------------------------------------------------------------------
def m(name, val): return f"\\newcommand{{\\heatwbgt{name}}}{{{val}}}\n"
def num(v, nd=0): return f"{v:,.{nd}f}" if nd else f"{int(round(v)):,}"
def hhmm(v): return f"{int(v):d}:{int(round((v - int(v)) * 60)):02d}"
LET = ["A", "B", "C"]                                                    # the three levels, in rising order
LAB = {"shade": "Shade", "sun_high": "SunHighWind", "sun_central": "Sun", "sun_low": "SunLowWind"}
out = ["% written by code/07_wbgt_sensitivity.py\n"]
for L, a in zip(LEVELS, LET): out.append(m("Level" + a, L))
out.append(m("LevelMain", MAIN))
for k, v in WIND.items(): out.append(m("Wind" + k.capitalize(), f"{v:g}"))
out.append(m("Pressure", f"{P0:,.0f}")); out.append(m("PressureCheck", f"{C['pressure_check_mb']:,.0f}"))
out.append(m("N", num(n))); out.append(m("NDays", SUM["n_days"]))
for c in EST:
    for L, a in zip(LEVELS, LET):
        out.append(m(LAB[c] + a, num(counts[c][str(L)]))); out.append(m(LAB[c] + "Share" + a, num(100 * counts[c][str(L)] / n)))
    out.append(m(LAB[c] + "Median", num(SUM["median"][c], 1))); out.append(m(LAB[c] + "Max", num(SUM["maximum"][c], 1)))
    out.append(m(LAB[c] + "Days", days[c]))
out.append(m("SunMaxStation", SUM["sun_max"]["station"])); out.append(m("SunMaxDay", fmt_day(SUM["sun_max"]["day"]))); out.append(m("SunMaxHI", num(SUM["sun_max"]["heat_index"])))
out.append(m("ShadeMaxStation", SUM["shade_max"]["station"])); out.append(m("ShadeMaxDay", fmt_day(SUM["shade_max"]["day"])))
out.append(m("SunMinusShadeMedian", num(SUM["sun_minus_shade"]["median"], 1))); out.append(m("SunMinusShadeMin", num(SUM["sun_minus_shade"]["min"], 1)))
out.append(m("SunMinusShadeMax", num(SUM["sun_minus_shade"]["max"], 1)))
out.append(m("LowWindDelta", num(SUM["low_wind_delta"]["median"], 1))); out.append(m("HighWindDelta", num(SUM["high_wind_delta"]["median"], 1)))
out.append(m("WindSpan", num(SUM["wind_span_median"], 1)))
out.append(m("PressureDeltaMax", num(math.ceil(SUM["pressure_delta_max"] * 10 - 1e-9) / 10, 1)))
out.append(m("NRoutine", num(SUM["n_routine"]))); out.append(m("NVerify", num(SUM["n_verify"])))
for c in EST:
    for L, a in zip(LEVELS, LET):
        out.append(m("Routine" + LAB[c] + a, num(SUM["routine"][c][str(L)]))); out.append(m("Verify" + LAB[c] + a, num(SUM["verify"][c][str(L)])))
out.append(m("RoutineSunShareB", num(100 * SUM["routine"]["sun_central"][str(MAIN)] / SUM["n_routine"])))
out.append(m("VerifyBelowSun", num(SUM["verify_below_main_sun"])))
# word forms for the text: "all" when every heat-index day reached the main level in the sun; "none" for a count of zero
WORDS = ["none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
def word(v): return WORDS[v] if 0 <= v < len(WORDS) else f"{v:,}"
out.append(m("VerifySunBAll", "all" if SUM["verify"]["sun_central"][str(MAIN)] == SUM["n_verify"] else num(SUM["verify"]["sun_central"][str(MAIN)])))
out.append(m("GamesShadeBWord", word(SUM["olympic"]["shade"][str(MAIN)] + SUM["paralympic"]["shade"][str(MAIN)])))
out.append(m("RankCorrSun", num(SUM["rank_corr_sun"], 2))); out.append(m("RankCorrShade", num(SUM["rank_corr_shade"], 2)))
out.append(m("HourSun", hhmm(SUM["hour_sun_median"]))); out.append(m("HourHI", hhmm(SUM["hour_hi_median"]))); out.append(m("GhiAtMax", num(SUM["ghi_at_max_median"])))
for key, W_ in [("olympic", "Olympic"), ("paralympic", "Paralympic")]:
    out.append(m(W_ + "VenueDays", num(SUM[key]["venue_days"])))
    for c in ["shade", "sun_central"]:
        for L, a in zip(LEVELS, LET): out.append(m(W_ + LAB[c] + a, num(SUM[key][c][str(L)])))
    out.append(m(W_ + "SunShareB", num(100 * SUM[key]["sun_central"][str(MAIN)] / SUM[key]["venue_days"])))
out.append(m("RefN", num(len(ref)))); out.append(m("RefMaxDiff", num(math.ceil(ref_diff["wbgt"] * 100 - 1e-9) / 100, 2)))
out.append(m("Filled", SUM["filled_station_days"]))
open(TEX / "numbers_wbgt.tex", "w").write("".join(out))

# ---------------- table -----------------------------------------------------------------------------------------------
NAMES = {"shade": "full shade", "sun_high": f"sun, wind {WIND['high']:g} m/s", "sun_central": f"sun, wind {WIND['central']:g} m/s", "sun_low": f"sun, wind {WIND['low']:g} m/s"}
def trow(label, frame, c):
    return f"\\quad {label} & " + " & ".join(str(at_or_above(frame, c, L)) for L in LEVELS) + f" & {frame[c].median():.1f} & {frame[c].max():.1f} \\\\"
T = ["\\begin{tabular}{@{}lrrrrr@{}}", "\\toprule",
     " & \\multicolumn{3}{c}{daily maximum at or above} & & \\\\", "\\cmidrule(lr){2-4}",
     " & " + " & ".join(f"{L}$^\\circ$C" for L in LEVELS) + " & median & maximum \\\\", "\\midrule",
     f"All station-days ({n:,}) & & & & & \\\\"]
for c in EST: T.append(trow(NAMES[c], x, c))
for lab, fr in [(f"Heat index below {B['verify']}$^\\circ$F ({int(routine.sum()):,})", x[routine]), (f"Heat index {B['verify']}$^\\circ$F or more ({int(hot.sum()):,})", x[hot]),
                (f"Olympic dates, venue-days ({len(oly):,})", oly), (f"Paralympic dates, venue-days ({len(par):,})", par)]:
    T += ["\\addlinespace[2pt]", f"{lab} & & & & & \\\\"]
    for c in ["shade", "sun_central"]: T.append(trow(NAMES[c], fr, c))
T += ["\\bottomrule", "\\end{tabular}"]
open(TEX / "tab_wbgt.tex", "w").write("\n".join(T) + "\n")

# ---------------- figure ----------------------------------------------------------------------------------------------
_fm = font_manager.fontManager
_fm.ttflist = [f for f in _fm.ttflist if f.name != "Latin Modern Sans"]
for f in ["lmsans9-regular.otf", "lmsans10-bold.otf", "lmsans9-oblique.otf"]:
    for dd in [pathlib.Path(__file__).resolve().parents[2] / "_shared" / "fonts", pathlib.Path("/usr/share/texmf/fonts/opentype/public/lm")]:
        if (dd / f).exists():
            _fm.addfont(str(dd / f)); break
    else:
        print(f"WARNING: {f} not found; the figure will fall back to another font")
plt.rcParams.update({"figure.dpi": 100, "text.hinting": "no_hinting", "font.family": "Latin Modern Sans", "font.size": 7, "axes.labelsize": 7, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
                     "legend.fontsize": 6.5, "pdf.fonttype": 42, "axes.linewidth": 0.5, "xtick.major.width": 0.5, "ytick.major.width": 0.5,
                     "xtick.major.size": 2, "ytick.major.size": 2, "lines.linewidth": 0.8})
UCLA_BLUE, PALE_GOLD, GREY = "#2774AE", "#FFD466", "#8E99A4"      # no transparency: thin transparent lines render grey in some viewers
fig, ax = plt.subplots(figsize=(4.6, 3.3), gridspec_kw=dict(left=0.105, right=0.985, bottom=0.12, top=0.975))
xs = x.sort_values("y_obs")
ax.vlines(xs.y_obs, xs.sun_high, xs.sun_low, color=PALE_GOLD, lw=0.5, zorder=1)
ax.scatter(xs.y_obs, xs.shade, s=5, facecolor="none", edgecolor=GREY, lw=0.4, zorder=2)
ax.scatter(xs.y_obs, xs.sun_central, s=5, color=UCLA_BLUE, lw=0, zorder=3)
x0, x1 = math.floor(x.y_obs.min() - 1), math.ceil(x.y_obs.max() + 1.5); y0, y1 = math.floor(x.shade.min() - 0.5), math.ceil(x.sun_low.max() + 0.6)
for L in LEVELS: ax.axhline(L, color="#444444", lw=0.5 if L != MAIN else 0.8, ls=(0, (4, 2)) if L != MAIN else "-", zorder=0)
for v, lab in [(B["verify"], "VERIFY"), (B["act"], "ACT")]:
    ax.axvline(v, color="#C8321E", lw=0.6, zorder=0); ax.text(v + 0.25, y0 + 0.25, lab, color="#C8321E", fontsize=6, rotation=90, va="bottom", ha="left")
ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
ax.set_xlabel("daily maximum heat index at the station ($^\\circ$F)"); ax.set_ylabel("estimated daily maximum WBGT ($^\\circ$C)")
ax.set_yticks(sorted(set(range(int(math.ceil(y0 / 5.0) * 5), y1 + 1, 5)) | set(LEVELS)))
ax.legend(handles=[Line2D([], [], marker="o", ls="", ms=3, color=UCLA_BLUE, label=f"sun, cloudless sky, wind {WIND['central']:g} m/s"),
                   Line2D([], [], color=PALE_GOLD, lw=1.2, label=f"sun, wind {WIND['high']:g} to {WIND['low']:g} m/s"),
                   Line2D([], [], marker="o", ls="", ms=3, markerfacecolor="none", markeredgecolor=GREY, markeredgewidth=0.5, label="full shade")],
          frameon=False, loc="lower right", handlelength=1.6, borderaxespad=0.6)
fig.savefig(FIGURES / "heat_wbgt.pdf"); plt.close(fig)
provenance("code/07_wbgt_sensitivity.py", ["data/processed/wbgt_daily.csv", "data/processed/wbgt_location_days.csv", "data/processed/wbgt_summary.json",
                                           "tex/numbers_wbgt.tex", "tex/tab_wbgt.tex", "figures/heat_wbgt.pdf"])
