#!/usr/bin/env bash
# post_chain — everything that follows a statewide intake run, in order.
#
#     bash platform/bulk/post_chain.sh              # after intake_chain.py says CHAIN DONE
#     bash platform/bulk/post_chain.sh --no-tests   # skip the suites (they take a few minutes)
#
# 1. retry the passes the ledger marks FAILED (FEMA outages, mostly)
# 2. re-queue any soil pass whose cache predates the slope/drainage columns
#    (2b: re-stamp the passes named in REDO through the driver's --redo)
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

# EVERY LONG STEP KEEPS ITS FULL OUTPUT. The console only ever showed each
# step's last few lines, and a pipe to tail produces nothing until the step
# ends — so a pass that died halfway left no record of how far it got and no
# sign of life while it ran. A statewide traffic pass vanished that way for six
# hours. keep() tees the whole stream to a per-step file under cad_local
# (gitignored, beside the data it is about) and passes it on to the tail the
# console still wants.
RUNLOG=cad_local/.post_chain
mkdir -p "$RUNLOG"
keep() { tee "$RUNLOG/$1.log"; }
# Every pass streams its county now, so a worker costs under a gigabyte; four is a safe default on 16 GB.
WORKERS=${WORKERS:-4}
tests=1; [ "${1:-}" = "--no-tests" ] && tests=0

echo "== 1. run what the ledger lacks — retries and the passes added since the chain started"
date -u +%H:%M
python3 $BULK/intake_chain.py --status | head -20
python3 $BULK/intake_chain.py --workers "$WORKERS"
# One more round for the outages: FEMA and TWDB drop for minutes at a time,
# and a pass that failed on a 504 an hour ago usually passes now. Once — a
# service that is down for the day stays FAILED in the ledger, on purpose.
if python3 $BULK/intake_chain.py --status | grep -q "FAILED"; then
  echo "   failed passes remain — second round in 10 minutes"; sleep 600
  python3 $BULK/intake_chain.py --workers "$WORKERS"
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
python3 $BULK/intake_chain.py --workers "$WORKERS" --passes soil

echo "== 2b. passes whose code changed while the chain was running"
# The ledger cannot tell a county stamped before a pass was improved from
# one stamped after, so name the passes to re-stamp in REDO and every county
# runs them again through the driver's --redo (which forgets their ledger
# entries); with REDO empty nothing is re-queued. The pull caches are on
# disk, so a re-run is the index and the stamp, not the pull:
#     REDO=services,designations bash platform/bulk/post_chain.sh
if [ -n "${REDO:-}" ]; then
  python3 $BULK/intake_chain.py --workers "$WORKERS" --redo "$REDO"
else
  echo "   REDO is empty — nothing re-queued"
fi

echo "== 3. drop pull caches"
for pat in .sfha_ .firm_ .zones_ .highways_ .roadnet_ .streams_ .twdb_wells_ .tracts_ .infra_; do
  n=$(ls cad_local/${pat}*.json 2>/dev/null | wc -l); rm -f cad_local/${pat}*.json; echo "   removed $n ${pat}*.json"
done
n=$(ls cad_local/.nlcd_*.tif 2>/dev/null | wc -l); rm -f cad_local/.nlcd_*.tif; echo "   removed $n .nlcd_*.tif"
n=$(ls cad_local/.dem_*.tif 2>/dev/null | wc -l); rm -f cad_local/.dem_*.tif; echo "   removed $n .dem_*.tif"
df -h / | tail -1 | awk '{print "   disk free: " $4}'

# Steps 4 and 5 read every county file once each. Three at a time for the
# small and middling counties; the eight largest two at a time — they stream
# now (cadio.iter_records), so one costs a gigabyte or two, not eight.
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
  printf '%s\n' "$big"   | xargs -P 2 -I{} sh -c "python3 $1 --county \"{}\" > /dev/null 2>&1 || echo \"   FAILED $1 {}\""
}

echo "== 4. industrial sites, every county"; date -u +%H:%M
run_sharded $ETL/export_industrial_leads.py
ls platform/app/leads_industrial_*.geojson platform/app/leads_industrial_*.geojson.gz 2>/dev/null | wc -l | awk '{print "   industrial datasets: " $1}'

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
python3 $ETL/export_leads.py --all 2>&1 | keep export_leads | tail -2
python3 $ETL/digest_leads.py --top 25 2>&1 | keep digest_leads | tail -2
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
python3 $BULK/intake_chain.py --compress 2>&1 | keep compress | tail -3
df -h / | tail -1 | awk '{print "   disk free: " $4}'
python3 $BULK/intake_chain.py --status | head -20
echo "== 7b. the statewide index: every county stamped since its index entry (the portal's funnel reads it)"
python3 $BULK/build_index.py --stale --workers 2 2>&1 | keep build_index | tail -3
echo "== 8. three random parcels, read end to end"
python3 $BULK/spotcheck.py --n 3 --seed 7 2>&1 | keep spotcheck | tail -80
# Two checks that only real county data can make, so they belong at the end of
# a run rather than in the suites. The first catches a pass that grew a layer
# after a county was last stamped, which leaves the old marker on disk and the
# row reading a never-measured absence as a measured one. The second checks the
# memo against the parcel's REAL owner, legal description and situs, which the
# suite can only do against a fixture. Neither stops the run — a layer can be
# genuinely absent from a county — but both print what they found.
echo "== 8b. every absence marker against the layer it speaks for"
python3 $BULK/spotcheck.py --markers 2>&1 | keep markers | tail -20 || true
echo "== 8c. the memo against real owner, legal and situs values"
python3 $BULK/spotcheck.py --redaction --n 5 2>&1 | keep redaction | tail -20 || true
echo "== 8d. every sentence the product shows, scanned for defects"
python3 $BULK/spotcheck.py --prose --n 5 2>&1 | keep prose | tail -20 || true
# And the index that was just rebuilt at 7b, typed against the values it holds.
# It runs AFTER the rebuild on purpose: the question is what the parquet says,
# not what the rule intends. A column of numbers typed as text renders perfectly
# and makes every numeric screen over it return the wrong tracts.
echo "== 8e. every screening column, typed against its own values"
python3 $BULK/spotcheck.py --index 2>&1 | keep index_types | tail -20 || true
# Footer statistics only — 253 counties in two seconds, so it can run anywhere.
# It asks a different question from 8e: not "is this column typed as a number"
# but "is the number inside the range its own name promises". It found HIFLD's
# -999999 voltage sentinel stamped as a real kV, an ERCOT repower's net capacity
# change summed into a county's queued MW until the signed-agreement subtotal
# went below zero, and a traffic growth of 164,000% off a base of nine vehicles.
echo "== 8g. every numeric column against what its name promises"
python3 $BULK/spotcheck.py --ranges 2>&1 | keep ranges | tail -30 || true
# The map products are written once and served; nothing was reading them back.
# Three exporters were putting the roll's whole legal description into a
# property the popup renders as the lead's title.
echo "== 8f. the built map products against the roll they came from"
python3 $BULK/spotcheck.py --exports 2>&1 | keep exports | tail -20 || true
echo "done"
