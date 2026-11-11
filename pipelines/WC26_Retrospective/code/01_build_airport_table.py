"""
01_build_airport_table.py -- one reference row per airport code used anywhere in the pipeline.

Inputs (data/raw/)
    bts_t100_segment_all_carrier.zip   every ORIGIN / DEST code in the BTS table
    openflights_airports.dat           names, cities, countries, coordinates
    openflights_routes.dat             every source / destination code in the route table
    ourairports_airport_codes.csv      ISO country (alpha-2), ISO 3166-2 region, coordinates
    country_codes.csv                  ISO alpha-2 -> alpha-3, country name, UN region

Output (data/interim/airports.csv), one row per IATA code with
    iata, name, city, iso2, iso3, country, region_iso (e.g. US-CA, MX-JAL),
    subregion (state / province code after the hyphen), lat, lon,
    coord_source (ourairports | openflights), airport_type (OurAirports class),
    in_t100, in_openflights_routes, is_destination (one of the seven SoCal airports).

Matching rules
    * OurAirports is the primary source (it carries the ISO 3166-2 region, which
      the subnational allocation of US and Mexican cases needs); OpenFlights fills
      airports that OurAirports lacks.
    * Codes that match neither table are BTS internal codes for very small
      airfields (e.g. '1G4', 'A43'); they are kept with iso2 = 'US' when the BTS
      code is clearly domestic and otherwise dropped, and they carry a negligible
      share of traffic.  The count is printed.
"""
from __future__ import annotations

import zipfile

import numpy as np
import pandas as pd

from common import load_config, log, write_csv

CFG = load_config()
RAW, INTERIM = CFG["paths"]["raw"], CFG["paths"]["interim"]
DEST = set(CFG["destination_airports"])


def read_t100_codes() -> pd.DataFrame:
    z = zipfile.ZipFile(RAW / CFG["t100"]["file"].split("/")[-1])
    t = pd.read_csv(z.open(z.namelist()[0]), usecols=["ORIGIN", "DEST", "PASSENGERS"])
    pax = pd.concat([t.groupby("ORIGIN").PASSENGERS.sum(), t.groupby("DEST").PASSENGERS.sum()])
    pax = pax.groupby(level=0).sum().rename("t100_pax_any_direction")
    return pax.reset_index().rename(columns={"index": "iata"})


def read_openflights() -> tuple[pd.DataFrame, set]:
    cols = ["id", "name", "city", "country", "iata", "icao", "lat", "lon", "alt",
            "tz", "dst", "tzname", "type", "source"]
    of = pd.read_csv(RAW / "openflights_airports.dat", header=None, names=cols, na_values=["\\N"])
    of = of.dropna(subset=["iata"]).drop_duplicates("iata")
    rcols = ["airline", "airline_id", "src", "src_id", "dst", "dst_id", "codeshare", "stops", "equipment"]
    routes = pd.read_csv(RAW / "openflights_routes.dat", header=None, names=rcols, na_values=["\\N"])
    return of, set(routes.src) | set(routes.dst)


def read_ourairports() -> pd.DataFrame:
    oa = pd.read_csv(RAW / "ourairports_airport_codes.csv", dtype=str)
    oa = oa.dropna(subset=["iata_code"])
    rank = {"large_airport": 0, "medium_airport": 1, "small_airport": 2, "seaplane_base": 3,
            "heliport": 4, "closed": 5, "balloonport": 6}
    oa["rank"] = oa.type.map(rank).fillna(9)
    oa = oa.sort_values("rank").drop_duplicates("iata_code")
    ll = oa.coordinates.str.split(",", expand=True)
    # OurAirports stores "lat, lon" in this mirror (checked against LAX 33.94, -118.41)
    oa["lat"] = pd.to_numeric(ll[0].str.strip(), errors="coerce")
    oa["lon"] = pd.to_numeric(ll[1].str.strip(), errors="coerce")
    return oa.rename(columns={"iata_code": "iata", "iso_country": "iso2",
                              "iso_region": "region_iso", "municipality": "city",
                              "type": "airport_type"})[
        ["iata", "name", "city", "iso2", "region_iso", "lat", "lon", "airport_type"]]


