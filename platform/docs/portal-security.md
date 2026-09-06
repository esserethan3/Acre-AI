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
