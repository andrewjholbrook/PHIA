#!/usr/bin/env bash
# ---------------------------------------------------------------------------------------------------------------
# run_all.sh -- one entry point for the whole analysis: raw inputs -> four pipelines -> every number, table, and figure.
#
#   bash run_all.sh                rebuild everything from the raw inputs (two to three hours on two cores)
#   bash run_all.sh --downstream   reuse the forecast archives and stress tests of the last full run and redo
#                                  everything downstream of them (bands, outcomes, figures, tables): minutes
#   options:  --only wc26|aqi26|heat26|noro26   run one chain; heat26 needs aqi26 to have run
#             --no-stress                       skip the stress tests (more than half of the full run)
#
# Order: the measles chain; the smoke chain; the heat chain, which reads the smoke chain's files in place; the
# norovirus chain. Then tools/relative_value.py computes the cost-loss ranges from the four chains' records
# (derived/numbers_value.tex) and tools/check.py runs the consistency checks. Logs go to logs/.
# ---------------------------------------------------------------------------------------------------------------
set -euo pipefail
cd "$(dirname "$0")"
ONLY=""; FLAGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --downstream) FLAGS+=(--downstream) ;;
    --no-stress) FLAGS+=(--no-stress) ;;
    --only) shift; ONLY="${1:-}" ;;
    -h|--help) sed -n 2,14p "$0"; exit 0 ;;
    *) echo "unknown option $1 (see bash run_all.sh --help)" >&2; exit 2 ;;
  esac
  shift
done
case "$ONLY" in ""|wc26|aqi26|heat26|noro26) ;; *) echo "--only takes wc26, aqi26, heat26, or noro26" >&2; exit 2 ;; esac
mkdir -p logs
say() { printf '\n######## %s  [%s]\n' "$*" "$(date '+%Y-%m-%d %H:%M:%S')"; }
chain() {   # chain <key> <directory>
  if [ -n "$ONLY" ] && [ "$ONLY" != "$1" ]; then return 0; fi
  say "$2 (log: logs/$1.log)"
  bash "pipelines/$2/run_all.sh" ${FLAGS[@]+"${FLAGS[@]}"} > "logs/$1.log" 2>&1 || { tail -n 25 "logs/$1.log"; echo "FAILED: $2 (see logs/$1.log)" >&2; exit 1; }
  tail -n 1 "logs/$1.log"
}

chain wc26   WC26_Retrospective
chain aqi26  AQI26_Retrospective
chain heat26 HEAT26_Retrospective      # after aqi26: it reads the smoke chain's sites and location-days in place
chain noro26 NORO26_Retrospective

say "relative values (derived/numbers_value.tex)"
python3 tools/relative_value.py | tail -n 1
say "checks"
python3 tools/check.py
say "done"
