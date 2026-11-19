<h1 align="center">NORO26_Retrospective</h1>
<p align="center"><b>Norovirus GII in the sewersheds of Southern California, forecast two weeks ahead as issued and read as activity bands —<br>2025 through the World Cup, Olympic and Paralympic weeks of 2026, from the state's open wastewater surveillance data</b></p>
<p align="center">
<i>PHIA · Public Health Intelligence for Action · UCLA Fielding School of Public Health, with the Georgetown / MedStar Health Security Operations Center</i><br>
<sub>Python 3 · pandas · scikit-learn · statsmodels · LightGBM · matplotlib · regenerable with <code>bash run_all.sh</code> (under an hour on two cores, most of it the engine's runs)</sub>
</p>

> **Part of one repository.** This pipeline sits in `pipelines/` of the PHIA repository, beside the other three.
> `bash run_all.sh` at the top of the repository runs the four in order; the pinned environment is `requirements.txt`
> there, and `README.md` there says how the pieces fit.

> **One sentence.** For each of the six Southern California treatment plants that report norovirus GII to the California
> Department of Public Health's wastewater surveillance program (Hyperion and the A. K. Warren facility in Los Angeles
> County, Point Loma, Ontario, Riverside and Indio), this repository builds a weekly series from every sample of
> January 2023 to October 2026, forecasts it one to three weeks ahead with the PHIA twenty-four-model scheme (version 3) at every week,
> selects the forecast the decision layer reads out of sample on the targets of 2024, scores the two-week-ahead forecast
> as issued over 2025 and 2026, and reads it as ROUTINE / VERIFY / ACT bands against the plant's own history, with the
> record kept week by week through the World Cup, Olympic and Paralympic weeks of 2026 and the Super Bowl of February
> 2027 in view.

> **Data status: REAL (version 2, the CDPH edition).** The samples are the state's open dataset (Cal-SuWers network,
> NWSS format; the norovirus GII rows are the WastewaterSCAN laboratory's measurements on the plants' solids), pulled
> from the portal's datastore on 27 October 2026; nothing is synthetic. Version 1 of this repository (October 2026) ran
> on a synthetic stand-in while the export was awaited and is superseded; its outputs are not kept here. The CSV
> that Cyrus Sinai extracted from the same portal
> for the two Los Angeles County plants (27 October 2026) is kept under `data/external/` and matches this pull row for
> row over its span (`code/06_crosscheck_extraction.py`); the pull adds four plants and runs through 21 October 2026.

---

## What the pipeline does

```
data/raw/cdph_nov_gii_socal.csv      one row per sample: site, facility, county, population served, collection date, norovirus GII and
                                     PMMoV concentrations (copies per g dry solids), limit of detection, quality flags; 3,525 rows,
                                     12 Dec 2022 - 21 Oct 2026 (CDPH open data portal, CKAN datastore, 27 Oct 2026)
data/external/counties.json          county boundaries for the map, copied unchanged from AQI26_Retrospective v2
data/external/LA_County_Norovirus_GII_WastewaterSCAN_2025_2026.csv   C. Sinai's extraction, the two LA plants, 2025 - 16 Sep 2026 (checked, not used)
          |
  00_fetch_data.py     (optional) re-pull data/raw/ from the portal's datastore by SQL (pcr_target = 'nov gii', by site_id)
  01_build_series.py   samples -> weekly series per plant on a common calendar (Mondays, 23 Jan 2023 - 12 Oct 2026, 195 weeks):
                       weekly median of log concentration, back-transformed; LOD rule; gap fill (log-linear, flagged, never scored);
                       the PMMoV-normalised variant (noro / PMMoV x 1e6) built the same way
  02_run_forecasts.py  the shared engine, version 3 (level_engine.py): twenty-four models in four families (baselines; extrapolators;
                       ETS simple / Holt / damped, ARIMA by AICc and Theta by maximum likelihood; six pooled learners) x 3 horizons x
                       every issue week; champion, mixtures, median, mean, Comb; 50 % and 80 % conformal intervals; MALE and WIS; run on
                       both series; decision forecast selected out of sample on the targets of 2024 (the year before the analysis period)
  03_bands_outcomes.py bands as issued (VERIFY = 75th, ACT = 90th percentile of the plant's preceding 52 weeks), outcomes
                       (hit / false alarm / miss / quiet), three sensitivities (preceding 13 weeks; 2023-2024 percentiles held fixed;
                       escalation rule), episodes at the focus plant, the Games windows -> data/processed/summary.json, tex/numbers.tex
  04_figures.py        main Fig. 5 (Hyperion trend with forecast band, as-issued thresholds, outcome glyphs and window brackets;
                       six plants x weeks of observed band and outcome with a record strip) and three SI figures (map, skill, plants)
  05_tables.py         tex/tab_*.tex (skill, plants, the Los Angeles County plants week by week over the summer, sensitivity)
  06_crosscheck_extraction.py   the pull against C. Sinai's extraction of the two LA plants: same rows, same values, his
                       PMMoV ratio and five-sample trimmed average reproduced -> data/processed/crosscheck_extraction.json
```

