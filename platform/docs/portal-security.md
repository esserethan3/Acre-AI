# Portal security review — 6 September 2026

The customer portal (`platform/portal`) reviewed for what a buyer's security
questionnaire asks first, with Pyright's type findings as a second input.
Findings and what was done about each; the portal suite pins every fix.

| # | Finding | Fix |
|---|---|---|
| 1 | The session cookie was HttpOnly and SameSite=Lax but never `Secure` | `Secure` when the request is HTTPS (or `X-Forwarded-Proto: https` behind a proxy), or `ACRE_COOKIE_SECURE=1` |
| 2 | No sign-in throttling | five bad passwords in ten minutes lock the email for ten; twenty lock the client address (an office shares one) |
| 3 | A temporary password was enforced only by the front end | the server refuses everything but `/api/me`, `/api/password` and `/api/logout` until it is changed |
| 4 | Any content type was parsed as JSON, so a cross-site `text/plain` form post reached the handlers (Lax cookies already withheld the session; defence in depth) | only `application/json` bodies are read |
| 5 | An external consultant could run the statewide search, list every saved search, alert and report in the workspace, and read the team | search, team and the API keys are closed to the role; saved searches, alerts and reports are scoped to the consultant's projects; the workspace endpoint returns the name only |
| 6 | CSV and Excel exports carried user text verbatim, so a note starting `=` would execute as a formula in Excel | cells starting `= + - @ TAB CR` are quoted |
| 7 | No security response headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`; `Cache-Control: no-store` on `/api/*` |
| 8 | A markdown share link dereferenced a workspace row that could be absent | 404 |

What was checked and left as it is:

- **SQL.** The portal's own store uses parameter binding throughout; column names in dynamic updates come from fixed tuples. The funnel's DuckDB SQL is built from parsed numbers, county names from the fixed county list (quotes escaped) and bounding boxes — the sentence itself never enters SQL.
- **HTML.** The single-page app escapes every value it renders; the memo builder escapes every field; share pages serve HTML generated server-side from index data and the workspace name.
- **Secrets.** Passwords are scrypt (n=2^14) with a per-user salt; API keys are stored as SHA-256 and shown once; session tokens are 32 random bytes with a 14-day expiry; share tokens are 12 random bytes.
- **Licensed data.** Owner names, mailing addresses, situs and legal descriptions are not in the index the portal reads and are not served; the portal's store, reports and the index live under `cad_local/`, which is gitignored.
- **PDF.** Headless Chromium prints a file the server wrote; no user path reaches it. `--no-sandbox` is the container trade-off and should be dropped where the host allows the sandbox.

Done since, on the same day: the page's script and styles moved to files (`static/app.js`, `static/app.css`) and every HTML response carries a Content-Security-Policy — scripts from this origin only, styles inline (the page and the memo set them in markup), MapLibre's basemap and glyph hosts named, `frame-ancestors 'self'`, `object-src 'none'` — verified in headless Chromium with zero violations across sign-in, search, the site page and the map; a password change ends the user's other sessions and an admin reset ends all of them; `ACRE_CHROME_SANDBOX=1` keeps Chromium's sandbox for the PDF where the host allows user namespaces; HTTPS termination and HSTS are in `deploy/Caddyfile`.

Still to do before a public deployment: an audit-log export, and the `claude-security` plugin's own scan once a session with dynamic workflows is available (its pipeline could not run here).

Tooling: `pyrightconfig.json` makes the Python language server resolve the `platform/bulk`, `platform/etl` and `platform/portal` imports; CI runs Pyright over the portal and the engines. The `claude-security` and `security-guidance` plugins from the official marketplace are installed for the next session's review passes.

## SAST sweep, 2026-09-07

Run with the `security-auditor` skill's ladder: bandit 1.8 over the portal, the engines and every intake pass; semgrep 1.176 with the `p/python`, `p/owasp-top-ten` and `p/secrets` packs over the portal and engines (11 files scanned); pip-audit over both pin sets (`requirements.txt`, 17 packages; `requirements-optional.txt`, 29). gitleaks and trivy are not on the box; the secret scan is semgrep's pack plus a grep for key-shaped literals across the tree.

| Tool | Raw | Real | Disposition |
|---|---|---|---|
| pip-audit | 0 | 0 | no known vulnerability in either pin set |
| semgrep | 0 | 0 | — |
| bandit B608 (string-built SQL) | 16 | 0, one hardened | the portal's twelve build column names from constant tuples with every value bound; the funnel's `where_sql` writes numbers parsed from the search sentence into DuckDB — parse() only ever yields numbers, but `where_sql` now coerces every numeric term to a float and rejects anything else (`criteria._numeric_profile`), with a test that a term like `"1) or 1=1 --"` is refused before it reaches SQL |
| bandit B310 (urlopen scheme) | 50 | 0 | every URL is a constant in the layer builders and passes; none takes a URL from a request |
| bandit B105 (hardcoded password) | 2 | 0 | a `"pass"` calibration bucket and a `token_value` counter |
| bandit B311 (random) | 5 | 0 | seeded sampling in the spot-check, the calibration packet and the sensitivity run; nothing security-relevant (sessions and API keys use `secrets`) |
| bandit B101 (assert) | 2 | 1 fixed | the roster assert is a build-time check; the memo's worksheet assert (stripped under `-O`) is now an explicit branch |
| bandit B110/B112 (swallowed exceptions) | 16 | 0 | per-feature loops in the intake passes that count and continue; the driver reports the counts |
| bandit B603/B607/B404 (subprocess) | 32 | 0 | argument lists, no shell, to the platform's own scripts and to curl/tesseract/chromium |

Nothing in the sweep reached the portal's request path. The one change it produced is the numeric coercion in the funnel, which closes the door for any future caller that hands `where_sql` a profile it did not parse itself.

## Accessibility audit, 2026-09-07

Run with the `accessibility-checker` skill: axe-core 4.13 (WCAG 2.0/2.1/2.2 A and AA rules plus best practice) injected into headless Chromium against a local portal, over thirteen views — sign-in, home, a search, the map, a site page, projects, a project's pipeline board, saved searches, sites, reports, alerts, data, team, settings — after each view had rendered; then keyboard checks by hand.

| Finding | Criterion | What was done |
|---|---|---|
| The muted grey (`--mute`) read 3.5:1 on the page ground: labels, hints, the sign-in copy, twenty nodes | 1.4.3 | `--mute` is now #5f6d78 (5.2:1 on the ground, 5.6:1 on white); the dark-theme grey lifted to #96a6b0 |
| The amber INVESTIGATE pill: white on #b7791f, 3.0:1 at 11 px | 1.4.3 | `--inv` is #8f5e14 (5.4:1); the map's circle colour follows |
| Seven selects and three inputs with no accessible name: the map's project picker, export formats, target use, stage, stage filter, role, the invite role, the workspace settings | 4.1.2, 1.3.1 | `aria-label` on the selects that have no visible text; a `labelControls` pass after every view render ties each `<label>` to the control that follows it, so the views' existing labels name their inputs |
| No landmark or skip link on the sign-in page; the shell had no way past the rail | 2.4.1, 1.3.1 | the sign-in card is a `<main>`; a "Skip to content" link is the first focusable thing in the shell and lands on the view |
| Route changes left focus nowhere; every view had the same title | 2.4.3, 2.4.2 | after each route the view container takes focus (`tabindex="-1"`); the document title names the view |
| Focus visible only on inputs | 2.4.7 | a 2 px ring on every focusable element under `:focus-visible` |
| The pipeline board scrolled sideways with no keyboard reach; its columns were `h4` under an `h1`; the breadcrumb link was told apart by colour alone; blank "actions" table headers; the toast was outside every landmark | 2.1.1, 1.3.1, 1.4.1 | the board is focusable and named; the columns are `h2`; the link is underlined; the headers carry a visually hidden "Actions"; the toast is a polite live region; the basemap attribution link is underlined |

**A functional bug the audit turned up.** The saved-searches page rendered "[object Object]": the `GET /api/searches` decorator had slipped onto a helper function when the external-consultant scoping was added, so the route answered 422. The decorator is back on the handler, a test covers the listing, and a view that throws now prints the message rather than the object.

After the fixes axe reports **no violations on any of the thirteen views**. Automated rules catch about a third of what matters, so the three items it cannot see were done by hand afterwards: the site page read by ear, the memo PDF's tagging, and the map.

**The map's non-visual equivalent.** The map is a canvas, and a canvas says nothing to a screen reader. Under it the Map view now carries a section, "What the map shows": a polite live region that describes the view in words (centre, zoom, miles across, how many parcels of an acre or more the tiles are drawing), a table of the plotted sites (the search's Tier 1 and qualified rows and the chosen project's sites, each linked to its site page), a table of the parcels in view (the fifty largest, read back from the parcel layer itself with `queryRenderedFeatures`, with acreage, city or ETJ, nearest line, exit distance, floodplain share, tenure floor and special appraisal, each linked to its site page), and a "Go to county" picker that fits the map to any of the 254 counties from the keyboard. The description re-reads on every settled move, and says when the tiles are keeping only the largest parcels (below zoom 11) and when the parcel layer is switched off. Verified headlessly: picking Travis lists 2,766 parcels of an acre or more and the fifty largest in a table; two presses of the zoom-in button re-describe the view at 20 miles across with 1,181 parcels.

**The site page read by ear, 2026-09-07.** The Site Intelligence page's accessibility tree (Playwright's `aria_snapshot`, the tree a screen reader walks) was read top to bottom on a real parcel. Fixed: the six score tiles announced as one run of numbers — each is now a named group ("power 69 of 100, weight 30%, 80% of inputs measured") with its digits hidden from the reader; the tier tags ran into their facts ("Verified fact345 kV…") — a spoken separator sits between them; the overview's label/value grid read as one text run — the pairs carry term and definition roles; an empty paragraph under Price; the overview printed the passes' "NONE" sentinel for the sewer CCN and the district and rounded the tenure floor to 8 where the fact says 7; the overview read a field that does not exist (`parcel.aquifer`) and so said "outside every major aquifer" under a parcel the water read puts on the Trinity. Two engine wordings surfaced the same way: "Ask NONE about permitted production" where there is no groundwater district, and "substation 4.7 mi away (UNKNOWN304320)" from HIFLD's placeholder name; and the transportation read called the freight-terminal layer unrun where it had run and found nothing within 100 miles. All fixed; the page now announces no NONE, no UNKNOWN and no empty paragraph.

**The memo PDF's tagging, 2026-09-07.** A memo printed through the portal's route (Chromium headless, seven pages for a Williamson data-center site) was opened with pypdf: it carries a structure tree — one Document, one H1, sixteen H2, eleven Table with TH and TD cells, eight L with LI items, P and Div — `/MarkInfo /Marked true`, the memo's title as document metadata, and now `/Lang en` (the template's `<html>` carried no language; it does). Nothing else was needed: this Chromium writes tagged PDFs by default. Not done: a reading-order check of the two-column overview in a PDF reader with a screen reader, and alternative text for the score bars, which are decorative.

## Outbound requests from the portal

The portal makes two kinds of outbound request. The outline (`outline.py`) asks TxGIO's StratMap parcel map service (`feature.geographic.texas.gov`, a fixed host) to identify the polygon under a parcel's centroid; the answer carries the owner's name and addresses, which are read past — only the id, the areas, the tax year, the source district and the rings are cached under `ACRE_OUTLINES`. The aerial (`aerial.py`) asks the Planetary Computer's STAC for the newest NAIP scene at a parcel's centroid, asks its token endpoint for a short-lived SAS token, and reads one window of the scene from the blob host the STAC names. The three hosts are fixed in the module; the blob host is checked against `.blob.core.windows.net` before it is opened; nothing the caller sends — county, account, coordinates — becomes a URL, and the coordinates come from the index, not the request. The result is cached on disk under `ACRE_AERIALS` (paths sanitised to letters, digits, dash, underscore and dot), and a failure of any kind is "no aerial", never an error page. The deployment's egress rules must allow the two `planetarycomputer.microsoft.com` endpoints, `*.blob.core.windows.net` and `feature.geographic.texas.gov`; without them every site says "no aerial" or "no outline" and nothing else changes.

The parcel geometry measurement (`geometry.py`) adds three fixed hosts the intake passes already use, asked once per site on the first look with the outline's bounding box and nothing from the request: FEMA's NFHL query (`hazards.fema.gov`), the USGS 3DEP image service (`elevation.nationalmap.gov`, one window a few hundred pixels across, written to a temporary file under the cache directory and removed), and the Railroad Commission's pipeline layer (`gis.rrc.texas.gov`). A host that does not answer leaves its layer unmeasured and named; nothing is subtracted for it and the answer is not cached. The encumbrance layer (`encumbrances.py`) adds one more fixed host, the USGS NHD flowline service (`hydro.nationalmap.gov`), asked once per site with the outline's bounding box padded by 200 m and nothing from the request; the reaches are cached beside the geometry. The layer's title side reads only the data room's stored findings for the caller's own workspace (`_doc_rows`), by key and label — no excerpt reaches the layer, the payload, the memo or the map. The change comparison (`changes.py`) reaches the aerial's hosts only, with the parcel's centroid and window and, from the request, two four-digit years validated before use (any other pair is a 400; a pair the archive does not hold falls back to the default); the image it writes is rendered here from pixel arrays, never a fetched file served back.

## Uploads: the data room and the verification workflow's attachments

The data room (`diligence.py`, `platform/docs/data-room.md`) takes documents the same way — JSON `{kind, name, content_b64}` from an admin or analyst of the workspace, 20 MB, the name reduced to a safe last segment — and stores them under `ACRE_DOCS/<workspace>/<county>/<apn>/`. Each file is read once for its text with pypdf, `pdftotext` (a subprocess on the file path only, 60-second timeout), a `.docx`'s XML or a plain read; the text is matched against fixed regular expressions and only the findings and a 160-character excerpt each are kept in the database. Nothing is rendered, executed or followed; downloads are `application/octet-stream` attachments. A finding's excerpt can contain a name from a title document; excerpts stay in the workspace's room and never reach the memo, the site payload's summary or an alert's text (which carry labels only).

### The verification workflow's attachments

The verification workflow (`verify.py`, `platform/docs/verification.md`) is the portal's only upload. An attachment arrives as JSON (`{name, content_b64}`) on `POST /api/requests/{id}/files`, from an admin or analyst of the request's own workspace; the base64 is validated, the decoded size is capped at 8 MB, and the file is written under `ACRE_REQUEST_FILES/<workspace>/<request>/<timestamp>-<name>` with the name reduced to its last path segment and to letters, digits, dash, dot, underscore and space, leading dots stripped — so `../x` cannot leave the folder and a name cannot be a path. Downloads are served as `application/octet-stream` attachments to members of the workspace, never inline, so a browser does not render an uploaded HTML or SVG. The content is never parsed by the portal. A recipient's name, the response text and who answered stay in the workspace's tables; the site payload and the memo carry the authority, the status, the date and the structured answer only.
