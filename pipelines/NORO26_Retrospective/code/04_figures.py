"""04_figures.py -- the main figure's two panels at final size (no titles; the LaTeX caption supplies them) and the SI figures.

figures/noro_trend_hyperion.pdf  (a) the focus plant: weekly median, the decision forecast two weeks ahead with its 80 % band, the
                                 as-issued VERIFY and ACT thresholds, the forecast's outcome week by week (hit, false alarm, miss),
                                 the World Cup, Olympic and Paralympic weeks of 2026
figures/noro_bands.pdf           (b) every plant by week: the observed band and the forecast's outcome; the same windows
figures/noro_map.pdf             SI: the plants, sized by population served, the two Los Angeles County sewersheds named
figures/noro_skill.pdf           SI: skill by model and horizon; champion shares
figures/noro_plants.pdf          SI: every plant's weekly series with the decision forecast and its band
Type is 5-7 pt Latin Modern Sans, lines >= 0.5 pt, vector throughout.
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pathlib
from matplotlib import font_manager
from matplotlib.patches import Rectangle, Polygon, Patch
from matplotlib.lines import Line2D
from matplotlib.legend_handler import HandlerBase
from common import load_config, path, PROCESSED, FIGURES, provenance, BAND_RANK
from level_engine import MODELS, MODEL_NAMES, COMBOS, COMBO_NAMES, DISPLAY_ORDER, FAMILY

cfg = load_config(); S = cfg["source"]; P = cfg["period"]; B = cfg["decision_bands"]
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
plt.rcParams.update({"figure.dpi": 100, "text.hinting": "no_hinting", "font.family": "Latin Modern Sans", "font.size": 6.5, "axes.labelsize": 6.5, "xtick.labelsize": 6, "ytick.labelsize": 6,
                     "legend.fontsize": 5.5, "pdf.fonttype": 42, "axes.linewidth": 0.5, "xtick.major.width": 0.5, "ytick.major.width": 0.5,
                     "xtick.major.size": 2, "ytick.major.size": 2, "lines.linewidth": 0.8})
UCLA_BLUE, UCLA_DBLUE, GOLD, DGOLD = "#2774AE", "#003B5C", "#FFB81C", "#B38600"
BAND_FILL = {"ROUTINE": "#FFFFFF", "VERIFY": "#F5A05A", "ACT": "#C8321E"}
OUT_COLS = {"hit": UCLA_DBLUE, "miss": "#9E2A1C", "false": "#8E99A4"}

pw = pd.read_csv(PROCESSED / "plant_weeks.csv"); weekly = pd.read_csv(PROCESSED / "weekly.csv"); plants = pd.read_csv(PROCESSED / "plants.csv")
summ = json.load(open(PROCESSED / "summary.json")); dm = summ["decision_forecast"]
A0, A1 = P["analysis"]; weeks = [w for w in sorted(weekly.week.unique()) if A0 <= w <= A1]; wx = {w: i for i, w in enumerate(weeks)}
WINS = [(P["world_cup"], "World Cup, 11 Jun–19 Jul", UCLA_BLUE), (P["olympic_2026"], "Olympic dates, 14–30 Jul", "black"), (P["paralympic_2026"], "Paralympic dates, 15–27 Aug", "black")]
ORDER = ["hyperion", "jwpcp", "pointloma", "ontario", "riverside", "indio"]
short = {k: v["short"] for k, v in S["plants"].items()}

def month_ticks(ax, every=3):
    ts = [w for w in weeks if pd.Timestamp(w).day <= 7 and (pd.Timestamp(w).month - 1) % every == 0]
    ax.set_xticks([wx[w] for w in ts]); ax.set_xticklabels([pd.Timestamp(w).strftime("%b %Y") if pd.Timestamp(w).month == 1 else pd.Timestamp(w).strftime("%b") for w in ts], fontsize=5.8)

def glyph(ax, x, y, oc, ms=3.2):
    if oc == "hit": ax.plot(x, y, marker="|", ms=ms, color=OUT_COLS["hit"], mew=0.8, ls="none", zorder=6, clip_on=False)
    elif oc == "false": ax.plot(x, y, marker="|", ms=ms, color=OUT_COLS["false"], mew=0.65, ls="none", zorder=6, clip_on=False)
    elif oc == "miss": ax.plot(x, y, marker="o", ms=1.7, mfc=OUT_COLS["miss"], mec=OUT_COLS["miss"], mew=0, ls="none", zorder=6, clip_on=False)

def brackets(ax, y0=1.03, step=0.085, fs=5.0):
    """the three windows as brackets above the axes (x in data units, y as an axes fraction)"""
    import matplotlib.transforms as mt
    tr = mt.blended_transform_factory(ax.transData, ax.transAxes)
    for k, ((w0, w1), lab, col) in enumerate(WINS):
        x0, x1 = wx[w0] - 0.5, wx[w1] + 0.5; y = y0 + k * step
        ax.plot([x0, x1], [y, y], color=col, lw=1.0, clip_on=False, solid_capstyle="butt", transform=tr)
        ha = "center" if k == 0 else "right"; xt = (x0 + x1) / 2 if k == 0 else x1
        ax.text(xt, y + 0.012, lab, fontsize=fs, ha=ha, va="bottom", color=col, clip_on=False, transform=tr)

# ============================== (a) the focus plant ==============================================================
def fig_trend():
    k = S["focus_plant"]; x = pw[pw.plant == k].set_index("target").reindex(weeks)
    W, H = 3.46, 2.08
    fig = plt.figure(figsize=(W, H)); ax = fig.add_axes([0.105, 0.30, 0.885, 0.50])
    xs = np.arange(len(weeks)); sc = 1e6
    ax.fill_between(xs, x.lo / sc, x.hi / sc, color=UCLA_BLUE, alpha=0.16, lw=0, label="80% band of the forecast")
    ax.plot(xs, x.yhat / sc, color=UCLA_BLUE, lw=0.8, label="two-week forecast (weighted mixture)")
    ax.step(xs, x.thr_verify / sc, where="mid", color=DGOLD, lw=0.7, ls=(0, (3, 1.5)), label=f"VERIFY threshold ({B['q_verify']}th percentile, past year)")
    ax.step(xs, x.thr_act / sc, where="mid", color="#C8321E", lw=0.7, ls=(0, (3, 1.5)), label=f"ACT threshold ({B['q_act']}th percentile, past year)")
    ax.plot(xs, x.y_obs / sc, color="black", lw=0.7, marker="o", ms=1.6, label="observed weekly median")
    ax.set_yscale("log"); ymin = float(np.nanmin([x.lo.min(), x.y_obs.min()])) / sc * 0.8; ymax = float(np.nanmax([x.hi.max(), x.y_obs.max()])) / sc * 1.15
    for i, w in enumerate(weeks):
        glyph(ax, i, ymax * 1.08, x.loc[w, "outcome"] if isinstance(x.loc[w, "outcome"], str) else "")
    ax.set_xlim(-0.5, len(weeks) - 0.5); ax.set_ylim(ymin, ymax * 1.3); month_ticks(ax)
    ax.set_yticks([1, 2, 5, 10, 20, 50, 100]); ax.set_yticklabels(["1", "2", "5", "10", "20", "50", "100"]); ax.minorticks_off()
    ax.set_ylabel("norovirus GII, million copies per g dry solids", fontsize=5.8)
    ax.tick_params(length=2, pad=1.5)
    for sp in ["top", "right"]: ax.spines[sp].set_visible(False)
    brackets(ax)
    h, l = ax.get_legend_handles_labels()
    h += [Line2D([], [], marker="|", ms=4, color=OUT_COLS["hit"], ls="none", mew=0.8), Line2D([], [], marker="|", ms=4, color=OUT_COLS["false"], ls="none", mew=0.65),
          Line2D([], [], marker="o", ms=2, mfc=OUT_COLS["miss"], mec=OUT_COLS["miss"], ls="none")]
    l += ["forecast hit (ticks at the top)", "false alarm", "miss (not flagged)"]
    order = [4, 1, 0, 2, 3, 5, 6, 7]
    fig.legend([h[i] for i in order], [l[i] for i in order], loc="lower left", bbox_to_anchor=(0.0, -0.005), ncol=3, fontsize=4.6, frameon=False, handlelength=1.3, handletextpad=0.35, columnspacing=0.6, labelspacing=0.3)
    fig.savefig(FIGURES / "noro_trend_hyperion.pdf"); fig.savefig(FIGURES / "noro_trend_hyperion.png", dpi=300); plt.close(fig)

# ============================== (b) every plant by week: bands and outcomes ========================================
class RecordHandler(HandlerBase):
    def create_artists(self, legend, orig_handle, xdescent, ydescent, width, height, fontsize, trans):
        out = []; x = xdescent
        for key, frac in [("hit", 0.5), ("miss", 0.25), ("false", 0.25)]:
            out.append(Rectangle((x, ydescent + 0.15 * height), width * frac, 0.7 * height, facecolor=OUT_COLS[key], edgecolor="none", transform=trans)); x += width * frac
        return out

def fig_bands():
    W, H = 3.36, 2.08
    fig = plt.figure(figsize=(W, H))
    left, bottom, top = 0.205, 0.30, 0.76; strip_w, gap = 0.10, 0.035
    ax = fig.add_axes([left, bottom, 0.99 - left - strip_w - gap, top - bottom])
    n = len(ORDER)
    for i, k in enumerate(ORDER):
        x = pw[pw.plant == k].set_index("target").reindex(weeks)
        for j, w in enumerate(weeks):
            bo = x.loc[w, "band_obs"] if isinstance(x.loc[w, "band_obs"], str) else "ROUTINE"
            ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, facecolor=BAND_FILL[bo], edgecolor="none", zorder=1))
            oc = x.loc[w, "outcome"] if isinstance(x.loc[w, "outcome"], str) else ""
            if oc == "hit": ax.plot(j, i, marker="|", ms=4.2, color=OUT_COLS["hit"], mew=0.8, ls="none", zorder=5)
            elif oc == "false": ax.plot(j, i, marker="|", ms=4.2, color=OUT_COLS["false"], mew=0.65, ls="none", zorder=5)
            elif oc == "miss": ax.plot(j, i, marker="o", ms=1.8, mfc=OUT_COLS["miss"], mec=OUT_COLS["miss"], mew=0, ls="none", zorder=5)
        ax.axhline(i + 0.5, color="#DDDDDD", lw=0.4, zorder=2)
    ax.set_xlim(-0.5, len(weeks) - 0.5); ax.set_ylim(n - 0.5, -0.5)
    ax.set_yticks(range(n)); ax.set_yticklabels([short[k] for k in ORDER], fontsize=5.4); month_ticks(ax)
    ax.tick_params(length=2, pad=1.5)
    for sp in ["top", "right"]: ax.spines[sp].set_visible(False)
    brackets(ax, y0=1.03, step=0.085)
    # record strip: plant-weeks by outcome
    axr = fig.add_axes([0.99 - strip_w, bottom, strip_w, top - bottom]); xmax = 0
    for i, k in enumerate(ORDER):
        x = pw[(pw.plant == k) & (pw.filled == 0)]; vc = x.outcome.value_counts(); xx = 0
        for key in ["hit", "miss", "false"]:
            v = int(vc.get(key, 0)); axr.add_patch(Rectangle((xx, i - 0.3), v, 0.6, facecolor=OUT_COLS[key], edgecolor="none")); xx += v
        xmax = max(xmax, xx)
    xmax = 10 * int(np.ceil(xmax / 10))
    axr.set_xlim(0, xmax); axr.set_ylim(n - 0.5, -0.5); axr.set_yticks([]); axr.set_xticks([0, xmax]); axr.set_xticklabels(["0", str(xmax)], fontsize=5.2); axr.tick_params(length=1.5, pad=1.2)
    for sp in ["top", "right", "left"]: axr.spines[sp].set_visible(False)
    axr.set_title("weeks by\noutcome", fontsize=5.2, pad=2, linespacing=0.95)
    h = [Rectangle((0, 0), 1, 1, fc=BAND_FILL["VERIFY"], ec="none", label=f"observed at or above VERIFY ({B['q_verify']}th percentile of the preceding year)"),
         Rectangle((0, 0), 1, 1, fc=BAND_FILL["ACT"], ec="none", label=f"at or above ACT ({B['q_act']}th percentile)"),
         Line2D([], [], marker="|", ms=4, color=OUT_COLS["hit"], ls="none", mew=0.8, label="forecast hit"), Line2D([], [], marker="|", ms=4, color=OUT_COLS["false"], ls="none", mew=0.65, label="false alarm"),
         Line2D([], [], marker="o", ms=2, mfc=OUT_COLS["miss"], mec=OUT_COLS["miss"], ls="none", label="miss (not flagged)"), Rectangle((0, 0), 1, 1, fc=OUT_COLS["hit"], ec="none", label="weeks: hits, misses, false alarms")]
    fig.legend(handles=h, loc="lower left", bbox_to_anchor=(0.0, -0.005), ncol=2, fontsize=4.9, frameon=False, handlelength=1.4, handletextpad=0.4, columnspacing=0.8, labelspacing=0.3, handler_map={h[5]: RecordHandler()})
    fig.savefig(FIGURES / "noro_bands.pdf"); fig.savefig(FIGURES / "noro_bands.png", dpi=300); plt.close(fig)

# ============================== SI: map, skill, every plant =======================================================
def county_polys():
    g = json.load(open(path(cfg["map"]["counties_geojson"]))); out = []
    for f in g["features"]:
        if f["id"] in ("06037", "06059", "06111", "06071", "06065", "06073", "06029", "06025"):
            geom = f["geometry"]; polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
            for poly in polys: out.append(np.array(poly[0]))
    return out

def fig_map():
    ext = cfg["map"]["extent"]; fig, ax = plt.subplots(figsize=(4.6, 3.1)); fig.subplots_adjust(0.01, 0.01, 0.99, 0.99)
    for poly in county_polys(): ax.add_patch(Polygon(poly, closed=True, facecolor="#F4F1EA", edgecolor="#8A8A8A", lw=0.4, zorder=1))
    ax.set_xlim(ext["lon_min"], ext["lon_max"]); ax.set_ylim(ext["lat_min"], ext["lat_max"]); ax.set_aspect(1 / np.cos(np.radians(33.5)))
    off = {"hyperion": (0.05, 0.17, "left"), "jwpcp": (0.08, -0.14, "left"), "ontario": (0.07, 0.12, "left"), "riverside": (0.07, -0.12, "left"), "indio": (0.0, -0.15, "center"), "pointloma": (0.08, 0.0, "left")}
    for r in plants.itertuples():
        s = 14 + 60 * np.sqrt(r.population / 4e6); dx, dy, ha = off[r.plant]
        ax.plot(r.lon, r.lat, marker="o", ms=s / 4, mfc=UCLA_BLUE if r.county == "Los Angeles" else "white", mec=UCLA_DBLUE, mew=0.8, ls="none", zorder=5)
        ax.text(r.lon + dx, r.lat + dy, f"{short[r.plant]}, {r.population/1e6:.1f} M served", fontsize=5.8, ha=ha, va="center", zorder=6)
    ax.set_xticks([]); ax.set_yticks([])
    fig.savefig(FIGURES / "noro_map.pdf"); plt.close(fig)

def fig_skill():
    sk = pd.read_csv(PROCESSED / "skill.csv"); ch = pd.read_csv(PROCESSED / "champion_counts.csv")
    _SHORT = {"champion": "champion", "mix_invsq": "mix: inverse-sq.-error", "mix_softmax": "mix: softmax", "mix_top3": "mix: top 3", "median_all": "median of all 24", "mean_all": "mean of all 24", "comb": "Comb (ETS x3)", "oracle": "oracle (hindsight)"}
    fig, axs = plt.subplots(1, 2, figsize=(6.6, 4.6), gridspec_kw=dict(width_ratios=[1.35, 1], wspace=0.42, left=0.2, right=0.99, bottom=0.1, top=0.96))
    ax = axs[0]; names = DISPLAY_ORDER + COMBOS; labels = [f"{m} {MODEL_NAMES[m]}" for m in DISPLAY_ORDER] + [_SHORT[c] for c in COMBOS]
    for h, col, mk in [(1, UCLA_BLUE, "o"), (2, UCLA_DBLUE, "s"), (3, GOLD, "^")]:
        vals = [sk[(sk.model == m) & (sk.h == h)].MALE.iloc[0] for m in names]
        ax.plot(vals, range(len(names)), marker=mk, ms=3, color=col, lw=0.6, label=f"{h} week" + ("s" if h > 1 else ""))
    ax.set_yticks(range(len(names))); ax.set_yticklabels(labels, fontsize=5.6); ax.invert_yaxis(); ax.axhline(len(MODELS) - 0.5, color="#BBBBBB", lw=0.5)
    ax.set_xlabel("mean absolute log error, analysis period"); ax.legend(frameon=False, loc="lower right"); ax.grid(axis="x", lw=0.3, color="#DDDDDD")
    fam_col = {"baseline": "#8E99A4", "extrapolator": UCLA_BLUE, "classical": UCLA_DBLUE, "learner": GOLD}
    ax = axs[1]; c2 = ch[ch.h == 2].set_index("chosen").reindex(DISPLAY_ORDER).fillna(0)
    ax.barh(range(len(DISPLAY_ORDER)), c2.share * 100, color=[fam_col[FAMILY[m]] for m in DISPLAY_ORDER]); ax.set_yticks(range(len(DISPLAY_ORDER))); ax.set_yticklabels([f"{m} {MODEL_NAMES[m]}" for m in DISPLAY_ORDER], fontsize=5.6); ax.invert_yaxis()
    ax.set_xlabel("share of two-week forecasts as champion (%)"); ax.grid(axis="x", lw=0.3, color="#DDDDDD")
    for a, lab in zip(axs, ["a", "b"]): a.text(-0.02, 1.02, lab, transform=a.transAxes, fontweight="bold", fontsize=8, ha="right", va="bottom")
    fig.savefig(FIGURES / "noro_skill.pdf"); plt.close(fig)

def fig_plants():
    fig, axs = plt.subplots(3, 2, figsize=(6.8, 6.0), gridspec_kw=dict(hspace=0.55, wspace=0.2, left=0.08, right=0.99, bottom=0.1, top=0.95))
    sc = 1e6
    for ax, k, lab in zip(axs.flat, ORDER, "abcdef"):
        x = pw[pw.plant == k].set_index("target").reindex(weeks); xs = np.arange(len(weeks))
        ax.fill_between(xs, x.lo / sc, x.hi / sc, color=UCLA_BLUE, alpha=0.16, lw=0); ax.plot(xs, x.yhat / sc, color=UCLA_BLUE, lw=0.7)
        ax.step(xs, x.thr_verify / sc, where="mid", color=DGOLD, lw=0.6, ls=(0, (3, 1.5))); ax.step(xs, x.thr_act / sc, where="mid", color="#C8321E", lw=0.6, ls=(0, (3, 1.5)))
        ax.plot(xs, x.y_obs / sc, color="black", lw=0.6, marker="o", ms=1.3)
        ax.set_yscale("log"); ymin = float(np.nanmin([x.lo.min(), x.y_obs.min()])) / sc * 0.8; ymax = float(np.nanmax([x.hi.max(), x.y_obs.max()])) / sc * 1.15
        for i, w in enumerate(weeks): glyph(ax, i, ymax * 1.08, x.loc[w, "outcome"] if isinstance(x.loc[w, "outcome"], str) else "", ms=2.8)
        ax.set_xlim(-0.5, len(weeks) - 0.5); ax.set_ylim(ymin, ymax * 1.3); month_ticks(ax, every=6)
        ax.set_yticks([1, 2, 5, 10, 20, 50, 100, 200]); ax.set_yticklabels(["1", "2", "5", "10", "20", "50", "100", "200"]); ax.minorticks_off()
        ax.set_title(f"{lab}  {S['plants'][k]['name']}", fontsize=6.5, loc="left"); ax.set_ylabel("million copies / g", fontsize=5.8)
        for sp in ["top", "right"]: ax.spines[sp].set_visible(False)
    h = [Line2D([], [], color="black", marker="o", ms=1.5, lw=0.6, label="observed weekly median"), Line2D([], [], color=UCLA_BLUE, lw=0.8, label=f"two-week forecast ({summ['decision_name']}) with 80% band"),
         Line2D([], [], color=DGOLD, lw=0.7, ls=(0, (3, 1.5)), label="VERIFY threshold as issued"), Line2D([], [], color="#C8321E", lw=0.7, ls=(0, (3, 1.5)), label="ACT threshold as issued"),
         Line2D([], [], marker="|", ms=4, color=OUT_COLS["hit"], ls="none", mew=0.8, label="hit"), Line2D([], [], marker="|", ms=4, color=OUT_COLS["false"], ls="none", mew=0.65, label="false alarm"),
         Line2D([], [], marker="o", ms=2, mfc=OUT_COLS["miss"], mec=OUT_COLS["miss"], ls="none", label="miss")]
    fig.legend(handles=h, loc="lower center", bbox_to_anchor=(0.5, 0.0), ncol=4, fontsize=5.8, frameon=False, handlelength=1.6, columnspacing=1.2)
    fig.savefig(FIGURES / "noro_plants.pdf"); plt.close(fig)

fig_trend(); fig_bands(); fig_map(); fig_skill(); fig_plants()
print("figures written")
provenance("code/04_figures.py", ["figures/noro_trend_hyperion.pdf", "figures/noro_bands.pdf", "figures/noro_map.pdf", "figures/noro_skill.pdf", "figures/noro_plants.pdf"])
