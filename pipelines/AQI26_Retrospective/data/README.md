# data/

- `raw/rasters/US-YYMMDD-max_pm25.tif` — 123 daily grids, one per day from 1 May to 31 August 2026 (306 MB), converted
  to GeoTIFF by C. Sinai from the GRIB2 files of the AirNow file archive (https://files.airnowtech.org/). Despite the
  `max_pm25` in the file name these are the 24-hour mean PM2.5 AQI (AirNow Mapping Fact Sheet: the daily GRIB2 files
  hold the daily AQI, the 8-hour daily maximum for ozone and the 24-hour average for PM). Grid of 0.0225 degrees (about
  2.5 km) over the contiguous United States, AQI as float32 integers, no missing value in the Los Angeles window;
  interpolated by AirNow from monitors (inverse distance, power 5, 10 nearest neighbours); days in GMT. Read by
  `code/01_build_series.py`. If the folder is empty, `run_all.sh` says so and uses the series built from the grids at
  the last full run (`processed/series_long.csv` and its companions).
- `raw/cyrus/LA28_Olympics_venues_daily_mean_PM25_AQI_May_thru_Aug_2026_wide.csv`, `..._long.csv` — the grid value at
  each of the 54 LA28 venues (venue_id, name, jurisdiction, sports, categories, zone, lat, lon) on each of the 123
  days, extracted in R by C. Sinai. Venue points from the Los Angeles County Department of Regional Planning GIS team
  (N. Franchino). 45 venues are in the Los Angeles region (Honda Center in Anaheim included); 9 are elsewhere
  (Columbus, Nashville, New York, Oklahoma City twice, San Diego, San Jose, St. Louis, Trestles). The pipeline takes
  the venue list from the wide file and samples the grids itself; its values reproduce these exactly (no difference
  over 54 × 123 values; `processed/raster_check.csv`).
- `external/` — hand-curated tables with a source per row: `la28_venue_setting.csv` (outdoor, covered, or indoor;
  Paralympic flag and sports), `events_summer_2026.csv` (the outdoor event days), `fan_zone_sites.csv` (the ten
  fan-zone sites), `advisories_2026.csv` (the two air-district particle advisories); `dl/counties.json`, county
  boundaries for the map.
- `processed/` — everything derived, written by the numbered scripts; `PROVENANCE.md` lists each file with the script
  that wrote it, the time, and a hash.

The grids and the two venue files were prepared by a collaborator and are not a public download as they stand (the
GRIB2 files they come from are). Agree their release with him before this repository is made public.
