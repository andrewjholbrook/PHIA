# Reproduction record

## Rebuild of 10 November 2026

**What was done.** The four pipelines were copied to an empty directory without any of their outputs: code, raw
inputs, and the three font files only (no `data/processed`, `data/interim`, `figures`, or generated `tex`). They were
rebuilt there with each pipeline's `run_all.sh` and compared, file by file, with the outputs held before and with the
four separate repositories as they stood on 3 November 2026. The outputs in this repository are those of that rebuild.
`tools/rebuild_check.sh` packages the same steps.

**Machine.** Linux x86_64, two cores, 7 GB; Python 3.13.18 with the versions in `requirements.txt`; pdfTeX 1.40.25
(TeX Live 2023). The smoke chain was built from the 123 daily grids. No network access was used.

**Time.** 1 h 33 min from first start to last end, with three chains running side by side. By chain, under that
contention: measles 51 min (engine 14, its re-run for the sensitivity table 9, stress test 26); smoke 72 min (engine
21, stress test 50); heat 35 min (engine 13, stress test 22); norovirus 42 min (engines 24, stress test 18). Run one
after another, as `run_all.sh` does, expect two to three hours.

### Result

Every file the rebuild produced was compared with its counterpart (`tools/compare_trees.py`).

| | identical bytes | identical content | equal to rounding | different | not produced by the rebuild |
|---|---|---|---|---|---|
| against the outputs held before the rebuild | 167 | 35 | 7 | 0 | 1 |
| after adopting the rebuild and rerunning every step downstream of the forecast archives | 209 | 0 | 0 | 0 | 0 |

- *Identical content*: a PDF or PNG with the same text, fonts, and pixels (the PDFs differ in their creation date), or a
  gzip file whose decompressed bytes agree.
- *Equal to rounding*: seven intermediate files of the measles chain (`forecast_scenarios.csv`, `forecast_skill.csv`,
  `importation_by_country.csv`, `importation_landscape.csv`, `stress_scenarios.csv`, and two JSON summaries) differ
  from the copies made on another machine in the fifteenth significant digit of a few sums (largest relative
  difference 1e-14). The forecast archive itself (`forecasts_all.csv.gz`, 125 MB uncompressed) is identical byte for
  byte, and no printed digit depends on the difference.
- *Not produced by the rebuild*: `AQI26_Retrospective/data/processed/champion_all_h.csv.gz`, a file of 15 October
  that no script writes (removed).
- The second row is the test of the `--downstream` mode and of determinism on one machine: rerunning every step
  downstream of the forecast archives reproduced all 209 output files byte for byte, figures included.

The counts cover the 209 files that the pipelines generate. The comparison of that day also covered the measles
chain's standalone documents, which have since left the repository: four source files in its `tex/` folder, identical
because they are copied and not generated, and two compiled PDFs, built by a separate option. With them the first row
read 171, 35, 7, 0, and 3, and the second 213.

### Against the four repositories as they stood on 3 November

| chain | identical bytes | identical content | equal to rounding | different | new | not rebuilt |
|---|---|---|---|---|---|---|
| measles (`WC26`) | 46 | 24 | 6 | 2 | 0 | 0 |
| smoke (`AQI26`) | 36 | 11 | 0 | 1 | 0 | 1 |
| heat (`HEAT26`) | 28 | 8 | 0 | 7 | 1 | 0 |
| norovirus (`NORO26`) | 24 | 11 | 0 | 2 | 2 | 0 |

The measles row leaves out the same six files of its standalone documents. The file not rebuilt in the smoke row is
the orphan above. Every file counted as different was changed on purpose (`CHANGELOG.md`):

- The four `tex/numbers.tex`. The 921 macro lines of the earlier files are reproduced exactly, except four in the
  heat chain (below); 127 lines are appended (the persistence records, the episode counts, the all-origins index by
  month, the Paralympic scenario).
