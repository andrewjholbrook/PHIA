"""
09_figures.py -- the main figure and three appendix figures, in the UCLA blue / gold palette.

figures/trends_decision.{pdf,png}         left panel of the main figure
    top: the importation index (US origins by default, config timeseries.main_panel) for
        2026 as it would have been issued month by month (champion one-month-ahead forecast
        with its 80 % band, next-30-day expected infectious arrivals) and the LA28 scenario
        (baseline network outside the Games travel window, baseline + uplift inside it,
        under the 2026 measles landscape of the same month), the World Cup and LA28 windows,
        and the decision underlays of config timeseries.decision_bands;
    bottom: every Los Angeles County wastewater sample of the same months (HSOC compilation)
        with the days on which measles was detected (from the counts by day,
        wastewater_la_daily.csv).
    The right panel (TikZ map of the United States) is written by code/13_map_usa_tikz.py;
    the world map of the appendix by code/12_map_tikz.py.
figures/importation_landscape.{pdf,png}   appendix (formerly the main figure)
    (a) World Cup 2026 and (b) LA28: every origin airport with attributed passengers
        into Southern California, placed at its effective distance (x) and the forecast
        measles incidence of its origin population (y, log scale); bubble area is the
        expected number of infectious arrivals over the event window; blue = domestic,
        gold = international.  The ten largest contributors are labelled.
    (c) the fifteen origin airports with the largest expected infectious arrivals under
        either scenario: World Cup forecast (blue), World Cup realised with the June-July
        2026 counts (dark tick), LA28 (gold).
figures/forecast_verification.{pdf,png}   appendix
    (a) skill of every model and combination by horizon; (b) how often each model was
        champion; (c) forecast vs realised two-month increment for the forecast issued
        with data through May 2026, with 80 % intervals.
figures/flows_scenarios.{pdf,png}         appendix
    (a) window passengers per origin, LA28 vs World Cup; (b) effective distance, LA28 vs
        World Cup; (c) gravity model: LA28 international shares under the three distance
        elasticities for the largest markets.
figures/network_attribution.{pdf,png}     appendix
    (a) effective distance by number of hops; (b) direct vs connection-attributed
        passengers for the twenty largest gateways.
figures/wastewater_signal.{pdf,png}       appendix
    (a) weekly share of wastewater samples with a measles detection (US, California,
        Southern California); (b) the wastewater state allocation of the US forecast by
        issue month for the largest states, with the mid-June case-count shares;
    (c) every Southern California sewershed sample and its detections.
    Panel (c) needs the sample table, which script 03b writes from the HSOC compilation and
    which is not in the repository. Without it this figure is not drawn again and the files
    of the last full run are kept.
figures/trends_decision_all_origins.{pdf,png}  (or _domestic_only, whichever is not the main panel)
    the left panel for the other scope: config timeseries.main_panel selects whether the
    main figure shows the US-origin part of the index or every origin.
figures/trends_decision_from_<month>.{pdf,png}
    the main panel over timeseries.plot_months_alternative.
"""
from __future__ import annotations

import json

import matplotlib as mpl
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

import forecast_engine as fe
from common import load_config, log

CFG = load_config()
PROC, FIG = CFG["paths"]["processed"], CFG["paths"]["figures"]
PAL = CFG["palette"]
BLUE, DBLUE, LBLUE = PAL["blue"], PAL["darker_blue"], PAL["lighter_blue"]
GOLD, DGOLD = PAL["deep_gold"], PAL["darkest_gold"]
GREY, INK, MUTED, LGREY = PAL["grey"], "#1F2933", "#6B7480", "#C9CED4"
LABELS = {"wc26": CFG["windows"]["wc26"]["label"], "la28": CFG["windows"]["la28"]["label"]}


def setup():
    mpl.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["DejaVu Sans"], "text.hinting": "no_hinting",   # pinned: a machine's matplotlibrc may change them
        "font.size": 8.5, "axes.titlesize": 9.5, "axes.labelsize": 8.5,
        "xtick.labelsize": 7.5, "ytick.labelsize": 7.5, "legend.fontsize": 7.5, "legend.frameon": False,
        "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": LGREY, "axes.linewidth": 0.8,
        "xtick.color": MUTED, "ytick.color": MUTED, "axes.labelcolor": INK, "text.color": INK,
        "grid.color": "#E8EBEE", "grid.linewidth": 0.6, "axes.grid": True, "axes.axisbelow": True,
        "lines.linewidth": 1.6, "figure.dpi": 150, "savefig.dpi": 300, "pdf.fonttype": 42,
    })


def save(fig, name):
    for ext in ("pdf", "png"):
        fig.savefig(FIG / f"{name}.{ext}", bbox_inches="tight")
    plt.close(fig)
    log(f"wrote figures/{name}.pdf/.png")


