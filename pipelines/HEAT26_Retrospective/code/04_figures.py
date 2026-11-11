"""04_figures.py -- the joint heat-and-smoke figure (two panels at final size, no titles) and the SI figures.

figures/heat_map.pdf        (a) sites filled by the highest heat band at their station over the analysis windows, edged by the
                                highest smoke band at their cell; the stations; the summer maximum of the daily PM2.5 AQI grid behind
figures/heat_timeline.pdf   (b) the summer by station group and day: heat category (upper half) and smoke category (lower half), each
                                half marked with the two-day forecast's outcome (hit, false alarm, miss); NWS heat products, AQMD advisories,
                                events, windows; at the right, station-days by outcome for the forecast and for the NWS products
figures/heat_skill.pdf      SI: mean absolute error (F) by model and horizon over the analysis windows; champion shares
figures/heat_examples.pdf   SI: four stations, observed daily maximum heat index vs the decision forecast two days ahead, with the NWS products
figures/heat_games_window.pdf SI: exposed venues x Olympic and Paralympic dates, heat index at the nearest station
Type is 6.5-7 pt Latin Modern Sans, lines >= 0.5 pt, vector throughout.
"""
from __future__ import annotations
import datetime as dt
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pathlib
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle, Polygon, PathPatch, Patch
from matplotlib.path import Path as MPath
from matplotlib.lines import Line2D
from common import load_config, path, smoke, PROCESSED, FIGURES, EXTERNAL, provenance, band_of, BAND_RANK, RANK_BAND, fmt_day_short

cfg = load_config(); B = cfg["decision_bands"]
# Latin Modern Sans, pinned by file. The family ships in several optical sizes under one family name, and which of them
# matplotlib selects by name depends on the order of the machine's font cache (the figures of October 2026 came out in the
# 9 pt regular on one machine and would come out in the 8 pt on another, wide enough to clip a legend). The three faces of
# the published figures are therefore loaded from ../_shared/fonts (or from TeX Live), and every other face of the family
# is dropped from this process's font list.
_fm = font_manager.fontManager
_fm.ttflist = [f for f in _fm.ttflist if f.name != "Latin Modern Sans"]
for f in ["lmsans9-regular.otf", "lmsans10-bold.otf", "lmsans9-oblique.otf"]:
    for d in [pathlib.Path(__file__).resolve().parents[2] / "_shared" / "fonts", pathlib.Path("/usr/share/texmf/fonts/opentype/public/lm")]:
        if (d / f).exists():
            _fm.addfont(str(d / f)); break
    else:
        print(f"WARNING: {f} not found; the figures will fall back to another font and will not match the published ones")
# figure.dpi and text.hinting are set here because a machine's matplotlibrc may change them (the first sets the resolution of the
# colour-bar image inside the vector figures, the second the rasterised type of the PNG copies)
plt.rcParams.update({"figure.dpi": 100, "text.hinting": "no_hinting", "font.family": "Latin Modern Sans", "font.size": 7, "axes.labelsize": 7, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
                     "legend.fontsize": 6.5, "pdf.fonttype": 42, "axes.linewidth": 0.5, "xtick.major.width": 0.5, "ytick.major.width": 0.5,
                     "xtick.major.size": 2, "ytick.major.size": 2, "lines.linewidth": 0.8})
UCLA_BLUE, UCLA_DBLUE, GOLD = "#2774AE", "#003B5C", "#FFB81C"
HEAT_COLS = {"cool": "#FFFFFF", "caution": "#FFE8B3", "VERIFY": "#F5A05A", "ACT": "#C8321E"}   # <80, 80-90, 90-103, >=103 F
AQI_COLS = {"Good": "#CFE8C9", "Moderate": "#FFF0A8", "VERIFY": "#FFB869", "ACT": "#F07C7C"}
BAND_FILL = {"ROUTINE": "#FFFFFF", "VERIFY": "#F5A05A", "ACT": "#C8321E"}
SMOKE_EDGE = {"ROUTINE": ("black", 0.5), "VERIFY": ("#6A3D9A", 1.5), "ACT": ("#3F007D", 1.7)}   # purple outlines, distinct from the heat fills

