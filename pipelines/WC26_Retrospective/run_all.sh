#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# run_all.sh -- rebuild everything from the raw inputs: data -> forecasts ->
# network -> scenarios -> importation index -> figures -> tables.
#
#   bash run_all.sh               full run (under an hour on two cores: the engine, its k_trail re-run in the
#                                 sensitivity step, and the stress test, about a third each)
#   bash run_all.sh --downstream  reuse the forecast archive, the sensitivity table and the stress test of the last
#                                 full run (data/processed, tex) and redo the index, figures, tables and maps (minutes)
#   bash run_all.sh --quick       skip only the k_trail sensitivity re-run of the engine
#   bash run_all.sh --no-stress   skip the stress test (step 14)
#
# Requirements: the Python packages pinned in ../../requirements.txt; pdflatex (the standalone class and TikZ) and
# pdftoppm for the two maps (steps 12 and 13).
# The inputs under data/raw/ are committed, with one exception: the HSOC measles wastewater compilation is not in the
# repository and is available on request (data/README.md). Without it step 03b keeps the summaries that it made from the
# file at the last full run, and step 09 does not redraw figures/wastewater_signal.*; everything else is rebuilt. Two of the
# committed inputs cannot be fetched by script. Step 00 verifies the hashes against data/raw/MANIFEST.json and
# re-downloads only what is missing.
# ---------------------------------------------------------------------------
set -euo pipefail
cd "$(dirname "$0")"
QUICK=0; DOWN=0; STRESS=1
for a in "$@"; do
  case "$a" in
    --quick) QUICK=1 ;;
    --downstream) DOWN=1 ;;
    --no-stress) STRESS=0 ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done

export PYTHONHASHSEED=0                      # deterministic hashing for scikit-learn / pandas
export OMP_NUM_THREADS=2
export MPLBACKEND=Agg
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-1793491200}"   # fixed date stamped into the figure PDFs, so that reruns give identical files

step() { printf '\n== %s  [%s]\n' "$*" "$(date +%H:%M:%S)"; }

if [ "$DOWN" -eq 0 ]; then
  rm -f data/PROVENANCE.md
  step "00 fetch public data / verify manifest";  python3 code/00_fetch_public_data.py
  step "01 airport reference table";              python3 code/01_build_airport_table.py
  step "02 T-100 segment flows";                  python3 code/02_build_flows.py
  step "03 WHO measles series";                   python3 code/03_build_measles_series.py
  step "03b wastewater signal (HSOC compilation, or its summaries of the last full run)"; python3 code/03b_wastewater_signal.py
  step "05 forecasting scheme (about 12 min)";     python3 code/05_run_forecasts.py
  step "06 World Cup network and attribution";    python3 code/06_network_wc26.py
  step "07 LA28 scenario";                        python3 code/07_scenario_la28.py
fi
step "08 importation index";                      python3 code/08_importation.py
step "09 figures";                                python3 code/09_figures.py
if [ "$DOWN" -eq 0 ]; then
  if [ "$QUICK" -eq 1 ]; then
    step "10 sensitivity (quick)";                python3 code/10_sensitivity.py --no-forecast
  else
    step "10 sensitivity (about 8 min)";          python3 code/10_sensitivity.py
  fi
fi
step "11 tables for the appendix";                python3 code/11_tables.py
step "12 Equal Earth world map (TikZ)";           python3 code/12_map_tikz.py
step "13 United States map (TikZ)";               python3 code/13_map_usa_tikz.py
if [ "$DOWN" -eq 0 ] && [ "$STRESS" -eq 1 ]; then
  step "14 severe scenarios (stress test)";       python3 code/14_stress_test.py   # one engine run on the modified series, a few minutes
fi
printf '\ndone.  Outputs: tex/numbers.tex, tex/tab_*.tex, tex/map_*.tex, figures/*.pdf, data/processed/*, data/PROVENANCE.md\n'
