#!/usr/bin/env bash
# ---------------------------------------------------------------------------------------------------------------
# rebuild_check.sh -- the test of "reproducible from this repository": copy the pipelines WITHOUT any of their
# outputs (code and raw inputs only) to a scratch directory, rebuild them there from the raw inputs, and compare
# every regenerated file with the one this repository holds.
#
#   bash tools/rebuild_check.sh [SCRATCH]        default SCRATCH: ../PHIA_rebuild_check (two to three hours on two cores, 1 GB)
#
# A file that some script needs but no script writes would make the rebuild fail; a file this repository holds that
# the rebuild does not produce is reported as "only in B". The comparison (tools/compare_trees.py) passes a file if
# its bytes are identical, if only its container differs (a PDF's date, a gzip header), or if its numbers agree to
# a relative 1e-9 (the last digits of a sum can depend on the processor). REPRODUCTION.md records the last run.
# ---------------------------------------------------------------------------------------------------------------
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${1:-$ROOT/../PHIA_rebuild_check}"
CHAINS="WC26_Retrospective AQI26_Retrospective HEAT26_Retrospective NORO26_Retrospective"
rm -rf "$WORK"; mkdir -p "$WORK/logs"
cp -a "$ROOT/pipelines" "$WORK/"
cd "$WORK/pipelines"
for d in $CHAINS; do
  rm -rf "$d/data/processed" "$d/figures" "$d/data/PROVENANCE.md" "$d/code/__pycache__"
  mkdir -p "$d/data/processed" "$d/figures"
  rm -f "$d"/tex/*
done
rm -rf WC26_Retrospective/data/interim; mkdir -p WC26_Retrospective/data/interim
# The measles chain without the HSOC wastewater compilation, which is not in the repository (available on request): the
# summaries that step 03b makes from it, and the one figure that needs single samples, cannot be rebuilt. They are carried
# over from this repository, and the comparison then finds them unchanged.
if [ ! -f WC26_Retrospective/data/raw/hsoc_measles_wastewater_2026.RDS ]; then
  for f in wastewater_state_monthly.csv wastewater_state_shares.csv wastewater_weekly.csv wastewater_la_daily.csv wastewater_repeated.csv wastewater_summary.json; do
    cp "$ROOT/pipelines/WC26_Retrospective/data/processed/$f" WC26_Retrospective/data/processed/
  done
  cp "$ROOT/pipelines/WC26_Retrospective/figures/wastewater_signal.pdf" "$ROOT/pipelines/WC26_Retrospective/figures/wastewater_signal.png" WC26_Retrospective/figures/
  echo "no HSOC compilation here: its six summaries and figures/wastewater_signal.* are carried over, not rebuilt"
fi
echo "clean copy in $WORK/pipelines: $(find . -type f | wc -l) files of code and raw inputs"
if [ "${PHIA_REBUILD_DRY:-0}" = 1 ]; then echo "dry run: stopping before the rebuild"; exit 0; fi
for d in $CHAINS; do
  echo "rebuilding $d  [$(date +%H:%M:%S)]"
  bash "$d/run_all.sh" > "$WORK/logs/$d.log" 2>&1 || { tail -n 25 "$WORK/logs/$d.log"; echo "FAILED: $d" >&2; exit 1; }
done
echo "comparing  [$(date +%H:%M:%S)]"
python3 "$ROOT/tools/compare_trees.py" "$WORK/pipelines" "$ROOT/pipelines" --quiet