st = pd.read_csv(PROCESSED / "stations.csv"); sites = pd.read_csv(PROCESSED / "sites.csv")
daily = pd.read_csv(PROCESSED / "daily.csv"); ld = pd.read_csv(PROCESSED / "location_days.csv")
sd = pd.read_csv(PROCESSED / "site_days.csv"); evd = pd.read_csv(PROCESSED / "event_days.csv")
pdays = pd.read_csv(PROCESSED / "product_days.csv")
aqi_ld = pd.read_csv(smoke(cfg, "aqi_location_days_csv"))
aqi_series = pd.read_csv(smoke(cfg, "aqi_series_csv"))
adv = pd.read_csv(smoke(cfg, "advisories_csv"))
summ = json.load(open(PROCESSED / "summary.json"))
WINDOWS = cfg["period"]["analysis_windows"]; A0, A1 = cfg["period"]["analysis"]
def in_win(d): return any(w0 <= d <= w1 for w0, w1 in WINDOWS)
all_days = sorted(daily.date.unique()); days = [d for d in all_days if in_win(d)]; span_days = [d for d in all_days if A0 <= d <= A1]
def heat_cat(v): return "ACT" if v >= B["act"] else "VERIFY" if v >= B["verify"] else "caution" if v >= 80 else "cool"
def aqi_cat(v): return "ACT" if v >= 151 else "VERIFY" if v >= 101 else "Moderate" if v >= 51 else "Good"

def county_polys():
    g = json.load(open(path(cfg["map"]["counties_geojson"])))
    out = []
    for f in g["features"]:
        if f["id"] in ("06037", "06059", "06111", "06071", "06065", "06073", "06029"):
            geom = f["geometry"]; polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
            for pg in polys: out.append(np.array(pg[0]))
    return out

