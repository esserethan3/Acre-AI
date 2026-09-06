#!/bin/bash
# nightly: a consistent copy of the portal's store and its reports to $1 (default ./backups)
#     0 3 * * *  cd /srv/acre/Acre-AI && bash deploy/backup.sh /srv/acre/backups >> /srv/acre/backup.log 2>&1
set -eu
dest="${1:-./backups}"; stamp=$(date -u +%Y%m%d-%H%M)
mkdir -p "$dest"
docker compose -f deploy/docker-compose.yml exec -T portal python3 - <<PY > "$dest/portal-$stamp.sqlite"
import sqlite3, sys, os
src = sqlite3.connect(os.environ["ACRE_PORTAL_DB"]); dst = sqlite3.connect("/tmp/backup.sqlite")
src.backup(dst); dst.close()
sys.stdout.buffer.write(open("/tmp/backup.sqlite", "rb").read())
PY
docker compose -f deploy/docker-compose.yml exec -T portal tar czf - -C /state reports > "$dest/reports-$stamp.tgz"
ls -t "$dest"/portal-*.sqlite | tail -n +31 | xargs -r rm --      # keep thirty nights
ls -t "$dest"/reports-*.tgz | tail -n +31 | xargs -r rm --
echo "$stamp  $(du -sh "$dest" | cut -f1) in $dest"
