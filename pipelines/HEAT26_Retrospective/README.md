<h1 align="center">HEAT26_Retrospective</h1>
<p align="center"><b>Two-day-ahead heat index at the LA28 venues and the World Cup fan zones, read together with the smoke chain —<br>the heat of summer 2026 as it would have been flagged, from hourly airport observations and the Weather Service's own products</b></p>
<p align="center">
<i>PHIA · Public Health Intelligence for Action · UCLA Fielding School of Public Health, with the Georgetown / MedStar Health Security Operations Center</i><br>
<sub>Python 3 · pandas · scikit-learn · statsmodels · LightGBM · matplotlib · regenerable with <code>bash run_all.sh</code> (about half an hour on two cores)</sub>
</p>

> **Part of one repository.** This pipeline sits in `pipelines/` of the PHIA repository, beside the other three.
> `bash run_all.sh` at the top of the repository runs the four in order; the pinned environment is `requirements.txt`
> there, and `README.md` there says how the pieces fit. This chain reads the
> smoke chain (`../AQI26_Retrospective`) in place and keeps no copy of its files, so the smoke chain has to have run first.


> **One sentence.** For each of fourteen airport weather stations of Los Angeles and Orange Counties and the western
> Inland Empire, this repository computes the National Weather Service heat index from the hourly observations of
> May–August 2026, takes its daily maximum, forecasts it two days ahead with the PHIA twenty-four-model scheme (version 3) every day of
> the summer, scored as issued over the World Cup, Olympic and Paralympic dates on the 2026 calendar; bands the forecasts
> by the Weather Service's heat-index categories as ROUTINE / VERIFY / ACT; scores the Weather Service's own heat
> advisories, watches and warnings on the same line; assigns the 55 LA28 venues and World Cup fan-zone sites of the smoke
> chain (`AQI26_Retrospective` v2) to their nearest station; and reads heat and smoke together at every site, every event
> and every Olympic and Paralympic venue-day as a **joint flag**, the higher of the two bands.

> **Data status: REAL.** Hourly observations and the Weather Service's products come from two public services of the
> Iowa Environmental Mesonet (Iowa State University), fetched 22 October 2026; nothing is synthetic. The chain reads
> stations rather than a grid: a venue's heat is its nearest airport's (median 6.6 km, at most 17.9 km). The gridded
> upgrade — hourly temperature and dew point of NOAA's Real-Time Mesoscale Analysis (URMA, 2.5 km) at every venue —
> is the planned upgrade and would
> replace `01_build_series.py` without touching the rest.

---

## What the pipeline does

```
data/raw/asos/{ID}.csv               hourly METARs of 14 stations, 1 May-31 Aug 2026 (UTC): tmpf, dwpf, relh      (IEM ASOS service)
data/raw/vtec/LOX_2026.json, SGX_2026.json   every 2026 watch/warning/advisory of the Los Angeles/Oxnard and San Diego offices (IEM VTEC archive)
../AQI26_Retrospective/               read in place, never copied (code/config.yaml, `sites`): the smoke chain's sites, AQI series and
                                      location-days (its decision forecast and outcomes per cell-day), events, advisories, LA grid summary
data/external/dl/counties.json        county boundaries for the map
          |
  00_fetch_data.py     (optional) re-download data/raw/ from the Mesonet
  01_build_series.py   hourly heat index (NWS Rothfusz regression with adjustments) -> daily maximum per station (QC: >= 6 observations
                       10:00-20:00 local, else interpolated and flagged) -> engine series; sites -> nearest station (haversine)
  02_run_forecasts.py  the shared engine, version 3 (level_engine.py): twenty-four models in four families (baselines, extrapolators,
                       ETS / ARIMA / Theta by maximum likelihood, six pooled learners) x 3 horizons x every issue day; champion, mixtures,
                       median, mean, Comb; 50 % and 80 % conformal intervals; MALE and WIS; decision forecast selected out of sample on
                       the warm-up targets
  03_events_bands.py   bands (VERIFY >= 90 F, ACT >= 103 F), outcomes, escalation sensitivity; NWS products in effect per station and
                       local day (HT.Y / XH.A -> VERIFY, XH.W -> ACT), scored on the same line; episodes and leads; site-days with the
                       joint flag, exposed sites, events, Olympic and Paralympic venue-days; the persistence forecast read by the same
                       rules (its flag record, and who flagged the first day of each episode) -> data/processed/summary.json, tex/numbers.tex
  04_figures.py        main figure (map of stations and sites over the smoke maximum; two-segment timeline of heat and smoke by station
                       group with forecast outcomes, products, advisories, events and a record strip) and three SI figures (skill, four
                       stations, Games windows)
  05_tables.py         tex/tab_*.tex (stations, skill, windows, products, events, joint, Games)
```

