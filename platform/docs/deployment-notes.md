# Deployment notes

Practical notes from getting the stack running locally, especially on Windows.

## Prerequisites

- **Git** — `git --version`
- **Docker Desktop** — `docker --version`. It must be **running** before any
  `docker` command works. On Windows the whale icon in the system tray should be
  steady (not animating). If you see an error like
  `failed to connect to the docker API ... dockerDesktopLinuxEngine`, Docker
  Desktop simply isn't started yet — open it from the Start menu and wait a
  minute.

## First run

```bash
cp .env.example .env          # macOS / Linux
# Copy-Item .env.example .env # Windows PowerShell
docker compose up -d
docker compose ps             # both texas-postgis and texas-webapp should be Up
```

Open http://localhost:8080

## Common issues

| Symptom | Fix |
|---|---|
| `docker` not recognized | Docker Desktop isn't installed or isn't running |
| Port 8080 already in use | Set `APP_PORT=8081` in `.env`, then `docker compose up -d`, open http://localhost:8081 |
| Port 5432 already in use | You have another Postgres running; stop it, or change the host-side port mapping in `docker-compose.yml` |
| Web page blank | `docker compose logs webapp` and check the browser console (F12) |
| Schema changes not showing | The SQL in `data/sql/` only runs on a fresh DB. Reset: `docker compose down -v && docker compose up -d` |

## Useful commands

```bash
docker compose logs -f                                  # watch all logs
docker compose restart webapp                           # restart just the web server
docker compose exec postgis psql -U postgres -d texas_land_gis   # open a DB shell
docker compose exec postgis pg_dump -U postgres texas_land_gis > backup.sql  # back up the DB
docker compose down                                     # stop (keeps data)
docker compose down -v                                  # stop and wipe the database
```