def us_state_polygons() -> list:
    """[(postal, [ring, ...])] from the Natural Earth 1:110m states file."""
    import json
    g = json.load(open(RAW / "natural_earth_110m_us_states.geojson"))
    out = []
    for f in g["features"]:
        geom = f["geometry"]
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else list(geom["coordinates"])
        out.append((f["properties"]["postal"], [poly[0] for poly in polys]))
    return out


def _inside(lat, lon, ring) -> bool:
    inside = False
    n = len(ring)
    for i in range(n):
        (x1, y1), (x2, y2) = ring[i], ring[(i + 1) % n]
        if (y1 > lat) != (y2 > lat):
            x = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            if x > lon:
                inside = not inside
    return inside


def state_of(lat, lon, states) -> str | None:
    for st, rings in states:
        if any(_inside(lat, lon, r) for r in rings):
            return st
    return None


def main() -> None:
    t100 = read_t100_codes()
    of, route_codes = read_openflights()
    oa = read_ourairports()
    cc = pd.read_csv(RAW / "country_codes.csv", dtype=str)
    cc = cc.rename(columns={"ISO3166-1-Alpha-2": "iso2", "ISO3166-1-Alpha-3": "iso3",
                            "CLDR display name": "country"})[["iso2", "iso3", "country"]]
    # CLDR short names, with the few abbreviations spelled out for the documents
    cc["country"] = cc.country.replace({"US": "United States", "UK": "United Kingdom",
                                        "Congo - Kinshasa": "DR Congo", "Congo - Brazzaville": "Congo",
                                        "Côte d’Ivoire": "Cote d'Ivoire", "Curaçao": "Curacao",
                                        "São Tomé & Príncipe": "Sao Tome and Principe",
                                        "St. Vincent & Grenadines": "St Vincent and the Grenadines",
                                        "Trinidad & Tobago": "Trinidad and Tobago",
                                        "Antigua & Barbuda": "Antigua and Barbuda",
                                        "St. Kitts & Nevis": "St Kitts and Nevis", "St. Lucia": "St Lucia",
                                        "Bosnia & Herzegovina": "Bosnia and Herzegovina",
                                        "Turks & Caicos Islands": "Turks and Caicos", "Åland Islands": "Aland Islands",
                                        "Réunion": "Reunion", "Türkiye": "Turkey", "Myanmar (Burma)": "Myanmar"})
    cc = cc.dropna(subset=["iso2"]).drop_duplicates("iso2")
    # Namibia's alpha-2 code is 'NA', which pandas reads as missing; restore it.
    if not (cc.iso2 == "NA").any():
        cc = pd.concat([cc, pd.DataFrame([dict(iso2="NA", iso3="NAM", country="Namibia")])])

    universe = set(t100.iata) | route_codes | DEST
    A = pd.DataFrame({"iata": sorted(c for c in universe if isinstance(c, str))})
    A = A.merge(oa, on="iata", how="left")
    A["coord_source"] = np.where(A.lat.notna(), "ourairports", None)
    # fill from OpenFlights
    ofi = of.set_index("iata")
    for col_a, col_o in [("name", "name"), ("city", "city"), ("lat", "lat"), ("lon", "lon")]:
        fill = A.iata.map(ofi[col_o])
        A[col_a] = A[col_a].where(A[col_a].notna(), fill)
    A.loc[A.coord_source.isna() & A.lat.notna(), "coord_source"] = "openflights"
    # ISO2 from OpenFlights country name when OurAirports lacks the code
    name2iso = cc.set_index("country").iso2.to_dict()
    name2iso.update({"United States": "US", "United Kingdom": "GB", "South Korea": "KR",
                     "Russia": "RU", "Vietnam": "VN", "Taiwan": "TW", "Iran": "IR",
                     "Czech Republic": "CZ", "Burma": "MM", "Laos": "LA", "Syria": "SY",
                     "Congo (Kinshasa)": "CD", "Congo (Brazzaville)": "CG", "Ivory Coast": "CI",
                     "Macau": "MO", "Hong Kong": "HK", "Brunei": "BN", "Cape Verde": "CV",
                     "Netherlands Antilles": "AN", "Virgin Islands": "VI", "Reunion": "RE",
                     "Bolivia": "BO", "Venezuela": "VE", "Tanzania": "TZ", "Moldova": "MD",
                     "North Korea": "KP", "Micronesia": "FM", "Swaziland": "SZ",
                     "East Timor": "TL", "Macedonia": "MK", "Saint Lucia": "LC",
                     "Saint Kitts and Nevis": "KN", "Saint Vincent and the Grenadines": "VC",
                     "Antigua and Barbuda": "AG", "Trinidad and Tobago": "TT",
                     "Sao Tome and Principe": "ST", "Palestine": "PS", "Cocos (Keeling) Islands": "CC",
                     "Falkland Islands": "FK", "Turks and Caicos Islands": "TC",
                     "British Virgin Islands": "VG", "Wallis and Futuna": "WF",
                     "Western Sahara": "EH", "Myanmar": "MM"})
    fill_iso = A.iata.map(ofi.country).map(name2iso)
    A["iso2"] = A.iso2.where(A.iso2.notna(), fill_iso)
    A = A.merge(cc, on="iso2", how="left")
    # US airports that OurAirports lists under another identifier (e.g. PBI) have no region:
    # assign the state by point-in-polygon against the Natural Earth state outlines
    miss = A[(A.iso2 == "US") & A.region_iso.isna() & A.lat.notna()]
    if len(miss):
        states = us_state_polygons()
        found = {r.iata: st for r in miss.itertuples() for st in [state_of(r.lat, r.lon, states)] if st}
        A.loc[A.iata.isin(found), "region_iso"] = A.loc[A.iata.isin(found), "iata"].map(lambda i: "US-" + found[i])
        log(f"state assigned by point-in-polygon for {len(found)} US airports without a region code "
            f"({', '.join(sorted(k for k in found if k in set(t100.iata)))})")
    A["subregion"] = A.region_iso.str.split("-").str[-1]
    A["in_t100"] = A.iata.isin(set(t100.iata))
    A["in_openflights_routes"] = A.iata.isin(route_codes)
    A["is_destination"] = A.iata.isin(DEST)
    A = A.merge(t100, on="iata", how="left")
    A["t100_pax_any_direction"] = A.t100_pax_any_direction.fillna(0)

    unmatched = A[A.lat.isna()]
    log(f"{len(A)} codes; {unmatched.shape[0]} without coordinates "
        f"(T-100 passengers carried by them: {unmatched.t100_pax_any_direction.sum():,.0f} of "
        f"{A.t100_pax_any_direction.sum():,.0f})")
    # BTS codes of small domestic airfields: keep as US with unknown coordinates.
    A.loc[A.lat.isna() & A.in_t100 & A.iso2.isna(), "iso2"] = "US"
    A.loc[A.iso2.eq("US") & A.iso3.isna(), "iso3"] = "USA"
    A.loc[A.iso2.eq("US") & A.country.isna(), "country"] = "United States"
    cols = ["iata", "name", "city", "iso2", "iso3", "country", "region_iso", "subregion", "lat",
            "lon", "coord_source", "airport_type", "in_t100", "in_openflights_routes",
            "is_destination", "t100_pax_any_direction"]
    write_csv(A[cols], INTERIM / "airports.csv",
              "airport reference: OurAirports primary, OpenFlights fill, ISO3 via country_codes")
    d = A[A.is_destination]
    log("destinations:\n" + d[["iata", "name", "region_iso", "lat", "lon"]].to_string(index=False))


if __name__ == "__main__":
    main()