Each script documents its inputs, outputs and rules at the top of the file and appends one line per output to
`data/PROVENANCE.md`. Every tunable assumption lives in `code/config.yaml` with a comment giving its source.

## Quick start

```bash
pip install -r requirements.txt
bash run_all.sh                      # the raw inputs are committed; python3 code/00_fetch_data.py --force re-downloads them
bash run_all.sh --downstream         # reuse the forecast archive and the stress test; redo bands, joint flag, figures, tables
```

## Definitions

- **Heat index.** The NWS apparent temperature (weather.gov/ama/heatindex; equation after Rothfusz 1990): the regression
  on air temperature (F) and relative humidity (%) with the low-humidity (RH < 13 %, 80-112 F) and high-humidity
  (RH > 85 %, 80-87 F) adjustments, and the simple formula where the averaged simple value is below 80 F. Relative
  humidity is the station's own when reported, otherwise from the dew point (Magnus). The index is a shade value.
- **Local day.** UTC - 7 h (PDT). The daily maximum is the maximum over the day's observations and is valid when at
  least six observations fall between 10:00 and 20:00 local; 19 of 1,722 station-days (El Monte 13, Long Beach 3,
  Brackett 2, Whiteman 1) failed and were interpolated between neighbouring days and flagged. The maximum over
  17:00-22:00 local is kept for the reading of evening events.
- **Bands.** NWS heat-index categories: Caution 80-90 F, Extreme Caution 90-103 F (VERIFY), Danger 103-124 F (ACT),
  Extreme Danger >= 125 F. Illustrative; the owner's thresholds (a HeatRisk level, the forecast office's advisory
  criteria, a WBGT policy) replace them.
- **NWS products as a band.** A Heat Advisory or an Extreme Heat Watch in effect = VERIFY, an Extreme Heat Warning = ACT,
  at a station on every local day that the product's [issue, expire] period overlaps and whose zone list names one of
  the station's forecast zones (coastal stations are matched to both the beach and the inland-coast zone); a watch
  superseded by a warning before it took effect is dropped. The product's lead on an episode is the number of days
  between its issue (local date) and the episode's first day.
- **Joint flag.** At a site, the higher of the heat band (its station) and the smoke band (its AQI cell, from the smoke
  chain's decision forecast); the joint outcome is the higher of the two observed bands; a compound site-day has both
  observed bands at VERIFY or above. Exposed sites are outdoor or covered venues and fan zones (41 of 55).

## Results over the analysis windows, 11 June–30 July and 15–27 August 2026 (63 days; 14 stations, 882 station-days)

- The daily maximum heat index reached 90 F at some station on 41 of the 63 days (first 11 June, last 27 August), on
  252 station-days (28.6 %), and on every Olympic and Paralympic date; 11 station-days reached 103 F, at five inland
  stations (Burbank, Chino, El Monte, Ontario, Whiteman), with a maximum of 107.6 F at Chino on 26 August.
- **Forecast skill.** The decision forecast, selected out of sample on the targets before 11 June among the six
  combinations and persistence, is the equal-weight mean of the twenty-four models (warm-up MALE 0.054, ahead of the
  softmax mixture and the median at 0.056, persistence 0.057, the error-weighted mixture 0.057, the champion 0.062 and
  the top-three mean 0.064; 420 forecasts). Over the windows its mean absolute error at two days is 3.4 F against 3.3 F
  for persistence and 3.9 F for the champion (one day: 2.5 against 2.3; three days: 4.2 against 4.2); its WIS is 1.01 of
  persistence's; 80 % coverage 87 %, 50 % coverage 53 %. The champion at two days was a baseline in 36 % of station-days
  (the historical mean alone in 18 %), a learner in 26 %, an extrapolator in 20 % and a classical model in 18 %. The daily
  maximum heat index two days ahead is a weather forecast; no member of the scheme, classical or learned, does better
  than persistence, and the scheme is the baseline against which the Weather Service's gridded forecast would be scored.
- **Bands.** The mean's band gave 150 hits, 20 false alarms and 102 misses on the 252 station-days at or above VERIFY
  (the mean of twenty-four is smoother than the median of fourteen it replaces, which gave 171 / 35 / 81); the
  escalation rule (upper 80 % bound raises the band) 247 hits, 179 false alarms and 5 misses.
- **The Weather Service's products.** In effect on 333 station-days (121 under an Extreme Heat Warning); scored on the
  same line, 171 hits, 162 false alarms and 81 misses (108 hits and 39 misses in common with the forecast). Of the 59
  episodes (runs of station-days at or above VERIFY), the forecast flagged 11 on their first day; a product was in
  effect on the first day of 27, issued a median of 2 days before (range 1–9).
- **Sites and events.** Over 2,583 exposed site-days, heat reached VERIFY on 559, smoke on 12, either on 571 and both on
  none; the joint forecast flagged 358 (318 hits, 40 false alarms, 253 misses). Of 61 event days, 7 were at or above
  VERIFY for heat at the site's station (6 fan-zone days at the Fairplex and Downtown Burbank, one Dodgers home game,
  30 July), none for smoke, none at ACT; the joint forecast flagged 3 (3 hits, no false alarm, 4 misses) and 16 fell
  under a Weather Service product; the largest heat index at an event was 100.4 F at the Fairplex fan zone on 15 July.
  Only 2 of the 7 remained at or above 90 F over 17:00–22:00: the daily maximum overstates an evening event as the daily
  mean AQI understates it.
