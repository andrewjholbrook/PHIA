# Changes

## 5 December 2026: the HSOC wastewater compilation is no longer in the repository

A. Holbrook, 5 December: "Remove only HSOC data from repo." The paper describes the compilation as available on
request. The files that came from C. Sinai (the AirNow grids, the venue extraction, and the norovirus extraction)
stay.

**Removed**

- `pipelines/WC26_Retrospective/data/raw/hsoc_measles_wastewater_2026.RDS`, the compilation as received.
- `data/processed/wastewater_samples.csv.gz` and `data/processed/wastewater_la_county.csv` of the measles chain, the
  two tables with one row per sample that step 03b wrote from it (all 33,913 samples; the 291 of Los Angeles
  County). The three paths are in `.gitignore`.

**Changed**, so that the measles chain runs without the file and no step after 03b reads single samples

- *Step 03b writes two more summaries*: `wastewater_la_daily.csv` (Los Angeles County: samples and detections by
  day) and `wastewater_summary.json` (totals over all samples). It no longer writes `wastewater_la_county.csv`. When
  the compilation is absent it says so, checks that its six summaries are there, and writes nothing.
- *Step 08 writes the wastewater macros from the summaries* and no longer opens the sample table.
- *Step 09 draws the strip of Los Angeles County samples from the counts by day*, and does not redraw
  `figures/wastewater_signal.*` without the sample table, because panel (c) of that figure shows the single samples
  of the Southern California sewersheds. The files of the last full run are kept.
- *Step 00 treats the compilation as an input on request*: its absence is reported and is not an error, and
  `data/raw/MANIFEST.json` keeps the hash and size of the file as received, so that a copy can be checked.
- `tools/rebuild_check.sh` carries the six summaries and `figures/wastewater_signal.*` over when the compilation is
  absent, since they cannot be rebuilt without it.

No number, table, or figure changes: `tex/numbers.tex` and every figure are the same files, byte for byte. See
`REPRODUCTION.md`.

## 2 December 2026: a row label in the heat chain's table of the Games dates

A. Holbrook asked for the paper's terms to be checked. Its text now keeps "hazard" only in the phrase "environmental
hazards", and one row of a table that the paper prints said "both hazards".

**Changed**

- *The row "Venue-days with both hazards" of `tex/tab_games.tex` is now "Venue-days with both"*
  (`pipelines/HEAT26_Retrospective/code/05_tables.py`). It follows the rows for heat and for smoke, so "both" needs
  no noun. No number changes.

**Rerun**

Heat chain: step 05. See `REPRODUCTION.md`.

## 28 November 2026 (evening): the local plants left out of the state allocation, four counts as macros, a figure key

Three changes that came out of the rewriting of the paper's SI Appendix.

**Changed**

- *The state allocation of the US forecast no longer uses the host county's plants* (`03b_wastewater_signal.py`;
  `allocation_excludes_local_county: true` in the measles chain's `config.yaml`). The four Los Angeles County plants
  are the local signal with which the index is compared, and their 291 samples had also counted towards California's
  detection rate (40 to 87 of California's 734 to 2,079 samples in a 60-day window, and none to two of its 13 to 38
  detections). They are now left out of the allocation, so that the index and the local signal share no data. The
  local signal itself (`wastewater_la_county.csv`) and the weekly detection rates are unchanged. The effect is small.
  California's share of the US forecast moves by at most 0.010 (0.154 at the July issue, was 0.164). The US-origin
  index moves by at most 0.007 (April: 2.31, was 2.32), and the all-origins index by the same amount (April: 7.40, was
  7.41). February's US-origin value is 2.5014 (was 2.5025), still just above the illustrative ACT threshold of 2.5, and
  no month changes band. Seventeen macros of `tex/numbers.tex` change in their last digit. The stress test moves in one printed digit: in S2 the realised all-origins peak is 14.3 (was 14.4) and the forecast issued for the month of first ACT is 3.6 (was 3.7); no month of first VERIFY or first ACT changes.
- *Four counts that the paper quoted from the log are now macros.* Script 06 writes
  `data/processed/network_summary.json` (segments by source, the median passengers per carrier-route, airports with an
  effective distance, direct and attributed origins), and script 08 turns four of them into macros
  (`\netMedianPaxPerRoute`, `\netOrigins`, `\netNonstopOrigins`, `\netAttributedOrigins`). Script 11 writes
  `tex/numbers_sensitivity.tex`, with the effect of the connecting shares on the World Cup index in percent
  (`\sensConnHalfPct`, `\sensConnThreeHalvesPct`). The paper had typed 2,855, 3,704, 206 and 1,831, and +6% and -6%;
  the values are 2,886, 3,663, 208 and 1,857, and +4% and -4%. The README of the measles chain had the same 206 and
  1,831.
- *The key of a smoke figure* (`pipelines/AQI26_Retrospective/code/04_figures.py`, `figures/aqi_examples.pdf`). It
  read "two-day forecast (softmax-weighted mixture)" whatever forecast had been selected. It now names the decision
  forecast, the mean of the twenty-four models. The curve was already the decision forecast.

