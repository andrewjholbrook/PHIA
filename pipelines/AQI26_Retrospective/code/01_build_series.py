"""01_build_series.py -- venues, sites and daily AQI series from the AirNow daily grids.

Inputs
  data/raw/rasters/US-YYMMDD-max_pm25.tif   123 daily grids (24-h mean PM2.5 AQI), 1 May-31 Aug 2026
  data/raw/cyrus/..._wide.csv               the 54 LA28 venues with the grid value on each day (C. Sinai, R)
  data/external/la28_venue_setting.csv      outdoor / covered / indoor
  data/external/fan_zone_sites.csv          the World Cup fan-zone sites that are not LA28 venues
Outputs (data/processed/)
  venues.csv        one row per venue: id, name, jurisdiction, zone, lat, lon, setting, region, loc_id
  sites.csv         one row per site (venue or fan zone) with its grid cell and loc_id
  locations.csv     one row per distinct grid cell ('location'): loc_id, row, col, lat, lon, members, region
  series_long.csv   loc_id, date, aqi            (the series the engine forecasts)
  raster_check.csv  venue x day agreement between the CSV and our own sampling of the grids
  la_grid_summary.npz  the LA map window: per-cell summer maximum, days >= VERIFY, days >= ACT, transform
Rules
  * The value at a point is the grid cell containing it (no interpolation; the grid is already an
    interpolation of monitors by AirNow).
  * Venues and sites that fall in the same cell share one series ('location'); duplicate series would
    otherwise be counted several times in the skill tables.
  * The file date is the day of the 24-h mean (AirNow Mapping Fact Sheet).
"""
from __future__ import annotations
import datetime as dt
import glob
import json
import numpy as np
import pandas as pd
import rasterio
from rasterio.transform import rowcol
from rasterio.windows import from_bounds
from common import load_config, path, PROCESSED, provenance

cfg = load_config()
start = dt.date.fromisoformat(cfg["period"]["start"])
end = dt.date.fromisoformat(cfg["period"]["end"])
days = [start + dt.timedelta(i) for i in range((end - start).days + 1)]

# ---- venues -----------------------------------------------------------------
wide = pd.read_csv(path(cfg["venues"]["wide_csv"]))
setting = pd.read_csv(path(cfg["venues"]["setting_csv"]))
ven = wide[["venue_id", "Venue_Name", "Jurisdicti", "Sports_All", "Categories", "Zone_Name", "LAT", "LONG"]].copy()
ven.columns = ["venue_id", "name", "jurisdiction", "sports", "categories", "zone", "lat", "lon"]
ven["name"] = ven["name"].replace({"TBD": "Race walk course (downtown)"})  # the venue file names the race walk course TBD
ven = ven.merge(setting[["venue_id", "setting", "paralympic"]], on="venue_id", how="left")
ven["paralympic"] = ven["paralympic"].fillna("")
assert ven["setting"].notna().all()
b = cfg["venues"]["la_box"]
ven["region"] = np.where((ven.lon > b["lon_min"]) & (ven.lon < b["lon_max"]) & (ven.lat > b["lat_min"]) & (ven.lat < b["lat_max"]), "LA", "outside")
daycols = [c for c in wide.columns if c.endswith("_AQI")]
assert len(daycols) == len(days), (len(daycols), len(days))
csv_vals = wide[daycols].to_numpy(dtype=float)  # venues x days

# ---- sites: venues + fan zones ---------------------------------------------------
fz = pd.read_csv(path(cfg["sites"]["fan_zones_csv"]))
sites = pd.concat([
    pd.DataFrame({"site_id": "V" + ven.venue_id.astype(str), "site_name": ven.name, "lat": ven.lat, "lon": ven.lon, "kind": "LA28 venue", "region": ven.region, "setting": ven.setting, "paralympic": ven.paralympic}),
    pd.DataFrame({"site_id": fz.site_id, "site_name": fz.site_name, "lat": fz.lat, "lon": fz.lon, "kind": "World Cup fan zone", "region": "LA", "setting": "outdoor", "paralympic": ""}),
], ignore_index=True)

