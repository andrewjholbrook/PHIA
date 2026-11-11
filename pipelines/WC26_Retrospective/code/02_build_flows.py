"""
02_build_flows.py -- load the BTS T-100 segment table and build the monthly segment flows.

Input   data/raw/bts_t100_segment_all_carrier.zip  (see data/README.md for the query)
Outputs
    data/interim/t100_segments_monthly.csv
        origin, dest, month, pax, carriers  -- passengers on each non-stop segment,
        summed over carriers and aircraft types, one row per segment x month.
    data/processed/socal_direct_inbound.csv
        origin, dest, month, pax  -- the subset whose dest is one of the seven
        Southern California airports, with origin metadata joined (country, state).
    data/processed/socal_inbound_summary.csv
        per-airport and per-month totals used in the text.

Notes on the T-100 data
    * PASSENGERS counts passengers transported on the non-stop segment, in the
      month of departure, for all carriers reporting to BTS (US carriers on all
      segments; foreign carriers on segments with a US endpoint).  A passenger
      flying Dhaka -> Doha -> Los Angeles appears once, on the DOH -> LAX segment.
      Script 06 (network) redistributes a share of each segment's passengers to
      upstream airports; see the methods appendix.
    * The download must carry the YEAR column (tick it in the BTS query); the loader
      stops with a message if it is absent, and keeps the rows of config t100.year
      (2026: the file holds months 1-6, the latest half-year BTS had released when it
      was pulled in September 2026).  Every downstream table carries the 'period'
      string YYYY-MM.
    * Segments with zero passengers (all-cargo flights, ferry flights) are dropped.
    * Foreign carriers report to BTS with a lag: in the file used here Air Canada,
      Copa, Emirates, Air India, French bee and a few others have no rows for June
      (some for May) although they operated.  For a *foreign* carrier (one that
      operates no US-domestic segment) whose last reported month is April or May,
      the missing months up to June are imputed, segment by segment, with the mean
      of that carrier-segment's last two reported months; imputed rows carry
      imputed = True and their total is printed.  US carriers are never imputed:
      Spirit Airlines, the largest carrier without June rows, ceased operations on
      2 May 2026, so its absence is real (see data/README.md).
"""
from __future__ import annotations

import zipfile

import pandas as pd

from common import load_config, log, write_csv

CFG = load_config()
RAW, INTERIM, PROC = CFG["paths"]["raw"], CFG["paths"]["interim"], CFG["paths"]["processed"]
DEST = CFG["destination_airports"]
YEAR = CFG["t100"]["year"]


def load_t100() -> pd.DataFrame:
    z = zipfile.ZipFile(RAW / CFG["t100"]["file"].split("/")[-1])
    name = z.namelist()[0]
    t = pd.read_csv(z.open(name))
    log(f"T-100 rows {len(t):,}; columns {t.columns.tolist()}")
    if "YEAR" not in t.columns:
        raise SystemExit("T-100 file has no YEAR column: re-run the BTS query with YEAR ticked "
                         "(see data/README.md).")
    years = t.groupby("YEAR").size().to_dict()
    log(f"rows by YEAR: {years}; keeping {YEAR}")
    if YEAR not in years:
        raise SystemExit(f"config t100.year = {YEAR} but the file holds {sorted(years)}")
    t = t[t.YEAR == YEAR]
    t = t[t.PASSENGERS > 0]
    months = sorted(t.MONTH.unique())
    assert months == CFG["t100"]["months_available"], f"months in file {months} differ from config"
    cs = (t.groupby(["UNIQUE_CARRIER_NAME", "ORIGIN", "DEST", "MONTH"]).PASSENGERS.sum()
           .reset_index().rename(columns={"UNIQUE_CARRIER_NAME": "carrier", "ORIGIN": "origin",
                                          "DEST": "dest", "MONTH": "month", "PASSENGERS": "pax"}))
    cs["imputed"] = False
    cs = pd.concat([cs, impute_late_reporters(cs, months[-1])], ignore_index=True)
    seg = (cs.groupby(["origin", "dest", "month"])
             .agg(pax=("pax", "sum"), carriers=("carrier", "nunique"), pax_imputed=("pax", lambda s: s[cs.loc[s.index, "imputed"]].sum()))
             .reset_index())
    seg["period"] = [f"{YEAR}-{m:02d}" for m in seg.month]
    return seg


