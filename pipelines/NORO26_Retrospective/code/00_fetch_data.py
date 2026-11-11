"""00_fetch_data.py -- pull the norovirus GII samples of the Southern California plants from the CDPH open-data portal.

Source   California Department of Public Health, Cal-SuWers wastewater surveillance data (NWSS format),
         https://data.ca.gov/dataset/cdph-wastewater-surveillance-data-california ; the CSV resource is held in a CKAN
         datastore on data.chhs.ca.gov and can be queried by SQL (datastore_search_sql). pcr_target = 'nov gii' is
         norovirus GII; lab VLT is Verily, the WastewaterSCAN laboratory; concentrations are copies per g dry sludge and
         hum_frac_mic_conc is the PMMoV concentration in the same units.
Output   data/raw/cdph_nov_gii_socal.csv  one row per sample: plant_key, site_id, wwtp_name, facility, county,
         population_served, lat, lon, sample_id, sample_collect_date, pcr_target, units, pcr_target_avg_conc,
         hum_frac_mic_conc, pcr_target_below_lod, lod_sewage, quality_flag, qc_ignore, dashboard_ignore, analysis_ignore
The committed file was pulled on 27 October 2026 (samples through 21 October 2026); running this script again reproduces
it for the same plants, plus whatever the portal has added since. Usage: python3 code/00_fetch_data.py [--force]
"""
from __future__ import annotations
import csv
import json
import pathlib
import sys
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
import yaml  # noqa: E402

cfg = yaml.safe_load(open(ROOT / "code" / "config.yaml"))
S = cfg["source"]
FIELDS = ["sample_collect_date", "pcr_target_avg_conc", "hum_frac_mic_conc", "pcr_target_below_lod", "lod_sewage", "quality_flag",
          "qc_ignore", "dashboard_ignore", "analysis_ignore", "sample_id", "wwtp_name", "facility_name"]


def query(sql: str) -> list[dict]:
    url = S["ckan_sql"] + "?" + urllib.parse.urlencode({"sql": sql})
    req = urllib.request.Request(url, headers={"User-Agent": "NORO26_Retrospective (PHIA, UCLA) data fetch"})
    with urllib.request.urlopen(req, timeout=180) as r:
        j = json.loads(r.read())
    assert j.get("success"), j
    return j["result"]["records"]


def main() -> None:
    out = ROOT / S["raw_csv"]
    if out.exists() and "--force" not in sys.argv:
        print(f"keep {out.relative_to(ROOT)} (use --force to re-download)"); return
    rows = []
    for key, p in S["plants"].items():
        sql = (f"SELECT {', '.join(FIELDS)} FROM \"{S['resource_id']}\" WHERE pcr_target = '{S['pcr_target']}' "
               f"AND site_id = '{p['site_id']}' ORDER BY sample_collect_date")
        recs = query(sql)
        print(f"{key}: {len(recs)} samples, {recs[0]['sample_collect_date'][:10]} to {recs[-1]['sample_collect_date'][:10]}")
        for r in recs:
            rows.append(dict(plant_key=key, site_id=p["site_id"], wwtp_name=r["wwtp_name"], facility=p["name"], county=p["county"],
                             population_served=p["population"], lat=p["lat"], lon=p["lon"], sample_id=r["sample_id"],
                             sample_collect_date=r["sample_collect_date"][:10], pcr_target=S["pcr_target"], units="copies/g dry sludge",
                             pcr_target_avg_conc=r["pcr_target_avg_conc"], hum_frac_mic_conc=r["hum_frac_mic_conc"],
                             pcr_target_below_lod=r["pcr_target_below_lod"], lod_sewage=r["lod_sewage"], quality_flag=r["quality_flag"],
                             qc_ignore=r["qc_ignore"], dashboard_ignore=r["dashboard_ignore"], analysis_ignore=r["analysis_ignore"]))
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(f"wrote {out.relative_to(ROOT)} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
