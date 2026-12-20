# Running, deploying and rolling back

## Run it locally

```sh
# a throwaway portal database, the integration (for the property page) and the subsurface module on
export ACRE_PORTAL_DB=/tmp/ss/portal.sqlite3 ACRE_INTEGRATION=on ACRE_SUBSURFACE=on ACRE_DEMO_PASSWORD=<pick one>
python3 platform/portal/app.py --port 8411
# sign in at http://127.0.0.1:8411/ with the demo account the portal prints, then open
# http://127.0.0.1:8411/subsurface?pid=tx:48317:a346:bB:s70
```

Optional: `SUBSURFACE_BRAND`, `SUBSURFACE_TAGLINE` (the product's name and line), `SUBSURFACE_PLANS` (a comma list
of plans that have it). Nothing else is needed: the wells store, the drillers' reports and the map-service read for
Section 70 are in the repository.

## Demonstrate Martin County

1. Open the property page (`/property?uid=tx:48317:a346:bB:s70`): the tract, its accounts, the 13.1-acre difference.
2. Press "Explore underground": the 3D scene opens on the section.
3. Click a lateral under the section: its class, construction, checks, completion, production on its basis, tops.
4. "Section along this lateral"; colour by landing; then the timeline from 1983 to 2026.
5. Water: the reported intensity and the drillers' reports; Reports: the HTML report and its open questions.

## Add an area

```sh
python3 platform/subsurface/rrcgis.py --name <county>-<place> --lat <lat> --lon <lon> --miles 3
```

reads the survey polygons and drawn lines for the area (robots-checked, a handful of requests). A property opens
when a dossier for its survey unit exists (`data/records/<county>/dossiers`); any place opens by coordinates.

## Test it

```sh
python3 platform/subsurface/test_subsurface.py                 # the suite
pyright platform/subsurface                                      # types
ACRE_DEMO_PASSWORD=<same> node platform/subsurface/browser_check.js http://127.0.0.1:8411   # the browser
sh platform/checks.sh                                            # the whole gate (the suite is in it)
```

## Deploy and roll back

The module ships with the portal: seven tables, no migration, no service. With `ACRE_SUBSURFACE=on` the portal binds
the module, which creates `subsurface_surveys`, `subsurface_articles`, `subsurface_water_alerts`,
`subsurface_operator_watch`, `subsurface_notices`, `subsurface_screens` and `subsurface_stories` if they are missing
(additive; nothing else is touched). Roll back by unsetting the flag (the routes and the page disappear; nothing
else changes); to remove what the tables hold too, run `surveys.ROLLBACK`, `articles.ROLLBACK`, `alerts.ROLLBACK`,
`operators.ROLLBACK`, `notices.ROLLBACK`, `screen.ROLLBACK` or `stories.ROLLBACK` against the portal's database.
When the production, operator or wells store is rebuilt, run `python3 platform/subsurface/operators.py --build`
(about three minutes) so the operator profiles and the watchlist read the same months, then `python3
platform/subsurface/notices.py --db <portal database>` for each workspace's notices; a scheduler may run both, and
none is set up here. Notices use the portal's provider (`ACRE_INTEGRATION_NOTIFY`, outbox by default; a webhook
sends only with `ACRE_INTEGRATION_NOTIFY_LIVE=on`). The vendored three.js is served from `/vendor/three` like
MapLibre. This branch is not pushed: that waits on Ethan's go-ahead.
