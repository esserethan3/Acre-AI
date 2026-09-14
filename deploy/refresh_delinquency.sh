#!/usr/bin/env bash
# The weekly tax-delinquency refresh, in the order the layer expects, with the
# same gates a hand run gets. Nothing here sends a message, submits a form or
# contacts an office: it fetches what the counties publish, reconciles it
# against their own control totals, refuses to publish what fails, stamps the
# parcels, rebuilds the index slices that changed and re-runs the launch gate.
#
#   bash deploy/refresh_delinquency.sh                # every confirmed county + both sale-list publishers
#   bash deploy/refresh_delinquency.sh Denton Collin  # named counties only (the sale lists still run)
#
# Cron (the host that holds cad_local/; the container is rebuilt from it):
#   15 4 * * 1  cd /srv/acre/Acre-AI && bash deploy/refresh_delinquency.sh >> /srv/acre/logs/delinquency-$(date +\%F).log 2>&1
#
# Exit status is the worst step's. A county whose fetch, reconciliation or QA
# fails keeps its last good artifact (cli.py update never overwrites on a
# failed run) and is named in the log; the ledger (cad_local/.delinquency.json)
# and `cli.py status` carry the same outcome for the portal's Data page.
set -uo pipefail
cd "$(dirname "$0")/.."
rc=0
step() { echo "== $(date -u +%FT%TZ) $*"; }

step "delinquent rolls"
if [ $# -ge 1 ]; then
  for c in "$@"; do python3 platform/delinquency/cli.py update --county "$c" || rc=1; done
else
  python3 platform/delinquency/cli.py update || rc=1
fi

step "tax-sale lists (Linebarger, MVBA)"
python3 platform/delinquency/cli.py sales || rc=1
python3 platform/delinquency/cli.py sales --provider mvba || rc=1

step "regression fixtures"
python3 platform/delinquency/regress.py || rc=1

step "stamp the parcels"
if [ $# -ge 1 ]; then
  for c in "$@"; do python3 platform/bulk/delinquency_bulk.py --county "$c" || rc=1; done
else
  python3 platform/bulk/delinquency_bulk.py --all || rc=1
fi

step "index slices that changed"
python3 platform/bulk/build_index.py --stale || rc=1

step "gate, coverage page, archive manifest, request manifest"
python3 platform/launch_check.py --quick || rc=1
python3 platform/delinquency/cli.py coverage || rc=1
python3 platform/delinquency/archive.py manifest || rc=1
python3 platform/delinquency/cli.py requests --manifest || rc=1
python3 platform/delinquency/cli.py status || true

step "done (exit $rc)"
exit $rc
