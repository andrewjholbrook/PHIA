"""
08_importation.py -- expected infectious measles arrivals into Southern California, by origin
airport, for the two flow scenarios.

    E_i = passengers_i(window) x incidence_i x D_inf x m

    passengers_i   attributed passengers from origin airport i during the event window
                   (flows_wc26.csv / flows_la28.csv)
    incidence_i    forecast measles cases per person per day at the origin: the champion
                   forecast of the country's h-month increment (forecast_scenarios.csv),
                   divided by h months and by 30.44 days, divided by population; for the
                   United States the national forecast is first spread over states by the
                   wastewater detections of the 60 days before the issue date
                   (wastewater_state_shares.csv, script 03b; config
                   measles.domestic_allocation = wastewater), or, as a sensitivity, by the
                   hand-curated case-count snapshots (subnational_shares.csv,
                   domestic_allocation = state_shares); for Mexico the hand-curated
                   Jalisco / Mexico City shares are always used.  An airport in Utah or
                   Jalisco therefore carries its state's incidence and other airports the
                   rest-of-country incidence
    D_inf          days a case is infectious (measles.infectious_days, 8)
    m              under-ascertainment multiplier (measles.ascertainment_multiplier, 1)

    E_i is the expected number of arriving passengers who are infectious during the
    window if travellers are infected at the same rate as the origin population.  It is
    an *index* of importation pressure, not a prediction of introductions: travellers
    are not a random sample of the population, exit screening and illness reduce
    travel while infectious, and reported cases understate true incidence.  Lower and
    upper values use the 80 % interval of the forecast increment.

WC26 rows also carry the realised incidence (June-July 2026 WHO counts) so that the
forecast index can be verified after the fact.

Time series (the left panel of the main figure)
    importation_timeseries_2026.csv   the index as it would have been issued month by
        month: for every month m of 2026 the champion one-month-ahead forecast issued with
        data through m-1, applied to that month's attributed passengers (T-100 for
        January-June; the June network for later months), expressed as expected
        infectious arrivals in the next 30 days with its 80 % band, and the realised
        value from the WHO count of month m where it exists.
    importation_timeseries_la28.csv   a daily series for June-August 2028: the June 2026
        network grown to 2028 outside the Games travel window, plus the Games uplift
        inside it, under the 2026 measles landscape of the same calendar month (the
        one-month-ahead forecast issued for June, July and August 2026), and, as a variant,
        under the latest forecast (data through July 2026).

Inputs   flows_wc26.csv, flows_la28.csv, forecast_scenarios.csv, subnational_shares.csv,
         wastewater_state_shares.csv, country_covariates.csv, airports.csv, config (territory_parent);
         for the wastewater macros, the other summaries of script 03b: wastewater_state_monthly.csv,
         wastewater_la_daily.csv, wastewater_repeated.csv, wastewater_summary.json
Outputs  data/processed/importation_landscape.csv   one row per scenario x origin airport
         data/processed/importation_timeseries_2026.csv, importation_timeseries_la28.csv
         data/processed/importation_by_country.csv  aggregated to countries
         data/processed/summary_numbers.json        headline numbers used by the LaTeX text
         tex/numbers.tex                            the same numbers as LaTeX macros
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from common import ROOT, index_to_period, load_config, log, period_to_index, write_csv
from forecast_engine import MODELS as MODELS_ALL

CFG = load_config()
INTERIM, PROC = CFG["paths"]["interim"], CFG["paths"]["processed"]
DAYS_PER_MONTH = 365.25 / 12
D_INF = CFG["measles"]["infectious_days"]
MULT = CFG["measles"]["ascertainment_multiplier"]
PARENT = CFG.get("territory_parent", {})
DOM_ALLOC = CFG["measles"].get("domestic_allocation", "state_shares")   # 'wastewater' or 'state_shares'
WW_FIRST = CFG["wastewater"]["first_issue"]


def subnational_snapshot(src: str, f: dict, snapshot: str, ww_issues: list) -> str | None:
    """Which subnational table applies: for the United States under the wastewater
    allocation, the allocation computed at the forecast's issue month (the last available
    one if the issue is later; None, i.e. national everywhere, if it is earlier than the
    first wastewater month); otherwise the hand-curated snapshot."""
    if src == "USA" and DOM_ALLOC == "wastewater":
        requested = index_to_period(period_to_index(f["issue"]) + int(f.get("stale_months", 0) or 0))
        if not ww_issues or requested < WW_FIRST:
            return None
        return "ww:" + min(requested, ww_issues[-1])
    return snapshot


def origin_incidence(row, fc: dict, sub: pd.DataFrame, pop: pd.Series, snapshot: str, ww_issues: list = ()) -> dict:
    """Cases per person per month at an origin airport (point, lo, hi, realised) and its provenance."""
    iso3 = row.iso3
    src = iso3
    if iso3 not in fc and iso3 in PARENT:
        src = PARENT[iso3]
    if src not in fc:
        return dict(inc=np.nan, inc_lo=np.nan, inc_hi=np.nan, inc_real=np.nan, incidence_source="no series")
    f = fc[src]
    h = f["horizon"]
    nat = {k: f[v] / h for k, v in [("inc", "pred_inc"), ("inc_lo", "lo80_inc"), ("inc_hi", "hi80_inc"),
                                    ("inc_real", "truth_inc")]}
    snap = subnational_snapshot(src, f, snapshot, ww_issues)
    s = sub[(sub.iso3 == src) & (sub.snapshot == snap)] if snap is not None else sub.iloc[0:0]
    if len(s):
        reg = s[s.region_iso == row.region_iso]
        if len(reg):
            r = reg.iloc[0]; share, denom = r.share_of_national, r.population
            how = f"wastewater {snap[3:]}" if snap.startswith("ww:") else "state share"
            prov = f"{src}: {how} {share:.3f} ({r.region_name})"
        else:
            r = s.iloc[0]; share, denom = r.rest_share, r.rest_population
            how = f"wastewater {snap[3:]} unmonitored" if snap.startswith("ww:") else "rest of country"
            prov = f"{src}: {how} share {share:.3f}"
    else:
        share, denom = 1.0, pop.get(src, np.nan)
        prov = f"{src}: national" + ("" if src == iso3 else f" (parent of {iso3})")
    out = {k: v * share / denom for k, v in nat.items()}
    out["incidence_source"] = prov
    out["champion"] = f["champion"]; out["issue"] = f["issue"]; out["stale_months"] = f["stale_months"]
    return out


def landscape(F: pd.DataFrame, fc: dict, snapshot: str, sub: pd.DataFrame, pop: pd.Series,
              airports: pd.DataFrame, scenario: str) -> pd.DataFrame:
    """Expected infectious arrivals for one flow table and one forecast set (also used by script 10)."""
    F = F[F.pax_window > 0].copy()
    F["iso3"] = F.origin.map(airports.iso3); F["region_iso"] = F.origin.map(airports.region_iso)
    F["country"] = F.origin.map(airports.country); F["name"] = F.origin.map(airports.name)
    F["city"] = F.origin.map(airports.city); F["lat"] = F.origin.map(airports.lat); F["lon"] = F.origin.map(airports.lon)
    F["domestic"] = F.iso3.eq("USA")
    ww_issues = sorted(s[3:] for s in sub.snapshot.unique() if str(s).startswith("ww:"))
    inc = pd.DataFrame([origin_incidence(r, fc, sub, pop, snapshot, ww_issues) for r in F.itertuples(index=False)], index=F.index)
    L = pd.concat([F, inc], axis=1)
    L["scenario"] = scenario
    # cases per person per month -> per million per month (for the figure axis) and expected arrivals
    for k in ["inc", "inc_lo", "inc_hi", "inc_real"]:
        L[k.replace("inc", "inc_per_million_month")] = L[k] * 1e6
    daily = lambda c: L[c] / DAYS_PER_MONTH * D_INF * MULT
    L["exp_inf_arrivals"] = L.pax_window * daily("inc")
    L["exp_inf_arrivals_lo"] = L.pax_window * daily("inc_lo")
    L["exp_inf_arrivals_hi"] = L.pax_window * daily("inc_hi")
    L["exp_inf_arrivals_realized"] = L.pax_window * daily("inc_real")
    L["exp_inf_arrivals_per_day"] = L.exp_inf_arrivals / L.window_days
    return L


def decision_model() -> str:
    """The combination the index reads (data/processed/decision_selection.json, script 05)."""
    with open(PROC / "decision_selection.json") as fh:
        return json.load(fh)["decision_forecast"]


def champion_forecasts(horizon: int) -> pd.DataFrame:
    """The decision forecast at the given horizon for every country and issue month."""
    cols = ["series", "issue", "horizon", "model", "champion", "pred_inc", "truth_inc", "last", "lo80", "hi80", "n_scored"]
    ALL = pd.read_csv(PROC / "forecasts_all.csv.gz", usecols=cols)
    C = ALL[(ALL.model == decision_model()) & (ALL.horizon == horizon)].copy()
    C["lo80_inc"] = C.lo80 - C["last"]; C["hi80_inc"] = C.hi80 - C["last"]
    return C.rename(columns={"series": "iso3"})


def forecast_dict_at(C: pd.DataFrame, issue_idx: int) -> dict:
    """{iso3: forecast row} at the latest issue <= issue_idx (stale_months records the gap)."""
    g = C[C.issue <= issue_idx].sort_values("issue").groupby("iso3").tail(1)
    out = {}
    for r in g.itertuples(index=False):
        out[r.iso3] = dict(horizon=int(r.horizon), pred_inc=r.pred_inc, lo80_inc=r.lo80_inc, hi80_inc=r.hi80_inc,
                           truth_inc=r.truth_inc, champion=r.champion, issue=index_to_period(r.issue),
                           stale_months=int(issue_idx - r.issue))
    return out


def timeseries_2026(sub, pop, airports) -> pd.DataFrame:
    """As-issued monthly index for 2026: next-30-day expected infectious arrivals."""
    TS = CFG["timeseries"]
    C = champion_forecasts(1)
    M = pd.read_csv(PROC / "flows_monthly_attributed.csv")
    have = sorted(M.period.unique())
    rows = []
    for period in TS["months_2026"]:
        issue_idx = period_to_index(period) - 1
        fc = forecast_dict_at(C, issue_idx)
        flows_period = period if period in have else have[-1]
        F = M[M.period == flows_period][["origin", "pax_per_day"]].copy()
        F["pax_window"] = F.pax_per_day * 30; F["window_days"] = 30
        F["d_eff"] = np.nan; F["hops"] = np.nan
        snapshot = "wc26" if period <= TS["wc26_snapshot_through"] else "la28"
        L = landscape(F, fc, snapshot, sub, pop, airports, period)
        rows.append(dict(period=period, issue=index_to_period(issue_idx), flows_period=flows_period,
                         snapshot=snapshot, pax_per_day=L.pax_per_day.sum(),
                         exp_30d=L.exp_inf_arrivals.sum(), exp_30d_lo=L.exp_inf_arrivals_lo.sum(),
                         exp_30d_hi=L.exp_inf_arrivals_hi.sum(),
                         exp_30d_realized=L.exp_inf_arrivals_realized.sum() if L.exp_inf_arrivals_realized.notna().any() else np.nan,
                         exp_30d_international=L[~L.domestic].exp_inf_arrivals.sum(),
                         exp_30d_domestic=L[L.domestic].exp_inf_arrivals.sum(),
                         exp_30d_domestic_lo=L[L.domestic].exp_inf_arrivals_lo.sum(),
                         exp_30d_domestic_hi=L[L.domestic].exp_inf_arrivals_hi.sum(),
                         exp_30d_domestic_realized=L[L.domestic].exp_inf_arrivals_realized.sum() if L[L.domestic].exp_inf_arrivals_realized.notna().any() else np.nan,
                         n_origins=int((L.exp_inf_arrivals > 0).sum()),
                         top_origins=" ".join(L.sort_values("exp_inf_arrivals", ascending=False).head(5).origin)))
    return pd.DataFrame(rows)


def timeseries_la28(sub, pop, airports) -> pd.DataFrame:
    """Daily LA28 series under the 2026 measles landscape of the same calendar month (June 2028
    uses the forecast issued with data through May 2026, and so on).  Flows: outside the Games
    travel window, the 2026 attributed flows of the same month grown by la28.baseline_growth_per_year
    for two years (the June network where T-100 has no later month); inside the window, the
    LA28 scenario flows (June network grown, plus the Games uplift).  A 'latest' variant uses
    the forecast issued with data through forecast.latest_issue for every day."""
    TS = CFG["timeseries"]
    C = champion_forecasts(1)
    F0 = pd.read_csv(PROC / "flows_la28.csv")
    Mo = pd.read_csv(PROC / "flows_monthly_attributed.csv"); have = sorted(Mo.period.unique())
    growth = (1 + CFG["la28"]["baseline_growth_per_year"]) ** 2
    w = CFG["windows"]["la28"]; days = (w["end"] - w["start"]).days + 1
    start, end = pd.Timestamp(TS["la28_start"]), pd.Timestamp(TS["la28_end"])
    latest_idx = period_to_index(CFG["forecast"]["latest_issue"])
    cache = {}

    def level(issue_idx, snapshot, inwin, period_2026):
        key = (issue_idx, snapshot, inwin, period_2026)
        if key not in cache:
            fc = forecast_dict_at(C, issue_idx)
            if inwin:
                F = F0[["origin", "baseline_window", "uplift"]].copy()
                F["pax_per_day"] = (F.baseline_window + F.uplift) / days
            else:
                flows_period = period_2026 if period_2026 in have else have[-1]
                F = Mo[Mo.period == flows_period][["origin", "pax_per_day"]].copy()
                F["pax_per_day"] = F.pax_per_day * growth
            F["pax_window"] = F.pax_per_day * 30; F["window_days"] = 30; F["d_eff"] = np.nan; F["hops"] = np.nan
            L = landscape(F, fc, snapshot, sub, pop, airports, "la28")
            d = L[L.domestic]
            cache[key] = (L.exp_inf_arrivals.sum(), L.exp_inf_arrivals_lo.sum(), L.exp_inf_arrivals_hi.sum(), L.pax_per_day.sum(),
                          d.exp_inf_arrivals.sum(), d.exp_inf_arrivals_lo.sum(), d.exp_inf_arrivals_hi.sum())
        return cache[key]

    rows = []
    for d in pd.date_range(start, end, freq="D"):
        inwin = pd.Timestamp(w["start"]) <= d <= pd.Timestamp(w["end"])
        period_2026 = f"2026-{d.month:02d}"
        issue_idx = period_to_index(period_2026) - 1
        snapshot = "wc26" if period_2026 <= TS["wc26_snapshot_through"] else "la28"
        e, lo, hi, pax, ed, lod, hid = level(issue_idx, snapshot, inwin, period_2026)
        el, lol, hil, _, _, _, _ = level(latest_idx, "la28", inwin, period_2026)
        rows.append(dict(date=d.date().isoformat(), in_travel_window=inwin, landscape_issue=index_to_period(issue_idx),
                         pax_per_day=pax, exp_30d=e, exp_30d_lo=lo, exp_30d_hi=hi,
                         exp_30d_domestic=ed, exp_30d_domestic_lo=lod, exp_30d_domestic_hi=hid,
                         exp_30d_latest=el, exp_30d_lo_latest=lol, exp_30d_hi_latest=hil))
    return pd.DataFrame(rows)


def load_inputs():
    airports = pd.read_csv(INTERIM / "airports.csv").set_index("iata")
    pop = pd.read_csv(INTERIM / "country_covariates.csv").set_index("iso3").population
    sub = pd.read_csv(PROC / "subnational_shares.csv")
    if DOM_ALLOC == "wastewater":
        ww = pd.read_csv(PROC / "wastewater_state_shares.csv")
        sub = pd.concat([sub, ww], ignore_index=True)
    S = pd.read_csv(PROC / "forecast_scenarios.csv")
    fc = {scen: {r.iso3: r._asdict() for r in S[S.scenario == scen].itertuples(index=False)} for scen in S.scenario.unique()}
    return airports, pop, sub, fc


def main() -> None:
    airports, pop, sub, fc = load_inputs()
    frames = []
    # 'la28' applies the 2026 measles landscape (the World Cup forecast, issued May 2026,
    # and the mid-June state shares) to the LA28 flows; 'la28_latest' is the variant with
    # the latest forecast (data through July 2026) and the late-summer state shares
    for scen, flows, fc_scen, snap in [("wc26", "wc26", "wc26", "wc26"), ("la28", "la28", "wc26", "wc26"),
                                       ("la28_latest", "la28", "latest", "la28")]:
        F = pd.read_csv(PROC / f"flows_{flows}.csv")
        frames.append(landscape(F, fc[fc_scen], snap, sub, pop, airports, scen))
    L = pd.concat(frames, ignore_index=True)
    cols = ["scenario", "origin", "name", "city", "iso3", "country", "region_iso", "domestic", "lat", "lon",
            "pax_window", "pax_per_day", "window_days", "d_eff", "hops", "champion", "issue", "stale_months",
            "incidence_source", "inc_per_million_month", "inc_per_million_month_lo", "inc_per_million_month_hi",
            "inc_per_million_month_real", "exp_inf_arrivals", "exp_inf_arrivals_lo", "exp_inf_arrivals_hi",
            "exp_inf_arrivals_realized", "exp_inf_arrivals_per_day"]
    L = L[cols].sort_values(["scenario", "exp_inf_arrivals"], ascending=[True, False])
    write_csv(L, PROC / "importation_landscape.csv", "expected infectious arrivals by scenario and origin airport")
    # country aggregation
    B = (L.groupby(["scenario", "iso3", "country"])
          .agg(n_airports=("origin", "size"), pax_window=("pax_window", "sum"), d_eff_min=("d_eff", "min"),
               exp_inf_arrivals=("exp_inf_arrivals", "sum"), exp_lo=("exp_inf_arrivals_lo", "sum"),
               exp_hi=("exp_inf_arrivals_hi", "sum"), exp_realized=("exp_inf_arrivals_realized", "sum"),
               champion=("champion", "first"), issue=("issue", "first"))
          .reset_index().sort_values(["scenario", "exp_inf_arrivals"], ascending=[True, False]))
    write_csv(B, PROC / "importation_by_country.csv", "expected infectious arrivals by scenario and country")
    # ---- time series for the main figure ---------------------------------------------
    T26 = timeseries_2026(sub, pop, airports)
    write_csv(T26, PROC / "importation_timeseries_2026.csv", "as-issued monthly index, next 30 days")
    T28 = timeseries_la28(sub, pop, airports)
    write_csv(T28, PROC / "importation_timeseries_la28.csv", "LA28 daily series, next 30 days")
    log("2026 as-issued index (next 30 days):\n" + T26[["period", "issue", "flows_period", "exp_30d", "exp_30d_lo",
                                                           "exp_30d_hi", "exp_30d_realized", "top_origins"]].round(2).to_string(index=False))
    log("LA28 series (2026 landscape by month):\n" + T28.groupby(["landscape_issue", "in_travel_window"])[["pax_per_day", "exp_30d", "exp_30d_lo", "exp_30d_hi", "exp_30d_latest"]].first().round(2).to_string())
    # ---- headline numbers ----------------------------------------------------------
    num = {}
    for scen in ["wc26", "la28", "la28_latest"]:
        g = L[L.scenario == scen]; gc = B[B.scenario == scen]
        missing = g[g.incidence_source.eq("no series")]
        num[scen] = dict(
            n_origins=int(len(g)), n_origins_with_incidence=int(g.exp_inf_arrivals.notna().sum()),
            n_countries=int(g.iso3.nunique()), pax_window=float(g.pax_window.sum()),
            pax_per_day=float(g.pax_per_day.sum()), window_days=int(g.window_days.iloc[0]),
            exp_total=float(g.exp_inf_arrivals.sum()), exp_total_lo=float(g.exp_inf_arrivals_lo.sum()),
            exp_total_hi=float(g.exp_inf_arrivals_hi.sum()),
            exp_domestic=float(g[g.domestic].exp_inf_arrivals.sum()),
            exp_international=float(g[~g.domestic].exp_inf_arrivals.sum()),
            exp_realized_total=float(g.exp_inf_arrivals_realized.sum()) if scen == "wc26" else None,
            pax_without_series=float(missing.pax_window.sum()),
            countries_without_series=sorted(missing.iso3.dropna().unique().tolist()),
            top_airports=g.head(10)[["origin", "country", "exp_inf_arrivals", "pax_window", "inc_per_million_month", "d_eff"]].round(3).to_dict("records"),
            top_countries=gc.head(10)[["iso3", "country", "exp_inf_arrivals", "exp_lo", "exp_hi", "exp_realized", "pax_window", "d_eff_min"]].round(3).to_dict("records"),
        )
    # verification of the WC26 forecast index at the country level
    v = B[(B.scenario == "wc26") & B.exp_realized.notna()].copy()
    v = v[np.maximum(v.exp_inf_arrivals, v.exp_realized) >= 0.01]     # countries that matter for the index
    v["log_ratio"] = np.log((v.exp_inf_arrivals + 0.01) / (v.exp_realized + 0.01))
    top_f = v.sort_values("exp_inf_arrivals", ascending=False).head(10).iso3.tolist()
    top_r = v.sort_values("exp_realized", ascending=False).head(10).iso3.tolist()
    num["verification"] = dict(n_countries=int(len(v)), median_abs_log_ratio=float(v.log_ratio.abs().median()),
                               share_within_factor2=float((v.log_ratio.abs() <= np.log(2)).mean()),
                               top10_forecast=top_f, top10_realized=top_r,
                               top10_overlap=len(set(top_f) & set(top_r)),
                               rank_correlation=float(v[["exp_inf_arrivals", "exp_realized"]].corr("spearman").iloc[0, 1]))
    # LaTeX macros
    def fmt(x, nd=0):
        return f"{x:,.{nd}f}"
    W, A = num["wc26"], num["la28"]
    with open(PROC / "network_summary.json") as fh:      # written by step 06
        net = json.load(fh)
    macros = {
        "netMedianPaxPerRoute": fmt(net["passengers_per_carrier_route"]), "netOrigins": fmt(net["origins"]),
        "netNonstopOrigins": fmt(net["direct_origins"]), "netAttributedOrigins": fmt(net["attributed_origins"]),
        "nOriginsWC": W["n_origins"], "nOriginsLA": A["n_origins"], "nCountriesWC": W["n_countries"],
        "paxWindowWC": fmt(W["pax_window"] / 1e6, 2), "paxWindowLA": fmt(A["pax_window"] / 1e6, 2),
        "paxPerDayWC": fmt(W["pax_per_day"] / 1e3), "paxPerDayLA": fmt(A["pax_per_day"] / 1e3),
        "windowDaysWC": W["window_days"], "windowDaysLA": A["window_days"],
        "expTotalWC": fmt(W["exp_total"], 1), "expLoWC": fmt(W["exp_total_lo"], 1), "expHiWC": fmt(W["exp_total_hi"], 1),
        "expRealizedWC": fmt(W["exp_realized_total"], 1),
        "expTotalLA": fmt(A["exp_total"], 1), "expLoLA": fmt(A["exp_total_lo"], 1), "expHiLA": fmt(A["exp_total_hi"], 1),
        "expDomWC": fmt(W["exp_domestic"], 1), "expIntWC": fmt(W["exp_international"], 1),
        "expDomLA": fmt(A["exp_domestic"], 1), "expIntLA": fmt(A["exp_international"], 1),
        "verifN": num["verification"]["n_countries"], "verifOverlap": num["verification"]["top10_overlap"],
        "verifRho": fmt(num["verification"]["rank_correlation"], 2),
        "verifWithinTwo": fmt(100 * num["verification"]["share_within_factor2"]),
        "paxNoSeriesWC": fmt(W["pax_without_series"] / 1e3), "infectiousDays": fmt(D_INF),
        "expTotalLAlatest": fmt(num["la28_latest"]["exp_total"], 1),
        "expIntLAlatest": fmt(num["la28_latest"]["exp_international"], 1),
    }
    # time-series macros for the main page
    pk = T26.loc[T26.exp_30d.idxmax()]
    thr = CFG["network"]["plot_min_passengers"]
    n_map = len(set(L[(L.scenario == "wc26") & (L.pax_window >= thr)].origin) | set(L[(L.scenario == "la28") & (L.pax_window >= thr)].origin))
    t26 = T26.set_index("period")
    la = T28.assign(month=pd.to_datetime(T28.date).dt.month)
    la_jul_win = la[(la.month == 7) & la.in_travel_window].iloc[0]; la_jul_out = la[(la.month == 7) & ~la.in_travel_window].iloc[0]
    la_jun = la[la.month == 6].iloc[0]; la_aug_win = la[(la.month == 8) & la.in_travel_window].iloc[0]; la_aug_out = la[(la.month == 8) & ~la.in_travel_window].iloc[0]
    macros.update({
        "idxPeak": fmt(pk.exp_30d, 1), "idxPeakMonth": pd.Timestamp(pk.period + "-01").strftime("%B"),
        "idxMay": fmt(t26.loc["2026-05", "exp_30d"], 1), "idxMayLo": fmt(t26.loc["2026-05", "exp_30d_lo"], 1), "idxMayHi": fmt(t26.loc["2026-05", "exp_30d_hi"], 1),
        "idxMayReal": fmt(t26.loc["2026-05", "exp_30d_realized"], 1), "idxJan": fmt(t26.loc["2026-01", "exp_30d"], 1),
        "idxJun": fmt(t26.loc["2026-06", "exp_30d"], 1), "idxJunLo": fmt(t26.loc["2026-06", "exp_30d_lo"], 1), "idxJunHi": fmt(t26.loc["2026-06", "exp_30d_hi"], 1),
        "idxJul": fmt(t26.loc["2026-07", "exp_30d"], 1), "idxJulLo": fmt(t26.loc["2026-07", "exp_30d_lo"], 1), "idxJulHi": fmt(t26.loc["2026-07", "exp_30d_hi"], 1),
        "idxAug": fmt(t26.loc["2026-08", "exp_30d"], 1), "idxAugLo": fmt(t26.loc["2026-08", "exp_30d_lo"], 1), "idxAugHi": fmt(t26.loc["2026-08", "exp_30d_hi"], 1),
        "idxJunReal": fmt(t26.loc["2026-06", "exp_30d_realized"], 1), "idxJulReal": fmt(t26.loc["2026-07", "exp_30d_realized"], 1),
        "laJun": fmt(la_jun.exp_30d, 1), "laJulOut": fmt(la_jul_out.exp_30d, 1), "laJulWin": fmt(la_jul_win.exp_30d, 1),
        "laJulWinLo": fmt(la_jul_win.exp_30d_lo, 1), "laJulWinHi": fmt(la_jul_win.exp_30d_hi, 1),
        "laAugWin": fmt(la_aug_win.exp_30d, 1), "laAugOut": fmt(la_aug_out.exp_30d, 1),
        "upliftPctJul": fmt(100 * (la_jul_win.exp_30d / la_jul_out.exp_30d - 1), 0),
        "upliftPctAug": fmt(100 * (la_aug_win.exp_30d / la_aug_out.exp_30d - 1), 0),
        "paxDayJun": fmt(t26.loc["2026-06", "pax_per_day"] / 1e3), "paxDayLAwin": fmt(la_jul_win.pax_per_day / 1e3), "paxDayLAout": fmt(la_jul_out.pax_per_day / 1e3),
        "laJulWinLatest": fmt(la_jul_win.exp_30d_latest, 1),
        "nMapOrigins": n_map,
        "decThrA": fmt(CFG["timeseries"]["decision_bands"][0]["upper"], 0),
        "decThrB": fmt(CFG["timeseries"]["decision_bands"][1]["upper"], 0),
    })
    # wastewater macros (script 03b outputs)
    if DOM_ALLOC == "wastewater":
        # the summaries that script 03b makes from the HSOC compilation; no step after 03b reads single samples here
        with open(PROC / "wastewater_summary.json") as fh:
            Sw = json.load(fh)                                                  # totals over all samples
        Mw = pd.read_csv(PROC / "wastewater_state_monthly.csv")
        la_ww = pd.read_csv(PROC / "wastewater_la_daily.csv", parse_dates=["date"])      # Los Angeles County, by day
        rep = pd.read_csv(PROC / "wastewater_repeated.csv")
        n_both = int((rep.rows_kept > 0).sum())      # CDC plants that are also Verily plants: counted once
        pm = CFG["timeseries"]["plot_months"]
        x0 = pd.Timestamp(pm[0] + "-01"); x1 = pd.Timestamp(pm[-1] + "-01") + pd.offsets.MonthEnd(0)
        la_win = la_ww[(la_ww.date >= x0) & (la_ww.date <= x1)]
        wc_issue = CFG["forecast"]["wc26_issue"]
        Aw = Mw[Mw.issue == wc_issue].set_index("state_iso")
        la_ww = la_ww.sort_values("date")
        det_dates = [d.strftime("%-d %B") for d, k in zip(la_ww.date, la_ww.n_detections) for _ in range(int(k))]   # one date per detection, in order of date, not of text
        macros.update({
            "wwSamples": fmt(Sw["samples"]), "wwPlants": fmt(Sw["plant_ids"] - n_both), "wwStates": fmt(Sw["states"]),
            "wwPlantsCDC": fmt(Sw["plant_ids_cdc"]), "wwPlantsScan": fmt(Sw["plant_ids_verily"]),
            "wwPlantsBoth": fmt(n_both), "wwRepeatedRows": fmt(int(rep.rows_removed.sum())), "wwRepeatedPlants": fmt(len(rep)),
            "wwRepeatedFirstDate": pd.to_datetime(rep.first_date).min().strftime("%-d %B"),
            "wwRepeatedLastDate": pd.to_datetime(rep.last_date).max().strftime("%-d %B %Y"),
            "wwDetections": fmt(Sw["detections"]), "wwDetectPct": fmt(100 * (Sw["detections"] / Sw["samples"]), 1),
            "wwFirstDate": pd.Timestamp(Sw["first_date"]).strftime("%-d %B"), "wwLastDate": pd.Timestamp(Sw["last_date"]).strftime("%-d %B %Y"),
            "wwLAsamples": fmt(int(la_ww.n_samples.sum())), "wwLAplants": fmt(Sw["local_county_plant_ids"]),
            "wwLAdetections": fmt(int(la_ww.n_detections.sum())),
            "wwLAwinSamples": fmt(int(la_win.n_samples.sum())), "wwLAwinDetections": fmt(int(la_win.n_detections.sum())),
            "wwLAdetectionDates": ", ".join(det_dates),
            "wwUtahShareWC": fmt(100 * Aw.loc["US-UT", "share_of_national"], 0), "wwUtahRateWC": fmt(100 * Aw.loc["US-UT", "rate_shrunk"], 0),
            "wwCalShareWC": fmt(100 * Aw.loc["US-CA", "share_of_national"], 0), "wwCalRateWC": fmt(100 * Aw.loc["US-CA", "rate_shrunk"], 1),
            "wwNatRateWC": fmt(100 * Aw.national_rate.iloc[0], 1), "wwSamplesWC": fmt(Aw.n_samples.sum()),
            "wwTrailingDays": CFG["wastewater"]["trailing_days"], "wwPriorSamples": CFG["wastewater"]["prior_samples"],
            "expDomPctWC": fmt(100 * W["exp_domestic"] / W["exp_total"], 0),
        })
    macros["tsIssuedList"] = ", ".join(f"{v:.1f}" for v in T26.exp_30d[:-1]) + f" and {T26.exp_30d.iloc[-1]:.1f}"
    real = T26.exp_30d_realized.dropna()
    macros["tsRealizedList"] = ", ".join(f"{v:.1f}" for v in real[:-1]) + f" and {real.iloc[-1]:.1f}"
    macros["tsRealizedLastMonth"] = pd.Timestamp(T26.period[real.index[-1]] + "-01").strftime("%B")
    # US-origin (domestic) part of the index: the main panel when timeseries.main_panel == 'domestic'
    dom = {m: t26.loc[f"2026-{m:02d}"] for m in range(1, 9)}
    la_dom_jul_win = la[(la.month == 7) & la.in_travel_window].iloc[0]; la_dom_jul_out = la[(la.month == 7) & ~la.in_travel_window].iloc[0]
    la_dom_aug_win = la[(la.month == 8) & la.in_travel_window].iloc[0]; la_dom_aug_out = la[(la.month == 8) & ~la.in_travel_window].iloc[0]
    pkd = T26.loc[T26.exp_30d_domestic.idxmax()]; lod = T26.loc[T26.exp_30d_domestic.idxmin()]
    macros.update({f"idxDom{mon}": fmt(dom[m].exp_30d_domestic, 2) for m, mon in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug"], 1)})
    macros.update({f"idxDom{mon}Lo": fmt(dom[m].exp_30d_domestic_lo, 2) for m, mon in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug"], 1)})
    macros.update({f"idxDom{mon}Hi": fmt(dom[m].exp_30d_domestic_hi, 2) for m, mon in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug"], 1)})
    real_dom = T26.exp_30d_domestic_realized.dropna()
    macros.update({
        "idxDomPeak": fmt(pkd.exp_30d_domestic, 2), "idxDomPeakMonth": pd.Timestamp(pkd.period + "-01").strftime("%B"),
        "idxDomLow": fmt(lod.exp_30d_domestic, 2), "idxDomLowMonth": pd.Timestamp(lod.period + "-01").strftime("%B"),
        "idxDomMayReal": fmt(dom[5].exp_30d_domestic_realized, 2), "idxDomJunReal": fmt(dom[6].exp_30d_domestic_realized, 2),
        "idxDomJulReal": fmt(dom[7].exp_30d_domestic_realized, 2),
        "tsDomIssuedList": ", ".join(f"{v:.2f}" for v in T26.exp_30d_domestic[:-1]) + f" and {T26.exp_30d_domestic.iloc[-1]:.2f}",
        "tsDomRealizedList": ", ".join(f"{v:.2f}" for v in real_dom[:-1]) + f" and {real_dom.iloc[-1]:.2f}",
        "laDomJulWin": fmt(la_dom_jul_win.exp_30d_domestic, 2), "laDomJulOut": fmt(la_dom_jul_out.exp_30d_domestic, 2),
        "laDomJulWinLo": fmt(la_dom_jul_win.exp_30d_domestic_lo, 2), "laDomJulWinHi": fmt(la_dom_jul_win.exp_30d_domestic_hi, 2),
        "laDomAugWin": fmt(la_dom_aug_win.exp_30d_domestic, 2), "laDomAugOut": fmt(la_dom_aug_out.exp_30d_domestic, 2),
        "upliftDomPctJul": fmt(100 * (la_dom_jul_win.exp_30d_domestic / la_dom_jul_out.exp_30d_domestic - 1), 0),
        "upliftDomPctAug": fmt(100 * (la_dom_aug_win.exp_30d_domestic / la_dom_aug_out.exp_30d_domestic - 1), 0),
        "intlOverDomWC": fmt(W["exp_international"] / W["exp_domestic"], 0),
        "domThrA": fmt(CFG["timeseries"]["decision_bands"][0]["upper"], 1), "domThrB": fmt(CFG["timeseries"]["decision_bands"][1]["upper"], 1),
        "allThrA": fmt(CFG["timeseries"].get("decision_bands_all_origins", CFG["timeseries"]["decision_bands"])[0]["upper"], 0),
        "allThrB": fmt(CFG["timeseries"].get("decision_bands_all_origins", CFG["timeseries"]["decision_bands"])[1]["upper"], 0),
        "nMapOriginsUS": int(len(set(L[(L.scenario == "wc26") & (L.pax_window >= thr) & L.domestic].origin) | set(L[(L.scenario == "la28") & (L.pax_window >= thr) & L.domestic].origin))),
    })
    Mw_cases = pd.read_csv(PROC / "measles_monthly.csv")
    us = Mw_cases[Mw_cases.iso3 == "USA"].set_index("period").cases
    macros.update({f"usCases{mon}": fmt(us.get(f"2026-{m:02d}", float("nan"))) for m, mon in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul"], 1)})
    for i, r in enumerate(L[(L.scenario == "wc26") & L.domestic].head(5).itertuples(), 0):
        macros[f"topUS{'ABCDE'[i]}"] = f"{r.origin} ({r.exp_inf_arrivals:.2f})"
    num["timeseries_2026"] = T26.round(3).to_dict("records")
    # ---- the months of 2026 in each band of the as-issued indices, as phrases (the documents carry no hand-typed months) ----
    MONTHS = {1: "January", 2: "February", 3: "March", 4: "April", 5: "May", 6: "June", 7: "July", 8: "August", 9: "September", 10: "October", 11: "November", 12: "December"}

    def month_phrase(months):
        if not months:
            return "no month"
        names = [MONTHS[m] for m in months]
        if len(names) == 1:
            return names[0]
        if months == list(range(months[0], months[-1] + 1)) and len(months) > 2:
            return f"{names[0]} through {names[-1]}"
        return ", ".join(names[:-1]) + " and " + names[-1]

    bands_dom = CFG["timeseries"]["decision_bands"]; bands_all = CFG["timeseries"].get("decision_bands_all_origins", bands_dom)
    rz_all = T26[T26.exp_30d_realized.notna()]; i_r = rz_all.exp_30d_realized.idxmax()
    macros["idxRealPeakMonth"] = MONTHS[int(T26.loc[i_r, "period"][-2:])]; macros["idxRealPeak"] = f"{T26.loc[i_r, 'exp_30d_realized']:.1f}"
    rz_dom = T26[T26.exp_30d_domestic_realized.notna()]; i_d = rz_dom.exp_30d_domestic_realized.idxmax()
    macros["idxDomRealPeakMonth"] = MONTHS[int(T26.loc[i_d, "period"][-2:])]; macros["idxDomRealPeak"] = f"{T26.loc[i_d, 'exp_30d_domestic_realized']:.2f}"
    ts = T26.copy(); ts["month"] = ts.period.str[-2:].astype(int)
    for key, col, bands in [("All", "exp_30d", bands_all), ("Dom", "exp_30d_domestic", bands_dom)]:
        v_thr, a_thr = bands[0]["upper"], bands[1]["upper"]
        verify_up = [int(m) for m, x in zip(ts.month, ts[col]) if x >= v_thr]
        act = [int(m) for m, x in zip(ts.month, ts[col]) if x >= a_thr]
        routine = [int(m) for m, x in zip(ts.month, ts[col]) if x < v_thr]
        macros[f"idx{key}VerifyUpMonths"] = month_phrase(verify_up); macros[f"idx{key}ActMonths"] = month_phrase(act)
        macros[f"idx{key}RoutineMonths"] = month_phrase(routine)
        macros[f"idx{key}VerifyUpN"] = str(len(verify_up)); macros[f"idx{key}ActN"] = str(len(act))
        words = {0: "no", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}
        macros[f"idx{key}VerifyUpNWord"] = words.get(len(verify_up), str(len(verify_up))); macros[f"idx{key}ActNWord"] = words.get(len(act), str(len(act)))
        # over- and under-forecast months against the realised value (ratio beyond a factor of 1.5)
        rz = ts[ts[col + "_realized"].notna()]
        over = [int(m) for m, x, r in zip(rz.month, rz[col], rz[col + "_realized"]) if x > 1.5 * r]
        under = [int(m) for m, x, r in zip(rz.month, rz[col], rz[col + "_realized"]) if x < r / 1.5]
        macros[f"idx{key}OverMonths"] = month_phrase(over); macros[f"idx{key}UnderMonths"] = month_phrase(under)
    for i, r in enumerate(W["top_countries"][:5]):
        macros[f"topWC{'ABCDE'[i]}"] = f"{r['country']} ({r['exp_inf_arrivals']:.1f})"
    for i, r in enumerate(A["top_countries"][:5]):
        macros[f"topLA{'ABCDE'[i]}"] = f"{r['country']} ({r['exp_inf_arrivals']:.1f})"
    # ---- forecast skill and the decision forecast, as macros (the documents carry no hand-typed skill numbers) ----
    T = pd.read_csv(PROC / "forecast_skill.csv")
    with open(PROC / "decision_selection.json") as fh:
        sel = json.load(fh)
    dec = sel["decision_forecast"]
    dec_names = {"Champion (winner-take-all)": "champion of the twenty-four models",
                 "Mixture: inverse-squared-error weights": "error-weighted mixture of the twenty-four models",
                 "Mixture: softmax weights": "softmax-weighted mixture of the twenty-four models",
                 "Mixture: mean of top 3": "mean of the three best models", "Median of all 24": "median of the twenty-four models",
                 "Mean of all 24": "mean of the twenty-four models", "M1 persistence": "persistence"}
    words = {1: "One", 2: "Two", 3: "Three"}
    macros["fcnModels"] = "24"; macros["fcnModelsWord"] = "twenty-four"
    macros["fcDecName"] = dec_names.get(dec, dec); macros["fcDecKey"] = dec
    macros["fcSelStart"] = sel["selection_window"][0]; macros["fcSelEnd"] = sel["selection_window"][1]
    def _nm(r):
        n = dec_names.get(r["model"], r["model"]); return n if n == "persistence" else "the " + n
    _items = [f"{_nm(r)} ({r['male_inc']:.3f})" for r in sel["ranking"]]
    macros["fcSelectionRanking"] = f"{sel['ranking'][0]['male_inc']:.3f}, ahead of " + ", ".join(_items[1:-1]) + " and " + _items[-1]
    macros["fcSelectionN"] = f"{int(sel['ranking'][0]['n']):,}"
    for h in (1, 2, 3):
        g = T[T.horizon == h].set_index("model")
        for key, name in [("Dec", dec), ("Pers", "M1 persistence"), ("Champ", "Champion (winner-take-all)"),
                          ("Oracle", "Oracle (best single, hindsight)"), ("Median", "Median of all 24")]:
            if name in g.index:
                macros[f"fc{key}MALEh{words[h]}"] = f"{g.loc[name, 'male_inc']:.2f}"
                macros[f"fc{key}Covh{words[h]}"] = f"{100 * g.loc[name, 'cov80']:.0f}"
                macros[f"fc{key}CovAcih{words[h]}"] = f"{100 * g.loc[name, 'cov80_aci']:.0f}"
                macros[f"fc{key}CovFiftyh{words[h]}"] = f"{100 * g.loc[name, 'cov50']:.0f}"
                macros[f"fc{key}RelWISh{words[h]}"] = f"{g.loc[name, 'rel_wis']:.2f}"
                macros[f"fc{key}Beatsh{words[h]}"] = f"{100 * g.loc[name, 'beats_persistence']:.0f}"
        best_single = g.loc[[m for m in g.index if m in MODELS_ALL]].male_inc.idxmin()
        macros[f"fcBestSingleh{words[h]}"] = best_single.split(" (")[0]
        macros[f"fcBestSingleMALEh{words[h]}"] = f"{g.loc[best_single, 'male_inc']:.2f}"
    macros["fcnForecasts"] = f"{int(T[(T.model == 'M1 persistence') & (T.horizon == 1)].n.iloc[0]):,}"
    Sv = pd.read_csv(PROC / "forecast_scenarios.csv"); v = Sv[(Sv.scenario == "wc26") & Sv.truth_inc.notna()]
    macros["fcWcVerifN"] = f"{len(v)}"; macros["fcWcVerifCov"] = f"{100 * v.in80.mean():.0f}"; macros["fcWcVerifCovAci"] = f"{100 * v.in80_aci.mean():.0f}"
    ch_sh = pd.read_csv(PROC / "champion_shares.csv"); ch2 = ch_sh[ch_sh.horizon == CFG["forecast"]["horizon_used"]].sort_values("share", ascending=False)
    macros["fcChampTop"] = ch2.iloc[0].champion.split(" (")[0]; macros["fcChampTopShare"] = f"{100 * ch2.iloc[0].share:.0f}"
    fam = {m: ("learner" if m in MODELS_ALL[-6:] else "classical" if "(rate)" in m else "baseline" if m in ("M1 persistence", "M15 seasonal naive", "M16 seasonal mean", "M17 mean rate") else "extrapolator") for m in MODELS_ALL}
    for f_ in ["learner", "classical", "extrapolator", "baseline"]:
        macros[f"fcChampShare{f_.capitalize()}"] = f"{100 * ch2[ch2.champion.map(fam) == f_].share.sum():.0f}"
    # ---- the all-origins index by month and the Paralympic travel-window scenario ---------------------------------
    # (appended, so that the macros above are those of the earlier releases; the paper's main figure of the index and its
    # Paralympic scenario read these, where they were once read off the figure and derived by hand)
    MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug"]
    row = {m: t26.loc[f"2026-{m:02d}"] for m in range(1, 9)}
    for m, mon in enumerate(MON, 1):
        macros[f"idxAll{mon}"] = fmt(row[m].exp_30d, 2); macros[f"idxAll{mon}Lo"] = fmt(row[m].exp_30d_lo, 2); macros[f"idxAll{mon}Hi"] = fmt(row[m].exp_30d_hi, 2)
    resolved = [m for m in range(1, 9) if pd.notna(row[m].exp_30d_realized)]
    for m in resolved:
        macros[f"idxAllReal{MON[m - 1]}"] = fmt(row[m].exp_30d_realized, 1)
    macros["idxAllRealN"] = len(resolved)
    macros["idxAllRealInBand"] = int(sum(row[m].exp_30d_lo <= row[m].exp_30d_realized <= row[m].exp_30d_hi for m in resolved))
    for m, mon in enumerate(MON, 1):
        macros[f"idxAllDomShare{mon}"] = fmt(100 * row[m].exp_30d_domestic / row[m].exp_30d, 0)   # US-origin share of the issued index
    macros.update({"laAllJulOut": fmt(la_jul_out.exp_30d, 2), "laAllJulWin": fmt(la_jul_win.exp_30d, 2),
                   "laAllAugWin": fmt(la_aug_win.exp_30d, 2), "laAllAugOut": fmt(la_aug_out.exp_30d, 2)})
    PARA = CFG["la28"]["paralympic"]; wla = CFG["windows"]["la28"]
    oly_days = (wla["end"] - wla["start"]).days + 1; para_days = (PARA["window_end"] - PARA["window_start"]).days + 1
    t_oly, t_para = PARA["paris2024_tickets_olympic"], PARA["paris2024_tickets_paralympic"]
    ticket_ratio = t_para / t_oly                                  # Paralympic visitors per Olympic visitor
    per_day = ticket_ratio * oly_days / para_days                  # per-day uplift of the Paralympic window against the Olympic one
    up_all_aug = la_aug_win.exp_30d / la_aug_out.exp_30d - 1       # the Olympic in-window uplift shares (the uplift is additive in the visitor count)
    up_dom_jul = la_dom_jul_win.exp_30d_domestic / la_dom_jul_out.exp_30d_domestic - 1
    up_dom_aug = la_dom_aug_win.exp_30d_domestic / la_dom_aug_out.exp_30d_domestic - 1
    oly_share, para_share = t_oly / (t_oly + t_para), t_para / (t_oly + t_para)   # the split reading
    macros.update({
        "paraTicketRatio": fmt(ticket_ratio, 3), "paraWindowDays": para_days, "olyWindowDays": oly_days, "paraUpliftRatioPrint": fmt(per_day, 2),
        "laDomAugPara": fmt(la_dom_aug_out.exp_30d_domestic * (1 + up_dom_aug * per_day), 2), "upliftDomPctPara": fmt(100 * up_dom_aug * per_day, 0),
        "laAllAugPara": fmt(la_aug_out.exp_30d * (1 + up_all_aug * per_day), 2), "upliftPctPara": fmt(100 * up_all_aug * per_day, 0),
        "upliftDomPctJulSplit": fmt(100 * up_dom_jul * oly_share, 0), "upliftDomPctAugSplit": fmt(100 * up_dom_aug * oly_share, 0),
        "upliftDomPctParaSplit": fmt(100 * up_dom_aug * para_share * oly_days / para_days, 0),
    })
    num["paralympic_scenario"] = dict(window_days=para_days, olympic_window_days=oly_days, ticket_ratio=ticket_ratio, per_day_ratio=per_day,
                                      domestic_out=float(la_dom_aug_out.exp_30d_domestic), domestic_in=float(la_dom_aug_out.exp_30d_domestic * (1 + up_dom_aug * per_day)),
                                      all_out=float(la_aug_out.exp_30d), all_in=float(la_aug_out.exp_30d * (1 + up_all_aug * per_day)))
    with open(PROC / "summary_numbers.json", "w") as fh:
        json.dump(num, fh, indent=2)
    log("wrote data/processed/summary_numbers.json")
    with open(ROOT / "tex" / "numbers.tex", "w") as fh:
        fh.write("% generated by code/08_importation.py -- do not edit\n")
        for k, v in macros.items():
            fh.write(f"\\newcommand{{\\{k}}}{{{v}}}\n")
    log("wrote tex/numbers.tex")
    pd.set_option("display.width", 220)
    for scen in ["wc26", "la28", "la28_latest"]:
        log(f"{scen}: {num[scen]['exp_total']:.1f} expected infectious arrivals "
            f"[{num[scen]['exp_total_lo']:.1f}, {num[scen]['exp_total_hi']:.1f}] "
            f"(domestic {num[scen]['exp_domestic']:.1f}, international {num[scen]['exp_international']:.1f}); "
            f"passengers without a measles series: {num[scen]['pax_without_series']:,.0f} "
            f"{num[scen]['countries_without_series']}")
        log(f"top countries {scen}:\n" + B[B.scenario == scen].head(12)[
            ["iso3", "country", "pax_window", "d_eff_min", "exp_inf_arrivals", "exp_lo", "exp_hi", "exp_realized", "champion"]]
            .round(2).to_string(index=False))
    log(f"WC26 verification: {num['verification']}")


if __name__ == "__main__":
    main()
