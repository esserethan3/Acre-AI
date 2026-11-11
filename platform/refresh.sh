#!/bin/sh
# refresh.sh SOURCE — one scheduled refresh of the oilfield-water stores (drafted in round 3, step 26; every oilfield
# input since round 4, step 31; committed in round 5, step 40), run by .github/workflows/oilfield-refresh.yml on GitHub's
# runners, or by hand from the repository root. The workflow file itself is on main, where GitHub runs schedules from; it
# checks out the working branch and runs this file from there.
#
#     sh platform/refresh.sh earthquakes|texnet|rrc|tceq|twdb|bracs|sra|rulebooks|sdr|epa|tceq-quality|swp
#     sh platform/refresh.sh conditions|pws|plan-reviews|levels|climate|npdes      (round 5, step 41)
#     sh platform/refresh.sh gwdb                                                   (round 8, step 75)
#
# It runs SOURCE's builders, regenerates what is derived from the stores (freshness, county coverage), then checks two
# things:
#   - SOURCE's own stores: one still MISSING or STALE after its builder ran did not refresh, and fails the run. Other
#     sources' stores past twice their recheck are listed, never fatal here: a by-hand store left overdue, or a daily
#     store outside the oilfield work, must not fail every scheduled refresh.
#   - the golden parcels, only when a store changed: a row whose store moved is listed to re-read by hand. A row that
#     differs with its stores unchanged, loses a fact it must always carry, or stops being silent fails the run.
# Every builder runs under an input audit (platform/refresh_audit/sitecustomize.py; round 8, step 75): each file it reads
# or looks for under the repository, each program it starts and each module it lacks goes into the source's inputs
# record, data/water/inputs/SOURCE.json (platform/bulk/refresh_inputs.py). A required input the run lacked fails it
# before anything is proposed, with SOURCE's stores put back as they were; an optional one is named with what the
# builder does without it, and says in its store. The record goes into the pull request with the stores it describes.
# If SOURCE's stores changed it commits them to the branch refresh/SOURCE and opens a pull request against the working
# branch, or rebuilds that branch and updates the one already open. A refresh branch carrying anyone else's commits is
# left alone until its pull request merges. The pull request is opened before a failed check fails the run, so what
# moved is there to see. Nothing merges by itself. Certificate checks stay on; a source that refuses GitHub's runners
# fails here, and is moved to the by-hand list rather than worked around.
set -eu
SOURCE="${1:?which source}"
# The branch its pull requests go into: main since PR #2 merged (round 9, step 79), as the workflow sets it; run by hand
# without WORKING_BRANCH it is main too (round 10, step 86).
BASE="${WORKING_BRANCH:-main}"
PY="${PYTHON:-python3}"
BOT="acre-refresh@users.noreply.github.com"
OUT="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/refresh-$SOURCE"
mkdir -p "$OUT"
# Per source, below: TOOLS, the programs GitHub's runner lacks, as program:package, installed there first (anywhere else
# a missing one fails the inputs check). The inputs a source may lack, each with what its builder does then, are
# declared in platform/bulk/refresh_inputs.py.
TOOLS=""