Each script documents its inputs, outputs and rules at the top of the file and appends one line per output to
`data/PROVENANCE.md`. Every tunable assumption lives in `code/config.yaml` with a comment giving its source.

## Quick start

```bash
pip install -r requirements.txt
bash run_all.sh                      # the raw input is committed; python3 code/00_fetch_data.py --force re-pulls it
bash run_all.sh --downstream         # reuse the forecast archives and the stress test; redo bands, outcomes, figures, tables
```

## Definitions

- **Source.** California Department of Public Health, *CDPH wastewater surveillance data, California* (Cal-SuWers
  network, NWSS format), California Open Data Portal, CC BY, https://data.ca.gov/dataset/cdph-wastewater-surveillance-data-california;
  the CSV resource is held in a CKAN datastore on data.chhs.ca.gov (`datastore_search_sql`, resource
  `2742b824-3736-4292-90a9-7fad98e94c06`). `pcr_target = 'nov gii'` is norovirus GII; the laboratory is Verily (VLT),
  WastewaterSCAN's; concentrations are copies per gram of dry sludge; `hum_frac_mic_conc` is PMMoV in the same units.
  No sample in the pull is flagged by the program or lies at or below the limit of detection.
- **Plants.** The six Southern California sites with norovirus GII reported through October 2026 (`config.yaml`,
  with site identifiers, county, population served and coordinates). The region's other series ended in 2023-2024 and
  are not used: the three Laguna Niguel sites (Orange County's only ones), Lancaster, Redlands, Oxnard, Camarillo, South
  San Diego, and a 23-sample sub-sewershed series at LAX (March-May 2023), the dataset's one precedent for sampling
  below a plant.
- **Week.** The ISO week, labelled by its Monday. The weekly value is the median of the week's samples on the log scale,
  back-transformed (three samples a week at a typical plant); a value at or below the limit of detection would be
  replaced by half the plant's smallest positive value (none in this pull); a week without a sample is filled by
  log-linear interpolation and flagged (5 weeks, all at Ontario in 2023) and is never scored as an outcome. The common
  calendar starts on 23 January 2023, the first Monday on which every plant has a sample, and ends on 12 October 2026,
  the last complete week in the pull; 3,429 samples enter the analysis.
- **Variant.** The PMMoV-normalised series (noro / PMMoV x 1e6), the measure the WastewaterSCAN dashboard plots, is
  carried through the engine as a sensitivity. The dashboard's centred five-sample trimmed average is not used.
- **Decision forecast.** Among the champion, the three mixtures, the median and the mean of the twenty-four and
  persistence, the one with the lowest mean absolute log error at two weeks over the targets of 2024, chosen before any
  2025-2026 target is seen: the softmax-weighted mixture (0.397, against 0.398 error-weighted mixture, 0.399 mean,
  0.400 median, 0.418 persistence, 0.421 top-3 mean, 0.427 champion; 318 forecasts).
- **Bands.** As issued at week t: VERIFY above the 75th and ACT above the 90th percentile of the plant's weekly medians
  over the preceding 52 weeks (issue week excluded; at least 20 weeks of history). A rule set on the preceding year reads
  the summer against the winter: the thresholds are nearly flat through the summer and a July flag asks for a
  winter-sized rise. Sensitivities: the same percentiles over the preceding 13 weeks (the summer against its own
  baseline); the plant's 2023-2024 percentiles held fixed; the escalation rule (the upper 80 % bound raises the band one
  step). Illustrative; the owners' thresholds replace them.