def panel_label(ax, s, x=-0.08, y=1.04):
    ax.text(x, y, s, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom", ha="left")


# --------------------------------------------------------------------------- #
# main figure
# --------------------------------------------------------------------------- #
def landscape_panel(ax, g: pd.DataFrame, title: str, subtitle: str, k_area: float, n_label: int, ymin: float):
    g = g[g.exp_inf_arrivals.notna() & (g.pax_window >= CFG["network"]["plot_min_passengers"])].copy()
    g["y"] = np.maximum(g.inc_per_million_month, ymin)
    for dom, col, z in [(True, BLUE, 2), (False, GOLD, 3)]:
        h = g[g.domestic == dom]
        ax.scatter(h.d_eff, h.y, s=k_area * h.exp_inf_arrivals + 4, facecolor=col, edgecolor="white",
                   linewidth=0.4, alpha=0.75, zorder=z)
    ax.set_yscale("log")
    ax.set_xlabel("effective distance to Southern California (1 $-$ ln P, most probable path)")
    ax.set_ylabel("forecast measles incidence at origin\n(cases per million residents per month)")
    ax.set_title(title, loc="left", fontweight="bold", pad=16)
    ax.text(0.0, 1.015, subtitle, transform=ax.transAxes, fontsize=7.2, color=MUTED, va="bottom")
    top = g.sort_values("exp_inf_arrivals", ascending=False).head(n_label)
    offsets = [(6, 3), (6, -9), (-26, 3), (6, 9), (-26, -9)]
    placed = []
    for r in top.itertuples():
        # pick the first offset whose label position is not within 0.25 x-units / 0.12 log-units of one already placed
        for dx, dy in offsets:
            px, py = r.d_eff + dx / 60, np.log10(r.y) + dy / 60
            if all(abs(px - qx) > 0.65 or abs(py - qy) > 0.14 for qx, qy in placed):
                break
        placed.append((px, py))
        ax.annotate(f"{r.origin}", (r.d_eff, r.y), xytext=(dx, dy), textcoords="offset points",
                    fontsize=7, color=INK, zorder=5)
    ax.text(0.99, 0.02, f"{len(g)} origin airports with $\\geq$ {CFG['network']['plot_min_passengers']:,} passengers; "
            f"{g.pax_window.sum()/1e6:.2f} M passengers over {int(g.window_days.iloc[0])} days\n"
            f"expected infectious arrivals {g.exp_inf_arrivals.sum():.1f}  [80% interval {g.exp_inf_arrivals_lo.sum():.1f} to {g.exp_inf_arrivals_hi.sum():.1f}]",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7, color=MUTED)


def main_figure(L: pd.DataFrame, num: dict):
    setup()
    fig = plt.figure(figsize=(11, 8.6))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 0.85], hspace=0.50, wspace=0.22)
    axa, axb = fig.add_subplot(gs[0, 0]), fig.add_subplot(gs[0, 1])
    axc = fig.add_subplot(gs[1, :])
    W, A = L[L.scenario == "wc26"], L[L.scenario == "la28"]
    ymin = 0.05
    k_area = 45.0
    landscape_panel(axa, W, f"(a) {LABELS['wc26']}",
                    "observed June 2026 passengers (BTS T-100); forecast issued with data through May 2026", k_area, 10, ymin)
    landscape_panel(axb, A, f"(b) {LABELS['la28']} scenario",
                    "June 2026 baseline grown to 2028 plus Games uplift; the 2026 measles landscape (forecast issued with data through May 2026)", k_area, 10, ymin)
    ymax = max(W.inc_per_million_month.max(), A.inc_per_million_month.max()) * 4
    xmax = max(W[W.pax_window >= CFG["network"]["plot_min_passengers"]].d_eff.max(),
               A[A.pax_window >= CFG["network"]["plot_min_passengers"]].d_eff.max()) + 0.5
    for ax in (axa, axb):
        ax.set_ylim(ymin * 0.7, ymax); ax.set_xlim(0.5, xmax)
        ax.yaxis.set_major_formatter(mpl.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
    axb.set_ylabel("")
    handles = [Line2D([], [], marker="o", ls="", color=BLUE, markersize=6, alpha=0.8, label="domestic origin (US)"),
               Line2D([], [], marker="o", ls="", color=GOLD, markersize=6, alpha=0.8, label="international origin")]
    for v in [0.1, 1, 5]:
        handles.append(Line2D([], [], marker="o", ls="", color=GREY, alpha=0.45, markeredgecolor="white",
                              markersize=np.sqrt(k_area * v + 4), label=f"{v:g} expected infectious arrival{'s' if v != 1 else ''} (bubble area)"))
    fig.canvas.draw()
    y_leg = axa.get_position().y0 - 0.075          # just below the x-axis labels of the top row
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, y_leg), ncol=5, handletextpad=0.6,
               columnspacing=1.6, borderaxespad=0.0, frameon=False)
    # (c) ranking
    top = (L[L.scenario.isin(["wc26", "la28"])].groupby("origin").exp_inf_arrivals.max()
           .sort_values(ascending=False).head(15).index.tolist())
    Wt = W.set_index("origin").reindex(top); At = A.set_index("origin").reindex(top)
    y = np.arange(len(top))[::-1]
    floor = 0.003
    axc.barh(y + 0.2, Wt.exp_inf_arrivals.fillna(floor).clip(lower=floor), left=floor, height=0.38, color=BLUE,
             label=f"{LABELS['wc26']}: forecast, {int(W.window_days.iloc[0])}-day window")
    axc.barh(y - 0.2, At.exp_inf_arrivals.fillna(floor).clip(lower=floor), left=floor, height=0.38, color=GOLD,
             label=f"{LABELS['la28']} scenario, {int(A.window_days.iloc[0])}-day window")
    for tbl, off, col in [(Wt, 0.2, DBLUE), (At, -0.2, DGOLD)]:
        lo = np.maximum(tbl.exp_inf_arrivals_lo, floor); hi = tbl.exp_inf_arrivals_hi; mid = tbl.exp_inf_arrivals
        axc.errorbar(mid, y + off, xerr=[np.maximum(mid - lo, 0).fillna(0), np.maximum(hi - mid, 0).fillna(0)],
                     fmt="none", ecolor=col, elinewidth=0.8, capsize=2, alpha=0.9)
    axc.scatter(Wt.exp_inf_arrivals_realized.clip(lower=floor), y + 0.2, marker="|", s=110, color=INK, zorder=5, linewidths=1.4,
                label="World Cup: same flows with the realised June-July 2026 incidence")
    axc.set_yticks(y)
    axc.set_yticklabels([f"{o}  {Wt.city[o] if isinstance(Wt.city[o], str) else At.city[o]}, "
                         f"{(Wt.country[o] if isinstance(Wt.country[o], str) else At.country[o])}" for o in top], fontsize=7.5)
    axc.set_xscale("log"); axc.set_xlim(floor, 40)
    axc.xaxis.set_major_formatter(mpl.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
    axc.set_xlabel("expected infectious measles arrivals over the event window (bars: champion forecast; whiskers: 80% interval; log scale)")
    axc.set_title("(c) Fifteen origin airports with the largest expected infectious arrivals under either scenario", loc="left", fontweight="bold")
    axc.legend(loc="lower right")
    axc.grid(axis="y", visible=False)
    save(fig, "importation_landscape")


# --------------------------------------------------------------------------- #
# appendix: forecast verification
# --------------------------------------------------------------------------- #
def forecast_figure(S: pd.DataFrame, T: pd.DataFrame, shares: pd.DataFrame):
    setup()
    fig, axes = plt.subplots(1, 3, figsize=(12, 6.6), gridspec_kw=dict(width_ratios=[1.25, 0.8, 1.0], wspace=0.45))
    # (a) skill
    order = fe.DISPLAY_ORDER + fe.COMBOS + [fe.ORACLE]
    short = {m: m.replace(" (pooled)", "").replace(" (rate)", "").replace("Mixture: ", "mix: ").replace(" (winner-take-all)", "")
             .replace(" (best single, hindsight)", " (hindsight)").replace("Comb (ETS simple, Holt, damped)", "Comb (ETS x3)") for m in order}
    P = T.pivot(index="model", columns="horizon", values="male_inc").reindex(order)
    y = np.arange(len(order))[::-1]
    cols = {1: LBLUE, 2: BLUE, 3: DBLUE}
    for i, h in enumerate(P.columns):
        axes[0].barh(y + (1 - i) * 0.27, P[h], height=0.26, color=cols[h], label=f"{h}-month horizon")
    labs = [short[m] for m in order]
    labs[0] += " (" + " / ".join(f"{P.loc['M1 persistence', h]:.1f}" for h in P.columns) + ")"
    axes[0].set_yticks(y); axes[0].set_yticklabels(labs, fontsize=7)
    axes[0].set_xlabel("mean absolute log error of the forecast increment (lower is better)")
    axes[0].set_title("(a) Skill over all resolved forecasts, 189 countries", loc="left", fontweight="bold")
    axes[0].legend(loc="lower right"); axes[0].grid(axis="y", visible=False)
    axes[0].set_xlim(0, min(P.drop("M1 persistence").max().max() * 1.15, 1.6))
    # (b) champion shares (horizon 2)
    fam_col = {"baseline": GREY, "extrapolator": BLUE, "classical": LBLUE, "learner": GOLD}
    sh = shares[shares.horizon == CFG["forecast"]["horizon_used"]].set_index("champion").share.reindex(fe.DISPLAY_ORDER).fillna(0)
    y2 = np.arange(len(fe.DISPLAY_ORDER))[::-1]
    axes[1].barh(y2, sh.values, color=[fam_col[fe.FAMILY[m]] for m in fe.DISPLAY_ORDER])
    axes[1].set_yticks(y2); axes[1].set_yticklabels([short[m] for m in fe.DISPLAY_ORDER], fontsize=7)
    axes[1].set_xlabel("share of issue months as champion")
    axes[1].set_title(f"(b) Champions, {CFG['forecast']['horizon_used']}-month horizon", loc="left", fontweight="bold")
    axes[1].grid(axis="y", visible=False)
    # (c) forecast vs realised, WC26 issue
    v = S[(S.scenario == "wc26") & S.truth_inc.notna()].copy()
    v = v[np.maximum(v.pred_inc, v.truth_inc) >= 10]
    x = v.truth_inc + 1; yv = v.pred_inc + 1
    ax = axes[2]
    ax.errorbar(x, yv, yerr=[np.maximum(yv - (v.lo80_inc + 1), 0), np.maximum(v.hi80_inc + 1 - yv, 0)],
                fmt="o", ms=3.5, color=BLUE, ecolor=LBLUE, elinewidth=0.7, capsize=0, alpha=0.9)
    lim = [5, max(x.max(), yv.max()) * 2]
    ax.plot(lim, lim, color=GREY, lw=0.8, ls="--")
    ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lim); ax.set_ylim(lim)
    for r in v.sort_values("pred_inc", ascending=False).head(8).itertuples():
        ax.annotate(r.iso3, (r.truth_inc + 1, r.pred_inc + 1), xytext=(4, 2), textcoords="offset points", fontsize=6.5)
    cov = (v.in80 == 1).mean()
    ax.set_xlabel("realised cases, June-July 2026 (WHO)"); ax.set_ylabel("forecast cases, June-July 2026 (issued end of May)")
    ax.set_title(f"(c) The World Cup forecast, {len(v)} countries", loc="left", fontweight="bold")
    ax.text(0.97, 0.03, f"80% interval covered the outcome\nin {100*cov:.0f}% of these countries", transform=ax.transAxes,
            va="bottom", ha="right", fontsize=7, color=MUTED)
    save(fig, "forecast_verification")


