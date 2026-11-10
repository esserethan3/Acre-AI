#!/bin/sh
# driver_cases.sh — platform/refresh.sh, as it is in this checkout, run through eleven cases on a stand-in repository with
# stub builders and checks and a stand-in for gh (gh_standin.py); each runs on a fresh shallow single-branch clone, as
# actions/checkout leaves the workflow's. Cases 1-8 were round 3's, step 26; case 9 (the derived steps' order) and this
# file are round 5's, steps 42 and 43; case 10 (a builder that lacks an input and carries on) is round 8's, step 75, and
# runs the real input audit and inputs check, which the seed carries; case 11 (a store of the same name in another
# folder) is 2026-11-10's.
#
#     sh platform/qa/driver_cases.sh          # prints each case and its result; exits 1 if any case is not as expected
#
# Nothing touches this repository or GitHub: the stand-in lives in a temporary folder, removed at the end.
set -u
REPO=$(cd "$(dirname "$0")/../.." && pwd)
T=$(mktemp -d "${TMPDIR:-/tmp}/driver-cases.XXXXXX")
trap 'rm -rf "$T"' EXIT
W=main                      # the stand-in's base branch, as the workflow's WORKING_BRANCH and refresh.sh's default (round 10, step 86)
BOT=acre-refresh@users.noreply.github.com
FAILS=0
# A push to a local file:// remote prints "push negotiation failed" noise when push.negotiate is on; it is off here.
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=push.negotiate GIT_CONFIG_VALUE_0=false
mkdir -p "$T/bin" "$T/seed"
cp "$REPO/platform/qa/gh_standin.py" "$T/bin/gh" && chmod +x "$T/bin/gh"
q() { git -c user.name=stand-in -c user.email="${WHO:-seed@example.invalid}" "$@"; }

# The seed: the driver under test, and stubs that do what the real builders and checks do to the files it looks at.
cd "$T/seed" && git init -q && git checkout -q -b "$W"
mkdir -p platform/bulk platform/etl platform/docs platform/refresh_audit data/water
cp "$REPO/platform/refresh.sh" platform/refresh.sh
cp "$REPO/platform/bulk/refresh_inputs.py" platform/bulk/refresh_inputs.py
cp "$REPO/platform/refresh_audit/sitecustomize.py" platform/refresh_audit/sitecustomize.py
# SIM_NEED_INPUT=1: the builder looks for a git-ignored index, does not find it, and carries on, as the sdr job's did.
cat > platform/bulk/build_seismicity.py <<'PY'
import gzip, json, os
if os.environ.get("SIM_NEED_INPUT") == "1":
    os.path.exists("data/water/raw/needed_index.json")
