"""04_figures.py -- the main figure (map + timeline, two panels at final size, no titles) and the SI figures.

figures/aqi_map.pdf        (a) summer maximum of the daily PM2.5 AQI on AirNow's grid; the event locations
figures/aqi_timeline.pdf   (b) the summer by area and day: observed category, two-day-ahead flags, events, advisories, windows
figures/aqi_skill.pdf      SI: skill by model and horizon; champion shares
figures/aqi_examples.pdf   SI: three locations, observed vs the decision forecast two days ahead; region-wide daily maximum and flags
figures/aqi_games_window.pdf  SI: LA28 outdoor and covered venues x Games-window days
Type is 6.5-7 pt Latin Modern Sans, lines >= 0.5 pt, vector throughout (the grid is drawn as a mesh).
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
from matplotlib.colors import LinearSegmentedColormap, BoundaryNorm, ListedColormap
from matplotlib.patches import Rectangle, Polygon
from matplotlib.lines import Line2D
from common import load_config, path, PROCESSED, FIGURES, provenance, band_of, fmt_day_short

cfg = load_config()
P = cfg["palette"]
B = cfg["decision_bands"]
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
PT = 1 / 72

locs = pd.read_csv(PROCESSED / "locations.csv")
sites = pd.read_csv(PROCESSED / "sites.csv")
ven = pd.read_csv(PROCESSED / "venues.csv")
ven["paralympic"] = ven["paralympic"].fillna("")
series = pd.read_csv(PROCESSED / "series_long.csv")
ld = pd.read_csv(PROCESSED / "location_days.csv")
ev = pd.read_csv(PROCESSED / "event_forecasts.csv")
adv = pd.read_csv(path(cfg["sites"]["advisories_csv"]))
summ = json.load(open(PROCESSED / "summary.json"))
grid = np.load(PROCESSED / "la_grid_summary.npz", allow_pickle=True)
la = locs[locs.region == "LA"].copy()
A0, A1 = cfg["period"]["analysis"]
WINDOWS = cfg["period"]["analysis_windows"]
def in_win(d):
    return any(w0 <= d <= w1 for w0, w1 in WINDOWS)
all_days = sorted(series.date.unique())
win_idx = [i for i, d in enumerate(all_days) if in_win(d)]
series_full = series.copy()
series = series[series.date.map(in_win)]
ld = ld[ld.target.map(in_win)]
ev = ev[ev.date.map(in_win)]
days = sorted(series.date.unique())            # the analysis days (two spans)
span_days = [d for d in all_days if A0 <= d <= A1]  # the outer span, for the SI examples
D0 = dt.date.fromisoformat(days[0])
dnum = {d: (dt.date.fromisoformat(d) - D0).days for d in days}
AQI_COLS = [P["aqi_good"], P["aqi_moderate"], P["aqi_usg"], P["aqi_unhealthy"], P["aqi_very_unhealthy"], P["aqi_hazardous"]]
AQI_EDGES = [0, 50.5, 100.5, 150.5, 200.5, 300.5, 500]

# ============================== (a) map ==================================================================
def county_polys():
    g = json.load(open(path(cfg["map"]["counties_geojson"])))
    out = []
    for f in g["features"]:
        if f["id"] in ("06037", "06059", "06111", "06071", "06065", "06073", "06029"):
            geom = f["geometry"]
            polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
            for pg in polys:
                out.append(np.array(pg[0]))
    return out

def fig_map():
    ext = cfg["map"]["extent"]
    W, H = 3.35, 2.45
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0.005, 0.005, 0.99, 0.99])
    ax.set_xlim(ext["lon_min"], ext["lon_max"]); ax.set_ylim(ext["lat_min"], ext["lat_max"])
    ax.set_aspect(1 / np.cos(np.deg2rad(34.0)))
    # ocean / land: white background; land tinted by the county polygons
    for pg in county_polys():
        ax.add_patch(Polygon(pg, closed=True, facecolor="#F4F4F4", edgecolor="none", zorder=0))
    # the grid: summer maximum of the daily AQI, cell by cell
    mx = grid["stack"][win_idx].max(axis=0); tr = grid["transform"]  # maximum over the analysis window; gdal transform (x0, dx, 0, y0, 0, dy)
    nr, nc = mx.shape
    xs = tr[0] + tr[1] * np.arange(nc + 1); ys = tr[3] + tr[5] * np.arange(nr + 1)
    cmap = LinearSegmentedColormap.from_list("mx", ["#FFFFFF", "#FFF4B8", "#FFD27A", "#F5934B", "#D7301F", "#7F0000"])
    vmin, vmax = 50, 170
    pm = ax.pcolormesh(xs, ys, np.clip(mx, vmin, vmax), cmap=cmap, vmin=vmin, vmax=vmax, shading="flat", zorder=1, alpha=0.75, edgecolors="none", rasterized=False)
    for pg in county_polys():
        ax.add_patch(Polygon(pg, closed=True, facecolor="none", edgecolor="#555555", linewidth=0.4, zorder=2))
    # ocean on top of the mesh (the mesh covers the sea too): white polygon = extent minus county land is hard; instead mask by drawing
    # the county union is approximated by hiding cells over water: AirNow blanks none here, so we clip the mesh to the counties.
    from matplotlib.path import Path as MPath
    from matplotlib.patches import PathPatch
    verts, codes = [], []
    for pg in county_polys():
        verts.extend(pg.tolist()); codes.extend([MPath.MOVETO] + [MPath.LINETO] * (len(pg) - 2) + [MPath.CLOSEPOLY])
    clip = PathPatch(MPath(verts, codes), transform=ax.transData, facecolor="none", edgecolor="none")
    ax.add_patch(clip); pm.set_clip_path(clip)
    # sites
    la_sites = sites[sites.region == "LA"].merge(locs[["loc_id", "label"]], on="loc_id")
    obs_max = series[series.loc_id.isin(la.loc_id)].groupby("loc_id").aqi.max()
    for _, s in la_sites.iterrows():
        b = band_of(obs_max[s.loc_id], cfg)
        fc = {"ROUTINE": "#FFFFFF", "VERIFY": "#E8761E", "ACT": "#C0141E"}[b]
        big = b != "ROUTINE"
        if s.kind == "World Cup fan zone":
            ax.plot(s.lon, s.lat, marker="s", ms=4.2 if big else 3.0, mfc=fc, mec="black", mew=0.7 if big else 0.5, zorder=5 + big, linestyle="none")
        else:
            ms_ = (4.4 if big else 3.2) if s.setting != "indoor" else 2.4
            ax.plot(s.lon, s.lat, marker="o", ms=ms_, mfc=fc, mec="black", mew=0.7 if big else 0.5, zorder=5 + big, linestyle="none")
            if isinstance(s.paralympic, str) and s.paralympic:
                ax.plot(s.lon, s.lat, marker="o", ms=1.1, mfc="black", mec="black", mew=0, zorder=7 + big, linestyle="none")
    fire = cfg["map"]["fire"]
    ax.plot(fire["lon"], fire["lat"], marker="^", ms=5, mfc="black", mec="black", zorder=6, linestyle="none")
    # labels: marker position -> text position (explicit, to keep the dense centre legible), leader line when far
    L = [("SoFi Stadium", -118.3385, 33.9531, -118.47, 33.905, "right"), ("Coliseum", -118.2878, 34.0141, -118.405, 33.972, "right"),
         ("Dodger Stadium", -118.2396, 34.0732, -118.225, 34.090, "left"), ("Downtown", -118.2600, 34.0450, -118.345, 34.03, "right"),
         ("fire, 17 June", fire["lon"], fire["lat"], -118.20, 33.998, "left"), ("Rose Bowl", -118.1676, 34.1613, -118.14, 34.178, "left"),
         ("Santa Anita", -118.0440, 34.1403, -118.03, 34.155, "left"), ("Whittier Narrows", -118.0696, 34.0389, -118.05, 34.058, "left"),
         ("Industry Hills", -117.9361, 34.0250, -117.92, 34.005, "left"), ("Fairplex, Pomona", -117.7654, 34.0849, -117.78, 34.115, "right"),
         ("Honda Center", -117.8763, 33.8079, -117.86, 33.808, "left"), ("Long Beach", -118.1852, 33.7642, -118.145, 33.745, "left"),
         ("Port of LA", -118.2762, 33.7150, -118.262, 33.695, "left"), ("Carson", -118.2611, 33.8624, -118.33, 33.86, "right"),
         ("Magic Johnson Park", -118.2400, 33.9170, -118.215, 33.90, "left"), ("Downey", -118.1330, 33.9400, -118.115, 33.94, "left"),
         ("Venice Beach", -118.4717, 33.9828, -118.49, 33.962, "right"), ("UCLA", -118.4503, 34.0718, -118.49, 34.105, "right"),
         ("Riviera", -118.5008, 34.0477, -118.52, 34.04, "right"), ("Farmers Market", -118.3611, 34.0721, -118.372, 34.092, "right"),
         ("Valley complexes", -118.4946, 34.1853, -118.47, 34.212, "left"), ("Hansen Dam", -118.3869, 34.2615, -118.372, 34.262, "left"),
         ("Burbank, Universal", -118.3447, 34.1579, -118.30, 34.196, "left"), ("Griffith Park, LA Zoo", -118.2920, 34.1340, -118.27, 34.130, "left")]
    for txt, x, y, tx, ty, ha in L:
        ax.annotate(txt, (x, y), xytext=(tx, ty), fontsize=5.6, ha=ha, va="center", zorder=7,
                    arrowprops=dict(arrowstyle="-", lw=0.35, color="#444444", shrinkA=0, shrinkB=1.5))
    # colorbar
    cax = fig.add_axes([0.60, 0.095, 0.30, 0.026])
    cb = fig.colorbar(pm, cax=cax, orientation="horizontal", ticks=[51, 101, 151])
    cb.ax.set_xticklabels(["51", "101", "151"], fontsize=5.5)
    cb.ax.tick_params(length=2, width=0.4, pad=1)
    cb.outline.set_linewidth(0.4)
    cax.set_title("maximum daily PM$_{2.5}$ AQI, analysis windows", fontsize=5.4, pad=1.5)
    cax.text(0.5, -1.9, "Moderate  |  sensitive groups  |  unhealthy", transform=cax.transAxes, ha="center", va="top", fontsize=5.0)
    # legend
    from matplotlib.markers import MarkerStyle
    h = [Line2D([], [], marker="o", ms=3.2, mfc="white", mec="black", mew=0.5, ls="none", label="LA28 venue (small marker: indoor)"),
         Line2D([], [], marker="$\\odot$", ms=4.6, mfc="black", mec="black", mew=0.3, ls="none", label="Paralympic venue (centre dot)"),
         Line2D([], [], marker="s", ms=3.2, mfc="white", mec="black", mew=0.5, ls="none", label="World Cup fan zone"),
         Line2D([], [], marker="o", ms=4.4, mfc="#E8761E", mec="black", mew=0.7, ls="none", label="sensitive-groups level reached"),
         Line2D([], [], marker="o", ms=4.4, mfc="#C0141E", mec="black", mew=0.7, ls="none", label="unhealthy level reached"),
         Line2D([], [], marker="^", ms=5, mfc="black", mec="black", ls="none", label="Boyle Heights fire, 17 June")]
    ax.legend(handles=h, loc="lower left", bbox_to_anchor=(0.003, 0.003), frameon=True, framealpha=0.85, edgecolor="none", fontsize=5.2, handletextpad=0.4, borderpad=0.35, labelspacing=0.25)
    ax.set_xticks([]); ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_linewidth(0.5)
    fig.savefig(FIGURES / "aqi_map.pdf"); fig.savefig(FIGURES / "aqi_map.png", dpi=300)
    plt.close(fig)

# ============================== (b) timeline ==============================================================
AREAS = [("Valley, Hansen Dam", ["L02", "L03", "L06"]), ("Burbank, Griffith Park", ["L09", "L10", "L13", "L12", "L17"]),
         ("Westside (UCLA, Venice)", ["L01", "L04", "L05"]), ("Farmers Market", ["L07"]), ("Inglewood (SoFi)", ["L08", "L11"]),
         ("Downtown", ["L16", "L21", "L23"]), ("Dodger Stadium", ["L22"]), ("Exposition Park, USC", ["L14", "L15"]),
         ("Willowbrook, Downey", ["L24", "L29"]), ("Carson", ["L20"]), ("Long Beach", ["L25", "L27", "L28"]),
         ("Port of LA", ["L18", "L19"]), ("Rose Bowl", ["L26"]), ("Santa Anita", ["L32"]), ("Whittier Narrows", ["L30", "L31"]),
         ("Industry Hills", ["L33"]), ("Pomona (Fairplex)", ["L35"]), ("Anaheim (Honda Center)", ["L34"])]

def fig_timeline():
    """Two segments on a broken axis: the World Cup and Olympic dates (11 Jun-30 Jul) and the Paralympic dates (15-27 Aug)."""
    W, H = 3.45, 2.45
    fig = plt.figure(figsize=(W, H))
    n = len(AREAS)
    segs = [[d for d in days if w0 <= d <= w1] for w0, w1 in WINDOWS]
    left, bottom, top, gap = 0.255, 0.215, 0.765, 0.012
    total = sum(len(sg) for sg in segs); width_all = 0.99 - left - gap * (len(segs) - 1)
    obs = series.pivot(index="loc_id", columns="date", values="aqi")
    flags = ld[(ld.region == "LA") & (ld.band_fc != "ROUTINE")].groupby(["loc_id", "target"]).size()
    flagged = set(flags.index)
    site2row = {lid: i for i, (name, ids) in enumerate(AREAS) for lid in ids}
    mk = {"World Cup match": ("^", 3.4), "Fan Festival": ("D", 2.6), "fan zone": ("s", 2.4), "Dodgers home game": ("o", 2.2)}
    cmap = ListedColormap(AQI_COLS[:4]); norm = BoundaryNorm(AQI_EDGES[:5], 4)
    wc0, wc1 = cfg["period"]["world_cup"]; g0, g1 = cfg["period"]["games_window_2026"]; p0, p1 = cfg["period"]["paralympic_window_2026"]
    x0 = left
    axes = []
    for k, sg in enumerate(segs):
        w = width_all * len(sg) / total
        ax = fig.add_axes([x0, bottom, w, top - bottom]); axes.append(ax); x0 += w + gap
        nd = len(sg); dn = {d: i for i, d in enumerate(sg)}
        M = np.zeros((n, nd)); F = np.zeros((n, nd), dtype=bool)
        for i, (name, ids) in enumerate(AREAS):
            M[i] = obs.loc[ids, sg].max(axis=0).values
            for lid in ids:
                for j, d in enumerate(sg):
                    if (lid, d) in flagged:
                        F[i, j] = True
        ax.pcolormesh(np.arange(nd + 1) - 0.5, np.arange(n + 1) - 0.5, M, cmap=cmap, norm=norm, shading="flat", edgecolors="none", zorder=1)
        yi, xi = np.where(F)
        ax.scatter(xi, yi - 0.27, marker="|", s=8, c=P["uclaDarkestBlue"], linewidths=0.55, zorder=3)
        for _, e in ev.iterrows():
            r = site2row.get(e.loc_id)
            if r is None or e.date not in dn:
                continue
            m, sz = mk[e.kind]
            ax.plot(dn[e.date], r + 0.24, marker=m, ms=sz, mfc="white", mec="black", mew=0.45, ls="none", zorder=4)
        for _, a in adv.iterrows():
            if a.start in dn or a.end in dn:
                xa = dn.get(a.start, 0) - 0.5; xb = dn.get(a.end, nd - 1) + 0.5
                ax.add_patch(Rectangle((xa, -0.5), xb - xa, n, facecolor="none", edgecolor="black", linewidth=0.6, linestyle=(0, (2, 1.2)), zorder=5))
                if a.advisory_issued in dn:
                    xi_ = dn[a.advisory_issued]
                    ax.annotate("", (xi_, -0.5), (xi_, -1.9), arrowprops=dict(arrowstyle="-|>", lw=0.6, color="black", mutation_scale=5), zorder=6, annotation_clip=False)
                    lab = "advisory " + fmt_day_short(a.advisory_issued)
                    ax.text(xi_ + (-1.2 if a.episode_id == "A" else 1.2), -2.0, lab, fontsize=5.4, ha="right" if a.episode_id == "A" else "left", va="bottom", clip_on=False)
        # window brackets above the strip
        brackets = [(wc0, wc1, "World Cup, 11 Jun–19 Jul", -3.3, P["uclaBlue"], "center"), (g0, g1, "LA28 Olympic dates, 14–30 Jul", -4.9, "black", "center"),
                    (p0, p1, "LA28 Paralympic dates, 15–27 Aug", -6.5, "black", "right")]
        for (a0, a1, lab, yy, col, ha) in brackets:
            if a0 in dn and a1 in dn:
                ax.plot([dn[a0] - 0.5, dn[a1] + 0.5], [yy, yy], color=col, lw=1.0, clip_on=False, solid_capstyle="butt")
                xt = (dn[a0] + dn[a1]) / 2 if ha == "center" else dn[a1] + 0.5
                ax.text(xt, yy - 0.25, lab, fontsize=5.4, ha=ha, va="bottom", color=col, clip_on=False)
        ax.set_xlim(-0.5, nd - 0.5); ax.set_ylim(n - 0.5, -0.5)
        if k == 0:
            ax.set_yticks(range(n)); ax.set_yticklabels([a[0] for a in AREAS], fontsize=5.4)
            ticks = [d for d in ["2026-06-15", "2026-07-01", "2026-07-15", "2026-07-30"] if d in dn]
        else:
            ax.set_yticks([]); ax.spines["left"].set_visible(False)
            ticks = [d for d in ["2026-08-15", "2026-08-27"] if d in dn]
        labels = [f"{int(d[8:10])} {'Jun' if d[5:7] == '06' else 'Jul' if d[5:7] == '07' else 'Aug'}" for d in ticks]
        if k == 1:
            labels = ["15", "27 Aug"]
        ax.set_xticks([dn[d] for d in ticks]); ax.set_xticklabels(labels, fontsize=6)
        if k == 0:
            ax.get_xticklabels()[-1].set_ha("right")
        else:
            ax.get_xticklabels()[0].set_ha("left"); ax.get_xticklabels()[-1].set_ha("right")
        ax.tick_params(axis="y", length=0, pad=2); ax.tick_params(axis="x", length=2, pad=1.5)
        for sp in ax.spines.values():
            sp.set_linewidth(0.5)
        if k == 0:
            ax.spines["right"].set_visible(False)
    # break marks between the segments
    for ax, side in [(axes[0], "right"), (axes[1], "left")]:
        xx = 1.0 if side == "right" else 0.0
        for yy in (0.0, 1.0):
            ax.plot([xx - 0.012, xx + 0.012], [yy - 0.02, yy + 0.02], transform=ax.transAxes, color="black", lw=0.6, clip_on=False)
    # legend below
    h = [Rectangle((0, 0), 1, 1, fc=AQI_COLS[0], ec="none", label="Good"), Rectangle((0, 0), 1, 1, fc=AQI_COLS[1], ec="none", label="Moderate"),
         Rectangle((0, 0), 1, 1, fc=AQI_COLS[2], ec="none", label="Sensitive groups (VERIFY)"), Rectangle((0, 0), 1, 1, fc=AQI_COLS[3], ec="none", label="Unhealthy (ACT)"),
         Line2D([], [], marker="|", ms=4, color=P["uclaDarkestBlue"], ls="none", mew=0.7, label="two-day forecast flag"),
         Line2D([], [], marker="^", ms=3.4, mfc="white", mec="black", mew=0.45, ls="none", label="World Cup match"),
         Line2D([], [], marker="D", ms=2.6, mfc="white", mec="black", mew=0.45, ls="none", label="Fan Festival"),
         Line2D([], [], marker="s", ms=2.4, mfc="white", mec="black", mew=0.45, ls="none", label="fan zone"),
         Line2D([], [], marker="o", ms=2.2, mfc="white", mec="black", mew=0.45, ls="none", label="Dodgers home game"),
         Line2D([], [], color="black", lw=0.6, ls=(0, (2, 1.2)), label="AQMD particle advisory")]
    fig.legend(handles=h, loc="lower left", bbox_to_anchor=(0.01, 0.0), ncol=4, fontsize=5.2, frameon=False, handlelength=1.3, handletextpad=0.4, columnspacing=0.6, borderaxespad=0.1, labelspacing=0.3)
    fig.savefig(FIGURES / "aqi_timeline.pdf"); fig.savefig(FIGURES / "aqi_timeline.png", dpi=300)
    plt.close(fig)

# ============================== SI figures ==================================================================
def fig_skill():
    sk = pd.read_csv(PROCESSED / "skill_window.csv"); ch = pd.read_csv(PROCESSED / "champion_counts_window.csv")
    from level_engine import MODELS, MODEL_NAMES, COMBOS, COMBO_NAMES, DISPLAY_ORDER, FAMILY
    _SHORT = {"champion": "champion", "mix_invsq": "mix: inverse-sq.-error", "mix_softmax": "mix: softmax", "mix_top3": "mix: top 3", "median_all": "median of all 24", "mean_all": "mean of all 24", "comb": "Comb (ETS x3)", "oracle": "oracle (hindsight)"}
    fig, axs = plt.subplots(1, 2, figsize=(6.6, 4.6), gridspec_kw=dict(width_ratios=[1.35, 1], wspace=0.42, left=0.2, right=0.99, bottom=0.1, top=0.96))
    ax = axs[0]
    keys = DISPLAY_ORDER + COMBOS
    names = [f"{m} {MODEL_NAMES[m]}" for m in DISPLAY_ORDER] + [_SHORT[c] for c in COMBOS]
    for h, col, mk in [(1, P["uclaBlue"], "o"), (2, P["uclaDarkestBlue"], "s"), (3, P["uclaDarkerGold"], "^")]:
        v = [float(sk[(sk.model == k) & (sk.h == h)].MALE.iloc[0]) for k in keys]
        ax.plot(v, range(len(keys)), marker=mk, ms=3, color=col, lw=0.6, label=f"{h} day" + ("s" if h > 1 else ""))
    ax.set_yticks(range(len(keys))); ax.set_yticklabels(names, fontsize=6); ax.invert_yaxis()
    ax.set_xlabel("mean absolute log error, all locations, analysis windows"); ax.legend(frameon=False, loc="lower right")
    ax.axhline(len(DISPLAY_ORDER) - 0.5, color="#999999", lw=0.4); ax.grid(axis="x", lw=0.3, color="#DDDDDD")
    ax = axs[1]
    fam_col = {"baseline": "#8E99A4", "extrapolator": P["uclaBlue"], "classical": P["uclaDarkestBlue"], "learner": P["uclaDarkerGold"]}
    c2 = ch[ch.h == 2].set_index("chosen").reindex(DISPLAY_ORDER).fillna(0)
    ax.barh(range(len(DISPLAY_ORDER)), c2.share.values * 100, color=[fam_col[FAMILY[m]] for m in DISPLAY_ORDER], height=0.7)
    ax.set_yticks(range(len(DISPLAY_ORDER))); ax.set_yticklabels([f"{m} {MODEL_NAMES[m]}" for m in DISPLAY_ORDER], fontsize=6); ax.invert_yaxis()
    ax.set_xlabel("share of two-day forecasts as champion (%)"); ax.grid(axis="x", lw=0.3, color="#DDDDDD")
    for a, lab in zip(axs, ["a", "b"]):
        a.text(-0.02, 1.02, lab, transform=a.transAxes, fontweight="bold", fontsize=8, ha="right", va="bottom")
    fig.savefig(FIGURES / "aqi_skill.pdf"); plt.close(fig)

def fig_examples():
    """Three locations and the region over the outer span (11 Jun-27 Aug); the gap between the two analysis windows is shaded."""
    fig, axs = plt.subplots(2, 2, figsize=(6.8, 4.2), gridspec_kw=dict(hspace=0.5, wspace=0.22, left=0.07, right=0.99, bottom=0.09, top=0.94))
    ex = [("L35", "Fairplex, Pomona"), ("L14", "Exposition Park, Coliseum"), ("L30", "Whittier Narrows")]
    # the key names the decision forecast that location_days.csv holds (it once read "softmax-weighted mixture" whatever the selection)
    _dm = json.load(open(PROCESSED / "decision_selection.json"))["decision_forecast"]
    dec_short = {"champion": "champion", "mix_invsq": "error-weighted mixture", "mix_softmax": "softmax mixture", "mix_top3": "top-three mean",
                 "median_all": "median of the twenty-four", "mean_all": "mean of the twenty-four", "M1": "persistence"}.get(_dm, _dm)
    sd = {d: i for i, d in enumerate(span_days)}
    x_all = np.arange(len(span_days))
    gap = [d for d in span_days if not in_win(d)]
    tick_days = ["2026-06-15", "2026-07-01", "2026-07-15", "2026-08-01", "2026-08-15", "2026-08-27"]
    tick_labels = ["15 Jun", "1 Jul", "15 Jul", "1 Aug", "15 Aug", "27 Aug"]
    def deco(ax):
        ax.axhspan(0, 50.5, color=AQI_COLS[0], alpha=0.6, lw=0); ax.axhspan(50.5, 100.5, color=AQI_COLS[1], alpha=0.6, lw=0)
        ax.axhspan(100.5, 150.5, color=AQI_COLS[2], alpha=0.5, lw=0); ax.axhspan(150.5, 200.5, color=AQI_COLS[3], alpha=0.5, lw=0); ax.axhspan(200.5, 240, color=AQI_COLS[4], alpha=0.4, lw=0)
        if gap:
            ax.axvspan(sd[gap[0]] - 0.5, sd[gap[-1]] + 0.5, facecolor="#FFFFFF", alpha=0.65, lw=0, zorder=2)
            ax.text((sd[gap[0]] + sd[gap[-1]]) / 2, 120, "outside the\nanalysis windows", ha="center", va="center", fontsize=5.5, color="#555555", zorder=3)
        for _, a in adv.iterrows():
            ax.axvspan(sd[a.start] - 0.5, sd[a.end] + 0.5, facecolor="none", edgecolor="black", lw=0.6, ls=(0, (2, 1.2)))
        ax.set_xticks([sd[d] for d in tick_days]); ax.set_xticklabels(tick_labels)
        ax.set_xlim(-0.5, len(span_days) - 0.5); ax.set_ylim(0, 238); ax.set_ylabel("daily PM$_{2.5}$ AQI")
    for ax, (lid, name) in zip(axs.flat[:3], ex):
        o = series_full[(series_full.loc_id == lid) & series_full.date.isin(span_days)].set_index("date").aqi.reindex(span_days)
        f = ld[ld.loc_id == lid].set_index("target").sort_index()
        deco(ax)
        for w0, w1 in WINDOWS:
            fw = f[(f.index >= w0) & (f.index <= w1)]
            xf = [sd[t] for t in fw.index]
            ax.fill_between(xf, fw.lo.values, fw.hi.values, color=P["uclaBlue"], alpha=0.18, lw=0)
            ax.plot(xf, fw.yhat.values, color=P["uclaBlue"], lw=0.8, label=f"two-day forecast ({dec_short}) with 80% band" if w0 == WINDOWS[0][0] else None)
        ax.plot(x_all, o.values, color="black", lw=0.6, marker="o", ms=1.4, label="observed daily AQI")
        fl = f[f.band_fc != "ROUTINE"]
        ax.plot([sd[t] for t in fl.index], [228] * len(fl), marker="|", ms=4, color=P["uclaDarkestBlue"], ls="none", mew=0.7, label="flagged (VERIFY or ACT)")
        ax.set_title(name, fontsize=7, loc="left")
    axs.flat[0].legend(frameon=False, loc="upper left", fontsize=6, bbox_to_anchor=(0.0, 0.93))
    ax = axs.flat[3]
    obsLA = series_full[series_full.loc_id.isin(la.loc_id) & series_full.date.isin(span_days)].groupby("date").aqi.max().reindex(span_days)
    fl = ld[(ld.region == "LA") & (ld.band_fc != "ROUTINE")].groupby("target").size().reindex(span_days).fillna(0)
    deco(ax)
    ax.plot(x_all, obsLA.values, color="black", lw=0.7, label="daily maximum over the 35 LA locations")
    ax2 = ax.twinx()
    ax2.bar(x_all, fl.values, color=P["uclaDarkestBlue"], width=0.8, alpha=0.8, label="locations flagged by the two-day forecast")
    ax2.set_ylim(0, 60); ax2.set_ylabel("locations flagged", fontsize=6.5)
    ax.set_title("Los Angeles region, daily maximum and flagged locations", fontsize=7, loc="left")
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, frameon=False, loc="upper left", fontsize=6, bbox_to_anchor=(0.0, 0.93))
    for a, lab in zip(axs.flat, "abcd"):
        a.text(-0.04, 1.03, lab, transform=a.transAxes, fontweight="bold", fontsize=8, ha="right", va="bottom")
    fig.savefig(FIGURES / "aqi_examples.pdf"); plt.close(fig)

def fig_games_window():
    """Two panels: the Olympic dates for every outdoor and covered venue; the Paralympic dates for the Paralympic venues among them."""
    g0, g1 = cfg["period"]["games_window_2026"]; p0, p1 = cfg["period"]["paralympic_window_2026"]
    venLA = ven[(ven.region == "LA") & ven.setting.isin(["outdoor", "covered"])].sort_values("name")
    venP = venLA[venLA.paralympic != ""]
    gd = [d for d in days if g0 <= d <= g1]; pdays = [d for d in days if p0 <= d <= p1]
    fig, axs = plt.subplots(1, 2, figsize=(6.8, 4.6), gridspec_kw=dict(width_ratios=[len(gd) + 9, len(pdays) + 7], wspace=0.9, left=0.22, right=0.97, bottom=0.07, top=0.93))
    f = ld.set_index(["loc_id", "target"])
    def grid(ax, vens, dd, xlabel, title):
        for i, (_, v) in enumerate(vens.iterrows()):
            for j, d in enumerate(dd):
                r = f.loc[(v.loc_id, d)]
                fc = {"ROUTINE": "#FFFFFF", "VERIFY": AQI_COLS[2], "ACT": AQI_COLS[3]}[r.band_fc]
                ec = {"ROUTINE": "#BBBBBB", "VERIFY": "black", "ACT": "black"}[r.band_obs]
                ax.add_patch(Rectangle((j, i), 1, 1, facecolor=fc, edgecolor=ec, lw=0.6 if r.band_obs != "ROUTINE" else 0.3))
                ax.text(j + 0.5, i + 0.5, f"{int(r.y_obs)}", ha="center", va="center", fontsize=5)
        ax.set_xlim(0, len(dd)); ax.set_ylim(len(vens), 0)
        ax.set_yticks(np.arange(len(vens)) + 0.5); ax.set_yticklabels(vens.name, fontsize=6)
        ax.set_xticks(np.arange(len(dd)) + 0.5); ax.set_xticklabels([str(int(d[8:10])) for d in dd], fontsize=6); ax.set_xlabel(xlabel)
        ax.tick_params(length=0); ax.set_title(title, fontsize=7, loc="left")
    grid(axs[0], venLA, gd, "July 2026 (Olympic dates on the 2026 calendar)", "a  Olympic dates, 14–30 July: outdoor and covered venues")
    grid(axs[1], venP, pdays, "August 2026 (Paralympic dates)", "b  Paralympic dates, 15–27 August:\nParalympic venues")
    fig.savefig(FIGURES / "aqi_games_window.pdf"); plt.close(fig)

fig_map(); fig_timeline(); fig_skill(); fig_examples(); fig_games_window()
provenance("code/04_figures.py", ["figures/aqi_map.pdf", "figures/aqi_timeline.pdf", "figures/aqi_skill.pdf", "figures/aqi_examples.pdf", "figures/aqi_games_window.pdf"])
print("figures written")
