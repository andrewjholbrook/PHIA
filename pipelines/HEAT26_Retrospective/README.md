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
data/external/wbgt_reference.csv      1,008 cases computed with the reference WBGT program, for the check of code/wbgt.py (step 07)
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
  06_stress_test.py    two synthetic heat waves replayed as issued (full runs only; see below)
  07_wbgt_sensitivity.py  sensitivity analysis: the same hourly observations as an estimated wet-bulb globe temperature, in full
                       shade and in the sun under a cloudless sky with an assumed wind (wbgt.py: the heat-balance model of Liljegren
                       et al. 2008), daily maxima, and their counts at 25, 28 and 30 C beside the heat-index bands
                       -> tex/numbers_wbgt.tex, tex/tab_wbgt.tex, figures/heat_wbgt.pdf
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
figures/heat_wbgt.pdf          SI figure: estimated daily maximum WBGT (shade; sun with its wind range) against the daily maximum heat index
tex/numbers.tex                every number quoted in the paper, as \heat... macros
tex/numbers_wbgt.tex, tab_wbgt.tex   the sensitivity analysis (macros \heatwbgt...)
tex/tab_stations.tex, tab_skill.tex, tab_windows.tex, tab_products.tex, tab_events.tex, tab_joint.tex, tab_games.tex
data/processed/                hourly.csv, daily.csv, series_long.csv, stations.csv, sites.csv, forecasts_all.csv.gz, decision_h2.csv,
                               location_days.csv, product_days.csv, nws_heat_events.csv, episodes.csv, site_days.csv, event_days.csv,
                               games_window.csv, summary.json; wbgt_daily.csv, wbgt_location_days.csv, wbgt_summary.json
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

## Sensitivity analysis: an estimated wet-bulb globe temperature (22 November 2026)

The bands of this chain are heat-index categories: air temperature and humidity, for a person in the shade. Guidance
for outdoor work and for sport is written in the wet-bulb globe temperature (WBGT), which adds radiant heat and air
movement (NIOSH 2016; the IOC consensus statement, Racinais et al. 2023, which asks that it be measured at the field of
play and not estimated). `code/07_wbgt_sensitivity.py` asks how far the two readings of the same summer differ.

**What the station files allow.** They hold temperature, dew point and relative humidity, and neither wind, nor cloud,
nor pressure, so a WBGT cannot be computed from them; it can be bracketed. Each hourly observation is read twice:

- *Full shade.* WBGT = 0.7 Tw + 0.3 Ta, the formula for no solar load (NIOSH 2016, section 9.3.2) with the
  psychrometric wet-bulb temperature for the wick and a globe at air temperature. It needs no assumption about sun or
  wind, and it is a floor: a wick in slower air and a globe that sees warm surfaces both read higher.
- *Sun.* The heat-balance model of Liljegren et al. (2008) for the natural wet-bulb and globe temperatures
  (`code/wbgt.py`), the method that Lemke and Kjellstrom (2012) recommend for outdoor estimates from weather data,
  with the irradiance of a cloudless sky at the station's position and the observation's time (Haurwitz model, as
  given by Reno et al. 2012, eq. 18) and a wind of 2 m/s at 2 m, with 1 and 4 m/s as its range. The cloudless sky is a
  ceiling for the solar load (the marine layer only lowers it); the wind is an assumption, and its range is reported.
  Pressure is the standard 1,013 mb; 50 mb less changes a daily maximum by at most 0.2 C.

Daily maxima are formed as for the heat index (the same accepted days; the others interpolated), rounded to 0.1 C,
and counted at three reference levels: 25 C and 28 C, the limits for unacclimatized and acclimatized workers at
moderate work, and 30 C, the limit for acclimatized workers at light work (OSHA, *Heat Hazard Recognition*, Table 2,
adapted from NIOSH 2016); above 28 C the American College of Sports Medicine advises that cancelling or rescheduling
continuous competitive events be considered (Armstrong et al. 2007). Among international sport federations there is no
common WBGT limit (Racinais et al. 2023).

**The check of the implementation.** `code/wbgt.py` is a NumPy rewrite of the WBGT program of J. C. Liljegren (Argonne
National Laboratory), version 1.1. `data/external/wbgt_reference.csv` holds 1,008 cases (six times and places, four
air temperatures, three humidities, four wind speeds and three irradiances, one of the six at two pressures) computed
with that program's C code as carried by the R package `wbgt` (github.com/mdljts/wbgt, commit cd672a8: the original in ANSI C and double
precision), compiled with gcc 13.3: each row passed to `calc_wbgt` with the day of the year, the time in UTC, and the
wind at 2 m. Step 07 recomputes the 1,008 cases before anything else and stops if any differs by more than 0.05 C. The
sun's position and the direct fraction agree to seven decimals; the globe, natural wet-bulb and psychrometric wet-bulb
temperatures within 0.02 C; the WBGT within 0.015 C. The differences are the program's own stopping tolerance (0.02 K),
which the rewrite tightens. A second comparison, outside the pipeline, ran the same compiled program on the 35,651
hourly observations of the summer at the three wind speeds (22 November 2026): the WBGT agreed within 0.014 C on every one.

**Results over the analysis windows (882 station-days).**

