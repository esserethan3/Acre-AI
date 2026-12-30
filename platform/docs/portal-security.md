# Portal security review — 6 September 2026

The customer portal (`platform/portal`) reviewed for what a buyer's security
questionnaire asks first, with Pyright's type findings as a second input.
Findings and what was done about each; the portal suite pins every fix.

| # | Finding | Fix |
|---|---|---|
| 1 | The session cookie was HttpOnly and SameSite=Lax but never `Secure` | `Secure` when the request is HTTPS (or `X-Forwarded-Proto: https` behind a proxy), or `ACRE_COOKIE_SECURE=1` |
| 2 | No sign-in throttling | five bad passwords in ten minutes lock the email for ten; twenty lock the client address (an office shares one) — behind a proxy the address is the *last* entry of `X-Forwarded-For`, the one the proxy appended, so a forged first entry cannot pick a fresh address per twenty attempts |
| 3 | A temporary password was enforced only by the front end | the server refuses everything but `/api/me`, `/api/password` and `/api/logout` until it is changed |
| 4 | Any content type was parsed as JSON, so a cross-site `text/plain` form post reached the handlers (Lax cookies already withheld the session; defence in depth) | only `application/json` bodies are read |
| 5 | An external consultant could run the statewide search, list every saved search, alert and report in the workspace, and read the team | search, team and the API keys are closed to the role; saved searches, alerts and reports are scoped to the consultant's projects; the workspace endpoint returns the name only (the routes of a tract were missed until 2026-12-28: *What an outside consultant is told*, below) |
| 6 | CSV and Excel exports carried user text verbatim, so a note starting `=` would execute as a formula in Excel | cells starting `= + - @ TAB CR` are quoted |
| 7 | No security response headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: strict-origin-when-cross-origin`; `Cache-Control: no-store` on `/api/*` |
| 8 | A markdown share link dereferenced a workspace row that could be absent | 404 |

What was checked and left as it is:

- **SQL.** The portal's own store uses parameter binding throughout; column names in dynamic updates come from fixed tuples. The funnel's DuckDB SQL is built from parsed numbers, county names from the fixed county list (quotes escaped) and bounding boxes — the sentence itself never enters SQL.
- **HTML.** The single-page app escapes every value it renders; the memo builder escapes every field; share pages serve HTML generated server-side from index data and the workspace name.
- **Bodies.** A JSON body's fields are read through one coercion at the route (`_s` for text, `_ids` for a list of ids, `_limit` for a count, `_fnum` for a number), so a wrong type from a client — a number for a name, a list for a sentence, an object for an account, a null for a required field, a twenty-thousand-character name, a body that is not JSON — is a 400 with a reason and never a 500; a sweep of 528 malformed calls over the write routes on a live portal found fourteen that answered 500 and the suite now sends the same bodies to every write route on each run.
- **Secrets.** Passwords are scrypt (n=2^14) with a per-user salt, and each person can add a second factor (`totp.py`; `/api/2fa/setup`, `/enable`, `/disable`) — a six-digit TOTP code (RFC 6238 on the standard library: SHA-1, thirty-second steps, one step of drift either side) asked after the password, its secret stored with the user and never sent back after setup, each code's counter kept so a code signs in once, a wrong code counted against the sign-in throttle, turned off with the password and reset for a locked-out colleague by an admin from the Team page (`reset_2fa`); an admin whose own factor is on can require it of the whole workspace (`require_2fa`), after which a person without one reaches their session, the password change, the Settings read and the setup routes and nothing else until they set it up — bearer keys are not people and are unaffected; API keys are stored as SHA-256 and shown once, and carry a scope — write (an analyst of the workspace) or read (a viewer: every write refused); a person's calendar-feed link (`/cal/{link}.ics`, read by a calendar app under the link alone) is 24 random bytes kept as its SHA-256 with the person, shown once, ended by a new one or its removal (`POST` / `DELETE /api/calendar`) and gone with the person, and carries deadlines only — never a contact, an owner or a letter; session tokens are 32 random bytes with a 14-day expiry, and each person sees where they are signed in (`GET /api/sessions`: the device as a short label read off the user agent, the address the proxy appended, when it was opened and last used, this one marked), ends one (`DELETE /api/sessions/{id}`) or every other one (`POST /api/sessions/end_others`) from Settings, and an admin signs a colleague out of every device from the Team page (`sign_out`), each with an activity line; share tokens are 12 random bytes, and a share link is revoked by an admin or analyst of its workspace (`DELETE /api/reports/{id}`: the row and the HTML, markdown and PDF go; the token answers 404 from then on).
- **Licensed data.** Owner names, mailing addresses, situs and legal descriptions are not in the index the portal reads and are not served; the portal's store, reports and the index live under `cad_local/`, which is gitignored.
- **PDF.** Headless Chromium prints a file the server wrote; no user path reaches it. `--no-sandbox` is the container trade-off and should be dropped where the host allows the sandbox.

Done since, on the same day: the page's script and styles moved to files (`static/app.js`, `static/app.css`) and every HTML response carries a Content-Security-Policy — scripts from this origin only, styles inline (the page and the memo set them in markup), MapLibre's basemap and glyph hosts named, `frame-ancestors 'self'`, `object-src 'none'` — verified in headless Chromium with zero violations across sign-in, search, the site page and the map; a password change ends the user's other sessions and an admin reset ends all of them; `ACRE_CHROME_SANDBOX=1` keeps Chromium's sandbox for the PDF where the host allows user namespaces; HTTPS termination and HSTS are in `deploy/Caddyfile`; the sessions table holds each cookie's SHA-256 rather than the cookie (sessions written before that are hashed in place on the next start), so a copy of the store — a backup, a stray file — signs nobody in.

The audit log — every activity line the portal writes: sign-ins, invitations, role changes, stage moves, exports, share links revoked, sessions ended — is read on the Team page by any signed-in member of the workspace, filtered by a window of days, a person and a word (`GET /api/activity?from=&to=&user=&q=&limit=&offset=`), and exported as CSV by an admin (`format=csv`, the same formula-safe cells as every export; the export is itself a line in the log); an external consultant and a bearer key are refused it.

Still to do before a public deployment: the `claude-security` plugin's own scan once a session with dynamic workflows is available (its pipeline could not run here).

Tooling: `pyrightconfig.json` makes the Python language server resolve the `platform/bulk`, `platform/etl` and `platform/portal` imports; CI runs Pyright over every module of the program, held to a list of the files not yet clean that may only shrink (`platform/pyright.sh`, which runs `platform/qa/type_ratchet.py`; since 2026-11-10). The `claude-security` and `security-guidance` plugins from the official marketplace are installed for the next session's review passes.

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

Finding a parcel by address (`locate.py`; `GET /api/locate`, `/api/v1/locate`) sends one request to the US Census Bureau's public geocoder (`geocoding.geo.census.gov`) carrying the typed address line, cut to 200 characters, and nothing else — no workspace, no account, no coordinates of any parcel; a pair of coordinates is read here and sends nothing. The answer is matched to the index's own outlines and centroids on this box; the reply marks the tract that the point lies on and gives no corner of its outline. The portal makes two kinds of outbound request. The outline (`outline.py`) asks TxGIO's StratMap parcel map service (`feature.geographic.texas.gov`, a fixed host) to identify the polygon under a parcel's centroid; the answer carries the owner's name and addresses, which are read past — only the id, the areas, the tax year, the source district and the rings are cached under `ACRE_OUTLINES`. The aerial (`aerial.py`) asks the Planetary Computer's STAC for the newest NAIP scene at a parcel's centroid, asks its token endpoint for a short-lived SAS token, and reads one window of the scene from the blob host the STAC names. The three hosts are fixed in the module; the blob host is checked against `.blob.core.windows.net` before it is opened; nothing the caller sends — county, account, coordinates — becomes a URL, and the coordinates come from the index, not the request. The result is cached on disk under `ACRE_AERIALS` (paths sanitised to letters, digits, dash, underscore and dot), and a failure of any kind is "no aerial", never an error page. The deployment's egress rules must allow the two `planetarycomputer.microsoft.com` endpoints, `*.blob.core.windows.net` and `feature.geographic.texas.gov`; without them every site says "no aerial" or "no outline" and nothing else changes.

The parcel geometry measurement (`geometry.py`) adds three fixed hosts the intake passes already use, asked once per site on the first look with the outline's bounding box and nothing from the request: FEMA's NFHL query (`hazards.fema.gov`), the USGS 3DEP image service (`elevation.nationalmap.gov`, one window a few hundred pixels across, written to a temporary file under the cache directory and removed), and the Railroad Commission's pipeline layer (`gis.rrc.texas.gov`). A host that does not answer leaves its layer unmeasured and named; nothing is subtracted for it and the answer is not cached. The encumbrance layer (`encumbrances.py`) adds one more fixed host, the USGS NHD flowline service (`hydro.nationalmap.gov`), asked once per site with the outline's bounding box padded by 200 m and nothing from the request; the reaches are cached beside the geometry. The layer's title side reads only the data room's stored findings for the caller's own workspace (`_doc_rows`), by key and label — no excerpt reaches the layer, the payload, the memo or the map. The change comparison (`changes.py`) reaches the aerial's hosts only, with the parcel's centroid and window and, from the request, two four-digit years validated before use (any other pair is a 400; a pair the archive does not hold falls back to the default); the image it writes is rendered here from pixel arrays, never a fetched file served back. Market facts (`/api/site/{county}/{apn}/market`, `/api/market/import`) are numbers and short text: the price, the acres, the miles and the per-acre figure are parsed as numbers and refused otherwise, a sale's date must be a date, the source and licence are cut to 200 characters, a CSV import is 5 MB at most and read by the standard library's csv module through the same parser the command-line importer uses, and every row lands in the caller's own workspace — a licence granted to one customer never shows to another. Nothing in a market fact is executed, rendered or followed. The acquisition CRM (`offers.py`; `/api/site/{county}/{apn}/acquisition`, `/contacts`, `/offers`, `/comms`, `/tasks`) is the one place the portal writes a person's name, email, phone or address — a workspace's own contacts on its own deal. Every field is cut to a fixed length and stored as text; nothing is rendered as markup, sent anywhere or followed. The `contacts` table is read by these routes alone, always for the caller's workspace, and never joined to the index, the site payload, the memo, an export or a tile: the site payload carries `offers.summary` (prices, dates, counts) and the memo the same rounds table. Admins and analysts write, viewers read, and an external consultant is refused the negotiation with a 403 — the pipeline stage is what they see. An offer's letter is the workspace's own text, edited in the drawer, stored with the offer and served back as a text download to the same workspace. A parent offer, a contact and an assignee are checked against the workspace before they are referenced; a price is a number above zero; a date is `YYYY-MM-DD` or an epoch; a status moves only along the declared transitions; a stage change the deal implies moves the pipeline forward only and never off a rejected or closed site. The research agent (`research.py`; `/api/site/{county}/{apn}/research`, `/investigate`, `/api/research/{id}`) reads the site payload the caller already sees and the caller's own requests, documents and plan rows; it drafts letters through the same helper the Verification card uses and stores an answer and a source as text cut to a fixed length — nothing in a question, an answer or a source is rendered as markup, sent anywhere or followed, and a question's state moves only along the declared transitions. The knowledge network (`knowledge.py`; `/api/knowledge`, `/api/knowledge/export`, `/api/site/{county}/{apn}/knowledge.json`) reads the caller's own workspace's records and renders nothing from them as markup; its export is the same formula-safe CSV writer the other exports use. The pooled view is opt-in per workspace (`share_knowledge`, an admin's setting), is built only from the workspaces that share and is served only to them, and carries aggregates alone — counts, medians and ranges at three entries or more per authority and per county, with the parcel count, every reason's text, a price kind or a finding under three, one deal's price and every workspace's identity left out; a workspace that turns sharing off leaves the pool on the next read. A viewer reads the network, an external consultant is refused it, and only admins and analysts export. The workspace export (`wsexport.py`; `GET /api/workspace/export`) is for an admin signed in to the portal — a bearer key is refused — and writes every table the workspace owns through the same formula-safe writer from an explicit column list per table: no password hash or salt, no session, no webhook secret, no key hash, no server path, no document excerpt, no offer letter (each is addressed to its contact) and no row of `contacts`, so an owner's name and address stay in the portal by the rule that keeps them out of every export; the README inside the zip lists what was left out, and the export is logged.

Webhooks (`hooks.py`; `/api/webhooks`, `platform/docs/webhooks.md`) are the one outbound request whose host the customer chooses, so they carry their own rules: an admin of the workspace registers the URL; it must be `https`, must not carry credentials, and its host must not resolve to a loopback, private, link-local, multicast or reserved address (`check_url`, run when the URL is added and when it is changed; `ACRE_HOOK_ALLOW_LOCAL=1` admits plain http and a loopback host for a development receiver and the suite, every other private or link-local address staying refused, and is never set in production; the rules run again on every delivery — the name is resolved at send time, every address it returns is held to them, and the connection is made to that address with the hostname in the Host header and the TLS handshake, so a DNS answer that changes after the check cannot turn a delivery inside (DNS rebinding), and no egress proxy is consulted). Each delivery is a POST of the alert's own text and data — county, account, readiness, verdict, a document id, a due date; never a licensed field or an owner — signed `t=…,v1=HMAC-SHA256(secret, "t.body")` so a receiver can verify the sender and refuse a replay; redirects are never followed, the response body is never read, a delivery times out in ten seconds, and a failure is retried twice before it is marked failed. Ten failed deliveries in a row pause the endpoint. The secret is generated here (`whsec_` + 24 random bytes), shown once, stored as written because the portal signs with it, and rotated on demand; the endpoints, their secrets and their delivery log are read by the admin routes alone, for the caller's own workspace. A bearer key cannot manage endpoints.

## Uploads: the data room and the verification workflow's attachments

The data room (`diligence.py`, `platform/docs/data-room.md`) takes documents the same way — JSON `{kind, name, content_b64}` from an admin or analyst of the workspace, 20 MB, the name reduced to a safe last segment — and stores them under `ACRE_DOCS/<workspace>/<county>/<apn>/`. Each file is read once for its text with pypdf, `pdftotext` (a subprocess on the file path only, 60-second timeout), a `.docx`'s XML or a plain read; the text is matched against fixed regular expressions and only the findings, a 160-character excerpt each, and for what a paper names without its being so a sentence each (480 characters at most) are kept in the database. Nothing is rendered, executed or followed; downloads are `application/octet-stream` attachments. An excerpt or a sentence can contain a name from a title document; both stay in the workspace's room and never reach the memo, the site payload's summary, the workspace's export or an alert's text (which carry labels only).

### The verification workflow's attachments

The verification workflow (`verify.py`, `platform/docs/verification.md`) is the portal's only upload. An attachment arrives as JSON (`{name, content_b64}`) on `POST /api/requests/{id}/files`, from an admin or analyst of the request's own workspace; the base64 is validated, the decoded size is capped at 8 MB, and the file is written under `ACRE_REQUEST_FILES/<workspace>/<request>/<timestamp>-<name>` with the name reduced to its last path segment and to letters, digits, dash, dot, underscore and space, leading dots stripped — so `../x` cannot leave the folder and a name cannot be a path. Downloads are served as `application/octet-stream` attachments to members of the workspace, never inline, so a browser does not render an uploaded HTML or SVG. The content is never parsed by the portal. A recipient's name, the response text and who answered stay in the workspace's tables; the site payload and the memo carry the authority, the status, the date and the structured answer only.

## Tenant isolation, 2026-09-12

Two customers on one deployment. A project id, a site id and a saved-search id
are small consecutive integers, so the only thing between customer A and
customer B's pipeline is a check that the id belongs to the signed-in
customer. Every `/api/projects/{pid}` route ran that check on its path id from
the day it was written. **The routes that took an id in the request BODY did
not.**

What a customer with a valid session could reach by posting an id they did not
own:

| Route | Body field | What came back |
|---|---|---|
| `POST /api/search` | `project_id` | which of the searched parcels are in that project's pipeline, and the stage of each |
| `POST /api/reports` | `project_id` | the project's name, description and target rendered into a memo under a share token |
| `POST /api/reports` | `site_id` | the same, reached through the site — and a `reports` row and a `site_events` row **written onto the other customer's site** |
| `POST /api/searches` | `project_id` | a saved search of their own permanently bound to the other customer's project, re-leaking its stages on every run |
| `POST /api/team` | `project_id` | a new external user made a member of the other customer's project |

Read routes were never the hole. `/api/projects/{pid}`, `/api/sites/{sid}`,
the pipeline memo, the rescore and the export all scoped correctly; so did
every write on a site's own route. The hole was exactly the set of routes that
accepted an id as data rather than as a path.

**The fix** is two helpers next to `project_for`, and every body-supplied id
now goes through one of them (one was missed until 2026-12-28, on the route that
changes a saved search: the next section):

- `client_project_id(u, value)` — type-checks, then `project_for`, which
  answers **404** for a project in another workspace. A 404 and not a 403:
  whether a given id exists in someone else's account is itself information,
  so an id that exists elsewhere and an id that exists nowhere answer
  identically.
- `client_site(u, value)` — resolves the site **within the signed-in
  workspace only**, then applies the same project-membership rule an external
  consultant meets on the site's own route.

`run_search` also scopes its pipeline read by workspace now, so a future
caller that forgets the helper still cannot cross accounts. Two locks on one
door, because the first was missing for the life of the route.

`platform/portal/test_portal.py` proves it from A's session against B's real
ids, read out of the database rather than guessed: 25 assertions covering
every route in the table, that B's rows are unchanged after each attempt, that
no report or event was written onto B's site, that B still reads B's own data,
and that A's own project id still works everywhere it did before.

**Verified failing before the fix**: run the new tests against the previous
`app.py` and ten of them fail, `/api/reports` with B's `site_id` returning 200
with the memo rendered.

## What an outside consultant is told, 2026-12-28

Inside one customer's account stands a second wall. An outside consultant (the
role `external`) is asked onto a project and "reads and annotates only the
projects they are on". The routes that take a project, a site or a saved
search have held to that since finding 5 above, but for a site in no project and
a project that is archived. **The routes of a tract, which take a county and an
account number, never asked whose tract it was**, and what
the client had offered, which the offers' own routes refuse a consultant, stood
in nine other answers.

Measured on made-up data, with a word of its own in every row: 26 of the
portal's 99 GET routes told a consultant who is on no project at all something
that was the client's own.

| Route | What came back |
|---|---|
| `/api/site/{county}/{apn}` (and under `/api/v1`), its `text`, `evidence.json`, `values.json`, `underwrite.json`, `timeline.json` | the stage and its reason, each offer and counter with its price, the deadlines, the verified answers, the asking price and the comparables with their sources, the newest saved model |
| `…/requests`, `/api/requests/{id}/letter` and `/files/{id}`, `…/research` | each letter, the answer to it and what was attached, each question and what was found |
| `…/documents`, `/api/documents/{id}`, `encumbrances.json`, `…/models`, `…/market` | the papers in the data room, whole, and what the title commitment excepts; the investment models with the offer they were run on; the prices |
| `/api/records/tract/…/notes` and the runsheet's file, `/api/records/searches`, an archive document's `reviews`, `/api/sites/{id}` of a site in no project | the notes on the runsheet, colleagues' searches of the records desk, their corrections, the site with its history |
| `/api/me`, `scenarios.json`, `power.json`, `incentives.json`, `/api/incentives/compare` | the load and the water that the client screens for |

On their own project a consultant was also told the prices offered: by the
site's page, the project's page, the site's history, the alerts, the digest and
the project's memos. A consultant's visit moved a site from identified to
viewed. And `POST /api/records/tract/{county}/{apn}/notes` took a note from
anyone who was signed in, a viewer and a key that only reads included, and put
it in the place of a colleague's.

**The rule now**, in `platform/portal/guest.py`:

1. What the workspace has on file for a tract is told to a consultant where a
   live project of theirs holds the tract. Of any other they read what the
   platform itself holds, and `kept_back.file` says that there is more. An
   archived project is the workspace's own again.
2. The negotiation is told to no consultant: offers, contacts, calls, the
   deadlines that an offer set, a saved model run on an offer that somebody
   typed, and the reason that the platform gives a stage when one of them moves
   it. The stage itself is told, and `kept_back.deal` says what is not.
3. A memo of a project, or of a site in one, is written twice: the client's
   own, and a copy for the project's consultants, made of what their own page of
   the tract is made of, at the project's own target and without the search that
   found the tract. The copy has a link of its own (`reports.guest_token`) and
   says, deal or no deal, that the negotiation is not in it. By the link of the
   client's own that is open to the workspace alone a consultant is given the
   copy. A memo without a copy is not told to them, and `kept_back.memos` counts
   it: one written before there were copies, one that names another project than
   the site's, and those of a site that has gone to another project since. One
   written anew has its copy.

(The first version of rule 3 kept a memo back where its words told of the deal.
Reviewers were set to get round it, and in two of every five states of a deal
that they tried it was told in words that the rule did not know. The copy needs
no list of words: what it is made of holds nothing of the deal.)

Four things are left as they are on purpose. What a colleague types on the
project is read by its consultants as it stands, a price in a note included. A
deadline of the deal that is assigned to a consultant is told to them, that one
alone. The target of a project is told to its consultants, also where the
project took it from the workspace. And the client's own link of a memo that is
open to anyone opens for whoever holds it: to send it is the client's act.

`platform/portal/test_tenancy.py` holds it by enumeration (`consultants`): a
consultant on no project, one on another tract's, one whose project with the
tract is archived, a colleague who followed the tract and was then made a
consultant, and one on the tract's own call every GET route and every write
route there is, but for the map's files, a memo's or a calendar's own link (the
memos' are tried apart) and what a person does with their own sign-in. The
first four may read none of the words and change no row, and the tract's pages
must be word for word those of a tract with nothing on file; the last reads all
that is on file for the tract, and but for its stage the same pages as before
the negotiation began. `copies` holds rule 3 the same
way: in each of thirteen states of a deal the copies of the site's memo, the
packet and the pipeline memo must be, word for word, those that are written when
the deal's rows are taken out of the store. And `numbers` holds the first line
of what follows.

**Verified failing before the fix**: over the code before it, given the one new
column so that the test can begin, twenty-six of its first twenty-eight checks
fail, and it breaks off in the next.

Found with it and mended:

- **A number was given twice.** SQLite gives the number of a deleted last row to
  the next one, and what hung on it goes along: the memos and the alerts of a
  deleted site came to the project of the next site saved, and so to its
  consultants, and the deadlines, alerts and follows of a person who was removed
  to the next one invited. Every table now counts on (`db._once`; an older store
  is brought over with its rows when it is first opened). What hangs on a number
  that was given twice before cannot be told from what belongs there.
- Signing in answered a consultant with the whole row of the workspace, and a
  saved search that they ran named the client's target in what a tract lacks
  against it.
- A move of a followed site went to the workspace's webhooks with the price that
  moved it and a consultant's address as the one it was for. A consultant is
  sent no alert of an offer's own move, and a webhook is sent an alert as the
  person it is for is told it.
- A key that only reads could write a note on a site or a runsheet, a search of
  the records desk and a copy request. Every write refuses it now, as `api.md`
  always said; a saved search still runs for it, and its last run is kept.
- **A saved search could be put on another customer's project.** The route that
  changes one (`PATCH /api/searches/{id}`) took any number as the project's,
  where the one that makes it asks. Each of the two customers then read the
  other's: the one the project's name, the other the search's name and its
  sentence. The number has to be a project of the workspace now.
- A site that was moved to another project took its past along: its memos, the
  target that it was scored at, and the first project's name in the lines that
  the platform writes itself ("readiness 20 → 68", "copied from"). The memos'
  copies and the target stay behind now, and those lines name no project to a
  consultant.
- Where several followed sites were moved in one save, only the first one's
  followers were told.
- The keys and webhooks that an admin made are the workspace's, and go on when
  that person is made a consultant or is removed. The Team page names them then.
- A memo whose Markdown was gone from the disk had it written anew, of what is on
  file today, for whoever came with the link. A signed-in colleague is the only
  one for whom it is now.
- A consultant went on reading a project that had been archived, with its sites
  and its memos.
- A number told a consultant whether there is such a row: 404 where there was
  none, 403 where it was not theirs, and so how many letters and papers the
  client has on file. Both are 403 now.
- `GET /api/data` told a consultant what the monitor's last pass had counted, of
  every project and of every customer.
- The pooled knowledge network told other customers what a person had typed, and
  counts and ranges of one entry (`knowledge.md`, "The pool").

Two answers to anybody at all, found on the way: FastAPI's list of the routes
(`/openapi.json`, 112 KB with the notes of the code) stood open although its
pages, `/docs` and `/redoc`, were switched off; and `/ready` named the folder of
the index on the server, as `/health` did too where no index is there. The list
is off now, and the two answer without the folder.

## What a browser keeps when a person leaves it, 2026-12-27

Signing out ended the session on the server and drew the sign-in form over the
page, no more. The form still held the address and the password that had been
typed into it; behind it stood the last page; and the browser kept the
person's recent searches, their comparison and the desk's last search (parties'
names among them), which the next person to sign in there was shown. Signing
out now forgets all of that and loads the page anew, and so does the sign-in
of another person than the last (`forget`, `boot` in `static/app.js`; held by
`smoke_portal.py`). One thing stays: the setting for recordings, which blurs
people's names and belongs to the machine. Where a login only runs out, the
same person finds the page as they left it, with what they had typed; anybody
else finds none of it.

## Readiness, 2026-09-12

`/health` answered `{"ok": true}` whether or not the parcel index was under
it, and the container's `HEALTHCHECK` reads that endpoint. So a deployment
whose read-only county mount was absent, empty or half-copied came up green:
`docker compose ps` said healthy, Caddy served it, and the first person to
search got a 500 out of DuckDB. A host serving nothing looked exactly like a
host serving Texas.

`index_ready()` checks four things, cheapest first, stopping at the first
failure:

1. the index directory exists
2. it holds at least one county parquet
3. `.meta.json` is there, parses, and names at least one county
4. **DuckDB can open the view and read a row**

(4) is what *unusable* means and what the file checks cannot catch — a
truncated file, a version DuckDB will not read, a mount that lists but does
not read. It is a real query, so the result is cached for 20 seconds; the
container asks every 30.

`/health` returns **503** when not ready, carrying `ready: false` and `why`.
`/ready` answers the same for an orchestrator that wants readiness separate
from liveness. `/api/search` answers **503 naming the reason** rather than a
500 from three layers down — "the parcel index cannot be queried" is
something an operator can act on and `KeyError` is not.

Compose restarts on exit, not on unhealthy, so an unready portal shows
unhealthy and stays up rather than crash-looping — the index can be finished
under it and the next probe turns it green.

### The probe is bounded — found by running the deployment, 2026-09-12

The first version of step 4 took `_index_lock`, the lock that serialises every
reader of the one DuckDB connection. The start-up warm holds that lock for its
whole first pass over the county files, so the probe did not answer until the
pass finished. Measured against the real 253-county index, `/health` first
answered after **173.6 seconds**; the image's `HEALTHCHECK` allows 5 s and
three tries. A deployment doing exactly what it is supposed to do at start-up
reported itself unhealthy, and a host configured to restart on that would have
killed it and started the warm again, forever. The readiness fix had introduced
an availability bug of its own.

Now step 4 waits `READY_PROBE_WAIT` (2 s) for the lock and no longer. Failing
to get it is not silence: it means another thread is reading the index *right
now*, which is the very thing step 4 sets out to establish, so the honest
answer is ready, marked `probe: "deferred: the index is in use by another
thread"` and cached for three seconds rather than twenty, so the real read
resumes as soon as the lock frees. The one exception is a warm that has already
**failed** — that error is unreadiness and is reported whether the lock is free
or not, so a busy lock can never become a way for a broken index to look
healthy. Opening the connection (~30 s of view-building over 253 Parquet files)
was also moved onto the start-up thread in every configuration, so it can never
land on a probe either.

`test_portal.py` holds the lock from a thread and asserts the bound, the
answer, the `deferred` marker, the return to a real read, and the
failed-warm case.