# ---- rasters ---------------------------------------------------------------------
rdir = path(cfg["raster"]["dir"])
files = {d: rdir / cfg["raster"]["pattern"].format(yymmdd=d.strftime("%y%m%d")) for d in days}
missing = [d for d, f in files.items() if not f.exists()]
assert not missing, missing
with rasterio.open(files[days[0]]) as src:
    transform, crs, res = src.transform, src.crs, src.res
rows_cols = [rowcol(transform, lon, lat) for lon, lat in zip(sites.lon, sites.lat)]
sites["row"] = [rc[0] for rc in rows_cols]
sites["col"] = [rc[1] for rc in rows_cols]

ext = cfg["map"]["extent"]
sampled = np.full((len(sites), len(days)), np.nan)
la_stack = []
for j, d in enumerate(days):
    with rasterio.open(files[d]) as src:
        a = src.read(1)
        sampled[:, j] = a[sites.row.values, sites.col.values]
        w = from_bounds(ext["lon_min"], ext["lat_min"], ext["lon_max"], ext["lat_max"], src.transform)
        w = w.round_offsets().round_lengths()
        la_stack.append(src.read(1, window=w))
        if j == 0:
            la_transform = src.window_transform(w)
la_stack = np.stack(la_stack)  # days x rows x cols
assert np.isfinite(sampled).all(), "nodata at a site"

# ---- agreement check between the CSV and our sampling ------------------------
nven = len(ven)
diff = sampled[:nven, :] - csv_vals
chk = pd.DataFrame({"venue_id": ven.venue_id, "name": ven.name,
                    "max_abs_diff": np.abs(diff).max(axis=1), "n_days_differ": (np.abs(diff) > 0.5).sum(axis=1)})
chk.to_csv(PROCESSED / "raster_check.csv", index=False)
print("CSV vs raster sampling: venues with any difference:", int((chk.n_days_differ > 0).sum()), "; max abs diff:", float(chk.max_abs_diff.max()))

# ---- locations = distinct grid cells ------------------------------------------
sites["cell"] = sites.row.astype(str) + "_" + sites.col.astype(str)
cells = sites.groupby("cell", sort=False).agg(row=("row", "first"), col=("col", "first"), n_sites=("site_id", "size"),
                                              members=("site_name", lambda s: " | ".join(s)),
                                              region=("region", "first"), any_outdoor=("setting", lambda s: int((s != "indoor").any())),
                                              any_venue=("kind", lambda s: int((s == "LA28 venue").any())),
                                              any_paralympic=("paralympic", lambda s: int((s.fillna("") != "").any()))).reset_index()
