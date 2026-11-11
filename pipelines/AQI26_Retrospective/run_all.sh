#!/usr/bin/env bash
# Rebuild everything from the raw inputs: raster grids -> series -> forecasts -> bands, events, episodes -> figures -> tables.
#
#   bash run_all.sh               full run (about an hour on two cores: the engine, about twenty minutes, and the
#                                 stress test, two more engine runs)
#   bash run_all.sh --downstream  reuse the series, the forecast archive and the stress test of the last full run and redo the
#                                 bands, events, episodes, figures and tables (a minute)
#   bash run_all.sh --no-stress   skip the stress test (step 06)
#
# Step 01 reads the 123 daily AirNow grids under data/raw/rasters/ (US-YYMMDD-max_pm25.tif; 306 MB, committed with the
# rest). If the grids are absent the step is skipped, with a notice, and the series built from them at the last full run
# (data/processed/series_long.csv and its companions) is used.
set -euo pipefail
cd "$(dirname "$0")"
DOWN=0; STRESS=1
for a in "$@"; do
  case "$a" in
    --downstream) DOWN=1 ;;
    --no-stress) STRESS=0 ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done
export PYTHONHASHSEED=0
export OMP_NUM_THREADS=2
export MPLBACKEND=Agg
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1793491200}"   # fixed date stamped into the figure PDFs, so that reruns give identical files
step() { printf '\n== %s  [%s]\n' "$*" "$(date +%H:%M:%S)"; }

if [ "$DOWN" -eq 0 ]; then
  rm -f data/PROVENANCE.md
  if ls data/raw/rasters/*.tif > /dev/null 2>&1; then
    step "01 series from the raster grids";     python3 code/01_build_series.py
  elif [ -f data/processed/series_long.csv ]; then
    step "01 SKIPPED: no grids under data/raw/rasters/; using the series of the last full run (data/processed/series_long.csv)"
  else
    echo "no raster grids under data/raw/rasters/ and no data/processed/series_long.csv: put the 123 daily grids there (data/README.md)" >&2; exit 1
  fi
  step "02 forecasts (about twenty minutes)";   python3 code/02_run_forecasts.py      # twenty-four models; the classical fits run on two cores
fi
step "03 bands, events, episodes";              python3 code/03_events_bands.py
step "04 figures";                              python3 code/04_figures.py
step "05 tables";                               python3 code/05_tables.py
if [ "$DOWN" -eq 0 ] && [ "$STRESS" -eq 1 ]; then
  step "06 stress test (two engine runs)";        python3 code/06_stress_test.py       # severe smoke scenarios replayed as issued (two engine runs)
fi
echo "done: tex/numbers.tex, tex/tab_*.tex, tex/numbers_stress.tex, figures/*.pdf"
