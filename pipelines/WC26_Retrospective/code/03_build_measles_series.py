"""
03_build_measles_series.py -- monthly measles series per country from the WHO workbook.

Inputs
    data/raw/who_measles_monthly_epi_curve.xlsx    WHO provisional monthly surveillance data
    data/raw/worldbank_population.csv, worldbank_gdp.csv, country_codes.csv
    data/external/subnational_measles_shares.csv   hand-curated US / Mexican state snapshots

Outputs
    data/interim/country_covariates.csv   iso3, country, region, population (latest year),
                                          gdp (latest year), gdp_pc
    data/processed/measles_monthly.csv    iso3, period, month_idx, cases, cases_lab,
                                          reported (True if WHO holds a row for that month)
    data/processed/measles_cumulative.csv iso3, period, month_idx, cum_cases -- the
                                          series the forecast engine consumes
    data/processed/measles_series_meta.csv  one row per country: first / last month,
                                          zero-filled months, annual totals
    data/processed/subnational_shares.csv  the external table with derived incidence
                                          denominators (share of national cases, region
                                          population, rest-of-country population)

Handling of the WHO workbook
    * Column names contain line breaks and double spaces in the source; they are
      normalised to single spaces.
    * A country-month is present only if the country has reported it.  The last
      month is considered usable when at least `who.completeness_fraction` of the
      countries that reported in the preceding twelve months have reported it;
      later months are dropped as too incomplete (they are typically only a
      quarter of countries).  The chosen cut-off is printed and written to meta.
    * Within a country's reporting span, months without a row are set to zero
      cases and flagged reported=False; their number is reported per country.
      This matters for a handful of small countries only.
    * The workbook is a single vintage (as published in September 2026): counts for
      earlier months may have been revised since first publication, so forecasts
      made from it are scored against the revised, not the as-first-reported,
      truth.  The daily HSOC replay in this project scored against as-reported
      vintages; the difference is discussed in the methods appendix.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

from common import index_to_period, load_config, log, month_index, write_csv

CFG = load_config()
RAW, INTERIM, PROC, EXT = (CFG["paths"][k] for k in ("raw", "interim", "processed", "external"))
WHO = CFG["who"]


def read_who() -> pd.DataFrame:
    w = pd.read_excel(RAW / WHO["file"].split("/")[-1], sheet_name=WHO["sheet"])
    w.columns = [re.sub(r"\s+", " ", str(c).replace("\n", " ")).strip() for c in w.columns]
    keep = {"Region": "who_region", "Country": "country_who", "ISO3": "iso3", "Year": "year",
            "Month": "month", WHO["case_column"]: "cases", "Measles lab-confirmed": "cases_lab"}
    w = w[list(keep)].rename(columns=keep)
    w["cases"] = pd.to_numeric(w.cases, errors="coerce").fillna(0)
    w["cases_lab"] = pd.to_numeric(w.cases_lab, errors="coerce").fillna(0)
    w["month_idx"] = [month_index(y, m) for y, m in zip(w.year, w.month)]
    w["period"] = [index_to_period(i) for i in w.month_idx]
    return w


def covariates(who: pd.DataFrame) -> pd.DataFrame:
    pop = pd.read_csv(RAW / "worldbank_population.csv")
    gdp = pd.read_csv(RAW / "worldbank_gdp.csv")
    pop = pop.sort_values("Year").groupby("Country Code").tail(1)
    gdp = gdp.sort_values("Year").groupby("Country Code").tail(1)
    pop = pop.rename(columns={"Country Code": "iso3", "Year": "pop_year", "Value": "population",
                              "Country Name": "country"})
    gdp = gdp.rename(columns={"Country Code": "iso3", "Year": "gdp_year", "Value": "gdp"})
    cov = pop[["iso3", "country", "population", "pop_year"]].merge(
        gdp[["iso3", "gdp", "gdp_year"]], on="iso3", how="left")
    cov["gdp_pc"] = cov.gdp / cov.population
    cc = pd.read_csv(RAW / "country_codes.csv", dtype=str)
    cc = cc.rename(columns={"ISO3166-1-Alpha-3": "iso3", "Region Name": "un_region",
                            "Sub-region Name": "un_subregion"})[["iso3", "un_region", "un_subregion"]]
    cov = cov.merge(cc.drop_duplicates("iso3"), on="iso3", how="left")
    who_c = who[["iso3", "country_who", "who_region"]].drop_duplicates("iso3")
    cov = who_c.merge(cov, on="iso3", how="left")
    cov["country"] = cov.country.where(cov.country.notna(), cov.country_who)
    miss = cov[cov.population.isna()]
    if len(miss):
        log(f"no World Bank population for {len(miss)} WHO countries: {miss.iso3.tolist()}")
    return cov


def main() -> None:
    who = read_who()
    log(f"WHO rows {len(who):,}; countries {who.iso3.nunique()}; "
        f"{who.period.min()} .. {who.period.max()}")
    # ---- completeness cut-off ------------------------------------------------
    per_month = who.groupby("month_idx").iso3.nunique()
    last_idx = None
    for idx in sorted(per_month.index):
        ref = per_month[(per_month.index < idx) & (per_month.index >= idx - 12)]
        if len(ref) >= 6 and per_month[idx] >= WHO["completeness_fraction"] * ref.median():
            last_idx = idx
    last_period = index_to_period(last_idx)
    log(f"last usable month {last_period}: {per_month[last_idx]} countries reported "
        f"(median of preceding 12 months {per_month[(per_month.index < last_idx) & (per_month.index >= last_idx - 12)].median():.0f}); "
        f"later months dropped: " + ", ".join(f"{index_to_period(i)} ({per_month[i]})"
                                             for i in per_month.index if i > last_idx))
    first_idx = month_index(WHO["first_year"], 1)
    rows, meta = [], []
    for iso3, g in who.groupby("iso3"):
        g = g[(g.month_idx >= first_idx) & (g.month_idx <= last_idx)]
        if g.empty:
            continue
        span = np.arange(first_idx, g.month_idx.max() + 1)
        s = g.set_index("month_idx").reindex(span)
        reported = s.cases.notna()
        s["cases"] = s.cases.fillna(0)
        s["cases_lab"] = s.cases_lab.fillna(0)
        for i, r in s.iterrows():
            rows.append(dict(iso3=iso3, period=index_to_period(i), month_idx=int(i),
                             cases=float(r.cases), cases_lab=float(r.cases_lab),
                             reported=bool(reported[i])))
        yr = g.groupby("year").cases.sum()
        meta.append(dict(iso3=iso3, country=g.country_who.iloc[0], who_region=g.who_region.iloc[0],
                         first_period=index_to_period(span[0]), last_period=index_to_period(span[-1]),
                         n_months=len(span), n_zero_filled=int((~reported).sum()),
                         total_2024=float(yr.get(2024, 0)), total_2025=float(yr.get(2025, 0)),
                         total_2026=float(yr.get(2026, 0)), last_usable_month=last_period))
    M = pd.DataFrame(rows)
    meta = pd.DataFrame(meta).sort_values("total_2026", ascending=False)
    cum = M.sort_values(["iso3", "month_idx"]).copy()
    cum["cum_cases"] = cum.groupby("iso3").cases.cumsum()
    write_csv(M, PROC / "measles_monthly.csv", "WHO monthly measles cases, zero-filled within span")
    write_csv(cum[["iso3", "period", "month_idx", "cum_cases"]], PROC / "measles_cumulative.csv",
              f"cumulative since {WHO['first_year']}-01; engine input")
    write_csv(meta, PROC / "measles_series_meta.csv", "per-country span and totals")
    log("largest 2026 totals:\n" + meta.head(12)[["iso3", "country", "total_2025", "total_2026",
                                                    "last_period", "n_zero_filled"]].to_string(index=False))
    # ---- covariates ------------------------------------------------------------
    cov = covariates(who)
    write_csv(cov, INTERIM / "country_covariates.csv", "World Bank population / GDP, latest year")
    # ---- subnational shares --------------------------------------------------
    sub = pd.read_csv(EXT / "subnational_measles_shares.csv")
    sub["share_of_national"] = sub.cases / sub.national_cases_at_snapshot
    popn = cov.set_index("iso3").population
    sub["national_population"] = sub.iso3.map(popn)
    agg = sub.groupby(["iso3", "snapshot"]).agg(share_listed=("share_of_national", "sum"),
                                                pop_listed=("population", "sum")).reset_index()
    sub = sub.merge(agg, on=["iso3", "snapshot"])
    sub["rest_share"] = 1 - sub.share_listed
    sub["rest_population"] = sub.national_population - sub.pop_listed
    write_csv(sub, PROC / "subnational_shares.csv", "state shares of national cases with denominators")
    log("subnational shares:\n" + sub[["iso3", "snapshot", "region_iso", "share_of_national",
                                         "rest_share"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