# --------------------------------------------------------------------------- #
# appendix: flows and gravity
# --------------------------------------------------------------------------- #
def flows_figure(L: pd.DataFrame, U: pd.DataFrame):
    setup()
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.0), gridspec_kw=dict(wspace=0.38))
    W = L[L.scenario == "wc26"].set_index("origin"); A = L[L.scenario == "la28"].set_index("origin")
    both = W.join(A[["pax_window", "pax_per_day", "d_eff"]], rsuffix="_la28", how="inner")
    both = both[(both.pax_window > 100) & (both.pax_window_la28 > 100)]
    ax = axes[0]
    for dom, col, lab in [(True, BLUE, "domestic"), (False, GOLD, "international")]:
        h = both[both.domestic == dom]
        ax.scatter(h.pax_per_day, h.pax_per_day_la28, s=8, color=col, alpha=0.6, label=lab)
    lim = [both[["pax_per_day", "pax_per_day_la28"]].min().min() * 0.8, both[["pax_per_day", "pax_per_day_la28"]].max().max() * 1.3]
    ax.plot(lim, lim, color=GREY, lw=0.8, ls="--"); ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("World Cup: passengers per day (June 2026)"); ax.set_ylabel("LA28 scenario: passengers per day")
    ax.set_title("(a) Flows per origin airport", loc="left", fontweight="bold"); ax.legend(loc="upper left")
    ri = both[~both.domestic]; rd = both[both.domestic]
    ax.text(0.98, 0.03, f"median ratio LA28 / World Cup:\ninternational {np.median(ri.pax_per_day_la28/ri.pax_per_day):.2f}, "
            f"domestic {np.median(rd.pax_per_day_la28/rd.pax_per_day):.2f}", transform=ax.transAxes, ha="right", va="bottom", fontsize=7, color=MUTED)
    ax = axes[1]
    for dom, col, lab in [(True, BLUE, "domestic"), (False, GOLD, "international")]:
        h = both[both.domestic == dom]
        ax.scatter(h.d_eff, h.d_eff_la28, s=8, color=col, alpha=0.6, label=lab)
    lim = [both[["d_eff", "d_eff_la28"]].min().min() - 0.3, both[["d_eff", "d_eff_la28"]].max().max() + 0.3]
    ax.plot(lim, lim, color=GREY, lw=0.8, ls="--")
    ax.set_xlabel("World Cup network: effective distance"); ax.set_ylabel("LA28 network: effective distance")
    ax.set_title("(b) Effective distance per origin airport", loc="left", fontweight="bold")
    ax.text(0.98, 0.03, f"median change {np.median(both.d_eff_la28 - both.d_eff):+.2f}\n(international {np.median(ri.d_eff_la28 - ri.d_eff):+.2f})",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=7, color=MUTED)
    ax = axes[2]
    top = U.sort_values("share_intl", ascending=False).head(12)
    y = np.arange(len(top))[::-1]
    ax.barh(y + 0.27, top.share_intl_LAfit, height=0.26, color=LBLUE, label="LA routine fit ($d\\approx-2$)")
    ax.barh(y, top.share_intl, height=0.26, color=GOLD, label=f"used ($d={CFG['la28']['distance_elasticity']}$)")
    ax.barh(y - 0.27, top.share_intl_Games, height=0.26, color=DBLUE, label="Paris-calibrated ($d\\approx-0.2$)")
    ax.set_yticks(y); ax.set_yticklabels(top.iso3, fontsize=7.5)
    ax.set_xlabel("share of LA28 international visitors")
    ax.set_title("(c) Gravity model: distance elasticity", loc="left", fontweight="bold"); ax.legend(loc="lower right")
    ax.grid(axis="y", visible=False)
    save(fig, "flows_scenarios")


