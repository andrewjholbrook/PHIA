"""01_build_series.py -- hourly station observations -> daily maximum heat index per station; sites -> nearest station.

Inputs   data/raw/asos/{ID}.csv        IEM ASOS download, routine hourly METARs, UTC: station, valid, lon, lat, tmpf, dwpf, relh
         ../AQI26_Retrospective/data/processed/sites.csv (read in place)   the 55 sites of the smoke chain (45 LA venues + 10 fan zones) with coordinates and AQI cells
Outputs  data/processed/hourly.csv      station, valid_utc, local, tmpf, dwpf, relh, hi (NWS heat index, F)
         data/processed/daily.csv       station, date (local), hi_max, t_max, hi_eve (17-22 h max), n_obs_day, qc_ok, filled
         data/processed/series_long.csv loc_id (= station), date, aqi (= daily maximum heat index; the engine's value column)
         data/processed/stations.csv    station, name, lat, lon, zones, n_sites, members
         data/processed/sites.csv       the 55 sites with their station and distance (km), their AQI cell kept for the joint flag
Rules    local day = UTC - 7 h (PDT). A daily maximum is valid when at least `daily_qc_min_obs` observations fall in
         10:00-20:00 local; invalid days are filled by linear interpolation between neighbours and flagged.
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from common import load_config, path, smoke, PROCESSED, heat_index_f, rh_from_t_td, haversine_km, provenance

cfg = load_config()
S = cfg["stations"]; off = cfg["period"]["timezone_offset_hours"]
d0, d1 = cfg["period"]["start"], cfg["period"]["end"]
days = [str(d.date()) for d in pd.date_range(d0, d1)]
frames = []
for sid in S["ids"]:
    df = pd.read_csv(path(f"{S['dir']}/{sid}.csv"), na_values=["M"])
    df["valid_utc"] = pd.to_datetime(df["valid"])
    df["local"] = df["valid_utc"] + pd.Timedelta(hours=off)
    df = df[(df["local"] >= pd.Timestamp(d0)) & (df["local"] < pd.Timestamp(d1) + pd.Timedelta(days=1))].copy()
    df["station"] = sid
    rh = df["relh"].where(df["relh"].notna(), rh_from_t_td(df["tmpf"], df["dwpf"]))
    df["rh_used"] = rh
    df["hi"] = heat_index_f(df["tmpf"], rh)
    df.loc[df["tmpf"].isna(), "hi"] = np.nan
    frames.append(df[["station", "valid_utc", "local", "lon", "lat", "tmpf", "dwpf", "relh", "rh_used", "hi"]])
hourly = pd.concat(frames, ignore_index=True)
hourly.to_csv(PROCESSED / "hourly.csv", index=False)

lo, hi_h = S["daily_window_local"]; e0, e1 = S["evening_window_local"]
hourly["date"] = hourly["local"].dt.date.astype(str)
hourly["hour"] = hourly["local"].dt.hour
recs = []
for sid in S["ids"]:
    h = hourly[hourly.station == sid]
    for d in days:
        hd = h[h.date == d]
        day_obs = hd[(hd.hour >= lo) & (hd.hour <= hi_h) & hd.hi.notna()]
        eve = hd[(hd.hour >= e0) & (hd.hour <= e1) & hd.hi.notna()]
        ok = len(day_obs) >= S["daily_qc_min_obs"]
        recs.append(dict(station=sid, date=d, hi_max=hd.hi.max() if ok else np.nan, t_max=hd.tmpf.max() if ok else np.nan,
                         hi_eve=eve.hi.max() if len(eve) else np.nan, n_obs_day=int(len(day_obs)), qc_ok=int(ok)))
daily = pd.DataFrame(recs)
daily["filled"] = 0
for sid in S["ids"]:
    m = daily.station == sid
    for col in ["hi_max", "t_max"]:
        s = daily.loc[m, col]
        miss = s.isna()
        if miss.any():
            daily.loc[m, col] = s.interpolate(limit_direction="both").values
            if col == "hi_max":
                daily.loc[m & daily[col].notna() & miss.reindex(daily.index, fill_value=False), "filled"] = 1
daily["hi_max"] = daily["hi_max"].round(1); daily["t_max"] = daily["t_max"].round(1); daily["hi_eve"] = daily["hi_eve"].round(1)
daily.to_csv(PROCESSED / "daily.csv", index=False)
series = daily.rename(columns={"station": "loc_id", "hi_max": "aqi"})[["loc_id", "date", "aqi"]]
series.to_csv(PROCESSED / "series_long.csv", index=False)

# stations and sites
st = hourly.groupby("station").agg(lat=("lat", "first"), lon=("lon", "first")).reset_index()
st["name"] = st.station.map(S["names"]); st["zones"] = st.station.map(lambda s: "; ".join(S["zones"][s]))
sites = pd.read_csv(smoke(cfg, "aqi_sites_csv"))
sites = sites.rename(columns={"loc_id": "aqi_loc_id"})
sites = sites[sites.region == "LA"].copy()
D = np.array([[haversine_km(r.lat, r.lon, s.lat, s.lon) for s in st.itertuples()] for r in sites.itertuples()])
j = D.argmin(axis=1)
sites["station"] = st.station.values[j]; sites["dist_km"] = D[np.arange(len(sites)), j].round(1)
sites.to_csv(PROCESSED / "sites.csv", index=False)
mem = sites.groupby("station").site_name.apply(lambda s: "; ".join(s)).to_dict()
st["n_sites"] = st.station.map(sites.groupby("station").size()).fillna(0).astype(int)
st["members"] = st.station.map(mem).fillna("")
st.to_csv(PROCESSED / "stations.csv", index=False)

meta = dict(n_stations=len(st), n_sites=len(sites), days=len(days), hourly_rows=int(len(hourly)),
            qc_invalid_days=int((daily.qc_ok == 0).sum()), filled_days=int(daily.filled.sum()),
            invalid_by_station=daily[daily.qc_ok == 0].groupby("station").size().to_dict(),
            max_dist_km=float(sites.dist_km.max()), median_dist_km=float(sites.dist_km.median()))
json.dump(meta, open(PROCESSED / "series_meta.json", "w"), indent=1)
print(json.dumps(meta, indent=1))
print(st[["station", "name", "n_sites", "zones"]].to_string())
print(daily.groupby("station").hi_max.agg(["max", "mean"]).round(1).to_string())
provenance("code/01_build_series.py", ["data/processed/hourly.csv", "data/processed/daily.csv", "data/processed/series_long.csv",
                                        "data/processed/stations.csv", "data/processed/sites.csv", "data/processed/series_meta.json"])
