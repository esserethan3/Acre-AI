#!/usr/bin/env bash
# Copy the production database into the UAT test database (full copy, ~31 GB, about 15-25 minutes).
# Production keeps running while it is copied; the UAT app is stopped during the restore and restarted after.
# Anything changed in UAT since the last refresh is replaced.
#   bash /mnt/data/landman/renovo-uat/uat_refresh.sh
set -euo pipefail
PROD="/mnt/data/landman/windows_pc/OneDrive/Desktop/Texas GLO Project/db"
UAT=/mnt/data/landman/renovo-uat
DUMP=/mnt/data/landman/db_export/uat_refresh
LOG=/mnt/data/landman/_logs/uat_refresh_$(date +%Y%m%d_%H%M).log
IMG=postgis/postgis:16-3.4
JOBS=16
val() { grep -E "^$2=" "$1/.env" | tail -1 | cut -d= -f2- | tr -d '"'"'" ; }
P_USER=$(val "$PROD" PGUSER); P_DB=$(val "$PROD" PGDATABASE); P_PW=$(val "$PROD" PGPASSWORD); P_PORT=$(val "$PROD" PGPORT)
U_USER=$(val "$UAT" PGUSER);  U_DB=$(val "$UAT" PGDATABASE);  U_PW=$(val "$UAT" PGPASSWORD);  U_PORT=$(val "$UAT" PGPORT)
P_USER=${P_USER:-permian}; P_DB=${P_DB:-permian}; P_PORT=${P_PORT:-5432}
U_USER=${U_USER:-permian}; U_DB=${U_DB:-permian}; U_PORT=${U_PORT:-5433}
[ "$U_PORT" != "$P_PORT" ] || { echo "UAT and production point at the same port ($U_PORT) - stopping."; exit 1; }
docker ps --format '{{.Names}}' | grep -qx permian-uat-db || { echo "UAT database container is not running (cd $UAT && docker compose up -d db)"; exit 1; }

echo "== $(date '+%H:%M') 1/3 dumping production ($P_DB on port $P_PORT, $JOBS parallel jobs)" | tee -a "$LOG"
[ -d "$DUMP" ] && docker run --rm -v "$DUMP":/dump "$IMG" sh -c "rm -rf /dump/*"; mkdir -p "$DUMP"; chmod 777 "$DUMP"
docker run --rm --network host -v "$DUMP":/dump -e PGPASSWORD="$P_PW" "$IMG" \
  pg_dump -h 127.0.0.1 -p "$P_PORT" -U "$P_USER" -d "$P_DB" -Fd -j "$JOBS" -f /dump/db 2>&1 | tee -a "$LOG"
echo "     dump size: $(docker run --rm -v "$DUMP":/dump "$IMG" du -sh /dump | cut -f1)" | tee -a "$LOG"

echo "== $(date '+%H:%M') 2/3 restoring into UAT (port $U_PORT)" | tee -a "$LOG"
( cd "$UAT" && bash ./run_app.sh --stop ) || true
docker exec -e PGPASSWORD="$U_PW" permian-uat-db psql -U "$U_USER" -d postgres -v ON_ERROR_STOP=1 \
  -c "DROP DATABASE IF EXISTS $U_DB WITH (FORCE)" -c "CREATE DATABASE $U_DB" | tee -a "$LOG"
docker run --rm --network host -v "$DUMP":/dump -e PGPASSWORD="$U_PW" "$IMG" \
  pg_restore -h 127.0.0.1 -p "$U_PORT" -U "$U_USER" -d "$U_DB" -j "$JOBS" --no-owner --no-privileges /dump/db 2>&1 \
  | grep -v -E 'already exists|^pg_restore: warning' | tee -a "$LOG" || true
docker exec -e PGPASSWORD="$U_PW" permian-uat-db psql -U "$U_USER" -d "$U_DB" -c "ANALYZE" >/dev/null

echo "== $(date '+%H:%M') 3/3 checking the copy" | tee -a "$LOG"
Q="SELECT (SELECT count(*) FROM instrument) instruments, (SELECT count(*) FROM survey_tract) tracts, (SELECT count(*) FROM well) wells, (SELECT count(*) FROM parcel) parcels"
echo "production:" | tee -a "$LOG"; docker exec -e PGPASSWORD="$P_PW" permian-db psql -U "$P_USER" -d "$P_DB" -c "$Q" | tee -a "$LOG"
echo "UAT:" | tee -a "$LOG";        docker exec -e PGPASSWORD="$U_PW" permian-uat-db psql -U "$U_USER" -d "$U_DB" -c "$Q" | tee -a "$LOG"
docker run --rm -v "$DUMP":/dump "$IMG" sh -c "rm -rf /dump/*" && rmdir "$DUMP" || echo "     (could not remove the temporary dump at $DUMP; safe to delete)"
( cd "$UAT" && bash ./run_app.sh )
echo "== $(date '+%H:%M') UAT REFRESHED (counts above should match)" | tee -a "$LOG"
echo "Log: $LOG"