case "$SOURCE" in
  earthquakes) STORES="data/water/seismicity.json.gz"
               build() { $PY platform/bulk/build_seismicity.py; } ;;
  texnet)      STORES="data/water/texnet_injection.json.gz"
               build() { $PY platform/bulk/build_texnet_injection.py; } ;;
  rrc)         # The orphan list checks its positions against the wellbore store's bottom spots, so it is built after them.
               # Then RRC's positions for the wells the list (and FracFocus) leave unplaced, and the orphans again from the
               # same list with those positions (round 5, step 44).
               # RRC's commercial waste disposal sites, by type, since round 6, step 55.
               STORES="data/water/uic_wells.json.gz data/water/uic_tests.json data/water/rrc_wellbores.json.gz data/water/surface_casing.json.gz data/water/disposal_wells.json data/water/rrc_waste_sites.json data/water/orphan_wells.json.gz data/water/rrc_api_locations.json"
               build() { $PY platform/bulk/build_uic.py && $PY platform/bulk/build_uic_tests.py && \
                         $PY platform/bulk/build_rrc_wellbores.py && $PY platform/bulk/build_surface_casing.py && \
                         $PY platform/bulk/build_disposal.py && $PY platform/bulk/build_rrc_waste_sites.py && $PY platform/bulk/build_orphan_wells.py && \
                         $PY platform/bulk/build_rrc_api_locations.py && $PY platform/bulk/build_orphan_wells.py --no-download; } ;;
  tceq)        # Each candidate's notice packages are read with pdftotext, which GitHub's runner lacks: the first run there
               # read none and wrote an empty store (the check-in of 2026-11-01). On a runner it is installed first;
               # anywhere else the builder stops, saying so, when it is missing.
               STORES="data/water/produced_water_permits.json"
               TOOLS="pdftotext:poppler-utils"
               build() { $PY platform/bulk/build_produced_water_permits.py; } ;;
  twdb)        # water_use.json since round 5: TWDB's survey and projections, on a 45-day recheck and on no schedule before
               STORES="data/water/gw_pumpage.json data/water/water_use_sources.json data/water/water_use.json"
               build() { $PY platform/bulk/build_gw_pumpage.py --fetch && $PY platform/bulk/build_gw_pumpage.py --build && \
                         $PY platform/bulk/build_water_use_sources.py --fetch && $PY platform/bulk/build_water_use_sources.py --build && \
                         $PY platform/bulk/build_water_use.py; } ;;
  bracs)       # bgpz.json was listed here and never rebuilt: its builder fetched nothing, and the runner holds no raw files.
               # It fetches both of TWDB's releases since round 8, step 75, when the job's first inputs record named no writer.
               STORES="data/water/bracs.json data/water/bracs_geology.json data/water/bgpz.json"
               # The zip keeps TWDB's own name (dbBracs_Public_MMDDYYYY.zip): the builder reads the release date from it,
               # and the first run, which saved it as bracs.zip, wrote no release date (the check-in of 2026-11-01).
               build() { mkdir -p data/water/raw/bracs && \
                         u="$($PY -c 'import sys; sys.path.insert(0, "platform/bulk"); import build_bracs; print(build_bracs.SOURCE_URL)')" && \
                         curl -fsSL --retry 3 --retry-connrefused -o "data/water/raw/bracs/${u##*/}" "$u" && \
                         $PY platform/bulk/build_bracs.py --zip "data/water/raw/bracs/${u##*/}" && $PY platform/bulk/build_bracs_gis.py --fetch && \
                         $PY platform/bulk/build_bgpz.py --fetch; } ;;
  sra)         STORES="data/overlays/sra.geojson data/overlays/sra.meta.json data/water/source_checks.json"
               build() { $PY platform/bulk/build_sra.py && $PY platform/bulk/source_check.py rrc; } ;;
  rulebooks)   # With them, quarterly, TWDB's MAGs: a MAG document the 2026 joint-planning page adds is the next cycle's,
               # the cue to rebuild data/mag/ (round 6, step 55).
               STORES="data/water/source_checks.json"
               build() { $PY platform/bulk/source_check.py rulebooks && $PY platform/bulk/source_check.py mag; } ;;
  # Round 4, step 31: the oilfield rows' other inputs.
  sdr)         # The SDR technical tables place each report through the well-point store, which is gitignored, so it is
               # rebuilt first; then TWDB's nightly export, then the Rig Supply and Fracking Supply reports.
               # build_sdr_tech.py removes the occupied-cell index beside the shards as stale (sdr_tech/_cells.json,
               # which sdrwell.py builds on first use), and nothing in a refresh used it, so the first sdr pull request
               # deleted the committed index. It is rebuilt from the new shards here (the check-in of 2026-11-01).
               STORES="data/wells/wells.meta.json data/water/sdr_tech.json data/water/sdr_tech data/water/oilfield_supply_wells.json.gz"
               build() { $PY platform/bulk/build_wells.py && mkdir -p data/sdr/raw && \
                         curl -fsSL --retry 3 --retry-connrefused -o data/sdr/raw/SDRDownload.zip "$($PY -c 'import sys; sys.path.insert(0, "platform/bulk"); import build_sdr_tech; print(build_sdr_tech.URL)')" && \
                         $PY platform/bulk/build_sdr_tech.py && \
                         $PY -c 'import sys; sys.path.insert(0, "platform/etl"); import sdrwell; print(f"occupied-cell index: {len(sdrwell._cells()):,} cells")' && \
                         $PY platform/bulk/build_oilfield_supply_wells.py; } ;;
  epa)         STORES="data/water/npdes_sics.json"           # one member of ECHO's 358 MB zip, read by range requests
               build() { $PY platform/bulk/build_npdes_sics.py; } ;;
  tceq-quality) STORES="data/water/gw_contamination.json data/water/outfalls.json"
               build() { $PY platform/bulk/build_gw_contamination.py && $PY platform/bulk/build_outfalls.py; } ;;
  swp)         # With it, TWDB's desalination plants by source water and capacity, without names (round 6, step 55).
               STORES="data/water/swp_2027.json data/water/desal_supply.json"
               build() { $PY platform/bulk/build_swp_workbook.py --cycle 2027 && $PY platform/bulk/build_desal_supply.py; } ;;
  # Round 5, step 41: the stores round 4 refreshed by hand. The ETL suite reads frozen copies of the ones whose figures
  # it pins (platform/etl/frozen/), so a refresh here changes the stores and the rows, never the suite's answer.
  conditions)  STORES="data/water/drought.json data/water/reservoirs.json data/water/gauge_conditions.json.gz data/water/gauge_conditions_rows.json.gz"
               build() { $PY platform/bulk/build_drought.py && $PY platform/bulk/build_reservoirs.py && $PY platform/bulk/build_gauge_conditions.py; } ;;
  pws)         STORES="data/water/pws_restrictions.json"
               build() { $PY platform/bulk/build_pws_restrictions.py; } ;;
  plan-reviews) STORES="data/water/plan_reviews.json"        # about 4 to 11 minutes since round 6, step 53: new, changed and open documents, and a twelfth of the rest
               build() { $PY platform/bulk/build_plan_reviews.py; } ;;
  levels)      STORES="data/water/twdb_recorder_wells.json.gz data/water/reservoir_history.json"
               build() { $PY platform/bulk/build_twdb_recorder_wells.py && $PY platform/bulk/build_reservoir_history.py; } ;;
  climate)     STORES="data/water/nclimdiv_county.json.gz data/water/nclimdiv_county_rows.json.gz data/water/ghcn_precip.json.gz data/water/ghcn_precip_rows.json.gz"
               build() { $PY platform/bulk/build_nclimdiv_county.py && $PY platform/bulk/build_ghcn_precip.py; } ;;
  npdes)       STORES="data/water/npdes_permits.json"        # the Texas rows of ECHO's ICIS_PERMITS.csv, read by range requests
               build() { $PY platform/bulk/build_npdes_permits.py --fetch; } ;;
  # Round 8, step 75: TWDB's GWDB download, on a schedule of its own. Its four tables are git-ignored (137 MB with the
  # zip), so a runner's checkout has none: the county coverage carried its two GWDB rows, BRACS its GWDB marks and the
  # recorder wells lacked their GWDB count. This job builds them, the workflow saves them to its cache, and every other
  # job restores the newest copy before it builds; each table names the download it came from. The salinity trends
  # (build_salinity_trends.py) read those tables alone, so the job rebuilds them after them (2026-11-09).
  gwdb)        STORES="data/gwdb/gwdb.meta.json data/gwdb/parameters.json data/water/salinity_trends.json"
               build() { $PY platform/bulk/build_gwdb.py && $PY platform/bulk/build_salinity_trends.py; } ;;
  *) echo "unknown source: $SOURCE" >&2; exit 2 ;;