# --------------------------------------------------------------------------- #
# appendix: network
# --------------------------------------------------------------------------- #
def network_figure(D: pd.DataFrame, F: pd.DataFrame):
    setup()
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), gridspec_kw=dict(width_ratios=[1, 1.3], wspace=0.3))
    ax = axes[0]
    for h, col in zip([1, 2, 3, 4], [DBLUE, BLUE, LBLUE, GOLD]):
        sel = D[D.hops == h] if h < 4 else D[D.hops >= 4]
        ax.hist(sel.d_eff, bins=np.arange(0, 22, 0.5), color=col, alpha=0.85, label=f"{h} hop{'s' if h > 1 else ''}" if h < 4 else "4+ hops",
                histtype="stepfilled", edgecolor="white", linewidth=0.3, stacked=False)
    ax.set_xlabel("effective distance to Southern California"); ax.set_ylabel("airports")
    ax.set_title("(a) Effective distance by hops on the most probable path", loc="left", fontweight="bold"); ax.legend()
    ax = axes[1]
    top = F.sort_values("total", ascending=False).head(20)
    y = np.arange(len(top))[::-1]
    ax.barh(y, top.direct, color=BLUE, label="own origin (non-stop, minus connecting share)")
    ax.barh(y, top.via_connection, left=top.direct, color=GOLD, label="attributed through one connection")
    ax.set_yticks(y); ax.set_yticklabels(top.origin, fontsize=7.5); ax.grid(axis="y", visible=False)
    ax.set_xlabel("passengers into Southern California, June 2026")
    ax.set_title("(b) Twenty largest origins after one-stop attribution", loc="left", fontweight="bold")
    ax.legend(loc="lower right", frameon=True, framealpha=0.95, edgecolor="white")
    save(fig, "network_attribution")


