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

Repeated samples.  CDC reports concentrations per liter of wastewater.  Its dataset also
carried results per gram of solids for some plants, dated 1 January to 1 March 2026, and
each of these is a WastewaterSCAN result that the compilation also holds as a Verily row
(same state, date, and concentration).  drop_repeated_rows() removes the CDC copy, so that
a sample is counted once, and records the plants concerned in wastewater_repeated.csv.

Without the compilation.  The HSOC file is not in the repository (it is available on request,
see data/README.md), and neither is anything with one row per sample.  The repository holds the
summaries that this script made from the file at the last full run, and the later steps read
only those: counts by state and issue month, by region and week, by day for Los Angeles County,
by plant for the repeated rows, and a few totals.  When the file is absent this script says so,
checks that the summaries are there, and writes nothing.  With the file in place it rebuilds
them, and it also writes the sample table, which stays local (.gitignore) and which only panel
(c) of the wastewater figure needs (script 09).

Inputs   data/raw/hsoc_measles_wastewater_2026.RDS   (HSOC, on request; requires pyreadr)
         data/raw/jhu_uid_fips_lookup.csv           (state populations, county centroids)
Outputs  data/processed/wastewater_state_monthly.csv state x issue month: samples, detections,
                                                     rates, weights, shares
         data/processed/wastewater_state_shares.csv  the allocation in subnational_shares schema
         data/processed/wastewater_weekly.csv        weekly detection rates (US, CA, SoCal, LA)
         data/processed/wastewater_la_daily.csv      LA County: samples and detections by day
         data/processed/wastewater_repeated.csv      CDC plants whose per-gram rows repeated Verily rows
         data/processed/wastewater_summary.json      totals over all samples (counts, dates)
         data/processed/wastewater_samples.csv.gz    cleaned sample table with detection flag
                                                     (local only: not in the repository)
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from common import ROOT, index_to_period, keep_file, load_config, log, period_to_index, write_csv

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


