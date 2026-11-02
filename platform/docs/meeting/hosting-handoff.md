# Hosting handoff — what a hosted meeting instance needs (not deployed)

Nothing is deployed. Hosting is a billable choice for whoever owns the account, and it has not been made
(`gap-register.md` A2, A3). This note says what to provision and in what order. The full procedure is
`platform/docs/deploy.md` (one VM, Docker, Caddy for HTTPS, a nightly backup).

## What the portal reads

Sizes measured on 2026-09-23 in the build container.

| Item | Size | Needed for | In git? |
|---|---:|---|---|
| repository (code, `data/overlays`, `data/agriculture/cdl`, other `data/` stores) | ~3.3 GB of `data/` | everything | yes |
| `data/water/` | 1.5 GB | the water rows | yes |
| `cad_local/index/` (one Parquet per county + `.meta.json`) | 2.5 GB | search, the site page, compare | **no** — copy it |
| `cad_local/<County>.json` county files, value screens, outlines | ~18 GB | the memo's price card, cropland summaries on drawn outlines, future passes | **no** — copy it |
| `cad_local/.portal_bootstrap.json`, the portal database | small | sign-in | **no** — never copy it to a host; create fresh credentials there |

Machine: `deploy.md` says 4 vCPU, 16 GB RAM, 200 GB disk. The launch gate treats < 2 GB free as critical.

## Order

1. Provision the VM (the account owner's decision and bill). Point DNS at it.
2. `git clone` this branch at the release commit named in `release-manifest.md`.
3. Copy `cad_local/index/` and the county files with `rsync` from the build machine. Check the index's
   `.meta.json` checksum against the one the release manifest records. A clean git tree does not prove the
   data arrived.
4. `docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build`.
5. Create the workspace with `app.py --create-workspace …`. The first-run sign-in is written to the portal
   log. Read it there; do not paste it into chat, email or the fallback pack.
6. Run `/health` until `"parcel_ready":true`, then the warm-up in `runbook.md` §1, then the rehearsal in §8.

## Rules that do not change for a host

- Credentials are created on the host through the portal's own flow. The local bootstrap file stays local.
- No private data goes into a public static directory:
  - the county files hold owner names and legal descriptions, and are served by no route;
  - `platform/app/leads_*.geojson*` are git-ignored and are not published.
- Share links are per-workspace tokens an admin can revoke. Hosting does not change that.
- Hosted credentials, TLS certificates and backups are a deployment concern. This release does not settle them.

## If there is no host by the meeting

Run the portal locally on the presenter's machine (`runbook.md` §1). If that fails, use the offline fallback
pack under `fallback/` (PDF memos, comparison memo, CSV, GeoJSON).
