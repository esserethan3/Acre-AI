# Deploying the portal

One VM, Docker, Caddy for HTTPS, a nightly backup. About an hour the first
time; `docker compose up -d --build` after that.

## The machine

- 4 vCPU, 16 GB RAM, 200 GB disk. The county files and the index are about
  32 GB. Memory matters more than cores: the portal holds about 1.2 GB
  once it has read the stores behind its site lines, a search reads the
  1.85 GB index through DuckDB, and the intake passes (if they run on the
  same box) hold a county at a time. The portal's container is stopped at
  6 GB and the monitor's at 4 (`mem_limit` in `deploy/docker-compose.yml`).
- DNS: `app.acreai.com` → the VM. Ports 80 and 443 open.

## The data

The county files and the index never enter the image. Copy them to the host:

```bash
sudo mkdir -p /srv/acre && sudo chown $USER /srv/acre
rsync -a --info=progress2 build-box:/home/user/Acre-AI/cad_local/ /srv/acre/cad_local/    # *.json(.gz), index/, .grid_*.json, .intake_done.json
```

Only `index/` is needed for search and the site page; the county files are
needed for the memo's price card and for future passes. Owner names stay in
the county files; the portal serves none of them.

## Up

```bash
git clone https://github.com/esserethan3/Acre-AI.git /srv/acre/Acre-AI && cd /srv/acre/Acre-AI
cp deploy/.env.example deploy/.env && $EDITOR deploy/.env          # ACRE_DOMAIN, ACRE_DATA=/srv/acre
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
docker compose -f deploy/docker-compose.yml logs portal | grep "demo workspace"   # the first-run sign-in
```

Then create the customer's workspace (the demo one can stay for your own use):

```bash
docker compose -f deploy/docker-compose.yml exec portal python3 platform/portal/app.py --create-workspace "Acme Data Centers" --admin cto@acme.com --admin-name "A. Chen"
```