with open("data/water/seismicity.json.gz", "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as fh:
    fh.write(json.dumps({"events": int(os.environ.get("SIM_QUAKE", "0"))}).encode())
PY
cat > platform/bulk/water_freshness.py <<'PY'
import json, os, time
own = os.environ.get("SIM_OWN_STATUS", "FRESH"); other = "STALE" if os.environ.get("SIM_OTHER_STALE") == "1" else "FRESH"
cov = json.load(open("data/water/county_coverage.json"))["built"] if os.path.exists("data/water/county_coverage.json") else None
rows = [{"store": "seismicity.json.gz", "status": own}, {"store": "drought.json", "status": other}]
if os.environ.get("SIM_TWIN") == "1":   # a store of the same file name in another folder, which the checkout lacks
    rows.append({"store": "oil/seismicity.json.gz", "status": "MISSING"})
json.dump({"meta": {"built": time.time(), "coverage_built": cov}, "stores": rows}, open("data/water/freshness.json", "w"))
open("platform/docs/water-freshness.md", "w").write(f"built {time.time()}\n")
PY
cat > platform/bulk/build_water_county_coverage.py <<'PY'
import json, time
json.dump({"built": time.time()}, open("data/water/county_coverage.json", "w")); open("platform/docs/water-county-coverage.md", "w").write(f"{time.time()}\n")
PY
cat > platform/etl/goldenparcels.py <<'PY'
import os, sys
print("120 rows as checked by hand, 1 with a store refreshed since (re-read them), 0 different with their stores unchanged")
print("  stale: reeves_orla/seismicity")
sys.exit(int(os.environ.get("SIM_GOLDEN_EXIT", "0")))
PY
python3 platform/bulk/build_seismicity.py && python3 platform/bulk/water_freshness.py && python3 platform/bulk/build_water_county_coverage.py
q add -A && q commit -qm "the driver under test"
git init -q --bare "$T/origin.git" && git remote add origin "$T/origin.git" && git push -q origin "$W"

run() {  # run NAME VAR=VALUE... : one scheduled earthquake refresh
  name=$1; shift
  rm -rf "$T/runner" "$T/tmp" && mkdir -p "$T/tmp"
  git clone -q --depth 1 --single-branch --branch "$W" "file://$T/origin.git" "$T/runner"
  (cd "$T/runner" && env PATH="$T/bin:$PATH" SIM_ROOT="$T" GITHUB_ACTIONS=true GITHUB_REPOSITORY=example/repo PYTHON=python3 \
       RUNNER_TEMP="$T/tmp" "$@" sh platform/refresh.sh earthquakes > "$T/$name.log" 2>&1)
  CODE=$?
  BY=$(git --git-dir="$T/origin.git" log -1 --format=%ae refs/heads/refresh/earthquakes 2>/dev/null || echo none)
  PRS=$(python3 -c "import json,os; p='$T/prs.json'; print(' '.join(f\"#{x['number']}:{x['state']}:{x['edits']}\" for x in json.load(open(p))) if os.path.exists(p) else '-')")
}

expect() {  # expect NAME CODE AUTHOR PRS [TEXT]: the exit code, the refresh branch's last author, the pull requests, a log line
  ok=1
  [ "$CODE" = "$2" ] || ok=0
  [ "$BY" = "$3" ] || ok=0
  [ "$PRS" = "$4" ] || ok=0
  [ -z "${5:-}" ] || grep -q -- "$5" "$T/$1.log" || ok=0
  if [ $ok = 1 ]; then echo "  [PASS] $1: exit $CODE, branch by $BY, pull requests $PRS"
  else echo "  [FAIL] $1: exit $CODE (want $2), branch by $BY (want $3), pull requests $PRS (want $4)${5:+, log wants '$5'}"; sed 's/^/      /' "$T/$1.log"; FAILS=$((FAILS + 1)); fi
}

echo "refresh.sh through eleven cases on a stand-in repository"
run s1-first SIM_QUAKE=1
expect s1-first 0 "$BOT" "#1:open:0"
# 9. The freshness page dates every store, the county coverage among them, so it is written after the coverage: the
# page's coverage date is the one this run built, not the one before.
ORDER=$(python3 -c "import json; f=json.load(open('$T/runner/data/water/freshness.json'))['meta']['coverage_built']; c=json.load(open('$T/runner/data/water/county_coverage.json'))['built']; print('same' if f == c else f'page {f} coverage {c}')")
if [ "$ORDER" = same ]; then echo "  [PASS] s9-derived-order: the freshness page dates the county coverage this run built"
else echo "  [FAIL] s9-derived-order: the freshness page was written before the county coverage ($ORDER)"; FAILS=$((FAILS + 1)); fi
run s2-second SIM_QUAKE=2 SIM_OTHER_STALE=1
expect s2-second 0 "$BOT" "#1:open:1" "other stores past twice their recheck"
# Someone else re-reads a row on the refresh branch: the job must leave the branch alone until its pull request merges.
cd "$T/seed" && git fetch -q origin refresh/earthquakes && git checkout -q -B refresh/earthquakes FETCH_HEAD \
  && echo "re-read" > platform/docs/reread.md && q add -A && WHO=ethan@example.invalid q commit -qm "Re-read Orla's row" \
  && git push -q origin refresh/earthquakes && git checkout -q "$W"
run s3-someone-elses-commit SIM_QUAKE=3
expect s3-someone-elses-commit 0 "ethan@example.invalid" "#1:open:1" "commit(s) that are not this job's"
# The pull request merges; the next run starts the branch again from the working branch and opens a new pull request.
cd "$T/seed" && git fetch -q origin "$W" refresh/earthquakes && git reset -q --hard "origin/$W" \
  && q merge -q --no-ff -m "Merge refresh/earthquakes" origin/refresh/earthquakes && git push -q origin "$W"
python3 -c "import json; p='$T/prs.json'; d=json.load(open(p)); d[0]['state']='merged'; json.dump(d, open(p,'w'))"
run s4-after-merge SIM_QUAKE=4
expect s4-after-merge 0 "$BOT" "#1:merged:1 #2:open:0"
run s5-golden-fails SIM_QUAKE=5 SIM_GOLDEN_EXIT=1
expect s5-golden-fails 1 "$BOT" "#1:merged:1 #2:open:1" "failed: golden"
run s6-own-store-stale SIM_QUAKE=6 SIM_OWN_STATUS=STALE
expect s6-own-store-stale 1 "$BOT" "#1:merged:1 #2:open:2" "not refreshed: seismicity.json.gz (STALE)"
run s7-no-change SIM_QUAKE=2
expect s7-no-change 0 "$BOT" "#1:merged:1 #2:open:2" "no store changed"
run s8-github-api-down SIM_QUAKE=8 SIM_GH_FAIL=1
expect s8-github-api-down 1 "$BOT" "#1:merged:1 #2:open:2"
# 10. A builder that lacks an input and carries on: the inputs check fails the run before anything is pushed or proposed,
# and the store goes back to what the checkout held (round 8, step 75).
run s10-input-missing SIM_QUAKE=10 SIM_NEED_INPUT=1
expect s10-input-missing 1 "$BOT" "#1:merged:1 #2:open:2" "a required input was missing"
KEPT=$(cd "$T/runner" && git diff --quiet -- data/water/seismicity.json.gz && echo kept || echo changed)
REC=$(python3 -c "import json; r=json.load(open('$T/runner/data/water/inputs/earthquakes.json')); print(r['required_missing'][0]['input'])" 2>/dev/null)
if [ "$KEPT" = kept ] && [ "$REC" = "data/water/raw/needed_index.json" ]; then
  echo "  [PASS] s10-input-missing: the store is kept as the checkout held it, and the inputs record names the missing index"
else echo "  [FAIL] s10-input-missing: the store was $KEPT, the record named '$REC'"; FAILS=$((FAILS + 1)); fi
# 11. A store of the same file name in another folder, missing from the checkout, is not this source's: the job passes on
# its own store. Taken by name, the sdr job failed on the oil wells store's wells.meta.json (2026-11-10).
run s11-same-name-elsewhere SIM_QUAKE=11 SIM_TWIN=1
expect s11-same-name-elsewhere 0 "$BOT" "#1:merged:1 #2:open:3" "1 of this source's stores is tracked for freshness; each one refreshed"
if [ "$FAILS" -gt 0 ]; then echo "$FAILS case(s) not as expected"; exit 1; fi
echo "all eleven cases as expected"