- **Outcome.** The forecast's band (point forecast two weeks ahead against the thresholds as issued) against the band of
  the realised weekly median: hit (both VERIFY or above), false alarm, miss, quiet.
- **Windows.** World Cup weeks 8 June - 13 July 2026; Olympic weeks 13-27 July (the LA28 dates on the 2026 calendar);
  Paralympic weeks 10-24 August; the union is 66 plant-weeks (the week of 13 July is in two windows).

## Results over the analysis period, 6 January 2025 - 12 October 2026 (93 weeks; 6 plants, 558 plant-weeks)

- **Forecast skill.** Over 558 forecasts per model, the mixture's mean absolute log error at two weeks is 0.41 against
  0.46 for persistence (a gain of 11 %), 0.42 for the champion and 0.39 for the hindsight oracle; one week 0.38 against
  0.43; three weeks 0.43 against 0.49; it beats persistence on 60 % of forecasts; its WIS is 0.88 of persistence's;
  80 % coverage 78 % (78 % adaptive), 50 % coverage 48 %. The six learners are the champion in 68 % of the plant-weeks
  (gradient boosting alone in 19 %), the classical models in 10 %, the extrapolators in 18 % and the baselines in 4 %; the
  best single model is gradient boosting (0.39), the best classical model ETS simple (0.42), with ARIMA and Theta beside
  it; Comb (the mean of the three ETS models) 0.42; the trend models lose to persistence, the weekly series turning within
  their windows; the seasonal naive (the same week a year earlier) scores 0.81, far behind persistence. PMMoV-normalised
  variant: 0.36 against 0.40.
- **Bands.** 117 plant-weeks at or above VERIFY as issued (64 at ACT); the forecast flagged 124 (57 at ACT): 95 hits,
  29 false alarms, 22 misses, 412 quiet. Los Angeles County plants (186 plant-weeks): 37 at or above VERIFY, 28 hits,
  10 false alarms, 9 misses. Hyperion (93 weeks): 15 at or above VERIFY (7 at ACT), 17 flagged, 10 hits, 7 false alarms,
  5 misses.
- **Episodes at Hyperion.** Six runs at or above VERIFY: 6 Jan - 10 Feb 2025 (six weeks, peak 65 M copies/g in its first
  week, flagged on that week); 29 Dec 2025, 19 Jan 2026 and 4 May 2026 (single weeks, missed); 9-16 Feb 2026 (two weeks,
  missed); 2-23 Mar 2026 (four weeks, flagged on its first week). Two weeks of lead on a sustained rise, none on a
  single-week exceedance.
- **Sensitivities (all plants; LA; Hyperion).** Preceding 13 weeks: 150 / 52 / 24 weeks at or above VERIFY, 103 / 34 / 13
  hits, 46 / 13 / 10 false alarms, 47 / 18 / 11 misses. 2023-2024 percentiles held fixed: 86 / 24 / 12; 62 / 15 / 6;
  23 / 8 / 4; 24 / 9 / 6. Escalation rule: 115 / 36 / 15 hits, 97 / 30 / 20 false alarms, 2 / 1 / 0 misses.