What runs: `portal` (uvicorn on 8300, behind Caddy), `monitor` (every six
hours: saved searches re-run, live sites re-scored, alerts written), `caddy`
(HTTPS, HSTS, the security headers). The image's health check asks the portal's
`/health`; the monitor, which serves nothing, runs with it disabled, so `docker
compose ps` shows the portal healthy and the monitor simply up. Caddy sets `X-Forwarded-Proto`, so the
session cookie is `Secure`, and allows a request body of 28 MB: the uploads
travel base64 in JSON, so the data room's 20 MB document needs 27 MB on the
wire. Raise both together if a cap changes. `/health` also reports `monitor_last` (the epoch of the monitor's last pass) and `monitor_stale` (true when that pass is more than twelve hours old, or there has been none), so an external check can alert on a monitor that stopped; the Data page shows the same pass in words.

## The weekly delinquency refresh

```bash
bash deploy/refresh_delinquency.sh            # every confirmed county, both sale-list publishers, fixtures, stamps, index, gate, coverage
bash deploy/refresh_delinquency.sh Denton     # one county (the sale lists still run)
```

Put it in cron on the host that holds `cad_local/` (Monday 04:15 is after the
counties' weekend runs and before anyone reads the Data page):

```
15 4 * * 1  cd /srv/acre/Acre-AI && bash deploy/refresh_delinquency.sh >> /srv/acre/logs/delinquency-$(date +\%F).log 2>&1
```

It sends nothing and contacts no office: it fetches what the counties publish
(resolving Dallas's rotating file number and Denton's two same-named archives
by what is inside them), reconciles each file against the county's own control
totals, refuses to publish a county that fails, keeps that county's last good
artifact, stamps the parcels, rebuilds only the index slices that changed and
re-runs the launch gate. The exit status is the worst step's, so a failed week
shows in cron's mail and in `cli.py status`; the ledger
(`cad_local/.delinquency.json`) carries the same outcome for the Data page.
Denton's account-to-parcel crosswalk is rebuilt by hand from the county's full
roll when that changes (`platform/RUN.md`), not weekly.

## County deed records

The county clerks' bulk deliveries (each county's recording index and document images, mailed
back on a drive) go into one store on the host, `ACRE_DEEDS` in `deploy/.env`. Each delivery
lands as `$ACRE_DEEDS/<county>/<label>/` exactly as it came off the drive, with
`manifest.csv` (every file, its size and date) and `summary.json` (bytes, image and index
counts, the index files found) beside it.

This is the large part of the system: the indexes are small, but the images run to terabytes.
Harris alone is about 10 TB, Williamson's delivery needs an 8 TB drive, and most small
counties need 1–2 TB. Put `ACRE_DEEDS` on its own large disk (a mounted drive array or a NAS
share), not on the VM's 200 GB system disk. Moving the store later is a copy and a change
to `.env`. Nothing else names the path.

Before importing, inspect the drive and back it up on the office computer: `platform/docs/deed-drive-day-one.md` (Windows, `platform/deeds/Inspect-County-Drive.bat`). Then mount the backup copy (or the drive) on the host:

```bash
DEED_DRIVE=/media/drive docker compose -f deploy/docker-compose.yml --env-file deploy/.env run --rm deeds-import Loving --plan   # size it, copy nothing
DEED_DRIVE=/media/drive docker compose -f deploy/docker-compose.yml --env-file deploy/.env run --rm deeds-import Loving
DEED_DRIVE=/media/disc  docker compose -f deploy/docker-compose.yml --env-file deploy/.env run --rm deeds-import Loving --label 2026-11-update
```

The `deeds-import` service runs only when asked (compose profile `tools`); `up -d` does not
start it. It mounts the drive read-only and refuses to start if the store's disk cannot take
the whole delivery plus 2%. A re-run resumes: files already copied are skipped, and a file
interrupted mid-copy is never left looking complete. On a checkout without Docker the same
tool runs directly, `python3 platform/deeds/import_drive.py Loving /media/drive`, and stores
under `cad_local/deeds/` unless `ACRE_DEEDS` says otherwise.

## Backups

```bash
bash deploy/backup.sh /srv/acre/backups          # a consistent SQLite copy + the reports and the uploads; keeps thirty
```

Put it in cron at 03:00. The archive holds `reports/`, `requests/` (the verification
workflow's attachments) and `docs/` (the data room's documents) from the state volume;
the per-parcel caches (`aerials/`, `outlines/`, `geometry/`, `changes/`) are left out,
since the portal fetches them again on the next look.

```bash
bash deploy/restore.sh /srv/acre/backups/portal-20260912-0300.sqlite \
                       /srv/acre/backups/reports-20260912-0300.tgz
```

That stops `portal` and `monitor`, runs `deploy/restore.py` inside the image against
the `acre-state` volume, and starts them again. **Do not restore by hand with `cp`.**
The store runs in WAL mode, so its rows live in `portal.sqlite` *and*
`portal.sqlite-wal`: copy a backup over the first and leave the second in place, and
SQLite replays that stale log on the next open, so the rows you meant to roll back
come straight back and the restore silently un-restores itself. This was measured on
a real deployment run here — a project created after the backup survived its own
restore — which is why it is a script and not a paragraph. The script moves the store
and both sidecars aside together, checks the restored file with `pragma
integrity_check` before anything opens it, and prints what it holds. Nothing is
deleted: what it displaces goes to `/state/superseded/<stamp>/`, and the last line
says how to put it back.

A portal asked to stop (`docker compose stop`, or any SIGTERM) folds its log back
into the store on the way out, so after a clean stop the `.sqlite` file on disk is
the whole store. A portal that was *killed* has not, which is exactly the state the
script is built for.

## Proving a deployment before it carries a customer

```bash
python3 deploy/deploytest.py              # state under ./.deploytest, nothing else touched
```

Runs the portal with exactly the environment the image sets, against whatever
`ACRE_INDEX` points at, and measures six things: start-up timed the way the
container's `HEALTHCHECK` asks it, eight people searching at once on eight
different asks, a memo on a real Tier 1 parcel and its share link, a restart
under them, a backup taken while serving and restored, and the readiness gate
with the county mount taken away. It exits non-zero if any check fails.

It is in the repository because both defects fixed alongside `deploy/restore.sh`
were found by it and by nothing else — `/health` blocking behind the index
warm-up, and a restore a stale write-ahead log silently undid. Neither is
reachable from a unit test on a two-parcel fixture. Measured on the full
253-county index: start-up ready in 1.8 s, eight concurrent searches answered
in 13.4 s wall, a memo in 5.1 s.

## Upgrade

```bash
cd /srv/acre/Acre-AI && git pull && docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

The SQLite schema is created with `create table if not exists`; new tables
appear on start. The first start of a version from 2026-12-28 or later also
makes each table of an older store anew, once, so that no number is given twice
(`db._once`). Take a backup before it, and have twice the store's size free on
its disk: with less, the portal ends with "database or disk is full" at each
start until there is enough. No row is lost by it.
Refresh the data with `rsync` of `cad_local/` from the
build box after a pass; the portal picks up a rebuilt index on the next
search (the DuckDB view re-reads the Parquet files).

A browser needs no clearing: the page names each of its scripts but `app.js`
by the file's contents (`/static/records.js?v=…`), and a browser asks whether
one that it has kept is still the portal's before it uses it. Until 2026-12-27
it was told neither, and could draw the new portal's pages with last week's
scripts; an `app.js` from that time is told by what it lacks and fetched anew.

## Security notes

`platform/docs/portal-security.md` has the review. Still to do here: a
Content-Security-Policy once the inline script moves to a file; drop
`--no-sandbox` from the PDF print if the host allows Chromium's sandbox;
session revocation on password change.

## Outbound access the portal needs

Basemap tiles are the browser's request, not the server's. The server itself reaches out to eight fixed hosts. One is asked from the search box: finding a parcel by street address sends the typed line to the US Census Bureau's geocoder (`geocoding.geo.census.gov`) — without it an address answers "the geocoder did not answer" and a pair of coordinates still finds the parcel. The other seven are on the Site Intelligence page and the Assemble page, each asked once per site on the first look and cached: the aerial and the change comparison — `planetarycomputer.microsoft.com` (STAC search and the NAIP token) and `*.blob.core.windows.net` (the NAIP GeoTIFFs, read by byte range); the parcel outline and the assembly engine's outlines — `feature.geographic.texas.gov` (TxGIO's StratMap parcel service: one identify per site, an envelope query per cell for an assembly); the geometry measurement — `hazards.fema.gov` (the NFHL flood zones), `elevation.nationalmap.gov` (one 3DEP window) and `gis.rrc.texas.gov` (the Railroad Commission's pipelines); and the encumbrance layer — `hydro.nationalmap.gov` (the NHD reaches). Allow those, or accept "no aerial", "no outline", an unmeasured layer named on the geometry and an empty assembly on every site; nothing else changes, and `platform/docs/portal-security.md` says what each request carries. The build context is trimmed by `.dockerignore` — `cad_local/`, `contacts/`, `sources/`, the git history and the large offline inputs never reach the daemon or an image layer (the Dockerfile's own `rm -rf` runs after the copy and would not have taken them out of the layer); the portal suite checks the four names are listed. On a developer's checkout every cache and upload defaults to a directory under `cad_local/`; in the image the county mount is read-only, so the Dockerfile points each at the state volume — `ACRE_AERIALS=/state/aerials`, `ACRE_OUTLINES=/state/outlines`, `ACRE_GEOMETRY=/state/geometry`, `ACRE_CHANGES=/state/changes`, `ACRE_REQUEST_FILES=/state/requests`, `ACRE_DOCS=/state/docs` beside the store and the reports — and the portal suite checks that every path the portal writes is set there. The aerial and outline caches run to a few hundred kilobytes per parcel looked at. The verification workflow's attachments (utility letters, district emails, studies — up to 8 MB each) live under `ACRE_REQUEST_FILES` (default `cad_local/portal_requests`); back it up with the portal database, since the `request_files` rows point into it. The parcel geometry measurement reaches three more hosts on a site's first look — `hazards.fema.gov` (NFHL), `elevation.nationalmap.gov` (3DEP) and `gis.rrc.texas.gov` (pipelines) — and caches under `ACRE_GEOMETRY` (default `cad_local/geometry`); without them the card says which layer was not measured. The data room's documents live under `ACRE_DOCS` (default `cad_local/portal_docs`), up to 20 MB each; back it up with the portal database, whose `documents` rows point into it. `pdftotext` (poppler-utils) on the image improves the text read of PDFs pypdf cannot parse. The encumbrance layer reaches one more host, once per site on the first look at the layer — `hydro.nationalmap.gov` (the USGS NHD flowline service, for the drainage corridors) — and caches the reaches beside the geometry as `<apn>.streams.json`; without it the layer draws everything but the drainage strips and says the streams were not read. The year-to-year comparison reaches the same hosts as the aerial (the Planetary Computer's STAC and token endpoints, the NAIP blobs by byte range) — two windows per look — and caches the three-panel image and its meta under `ACRE_CHANGES` (default `cad_local/changes`), a few hundred kilobytes per parcel compared.