| daily maximum at or above | 25 C | 28 C | 30 C | median | maximum |
|---|---|---|---|---|---|
| full shade | 177 | 5 | 0 | 22.7 | 28.4 |
| sun, wind 4 m/s | 575 | 215 | 45 | 26.2 | 31.7 |
| sun, wind 2 m/s | 681 | 376 | 143 | 27.4 | 32.9 |
| sun, wind 1 m/s | 831 | 565 | 327 | 29.0 | 34.5 |

- The sun adds a median of 4.7 C to the shade value (3.1 to 5.1). Halving the wind adds 1.6 C; doubling it takes off 1.3 C.
- In the sun at 2 m/s the estimate reached 28 C on 376 station-days (43 %), against the 252 (29 %) at or above the
  90 F heat index: all 252, and 124 of the 630 station-days (20 %) that the heat index left ROUTINE. At 4 m/s that
  last count is 10 and at 1 m/s 313. In full shade the estimate reached 28 C on 5 station-days, all of them among the 252.
- Some station reached 28 C in the sun on 46 of the 63 days (heat index at 90 F: 41 days); in full shade on 3.
- Olympic dates: 305 of 527 venue-days at or above 28 C in the sun (185 at or above 90 F), none in full shade.
  Paralympic dates: 110 of 156 (61), none in full shade.
- The two indices order the station-days alike (rank correlation 0.97 between the daily maximum heat index and the
  estimate in the sun). The estimate in the sun peaks at 13:53 local (median), the heat index at 14:51.
- The largest estimate in the sun is 32.9 C (Chino, 27 August, heat index 104 F).

**Reading.** The heat-index bands understate heat stress in the sun, as the chain's limitations already said, and the
analysis puts a size on it: where the line falls depends more on exposure (sun or shade, and the wind) than on the
choice of index, and the span between the readings (5 to 565 station-days at 28 C) is too wide for an estimate to set
a band. That is the case for measuring WBGT at the venues. The estimate does not replace the heat-index bands in this
chain, and the forecasts were not rerun on it.

**What would replace the assumptions.** The Iowa Environmental Mesonet's ASOS service also returns wind speed (`sknt`),
sky cover (`skyc1` to `skyc4`) and the altimeter setting (`alti`); `code/00_fetch_data.py` asks for `tmpf`, `dwpf` and
`relh` only. With those fields the wind would be observed (the program has a routine, left out of `wbgt.py`, that brings a
10 m wind down to 2 m) and the irradiance could be reduced for cloud; solar radiation itself is not an ASOS observation and would come from
another network or a satellite product. The files of 22 October were not fetched again for this analysis.

`code/wbgt.py` keeps the notice of the program it derives from, as that program's license asks: *This product includes
software produced by UChicago Argonne, LLC under Contract No. DE-AC02-06CH11357 with the Department of Energy.*

## Limitations

Stations, not a grid (the downtown and Exposition Park venues read Hawthorne, across the coastal gradient; the USC
downtown station returned no data for the period); a shade index, not the sun of an open stand (the sensitivity analysis above brackets the difference; it does not measure it); the daily maximum, not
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

For the sensitivity analysis:

- Liljegren JC, Carhart RA, Lawday P, Tschopp S, Sharp R. Modeling the wet bulb globe temperature using standard
  meteorological measurements. *J Occup Environ Hyg* 2008;5(10):645-655. https://doi.org/10.1080/15459620802310770.
  The program: WBGT, version 1.1, J. C. Liljegren, Argonne National Laboratory (copyright 2008 UChicago Argonne, LLC),
  in the copy carried by the R package `wbgt`, https://github.com/mdljts/wbgt (commit cd672a8), read 22 November 2026.
- Lemke B, Kjellstrom T. Calculating workplace WBGT from meteorological data: a tool for climate change assessment.
  *Ind Health* 2012;50(4):267-278. https://doi.org/10.2486/indhealth.ms1352.
- Reno MJ, Hansen CW, Stein JS. *Global horizontal irradiance clear sky models: implementation and analysis.* Sandia
  National Laboratories, SAND2012-2389, 2012. https://doi.org/10.2172/1039404 (eq. 18, the Haurwitz model).
- NIOSH. *Criteria for a recommended standard: occupational exposure to heat and hot environments.* DHHS (NIOSH)
  Publication 2016-106, 2016 (section 9.3.2, the two WBGT formulas; chapter 8, the recommended limits).
- Occupational Safety and Health Administration, *Heat: Heat Hazard Recognition*, https://www.osha.gov/heat-exposure/hazards
  (Table 2), in a copy of 14 November 2026, read 22 November 2026.
- Armstrong LE, Casa DJ, Millard-Stafford M, Moran DS, Pyne SW, Roberts WO. American College of Sports Medicine
  position stand: exertional heat illness during training and competition. *Med Sci Sports Exerc* 2007;39(3):556-572.
  https://doi.org/10.1249/MSS.0b013e31802fa199.
- Racinais S, Hosokawa Y, Akama T, et al. IOC consensus statement on recommendations and regulations for sport events
  in the heat. *Br J Sports Med* 2023;57(1):8-25. https://doi.org/10.1136/bjsports-2022-105942.
- Iowa Environmental Mesonet, documentation of the ASOS service, https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?help
  (the fields `sknt`, `skyc1` to `skyc4`, `alti`), read 22 November 2026.
