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
python3 $BULK/intake_chain.py --status | head -20
python3 $BULK/intake_chain.py --workers 3
# One more round for the outages: FEMA and TWDB drop for minutes at a time,
# and a pass that failed on a 504 an hour ago usually passes now. Once — a
# service that is down for the day stays FAILED in the ledger, on purpose.
if python3 $BULK/intake_chain.py --status | grep -q "FAILED"; then
  echo "   failed passes remain — second round in 10 minutes"; sleep 600
  python3 $BULK/intake_chain.py --workers 3
fi
date -u +%H:%M

echo "== 2. soil caches without the current rating fields (slope, drainage, farmland, dwellings)"
python3 - <<'EOF'
import json, os, sys
sys.path.insert(0, "platform/bulk")
from soil_bulk import RATING_FIELDS
L = "cad_local/.intake_done.json"
led = json.load(open(L)); stale = []
for c, d in led.items():
    if d.get("soil") == "ok":
        p = f"cad_local/.soils_{c}.json"
        try:
            r = json.load(open(p))["ratings"]; n = len(next(iter(r.values()))) if r else 0
        except Exception:
            n = 0
        if n != RATING_FIELDS:
            stale.append(c); d.pop("soil", None)
            if os.path.exists(p): os.remove(p)
if stale:
    json.dump(led, open(L + ".tmp", "w"), indent=1, sort_keys=True); os.replace(L + ".tmp", L)
print(f"   re-queued soil on {len(stale)} counties: {', '.join(stale[:10])}{'...' if len(stale) > 10 else ''}")
EOF
python3 $BULK/intake_chain.py --workers 3 --passes soil

echo "== 2b. passes whose code changed while the chain was running"
# Three passes were improved mid-run and the ledger cannot tell a county
# stamped before from one stamped after: designations (the electric utility
# and PAD-US protected land were added after most counties had run), geology
# (the lithology clause was cleaned up) and pipelines (the ring search
# under-reported the nearest gas line until the fix; the pull caches are on
# disk so the re-run is the index and the stamp, not the pull). Every county
# runs all three again; each answers in seconds to a minute.
python3 - <<'PY2'
import json, os
L = "cad_local/.intake_done.json"
led = json.load(open(L)); n = 0
for c, d in led.items():
    for p in ("designations", "geology", "pipelines"):
        if d.get(p) == "ok":
            d.pop(p); n += 1
json.dump(led, open(L + ".tmp", "w"), indent=1, sort_keys=True); os.replace(L + ".tmp", L)
print(f"   re-queued {n} pass entries (designations, geology, pipelines)")
PY2
python3 $BULK/intake_chain.py --workers 3 --passes designations,geology,pipelines,city,highway

echo "== 3. drop pull caches"
for pat in .sfha_ .firm_ .zones_ .highways_ .roadnet_ .streams_ .twdb_wells_ .tracts_ .infra_; do
  n=$(ls cad_local/${pat}*.json 2>/dev/null | wc -l); rm -f cad_local/${pat}*.json; echo "   removed $n ${pat}*.json"
done
n=$(ls cad_local/.nlcd_*.tif 2>/dev/null | wc -l); rm -f cad_local/.nlcd_*.tif; echo "   removed $n .nlcd_*.tif"
df -h / | tail -1 | awk '{print "   disk free: " $4}'

# Steps 4 and 5 read every county file once each. Three at a time for the
# small and middling counties; the eight largest one at a time, because
# three of those in memory together is more than the box has.
small=$(python3 - <<'PY'
import os, glob
fs = sorted(((os.path.getsize(p), os.path.basename(p)[:-5]) for p in glob.glob("cad_local/*.json")
             if "." not in os.path.basename(p)[:-5]), reverse=True)
print("\n".join(c for _, c in fs[8:]))
PY
)
big=$(python3 - <<'PY'
import os, glob
fs = sorted(((os.path.getsize(p), os.path.basename(p)[:-5]) for p in glob.glob("cad_local/*.json")
             if "." not in os.path.basename(p)[:-5]), reverse=True)
print("\n".join(c for _, c in fs[:8]))
PY
)
run_sharded() {   # run_sharded <script> — --county per county, 3-wide then the big ones alone
  printf '%s\n' "$small" | xargs -P 3 -I{} sh -c "python3 $1 --county \"{}\" > /dev/null 2>&1 || echo \"   FAILED $1 {}\""
  printf '%s\n' "$big"   | xargs -P 1 -I{} sh -c "python3 $1 --county \"{}\" > /dev/null 2>&1 || echo \"   FAILED $1 {}\""
}

echo "== 4. industrial sites, every county"; date -u +%H:%M
run_sharded $ETL/export_industrial_leads.py
ls platform/app/leads_industrial_*.geojson 2>/dev/null | wc -l | awk '{print "   industrial datasets: " $1}'

echo "== 4b. the lot-strategy maps the manifest already lists, re-scored with the site rows and the floodway gate"
python3 - <<'PY3' | while read -r c; do python3 $ETL/export_scored.py --county "$c" --from-cad > /dev/null 2>&1 || echo "   FAILED export_scored $c"; done
import json
seen = set()
for e in json.load(open("platform/app/datasets.json")):
    if e.get("strategy") == "develop_and_sell_lots" and e.get("county") and e["county"] not in seen:
        seen.add(e["county"]); print(e["county"])
PY3
ls platform/app/scored_*.geojson | wc -l | awk '{print "   scored datasets: " $1}'

echo "== 5. value leads: screen, vet, export, digest"; date -u +%H:%M
run_sharded $BULK/value_screen.py
run_sharded $BULK/vet_leads.py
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
python3 $BULK/intake_chain.py --status | head -20
echo "== 8. three random parcels, read end to end"
python3 $BULK/spotcheck.py --n 3 --seed 7 2>&1 | tail -80
echo "done"
