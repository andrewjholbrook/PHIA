"""
00_fetch_public_data.py -- fetch the openly hosted inputs and write data/raw/MANIFEST.json.

Six inputs are downloaded from GitHub-hosted mirrors of public datasets (the
authoritative hosts -- OpenFlights, the World Bank API, OurAirports -- are not
reachable from every research network, whereas raw.githubusercontent.com usually is).
Two inputs cannot be scripted because their hosts require an interactive query
form: the BTS T-100 segment table and the WHO measles workbook.  The exact query
settings are printed below and repeated in data/README.md.

For every file in data/raw/ the script records name, source URL, description,
licence, size, SHA-256 and the date it was (down)loaded in data/raw/MANIFEST.json.
A later run verifies the hashes and reports any file that has changed, so a
collaborator can tell whether they are working from the same inputs.

Usage:  python code/00_fetch_public_data.py [--force]
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import urllib.request

from common import ROOT, load_config, log, sha256

CFG = load_config()
RAW = CFG["paths"]["raw"]

# --------------------------------------------------------------------------- #
# What we fetch.  'file' is the local name; 'url' the exact source; 'note' is what
# the file is and why the pipeline needs it.
# --------------------------------------------------------------------------- #
PUBLIC = [
    dict(file="openflights_airports.dat",
         url="https://raw.githubusercontent.com/jpatokal/openflights/master/data/airports.dat",
         description="OpenFlights airport table (id, name, city, country, IATA, ICAO, lat, lon, "
                     "altitude, tz offset, DST, tz, type, source). No header row.",
         licence="Open Database License (ODbL) / Database Contents License",
         use="Airport names, coordinates and countries for every IATA code."),
    dict(file="openflights_routes.dat",
         url="https://raw.githubusercontent.com/jpatokal/openflights/master/data/routes.dat",
         description="OpenFlights route table, one row per airline x route "
                     "(airline, airline id, source IATA, source id, dest IATA, dest id, "
                     "codeshare, stops, equipment). Snapshot of June 2014; no header row.",
         licence="ODbL",
         use="Global route topology for airports outside the US-touching BTS network "
             "(carrier counts per route serve as a frequency proxy)."),
    dict(file="worldbank_population.csv",
         url="https://raw.githubusercontent.com/datasets/population/main/data/population.csv",
         description="World Bank WDI SP.POP.TOTL, total population by country and year "
                     "(Country Name, Country Code [ISO3], Year, Value).",
         licence="CC-BY 4.0 (World Bank), repackaged by datasets/population (PDDL)",
         use="Per-capita incidence and the gravity model."),
    dict(file="worldbank_gdp.csv",
         url="https://raw.githubusercontent.com/datasets/gdp/main/data/gdp.csv",
         description="World Bank WDI NY.GDP.MKTP.CD, GDP in current US$ by country and year.",
         licence="CC-BY 4.0 (World Bank), repackaged by datasets/gdp (PDDL)",
         use="GDP per capita for the gravity model."),
    dict(file="country_codes.csv",
         url="https://raw.githubusercontent.com/datasets/country-codes/main/data/country-codes.csv",
         description="Comprehensive country code table (ISO 3166-1 alpha-2/alpha-3, "
                     "UN M49, region, sub-region, capital, ...).",
         licence="PDDL",
         use="Mapping between ISO2 (airports) and ISO3 (WHO, World Bank)."),
    dict(file="natural_earth_110m_land.geojson",
         url="https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_land.geojson",
         description="Natural Earth 1:110m land polygons (GeoJSON), from the natural-earth-vector repository.",
         licence="Public domain (Natural Earth)",
         use="Coastlines for the Equal Earth map in the main figure."),
    dict(file="ourairports_airport_codes.csv",
         url="https://raw.githubusercontent.com/datasets/airport-codes/main/data/airport-codes.csv",
         description="OurAirports airport table (ident, type, name, elevation, continent, "
                     "iso_country, iso_region, municipality, icao_code, iata_code, coordinates).",
         licence="Public domain (OurAirports)",
         use="ISO 3166-2 region (US state / Mexican state) of each airport, and a second "
             "source of coordinates for airports missing from OpenFlights."),
    dict(file="natural_earth_110m_us_states.geojson",
         url="https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_1_states_provinces.geojson",
         description="Natural Earth 1:110m admin-1 states and provinces (GeoJSON): the 50 US states and "
                     "the District of Columbia, with ISO 3166-2 codes.",
         licence="Public domain (Natural Earth)",
         use="State outlines for the United States map in the main figure, shaded by the "
             "wastewater detection rate."),
    dict(file="jhu_uid_fips_lookup.csv",
         url="https://raw.githubusercontent.com/CSSEGISandData/COVID-19/master/csse_covid_19_data/UID_ISO_FIPS_LookUp_Table.csv",
         description="Johns Hopkins CSSE UID / ISO / FIPS lookup table: one row per US state, "
                     "territory and county (FIPS, name, centroid latitude / longitude, population; "
                     "US Census 2019 estimates).",
         licence="CC BY 4.0 (JHU CSSE)",
         use="State and territory populations for the wastewater-based allocation of the US "
             "measles forecast, and county centroids for the CDC wastewater plants, which are "
             "published without coordinates."),
]

MANUAL = [
    dict(file=CFG["t100"]["file"].split("/")[-1],
         url="https://www.transtats.bts.gov/DL_SelectFields.aspx?gnoyr_VQ=FIM&QO_fu146_anzr=Nv4+Pn44vr45",
         description="BTS T-100 Segment (All Carriers), downloaded 2026-09-30. Fields requested: "
                     "PASSENGERS, UNIQUE_CARRIER, UNIQUE_CARRIER_NAME, ORIGIN_AIRPORT_ID, ORIGIN, "
                     "DEST_AIRPORT_ID, DEST, AIRCRAFT_TYPE, YEAR, MONTH; filter year = 2026 "
                     "(months 1-6 published). One row per carrier x segment x aircraft type x month; "
                     "PASSENGERS = passengers transported on the non-stop segment. The zip holds "
                     "T_T100_SEGMENT_ALL_CARRIER.csv.",
         licence="US Government work, public domain",
         use="Passenger volumes on every non-stop segment with at least one US endpoint, "
             "including all international segments into the seven Southern California airports."),
    dict(file=CFG["who"]["file"].split("/")[-1],
         url="https://immunizationdata.who.int/global/wiise-detail-page/measles-reported-cases-and-incidence "
             "(button 'Provisional monthly measles and rubella data', file 404-table-web-epi-curve-data.xlsx)",
         description="WHO provisional monthly measles and rubella surveillance data by country "
                     "(sheet WEB: Region, Country, ISO3, Year, Month, suspect / clinical / "
                     "epi-linked / lab-confirmed / total measles cases, rubella cases, discarded). "
                     "Vintage: as published in September 2026; covers 2012-01 to 2026-09.",
         licence="WHO data policy (open, attribution)",
         use="Monthly measles case series for 193 countries; the forecast targets."),
    dict(file=CFG["wastewater"]["file"].split("/")[-1],
         url="Provided by the Georgetown / MedStar Health Security Operations Center (HSOC), "
             "October 2026; compiled from CDC 'Wastewater Data for Measles' "
             "(https://data.cdc.gov/Public-Health-Surveillance/CDC-Wastewater-Data-for-Measles/akvg-8vrb) "
             "and Verily Public Health plant pages (https://publichealth.verily.com/)",
         description="US measles wastewater samples, 1 January to 2 August 2026, one row per "
                     "plant x sample (R data file). Columns: source, link, plant_name, plant_state, "
                     "plant_code, plant_city, plant_country, plant_zipcode, sewershed_population, "
                     "plant_latitude, plant_longitude (Verily only), county_fips, counties_served, "
                     "sample_collection_date, pathogen, unit (liter / gram), copies_per_unit, "
                     "copies_per_pmmov, lod (CDC only). 36,935 rows, 830 plant identifiers, 50 states; "
                     "3,022 CDC rows repeat Verily samples and are removed by 03b_wastewater_signal.py.",
         licence="CDC: US Government work, public domain; Verily: published for public health use. "
                 "The compilation is HSOC's. It is not in this repository and is available on request "
                 "(data/README.md); the hash and size below are those of the file as received.",
         on_request=True,
         use="Domestic measles landscape: state allocation of the US forecast by current "
             "wastewater detections, and the Los Angeles County sewershed signal used for "
             "reconciliation."),
]


def fetch(entry: dict, force: bool = False) -> None:
    dest = RAW / entry["file"]
    if dest.exists() and not force:
        log(f"present   {entry['file']} ({dest.stat().st_size/1e6:.1f} MB)")
        return
    log(f"download  {entry['url']}")
    req = urllib.request.Request(entry["url"], headers={"User-Agent": "WC26_Retrospective/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as fh:
        fh.write(r.read())
    log(f"saved     {entry['file']} ({dest.stat().st_size/1e6:.1f} MB)")


def main(force: bool = False) -> None:
    for e in PUBLIC:
        fetch(e, force)
    absent = [e for e in MANUAL if not (RAW / e["file"]).exists()]
    missing = [e for e in absent if not e.get("on_request")]
    for e in missing:
        log(f"MISSING   {e['file']} -- obtain manually from {e['url']}")
    for e in absent:
        if e.get("on_request"):      # not an error: the step that reads it keeps the summaries of the last full run
            log(f"ABSENT    {e['file']} -- not in the repository, available on request (data/README.md)")
    # ---- manifest -------------------------------------------------------------
    manifest_path = RAW / "MANIFEST.json"
    old = json.load(open(manifest_path)) if manifest_path.exists() else {}
    manifest = {}
    for e in PUBLIC + MANUAL:
        p = RAW / e["file"]
        rec = dict(e)
        if p.exists():
            rec["sha256"] = sha256(p)
            rec["bytes"] = p.stat().st_size
            prev = old.get(e["file"], {})
            rec["loaded"] = prev.get("loaded", dt.date.today().isoformat())
            if prev.get("sha256") and prev["sha256"] != rec["sha256"]:
                log(f"CHANGED   {e['file']}: sha256 differs from the recorded manifest")
                rec["loaded"] = dt.date.today().isoformat()
        elif e.get("on_request") and old.get(e["file"], {}).get("sha256"):
            # the record of the file as it was received stays, so that a copy obtained on request can be checked against it
            prev = old[e["file"]]
            rec["sha256"], rec["bytes"], rec["loaded"] = prev["sha256"], prev["bytes"], prev["loaded"]
        else:
            rec["sha256"] = None
            rec["bytes"] = None
            rec["loaded"] = None
        manifest[e["file"]] = rec
    with open(manifest_path, "w") as fh:
        json.dump(manifest, fh, indent=2)
    log(f"wrote {manifest_path.relative_to(ROOT)}")
    if missing:
        sys.exit("Manual inputs missing; see messages above.")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
