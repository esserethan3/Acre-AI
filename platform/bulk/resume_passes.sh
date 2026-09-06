#!/bin/bash
# resume_passes — after a container restart (or any interruption), finish the
# passes that were running, one at a time, and refresh the index.
#
#     bash platform/bulk/resume_passes.sh COUNTIES.txt     # a file of comma-separated county names
#     bash platform/bulk/resume_passes.sh --all            # every county on disk
#
# Runs, in order, on those counties: the tenure bracket (roll_diff --tenure
# --skip-done: only counties without a ledger entry), the highway pass (the
# chain skips counties already marked ok), the energy pass (re-run, so the
# planned-grid fields land everywhere), then build_index --stale with one
# worker. One process at a time, niced, because the box has been restarted
# twice by memory pressure when a 10 m terrain read, a roll conversion and a
# two-worker index build overlapped. Run the terrain batches (terrain10.sh)
# after this script, not beside it.
set -u
cd "$(dirname "$0")/../.."
if [ "${1:-}" = "--all" ]; then
  LIST=$(python3 - <<'PY'
import glob, os
print(",".join(sorted(os.path.basename(p)[:-5] for p in glob.glob("cad_local/*.json") if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".") and os.path.basename(p)[:-5] != "lead_history")))
PY
)
else
  LIST=$(cat "${1:?COUNTIES.txt or --all}")
fi
log(){ echo "[$(date -u +%H:%M)] $*"; }
log "resume: tenure (--skip-done), one process per county — a single process held 12 GB after ninety counties"
IFS=',' read -ra CS <<< "$LIST"
for c in "${CS[@]}"; do
  nice -n 10 python3 platform/bulk/roll_diff.py --tenure --counties "$c" --skip-done 2>&1 | grep -v "^  \|converted\|LEGAL_AREA"
done
log "resume: highway (counties not yet ok in the ledger)"
nice -n 10 python3 platform/bulk/intake_chain.py --passes highway --counties "$LIST" --workers 1
log "resume: energy (re-run for the planned-grid fields)"
nice -n 10 python3 platform/bulk/intake_chain.py --redo energy --counties "$LIST" --workers 1
log "resume: index --stale"
nice -n 10 python3 platform/bulk/build_index.py --stale --workers 1 | tail -3
log "RESUME DONE"
