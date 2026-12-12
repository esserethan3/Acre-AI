#!/usr/bin/env bash
# Start (or restart) the Permian Mineral Desk on the Linux machine: database containers + the API/web server.
# The same script runs production and the UAT test copy; which one is decided by the .env beside it:
#   production  (db folder)                         port 8000, containers permian-db / permian-dbq
#   UAT         (/mnt/data/landman/renovo-uat)      APP_PORT=8100, DB_CONTAINER=permian-uat-db,
#                                                   COMPOSE_FILE=docker-compose.uat.yml, RENOVO_ENV=uat
#   bash run_app.sh            local only: http://localhost:<port>
#   bash run_app.sh --lan      also reachable from other PCs on the network: http://192.168.1.22:<port>
#   bash run_app.sh --reload   restart the API automatically whenever a .py file in api/ changes
#   bash run_app.sh --stop     stop this copy's API (the database keeps running)
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")"
set -a; source ./.env; [[ -f ./linux.env ]] && source ./linux.env; set +a
PORT="${APP_PORT:-8000}"; HOST=127.0.0.1; RELOAD=""
DBC="${DB_CONTAINER:-permian-db}"
VENV=/mnt/fast/venv/landman
if [[ "${RENOVO_ENV:-}" == "uat" ]]; then LOG=/mnt/data/landman/_logs/api_uat.log; NAME="UAT test copy"; else LOG=/mnt/data/landman/_logs/api.log; NAME="production"; fi
# only this copy's server: production and UAT run side by side on different ports
PAT="uvicorn api.main:app --host [^ ]+ --port $PORT( |\$)"
for a in "$@"; do
  case "$a" in
    --lan) HOST=0.0.0.0 ;;
    --reload) RELOAD="--reload --reload-dir api" ;;
    --stop) pkill -f "$PAT" && echo "API ($NAME, port $PORT) stopped." || echo "API ($NAME) was not running."; exit 0 ;;
  esac
done
[[ -x "$VENV/bin/python" ]] || { echo "Python environment missing at $VENV; run 8_fix_restore_and_python.sh first."; exit 1; }

echo "Starting $NAME"
echo "1/4  Stopping the API on port $PORT ..."
pkill -f "$PAT" 2>/dev/null || true
for i in $(seq 10); do pgrep -f "$PAT" >/dev/null || break; sleep 1; done
pgrep -f "$PAT" >/dev/null && { pkill -9 -f "$PAT"; sleep 1; }

echo "2/4  Starting the database ($DBC) and query runner ..."
docker compose up -d db dbq || { echo "docker compose failed. Is Docker running? (sudo systemctl start docker)"; exit 1; }

echo "3/4  Waiting for the database ..."
for i in $(seq 60); do docker exec "$DBC" pg_isready -U "${PGUSER:-permian}" -d "${PGDATABASE:-permian}" >/dev/null 2>&1 && break; sleep 2; done
docker exec "$DBC" pg_isready -U "${PGUSER:-permian}" -d "${PGDATABASE:-permian}" >/dev/null 2>&1 || { echo "Database did not come up. Check: docker compose logs db"; exit 1; }
echo "     shared memory: $(docker exec "$DBC" df -h /dev/shm | awk 'NR==2{print $2}')"

echo "4/4  Starting the API ..."
mkdir -p "$(dirname "$LOG")"
echo "==== $(date) start $NAME host=$HOST port=$PORT" >> "$LOG"
nohup "$VENV/bin/python" -m uvicorn api.main:app --host "$HOST" --port "$PORT" $RELOAD >> "$LOG" 2>&1 &
APIPID=$!
ok=""
for i in $(seq 40); do
  if "$VENV/bin/python" -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:$PORT/healthz', timeout=2)" 2>/dev/null; then ok=1; break; fi
  sleep 1
done
if [[ -z "$ok" ]]; then echo "The API did not answer. Last lines of $LOG:"; tail -25 "$LOG"; exit 1; fi
sleep 1
# make sure it is the server just started that answered, not an old one still holding the port
kill -0 "$APIPID" 2>/dev/null || { echo "The new API exited (port $PORT busy?). Last lines of $LOG:"; tail -15 "$LOG"; exit 1; }

echo
echo "Running $NAME.  (log: $LOG)"
echo "  Mineral Desk   : http://localhost:$PORT/mineral/"
echo "  Subscriber app : http://localhost:$PORT/app2/"
echo "  Analyst map    : http://localhost:$PORT/"
[[ "$HOST" == "0.0.0.0" ]] && echo "  From other PCs : http://192.168.1.22:$PORT/mineral/"
if [[ "${RENOVO_ENV:-}" != "uat" ]]; then command -v xdg-open >/dev/null && xdg-open "http://localhost:$PORT/mineral/" >/dev/null 2>&1 & fi
exit 0
