# Changes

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