- Heat, the correction of the joint flag (the smoke flags are now read from the smoke chain, not from a copy of
  22 October): `\heatSiteDaysJointFc` 414 to 410, `\heatJointFalse` 48 to 44, `\heatExposedJointFc` 361 to 358,
  `\heatExposedJointFalse` 43 to 40; with them `tex/tab_joint.tex`, `site_days.csv`, `event_days.csv`,
  `heat_timeline.pdf` and `.png` (three false-alarm ticks fewer on the smoke rows), and `summary.json`.
- `summary.json` (norovirus) and `summary_numbers.json` (measles), which gained the new records.

Every other macro file, every table, and every map source is identical byte for byte: the four `numbers_stress.tex`,
all `tab_*.tex` but `tab_joint.tex`, and the measles chain's `map_*.tex`. Every figure but `heat_timeline` has the
text, fonts, and pixels of the earlier one.

## Check of 10 November 2026 (evening), in this repository

When the pipelines moved into this repository, the measles chain's standalone documents and the option that compiled
them were removed, and a comment that the chain writes at the head of `tex/map_colors.tex` was reworded. Every step
downstream of the forecast archives was then rerun here (`bash run_all.sh --downstream`, 66 seconds) and the result
compared with the outputs of the rebuild above: 208 of 209 output files are identical byte for byte, figures
included, and the 209th is `map_colors.tex`, which differs in that comment line and nothing else. The five checks of
`tools/check.py` pass. The steps upstream of the forecast archives (data, forecasts, sensitivity re-run, stress tests)
were not touched by the move and were not rerun.

## Check of 22 November 2026: a step added to the heat chain

Step 07 of the heat chain (the sensitivity analysis in an estimated wet-bulb globe temperature) was added, and
`bash run_all.sh --only heat26 --downstream` was run here (20 seconds). Every file that steps 03 to 05 write came out
identical byte for byte, figures included: git reports none of them changed, and `data/PROVENANCE.md` records again
the hashes of 10 November. `derived/numbers_value.tex` is unchanged. The new step wrote six files; run twice more, it wrote the same six, byte for
byte. The five checks of `tools/check.py` pass (1,541 macros in 12 files, 113 of them new).

The heat chain was then rebuilt from its raw inputs in a clean copy: the code and raw inputs of the committed tree,
none of its outputs, and beside it the smoke-chain files that it reads (`bash run_all.sh --no-stress`, 5 minutes on
two cores). `tools/compare_trees.py` compared the 45 files that the rebuild wrote, the six new ones among them, with
those held here: 43 are identical byte for byte, figures included, and 2 have the same content (the two gzip archives
of the forecasts, which differ in the gzip header). The stress test and its five files were left out of that rebuild,
and the other three chains were not rebuilt.

## Check of 28 November 2026: the wastewater step of the measles chain

Step 03b of the measles chain now removes the CDC rows that repeat Verily rows (see `CHANGELOG.md`). The step and
every step that reads its outputs were run here, in the order of `run_all.sh` and with its settings: 03b, 08, 09, 10
in full, 11, 12, 13 and 14 (19 minutes on two cores, most of it in the three engine runs: one in the sensitivity
analysis and two in the stress test). Steps 00 to 07, the forecast archive among them, do not read the wastewater file and
were not rerun.

Git reports these files changed: the sample table and the three wastewater tables of step 03b; the two index time
series and the summary numbers of step 08, with `tex/numbers.tex` (7 new macros, 32 changed); four figures of step
09 as PDF and PNG, and `main_figure.png`; and the four outputs of the stress test (`stress_scenarios.csv`,
`stress_summary.json`, `tex/numbers_stress.tex`, `tex/tab_stress.tex`). `wastewater_repeated.csv` is new. Everything
else that these steps write came out identical byte for byte: the sensitivity table, the tables of the appendix
other than the stress table, the two maps, and the remaining figures. `data/PROVENANCE.md` has a new row for each
table that the rerun wrote, after the rows of 10 November. The five checks of `tools/check.py` pass (1,548 macros in 12 files).

The description of the wastewater file in `data/raw/MANIFEST.json` was edited by hand to match the one in
`code/00_fetch_public_data.py`; step 00 was not run, and the file's recorded hash is unchanged.