**Rerun**

Measles chain: steps 03b, 06, 08, 09, 10 (in full), 11, 12, 13 and 14. Smoke chain: step 04. See `REPRODUCTION.md`.

## 28 November 2026: WastewaterSCAN samples counted once in the measles wastewater file

R. Katz asked why the paper said that the measles wastewater compilation covered 830 plants. The HSOC file combines
148 WastewaterSCAN plants (the Verily rows) with the 682 site identifiers of CDC's national dataset, and 131 of CDC's
identifiers hold WastewaterSCAN samples that the file also has as Verily rows: 3,022 rows in copies per gram of
solids, from 1 January to 1 March 2026, each with a Verily row of the same state, date and concentration (to one part
in a million). Those samples were counted twice, and 100 of the 131 identifiers were counted as plants of their own.

**Changed**

- `pipelines/WC26_Retrospective/code/03b_wastewater_signal.py`: a new function, `drop_repeated_rows`, removes a CDC
  plant's per-gram rows when every one of them has a Verily row of the same state, date and concentration, and the
  step writes what was removed to `data/processed/wastewater_repeated.csv` (one line per CDC identifier). A CDC plant
  whose per-gram rows have no Verily twin would be kept and logged; this file has none.
- `pipelines/WC26_Retrospective/code/08_importation.py`: `\wwPlants` counts each site once (699: 582 CDC identifiers
  and 148 Verily plants, less the 31 that are the same plants under both sources), and there are seven new macros
  (`\wwPlantsCDC`, `\wwPlantsScan`, `\wwPlantsBoth`, `\wwRepeatedRows`, `\wwRepeatedPlants`,
  `\wwRepeatedFirstDate`, `\wwRepeatedLastDate`).
- *The order of the Los Angeles County detection dates* (`\wwLAdetectionDates`, same script): they were sorted as
  text and printed as "21 June, 22 June, 4 January, 8 April"; they are now in order of date.
- *Numbers.* 33,913 samples (were 36,935), 699 sites (830), 475 detections (516; still 1.4%). The repeated rows fall
  in January and February, so they change the state allocation of the US forecast at the issue months whose 60-day
  windows hold them, and with it the US-origin part of the index for February to April: 2.50, 2.11 and 2.32 as issued
  (were 2.71, 2.14 and 2.38). All origins: 5.26, 6.62 and 7.41 (were 5.47, 6.65 and 7.47), so the printed peak is 7.4
  (7.5); with the realised counts February is 6.7 (6.8). No month changes band, but February's US-origin value,
  2.5025, now sits just above the illustrative ACT threshold of 2.5. The stress test replays the same months, so its
  peaks move in the first decimal (the 2026 record: 6.7 realised and 7.4 forecast for all origins, were 6.8 and 7.5;
  2.5 forecast for US origins, was 2.7; S1 and S2 likewise), and none of its months of first VERIFY or ACT changes.
  Unchanged: the allocation at the World Cup issue, the scenario tables, the sensitivity table, the two maps, and the
  Los Angeles County signal (291 samples at four plants, four detections).
- *Documents.* The pipeline's `README.md` and `data/README.md` (which gave 885 plants, a number that no count of the
  file gives), and the description of the file in `code/00_fetch_public_data.py` and `data/raw/MANIFEST.json`.

**Rerun**

Step 03b and every step that reads its outputs (08, 09, 10 in full, 11, 12, 13 and 14); see `REPRODUCTION.md`.

## 22 November 2026: the heat chain's summer in an estimated wet-bulb globe temperature

A sensitivity analysis that K. C. Nadeau suggested in her comments on the paper: the heat chain's bands are heat-index
categories from airport observations, and guidance for outdoor work and for sport is written in the wet-bulb globe
temperature (WBGT). Nothing that existed changes: after `bash run_all.sh --only heat26 --downstream` every earlier
output of the heat chain is identical byte for byte, and `derived/numbers_value.tex` with them.

**Added**

- `pipelines/HEAT26_Retrospective/code/07_wbgt_sensitivity.py` (step 07 of the heat chain, in full and `--downstream`
  runs; seconds). The station files hold temperature and humidity but neither wind, nor cloud, nor pressure, so the
  step brackets the WBGT instead of computing it: in full shade (0.7 Tw + 0.3 Ta; no assumption about sun or wind) and
  in the sun under a cloudless sky with a wind of 2 m/s at 2 m (1 and 4 m/s as its range). It forms daily maxima as
  the heat index does and counts them at 25, 28 and 30 C beside the heat-index bands, for the station-days of the
  analysis windows and the Olympic and Paralympic venue-days. Outputs: `data/processed/wbgt_daily.csv`,
  `wbgt_location_days.csv`, `wbgt_summary.json`, `tex/numbers_wbgt.tex` (113 macros, `\heatwbgt...`),
  `tex/tab_wbgt.tex`, `figures/heat_wbgt.pdf`. The assumptions and the reference levels are in the chain's
  `config.yaml` (`wbgt`), with their sources; the method, the results and the reading are in its README.