- **The weeks of the Games.** Of the 66 plant-weeks of the World Cup, Olympic and Paralympic weeks, none reached VERIFY
  as issued and none was flagged (highest weekly medians 13.0, 11.2 and 8.7 M copies/g, each below its plant's
  threshold; Hyperion's VERIFY threshold stood at 11.3-11.4 M through the summer while its medians ran 1.4-6.9 M).
  Against the preceding 13 weeks: one Olympic-week plant-week above VERIFY (Point Loma, week of 20 July, 9.7 M against
  9.0 M; forecast 3.6 M, a miss) and no flag. The summer tests the chain's quiet side; the Super Bowl of February 2027
  is where its winter side would first be read in shadow.

## Outputs

```
figures/noro_trend_hyperion.pdf   main Fig. 5a: Hyperion weekly median (log axis), two-week-ahead forecast and 80 % band, VERIFY and ACT
                                  thresholds as issued, outcome glyphs along the top edge, World Cup / Olympic / Paralympic brackets
figures/noro_bands.pdf            main Fig. 5b: six plants x weeks, observed band with the forecast's outcome; record strip (weeks by outcome)
figures/noro_map.pdf, noro_skill.pdf, noro_plants.pdf      SI figures
tex/numbers.tex                   every number quoted in the paper, as \noro... macros
tex/tab_skill.tex (MALE, relative WIS, coverage by model and horizon), tab_plants.tex, tab_windows.tex, tab_sensitivity.tex
data/processed/                   samples.csv, weekly.csv, series_long.csv, series_long_pmmov.csv, plants.csv, series_meta.json,
                                  forecasts_all.csv.gz, forecasts_all_pmmov.csv.gz, skill.csv, skill_pmmov.csv, skill_selection.csv,
                                  champion_counts.csv, issued_all_h.csv.gz, decision_h2.csv, decision_selection.json, plant_weeks.csv,
                                  windows.csv, episodes_focus.csv, summary.json
```

## Severe scenarios (stress test, 3 November 2026)
`code/07_stress_test.py` injects two synthetic surges into every plant's weekly series from the week of 13 July 2026
(the first Olympic week): S1, a six-week geometric rise from the plant's level to its own record weekly median, held
three weeks, a six-week fall (the winter peak arriving in July); S2, the same shape to twice the record. The scheme is
rerun as issued with the same configuration and decision forecast (no retuning); the bands are the chain's own rule
applied to the scenario series as issued (75th and 90th percentiles of the preceding 52 weeks, so the thresholds rise
as the surge enters the baseline); the decision forecast's bands are read against the scenario's bands (lead in weeks
of the first VERIFY and ACT flag over the crossing, hits and misses, ACT-level hits and misses, standing flags after
the surge). Outputs: `data/processed/stress_scenarios.csv`, `stress_forecasts.csv.gz`, `stress_summary.json`,
`tex/tab_stress.tex`, `tex/numbers_stress.tex` (macros `\norostress...`). Reported in the SI Appendix, section 9.

## Limitations

A community signal, not a venue's: the sewersheds are large (Hyperion and the Carson plant together serve most of the
county's population) and a venue outbreak of a few hundred cases may not move them; the county's other plants do not
report the target. Four winters, two of them scored, and one summer with the tournament. Thresholds relative to the
plant's own record, illustrative, with two baselines (the preceding year, the preceding quarter) that give different
records and that only an owner's cost-loss ratio can choose between. The next steps are the county's syndromic feed and
outbreak reports (the reconciliation rule and bands set against outcomes), sub-sewershed sampling at the venue clusters,
and genotype data.

## Sources

- California Department of Public Health, *CDPH wastewater surveillance data, California (Cal-SuWers network, NWSS
  format)*, California Open Data Portal, CC BY, dataset updated 26 October 2026,
  https://data.ca.gov/dataset/cdph-wastewater-surveillance-data-california; datastore
  https://data.chhs.ca.gov/api/3/action/datastore_search_sql, accessed 27 October 2026.
- Boehm AB, Wolfe MK, Bidwell AL, et al. Human pathogen nucleic acids in wastewater solids from 191 wastewater treatment
  plants in the United States. *Scientific Data* 11, 1141 (2024). https://doi.org/10.1038/s41597-024-03969-8 (the
  WastewaterSCAN methods).
- WastewaterSCAN dashboard, https://data.wastewaterscan.org/ (the plants' public series; not an input).
