# PHIA

Public Health Intelligence for Action: the analyses behind "Public Health Intelligence for Action: Lessons from the 2026
World Cup and a roadmap for the 2028 Games". The repository holds four retrospective pipelines, their raw inputs, and
everything they produce. One command rebuilds every number, table, and figure of the paper from the raw inputs. The
manuscript is not kept here.

```
PHIA/
├── run_all.sh            the one entry point (below)
├── requirements.txt      the pinned Python environment
├── CHANGELOG.md          what changed, newest first
├── REPRODUCTION.md       the record of the last rebuild from raw inputs: what matched, what did not, and why
├── pipelines/
│   ├── WC26_Retrospective/     measles importation (monthly): T-100 flows, WHO counts, HSOC wastewater
│   ├── AQI26_Retrospective/    smoke (daily): AirNow PM2.5 grids at the venues and fan zones
│   ├── HEAT26_Retrospective/   heat (daily): ASOS heat index, NWS products; reads the smoke chain in place
│   ├── NORO26_Retrospective/   norovirus (weekly): Cal-SuWers wastewater at six plants
│   └── _shared/fonts/          the three font files of the figures
├── derived/
│   └── numbers_value.tex       cost-loss ranges of each chain's flag (written by tools/relative_value.py)
└── tools/
    ├── relative_value.py    relative value of each flag, against fixed policies and against persistence
    ├── check.py             consistency checks (below)
    ├── rebuild_check.sh     the test: rebuild from code and raw inputs alone, compare with this repository
    ├── compare_trees.py     two copies of the pipelines compared output by output
    └── compare_figures.py   two sets of figures compared by text, fonts, and pixels
```

Each pipeline has the same shape: `code/` (numbered scripts, and `config.yaml` with every assumption and its source),
`data/raw/` and `data/external/` (inputs), `data/processed/` (outputs; `data/PROVENANCE.md` lists the script, time, and
hash of each), `figures/`, and `tex/` (every number as a LaTeX macro in `numbers.tex` and `numbers_stress.tex`, and the
tables as `tab_*.tex`; the heat chain also writes `numbers_wbgt.tex`, its sensitivity analysis in an estimated wet-bulb
globe temperature, and the measles chain `numbers_sensitivity.tex`, two macros from its sensitivity table). Each has its own README with the data, the method, and the results.

## Rebuilding

```bash
pip install -r requirements.txt
bash run_all.sh                 # everything from the raw inputs: two to three hours on two cores
bash run_all.sh --downstream    # reuse the forecast archives and stress tests; redo bands, outcomes, figures, tables: minutes
python3 tools/check.py          # the checks alone
```

`--only wc26|aqi26|heat26|noro26` runs one chain, and `--no-stress` skips the stress tests (more than half of the full
run). Each pipeline also runs on its own (`bash pipelines/<name>/run_all.sh`, same options); the heat chain needs the
smoke chain to have run. Outside Python, the measles chain needs `pdflatex` (the `standalone` class and TikZ) and
`pdftoppm` for its two maps.

The order is fixed: measles, smoke, heat, norovirus. The heat chain reads the smoke chain's sites, series, and
location-days where the smoke chain writes them. The other chains share nothing but the forecasting engine
(`level_engine.py`, the same file in the three level chains; `forecast_engine.py` for the monthly counts).

## What the analysis produces

1. Each pipeline writes macros to `tex/numbers.tex` and `tex/numbers_stress.tex`, tables to `tex/tab_*.tex`, and
   figures to `figures/`. The measles chain also writes the TikZ sources of its two maps (`tex/map_*.tex`).
2. `tools/relative_value.py` reads the four `numbers.tex` and writes `derived/numbers_value.tex`: for each flag, the
   range of cost-loss ratios at which acting on it beats both always acting and never acting, and where it stands
   against the flag of the persistence forecast. The script also asserts the statements that the paper makes in words
   about these records (which flag is the cheaper where, who flagged the first day of an episode), so a rerun that
   changes one of them stops with a message.

The paper reads these files and nothing else from the analysis: its sources hold macros, not numbers. Two rules keep
that true. No generated file (`tex/`, `figures/`, `data/processed/`, `derived/`) is edited by hand, and no chain keeps
a copy of another chain's output.

## The checks

`python3 tools/check.py` confirms that `derived/numbers_value.tex` is current and the worded claims hold, that the
engine is the same file in the three level chains, that the heat chain holds no copy of a smoke file, and that no
macro is defined twice across the generated files.

## Testing that it rebuilds

```bash
bash tools/rebuild_check.sh     # two to three hours: copies code and raw inputs only, rebuilds, compares every output
```

The script removes every output from a copy of the pipelines, runs the four chains there, and compares each
regenerated file with the one here. A file passes if its bytes are identical, if only its container differs (the
date in a PDF, a gzip header), or if its numbers agree to a relative 1e-9. `REPRODUCTION.md` is the record of the
last such test.

Rerunning a pipeline on the same machine changes its `data/PROVENANCE.md`, which records clock times, and nothing
else: the figures carry a fixed date and are drawn with the fonts in `pipelines/_shared/fonts`, so rebuilding them
gives identical files.

## Inputs

The raw inputs are in the repository, with one exception (next paragraph), and their sources, licences, and hashes
are in each pipeline's README and data notes (`data/README.md`; `data/raw/MANIFEST.json` for the measles chain). The
fetch scripts (`00_fetch*.py`) download the public inputs again when asked; a normal run reads the committed files
and touches no network.

**Not in the repository: the HSOC measles wastewater compilation**
(`pipelines/WC26_Retrospective/data/raw/hsoc_measles_wastewater_2026.RDS`). It is the compilation of the Georgetown /
MedStar Health Security Operations Center, and the paper describes it as available on request. No table with one row
per sample is here either. What is here are the summaries that step 03b of the measles chain made from the file at
the last full run: counts by state and issue month, by region and week, by day for Los Angeles County, by plant for
the repeated rows, and a few totals. Every later step reads only those. Without the file the measles chain says so,
keeps the summaries, and rebuilds everything else; the one thing it does not draw again is
`figures/wastewater_signal.*`, whose third panel shows single samples. With the file in place (its hash is in
`data/raw/MANIFEST.json`), the chain rebuilds the summaries and that figure too.

Two sets of files came from a collaborator and not from a public download. They are in the repository:

- the 123 daily AirNow grids as converted by C. Sinai (`pipelines/AQI26_Retrospective/data/raw/rasters/`, 306 MB) and
  his venue extraction (`pipelines/AQI26_Retrospective/data/raw/cyrus/`); without the grids the smoke chain says so
  and uses the series built from them at the last full run;
- his extraction of the norovirus series of the two Los Angeles County plants
  (`pipelines/NORO26_Retrospective/data/external/LA_County_Norovirus_GII_WastewaterSCAN_2025_2026.csv`), used only as
  a cross-check of the public pull.

## Licence

The MIT licence in `LICENSE` covers the code, with one exception: `pipelines/HEAT26_Retrospective/code/wbgt.py` is a
rewrite of the WBGT program of J. C. Liljegren (Argonne National Laboratory) and keeps that program's open-source
notice at its head. As that notice asks: this product includes software produced by UChicago Argonne, LLC under
Contract No. DE-AC02-06CH11357 with the Department of Energy. The data keep the terms of their sources (each
pipeline's README and data notes list them), and the three font files are under the GUST Font License
(`pipelines/_shared/fonts`).