# centre of the cell
cells["lon"] = [transform * (c + 0.5, r + 0.5) for r, c in zip(cells.row, cells.col)]
cells["lat"] = [xy[1] for xy in cells.lon]
cells["lon"] = [xy[0] for xy in cells.lon]
cells = cells.sort_values(["region", "lon"], ascending=[True, True]).reset_index(drop=True)
cells["loc_id"] = ["L%02d" % (i + 1) for i in range(len(cells))]
# a short label: the first LA28 venue in the cell, else the site name
def short_label(members):
    first = members.split(" | ")[0]
    rep = {"2028 Stadium": "SoFi Stadium", "Valley Complex 2": "Valley Complex 2--4", "Valley Complex 1": "Valley Complex 1",
           "Galen Center": "USC (Galen Center)", "DTLA Arena": "Downtown arenas", "Alamitos Beach Stadium": "Long Beach",
           "Race walk course (downtown)": "Downtown (Union Station)", "Exposition Park Stadium": "Exposition Park", "Fairgrounds Cricket Stadium": "Fairplex, Pomona",
           "Comcast Squash Center at Universal Studios": "Universal Studios", "International Broadcast Center (IBC)": "Burbank (IBC)",
           "Long Beach Aquatics Center": "Long Beach", "Carson Courts": "Carson", 
           "LA Convention Center Hall 1": "LA Convention Center", "Athletes' Village (UCLA)": "UCLA village", "Media Village (USC)": "USC village",
           "Whittier Narrows Clay Shooting Center": "Whittier Narrows", "Industry Hills MTB Course": "Industry Hills", "Rose Bowl Aquatics Center": "Rose Bowl",
           "Griffith Observatory": "Griffith Park", "Riviera Country Club": "Riviera", "Santa Anita Park": "Santa Anita", "Honda Center": "Honda Center, Anaheim",
           "Port of Los Angeles": "Port of LA", "Marine Stadium": "Marine Stadium", "Belmont Shore": "Belmont Shore", "Venice Beach": "Venice Beach",
           "Dodger Stadium": "Dodger Stadium", "LA Memorial Coliseum": "Coliseum", "LA Zoo": "LA Zoo", "Peacock Theater": "Downtown arena",
           "Columbus Stadium": "Columbus", "Nashville Stadium": "Nashville", "New York Stadium": "New York", "OKC Softball Park": "Oklahoma City",
           "OKC Whitewater Center": "Oklahoma City (whitewater)", "San Diego Stadium": "San Diego", "San Jose Stadium": "San Jose", "St. Louis Stadium": "St. Louis",
           "Trestles State Beach": "Trestles", "Intuit Dome": "Inglewood (Intuit Dome)", "Main Press Center (MPC)": "Inglewood (MPC)"}
    return rep.get(first, first)
cells["label"] = cells.members.map(short_label)
sites = sites.merge(cells[["cell", "loc_id"]], on="cell", how="left")
ven["loc_id"] = sites.loc[sites.kind == "LA28 venue", "loc_id"].values

# ---- series -----------------------------------------------------------------------
first_idx = sites.groupby("loc_id").apply(lambda g: g.index[0]).to_dict()
recs = []
for loc, i in first_idx.items():
    for j, d in enumerate(days):
        recs.append((loc, d.isoformat(), float(sampled[i, j])))
series = pd.DataFrame(recs, columns=["loc_id", "date", "aqi"]).sort_values(["loc_id", "date"])

ven.to_csv(PROCESSED / "venues.csv", index=False)
sites.drop(columns=["cell"]).to_csv(PROCESSED / "sites.csv", index=False)
cells.drop(columns=["cell"]).to_csv(PROCESSED / "locations.csv", index=False)
series.to_csv(PROCESSED / "series_long.csv", index=False)
vb, ab = cfg["decision_bands"]["verify"], cfg["decision_bands"]["act"]
np.savez_compressed(PROCESSED / "la_grid_summary.npz", max_aqi=la_stack.max(axis=0), days_verify=(la_stack >= vb).sum(axis=0),
                    days_act=(la_stack >= ab).sum(axis=0), transform=np.array(la_transform.to_gdal()), dates=np.array([d.isoformat() for d in days]),
                    stack=la_stack.astype(np.int16))
meta = {"grid_resolution_deg": [float(res[0]), float(res[1])], "crs": str(crs), "n_days": len(days), "n_venues": int(nven),
        "n_sites": int(len(sites)), "n_locations": int(len(cells)), "n_locations_LA": int((cells.region == "LA").sum()),
        "la_window_shape": list(la_stack.shape[1:]), "first_day": days[0].isoformat(), "last_day": days[-1].isoformat()}
json.dump(meta, open(PROCESSED / "series_meta.json", "w"), indent=1)
print(json.dumps(meta))
print(cells[["loc_id", "label", "n_sites", "region"]].to_string())
provenance("code/01_build_series.py", ["data/processed/venues.csv", "data/processed/sites.csv", "data/processed/locations.csv",
                                        "data/processed/series_long.csv", "data/processed/raster_check.csv", "data/processed/la_grid_summary.npz"])