# --------------------------------------------------------------------------- #
# appendix: the wastewater signal
# --------------------------------------------------------------------------- #
def wastewater_figure():
    """(a) weekly share of samples with a measles detection, United States / California /
    Southern California; (b) the wastewater state allocation of the US forecast by issue
    month for the largest states; (c) every Southern California sewershed sample with its
    detections."""
    samples = PROC / "wastewater_samples.csv.gz"
    if not samples.exists():
        if not all((FIG / f"wastewater_signal.{e}").exists() for e in ("pdf", "png")):
            raise SystemExit("figures/wastewater_signal.pdf and .png cannot be drawn without data/processed/wastewater_samples.csv.gz "
                             "(script 03b writes it from the HSOC compilation, which is available on request), and the files of "
                             "the last full run are not here")
        log("figures/wastewater_signal: not drawn again. Panel (c) needs the sample table that script 03b writes from the HSOC "
            "compilation (available on request, see data/README.md); the files of the last full run are kept")
        return
    setup()
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.9), gridspec_kw=dict(width_ratios=[1.1, 1.0, 1.25], wspace=0.35))
    Wk = pd.read_csv(PROC / "wastewater_weekly.csv", parse_dates=["week"])
    ax = axes[0]
    for reg, col, lw, roll in [("US", DBLUE, 1.8, 1), ("California", BLUE, 1.3, 1), ("Southern California", GOLD, 1.3, 4)]:
        g = Wk[Wk.region == reg].sort_values("week")
        y = 100 * g.rate.rolling(roll, center=True, min_periods=1).mean()
        ax.plot(g.week, y, color=col, lw=lw, label=f"{reg.replace('Southern California', 'Southern Calif.')}, {int(g.n_samples.sum()):,} samples" + (" (4-week mean)" if roll > 1 else ""))
    ax.set_ylabel("samples with a measles detection (%)"); ax.set_ylim(bottom=0)
    ax.xaxis.set_major_locator(mdates.MonthLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.set_title("(a) Weekly detection rate, 2026", loc="left", fontweight="bold"); ax.legend(loc="upper right", fontsize=6.5)
    ax = axes[1]
    M = pd.read_csv(PROC / "wastewater_state_monthly.csv")
    top = M.groupby("state_iso").share_of_national.max().sort_values(ascending=False).head(6).index
    issues = sorted(M.issue.unique()); xi = {k: i for i, k in enumerate(issues)}
    cols = [DBLUE, BLUE, LBLUE, GOLD, DGOLD, GREY]
    for st, col in zip(top, cols):
        g = M[M.state_iso == st].sort_values("issue")
        ax.plot(g.issue.map(xi), 100 * g.share_of_national, color=col, lw=1.5, marker="o", ms=3, label=g.region_name.iloc[0])
    sub = pd.read_csv(PROC / "subnational_shares.csv")
    cs = sub[(sub.iso3 == "USA") & (sub.snapshot == "wc26")]
    xs = xi[CFG["forecast"]["wc26_issue"]] + 0.5
    for r in cs.itertuples():
        if r.region_iso in set(top):
            ax.scatter(xs, 100 * r.share_of_national, marker="x", s=30, color=INK, zorder=5)
    ax.scatter([], [], marker="x", s=30, color=INK, label="case-count share, mid-June")
    ax.set_xticks(list(xi.values())); ax.set_xticklabels([pd.Timestamp(k + "-01").strftime("%b") for k in issues])
    ax.set_xlabel("issue month (samples of the 60 days to its end)")
    ax.set_ylabel("share of the US forecast allocated to the state (%)")
    ax.set_title("(b) State allocation by issue month", loc="left", fontweight="bold")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, fontsize=6.3, columnspacing=1.0, handlelength=1.6)
    ax = axes[2]
    S = pd.read_csv(samples, parse_dates=["date"], dtype={"county_fips_first": str})
    sc = S[S.county_fips_first.isin(CFG["wastewater"]["socal_county_fips"])].copy()
    names = {"06037": "Los Angeles", "06059": "Orange", "06073": "San Diego", "06065": "Riverside", "06071": "San Bernardino", "06111": "Ventura"}
    sc["label"] = sc.county_fips_first.map(names) + ": " + sc.plant_name.str.replace(", CA", "").str.slice(0, 22)
    order = sc.groupby("label").agg(n=("detected", "size"), d=("detected", "sum"), c=("county_fips_first", "first")).sort_values(["c", "n"], ascending=[True, False])
    ypos = {lab: i for i, lab in enumerate(order.index[::-1])}
    sc["y"] = sc.label.map(ypos)
    neg, pos = sc[~sc.detected], sc[sc.detected]
    ax.scatter(neg.date, neg.y, marker="|", s=18, color=LGREY, linewidths=0.7, zorder=2)
    ax.scatter(pos.date, pos.y, marker="o", s=22, color=DBLUE, edgecolor="white", linewidth=0.5, zorder=4)
    ax.set_yticks(list(ypos.values())); ax.set_yticklabels(list(ypos.keys()), fontsize=6.3)
    ax.xaxis.set_major_locator(mdates.MonthLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.set_title(f"(c) Southern California sewersheds: {len(sc):,} samples, {int(sc.detected.sum())} detections", loc="left", fontweight="bold")
    ax.grid(axis="y", visible=False)
    save(fig, "wastewater_signal")


# --------------------------------------------------------------------------- #
# main figure, left panel: trends with decision underlays
# --------------------------------------------------------------------------- #
def decision_underlays(ax, ymax, label_x, bands=None):
    bands = bands or CFG["timeseries"]["decision_bands"]
    fills = [LBLUE, PAL["gold"], GOLD]
    alphas = [0.16, 0.20, 0.15]
    lo = 0.0
    for b, col, al in zip(bands, fills, alphas):
        hi = ymax if b["upper"] is None else min(b["upper"], ymax)
        ax.axhspan(lo, hi, color=col, alpha=al, lw=0, zorder=0)
        ax.text(label_x, (lo + hi) / 2, b["name"], fontsize=5.8, fontweight="bold", color=INK, va="center", ha="left",
                transform=ax.get_yaxis_transform(), clip_on=False)
        lo = hi


def event_window(ax, w, ymax, label):
    a, b = pd.Timestamp(w["start"]), pd.Timestamp(w["end"]) + pd.Timedelta(days=1)
    for x in (a, b):
        ax.axvline(x, color=GREY, lw=0.9, ls="--", zorder=2)
    ax.annotate("", (a, ymax * 1.0), (b, ymax * 1.0), arrowprops=dict(arrowstyle="<->", color=GREY, lw=0.8, shrinkA=0, shrinkB=0))
    ax.text(a + (b - a) / 2, 1.015, label, ha="center", va="bottom", fontsize=5.6, color=GREY, transform=ax.get_xaxis_transform(), clip_on=False)


def wastewater_strip(ax, x0, x1):
    """Los Angeles County sewershed samples (HSOC compilation): one tick per sample, a filled
    marker where measles RNA was detected. Drawn from the counts by day (script 03b)."""
    la = pd.read_csv(PROC / "wastewater_la_daily.csv", parse_dates=["date"]).sort_values("date")
    la = la[(la.date >= x0) & (la.date < x1)]
    neg = pd.Series(np.repeat(la.date.values, (la.n_samples - la.n_detections).values))     # one entry per sample without a detection
    pos = pd.Series(np.repeat(la.date.values, la.n_detections.values))                     # one entry per detection
    ax.vlines(neg, 0.06, 0.40, color=LGREY, lw=0.6, zorder=2)
    ax.vlines(pos, 0.06, 0.40, color=DBLUE, lw=0.9, zorder=3)
    ax.scatter(pos, np.full(len(pos), 0.56), s=13, color=DBLUE, edgecolor="white", linewidth=0.5, zorder=4)
    # label runs of detections (gaps of at most three days) once
    dates = sorted(pos.unique())
    runs = []
    for d in dates:
        if runs and (d - runs[-1][-1]).days <= 3:
            runs[-1].append(d)
        else:
            runs.append([d])
    for r in runs:
        a, b = r[0], r[-1]
        lab = a.strftime("%-d %b") if a == b else f"{a.strftime('%-d')}-{b.strftime('%-d %b')}"
        ax.text(a + (b - a) / 2, 0.72, lab, ha="center", va="bottom", fontsize=5.2, color=DBLUE, fontweight="bold")
    last = la.date.max()
    if last < x1 - pd.Timedelta(days=3):
        ax.text(last + pd.Timedelta(days=2), 0.23, "data through\n" + last.strftime("%-d %b"), fontsize=4.8, color=MUTED, va="center", ha="left")
    ax.set_ylim(0, 1.0); ax.set_yticks([])
    ax.set_ylabel("LA County sewersheds\n(HSOC wastewater data)\ntick: sample\ndot: measles detected", fontsize=5.0,
                  rotation=0, ha="right", va="center", labelpad=4, color=INK)
    ax.grid(False)
    ax.spines["left"].set_visible(False)


def trends_figure(months=None, name="trends_decision", domestic_only=False, bands=None):
    """Top: the 2026 index as issued and the LA28 scenario under the 2026 measles landscape,
    both with 80 % bands, on one calendar axis.  Bottom: the Los Angeles County wastewater
    samples of the same months, the local signal the index is reconciled against."""
    setup()
    mpl.rcParams.update({"font.size": 6.6, "axes.titlesize": 7.4, "axes.labelsize": 6.6, "xtick.labelsize": 6.2,
                         "ytick.labelsize": 6, "legend.fontsize": 6.0})
    TS = CFG["timeseries"]
    months = months or TS["plot_months"]
    T26 = pd.read_csv(PROC / "importation_timeseries_2026.csv")
    T26 = T26[T26.period.isin(months)].reset_index(drop=True)
    T28 = pd.read_csv(PROC / "importation_timeseries_la28.csv", parse_dates=["date"])
    if domestic_only:      # the US-origin part of the index alone (exploratory variant)
        for T in (T26, T28):
            for c in ("", "_lo", "_hi"):
                T[f"exp_30d{c}"] = T[f"exp_30d_domestic{c}"]
    # LA28 dates are drawn on the 2026 calendar so that the two summers share one axis
    T28 = T28[~((T28.date.dt.month == 2) & (T28.date.dt.day == 29))]       # 2028 is a leap year, 2026 is not
    x28 = T28.date.map(lambda d: d.replace(year=2026))
    fig = plt.figure(figsize=(3.4, 4.5))
    gs = fig.add_gridspec(2, 1, height_ratios=[3.5, 1.0], hspace=0.08)
    ax = fig.add_subplot(gs[0]); axw = fig.add_subplot(gs[1], sharex=ax)
    # the axis follows the point forecasts; a band wider than that is clipped at the top
    ymax = min(max(T26.exp_30d_hi.max(), T28.exp_30d_hi.max()) * 1.22, max(T26.exp_30d.max(), T28.exp_30d.max()) * 1.9)
    starts = pd.to_datetime(T26.period + "-01"); ends = starts + pd.offsets.MonthEnd(0) + pd.Timedelta(days=1)
    x26 = list(starts) + [ends.iloc[-1]]
    step = lambda v: list(v) + [v.iloc[-1]]
    ax.fill_between(x26, step(T26.exp_30d_lo), step(T26.exp_30d_hi), step="post", color=BLUE, alpha=0.22, lw=0, zorder=2)
    ax.fill_between(x28, T28.exp_30d_lo, T28.exp_30d_hi, color=GOLD, alpha=0.22, lw=0, zorder=2)
    ax.step(x26, step(T26.exp_30d), where="post", color=DBLUE, lw=2.3, zorder=4)
    ax.plot(x28, T28.exp_30d, color=GOLD, lw=1.3, zorder=4)      # thinner, on top: both show where they coincide
    for xs, v in zip(starts, T26.exp_30d):
        ax.plot(xs, v, marker="o", ms=2.6, color=DBLUE, zorder=5)
    # event windows as brackets at the top
    for key, col, lab, y in [("wc26", DBLUE, "World Cup matches, 11 Jun - 19 Jul 2026", 0.955),
                             ("la28", DGOLD, "LA28 travel window, 7 Jul - 6 Aug 2028", 0.875)]:
        w = CFG["windows"][key]
        a = pd.Timestamp(w["start"]).replace(year=2026); b = (pd.Timestamp(w["end"]) + pd.Timedelta(days=1)).replace(year=2026)
        ax.annotate("", (a, y), (b, y), xycoords=("data", "axes fraction"), textcoords=("data", "axes fraction"),
                    arrowprops=dict(arrowstyle="|-|", color=col, lw=0.9, mutation_scale=2.5, shrinkA=0, shrinkB=0), annotation_clip=False)
        ax.text(a + (b - a) / 2, y + 0.012, lab, ha="center", va="bottom", fontsize=5.4, color=col,
                transform=ax.get_xaxis_transform(), clip_on=False)
    decision_underlays(ax, ymax, 1.01, bands)
    ax.set_xlim(starts.iloc[0], ends.iloc[-1]); ax.set_ylim(0, ymax)
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonthday=16))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%B" if len(months) <= 4 else "%b"))
    ax.xaxis.set_minor_locator(mdates.MonthLocator()); ax.tick_params(axis="x", which="major", length=0, labelbottom=False)
    axw.xaxis.set_major_locator(mdates.MonthLocator(bymonthday=16))
    axw.xaxis.set_major_formatter(mdates.DateFormatter("%B" if len(months) <= 4 else "%b"))
    axw.xaxis.set_minor_locator(mdates.MonthLocator()); axw.tick_params(axis="x", which="major", length=0)
    ax.set_ylabel(("expected infectious measles arrivals from US origins\ninto Southern California, next 30 days" if domestic_only
                   else "expected infectious measles arrivals from all origins\ninto Southern California, next 30 days"))
    ax.set_title("(a) Running forecasts and the local signal", loc="left", fontweight="bold", pad=6)
    from matplotlib.legend_handler import HandlerTuple
    h = [(mpl.patches.Patch(color=BLUE, alpha=0.22), Line2D([], [], color=DBLUE, lw=1.9)),
         (mpl.patches.Patch(color=GOLD, alpha=0.22), Line2D([], [], color=GOLD, lw=1.9))]
    labels = ["2026: forecast issued at the end of each month, with 80% band",
              "LA28: 2028 flows with the 2026 measles landscape, with 80% band"]
    axw.legend(h, labels, handler_map={tuple: HandlerTuple(ndivide=1, pad=0)}, loc="upper center",
               bbox_to_anchor=(0.5, -0.40), ncol=1, frameon=False, handlelength=2.4, handletextpad=0.7, labelspacing=0.5)
    ax.grid(False)
    wastewater_strip(axw, starts.iloc[0], ends.iloc[-1])
    save(fig, name)


