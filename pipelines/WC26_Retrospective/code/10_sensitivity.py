"""
10_sensitivity.py -- how much do the documented assumptions move the answer?

Three assumptions that are not data are varied one at a time, everything else held
at the config values, and the World Cup / LA28 importation totals and the top-ten
origin lists are recomputed:

    connection share      all gateway connecting shares scaled by 0.5, 1 (config), 1.5
                          (script 06 attribution; capped at 0.95)
    distance elasticity   -2 (LA routine fit), -1 (config), -0.2 (Paris-calibrated)
                          (script 07 gravity allocation of LA28 international visitors;
                          the network / effective distances are left at the config run)
    measles landscape     the LA28 flows under the latest forecast (data through July 2026)
                          instead of the 2026 landscape used by the scenario
    domestic allocation   the US forecast spread over states by the hand-curated case-count
                          snapshots (subnational_shares.csv) instead of by wastewater
                          detections (script 03b)
    trailing window       k_trail = 6 instead of 20 resolved forecasts for the champion
                          score (re-runs the engine; about four minutes; skipped with
                          --no-forecast)

Output  data/processed/sensitivity.csv   one row per variant with totals, the
                                         international share of the index and the
                                         overlap of the top-ten airports with the
                                         config run
"""
from __future__ import annotations

import importlib
import sys

import json
import numpy as np
import pandas as pd

import forecast_engine as fe
import network_lib as nl
from common import load_config, log, write_csv

CFG = load_config()
RAW, INTERIM, PROC = CFG["paths"]["raw"], CFG["paths"]["interim"], CFG["paths"]["processed"]
DEST = CFG["destination_airports"]
NET, LA = CFG["network"], CFG["la28"]
imp = importlib.import_module("08_importation")
s07 = importlib.import_module("07_scenario_la28")
s05 = importlib.import_module("05_run_forecasts")


def summarise(L: pd.DataFrame, ref_top: list, variant: str, parameter: str, value) -> dict:
    top = L.sort_values("exp_inf_arrivals", ascending=False).head(10).origin.tolist()
    return dict(variant=variant, parameter=parameter, value=value,
                exp_total=L.exp_inf_arrivals.sum(), exp_international=L[~L.domestic].exp_inf_arrivals.sum(),
                exp_domestic=L[L.domestic].exp_inf_arrivals.sum(),
                top10=" ".join(top), top10_overlap_with_config=len(set(top) & set(ref_top)))


