#!/usr/bin/env bash
# One processing cycle over a county's delivered archive, resumable at any point:
#   1. read pages for HOURS (lgs_ocr.py: files from the manifest's queue, a checkpoint per page)
#   2. locate the index entries in the volumes finished (lgs_reconcile.py: the pages where instruments begin)
#   3. assemble the instruments at those pages and extract what they state (lgs_extract.py)
#   4. reconcile the indexes and the instruments both ways (lgs_reconcile.py --summary)
#   5. write the status (data/records/<county>/pages/_status.json)
#   6. commit and push the durable results (pages, docs, reconcile, manifest, status) to the working branch
# Run it again to continue: finished files are not read again, a file cut off mid-way resumes at the
# page after the last one written to cad_local/ocr_work/<source_id>.partial.jsonl.
#     ACRE_LGS_LINK='<share link>' platform/etl/lgs_cycle.sh Martin 1.7 4
set -u
COUNTY=${1:-Martin}; HOURS=${2:-1.7}; WORKERS=${3:-4}
LC=$(echo "$COUNTY" | tr '[:upper:]' '[:lower:]')
cd "$(dirname "$0")/../.." || exit 1
BRANCH=$(git rev-parse --abbrev-ref HEAD)
python3 -u platform/etl/lgs_ocr.py --county "$COUNTY" --run --hours "$HOURS" --workers "$WORKERS"
python3 -u platform/etl/lgs_reconcile.py --county "$COUNTY" > /dev/null || echo "index anchors failed; the volumes are divided by their text this cycle"
python3 -u platform/etl/lgs_extract.py --county "$COUNTY"
python3 -u platform/etl/lgs_reconcile.py --county "$COUNTY" --summary > /dev/null || echo "reconcile summary failed; the next cycle tries again"
python3 -u platform/etl/lgs_ocr.py --county "$COUNTY" --status
git add "data/records/$LC/pages" "data/records/$LC/docs" "data/records/$LC/reconcile" "data/records/$LC/manifest" 2>/dev/null
if ! git diff --cached --quiet; then
  DONE=$(python3 -c "import json; t=json.load(open('data/records/$LC/pages/_status.json'))['total']; print(sum(v for k, v in t.items() if k.startswith('pages ') and k not in ('pages awaiting', 'pages in progress')))")
  git commit -q -m "$COUNTY archive: processing cycle, $DONE pages read so far

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_013SW57WC8oTqJ7erPMRB77X"
  for i in 1 2 3 4; do git push -u origin "$BRANCH" 2>&1 | tail -1 && break; sleep $((2 ** i)); done
fi
