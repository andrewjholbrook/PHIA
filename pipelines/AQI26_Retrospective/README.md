<h1 align="center">AQI26_Retrospective, version 2 (the grid edition)</h1>
<p align="center"><b>Two-day-ahead PM<sub>2.5</sub> forecasts at the LA28 venues and the World Cup fan zones —<br>the smoke and fireworks of summer 2026 as they would have been flagged, on AirNow's daily grids</b></p>
<p align="center">
<i>PHIA · Public Health Intelligence for Action · UCLA Fielding School of Public Health, with the Georgetown / MedStar Health Security Operations Center</i><br>
<sub>Python 3 · pandas · scikit-learn · rasterio · matplotlib · regenerable with <code>bash run_all.sh</code> (about an hour on two cores, most of it the stress test)</sub>
</p>

> **Part of one repository.** This pipeline sits in `pipelines/` of the PHIA repository, beside the other three.
> `bash run_all.sh` at the top of the repository runs the four in order; the pinned environment is `requirements.txt`
> there, and `README.md` there says how the pieces fit. The heat chain reads this
> chain's outputs in place.

> **One sentence.** For every LA28 venue and World Cup fan-zone site, this repository reads the daily mean
> PM<sub>2.5</sub> AQI from AirNow's gridded archive (May–August 2026), forecasts it two days ahead with the
> PHIA twenty-four-model scheme (version 3) every day of the summer, scored as issued over the World Cup, Olympic and Paralympic
> dates on the 2026 calendar; reads the forecasts against the AQI
> bands as ROUTINE / VERIFY / ACT; and says, location by location and event by event, when a flag would have
> been raised, whether the air then reached the level, and what the air district's own advisories had already
> said.

> **Data status: REAL.** Version 1 ran on a synthetic stand-in for AirNow monitor data (every air-quality host
> was unreachable from the build environment) and interpolated monitors to venues. Version 2 replaces that
> input with the daily grids and venue extractions supplied by Cyrus Sinai (14 October 2026); the pipeline's own
> sampling of the grids reproduces his venue values exactly (`data/processed/raster_check.csv`).

---

## What the pipeline does

```
data/raw/rasters/US-YYMMDD-max_pm25.tif   123 daily grids, 24-h mean PM2.5 AQI, ~0.0225 deg (C. Sinai, from AirNow GRIB2)
data/raw/cyrus/*_wide.csv, *_long.csv       the 54 LA28 venues x 123 days (C. Sinai, R)
data/external/la28_venue_setting.csv        outdoor / covered / indoor; Paralympic flag and sports (LA28 venue plan, June 2025)
data/external/events_summer_2026.csv        72 outdoor event days (8 SoFi matches, 4 Fan Festival days, 30 fan-zone days, 30 Dodgers home dates)
data/external/fan_zone_sites.csv            the 10 fan-zone sites
data/external/advisories_2026.csv           the two AQMD particle advisories (17 June structure fire; 2 July fireworks)
          |
  01_build_series.py   sites -> grid cells ('locations'; 44, of which 35 in the LA region; Paralympic flag carried) -> daily series; LA map window
  02_run_forecasts.py  the shared engine, version 3 (level_engine.py): twenty-four models in four families (baselines; extrapolators;
                       ETS / ARIMA / Theta by maximum likelihood; six pooled learners) x 3 horizons x every issue day; champion, mixtures,
                       median, mean, Comb (own conformal and ACI intervals at 50 % and 80 %); MALE and WIS;
                       the configured decision forecast at the decision horizon (decision_h2.csv)
  03_events_bands.py   bands, outcomes, events over the analysis windows (config period.analysis_windows), Olympic- and
                       Paralympic-window venue-days, advisory episodes, the advisory as a forecast -> tex/numbers.tex
  04_figures.py        main figure (map with Paralympic venues marked + two-segment timeline, final size, no titles) and three SI figures
  05_tables.py         tex/tab_*.tex
```

Each script documents its inputs, outputs and rules at the top of the file and appends one line per output
to `data/PROVENANCE.md`.

## Quick start

```bash
pip install -r requirements.txt
# the 123 daily grids are in data/raw/rasters/ (US-YYMMDD-max_pm25.tif); if they are absent the run says so and uses
# the series built from them at the last full run. The two venue CSVs are in data/raw/cyrus/ (data/README.md).
bash run_all.sh
bash run_all.sh --downstream         # reuse the series, the forecast archive and the stress test; redo bands, figures, tables
```

## Results over the analysis windows, 11 June–30 July and 15–27 August 2026 (the World Cup, Olympic and Paralympic dates on the 2026 calendar; LA region: 35 locations, 63 days, 2,205 location-days)

- The engine runs from 1 May (six weeks of warm-up); every count below refers to target days in the two windows.
  The gap between them (31 July–14 August) is outside the analysis. Venues carry a `paralympic` flag (21 of the
  45 LA venues; 12 of them outdoor or covered) from the LA28 Paralympic venue plan of June 2025.
- The air was below the sensitive-groups level on 99.5 % of location-days (31 % Good, 69 % Moderate); the 10
  location-days at or above it fell on three days — 20 June (Pomona, 107; smoke from the Boyle Heights structure
  fire of 17–24 June) and 4–5 July (the Independence Day fireworks: San Gabriel Valley and northern Orange County
  at 107–132, Pomona 164 on 5 July, the only Unhealthy day). No event day (61 in the windows) reached the level; the
  highest was 94 at Dodger Stadium on 20 June.
