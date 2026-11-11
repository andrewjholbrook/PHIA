"""01_build_series.py -- samples -> weekly series per plant.

Input    data/raw/cdph_nov_gii_socal.csv      one row per sample (00_fetch_data.py)
Outputs  data/processed/samples.csv           the samples kept, with the week (Monday) and the two measures
         data/processed/weekly.csv            plant, week, n, conc (weekly median of log concentration, back-transformed),
                                              pmmov (the same for noro/PMMoV x 1e6), filled flag
         data/processed/series_long.csv       loc_id, date (week Monday), aqi (= conc; the engine's value column)
         data/processed/series_long_pmmov.csv the variant series
         data/processed/plants.csv            plants with county, population, coordinates, samples, weeks, filled weeks
         data/processed/series_meta.json
Rules    week = the ISO week, labelled by its Monday; the weekly value is the median of log(y) over the week's samples,
         back-transformed; a value at or below the limit of detection would be replaced by half the plant's smallest positive
         value (none in this pull); a week without a sample is filled by log-linear interpolation and flagged; filled weeks are
         not scored as outcomes. The common calendar runs from `series.calendar_start` to `series.calendar_end`.
"""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from common import load_config, path, PROCESSED, provenance

cfg = load_config(); S = cfg["source"]; SR = cfg["series"]
df = pd.read_csv(path(S["raw_csv"]))
df["date"] = pd.to_datetime(df.sample_collect_date)
df["week"] = (df.date - pd.to_timedelta(df.date.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d")
df["conc"] = df.pcr_target_avg_conc.astype(float)
df["pmmov_conc"] = df.hum_frac_mic_conc.astype(float)
# limit of detection: a non-positive concentration is replaced by half the plant's smallest positive value
for k, g in df.groupby("plant_key"):
    m = (df.plant_key == k) & (df.conc <= 0)
    if m.any():
        df.loc[m, "conc"] = 0.5 * g.loc[g.conc > 0, "conc"].min()
df["pmmov"] = df.conc / df.pmmov_conc * 1e6
df = df[(df.week >= SR["calendar_start"]) & (df.week <= SR["calendar_end"])].copy()
df.to_csv(PROCESSED / "samples.csv", index=False)

cal = [d.strftime("%Y-%m-%d") for d in pd.date_range(SR["calendar_start"], SR["calendar_end"], freq="7D")]
rows = []
for k in S["plants"]:
    g = df[df.plant_key == k]
    agg = g.groupby("week").agg(n=("conc", "size"), conc=("conc", lambda s: float(np.exp(np.median(np.log(s))))),
                                pmmov=("pmmov", lambda s: float(np.exp(np.median(np.log(s)))))).reindex(cal)
    agg["n"] = agg.n.fillna(0).astype(int)
    agg["filled"] = (agg.n == 0).astype(int)
    for col in ["conc", "pmmov"]:
        lz = np.log(agg[col]); agg[col] = np.exp(lz.interpolate(limit_direction="both"))
    agg["plant"] = k; agg["week"] = agg.index
    rows.append(agg.reset_index(drop=True))
weekly = pd.concat(rows, ignore_index=True)[["plant", "week", "n", "conc", "pmmov", "filled"]]
weekly.to_csv(PROCESSED / "weekly.csv", index=False)
weekly.rename(columns={"plant": "loc_id", "week": "date", "conc": "aqi"})[["loc_id", "date", "aqi"]].to_csv(PROCESSED / "series_long.csv", index=False)
weekly.rename(columns={"plant": "loc_id", "week": "date", "pmmov": "aqi"})[["loc_id", "date", "aqi"]].to_csv(PROCESSED / "series_long_pmmov.csv", index=False)

pl = []
for k, p in S["plants"].items():
    g = df[df.plant_key == k]; w = weekly[weekly.plant == k]
    pl.append(dict(plant=k, name=p["name"], short=p["short"], site_id=p["site_id"], county=p["county"], population=p["population"], lat=p["lat"], lon=p["lon"],
                   samples=len(g), first_sample=str(g.date.min().date()), last_sample=str(g.date.max().date()), weeks=len(w), filled_weeks=int(w.filled.sum()),
                   below_lod=int((g.pcr_target_below_lod == "yes").sum()), median_conc=float(g.conc.median())))
plants = pd.DataFrame(pl); plants.to_csv(PROCESSED / "plants.csv", index=False)
meta = dict(n_plants=len(plants), n_samples=int(plants.samples.sum()), n_weeks=len(cal), calendar_start=cal[0], calendar_end=cal[-1],
            filled_weeks=int(weekly.filled.sum()), below_lod=int(plants.below_lod.sum()), samples_per_week_median=float(weekly[weekly.n > 0].n.median()),
            first_sample=str(df.date.min().date()), last_sample=str(df.date.max().date()))
json.dump(meta, open(PROCESSED / "series_meta.json", "w"), indent=1)
print(json.dumps(meta, indent=1)); print(plants[["plant", "samples", "weeks", "filled_weeks", "median_conc"]].to_string())
provenance("code/01_build_series.py", ["data/processed/samples.csv", "data/processed/weekly.csv", "data/processed/series_long.csv",
                                        "data/processed/series_long_pmmov.csv", "data/processed/plants.csv", "data/processed/series_meta.json"])
