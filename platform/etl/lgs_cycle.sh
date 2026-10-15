#!/usr/bin/env bash
# One processing cycle over a county's delivered archive, resumable at any point:
#   1. read pages for HOURS (lgs_ocr.py: files from the manifest's queue, a checkpoint per page), counting the pages of
#      files not counted yet beside it (lgs_manifest.py --minutes)
#   2. locate the index entries in the volumes finished (lgs_reconcile.py: the pages where instruments begin)
#   3. assemble the instruments at those pages and extract what they state (lgs_extract.py)
#   4. reconcile the indexes and the instruments both ways (lgs_reconcile.py --summary)
#   5. link instruments to each other and to tracts, and queue what needs a person (lgs_links.py)
#   6. score the reference pages (lgs_verify.py) and write the status (pages/_status.json)
#   7. commit and push the durable results to the working branch
# Run it again to continue: finished files are not read again, a file cut off mid-way resumes at the
# page after the last one written to cad_local/ocr_work/<source_id>.partial.jsonl.
#     ACRE_LGS_LINK='<share link>' platform/etl/lgs_cycle.sh Martin 1.6 4
# The body is one function, read whole before it runs, so editing this file during a cycle is safe.
set -u
main() {
  local COUNTY=${1:-Martin} HOURS=${2:-1.6} WORKERS=${3:-4}
  local LC; LC=$(echo "$COUNTY" | tr '[:upper:]' '[:lower:]')
  cd "$(dirname "$0")/../.." || exit 1
  local BRANCH; BRANCH=$(git rev-parse --abbrev-ref HEAD)
  # the remote page count goes on beside the reading, for as long as the reading runs (the coverage needs every file's count)
  local MIN; MIN=$(python3 -c "print(int(float('$HOURS') * 60))")
  python3 -u platform/etl/lgs_manifest.py --county "$COUNTY" --workers 2 --minutes "$MIN" > /dev/null 2>&1 &
  local COUNTER=$!
  python3 -u platform/etl/lgs_ocr.py --county "$COUNTY" --run --hours "$HOURS" --workers "$WORKERS"
  wait "$COUNTER"
  python3 -u platform/etl/lgs_reconcile.py --county "$COUNTY" > /dev/null || echo "index anchors failed; the volumes are divided by their text this cycle"
  python3 -u platform/etl/lgs_extract.py --county "$COUNTY"
  python3 -u platform/etl/lgs_reconcile.py --county "$COUNTY" --summary > /dev/null || echo "reconcile summary failed; the next cycle tries again"
  python3 -u platform/etl/lgs_links.py --county "$COUNTY" > /dev/null || echo "links failed; the next cycle tries again"
  python3 -u platform/etl/lgs_verify.py --county "$COUNTY" > /dev/null || echo "verification scoring failed"
  python3 -u platform/etl/lgs_volumes.py --county "$COUNTY" > /dev/null || echo "volume report failed"
  python3 -u platform/etl/lgs_ocr.py --county "$COUNTY" --status
  git add "data/records/$LC/pages" "data/records/$LC/docs" "data/records/$LC/reconcile" "data/records/$LC/links" \
          "data/records/$LC/manifest" "data/records/$LC/verification" 2>/dev/null
  if ! git diff --cached --quiet; then
    local DONE
    DONE=$(python3 -c "import json; t=json.load(open('data/records/$LC/pages/_status.json'))['total']; print(sum(v for k, v in t.items() if k.startswith('pages ') and k not in ('pages awaiting', 'pages in progress')))")
    git commit -q -m "$COUNTY archive: processing cycle, $DONE pages read so far

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_013SW57WC8oTqJ7erPMRB77X"
    local i
    for i in 1 2 3 4; do git push -u origin "$BRANCH" 2>&1 | tail -1 && break; sleep $((2 ** i)); done
  fi
}
main "$@"; exit