- The air district advised both episodes before the first exceedance: the fire advisory on 17 June (first
  exceedance 20 June; extended 19 and 22 June) and the fireworks advisory on 2 July (exceedances 4–5 July).
- The decision layer reads one issued forecast selected out of sample (`forecast.decision_forecast: auto`): the
  combination with the lowest MALE at two days over the warm-up targets (11 May–10 June), which was the
  equal-weight mean of the twenty-four models (warm-up MALE 0.263, ahead of the median 0.274, the softmax mixture
  0.275, persistence 0.277, the error-weighted mixture 0.279, the top-three mean 0.305 and the champion 0.335). In
  the windows: mean 0.199, persistence 0.215, champion 0.221, best other combination (softmax mixture) 0.20, oracle
  0.19; its WIS 0.91 of persistence's; 80 % coverage 86 % (ACI 81 %), 50 % coverage 58 %. The champion at two days was
  a learner in 34 % of location-days (ridge alone in 25 %), an extrapolator in 29 %, a baseline in 23 % and a classical
  model in 14 %. The mean flagged none of the exceedances in advance (misses by construction: a fire inside the lead
  time; a scheduled emission).
- Decision rule: the point forecast's band gave 6 flags (all false, all in the days after an episode: 6 and 7 July)
  and 10 misses; the escalation rule (upper 80 % bound may raise the band) gave 38 flags, all false. No event day was
  flagged under either rule. At one day the mean's error is a third lower and level with persistence (0.142 vs
  0.148); its band gives 2 hits (5 July at Pomona and Industry Hills, the second fireworks day, which persistence
  catches too), 3 false alarms and 8 misses.
- The advisory read as VERIFY at every LA location on the 10 advisory days: 350 location-days flagged, all 10
  exceedances caught, 340 standing location-days; 17 event days fell under an advisory, none reached the level.
- LA28 Olympic dates shifted to 2026 (14–30 July, 17 days): maximum daily AQI at any location 66 (Exposition Park,
  16 July); no venue-day flagged by the point forecast or under the escalation rule, none reached the level.
- LA28 Paralympic dates shifted to 2026 (15–27 August, 13 days): maximum daily AQI at any location 65 (Whittier
  Narrows, 27 August) and 64 at a Paralympic venue; no venue-day flagged under either rule, none reached the level.
  `games_venue_days.csv`, `paralympic_venue_days.csv` and `venue_days_both_windows.csv` hold the venue-by-venue
  counts; `tex/tab_games.tex` sets them side by side.

## Repository layout

```
AQI26_Retrospective/
├── README.md, run_all.sh, requirements.txt
├── code/            config.yaml · common.py · 01..05 scripts · level_engine.py
├── data/README.md   what the inputs are and where they came from
├── data/raw/        rasters/ (123 GeoTIFF) · cyrus/ (the two venue CSVs)
├── data/external/   venue settings · events · fan-zone sites · advisories · dl/counties.json
├── data/processed/  venues, sites, locations, series_long, forecasts_all.csv.gz, skill, location_days, event_forecasts,
│                    games_venue_days, paralympic_venue_days, venue_days_both_windows, episode_summary, summary.json,
│                    la_grid_summary.npz, raster_check.csv
├── figures/         aqi_map.pdf · aqi_timeline.pdf (main figure panels) · aqi_skill.pdf · aqi_examples.pdf · aqi_games_window.pdf
└── tex/             numbers.tex · tab_*.tex
```

## Sources

AirNow file archive, daily PM2.5 AQI grids (https://files.airnowtech.org/) and the AirNow Mapping Fact Sheet
(24-h mean AQI for PM; IDW power 5, 10 neighbours; GMT). LA28 venue points: Los Angeles County Department of
Regional Planning GIS team (N. Franchino), via C. Sinai. Events: NBC Los Angeles (SoFi matches; Fan Festival and
fan zones), MLB.com press release (Dodgers 2026 schedule, highlighted home series). Advisories: South Coast AQMD
news releases of 17 June and 2 July 2026; LA County DPH release of 19 June 2026. Paralympic venues and dates:
LA28 Paralympic venue plan (LA28 newsroom, June 2025) and the IPC announcement of the ceremony venues (2025).
County outlines: Census cartographic boundaries via the Plotly mirror.

## Known limitations

The daily mean understates the exposure of an evening event (4 July: hazardous hours expected after dark,
daily means Moderate to USG); the hourly grids of the archive would resolve it. The escalation rule should be
replaced by a probability-of-exceedance rule at the owner's cost–loss ratio. The event list is partial (full
Dodgers schedule; concerts). Venue settings are assigned by hand. AmericaFest at the Rose Bowl was dropped from
the event list because its 2026 edition could not be verified.

## Severe scenarios (stress test, 3 November 2026)
`code/06_stress_test.py` injects two synthetic smoke episodes into every site cell's daily AQI series over the
Paralympic dates (from 17 August 2026): S1, a two-day rise to a daily AQI of 175 (Unhealthy) held six days with a
three-day fall, the basin-wide week of the September 2020 fires; S2, AQI 250 (Very Unhealthy) held eight days. The
scheme is rerun as issued with the same configuration and decision forecast (no retuning) and the decision forecast's
bands are read against the scenario's bands (lead of the first VERIFY and ACT flag over the onset, hits and misses,
ACT-level hits and misses, standing flags after the episode). Outputs: `data/processed/stress_scenarios.csv`,
`stress_forecasts.csv.gz`, `stress_summary.json`, `tex/tab_stress.tex`, `tex/numbers_stress.tex` (macros
`\aqistress...`). Reported in the SI Appendix, section 9.

