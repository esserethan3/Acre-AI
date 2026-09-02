#!/usr/bin/env bash
# post_chain — everything that follows a statewide intake run, in order.
#
#     bash platform/bulk/post_chain.sh              # after intake_chain.py says CHAIN DONE
#     bash platform/bulk/post_chain.sh --no-tests   # skip the suites (they take a few minutes)
#
# 1. retry the passes the ledger marks FAILED (FEMA outages, mostly)
# 2. re-queue any soil pass whose cache predates the slope/drainage columns
# 3. drop the per-county pull caches the passes no longer need
# 4. product #4: industrial sites for every county
# 5. value leads: re-screen (the water CCN now decides the water strategy),
#    re-vet (military/airport land, the intake rows), re-export, digest
# 6. the test suites
#
# Idempotent: every step either skips what is done or overwrites its own
# output. Nothing here touches git.
set -u
cd "$(dirname "$0")/../.."
BULK=platform/bulk; ETL=platform/etl
tests=1; [ "${1:-}" = "--no-tests" ] && tests=0

echo "== 1. run what the ledger lacks — retries and the passes added since the chain started"
date -u +%H:%M
python3 $BULK/intake_chain.py --status | head -19
python3 $BULK/intake_chain.py --workers 3
# One more round for the outages: FEMA and TWDB drop for minutes at a time,
# and a pass that failed on a 504 an hour ago usually passes now. Once — a
# service that is down for the day stays FAILED in the ledger, on purpose.
if python3 $BULK/intake_chain.py --status | grep -q "FAILED"; then
  echo "   failed passes remain — second round in 10 minutes"; sleep 600
  python3 $BULK/intake_chain.py --workers 3
fi
date -u +%H:%M

echo "== 2. soil caches without slope/drainage"
python3 - <<'EOF'
import json, os
L = "cad_local/.intake_done.json"
led = json.load(open(L)); stale = []
for c, d in led.items():
    if d.get("soil") == "ok":
        p = f"cad_local/.soils_{c}.json"
        try:
            r = json.load(open(p))["ratings"]; n = len(next(iter(r.values()))) if r else 0
        except Exception:
            n = 0
        if n != 6:
            stale.append(c); d.pop("soil", None)
            if os.path.exists(p): os.remove(p)
if stale:
    json.dump(led, open(L + ".tmp", "w"), indent=1, sort_keys=True); os.replace(L + ".tmp", L)
print(f"   re-queued soil on {len(stale)} counties: {', '.join(stale[:10])}{'...' if len(stale) > 10 else ''}")
EOF
python3 $BULK/intake_chain.py --workers 3 --passes soil

echo "== 3. drop pull caches"
for pat in .sfha_ .firm_ .highways_ .twdb_wells_ .tracts_ .infra_; do
  n=$(ls cad_local/${pat}*.json 2>/dev/null | wc -l); rm -f cad_local/${pat}*.json; echo "   removed $n ${pat}*.json"
done
df -h / | tail -1 | awk '{print "   disk free: " $4}'

echo "== 4. industrial sites, every county"
python3 $ETL/export_industrial_leads.py --all | tail -3

echo "== 5. value leads: screen, vet, export, digest"
python3 $BULK/value_screen.py --all | tail -3
python3 $BULK/vet_leads.py --all | tail -2
python3 $ETL/export_leads.py --all | tail -2
python3 $ETL/digest_leads.py --top 25 | tail -2
echo "== 5b. the ordinance research queue, re-ordered by the leads just found"
python3 $BULK/research_queue.py --md > platform/docs/ordinance-queue.md && wc -l platform/docs/ordinance-queue.md

if [ "$tests" = 1 ]; then
  echo "== 6. tests"
  python3 $ETL/test_etl.py | tail -1
  python3 $BULK/test_tx_map.py | tail -1
  python3 landbacktest.py | tail -1
  python3 $BULK/smoke_app.py | tail -1
fi
echo "== 7. compress every finished county in place (a retried pass rewrites plain JSON)"
python3 $BULK/intake_chain.py --compress | tail -3
df -h / | tail -1 | awk '{print "   disk free: " $4}'
python3 $BULK/intake_chain.py --status | head -19
echo "done"