# ============================== (a) map ==================================================================
def fig_map():
    ext = cfg["map"]["extent"]; W, H = 3.35, 2.45
    fig = plt.figure(figsize=(W, H)); ax = fig.add_axes([0.005, 0.005, 0.99, 0.99])
    ax.set_xlim(ext["lon_min"], ext["lon_max"]); ax.set_ylim(ext["lat_min"], ext["lat_max"]); ax.set_aspect(1 / np.cos(np.deg2rad(34.0)))
    for pg in county_polys(): ax.add_patch(Polygon(pg, closed=True, facecolor="#F4F4F4", edgecolor="none", zorder=0))
    grid = np.load(smoke(cfg, "aqi_grid_summary_npz"), allow_pickle=True)
    gd = list(grid["dates"]); idx = [i for i, d in enumerate(gd) if in_win(str(d)[:10])]
    mx = grid["stack"][idx].max(axis=0); tr = grid["transform"]; nr, nc = mx.shape
    xs = tr[0] + tr[1] * np.arange(nc + 1); ys = tr[3] + tr[5] * np.arange(nr + 1)
    cmap = LinearSegmentedColormap.from_list("mx", ["#FFFFFF", "#FFF4B8", "#FFD27A", "#F5934B", "#D7301F", "#7F0000"])
    pm = ax.pcolormesh(xs, ys, np.clip(mx, 50, 170), cmap=cmap, vmin=50, vmax=170, shading="flat", zorder=1, alpha=0.45, edgecolors="none")
    verts, codes = [], []
    for pg in county_polys():
        verts.extend(pg.tolist()); codes.extend([MPath.MOVETO] + [MPath.LINETO] * (len(pg) - 2) + [MPath.CLOSEPOLY])
    clip = PathPatch(MPath(verts, codes), transform=ax.transData, facecolor="none", edgecolor="none"); ax.add_patch(clip); pm.set_clip_path(clip)
    for pg in county_polys(): ax.add_patch(Polygon(pg, closed=True, facecolor="none", edgecolor="#555555", linewidth=0.4, zorder=2))
    # sites: fill = highest heat band at the station over the windows; edge = highest smoke band at the cell
    nv_ = ld.groupby("loc_id").band_obs.apply(lambda s: int((s != "ROUTINE").sum()))
    def cls(n): return "c0" if n <= 2 else "c1" if n <= 10 else "c2" if n <= 25 else "c3"
    CLASS_FILL = {"c0": "#FFFFFF", "c1": "#FFE0A8", "c2": "#F5A05A", "c3": "#C8321E"}
    smax = aqi_ld[aqi_ld.target.map(in_win)].groupby("loc_id").band_obs.apply(lambda s: RANK_BAND[max(BAND_RANK[x] for x in s)])
    for _, s in sites.iterrows():
        hb = cls(nv_.get(s.station, 0)); sb = smax.get(s.aqi_loc_id, "ROUTINE")
        ec, ew = SMOKE_EDGE[sb]
        if s.kind == "World Cup fan zone":
            ax.plot(s.lon, s.lat, marker="s", ms=3.4, mfc=CLASS_FILL[hb], mec=ec, mew=ew, zorder=5, linestyle="none")
        else:
            ms_ = 3.6 if s.setting != "indoor" else 2.4
            ax.plot(s.lon, s.lat, marker="o", ms=ms_, mfc=CLASS_FILL[hb], mec=ec, mew=ew, zorder=5, linestyle="none")
            if isinstance(s.paralympic, str) and s.paralympic:
                ax.plot(s.lon, s.lat, marker="o", ms=1.0, mfc="black", mec="black", mew=0, zorder=8, linestyle="none")
    # stations: triangle, label with the number of days at or above VERIFY over the windows
    nv = ld.groupby("loc_id").band_obs.apply(lambda s: int((s != "ROUTINE").sum()))
    lab_pos = {"LAX": (-0.012, -0.018, "right"), "HHR": (0.012, -0.012, "left"), "SMO": (-0.012, 0.010, "right"), "BUR": (0.012, 0.012, "left"),
               "VNY": (-0.012, 0.012, "right"), "WHP": (-0.012, 0.010, "right"), "EMT": (0.012, -0.014, "left"), "POC": (0.0, 0.027, "center"),
               "LGB": (0.012, -0.010, "left"), "TOA": (0.012, 0.008, "left"), "FUL": (0.012, 0.010, "left"), "SNA": (-0.012, 0.012, "right"),
               "ONT": (-0.012, 0.012, "right"), "CNO": (-0.012, -0.012, "right")}
    short = {"LAX": "LAX", "HHR": "Hawthorne", "SMO": "Santa Monica", "BUR": "Burbank", "VNY": "Van Nuys", "WHP": "Whiteman", "EMT": "El Monte", "POC": "Brackett",
             "LGB": "Long Beach", "TOA": "Torrance", "FUL": "Fullerton", "SNA": "John Wayne", "ONT": "Ontario", "CNO": "Chino"}
    for s in st.itertuples():
        if not (ext["lon_min"] < s.lon < ext["lon_max"] and ext["lat_min"] < s.lat < ext["lat_max"]): continue
        ax.plot(s.lon, s.lat, marker="^", ms=5.0, mfc=UCLA_DBLUE, mec="white", mew=0.5, zorder=9, linestyle="none")
        dx, dy, ha = lab_pos.get(s.station, (0.01, 0.01, "left"))
        ax.text(s.lon + dx, s.lat + dy, f"{short[s.station]} {nv.get(s.station, 0)}", fontsize=5.6, ha=ha, va="center", color=UCLA_DBLUE, fontweight="bold", zorder=10)
    cax = fig.add_axes([0.63, 0.905, 0.28, 0.026]); cb = fig.colorbar(pm, cax=cax, orientation="horizontal", ticks=[51, 101, 151])
    cb.ax.set_xticklabels(["51", "101", "151"], fontsize=5.5); cb.ax.tick_params(length=2, width=0.4, pad=1); cb.outline.set_linewidth(0.4)
    cax.set_title("maximum daily PM$_{2.5}$ AQI (smoke)", fontsize=5.4, pad=1.5)
    h = [Line2D([], [], marker="^", ms=5, mfc=UCLA_DBLUE, mec="white", mew=0.5, ls="none", label="station, days at heat index $\\geq$ 90 $^\\circ$F"),
         Line2D([], [], marker="o", ms=3.6, mfc=CLASS_FILL["c1"], mec="black", mew=0.5, ls="none", label="venue or fan zone: 3–10 such days at its station"),
         Line2D([], [], marker="o", ms=3.6, mfc=CLASS_FILL["c2"], mec="black", mew=0.5, ls="none", label="11–25 days"),
         Line2D([], [], marker="o", ms=3.6, mfc=CLASS_FILL["c3"], mec="black", mew=0.5, ls="none", label="more than 25 days (103 $^\\circ$F reached)"),
         Line2D([], [], marker="s", ms=3.4, mfc="white", mec="black", mew=0.5, ls="none", label="square: fan zone; small circle: indoor venue"),
         Line2D([], [], marker="o", ms=3.6, mfc="white", mec=SMOKE_EDGE["VERIFY"][0], mew=1.5, ls="none", label="purple outline: smoke reached the sensitive-groups level")]
    ax.legend(handles=h, loc="lower left", bbox_to_anchor=(0.003, 0.003), frameon=True, framealpha=0.85, edgecolor="none", fontsize=4.9, handletextpad=0.35, borderpad=0.3, labelspacing=0.18)
    ax.set_xticks([]); ax.set_yticks([])
    fig.savefig(FIGURES / "heat_map.pdf"); fig.savefig(FIGURES / "heat_map.png", dpi=300); plt.close(fig)

# ============================== (b) timeline ============================================================
GROUPS = [("WHP", "Hansen Dam\n(Whiteman)"), ("VNY", "Valley complexes\n(Van Nuys)"), ("BUR", "Burbank,\nUniversal"), ("EMT", "San Gabriel Valley\n(El Monte)"),
          ("POC", "Pomona, Fairplex\n(Brackett)"), ("FUL", "Anaheim\n(Fullerton)"), ("HHR", "SoFi, Downtown\n(Hawthorne)"), ("SMO", "Westside\n(Santa Monica)"),
          ("TOA", "Carson, Port of LA\n(Torrance)"), ("LGB", "Long Beach")]