## Check of 28 November 2026 (evening): the local plants, the network counts, a figure key

Three changes (see `CHANGELOG.md`). In the measles chain, steps 03b, 06, 08, 09, 10 in full, 11, 12, 13 and 14 were
run here in the order of `run_all.sh` and with its settings (18 minutes on two cores). In the smoke chain, step
04 was run.

Measles chain. Step 06 wrote `network_summary.json`, which is new, and its four tables came out identical byte for
byte. Git reports these files changed: the two allocation tables of step 03b; the landscape, the country table, the
two index time series and the summary numbers of step 08, with `tex/numbers.tex` (4 new macros, 17 changed in the
last digit); the figures of steps 09, 12 and 13 that show the index or the allocation; the sensitivity table of step
10 (the printed `tex/tab_sensitivity.tex` is unchanged); `tex/tab_wastewater.tex` and three of the map files; and
the four outputs of the stress test.
`tex/numbers_sensitivity.tex` is new. The sample table `wastewater_samples.csv.gz` has the same content as before and
a different gzip header, and the committed file was kept. `data/PROVENANCE.md` has a new row for each table that the
rerun wrote.

Smoke chain. Of the five figures of step 04, only `aqi_examples.pdf` changed (its key). `data/PROVENANCE.md` has five
new lines, four of them with the hashes of 10 November.

The five checks of `tools/check.py` pass.

## Check of 2 December 2026: a row label in the heat chain

One change (see `CHANGELOG.md`). Step 05 of the heat chain was run here with the settings of `run_all.sh`. Of its
seven tables, only `tex/tab_games.tex` changed, in one row label; the six others came out identical byte for byte.
`data/PROVENANCE.md` has seven new lines, six of them with the hashes of 22 November. No other step was run: step 05
formats what the earlier steps wrote and computes nothing.

The five checks of `tools/check.py` pass.

## Check of 5 December 2026: the measles chain with and without the HSOC compilation

The HSOC measles wastewater compilation and the two tables with one row per sample left the repository (see
`CHANGELOG.md`). Steps 00, 03b, 08, 09, 11, 12, and 13 of the measles chain, which is every step that reads a
wastewater file and the rest of `run_all.sh --downstream`, were run with the changed code in two scratch copies:
one with the compilation in place, one without it and without the two tables.

- *With the compilation.* Every file is identical, byte for byte, to the one held before the change, `tex/numbers.tex`
  and the three `trends_decision*` figures included (their strip of Los Angeles County samples is now drawn from the
  counts by day). The exceptions are `data/PROVENANCE.md` (clock times), `data/raw/MANIFEST.json` (one licence line
  reworded and the mark `on_request`), and the sample table, which differs in its gzip header only. New files:
  `wastewater_la_daily.csv` and `wastewater_summary.json`.
- *Without it.* Step 00 reports the file as absent and goes on, step 03b keeps its six summaries, step 09 keeps
  `figures/wastewater_signal.*`, and every other file comes out identical to the run with the compilation
  (`data/PROVENANCE.md` aside).

- *A full rebuild without it.* The whole measles chain was then rebuilt from the raw inputs in a clean copy of this
  state, as `tools/rebuild_check.sh` prepares it: no outputs, no compilation, the six summaries and
  `figures/wastewater_signal.*` carried over. It took 22 minutes on two cores. Against the files held here: 74
  identical bytes, 2 identical content (a gzip header), 5 equal to rounding (`forecast_scenarios.csv`,
  `forecast_skill.csv`, `importation_by_country.csv`, `importation_landscape.csv`, and `summary_numbers.json`, to a
  relative 1e-9 or better, as in the rebuild of 10 November), none different, none missing on either side.

## What this does not show

The rebuild ran on one kind of machine, the same kind as the original runs. The seven files that agree only to
rounding show that sums can differ in the last digit across processors; the fonts and plotting defaults are now fixed
in the repository, but a different operating system, BLAS, or library version has not been tried. The raw inputs were
taken as given: the fetch scripts were not run, and the public sources may have changed since the files were
downloaded (each pipeline records the dates and hashes).
