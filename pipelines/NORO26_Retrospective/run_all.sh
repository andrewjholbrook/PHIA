#!/usr/bin/env bash
# Rebuild everything from the raw input: samples -> weekly series -> forecasts (two engine runs) -> bands, outcomes,
# sensitivities, episodes, windows -> figures -> tables. The raw input under data/raw/ is committed;
# code/00_fetch_data.py --force re-pulls it from the CDPH open-data datastore (and adds whatever the portal has added since).
#
#   bash run_all.sh               full run (under an hour on two cores: the primary series and the PMMoV-normalised
#                                 variant, twenty-four models each, and the stress test)
#   bash run_all.sh --downstream  reuse the series, the forecast archives and the stress test of the last full run and redo the
#                                 bands, outcomes, figures, tables and the cross-check (a minute)
#   bash run_all.sh --no-stress   skip the stress test (step 07)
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
  step "01 weekly series";                      python3 code/01_build_series.py
  step "02 forecasts (about twenty minutes)";   python3 code/02_run_forecasts.py      # the primary series and the PMMoV-normalised variant
fi
step "03 bands, outcomes, windows";             python3 code/03_bands_outcomes.py
step "04 figures";                              python3 code/04_figures.py
step "05 tables";                               python3 code/05_tables.py
step "06 cross-check of the extraction";        python3 code/06_crosscheck_extraction.py   # the pull against C. Sinai's extraction of the two LA plants (data/external/)
if [ "$DOWN" -eq 0 ] && [ "$STRESS" -eq 1 ]; then
  step "07 stress test (two engine runs)";  python3 code/07_stress_test.py       # severe norovirus scenarios replayed as issued (two engine runs)
fi
echo "done: tex/numbers.tex, tex/tab_*.tex, tex/numbers_stress.tex, figures/*.pdf"