OUT_COLS = {"hit": UCLA_DBLUE, "miss": "#9E2A1C", "false": "#8E99A4"}   # outcome colours: hit, miss, false alarm (glyphs and record bars alike)
from matplotlib.legend_handler import HandlerBase
class RecordHandler(HandlerBase):
    """legend entry drawn as a three-segment bar: hits, misses, false alarms"""
    def create_artists(self, legend, orig_handle, xdescent, ydescent, width, height, fontsize, trans):
        segs = [("hit", 0.5), ("miss", 0.25), ("false", 0.25)]; out = []; x = xdescent
        for key, frac in segs:
            r = Rectangle((x, ydescent + 0.15 * height), width * frac, 0.7 * height, facecolor=OUT_COLS[key], edgecolor="none", transform=trans); out.append(r); x += width * frac
        return out


def fig_timeline():
    W, H = 3.45, 2.45
    fig = plt.figure(figsize=(W, H))
    n = len(GROUPS)
    segs = [[d for d in days if w0 <= d <= w1] for w0, w1 in WINDOWS]
    left, bottom, top, gap = 0.235, 0.215, 0.80, 0.012
    strip_w, strip_gap, col_gap = 0.075, 0.03, 0.018          # two record columns at the right: the forecast and the NWS products
    right_edge = 0.995 - 2 * strip_w - col_gap - strip_gap
    total = sum(len(sg) for sg in segs); width_all = right_edge - left - gap * (len(segs) - 1)
    hi = daily.pivot(index="station", columns="date", values="hi_max")
    smoke_by_station, smoke_fc_by_station = {}, {}
    for s, _ in GROUPS:
        cells = sites[sites.station == s].aqi_loc_id.unique()
        smoke_by_station[s] = aqi_series[aqi_series.loc_id.isin(cells)].groupby("date").aqi.max()
        a = aqi_ld[aqi_ld.loc_id.isin(cells)]
        smoke_fc_by_station[s] = a.groupby("target").band_fc.apply(lambda b: max(BAND_RANK[x] for x in b))
    heat_out = ld.set_index(["loc_id", "target"]).outcome          # hit / false / miss / quiet of the two-day heat forecast at the station
    prod = pdays.set_index(["station", "date"]).product_band
    prod_out = ld.set_index(["loc_id", "target"]).outcome_product
    mk = {"World Cup match": ("^", 3.4), "Fan Festival": ("D", 2.6), "fan zone": ("s", 2.4), "Dodgers home game": ("o", 2.2)}
    wc0, wc1 = cfg["period"]["world_cup"]; g0, g1 = cfg["period"]["games_window_2026"]; p0, p1 = cfg["period"]["paralympic_window_2026"]
    def glyph(ax, x, y, outcome):
        if outcome == "hit": ax.plot(x, y, marker="|", ms=3.4, color=OUT_COLS["hit"], mew=0.75, ls="none", zorder=5)
        elif outcome == "false": ax.plot(x, y, marker="|", ms=3.4, color=OUT_COLS["false"], mew=0.6, ls="none", zorder=5)
        elif outcome == "miss": ax.plot(x, y, marker="o", ms=1.6, mfc=OUT_COLS["miss"], mec=OUT_COLS["miss"], mew=0, ls="none", zorder=5)
    x0 = left
    for k, sg in enumerate(segs):
        w = width_all * len(sg) / total
        ax = fig.add_axes([x0, bottom, w, top - bottom]); x0 += w + gap
        dn = {d: i for i, d in enumerate(sg)}; nd = len(sg)
        for i, (s, label) in enumerate(GROUPS):
            for j, d in enumerate(sg):
                hv = hi.loc[s, d] if d in hi.columns else np.nan
                ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 0.5, facecolor=HEAT_COLS[heat_cat(hv)] if not np.isnan(hv) else "#DDDDDD", edgecolor="none", zorder=1))
                sv = smoke_by_station[s].get(d, np.nan)
                ax.add_patch(Rectangle((j - 0.5, i), 1, 0.5, facecolor=AQI_COLS[aqi_cat(sv)] if not np.isnan(sv) else "#DDDDDD", edgecolor="none", zorder=1))
                if prod.get((s, d), "ROUTINE") != "ROUTINE":
                    ax.plot([j - 0.5, j + 0.5], [i - 0.5, i - 0.5], color="black", lw=1.1, solid_capstyle="butt", zorder=4)
                glyph(ax, j, i - 0.25, heat_out.get((s, d), "quiet"))
                # smoke: the group's worst cell, forecast against observed
                sfc = smoke_fc_by_station[s].get(d, 0); sob = 1 if (not np.isnan(sv) and sv >= 101) else 0
                glyph(ax, j, i + 0.38, "hit" if sfc and sob else "false" if sfc else "miss" if sob else "quiet")
            ax.axhline(i + 0.5, color="white", lw=0.5, zorder=3)
        for _, e in evd.iterrows():
            if e.date in dn and isinstance(e.station, str):
                row = [i for i, (s, _) in enumerate(GROUPS) if s == e.station]
                if row:
                    m, sz = mk[e.kind]; ax.plot(dn[e.date], row[0] + 0.18, marker=m, ms=sz, mfc="white", mec="black", mew=0.45, ls="none", zorder=6)
        for _, a in adv.iterrows():
            if a.start in dn or a.end in dn:
                xa = dn.get(a.start, 0) - 0.5; xb = dn.get(a.end, nd - 1) + 0.5
                ax.add_patch(Rectangle((xa, -0.5), xb - xa, n, facecolor="none", edgecolor="black", linewidth=0.6, linestyle=(0, (2, 1.2)), zorder=7))
        brackets = [(wc0, wc1, "World Cup, 11 Jun–19 Jul", -1.05, UCLA_BLUE, "center"), (g0, g1, "LA28 Olympic dates, 14–30 Jul", -1.95, "black", "center"),
                    (p0, p1, "LA28 Paralympic dates, 15–27 Aug", -2.85, "black", "right")]
        for (a0, a1, lab, yy, col, ha) in brackets:
            if a0 in dn and a1 in dn:
                ax.plot([dn[a0] - 0.5, dn[a1] + 0.5], [yy, yy], color=col, lw=1.0, clip_on=False, solid_capstyle="butt")
                xt = (dn[a0] + dn[a1]) / 2 if ha == "center" else dn[a1] + 0.5
                ax.text(xt, yy - 0.15, lab, fontsize=5.4, ha=ha, va="bottom", color=col, clip_on=False)
        ax.set_xlim(-0.5, nd - 0.5); ax.set_ylim(n - 0.5, -0.5)
        if k == 0:
            ax.set_yticks(range(n)); ax.set_yticklabels([g[1] for g in GROUPS], fontsize=4.9, linespacing=0.95)
            ticks = [d for d in ["2026-06-15", "2026-07-01", "2026-07-15"] if d in dn]
        else:
            ax.set_yticks([]); ax.spines["left"].set_visible(False); ticks = [d for d in ["2026-08-15", "2026-08-27"] if d in dn]
        labels = [f"{int(d[8:10])} {'Jun' if d[5:7] == '06' else 'Jul' if d[5:7] == '07' else 'Aug'}" for d in ticks]
        if k == 1: labels = ["15", "27 Aug"]
        ax.set_xticks([dn[d] for d in ticks]); ax.set_xticklabels(labels, fontsize=5.8); ax.tick_params(length=2, pad=1.5)
        if k == len(segs) - 1:
            ax.get_xticklabels()[-1].set_ha("right")
        for sp in ["top", "right"]: ax.spines[sp].set_visible(False)
        if k > 0: ax.spines["left"].set_visible(False)
        if k < len(segs) - 1: ax.spines["right"].set_visible(False)
        if k > 0:
            ax.plot([-0.5 - 0.02 * nd, -0.5 + 0.02 * nd], [n - 0.5 + 0.35, n - 0.5 - 0.35], color="black", lw=0.6, clip_on=False)
        if k < len(segs) - 1:
            ax.plot([nd - 0.5 - 0.02 * nd, nd - 0.5 + 0.02 * nd], [n - 0.5 + 0.35, n - 0.5 - 0.35], color="black", lw=0.6, clip_on=False)
    # the record at the right: station-days of the analysis windows by outcome, the two-day heat forecast and the NWS products
    recs = {}
    for s, _ in GROUPS:
        x = ld[ld.loc_id == s]
        recs[s] = (x.outcome.value_counts(), x.outcome_product.value_counts())
    xmax = max(max(v[0].get("hit", 0) + v[0].get("miss", 0) + v[0].get("false", 0), v[1].get("hit", 0) + v[1].get("miss", 0) + v[1].get("false", 0)) for v in recs.values())
    xmax = 10 * int(np.ceil(xmax / 10))
    for c, (title, which) in enumerate([("two-day\nforecast", 0), ("NWS\nproducts", 1)]):
        axr = fig.add_axes([right_edge + strip_gap + c * (strip_w + col_gap), bottom, strip_w, top - bottom])
        for i, (s, _) in enumerate(GROUPS):
            vc = recs[s][which]; xx = 0
            for key in ["hit", "miss", "false"]:
                v = vc.get(key, 0)
                axr.add_patch(Rectangle((xx, i - 0.3), v, 0.6, facecolor=OUT_COLS[key], edgecolor="none")); xx += v
        axr.set_xlim(0, xmax); axr.set_ylim(n - 0.5, -0.5); axr.set_yticks([])
        axr.set_xticks([0, xmax // 2, xmax]); axr.set_xticklabels([str(0), str(xmax // 2), str(xmax) if c == 1 else ""], fontsize=5.2); axr.tick_params(length=1.5, pad=1.2)
        for sp in ["top", "right", "left"]: axr.spines[sp].set_visible(False)
        axr.grid(axis="x", lw=0.3, color="#DDDDDD", zorder=0)
        axr.set_title(title, fontsize=5.2, pad=2, linespacing=0.95)
    h = [Rectangle((0, 0), 1, 1, fc=HEAT_COLS["caution"], ec="none", label="heat index 80–90 $^\\circ$F"), Rectangle((0, 0), 1, 1, fc=HEAT_COLS["VERIFY"], ec="none", label="90–103 (VERIFY)"),
         Rectangle((0, 0), 1, 1, fc=HEAT_COLS["ACT"], ec="none", label="$\\geq$103 (ACT)"), Line2D([], [], color="black", lw=1.1, label="NWS heat product in effect"),
         Rectangle((0, 0), 1, 1, fc=AQI_COLS["Good"], ec="none", label="AQI Good"), Rectangle((0, 0), 1, 1, fc=AQI_COLS["Moderate"], ec="none", label="Moderate"),
         Rectangle((0, 0), 1, 1, fc=AQI_COLS["VERIFY"], ec="none", label="Sensitive groups"), Line2D([], [], color="black", lw=0.6, ls=(0, (2, 1.2)), label="AQMD advisory"),
         Line2D([], [], marker="|", ms=4, color=OUT_COLS["hit"], ls="none", mew=0.75, label="forecast hit"), Line2D([], [], marker="|", ms=4, color=OUT_COLS["false"], ls="none", mew=0.6, label="false alarm"),
         Line2D([], [], marker="o", ms=2.0, mfc=OUT_COLS["miss"], mec=OUT_COLS["miss"], ls="none", label="miss (not flagged)"), Rectangle((0, 0), 1, 1, fc=OUT_COLS["hit"], ec="none", label="station-days: hits, misses, false alarms"),
         Line2D([], [], marker="^", ms=3.4, mfc="white", mec="black", mew=0.45, ls="none", label="World Cup match"), Line2D([], [], marker="D", ms=2.6, mfc="white", mec="black", mew=0.45, ls="none", label="Fan Festival"),
         Line2D([], [], marker="s", ms=2.4, mfc="white", mec="black", mew=0.45, ls="none", label="fan zone"), Line2D([], [], marker="o", ms=2.2, mfc="white", mec="black", mew=0.45, ls="none", label="Dodgers game")]
    hm = {h[11]: RecordHandler()}
    fig.legend(handles=h, loc="lower left", bbox_to_anchor=(0.005, 0.0), ncol=4, fontsize=4.7, frameon=False, handlelength=1.2, handletextpad=0.35, columnspacing=0.5, borderaxespad=0.1, labelspacing=0.25, handler_map=hm)
    fig.savefig(FIGURES / "heat_timeline.pdf"); fig.savefig(FIGURES / "heat_timeline.png", dpi=300); plt.close(fig)

# ============================== SI figures ==============================================================
def fig_skill():
    from level_engine import MODELS, MODEL_NAMES, COMBOS, COMBO_NAMES, DISPLAY_ORDER, FAMILY
    fa = pd.read_csv(PROCESSED / "forecasts_all.csv.gz"); fa = fa[fa.target.notna() & fa.y_obs.notna()]; fa = fa[fa.target.astype(str).map(in_win)]
    _SHORT = {"champion": "champion", "mix_invsq": "mix: inverse-sq.-error", "mix_softmax": "mix: softmax", "mix_top3": "mix: top 3", "median_all": "median of all 24", "mean_all": "mean of all 24", "comb": "Comb (ETS x3)", "oracle": "oracle (hindsight)"}
    keys = DISPLAY_ORDER + COMBOS; names = [f"{m} {MODEL_NAMES[m]}" for m in DISPLAY_ORDER] + [_SHORT[c] for c in COMBOS]
    fig, axs = plt.subplots(1, 2, figsize=(6.6, 4.6), gridspec_kw=dict(width_ratios=[1.35, 1], wspace=0.42, left=0.2, right=0.99, bottom=0.1, top=0.96))
    ax = axs[0]
    for h, col, mk_ in [(1, UCLA_BLUE, "o"), (2, UCLA_DBLUE, "s"), (3, "#FFB81C", "^")]:
        v = [float(np.mean(np.abs(fa[(fa.model == k) & (fa.h == h)].yhat - fa[(fa.model == k) & (fa.h == h)].y_obs))) if ((fa.model == k) & (fa.h == h)).any() else np.nan for k in keys]
        ax.plot(v, range(len(keys)), marker=mk_, ms=3, color=col, lw=0.6, label=f"{h} day" + ("s" if h > 1 else ""))
    ax.set_yticks(range(len(keys))); ax.set_yticklabels(names, fontsize=6); ax.invert_yaxis()
    ax.set_xlabel("mean absolute error of the daily maximum heat index ($^\\circ$F), analysis windows"); ax.legend(frameon=False, loc="lower right")
    ax.axhline(len(DISPLAY_ORDER) - 0.5, color="#999999", lw=0.4); ax.grid(axis="x", lw=0.3, color="#DDDDDD")
    ax = axs[1]
    fam_col = {"baseline": "#8E99A4", "extrapolator": UCLA_BLUE, "classical": UCLA_DBLUE, "learner": "#FFB81C"}
    ch = pd.read_csv(PROCESSED / "champion_counts.csv"); c2 = ch[ch.h == 2].set_index("chosen").reindex(DISPLAY_ORDER).fillna(0)
    ax.barh(range(len(DISPLAY_ORDER)), c2.share.values * 100, color=[fam_col[FAMILY[m]] for m in DISPLAY_ORDER], height=0.7)
    ax.set_yticks(range(len(DISPLAY_ORDER))); ax.set_yticklabels([f"{m} {MODEL_NAMES[m]}" for m in DISPLAY_ORDER], fontsize=6); ax.invert_yaxis()
    ax.set_xlabel("share of two-day forecasts as champion (%)"); ax.grid(axis="x", lw=0.3, color="#DDDDDD")
    for a, lab in zip(axs, ["a", "b"]): a.text(-0.02, 1.02, lab, transform=a.transAxes, fontweight="bold", fontsize=8, ha="right", va="bottom")
    fig.savefig(FIGURES / "heat_skill.pdf"); plt.close(fig)

def fig_examples():
    ex = [("CNO", "Chino"), ("EMT", "El Monte"), ("BUR", "Burbank"), ("HHR", "Hawthorne")]
    dec = pd.read_csv(PROCESSED / "decision_h2.csv")
    _sel = json.load(open(PROCESSED / "decision_selection.json")); _dm = _sel["decision_forecast"]
    dec_short = {"champion": "champion", "mix_invsq": "error-weighted mixture", "mix_softmax": "softmax mixture", "mix_top3": "top-three mean",
                 "median_all": "median of the twenty-four", "mean_all": "mean of the twenty-four", "M1": "persistence"}.get(_dm, _dm)
    fig, axs = plt.subplots(2, 2, figsize=(6.8, 4.4), gridspec_kw=dict(hspace=0.5, wspace=0.22, left=0.07, right=0.99, bottom=0.14, top=0.94))
    sdx = {d: i for i, d in enumerate(span_days)}; x_all = np.arange(len(span_days)); gap = [d for d in span_days if not in_win(d)]
    tick_days = ["2026-06-15", "2026-07-01", "2026-07-15", "2026-08-01", "2026-08-15", "2026-08-27"]; tick_labels = ["15 Jun", "1 Jul", "15 Jul", "1 Aug", "15 Aug", "27 Aug"]
    for ax, (sid, name) in zip(axs.flat, ex):
        ax.axhspan(80, B["verify"], color=HEAT_COLS["caution"], alpha=0.7, lw=0); ax.axhspan(B["verify"], B["act"], color=HEAT_COLS["VERIFY"], alpha=0.5, lw=0); ax.axhspan(B["act"], 115, color=HEAT_COLS["ACT"], alpha=0.35, lw=0)
        if gap:
            ax.axvspan(sdx[gap[0]] - 0.5, sdx[gap[-1]] + 0.5, facecolor="#FFFFFF", alpha=0.65, lw=0, zorder=2)
            ax.text((sdx[gap[0]] + sdx[gap[-1]]) / 2, 108, "outside the\nanalysis windows", ha="center", va="center", fontsize=5.5, color="#555555", zorder=3)
        pr = pdays[(pdays.station == sid) & pdays.date.isin(span_days) & (pdays.product_band != "ROUTINE")]
        for _, r in pr.iterrows():
            ax.axvspan(sdx[r.date] - 0.5, sdx[r.date] + 0.5, ymin=0.96, ymax=1.0, facecolor="black" if r.product_band == "ACT" else "#777777", lw=0, zorder=4)
        o = daily[(daily.station == sid) & daily.date.isin(span_days)].set_index("date").hi_max.reindex(span_days)
        f = dec[dec.loc_id == sid].set_index("target").sort_index()
        for w0, w1 in WINDOWS:
            fw = f[(f.index >= w0) & (f.index <= w1)]; xf = [sdx[t] for t in fw.index]
            ax.fill_between(xf, fw.lo.values, fw.hi.values, color=UCLA_BLUE, alpha=0.18, lw=0)
            ax.plot(xf, fw.yhat.values, color=UCLA_BLUE, lw=0.8, label=f"two-day forecast ({dec_short}) with 80% band" if w0 == WINDOWS[0][0] else None)
        ax.plot(x_all, o.values, color="black", lw=0.6, marker="o", ms=1.4, label="observed daily maximum heat index")
        ax.set_xticks([sdx[d] for d in tick_days]); ax.set_xticklabels(tick_labels); ax.set_xlim(-0.5, len(span_days) - 0.5); ax.set_ylim(60, 115)
        ax.set_ylabel("heat index ($^\\circ$F)"); ax.set_title(name, fontsize=7, loc="left")
    h, l = axs.flat[0].get_legend_handles_labels()
    h += [Patch(facecolor="#777777", lw=0), Patch(facecolor="black", lw=0)]
    l += ["NWS heat advisory or extreme heat watch in effect (bar at the top)", "NWS extreme heat warning in effect"]
    fig.legend(handles=h, labels=l, loc="lower center", bbox_to_anchor=(0.53, 0.0), ncol=2, fontsize=5.5, frameon=False, handlelength=1.4, handletextpad=0.4, columnspacing=1.5, labelspacing=0.4)
    for a, lab in zip(axs.flat, "abcd"): a.text(-0.04, 1.03, lab, transform=a.transAxes, fontweight="bold", fontsize=8, ha="right", va="bottom")
    fig.savefig(FIGURES / "heat_examples.pdf"); plt.close(fig)

def fig_games_window():
    g0, g1 = cfg["period"]["games_window_2026"]; p0, p1 = cfg["period"]["paralympic_window_2026"]
    venues = sd[(sd.kind == "LA28 venue") & (sd.exposed == 1)].drop_duplicates("site_id").sort_values("site_name")
    venP = venues[venues.paralympic.notna() & (venues.paralympic != "")]
    gd = [d for d in days if g0 <= d <= g1]; pdays_ = [d for d in days if p0 <= d <= p1]
    fig, axs = plt.subplots(1, 2, figsize=(6.8, 4.6), gridspec_kw=dict(width_ratios=[len(gd) + 9, len(pdays_) + 7], wspace=0.9, left=0.22, right=0.97, bottom=0.07, top=0.93))
    f = sd.set_index(["site_id", "target"])
    def grid(ax, vens, dd, xlabel, title):
        for i, (_, v) in enumerate(vens.iterrows()):
            for j, d in enumerate(dd):
                r = f.loc[(v.site_id, d)]
                fc = BAND_FILL[r.heat_fc]; ec = {"ROUTINE": "#BBBBBB", "VERIFY": "black", "ACT": "black"}[r.heat_obs]
                ax.add_patch(Rectangle((j, i), 1, 1, facecolor=fc, edgecolor=ec, lw=0.6 if r.heat_obs != "ROUTINE" else 0.3))
                ax.text(j + 0.5, i + 0.5, f"{int(round(r.hi_obs))}", ha="center", va="center", fontsize=5)
        ax.set_xlim(0, len(dd)); ax.set_ylim(len(vens), 0)
        ax.set_yticks(np.arange(len(vens)) + 0.5); ax.set_yticklabels(vens.site_name, fontsize=6)
        ax.set_xticks(np.arange(len(dd)) + 0.5); ax.set_xticklabels([str(int(d[8:10])) for d in dd], fontsize=6); ax.set_xlabel(xlabel)
        ax.tick_params(length=0); ax.set_title(title, fontsize=7, loc="left")
    grid(axs[0], venues, gd, "July 2026 (Olympic dates on the 2026 calendar)", "a  Olympic dates, 14–30 July: outdoor and covered venues")
    grid(axs[1], venP, pdays_, "August 2026 (Paralympic dates)", "b  Paralympic dates, 15–27 August:\nParalympic venues")
    fig.savefig(FIGURES / "heat_games_window.pdf"); plt.close(fig)

fig_map(); fig_timeline(); fig_skill(); fig_examples(); fig_games_window()
provenance("code/04_figures.py", ["figures/heat_map.pdf", "figures/heat_timeline.pdf", "figures/heat_skill.pdf", "figures/heat_examples.pdf", "figures/heat_games_window.pdf"])
print("figures written")
