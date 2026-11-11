"""00_fetch_data.py -- download the raw inputs of the heat chain from the Iowa Environmental Mesonet (IEM).

Two public, account-free services of Iowa State University's IEM are read:

  1. ASOS/AWOS/METAR download service      https://mesonet.agron.iastate.edu/request/download.phtml
     endpoint  cgi-bin/request/asos.py      routine hourly METARs (report_type=3) for one station, UTC, CSV:
                                            station, valid, lon, lat, tmpf, dwpf, relh ('M' = missing)
  2. NWS watch/warning/advisory archive     https://mesonet.agron.iastate.edu/request/gis/watchwarn.phtml
     endpoint  json/vtec_events.py          every VTEC-coded event of one forecast office in one year, JSON:
                                            phenomena, significance, issue, expire, product_issue, locations (zone names), ...

The files written here are the ones committed under data/raw/ (fetched 22 October 2026); running this script again
reproduces them for the same period, apart from late corrections the archive may have received since.

Usage:  python3 code/00_fetch_data.py            (needs outbound HTTPS to mesonet.agron.iastate.edu)
"""
from __future__ import annotations
import json
import pathlib
import sys
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
import yaml  # noqa: E402

cfg = yaml.safe_load(open(ROOT / "code" / "config.yaml"))
ASOS = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
VTEC = "https://mesonet.agron.iastate.edu/json/vtec_events.py"
start, end = cfg["period"]["start"], cfg["period"]["end"]
y1, m1, d1 = (int(x) for x in start.split("-"))
y2, m2, d2 = (int(x) for x in end.split("-"))


def fetch(url: str, timeout: int = 120) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "HEAT26_Retrospective (PHIA, UCLA) data fetch"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def asos_url(station: str) -> str:
    # one day past the end so that the last local day (UTC-7) is complete
    q = [("station", station), ("data", "tmpf"), ("data", "dwpf"), ("data", "relh"),
         ("year1", y1), ("month1", m1), ("day1", d1), ("year2", y2), ("month2", m2 + 1 if d2 >= 28 else m2), ("day2", 1 if d2 >= 28 else d2 + 1),
         ("tz", "Etc/UTC"), ("format", "onlycomma"), ("latlon", "yes"), ("elev", "no"), ("missing", "M"), ("trace", "T"),
         ("direct", "no"), ("report_type", "3")]
    return ASOS + "?" + urllib.parse.urlencode(q)


def main() -> None:
    asos_dir = ROOT / cfg["stations"]["dir"]; asos_dir.mkdir(parents=True, exist_ok=True)
    for sid in cfg["stations"]["ids"]:
        out = asos_dir / f"{sid}.csv"
        if out.exists() and "--force" not in sys.argv:
            print(f"keep  {out.relative_to(ROOT)}"); continue
        data = fetch(asos_url(sid))
        out.write_bytes(data); print(f"wrote {out.relative_to(ROOT)} ({len(data.splitlines()) - 1} rows)")
    vtec_dir = ROOT / cfg["nws_products"]["dir"]; vtec_dir.mkdir(parents=True, exist_ok=True)
    for f in cfg["nws_products"]["files"]:
        wfo, year = f.split("_")[0], f.split("_")[1].split(".")[0]
        out = vtec_dir / f
        if out.exists() and "--force" not in sys.argv:
            print(f"keep  {out.relative_to(ROOT)}"); continue
        j = json.loads(fetch(f"{VTEC}?wfo={wfo}&year={year}"))
        out.write_text(json.dumps(j)); print(f"wrote {out.relative_to(ROOT)} ({len(j['events'])} events)")


if __name__ == "__main__":
    main()