def drop_repeated_rows(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Remove the CDC rows that repeat Verily rows; return the table and a record of the plants concerned.

    A CDC plant's per-gram rows are removed when one Verily plant of the same state has, for every one of them, a row
    of the same date and the same concentration.  Per-gram CDC rows without such a twin are kept and reported.  A CDC
    plant that keeps other rows (per liter, from another laboratory) is the same plant as a Verily plant, sampled by
    two programs: rows_kept > 0 in the record, and script 08 counts it once (macro wwPlants)."""
    cdc_gram = df[df.source.ne("Verily") & df.unit.eq("gram")]
    ver = df[df.source.eq("Verily")]
    rec, drop = [], []
    for pid, h in cdc_gram.groupby("plant_name"):
        state = h.plant_state.iloc[0]
        twins = []
        for code, v in ver[ver.plant_state.eq(state)].groupby("plant_code"):
            m = h.merge(v[["date", "copies_per_unit"]], on="date", how="left", suffixes=("", "_verily"))
            if np.isclose(m.copies_per_unit, m.copies_per_unit_verily, rtol=1e-6, atol=1e-9).all():
                twins.append(str(code))
        if not twins:
            log(f"CDC plant {pid} ({state}): {len(h)} per-gram rows without a Verily twin, kept")
            continue
        drop.append(h.index)
        kept = int((df.source.ne("Verily") & df.plant_name.eq(pid) & df.unit.ne("gram")).sum())
        rec.append(dict(cdc_plant=pid, plant_state=state, rows_removed=len(h), rows_kept=kept,
                        first_date=h.date.min().date().isoformat(), last_date=h.date.max().date().isoformat(),
                        positive_rows=int((h.copies_per_unit > 0).sum()), verily_twins=" ".join(twins)))
    cols = ["cdc_plant", "plant_state", "rows_removed", "rows_kept", "first_date", "last_date", "positive_rows", "verily_twins"]
    R = pd.DataFrame(rec, columns=cols)
    if drop:
        df = df.drop(index=np.concatenate(drop))
    return df, R


def read_samples() -> tuple[pd.DataFrame, pd.DataFrame]:
    """The HSOC file as a tidy sample table with one detection flag, and the record of the repeated rows removed."""
    try:
        import pyreadr
    except ImportError as e:                      # pragma: no cover
        raise SystemExit("pyreadr is required to read the HSOC .RDS file (pip install pyreadr)") from e
    df = pyreadr.read_r(str(ROOT / WW["file"]))[None]
    df["date"] = pd.to_datetime(df.sample_collection_date)
    df, repeated = drop_repeated_rows(df)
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
    return out, repeated


def state_populations() -> pd.DataFrame:
    jhu = pd.read_csv(ROOT / WW["county_lookup"], dtype={"FIPS": str})
    st = jhu[(jhu.Country_Region == "US") & jhu.Admin2.isna() & jhu.Province_State.notna() & jhu.Population.notna()]
    st = st[st.Province_State.isin(STATE_CODE)].copy()
    st["state_iso"] = "US-" + st.Province_State.map(STATE_CODE)
    return st[["state_iso", "Province_State", "Population"]].rename(
        columns={"Province_State": "region_name", "Population": "population"}).reset_index(drop=True)


def state_allocation(S: pd.DataFrame, pops: pd.DataFrame, exclude_county: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """State x issue-month table and the same allocation in the subnational_shares schema.

    exclude_county: a county FIPS whose samples take no part in the allocation (the host county, whose plants are the
    local signal that the index is compared with). The issue months are still those that the whole file covers."""
    S = S.assign(date=pd.to_datetime(S.date))
    # issue months run from the first configured issue to the last month the data cover in
    # full (a month with samples only in its first days is not an issue month)
    dmax = S.date.max()
    last_full = dmax.to_period("M") if dmax == dmax + pd.offsets.MonthEnd(0) else dmax.to_period("M") - 1
    first, last = period_to_index(WW["first_issue"]), period_to_index(str(last_full))
    kappa, W = WW["prior_samples"], WW["trailing_days"]
    if exclude_county:
        S = S[~S.county_fips_first.eq(exclude_county)]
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


# The summaries of the compilation that the repository holds and the later steps read.
SUMMARIES = ["wastewater_state_monthly.csv", "wastewater_state_shares.csv", "wastewater_weekly.csv",
             "wastewater_la_daily.csv", "wastewater_repeated.csv", "wastewater_summary.json"]


def local_daily(la: pd.DataFrame) -> pd.DataFrame:
    """The local county's samples and detections by day (a day without a sample has no row)."""
    D = la.groupby("date").agg(n_samples=("detected", "size"), n_detections=("detected", "sum")).reset_index()
    D["n_detections"] = D.n_detections.astype(int)
    return D.sort_values("date").reset_index(drop=True)


def totals(S: pd.DataFrame, la: pd.DataFrame) -> dict:
    """The totals over all samples that the text quotes (script 08 writes them as macros)."""
    verily = S.source.eq("Verily")
    return {"samples": int(len(S)), "detections": int(S.detected.sum()),
            "plant_ids": int(S.plant_id.nunique()), "plant_ids_cdc": int(S[~verily].plant_id.nunique()),
            "plant_ids_verily": int(S[verily].plant_id.nunique()), "states": int(S.plant_state.nunique()),
            "first_date": str(S.date.min()), "last_date": str(S.date.max()),
            "local_county_fips": WW["local_county_fips"], "local_county_plant_ids": int(la.plant_id.nunique())}


def main() -> None:
    if not (ROOT / WW["file"]).exists():
        missing = [f for f in SUMMARIES if not (PROC / f).exists()]
        if missing:
            raise SystemExit(f"{WW['file']} is not here (the HSOC compilation is available on request, see data/README.md), "
                             f"and neither are the summaries made from it at the last full run: {', '.join(missing)}")
        log(f"{WW['file']} is not here (the HSOC compilation is available on request, see data/README.md): "
            "the summaries made from it at the last full run are kept, and nothing is written")
        for f in SUMMARIES:
            keep_file(PROC / f, "summary of the HSOC compilation, from the last full run")
        return
    S, repeated = read_samples()
    write_csv(S, PROC / "wastewater_samples.csv.gz", "HSOC measles wastewater samples with detection flag (local only)")
    write_csv(repeated, PROC / "wastewater_repeated.csv", "CDC plants whose per-gram rows repeated Verily rows (removed)")
    log(f"removed {int(repeated.rows_removed.sum()):,} CDC rows that repeated Verily rows, at {len(repeated)} CDC plants; "
        f"{int((repeated.rows_kept > 0).sum())} of these plants keep per-liter rows and are counted once with their Verily twin")
    log(f"{len(S):,} samples, {S.plant_id.nunique()} plants, {S.plant_state.nunique()} states; "
        f"detections {S.detected.mean():.2%} (CDC {S[S.source != 'Verily'].detected.mean():.2%}, "
        f"Verily {S[S.source == 'Verily'].detected.mean():.2%}); coordinates: "
        f"{S.coord_source.value_counts().to_dict()}")
    pops = state_populations()
    local = WW["local_county_fips"] if WW.get("allocation_excludes_local_county", False) else None
    M, Sh = state_allocation(S, pops, local)
    if local:
        out = S[S.county_fips_first.eq(local)]
        log(f"state allocation without the {len(out):,} samples of the {out.plant_id.nunique()} plants in county {local} "
            f"(the local signal): {len(S) - len(out):,} samples")
    write_csv(M, PROC / "wastewater_state_monthly.csv", "state x issue month detection rates and allocation")
    write_csv(Sh, PROC / "wastewater_state_shares.csv", "wastewater allocation in the subnational_shares schema")
    la = S[S.county_fips_first.eq(WW["local_county_fips"])]
    write_csv(local_daily(la), PROC / "wastewater_la_daily.csv", "Los Angeles County sewersheds: samples and detections by day")
    log(f"LA County: {len(la)} samples from {la.plant_id.nunique()} plants, detections on "
        f"{sorted(la[la.detected].date.unique())}")
    with open(PROC / "wastewater_summary.json", "w") as fh:
        json.dump(totals(S, la), fh, indent=2)
        fh.write("\n")
    log("wrote data/processed/wastewater_summary.json")
    Wk = weekly_rates(S)
    write_csv(Wk, PROC / "wastewater_weekly.csv", "weekly detection rates")
    pd.set_option("display.width", 220)
    top = (M[M.issue.isin(["2026-03", "2026-05", "2026-07"])].sort_values(["issue", "share_of_national"], ascending=[True, False])
           .groupby("issue").head(6))
    log("largest state shares by issue month:\n" + top[["issue", "state_iso", "n_samples", "n_detections", "rate_raw",
                                                       "rate_shrunk", "national_rate", "share_of_national"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
