#!/bin/bash
# terrain10.sh — ten-metre terrain over a list of counties, one at a time.
#
#   platform/bulk/terrain10.sh counties.txt            # one county name per line
#   platform/bulk/terrain10.sh --priority 20 [--from 41]   # rows of priority_counties.py
#
# Runs slope_bulk --res 10 per county, gzips each county behind the run so
# twenty plain giants never sit on disk at once, refuses to start a county
# under 6 GB free, and counts the counties slope_bulk could not stamp (it exits
# non-zero for those — a refused connection, a box past the service's limit).
# Log lines are one per county; the summary line is the one docs/terrain-resolution.md reads.
set -u
cd "$(dirname "$0")/../.."
list=""
if [ "${1:-}" = "--priority" ]; then
  n="${2:?--priority N}"; from=1
  if [ "${3:-}" = "--from" ]; then from="${4:?--from ROW}"; fi
  list=$(mktemp)
  python3 platform/bulk/priority_counties.py --top $((from + n - 1)) 2>/dev/null \
    | grep -E '^\| *[0-9]+ \|' | awk -F'|' -v f="$from" 'NR>=f {gsub(/^ +| +$/,"",$3); print $3}' > "$list"
else
  list="${1:?a file of county names, or --priority N}"
fi
failed=0; total=0; t0=$(date +%s)
while IFS= read -r c; do
  [ -z "$c" ] && continue
  total=$((total + 1))
  free=$(df --output=avail -m cad_local | tail -1)
  if [ "$free" -lt 6000 ]; then echo "[$(date -u +%H:%M)] $c  skipped: ${free} MB free"; failed=$((failed + 1)); continue; fi
  echo "[$(date -u +%H:%M)] $c  start"
  python3 platform/bulk/slope_bulk.py --county "$c" --res 10 2>&1 | tail -3 | sed 's/^/   /'
  rc=${PIPESTATUS[0]}
  echo "[$(date -u +%H:%M)] $c  exit $rc"
  if [ "$rc" -ne 0 ]; then failed=$((failed + 1)); fi
  python3 - "$c" <<'PY'
import sys, os
sys.path.insert(0, "platform/bulk")
import intake_chain as ic
ic.compress_county(sys.argv[1], sys.stdout)
PY
done < "$list"
echo "TERRAIN10 DONE  $total county(ies), $failed not stamped, $(( ($(date +%s) - t0) / 60 )) min"
[ "$failed" -eq 0 ]
