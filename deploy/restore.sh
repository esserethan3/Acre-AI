#!/bin/bash
# The counterpart to backup.sh: stop the writers, put a night's store and its
# reports back, start again.
#
#   bash deploy/restore.sh backups/portal-20260912-0300.sqlite \
#                          backups/reports-20260912-0300.tgz
#
# The swap itself is deploy/restore.py, run inside the portal image where
# /state is the named volume. Read its header for why a restore is not a `cp`:
# the store's write-ahead log has to move with it or the restore un-restores
# itself. Nothing is deleted — what is displaced lands in /state/superseded/.
set -eu
db="${1:-}"; reports="${2:-}"
compose="docker compose -f deploy/docker-compose.yml"

if [ -z "$db" ] || [ ! -f "$db" ]; then
  echo "usage: bash deploy/restore.sh <portal-*.sqlite> [reports-*.tgz]" >&2; exit 2
fi
[ -z "$reports" ] || [ -f "$reports" ] || { echo "no such archive: $reports" >&2; exit 2; }

dbdir=$(cd "$(dirname "$db")" && pwd); dbname=$(basename "$db")
args="--state /state --db /restore/$dbname"
mounts="-v $dbdir:/restore:ro"
if [ -n "$reports" ]; then
  rdir=$(cd "$(dirname "$reports")" && pwd)
  [ "$rdir" = "$dbdir" ] || { echo "keep the .sqlite and the .tgz in one directory" >&2; exit 2; }
  args="$args --reports /restore/$(basename "$reports")"
fi

echo "restoring $db${reports:+ and $reports} — stopping the writers first"
$compose stop portal monitor
# shellcheck disable=SC2086
$compose run --rm -T --no-deps $mounts --entrypoint python3 portal deploy/restore.py $args
$compose start portal monitor
echo "started. /health answers 503 until the parcel index is readable again;"
echo "to undo, stop the writers and move /state/superseded/<stamp>/* back over /state."