esac

# The programs a runner lacks, installed there first.
if [ -n "$TOOLS" ] && [ -n "${GITHUB_ACTIONS:-}" ]; then
  NEED=""
  for t in $TOOLS; do command -v "${t%%:*}" >/dev/null 2>&1 || NEED="$NEED ${t#*:}"; done
  if [ -n "$NEED" ]; then
    echo "=== installing:$NEED"
    sudo apt-get update -qq && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq $NEED
  fi
fi

# The input audit: every Python the builders and the derived step start logs what it reads, looks for and starts.
AUDIT="$OUT/audit.jsonl"
: > "$AUDIT"
RUN_START=$(date +%s)
PYTHONPATH_WAS="${PYTHONPATH-}"

echo "=== $SOURCE: builders"
export REFRESH_AUDIT_LOG="$AUDIT" REFRESH_AUDIT_ROOT="$(pwd)"
export PYTHONPATH="$(pwd)/platform/refresh_audit${PYTHONPATH:+:$PYTHONPATH}"
build
echo "=== derived: county coverage and freshness"
# Coverage first: the freshness page dates every store, the coverage store among them. Run the other way round, the page
# kept the coverage store's previous date, and the ETL suite's check that the page matches the stores failed (round 5,
# step 42; held by case 9 of platform/qa/driver_cases.sh).
$PY platform/bulk/build_water_county_coverage.py
$PY platform/bulk/water_freshness.py
unset REFRESH_AUDIT_LOG REFRESH_AUDIT_ROOT
if [ -n "$PYTHONPATH_WAS" ]; then export PYTHONPATH="$PYTHONPATH_WAS"; else unset PYTHONPATH; fi