def main():
    TS = CFG["timeseries"]
    dom = TS.get("main_panel", "domestic") == "domestic"
    b_dom, b_all = TS["decision_bands"], TS.get("decision_bands_all_origins", TS["decision_bands"])
    # main panel, and the other variant for the appendix
    trends_figure(TS["plot_months"], "trends_decision", domestic_only=dom, bands=b_dom if dom else b_all)
    trends_figure(TS["plot_months"], "trends_decision_all_origins" if dom else "trends_decision_domestic_only",
                  domestic_only=not dom, bands=b_all if dom else b_dom)
    if TS.get("plot_months_alternative"):
        first = pd.Timestamp(TS["plot_months_alternative"][0] + "-01").strftime("%B").lower()
        trends_figure(TS["plot_months_alternative"], f"trends_decision_from_{first}", domestic_only=dom, bands=b_dom if dom else b_all)
    L = pd.read_csv(PROC / "importation_landscape.csv")
    num = json.load(open(PROC / "summary_numbers.json"))
    main_figure(L, num)
    S = pd.read_csv(PROC / "forecast_scenarios.csv"); T = pd.read_csv(PROC / "forecast_skill.csv")
    shares = pd.read_csv(PROC / "champion_shares.csv")
    forecast_figure(S, T, shares)
    U = pd.read_csv(PROC / "la28_country_uplift.csv")
    flows_figure(L, U)
    D = pd.read_csv(PROC / "effective_distance_wc26.csv"); F = pd.read_csv(PROC / "flows_wc26.csv")
    network_figure(D, F)
    wastewater_figure()


if __name__ == "__main__":
    main()
