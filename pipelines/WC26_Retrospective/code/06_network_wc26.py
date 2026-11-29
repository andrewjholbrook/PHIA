"""
06_network_wc26.py -- the World Cup 2026 mobility network: edges, effective distance,
one-stop attribution of passengers into Southern California.

Inputs
    data/interim/t100_segments_monthly.csv   (script 02)
    data/interim/airports.csv                (script 01)
    data/raw/openflights_routes.dat
Outputs
    data/processed/network_edges_wc26.csv        u, v, w (passengers in the World Cup
                                                 month), source (t100 | openflights)
    data/processed/effective_distance_wc26.csv   airport, d_eff, path (to the SoCal super-node)
    data/processed/flows_wc26.csv                origin airport, direct passengers, passengers
                                                 attributed through one connection, total,
                                                 scaled to the World Cup window, per day
    data/processed/flows_monthly_attributed.csv  the same attribution for every month in the
                                                 T-100 file (origin, period, direct, via
                                                 connection, total, per day) -- used by the
                                                 as-issued time series in script 08
    data/processed/network_summary.json          the counts that the paper quotes (segments by source,
                                                 passengers per carrier-route, origins, direct and
                                                 attributed origins), which script 08 writes as macros

Scaling: T-100 gives passengers for the calendar month of June 2026 (30 days).
The World Cup window is 2026-06-11 .. 2026-07-19 (39 days); window passengers =
June passengers x 39/30, i.e. the June daily rate is assumed to hold through the
window (T-100 for July was not yet published when the file was pulled).
"""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd

import network_lib as nl
from common import load_config, log, write_csv

CFG = load_config()
RAW, INTERIM, PROC = CFG["paths"]["raw"], CFG["paths"]["interim"], CFG["paths"]["processed"]
DEST = CFG["destination_airports"]
NET = CFG["network"]


def window_days(key: str) -> int:
    w = CFG["windows"][key]
    return (w["end"] - w["start"]).days + 1


def main() -> None:
    t100 = pd.read_csv(INTERIM / "t100_segments_monthly.csv")
    airports = pd.read_csv(INTERIM / "airports.csv")
    routes = nl.load_openflights_routes(RAW / "openflights_routes.dat")
    months = NET["wc26_months"]
    E = nl.build_weights(t100, routes, airports, months)
    log(f"edges: {len(E):,} ({(E.source == 't100').sum():,} T-100, {(E.source == 'openflights').sum():,} "
        f"OpenFlights); passengers per carrier-route used for OpenFlights edges: "
        f"{E.attrs['passengers_per_carrier_route']:,.0f}")
    write_csv(E, PROC / "network_edges_wc26.csv", f"segment weights, T-100 months {months}")
    Ec = nl.collapse_destinations(E, DEST)
    d, paths = nl.effective_distance(Ec)
    D = d.reset_index().rename(columns={"index": "airport"})
    D["path"] = D.airport.map(lambda a: " > ".join(paths[a]))
    D["hops"] = D.airport.map(lambda a: len(paths[a]) - 1)
    write_csv(D.sort_values("d_eff"), PROC / "effective_distance_wc26.csv",
              "effective distance to the SoCal super-node, World Cup network")
    A = nl.one_stop_attribution(E, DEST, airports, NET["connection_share_default"],
                                NET["connection_share_by_airport"])
    # scale the June month to the event window
    days_in_month = sum((dt.date(CFG["t100"]["year"], m % 12 + 1, 1) - dt.date(CFG["t100"]["year"], m, 1)).days
                        for m in months)
    scale = window_days("wc26") / days_in_month
    A["window_days"] = window_days("wc26")
    A["pax_window"] = A.total * scale
    A["pax_per_day"] = A.total / days_in_month
    A = A.merge(D[["airport", "d_eff", "hops"]], left_on="origin", right_on="airport", how="left").drop(columns="airport")
    write_csv(A, PROC / "flows_wc26.csv", "attributed passengers into SoCal, World Cup month scaled to window")
    n_dir = (A.direct > 0).sum(); n_tot = (A.total >= 1).sum()
    log(f"{n_dir} direct origins; {n_tot} origins with >= 1 attributed passenger; "
        f"window passengers {A.pax_window.sum():,.0f} over {window_days('wc26')} days")
    # the counts that the paper quotes, for step 08 to write as macros
    summary = dict(passengers_per_carrier_route=float(E.attrs["passengers_per_carrier_route"]),
                   edges_t100=int((E.source == "t100").sum()), edges_openflights=int((E.source == "openflights").sum()),
                   origins=int(len(D)), direct_origins=int(n_dir), attributed_origins=int(n_tot))
    with open(PROC / "network_summary.json", "w") as fh:
        json.dump(summary, fh, indent=2)
    log("wrote data/processed/network_summary.json")
    log("top attributed origins:\n" + A.head(15)[["origin", "direct", "via_connection", "total", "d_eff", "hops"]]
        .round(0).to_string(index=False))
    # ---- the same attribution month by month, for the as-issued time series ------
    rows = []
    for m in CFG["t100"]["months_available"]:
        Em = nl.build_weights(t100, routes, airports, [m])
        Am = nl.one_stop_attribution(Em, DEST, airports, NET["connection_share_default"],
                                     NET["connection_share_by_airport"])
        days = (dt.date(CFG["t100"]["year"] + (m == 12), m % 12 + 1, 1) - dt.date(CFG["t100"]["year"], m, 1)).days
        Am["period"] = f"{CFG['t100']['year']}-{m:02d}"; Am["days"] = days; Am["pax_per_day"] = Am.total / days
        rows.append(Am[["origin", "period", "direct", "via_connection", "total", "days", "pax_per_day"]])
    write_csv(pd.concat(rows, ignore_index=True), PROC / "flows_monthly_attributed.csv",
              "one-stop attribution of passengers into SoCal for every T-100 month")
    meta = airports.set_index("iata")
    A["iso3"] = A.origin.map(meta.iso3)
    top_intl = A[A.iso3 != "USA"].groupby("iso3").total.sum().sort_values(ascending=False).head(15)
    log("top foreign countries by attributed passengers:\n" + top_intl.round(0).to_string())


if __name__ == "__main__":
    main()