echo "=== inputs"
DERIVED="data/water/freshness.json platform/docs/water-freshness.md data/water/county_coverage.json platform/docs/water-county-coverage.md"
set +e
$PY platform/bulk/refresh_inputs.py "$SOURCE" "$AUDIT" --since "$RUN_START" --stores $STORES
INPUTS=$?
set -e
if [ "$INPUTS" -ne 0 ]; then
  # Built without an input it needs: the stores go back to what the checkout held, and nothing is proposed.
  for f in $STORES $DERIVED; do git checkout -q -- "$f" 2>/dev/null || true; done
  echo "=== $SOURCE: failed: a required input was missing (above); the stores on disk are kept as they were" >&2
  exit 1
fi

echo "=== checks"
FAILED=""
$PY - $STORES > "$OUT/freshness.txt" <<'EOF' || FAILED="$FAILED freshness"
import json, os, sys
# A row is this source's when its store is a path the job writes or lies in a folder the job writes: by path, not by file
# name. The SDR well points and the oil wells store each keep a wells.meta.json, and taken by name the sdr job failed on
# the second, which it does not build (2026-11-10). The path is found as water_freshness.py finds it: a bare name is a
# data/water store, and a name with a folder lies under data/.
def path(name):
    return os.path.normpath(os.path.join("data", name) if "/" in name else os.path.join("data", "water", name))
mine = [os.path.normpath(p) for p in sys.argv[1:]]
rows = json.load(open("data/water/freshness.json", encoding="utf-8"))["stores"]
own = [r for r in rows if any(path(r["store"]) == p or path(r["store"]).startswith(p + os.sep) for p in mine)]
late = [f"{r['store']} ({r['status']})" for r in own if r["status"] in ("MISSING", "STALE")]
print(f"{len(own)} of this source's stores {'is' if len(own) == 1 else 'are'} tracked for freshness; "
      + (f"not refreshed: {', '.join(late)}" if late else "each one refreshed or not date-checked")
      if own else "none of this source's stores is tracked for freshness")
other = sorted(r["store"] for r in rows if r not in own and r["status"] == "STALE")
if other:
    print(f"other stores past twice their recheck, not this refresh's to fix: {', '.join(other)}")
sys.exit(1 if late else 0)
EOF
cat "$OUT/freshness.txt"
finish() {
  if [ -n "$FAILED" ]; then echo "=== $SOURCE: failed:$FAILED" >&2; exit 1; fi
  exit 0
}

# Did any of SOURCE's own stores change? (freshness and coverage move with the date alone, so they do not count.)
if git diff --quiet -- $STORES && [ -z "$(git ls-files --others --exclude-standard -- $STORES)" ]; then
  echo "=== $SOURCE: no store changed; nothing to propose, and no golden row to re-read"
  finish
fi