- `pipelines/HEAT26_Retrospective/code/wbgt.py`: the heat-balance model of Liljegren et al. (2008) for arrays, a NumPy
  rewrite of the authors' WBGT program (version 1.1), with the sun's position and the Haurwitz clear-sky irradiance.
  It keeps that program's open-source notice (Argonne National Laboratory), which the licence section of `README.md`
  now mentions.
- `pipelines/HEAT26_Retrospective/data/external/wbgt_reference.csv`: 1,008 cases computed with the authors' C code.
  Step 07 recomputes them first and stops if any differs by more than 0.05 C; the largest difference in WBGT is
  0.015 C, inside the program's own stopping tolerance.

**Not done**

- The forecasts were not rerun on the estimate, and the chain's bands are unchanged.
- Wind and sky cover were not fetched. The Iowa Environmental Mesonet has both (`sknt`, `skyc1` to `skyc4`); the
  files of 22 October hold `tmpf`, `dwpf` and `relh`, and the analysis was made from those.

**Changed**

- *The paper's title* as the two README files quote it (`README.md`, `pipelines/WC26_Retrospective/README.md`): now
  "Public Health Intelligence for Action: Lessons from the 2026 World Cup and a roadmap for the 2028 Games".

## 10 November 2026: one repository

The four pipelines, kept until now as four separate archives, are joined here with one run script and one pinned
environment, and were rebuilt from the raw inputs on this date (`REPRODUCTION.md`). The repository holds the analysis
only: code, inputs, and what the code writes. The manuscript is kept elsewhere and reads the files written here.

**Corrected**

- *A stale copy in the heat chain.* `HEAT26_Retrospective/data/external/aqi_location_days.csv` was a copy of the smoke
  chain's flag table made on 22 October, before the smoke chain moved to version 3 of the forecasting scheme. The
  joint heat-and-smoke flag was therefore computed from an outdated smoke forecast, whose band differs from the
  current one on six cell-days, three of them at cells the sites use (false alarms that the current forecast does not
  raise). The heat chain now reads the smoke chain's files in place and holds no copy. Effect: joint flagged site-days
  414 to 410 and joint false alarms 48 to 44 (at exposed sites 361 to 358 and 43 to 40; in the World Cup window 68 to
  65 and 30 to 27); hits and misses unchanged; three false-alarm ticks fewer on the smoke rows of `heat_timeline.pdf`.
- *Figures that depended on the machine.* The level-chain figures asked for a font by family name, and which optical
  size of Latin Modern Sans answered depended on the order of the machine's font cache (9 pt on one machine, 8 pt on
  another, wide enough to clip a legend); the resolution of the colour bar and the hinting of the PNG copies followed
  the machine's matplotlib defaults. The fonts are now loaded from `pipelines/_shared/fonts`, the three settings are
  fixed in the scripts, and the figure PDFs carry a fixed date, so a rebuild gives identical files.
- *An orphan.* `AQI26_Retrospective/data/processed/champion_all_h.csv.gz` (15 October) was written by no script and is
  gone.

**Added**

- *The flag of the persistence forecast* in the three level chains (`*Pers*` macros; `persistence_days.csv`,
  `persistence_weeks.csv`), read by the same rules as the decision forecast, and who flagged the first day or week of
  each episode (`heatepisodesFresh...`, `heatepisodesAfterBreak...`, `noroallEpisodes...`; `episodes_all.csv`).
- `tools/relative_value.py`: the cost-loss ranges and crossings of every flag, against the fixed policies and against
  persistence, from the chains' records (`derived/numbers_value.tex`), with assertions on the statements that the paper
  makes about them in words.
- *The all-origins index by month and the Paralympic scenario* as macros of the measles chain (`idxAll...`,
  `laAll...`, `para...`, `upliftPctPara`; `la28.paralympic` in its `config.yaml`). The paper had derived these values
  outside the pipeline; 46 of 47 agree, and the 47th, the US-origin share of the index in May, is 18%, not 19% (the
  earlier value was the ratio of two rounded numbers).
- `run_all.sh` at the top (full run and `--downstream`), `requirements.txt` (pinned), `tools/check.py`,
  `tools/rebuild_check.sh`, `tools/compare_trees.py`, `tools/compare_figures.py`, and `REPRODUCTION.md`.
- `--downstream` and `--no-stress` in each pipeline's `run_all.sh`.
- `AQI26_Retrospective/data/README.md`: what the grids and the venue files are and where they came from.

**Removed**

- The copies of smoke-chain files in the heat chain's `data/external/`.
- The measles chain's standalone documents (`tex/main.tex`, `tex/appendix_methods.tex`, their preamble, bibliography,
  and PDFs) and the `--tex` option that compiled them: manuscript files, which this repository does not hold. The
  chain's generated files in `tex/` (numbers, tables, map sources) stay.
- Two pictures that came with the venue extraction of the smoke chain and that no script reads.
