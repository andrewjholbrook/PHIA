#!/usr/bin/env bash
# Rebuild everything from the raw inputs: hourly observations -> daily heat index -> forecasts -> bands, products,
# events, joint flag -> figures -> tables -> the same summer in an estimated wet-bulb globe temperature. The raw inputs
# under data/raw/ are committed; code/00_fetch_data.py re-downloads them from the Iowa Environmental Mesonet when needed.
#
#   bash run_all.sh               full run (about half an hour on two cores: the engine and the stress test)
#   bash run_all.sh --downstream  reuse the series, the forecast archive and the stress test of the last full run and redo the
#                                 bands, products, events, joint flag, figures, tables and the WBGT sensitivity analysis (a minute)
#   bash run_all.sh --no-stress   skip the stress test (step 06)
#
# This chain reads the smoke chain in place (sites, series, decision forecast and outcomes; code/config.yaml, `sites`) and keeps
# no copy: run ../AQI26_Retrospective first. Step 01 needs its sites, steps 03 and 04 its location-days.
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
  step "01 daily heat index series";            python3 code/01_build_series.py
  step "02 forecasts (about ten minutes)";      python3 code/02_run_forecasts.py      # twenty-four models; the classical fits run on two cores
fi
step "03 bands, products, events, joint flag";  python3 code/03_events_bands.py
step "04 figures";                              python3 code/04_figures.py
step "05 tables";                               python3 code/05_tables.py
if [ "$DOWN" -eq 0 ] && [ "$STRESS" -eq 1 ]; then
  step "06 stress test (two engine runs)";    python3 code/06_stress_test.py       # severe heat scenarios replayed as issued (two engine runs)
fi
step "07 WBGT sensitivity analysis";            python3 code/07_wbgt_sensitivity.py  # estimated wet-bulb globe temperature, shade to sun; seconds
echo "done: tex/numbers.tex, tex/tab_*.tex, tex/numbers_stress.tex, tex/numbers_wbgt.tex, figures/*.pdf"