- **Olympic dates (14–30 July), 31 outdoor and covered venues, 527 venue-days:** 185 at or above 90 F (35 %), none at
  103 F, at 13 venues on 15 of 17 days (maximum 100 F); forecast flagged 137; 310 under a product.
  **Paralympic dates (15–27 August), 12 Paralympic venues, 156 venue-days:** 61 (39 %), one at ACT (103.7 F, Santa Anita
  Park, 26 August), at all 12 venues on 10 of 13 days; forecast flagged 24; 63 under a product. No venue-day reached
  the smoke level in either window.

## Outputs

```
figures/heat_map.pdf           main Fig. 4a: stations (days >= 90 F), sites filled by their station's count, smoke edge, over the AQI maximum
figures/heat_timeline.pdf      main Fig. 4b: ten station groups x days, heat category above / AQI category below, each half marked with the
                               two-day forecast's outcome (hit, false alarm, miss); NWS products, AQMD advisories, events; World Cup, Olympic and
                               Paralympic brackets; two segments; record strip at the right (station-days by outcome, forecast and NWS products)
figures/heat_skill.pdf, heat_examples.pdf, heat_games_window.pdf      SI figures
tex/numbers.tex                every number quoted in the paper, as \heat... macros
tex/tab_stations.tex, tab_skill.tex, tab_windows.tex, tab_products.tex, tab_events.tex, tab_joint.tex, tab_games.tex
data/processed/                hourly.csv, daily.csv, series_long.csv, stations.csv, sites.csv, forecasts_all.csv.gz, decision_h2.csv,
                               location_days.csv, product_days.csv, nws_heat_events.csv, episodes.csv, site_days.csv, event_days.csv,
                               games_window.csv, summary.json
```

## Severe scenarios (stress test, 3 November 2026)
`code/06_stress_test.py` injects two synthetic heat waves into every station's daily maximum heat-index series over the
Olympic dates (from 20 July 2026): S1, a two-day rise to the station's own 2026 maximum plus 5 F held seven days; S2,
plus 10 F held ten days (a record heat dome). The scheme is rerun as issued with the same configuration and decision
forecast (no retuning), and the decision forecast's bands are read against the scenario's bands: the lead of the first
VERIFY and ACT flag over the onset (positive: issued before the onset; 0: on the day; negative: after), hits and misses
inside the episode, ACT-level hits and misses, and the standing flags after the wave breaks. Outputs:
`data/processed/stress_scenarios.csv` (one row per station and scenario), `stress_forecasts.csv.gz` (the scenario
decision forecasts), `stress_summary.json`, `tex/tab_stress.tex`, `tex/numbers_stress.tex` (macros `\heatstress...`).
The scenarios are illustrative, not predictions; the exercise shows the mechanics of the lead a series-extrapolating
scheme can give (none before the onset for heat) and is reported in the SI Appendix, section 9.

## Limitations

Stations, not a grid (the downtown and Exposition Park venues read Hawthorne, across the coastal gradient; the USC
downtown station returned no data for the period); a shade index, not the sun of an open stand; the daily maximum, not
the exposure of an evening event; categories set for the general public, not for athletes or spectators; zones matched
by name; the event list of the smoke chain, which is partial. The twenty-four-model scheme is a baseline here, not the
model family for heat.

## Sources

- Iowa Environmental Mesonet, ASOS/AWOS/METAR download service, https://mesonet.agron.iastate.edu/request/download.phtml
  (endpoint `cgi-bin/request/asos.py`), accessed 22 October 2026.
- Iowa Environmental Mesonet, NWS watch/warning/advisory (VTEC) archive, https://mesonet.agron.iastate.edu/request/gis/watchwarn.phtml
  (endpoint `json/vtec_events.py`), accessed 22 October 2026.
- National Weather Service, *What is the heat index?*, https://www.weather.gov/ama/heatindex; *The heat index equation*,
  https://www.wpc.ncep.noaa.gov/html/heatindex_equation.shtml (Rothfusz, SR 90-23, 1990).
- National Weather Service, *National Weather Service revamps Heat Watch and Heat Warning products*, news release,
  10 March 2025, https://www.weather.gov/news/250310-heat-hazard.
