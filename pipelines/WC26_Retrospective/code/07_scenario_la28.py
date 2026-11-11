"""
07_scenario_la28.py -- the LA28 flow scenario: gravity model, visitor uplift, LA28 network.

The World Cup scenario uses observed June 2026 passengers (script 06).  For LA28
no observation exists, so the scenario is: the routine June 2026 network, grown by
`la28.baseline_growth_per_year` for two years, plus an uplift of Games visitors
allocated to origin airports.

Uplift
    total visitors  N = la28.total_visitors (LAEDC estimate commissioned by LA28)
    international   N x la28.international_share, split across countries by a
                    gravity model fitted to historic Los Angeles visitor markets
                    (Discover Los Angeles, listed in config la28.historic_markets):
                        log V_c = a + b log(pop_c) + c log(GDPpc_c) + d log(dist_c)
                    with dist_c the great-circle distance from the country's main
                    gateway airport to LAX.  Predicted V_c for every country with
                    covariates are normalised to shares of the international total.
                    Country totals are multiplied by an air share (config
                    la28.air_share_by_country; 1.0 by default; Mexico and Canada
                    lower because part of their visitors arrive by road) and split
                    across the country's origin airports in proportion to their
                    World Cup attributed flows into SoCal (or, for countries with
                    no such flows, assigned to the country's largest airport).
    domestic        N x (1 - international_share) x la28.air_share_domestic, split
                    across US origin airports in proportion to their World Cup flows.
External check: the fitted gravity model is re-evaluated with distances to Paris
and compared with the reported origin mix of Paris 2024 (config la28.paris2024_check).

Network
    the uplift of each origin is added to every segment of the origin's most
    probable path to SoCal in the baseline network (network_lib.route_uplift), and
    effective distances are recomputed on the result.

Inputs   scripts 01, 02, 03, 06 outputs; data/external/extra_country_covariates.csv
Outputs  data/processed/gravity_fit.csv          coefficients, fit statistics, Paris check
         data/processed/la28_country_uplift.csv  predicted visitors and air arrivals per country
         data/processed/flows_la28.csv           origin airport: baseline, uplift, total (window), per day
         data/processed/effective_distance_la28.csv
         data/processed/network_edges_la28.csv
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.optimize import minimize_scalar

import network_lib as nl
from common import load_config, log, write_csv

CFG = load_config()
RAW, INTERIM, PROC, EXT = (CFG["paths"][k] for k in ("raw", "interim", "processed", "external"))
DEST = CFG["destination_airports"]
NET, LA = CFG["network"], CFG["la28"]
LAX = (33.942501, -118.407997)
CDG = (49.009724, 2.547778)


def haversine(lat1, lon1, lat2, lon2) -> float:
    R = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi, dlmb = np.radians(lat2 - lat1), np.radians(lon2 - lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * R * np.arcsin(np.sqrt(a))


def window_days(key: str) -> int:
    w = CFG["windows"][key]
    return (w["end"] - w["start"]).days + 1


def country_table(airports: pd.DataFrame, routes: pd.DataFrame) -> pd.DataFrame:
    """Covariates and the main gateway airport (most OpenFlights routes) per country."""
    pop = pd.read_csv(RAW / "worldbank_population.csv").sort_values("Year").groupby("Country Code").tail(1)
    gdp = pd.read_csv(RAW / "worldbank_gdp.csv").sort_values("Year").groupby("Country Code").tail(1)
    C = pop.rename(columns={"Country Code": "iso3", "Value": "population", "Country Name": "country"})[
        ["iso3", "country", "population"]].merge(
        gdp.rename(columns={"Country Code": "iso3", "Value": "gdp"})[["iso3", "gdp"]], on="iso3", how="left")
    C["gdp_pc"] = C.gdp / C.population
    extra = pd.read_csv(EXT / "extra_country_covariates.csv")
    C = pd.concat([C, extra.rename(columns={"gdp_pc_usd": "gdp_pc"})[["iso3", "country", "population", "gdp_pc"]]],
                  ignore_index=True).drop_duplicates("iso3")
    deg = pd.concat([routes.groupby("src").carriers.sum(), routes.groupby("dst").carriers.sum()]).groupby(level=0).sum()
    ap = airports.dropna(subset=["lat", "iso3"]).copy()
    ap["deg"] = ap.iata.map(deg).fillna(0) + ap.t100_pax_any_direction / 1e4
    main = ap.sort_values("deg", ascending=False).drop_duplicates("iso3").set_index("iso3")
    C["gateway"] = C.iso3.map(main.iata)
    C["dist_lax_km"] = [haversine(main.lat[i], main.lon[i], *LAX) if i in main.index else np.nan for i in C.iso3]
    C["dist_cdg_km"] = [haversine(main.lat[i], main.lon[i], *CDG) if i in main.index else np.nan for i in C.iso3]
    return C.dropna(subset=["population", "gdp_pc", "dist_lax_km"])


def fit_gravity(C: pd.DataFrame) -> tuple[pd.Series, pd.DataFrame, pd.DataFrame]:
    H = pd.Series(LA["historic_markets"], name="visitors").rename_axis("iso3").reset_index()
    H = H.merge(C, on="iso3", how="left")
    assert H.population.notna().all(), f"missing covariates for {H[H.population.isna()].iso3.tolist()}"
    X = sm.add_constant(np.column_stack([np.log(H.population), np.log(H.gdp_pc), np.log(H.dist_lax_km)]))
    fit = sm.OLS(np.log(H.visitors), X).fit()
    coef = pd.Series(np.asarray(fit.params), index=["const", "log_pop", "log_gdp_pc", "log_dist"])
    stats = pd.DataFrame([dict(term=t, coef=c, se=s, p=p) for t, c, s, p in
                          zip(coef.index, fit.params, fit.bse, fit.pvalues)])
    stats = pd.concat([stats, pd.DataFrame([dict(term="r2", coef=fit.rsquared, se=np.nan, p=np.nan),
                                            dict(term="n_markets", coef=len(H), se=np.nan, p=np.nan)])])
    H["fitted"] = np.exp(fit.fittedvalues)
    return coef, stats, H


def predict(C: pd.DataFrame, coef: pd.Series, dist_col: str) -> pd.Series:
    return np.exp(coef["const"] + coef["log_pop"] * np.log(C.population)
                  + coef["log_gdp_pc"] * np.log(C.gdp_pc) + coef["log_dist"] * np.log(C[dist_col]))


def main() -> None:
    airports = pd.read_csv(INTERIM / "airports.csv")
    routes = nl.load_openflights_routes(RAW / "openflights_routes.dat")
    t100 = pd.read_csv(INTERIM / "t100_segments_monthly.csv")
    wc = pd.read_csv(PROC / "flows_wc26.csv")
    meta = airports.set_index("iata")
    wc["iso3"] = wc.origin.map(meta.iso3)
    # ---- gravity model ---------------------------------------------------------
    C = country_table(airports, routes)
    coef, stats, H = fit_gravity(C)
    log("gravity fit:\n" + stats.round(3).to_string(index=False))
    log("historic markets, observed vs fitted (thousands/yr):\n" +
        H[["iso3", "visitors", "fitted"]].assign(visitors=H.visitors / 1e3, fitted=H.fitted / 1e3).round(0).to_string(index=False))
    # Games calibration of the distance elasticity: routine tourism (the LA fit) decays
    # faster with distance than Games travel does.  With the population and GDP
    # coefficients fixed at the LA values, the distance elasticity is re-estimated on
    # the Paris 2024 origin mix (shares among the reported countries; the intercept
    # cancels).  Both elasticities are reported; the Games value drives the scenario.
    P = pd.Series(LA["paris2024_check"], name="paris_visitors").rename_axis("iso3").reset_index()
    P = P.merge(C, on="iso3", how="left")
    P["share_observed"] = P.paris_visitors / P.paris_visitors.sum()

    def paris_loss(d):
        pred = predict(P, pd.Series({**coef.to_dict(), "log_dist": d}), "dist_cdg_km")
        return float(np.sum((np.log(pred / pred.sum()) - np.log(P.share_observed)) ** 2))

    d_games = float(minimize_scalar(paris_loss, bounds=(-4.0, 0.0), method="bounded").x)
    coef_games = pd.Series({**coef.to_dict(), "log_dist": d_games})
    for name, cf in [("model_LA", coef), ("model_Games", coef_games)]:
        pr = predict(P, cf, "dist_cdg_km"); P["share_" + name] = pr / pr.sum()
    log(f"distance elasticity: LA routine fit {coef['log_dist']:.2f}; Games-calibrated {d_games:.2f}")
    log("Paris 2024 check (shares among the six reported countries):\n" +
        P[["iso3", "paris_visitors", "share_observed", "share_model_LA", "share_model_Games"]].round(3).to_string(index=False))
    stats = pd.concat([stats, pd.DataFrame([dict(term="log_dist_games", coef=d_games, se=np.nan, p=np.nan)])])
    paris_rows = pd.DataFrame([dict(term=f"paris_share_{r.iso3}", coef=r.share_model_Games, se=r.share_observed, p=r.share_model_LA)
                               for r in P.itertuples()])
    write_csv(pd.concat([stats, paris_rows]), PROC / "gravity_fit.csv",
              "gravity coefficients (se, p), r2, n, Games-calibrated distance elasticity; "
              "paris rows: coef = Games-model share, se = observed share, p = LA-model share")
    # The elasticity used for the scenario is set in config (la28.distance_elasticity):
    # the LA routine-tourism fit (about -2) and the Paris-calibrated value (about -0.2,
    # from a list of reported countries that omits France's neighbours) bracket it.
    coef_used = pd.Series({**coef.to_dict(), "log_dist": LA["distance_elasticity"]})
    C = C[C.iso3 != "USA"].copy()
    for name, cf in [("", coef_used), ("_LAfit", coef), ("_Games", coef_games)]:
        pr = predict(C, cf, "dist_lax_km"); C["share_intl" + name] = pr / pr.sum()
    log(f"distance elasticity used for LA28: {LA['distance_elasticity']}")
    # ---- international uplift ------------------------------------------------
    N = LA["total_visitors"]; n_intl = N * LA["international_share"]; n_dom = N - n_intl
    C["visitors_la28"] = C.share_intl * n_intl
    C["air_share"] = C.iso3.map(LA["air_share_by_country"]).fillna(LA["air_share_international_default"])
    C["air_arrivals_la28"] = C.visitors_la28 * C.air_share
    write_csv(C.sort_values("visitors_la28", ascending=False)[
        ["iso3", "country", "population", "gdp_pc", "gateway", "dist_lax_km", "share_intl", "share_intl_LAfit",
         "share_intl_Games", "visitors_la28", "air_share", "air_arrivals_la28"]], PROC / "la28_country_uplift.csv", "gravity-model allocation of LA28 international visitors")
    log("largest international markets for LA28 (visitors):\n" +
        C.sort_values("visitors_la28", ascending=False).head(15)[["iso3", "share_intl", "share_intl_LAfit", "share_intl_Games", "visitors_la28", "air_arrivals_la28"]]
        .round(3).to_string(index=False))
    # ---- allocate to origin airports ------------------------------------------
    up = {}
    base_by_ctry = wc[wc.total > 0].groupby("iso3")
    for r in C.itertuples():
        if r.air_arrivals_la28 <= 0:
            continue
        if r.iso3 in base_by_ctry.groups:
            g = base_by_ctry.get_group(r.iso3)
            w = g.total / g.total.sum()
            for o, x in zip(g.origin, w):
                up[o] = up.get(o, 0.0) + x * r.air_arrivals_la28
        elif isinstance(r.gateway, str):
            up[r.gateway] = up.get(r.gateway, 0.0) + r.air_arrivals_la28
    dom = wc[(wc.iso3 == "USA") & (wc.total > 0)]
    for o, x in zip(dom.origin, dom.total / dom.total.sum()):
        up[o] = up.get(o, 0.0) + x * n_dom * LA["air_share_domestic"]
    uplift = pd.Series(up, name="uplift")
    log(f"uplift: {uplift.sum():,.0f} air arrivals over the LA28 window "
        f"({n_intl:,.0f} international visitors x air shares + {n_dom:,.0f} domestic x {LA['air_share_domestic']})")
    # ---- baseline (June 2026 network grown two years, scaled to the window) --------
    months = NET["wc26_months"]
    E = nl.build_weights(t100, routes, airports, months)
    year = CFG["t100"]["year"]
    days_in_month = sum((dt.date(year, m % 12 + 1, 1) - dt.date(year, m, 1)).days for m in months)
    years_ahead = CFG["windows"]["la28"]["start"].year - year
    growth = (1 + LA["baseline_growth_per_year"]) ** years_ahead
    scale = growth * window_days("la28") / days_in_month
    E["w"] = E.w * scale
    base = nl.one_stop_attribution(E, DEST, airports, NET["connection_share_default"], NET["connection_share_by_airport"])
    base = base.rename(columns={"total": "baseline_window"})[["origin", "baseline_window", "connection_share"]]
    F = base.merge(uplift.rename_axis("origin").reset_index(), on="origin", how="outer").fillna({"baseline_window": 0.0, "uplift": 0.0})
    F["pax_window"] = F.baseline_window + F.uplift
    F["window_days"] = window_days("la28")
    F["pax_per_day"] = F.pax_window / window_days("la28")
    # ---- LA28 network and effective distance ------------------------------------
    E2 = nl.route_uplift(E, DEST, uplift)
    if E2.attrs.get("unrouted_uplift", 0) > 0:
        log(f"uplift not routable (origin unreachable in the network): {E2.attrs['unrouted_uplift']:,.0f}")
    write_csv(E2, PROC / "network_edges_la28.csv", "baseline x growth x window + routed uplift")
    d, paths = nl.effective_distance(nl.collapse_destinations(E2, DEST))
    D = d.reset_index().rename(columns={"index": "airport"})
    D["path"] = D.airport.map(lambda a: " > ".join(paths[a])); D["hops"] = D.airport.map(lambda a: len(paths[a]) - 1)
    write_csv(D.sort_values("d_eff"), PROC / "effective_distance_la28.csv", "effective distance, LA28 network")
    F = F.merge(D[["airport", "d_eff", "hops"]], left_on="origin", right_on="airport", how="left").drop(columns="airport")
    F["iso3"] = F.origin.map(meta.iso3)
    write_csv(F.sort_values("pax_window", ascending=False), PROC / "flows_la28.csv",
              "LA28 window passengers by attributed origin: baseline + uplift")
    log(f"LA28 window passengers {F.pax_window.sum():,.0f} over {window_days('la28')} days "
        f"({F.pax_per_day.sum():,.0f}/day) vs World Cup {wc.pax_window.sum():,.0f} over {wc.window_days.iloc[0]} days "
        f"({wc.pax_per_day.sum():,.0f}/day)")
    cmp = F.merge(wc[["origin", "pax_window", "d_eff"]].rename(columns={"pax_window": "wc26_window", "d_eff": "d_eff_wc26"}), on="origin", how="left")
    log("largest origins, LA28 vs WC26 window passengers:\n" +
        cmp.sort_values("pax_window", ascending=False).head(20)[["origin", "iso3", "wc26_window", "baseline_window", "uplift", "pax_window", "d_eff_wc26", "d_eff"]]
        .round(2).to_string(index=False))


if __name__ == "__main__":
    main()
