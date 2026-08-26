#!/usr/bin/env bash
# refresh_leads — the whole deal-flow pipeline as one command.
#
#     bash platform/bulk/refresh_leads.sh            # all counties
#     bash platform/bulk/refresh_leads.sh Travis     # one county
#
# Runs screen -> vet -> export in order and stops on the first failure, so a
# broken screen never feeds a stale vet onto the map. Everything is local and
# derived (cad_local/ in, gitignored app/leads_* out); safe to run any time.
# The optional TCAD live refinement is NOT here on purpose — it hits someone
# else's server and is a deliberate, rate-limited, resumable act:
#     python3 platform/bulk/refine_cad.py --county Travis --top 200
set -euo pipefail
cd "$(dirname "$0")/../.."

if [ $# -ge 1 ]; then
  SCOPE=(--county "$1")
else
  SCOPE=(--all)
fi

python3 platform/bulk/value_screen.py "${SCOPE[@]}"
python3 platform/bulk/vet_leads.py "${SCOPE[@]}"
python3 platform/etl/export_leads.py "${SCOPE[@]}"

# the buyer-facing outputs read the exports, so they run county-agnostic
python3 platform/etl/digest_leads.py
python3 platform/etl/lead_delta.py