# The golden check renders 120 rows; it runs only when a store moved, since an unchanged store leaves every row as it was.
$PY platform/etl/goldenparcels.py --check > "$OUT/golden.txt" || FAILED="$FAILED golden"
cat "$OUT/golden.txt"

[ -n "${GITHUB_ACTIONS:-}" ] || { echo "=== $SOURCE: stores changed (by hand: review and commit them yourself)"; finish; }

BR="refresh/$SOURCE"
OLD=$(git ls-remote origin "refs/heads/$BR" | cut -f1)
if [ -n "$OLD" ]; then
  # Commits on the refresh branch that the base lacks and this job did not make: Ethan's re-reads, say. Leave them be.
  # The API's answer is taken whole first, so a failed call stops the run instead of reading as "none".
  EMAILS=$(gh api "repos/$GITHUB_REPOSITORY/compare/$BASE...$OLD" --jq '.commits[].commit.author.email')
  THEIRS=$(printf '%s\n' "$EMAILS" | grep -cvx -e "$BOT" -e "" || true)
  if [ "$THEIRS" != "0" ]; then
    echo "=== $SOURCE: $BR carries $THEIRS commit(s) that are not this job's; left alone until its pull request merges"
    finish
  fi
fi
git config user.name "acre-refresh"
git config user.email "$BOT"
git checkout -B "$BR"
for f in $STORES $DERIVED "data/water/inputs/$SOURCE.json"; do
  [ -e "$f" ] && git add -- "$f"
done
git commit -q -m "Refresh $SOURCE ($(date -u +%Y-%m-%d))" -m "Scheduled by .github/workflows/oilfield-refresh.yml. The golden rows the refresh leaves to re-read are listed in the pull request."
# A shallow, single-branch checkout tracks no refresh branch, so a bare --force-with-lease would refuse to replace one
# that exists. The lease names the tip read just above instead (empty: the branch must not exist yet).
# Replacing a branch that exists, the push reads its old tip. This checkout is blobless and one commit deep, so git
# fetched that tip on demand with its whole history of commits and trees: 2 min 30 s of run 2's 4 min 56 s, against
# 1.8 s for run 1, which made the branch new (round 7, step 61). Fetched first, one commit deep, it is a handful of
# objects, and the push then fetches only the old copies of the files it replaces, to delta against.
T_PUSH=$(date +%s)
if [ -n "$OLD" ]; then
  git fetch -q --no-tags --depth=1 --filter=blob:none origin "+refs/heads/$BR:refs/remotes/origin/$BR" ||
    echo "=== $SOURCE: could not fetch $BR's tip first; the push will fetch it itself, slowly"
fi
git push --force-with-lease="refs/heads/$BR:$OLD" origin "HEAD:refs/heads/$BR"
echo "=== $SOURCE: pushed $BR in $(( $(date +%s) - T_PUSH )) s ($([ -n "$OLD" ] && echo "replacing $OLD" || echo "new branch"))"
{
  printf 'Scheduled refresh of **%s**, %s.\n\nStores: %s\n\n' "$SOURCE" "$(date -u +%Y-%m-%d)" "$STORES"
  [ -z "$FAILED" ] || printf '**Failed:%s.** The run is marked failed; see below.\n\n' "$FAILED"
  printf 'Freshness:\n```\n%s\n```\nGolden parcels after the refresh:\n```\n%s\n```\n' "$(cat "$OUT/freshness.txt")" "$(cat "$OUT/golden.txt")"
  printf 'A stale row is re-read against its source by hand, then `python3 platform/etl/goldenparcels.py --write`. '
  printf 'Its diff is data and Markdown, so it starts no tests run; its stores reach main with the Tuesday batch, whose merge, a push to main, runs the full suites. Nothing here merges by itself.\n'
} > "$OUT/body.md"
PR=$(gh pr list --head "$BR" --base "$BASE" --state open --json number --jq '.[0].number // empty')
if [ -n "$PR" ]; then
  gh pr edit "$PR" --body-file "$OUT/body.md"
else
  gh pr create --head "$BR" --base "$BASE" --title "Refresh: $SOURCE" --body-file "$OUT/body.md"
fi
finish
