"""
03b_wastewater_signal.py -- the domestic measles landscape from wastewater surveillance.

The HSOC compilation of CDC and Verily measles wastewater data (one row per plant x
sample, January-July 2026) is turned into three things the pipeline uses:

1.  A *state allocation* of the US national measles forecast, re-computed at every
    issue month from the samples available at the time.  For issue month m (data
    through the last day of m) and state s,

        p_s  = (d_s + kappa p0) / (n_s + kappa)        shrunk detection rate
        w_s  = p_s x P_s                               weight
        share_s = w_s / sum_s' w_s'                     share of the national forecast

    with n_s samples and d_s detections collected in the trailing window
    (wastewater.trailing_days), p0 the pooled national detection rate over the same
    window, kappa = wastewater.prior_samples and P_s the state population (JHU lookup
    table, Census 2019).  A state with no monitoring gets p0.  An airport in state s then
    carries incidence  national_forecast x p_s / sum_s' w_s'  (script 08), so the
    wastewater detection rate acts as a relative, not absolute, measure of incidence:
    detection depends on cases per sewershed resident, on sampling frequency and on
    assay sensitivity, and the hand-curated case-count shares remain as a sensitivity.
    The table is written in the schema of subnational_shares.csv (snapshot = 'ww:YYYY-MM')
    so that script 08 can use either source.

2.  The *Los Angeles County sewershed signal*: every sample from the LA County plants
    with its detection flag, the independent local signal that the decision layer
    reconciles the importation index against (shown under the index in the main figure).

3.  Weekly national, Californian and Southern Californian detection rates for the
    appendix.

Detection rule.  CDC rows report a limit of detection (LOD) and, for most labs, a
substituted LOD/2 for non-detects; a CDC sample is a detection when copies_per_unit >=
LOD.  Verily rows carry no LOD and report 0 for 'not detected', so any positive
concentration is a detection.  Both rules are documented in config.yaml.

Inputs   data/raw/hsoc_measles_wastewater_2026.RDS   (HSOC; requires pyreadr)
         data/raw/jhu_uid_fips_lookup.csv           (state populations, county centroids)
Outputs  data/processed/wastewater_samples.csv.gz    cleaned sample table with detection flag
         data/processed/wastewater_state_monthly.csv state x issue month: samples, detections,
                                                     rates, weights, shares
         data/processed/wastewater_state_shares.csv  the allocation in subnational_shares schema
         data/processed/wastewater_la_county.csv     LA County samples
         data/processed/wastewater_weekly.csv        weekly detection rates (US, CA, SoCal, LA)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from common import ROOT, index_to_period, load_config, log, period_to_index, write_csv

CFG = load_config()
RAW, PROC = CFG["paths"]["raw"], CFG["paths"]["processed"]
WW = CFG["wastewater"]

STATE_CODE = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
    "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA",
    "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
    "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA",
    "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT",
    "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM",
    "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK",
    "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY", "Puerto Rico": "PR", "Guam": "GU",
    "Virgin Islands": "VI", "American Samoa": "AS", "Northern Mariana Islands": "MP",
}


def read_samples() -> pd.DataFrame:
    """The HSOC file as a tidy sample table with one detection flag."""
    try:
        import pyreadr
    except ImportError as e:                      # pragma: no cover
        raise SystemExit("pyreadr is required to read the HSOC .RDS file (pip install pyreadr)") from e
    df = pyreadr.read_r(str(ROOT / WW["file"]))[None]
    df["date"] = pd.to_datetime(df.sample_collection_date)
    df["detected"] = np.where(df.source.eq("Verily"), df.copies_per_unit > 0,
                              df.copies_per_unit >= df.lod)
    df["state_iso"] = "US-" + df.plant_state.map(STATE_CODE)
    # CDC rows carry the site id in plant_name and no plant_code; Verily rows the reverse
    df["plant_id"] = df.source.str.replace("data.cdc.gov", "CDC") + ":" + df.state_iso.str[3:] + ":" + df.plant_code.fillna(df.plant_name)
    if df.state_iso.isna().any():
        raise SystemExit(f"unmapped states: {df[df.state_iso.isna()].plant_state.unique()}")
    df["county_fips_first"] = df.county_fips.fillna("").str.split(",").str[0].str.strip().str.zfill(5)
    df.loc[df.county_fips_first.eq("00000"), "county_fips_first"] = np.nan
    # county centroids for the CDC plants (published without coordinates)
    jhu = pd.read_csv(ROOT / WW["county_lookup"], dtype={"FIPS": str})
    cty = jhu[(jhu.Country_Region == "US") & jhu.Admin2.notna() & jhu.FIPS.notna()].copy()
    cty["FIPS"] = cty.FIPS.str.split(".").str[0].str.zfill(5)
    cen = cty.set_index("FIPS")[["Lat", "Long_"]]
    df["lat"] = df.plant_latitude.fillna(df.county_fips_first.map(cen.Lat))
    df["lon"] = df.plant_longitude.fillna(df.county_fips_first.map(cen.Long_))
    df["coord_source"] = np.where(df.plant_latitude.notna(), "plant (Verily)",
                                  np.where(df.lat.notna(), "county centroid (JHU)", "none"))
    cols = ["source", "plant_id", "plant_code", "plant_name", "plant_city", "plant_state", "state_iso", "county_fips",
            "county_fips_first", "counties_served", "sewershed_population", "lat", "lon", "coord_source",
            "date", "unit", "copies_per_unit", "copies_per_pmmov", "lod", "detected"]
    out = df[cols].sort_values(["date", "plant_id"]).reset_index(drop=True)
    out["date"] = out.date.dt.date.astype(str)
    return out


def state_populations() -> pd.DataFrame:
    jhu = pd.read_csv(ROOT / WW["county_lookup"], dtype={"FIPS": str})
    st = jhu[(jhu.Country_Region == "US") & jhu.Admin2.isna() & jhu.Province_State.notna() & jhu.Population.notna()]
    st = st[st.Province_State.isin(STATE_CODE)].copy()
    st["state_iso"] = "US-" + st.Province_State.map(STATE_CODE)
    return st[["state_iso", "Province_State", "Population"]].rename(
        columns={"Province_State": "region_name", "Population": "population"}).reset_index(drop=True)


def state_allocation(S: pd.DataFrame, pops: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """State x issue-month table and the same allocation in the subnational_shares schema."""
    S = S.assign(date=pd.to_datetime(S.date))
    # issue months run from the first configured issue to the last month the data cover in
    # full (a month with samples only in its first days is not an issue month)
    dmax = S.date.max()
    last_full = dmax.to_period("M") if dmax == dmax + pd.offsets.MonthEnd(0) else dmax.to_period("M") - 1
    first, last = period_to_index(WW["first_issue"]), period_to_index(str(last_full))
    kappa, W = WW["prior_samples"], WW["trailing_days"]
    rows, shares = [], []
    for idx in range(first, last + 1):
        issue = index_to_period(idx)
        end = pd.Timestamp(issue + "-01") + pd.offsets.MonthEnd(0)
        start = end - pd.Timedelta(days=W - 1)
        w = S[(S.date >= start) & (S.date <= end)]
        # the detection rate is the share of samples with a detection; plant-level rates
        # weighted by sewershed population are kept alongside (rate_pop_weighted) as the
        # alternative in which a plant counts by the people it serves rather than by how
        # often it is sampled (a few very large sewersheds then dominate a state)
        P = (w.groupby(["state_iso", "plant_id"]).agg(n=("detected", "size"), d=("detected", "sum"),
                                                         pop=("sewershed_population", "max")).reset_index())
        P["rate"] = P.d / P.n
        P["pop"] = P["pop"].clip(lower=1)
        p0 = w.detected.mean() if len(w) else np.nan
        g = (P.groupby("state_iso").apply(lambda h: pd.Series(dict(
                 n_samples=h.n.sum(), n_detections=h.d.sum(), n_plants=len(h), monitored_population=h["pop"].sum(),
                 rate_pop_weighted=np.average(h.rate, weights=h["pop"]))), include_groups=False)
             .reindex(pops.state_iso).fillna({"n_samples": 0, "n_detections": 0, "n_plants": 0, "monitored_population": 0}))
        g = g.join(pops.set_index("state_iso"))
        g["rate_raw"] = g.n_detections / g.n_samples.replace(0, np.nan)
        g["rate_shrunk"] = (g.n_detections + kappa * p0) / (g.n_samples + kappa)
        g["weight"] = g.rate_shrunk * g.population
        g["share_of_national"] = g.weight / g.weight.sum()
        g["issue"] = issue; g["window_start"] = start.date().isoformat(); g["window_end"] = end.date().isoformat()
        g["national_rate"] = p0; g["n_samples_national"] = len(w)
        rows.append(g.reset_index())
        total_pop = g.population.sum(); wsum = g.weight.sum()
        for r in g.reset_index().itertuples(index=False):
            shares.append(dict(iso3="USA", snapshot=f"ww:{issue}", region_iso=r.state_iso, region_name=r.region_name,
                               share_of_national=r.share_of_national, population=r.population,
                               rest_share=p0 * total_pop / wsum, rest_population=total_pop,
                               rate_shrunk=r.rate_shrunk, n_samples=int(r.n_samples), n_detections=int(r.n_detections),
                               source=f"wastewater detections {start.date()}..{end.date()}"))
    M = pd.concat(rows, ignore_index=True)
    cols = ["issue", "window_start", "window_end", "state_iso", "region_name", "population", "n_plants", "n_samples",
            "n_detections", "monitored_population", "rate_raw", "rate_pop_weighted", "rate_shrunk", "national_rate", "n_samples_national",
            "weight", "share_of_national"]
    return M[cols], pd.DataFrame(shares)


def weekly_rates(S: pd.DataFrame) -> pd.DataFrame:
    S = S.assign(date=pd.to_datetime(S.date))
    S["week"] = S.date.dt.to_period("W-SUN").dt.start_time
    groups = {"US": S, "California": S[S.state_iso == "US-CA"],
              "Southern California": S[S.county_fips_first.isin(WW["socal_county_fips"])],
              "Los Angeles County": S[S.county_fips_first.eq(WW["local_county_fips"])]}
    out = []
    for name, g in groups.items():
        a = g.groupby("week").agg(n_samples=("detected", "size"), n_detections=("detected", "sum"),
                                  n_plants=("plant_id", "nunique")).reset_index()
        a["rate"] = a.n_detections / a.n_samples; a["region"] = name
        out.append(a)
    R = pd.concat(out, ignore_index=True)
    R["week"] = R.week.dt.date.astype(str)
    return R[["region", "week", "n_plants", "n_samples", "n_detections", "rate"]]


def main() -> None:
    S = read_samples()
    write_csv(S, PROC / "wastewater_samples.csv.gz", "HSOC measles wastewater samples with detection flag")
    log(f"{len(S):,} samples, {S.plant_id.nunique()} plants, {S.plant_state.nunique()} states; "
        f"detections {S.detected.mean():.2%} (CDC {S[S.source != 'Verily'].detected.mean():.2%}, "
        f"Verily {S[S.source == 'Verily'].detected.mean():.2%}); coordinates: "
        f"{S.coord_source.value_counts().to_dict()}")
    pops = state_populations()
    M, Sh = state_allocation(S, pops)
    write_csv(M, PROC / "wastewater_state_monthly.csv", "state x issue month detection rates and allocation")
    write_csv(Sh, PROC / "wastewater_state_shares.csv", "wastewater allocation in the subnational_shares schema")
    la = S[S.county_fips_first.eq(WW["local_county_fips"])]
    write_csv(la, PROC / "wastewater_la_county.csv", "Los Angeles County sewershed samples")
    log(f"LA County: {len(la)} samples from {la.plant_id.nunique()} plants, detections on "
        f"{sorted(la[la.detected].date.unique())}")
    Wk = weekly_rates(S)
    write_csv(Wk, PROC / "wastewater_weekly.csv", "weekly detection rates")
    pd.set_option("display.width", 220)
    top = (M[M.issue.isin(["2026-03", "2026-05", "2026-07"])].sort_values(["issue", "share_of_national"], ascending=[True, False])
           .groupby("issue").head(6))
    log("largest state shares by issue month:\n" + top[["issue", "state_iso", "n_samples", "n_detections", "rate_raw",
                                                       "rate_shrunk", "national_rate", "share_of_national"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
