#!/usr/bin/env bash
# The delivered archive on a big machine: READERS readers split the queue (lgs_ocr.py --shard), each with
# WORKERS workers and the next file downloading while one is read; every HOURS the round ends and the
# instruments are assembled, reconciled, linked and scored, and the results committed and pushed. It stops
# when the queue is empty, after ROUNDS rounds when that is given, or after two rounds in a row that read
# nothing (something is wrong: a person looks).
# Safe to stop at any point and start again: every reader resumes where it was.
#     ACRE_LGS_LINK='<share link>' platform/etl/lgs_bigrun.sh Martin 1 4 15      # 4 readers x 15 workers: a 64-vCPU machine
#     ACRE_LGS_LINK='<share link>' platform/etl/lgs_bigrun.sh Martin 0.25 2 2 1  # one quarter-hour round, as a trial
# A fresh machine first builds the instruments file the index anchors need (cad_local, not in the repository)
# from the index folders of the delivery and the index-book readings in the repository.
# The body is one function, read whole before it runs, so editing this file during a run is safe.
set -u
main() {
  local COUNTY=${1:-Martin} HOURS=${2:-1} READERS=${3:-4} WORKERS=${4:-15} ROUNDS=${5:-0} ROUND=0
  local LC; LC=$(echo "$COUNTY" | tr '[:upper:]' '[:lower:]')
  cd "$(dirname "$0")/../.." || exit 1
  mkdir -p cad_local/logs
  local BRANCH; BRANCH=$(git rev-parse --abbrev-ref HEAD)
  local MIN; MIN=$(python3 -c "print(int(float('$HOURS') * 60))")
  if [ "$COUNTY" = "Martin" ] && [ ! -s "cad_local/$COUNTY.instruments.json" ]; then
    echo "$(date -u +%FT%TZ) building cad_local/$COUNTY.instruments.json from the delivery's index folders"
    python3 platform/etl/lgs_drive.py --county "$COUNTY" --get "OPR Index" > cad_local/logs/bootstrap.log 2>&1
    python3 platform/etl/lgs_drive.py --county "$COUNTY" --get "Updated OPR Indexes" >> cad_local/logs/bootstrap.log 2>&1
    python3 -u platform/etl/lgs_returnlog.py --county "$COUNTY" --src "cad_local/raw/$LC/OPR Index" \
      --grantor-index "cad_local/raw/$LC/Updated OPR Indexes" --index-books "data/records/$LC/index_books" --write >> cad_local/logs/bootstrap.log 2>&1 \
      || echo "the instruments file could not be built (cad_local/logs/bootstrap.log): instruments are divided by their text until it is"
  fi
  local STALL=0 LAST_LEFT=-1 LAST_DONE=-1
  while true; do
    local LEFT DONE
    LEFT=$(python3 -c "import sys; sys.path.insert(0, 'platform/etl'); import lgs_ocr as O; print(len(O.queue('$COUNTY')))")
    # pages read: those of finished files, and those waiting in the partial files of files being read (a round may
    # end with every reader part way through a long file, and that is progress)
    DONE=$(python3 -c "
import glob, json
t = json.load(open('data/records/$LC/pages/_status.json'))['total']
done = sum(v for k, v in t.items() if k.startswith('pages ') and k not in ('pages awaiting', 'pages in progress'))
print(done + sum(sum(1 for _ in open(f)) for f in glob.glob('cad_local/ocr_work/*.partial.jsonl')))" 2>/dev/null || echo 0)
    echo "$(date -u +%FT%TZ) round starts: $LEFT files queued, $DONE pages read (finished files and files part way)"
    [ "$LEFT" = "0" ] && break
    [ "$ROUNDS" -gt 0 ] && [ "$ROUND" -ge "$ROUNDS" ] && { echo "$ROUNDS rounds done"; return 0; }
    ROUND=$((ROUND + 1))
    if [ "$LEFT" = "$LAST_LEFT" ] && [ "$DONE" = "$LAST_DONE" ]; then
      STALL=$((STALL + 1))
      [ "$STALL" -ge 2 ] && { echo "two rounds read nothing: stopping (see cad_local/logs/reader*.log)"; return 3; }
    else
      STALL=0
    fi
    LAST_LEFT=$LEFT; LAST_DONE=$DONE
    python3 -u platform/etl/lgs_manifest.py --county "$COUNTY" --workers 4 --minutes "$MIN" >> cad_local/logs/manifest.log 2>&1 &
    local k
    for ((k = 0; k < READERS; k++)); do
      python3 -u platform/etl/lgs_ocr.py --county "$COUNTY" --run --hours "$HOURS" --workers "$WORKERS" \
        --shard "$k/$READERS" --prefetch >> "cad_local/logs/reader$k.log" 2>&1 &
    done
    wait
    python3 -u platform/etl/lgs_reconcile.py --county "$COUNTY" > /dev/null 2>> cad_local/logs/post.log || echo "index anchors failed this round"
    python3 -u platform/etl/lgs_extract.py --county "$COUNTY" >> cad_local/logs/post.log 2>&1 || echo "extraction failed this round"
    python3 -u platform/etl/lgs_reconcile.py --county "$COUNTY" --summary > /dev/null 2>> cad_local/logs/post.log || echo "reconcile summary failed this round"
    python3 -u platform/etl/lgs_links.py --county "$COUNTY" > /dev/null 2>> cad_local/logs/post.log || echo "links failed this round"
    python3 -u platform/etl/lgs_verify.py --county "$COUNTY" > /dev/null 2>> cad_local/logs/post.log || echo "verification scoring failed this round"
    python3 -u platform/etl/lgs_volumes.py --county "$COUNTY" > /dev/null 2>> cad_local/logs/post.log || echo "volume report failed this round"
    python3 -u platform/etl/lgs_ocr.py --county "$COUNTY" --status > /dev/null
    git add "data/records/$LC/pages" "data/records/$LC/docs" "data/records/$LC/reconcile" "data/records/$LC/links" \
            "data/records/$LC/manifest" "data/records/$LC/verification" 2>/dev/null
    if ! git diff --cached --quiet; then
      DONE=$(python3 -c "import json; t=json.load(open('data/records/$LC/pages/_status.json'))['total']; print(sum(v for k, v in t.items() if k.startswith('pages ') and k not in ('pages awaiting', 'pages in progress')))")
      git commit -q -m "$COUNTY archive: processing round, $DONE pages read so far

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_013SW57WC8oTqJ7erPMRB77X"
      local i
      for i in 1 2 3 4 5; do
        # another machine may have pushed to the branch: replay this round on top of it (in a rebase "theirs" is
        # the commit being replayed, so this round's own files win where both changed one)
        git pull -q --rebase --autostash -X theirs origin "$BRANCH" && git push -q origin "HEAD:$BRANCH" && break
        sleep $((2 ** i))
      done
    fi
  done
  echo "$(date -u +%FT%TZ) the queue is empty"
}
main "$@"; exit