def main(run_forecast: bool = True) -> None:
    airports, pop, sub, fc = imp.load_inputs()
    A = pd.read_csv(INTERIM / "airports.csv")
    t100 = pd.read_csv(INTERIM / "t100_segments_monthly.csv")
    routes = nl.load_openflights_routes(RAW / "openflights_routes.dat")
    base_wc = pd.read_csv(PROC / "flows_wc26.csv"); base_la = pd.read_csv(PROC / "flows_la28.csv")
    ref = {"wc26": imp.landscape(base_wc, fc["wc26"], "wc26", sub, pop, airports, "wc26"),
           "la28": imp.landscape(base_la, fc["wc26"], "wc26", sub, pop, airports, "la28")}
    ref_top = {k: v.sort_values("exp_inf_arrivals", ascending=False).head(10).origin.tolist() for k, v in ref.items()}
    rows = [summarise(ref["wc26"], ref_top["wc26"], "wc26", "config", "as configured"),
            summarise(ref["la28"], ref_top["la28"], "la28", "config", "as configured")]
    # ---- connection share ------------------------------------------------------
    E = nl.build_weights(t100, routes, A, NET["wc26_months"])
    scale = base_wc.pax_window.sum() / base_wc.total.sum()
    for f in [0.5, 1.5]:
        shares = {k: min(v * f, 0.95) for k, v in NET["connection_share_by_airport"].items()}
        att = nl.one_stop_attribution(E, DEST, A, min(NET["connection_share_default"] * f, 0.95), shares)
        F = att.rename(columns={"total": "total"}).assign(pax_window=lambda d: d.total * scale,
                                                           window_days=base_wc.window_days.iloc[0])
        F = F.merge(base_wc[["origin", "d_eff", "hops"]], on="origin", how="left")
        L = imp.landscape(F, fc["wc26"], "wc26", sub, pop, airports, "wc26")
        rows.append(summarise(L, ref_top["wc26"], "wc26", "connection_share_factor", f))
        log(f"connection shares x{f}: WC26 total {L.exp_inf_arrivals.sum():.2f}")
    # ---- distance elasticity (LA28 allocation only) -----------------------------
    U = pd.read_csv(PROC / "la28_country_uplift.csv")
    n_intl = LA["total_visitors"] * LA["international_share"]
    for col, label in [("share_intl_LAfit", "LA routine fit (about -2)"), ("share_intl_Games", "Paris-calibrated (about -0.2)")]:
        U2 = U.copy(); U2["air_arrivals"] = U2[col] * n_intl * U2.air_share
        F = base_la.copy()
        F["iso3"] = F.origin.map(airports.iso3)
        # re-allocate the international uplift within each country in proportion to the baseline
        intl = F[F.iso3 != "USA"].copy()
        w = intl.groupby("iso3").baseline_window.transform(lambda s: s / s.sum() if s.sum() > 0 else 0)
        new_up = w * intl.iso3.map(U2.set_index("iso3").air_arrivals).fillna(0)
        # countries with no baseline flows keep their gateway assignment from the config run
        keep = intl.groupby("iso3").baseline_window.transform("sum").eq(0)
        intl["uplift"] = np.where(keep, intl.uplift, new_up)
        F.loc[intl.index, "uplift"] = intl.uplift
        F["pax_window"] = F.baseline_window + F.uplift
        L = imp.landscape(F, fc["wc26"], "wc26", sub, pop, airports, "la28")
        rows.append(summarise(L, ref_top["la28"], "la28", "distance_elasticity", label))
        log(f"elasticity {label}: LA28 total {L.exp_inf_arrivals.sum():.2f}")
    # ---- LA28 under the latest measles landscape -----------------------------------
    L = imp.landscape(base_la, fc["latest"], "la28", sub, pop, airports, "la28")
    rows.append(summarise(L, ref_top["la28"], "la28", "measles_landscape", "latest forecast (July 2026)"))
    log(f"LA28 with the latest landscape: total {L.exp_inf_arrivals.sum():.2f}")
    # ---- domestic allocation: case-count snapshots instead of wastewater ------------
    saved = imp.DOM_ALLOC
    try:
        imp.DOM_ALLOC = "state_shares"
        for scen, F in [("wc26", base_wc), ("la28", base_la)]:
            L = imp.landscape(F, fc["wc26"], "wc26", sub, pop, airports, scen)
            rows.append(summarise(L, ref_top[scen], scen, "domestic_allocation", "hand-curated state case shares"))
            log(f"state case shares ({scen}): total {L.exp_inf_arrivals.sum():.2f}, domestic {L[L.domestic].exp_inf_arrivals.sum():.2f}")
    finally:
        imp.DOM_ALLOC = saved
    # ---- trailing window of the champion score ---------------------------------
    if run_forecast:
        cfg = dict(CFG["forecast"]); cfg["k_trail"] = 6
        series = s05.build_series()
        CL = pd.read_csv(CFG["paths"]["interim"] / "classical_forecasts.csv.gz")   # the classical fits do not depend on k_trail
        ALL = fe.run(series, cfg, log=log, classical=CL)
        T = s05.skill_table(ALL)
        with open(PROC / "decision_selection.json") as fh:
            dec = json.load(fh)["decision_forecast"]
        T0 = pd.read_csv(PROC / "forecast_skill.csv")
        for name, label in [("Champion (winner-take-all)", "champion"), (dec, "decision forecast")]:
            ch = T[T.model == name].set_index("horizon").male_inc
            ch0 = T0[T0.model == name].set_index("horizon").male_inc
            for h in ch.index:
                rows.append(dict(variant="forecast", parameter="k_trail", value=f"6 vs 20, horizon {h}",
                                 exp_total=np.nan, exp_international=np.nan, exp_domestic=np.nan,
                                 top10=f"{label} MALE {ch[h]:.3f} vs {ch0[h]:.3f}", top10_overlap_with_config=np.nan))
        meta = pd.read_csv(PROC / "measles_series_meta.csv")
        S6 = s05.scenario_extract(ALL, meta, dec)
        fc6 = {r.iso3: r._asdict() for r in S6[S6.scenario == "wc26"].itertuples(index=False)}
        L = imp.landscape(base_wc, fc6, "wc26", sub, pop, airports, "wc26")
        rows.append(summarise(L, ref_top["wc26"], "wc26", "k_trail", 6))
    R = pd.DataFrame(rows)
    write_csv(R, PROC / "sensitivity.csv", "one-at-a-time sensitivity of the importation index")
    pd.set_option("display.width", 220)
    log("\n" + R.drop(columns="top10").round(2).to_string(index=False))


if __name__ == "__main__":
    main(run_forecast="--no-forecast" not in sys.argv)
