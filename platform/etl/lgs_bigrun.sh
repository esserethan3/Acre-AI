#!/usr/bin/env bash
# The delivered archive read by one machine or several at once. Each round a machine pulls the branch, claims the
# files it expects to read in the round (lgs_claims.py: data/records/<county>/claims/<machine>.json, pushed before
# reading, so no other machine reads them), and deals them to READERS readers of WORKERS workers each, every
# reader downloading its next file while it reads one; after HOURS the instruments are assembled, reconciled,
# linked and scored, and the results committed and pushed. A machine that goes away holds its claim only until
# the claim lapses (the round and three quarters of an hour), and the next machine to claim takes the files.
# It stops when the queue is empty, after ROUNDS rounds when that is given, when what is left has been in other
# machines' hands for two hours, or after two rounds in which it read nothing (something is wrong: a person looks).
# Safe to stop at any point and start again: every reader resumes where it was.
#     ACRE_LGS_LINK='<share link>' platform/etl/lgs_bigrun.sh Martin 1 4 15      # 4 readers x 15 workers: a 64-vCPU machine
#     ACRE_LGS_LINK='<share link>' platform/etl/lgs_bigrun.sh Martin 1 2 4       # 8 processors
#     ACRE_LGS_LINK='<share link>' platform/etl/lgs_bigrun.sh Martin 0.25 2 2 1  # one quarter-hour round, as a trial
# ACRE_MACHINE names the machine in its claims (default: the host name).
# ACRE_LGS_LIGHT=1 skips the archive-wide steps after reading (links, verification scoring, the volume report):
# each rewrites a whole-archive file, about 8 MB of new history a round together, so most rounds can leave them to a full
# round every few rounds and at the end. Pages, instruments and index anchors are written every round either way.
# A fresh machine first builds the instruments file the index anchors need (cad_local, not in the repository)
# from the index folders of the delivery and the index-book readings in the repository.
# The body is one function, read whole before it runs, so editing this file during a run is safe.
set -u
sync_branch() {        # several machines push to one branch: replay this machine's commits on the newest of it
  local BRANCH=$1 i
  for i in 1 2 3 4 5; do
    # in a rebase "theirs" is the commit being replayed, so this machine's own files win where both changed one;
    # the append-only logs merge by keeping both sides' lines (.gitattributes)
    git pull -q --rebase --autostash -X theirs origin "$BRANCH" && git push -q origin "HEAD:$BRANCH" && return 0
    sleep $((2 ** i))
  done
  return 1
}
pages_read() {         # finished files' pages, and those waiting in the partial files of files part way
  python3 -c "
import glob, json
try:
    t = json.load(open('data/records/$1/pages/_status.json'))['total']
except (OSError, ValueError, KeyError):
    t = {}
done = sum(v for k, v in t.items() if k.startswith('pages ') and k not in ('pages awaiting', 'pages in progress'))
print(done + sum(sum(1 for _ in open(f)) for f in glob.glob('cad_local/ocr_work/*.partial.jsonl')))"
}
main() {
  local COUNTY=${1:-Martin} HOURS=${2:-1} READERS=${3:-4} WORKERS=${4:-15} ROUNDS=${5:-0} ROUND=0
  local LC; LC=$(echo "$COUNTY" | tr '[:upper:]' '[:lower:]')
  local MACHINE=${ACRE_MACHINE:-$(hostname -s 2>/dev/null || hostname)}
  cd "$(dirname "$0")/../.." || exit 1
  mkdir -p cad_local/logs
  local BRANCH; BRANCH=$(git rev-parse --abbrev-ref HEAD)
  local MIN; MIN=$(python3 -c "print(int(float('$HOURS') * 60))")
  local TRAILER="Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_013SW57WC8oTqJ7erPMRB77X"
  if [ "$COUNTY" = "Martin" ] && [ ! -s "cad_local/$COUNTY.instruments.json" ]; then
    echo "$(date -u +%FT%TZ) building cad_local/$COUNTY.instruments.json from the delivery's index folders"
    python3 platform/etl/lgs_drive.py --county "$COUNTY" --get "OPR Index" > cad_local/logs/bootstrap.log 2>&1
    python3 platform/etl/lgs_drive.py --county "$COUNTY" --get "Updated OPR Indexes" >> cad_local/logs/bootstrap.log 2>&1
    python3 -u platform/etl/lgs_returnlog.py --county "$COUNTY" --src "cad_local/raw/$LC/OPR Index" \
      --grantor-index "cad_local/raw/$LC/Updated OPR Indexes" --index-books "data/records/$LC/index_books" --write >> cad_local/logs/bootstrap.log 2>&1 \
      || echo "the instruments file could not be built (cad_local/logs/bootstrap.log): instruments are divided by their text until it is"
  fi
  local RATE=$((READERS * WORKERS * 900))                       # pages an hour, until a round of this machine measures it
  [ -s cad_local/logs/rate ] && RATE=$(cat cad_local/logs/rate)
  local STALL=0 WAITS=0
  while true; do
    git pull -q --rebase --autostash -X theirs origin "$BRANCH" || echo "pull failed: claiming from the copy here"
    local LEFT
    LEFT=$(python3 -c "import sys; sys.path.insert(0, 'platform/etl'); import lgs_ocr as O; print(len(O.queue('$COUNTY')))")
    [ "$LEFT" = "0" ] && break
    [ "$ROUNDS" -gt 0 ] && [ "$ROUND" -ge "$ROUNDS" ] && { echo "$ROUNDS rounds done"; break; }
    local WANT CLAIM GOT
    WANT=$(python3 -c "print(int($RATE * float('$HOURS') * 1.25))")
    rm -f cad_local/logs/claim.*
    CLAIM=$(python3 platform/etl/lgs_claims.py --county "$COUNTY" --machine "$MACHINE" --hours "$HOURS" --pages "$WANT" \
            --ids cad_local/logs/claim --readers "$READERS")
    GOT=$(echo "$CLAIM" | python3 -c "import json, sys; print(json.load(sys.stdin)['claimed_files'])")
    echo "$(date -u +%FT%TZ) $MACHINE round $((ROUND + 1)): $LEFT files queued; claimed $CLAIM"
    if [ "$GOT" = "0" ]; then                                    # all that is left is in other machines' hands
      WAITS=$((WAITS + 1))
      [ "$WAITS" -gt 6 ] && { echo "what is left has been claimed by other machines for two hours: stopping"; break; }
      sleep 1200; continue
    fi
    WAITS=0; ROUND=$((ROUND + 1))
    git add "data/records/$LC/claims"
    git commit -q -m "$COUNTY archive: $MACHINE claims $GOT files for a round of $HOURS h

$TRAILER" && { sync_branch "$BRANCH" || echo "the claim could not be pushed: another machine may read the same files"; }
    rm -f cad_local/logs/claim.*                                  # a file another machine claimed first in the same minute is left to it
    python3 platform/etl/lgs_claims.py --county "$COUNTY" --machine "$MACHINE" --settle --ids cad_local/logs/claim --readers "$READERS" > /dev/null
    local BEFORE; BEFORE=$(pages_read "$LC")
    python3 -u platform/etl/lgs_manifest.py --county "$COUNTY" --workers 4 --minutes "$MIN" >> cad_local/logs/manifest.log 2>&1 &
    local k
    for ((k = 0; k < READERS; k++)); do
      local IDS=cad_local/logs/claim.$k; [ "$READERS" = "1" ] && IDS=cad_local/logs/claim
      [ -s "$IDS" ] || continue
      python3 -u platform/etl/lgs_ocr.py --county "$COUNTY" --run --hours "$HOURS" --workers "$WORKERS" \
        --ids "$IDS" --prefetch >> "cad_local/logs/reader$k.log" 2>&1 &
    done
    wait
    python3 -u platform/etl/lgs_ocr.py --county "$COUNTY" --status > /dev/null
    local AFTER; AFTER=$(pages_read "$LC")
    local READ=$((AFTER - BEFORE))
    echo "$(date -u +%FT%TZ) $MACHINE read $READ pages this round"
    if [ "$READ" -gt 0 ]; then
      STALL=0; RATE=$(python3 -c "print(max(100, int($READ / float('$HOURS'))))"); echo "$RATE" > cad_local/logs/rate
    else
      STALL=$((STALL + 1))
    fi
    python3 -u platform/etl/lgs_reconcile.py --county "$COUNTY" > /dev/null 2>> cad_local/logs/post.log || echo "index anchors failed this round"
    python3 -u platform/etl/lgs_extract.py --county "$COUNTY" >> cad_local/logs/post.log 2>&1 || echo "extraction failed this round"
    python3 -u platform/etl/lgs_reconcile.py --county "$COUNTY" --summary > /dev/null 2>> cad_local/logs/post.log || echo "reconcile summary failed this round"
    if [ "${ACRE_LGS_LIGHT:-0}" = 1 ]; then
      echo "$(date -u +%FT%TZ) light round: links, verification and the volume report wait for a full round"
    else
      python3 -u platform/etl/lgs_links.py --county "$COUNTY" > /dev/null 2>> cad_local/logs/post.log || echo "links failed this round"
      python3 -u platform/etl/lgs_verify.py --county "$COUNTY" > /dev/null 2>> cad_local/logs/post.log || echo "verification scoring failed this round"
      python3 -u platform/etl/lgs_volumes.py --county "$COUNTY" > /dev/null 2>> cad_local/logs/post.log || echo "volume report failed this round"
    fi
    python3 -u platform/etl/lgs_ocr.py --county "$COUNTY" --status > /dev/null
    git add "data/records/$LC/pages" "data/records/$LC/docs" "data/records/$LC/reconcile" "data/records/$LC/links" \
            "data/records/$LC/manifest" "data/records/$LC/verification" "data/records/$LC/claims" 2>/dev/null
    if ! git diff --cached --quiet; then
      git commit -q -m "$COUNTY archive: processing round on $MACHINE, $READ pages read in it

$TRAILER"
      sync_branch "$BRANCH" || echo "push failed: the round's results wait here for the next round's push"
    fi
    [ "$STALL" -ge 2 ] && { echo "two rounds read nothing: stopping (see cad_local/logs/reader*.log)"; break; }
  done
  python3 platform/etl/lgs_claims.py --county "$COUNTY" --machine "$MACHINE" --release > /dev/null
  git add "data/records/$LC/claims" && git commit -q -m "$COUNTY archive: $MACHINE stops and gives up its claims

$TRAILER" && sync_branch "$BRANCH"
  echo "$(date -u +%FT%TZ) $MACHINE stops: $(python3 -c "import sys; sys.path.insert(0, 'platform/etl'); import lgs_ocr as O; print(len(O.queue('$COUNTY')))") files left in the queue"
}
main "$@"; exit