def impute_late_reporters(cs: pd.DataFrame, last_month: int) -> pd.DataFrame:
    """Rows to add for foreign carriers whose reporting stops one or two months early."""
    A = pd.read_csv(INTERIM / "airports.csv").set_index("iata")
    us = set(A.index[A.iso2.isin(["US", "PR", "VI", "GU", "AS", "MP"])])
    # a carrier is 'foreign' when US-domestic segments carry < 5 % of its passengers
    # (Air Canada, for instance, reports a few hundred diversion / charter passengers on US-US pairs)
    dom_share = (cs[cs.origin.isin(us) & cs.dest.isin(us)].groupby("carrier").pax.sum()
                 / cs.groupby("carrier").pax.sum()).fillna(0)
    last = cs.groupby("carrier").month.max()
    late = [c for c in last.index if dom_share.get(c, 0) < 0.05 and last_month - 2 <= last[c] < last_month]
    add = []
    for c in late:
        g = cs[cs.carrier == c]
        lm = last[c]
        recent = g[g.month.isin([lm - 1, lm])]
        base = recent.groupby(["origin", "dest"]).pax.mean()
        active = set(zip(g[g.month == lm].origin, g[g.month == lm].dest))
        for (o, d), p in base.items():
            if (o, d) not in active:
                continue
            for m in range(lm + 1, last_month + 1):
                add.append(dict(carrier=c, origin=o, dest=d, month=m, pax=float(p), imputed=True))
    add = pd.DataFrame(add)
    if len(add):
        summary = add.groupby("carrier").pax.sum().sort_values(ascending=False)
        log(f"imputed {add.pax.sum():,.0f} passengers for {len(late)} late-reporting foreign carriers "
            f"({100 * add.pax.sum() / cs.pax.sum():.2f}% of all passengers):\n" + summary.round(0).head(12).to_string())
    return add


def main() -> None:
    seg = load_t100()
    seg = seg[seg.origin != seg.dest]
    write_csv(seg, INTERIM / "t100_segments_monthly.csv",
              f"BTS T-100 segment passengers by origin x dest x month, year={YEAR}")
    A = pd.read_csv(INTERIM / "airports.csv")
    meta = A.set_index("iata")[["name", "city", "iso2", "iso3", "country", "subregion", "lat", "lon"]]
    inb = seg[seg.dest.isin(DEST)].copy()
    inb = inb.join(meta, on="origin")
    inb["domestic"] = inb.iso2.eq("US")
    write_csv(inb.sort_values(["dest", "month", "pax"], ascending=[True, True, False]),
              PROC / "socal_direct_inbound.csv",
              "non-stop passengers into the seven SoCal airports by origin airport and month")
    by_dest = inb.groupby("dest").pax.sum().sort_values(ascending=False)
    by_month = inb.groupby("period").pax.sum()
    n_orig = inb.origin.nunique()
    n_intl = inb[~inb.domestic].origin.nunique()
    n_ctry = inb[~inb.domestic].iso3.nunique()
    log(f"{n_orig} origin airports with non-stop service into SoCal, {n_intl} of them abroad in "
        f"{n_ctry} countries; inbound passengers Jan-Jun {inb.pax.sum():,.0f}")
    log("by destination:\n" + by_dest.to_string())
    log("by month:\n" + by_month.to_string())
    summ = pd.concat([
        by_dest.rename("pax").reset_index().assign(kind="destination").rename(columns={"dest": "key"}),
        by_month.rename("pax").reset_index().assign(kind="month").rename(columns={"period": "key"}),
        inb.groupby("origin").pax.sum().sort_values(ascending=False).head(40).rename("pax")
           .reset_index().assign(kind="top_origin").rename(columns={"origin": "key"}),
    ])
    write_csv(summ[["kind", "key", "pax"]], PROC / "socal_inbound_summary.csv", "summary totals")


if __name__ == "__main__":
    main()
