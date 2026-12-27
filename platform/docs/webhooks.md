# Webhooks — the portal's alerts delivered to your endpoint

An admin registers up to ten HTTPS endpoints under **Settings → Webhooks**
(or `POST /api/webhooks {url, kinds}` under the signed-in session). Every
alert the portal raises is then posted to each endpoint that subscribes to
its kind, as JSON signed with the endpoint's secret, so a Slack or Teams
relay, a CRM or a pipeline hears about it without polling `GET /api/alerts`.
The module is `platform/portal/hooks.py`; the routes are in `app.py`.

## Events

| kind | raised when |
|---|---|
| `new_tier1` | a parcel entered a saved search's Tier 1 on a re-run (the monitor's, or Run now) |
| `left_tier1` | a parcel left a saved search's Tier 1 |
| `list_entered`, `list_left` | the same two in a presentation (`present.py`), which has no Tier 1: a tract came onto the list of those that meet a saved search, or left it. There the Settings page offers these in place of `new_tier1`, `left_tier1` and `site_changed` |
| `site_changed` | a live site's readiness moved five points or more, or its verdict changed, on a re-score |
| `deadline` | an acquisition deadline is within two days, or past (the monitor raises it once) |
| `diligence` | a document added to the data room carries a blocking or material finding |
| `assigned` | a site was assigned to a person; the payload's `for` names them (`id`, `name`, `email`) so a relay can route it, and `data.by` says who assigned it |
| `mention` | a person was named with @ in a site note (by email, or by the first word of their name when it names one other person alone — the writer is never a candidate); `for` names them, `data.by` the writer, `data.note` the note's first 300 characters |
| `rules` | a county's own rules changed under a live site — its subdivision or septic order read for the first time, or a figure in it moved. `data.was.standing` and `data.now.standing` are `own`, `floor` or `none`; `data.now.lot` carries the minimums and `data.now.verified` of `data.now.nodes` how much of the county is cited. The monitor raises it on every live site in the county, and on a followed county with no site it reaches the follower alone with `data.followed` set; the first pass records what it sees and says nothing |
| `watched` | a site a person follows moved a stage, took a note, had an offer move or a request verified; `for` names the follower, `data.by` who did it (the person who did it is never told, nor one already told by a mention) |
| `digest` | the day's changes as one summary — sites that joined a pipeline, stage moves, offers, documents, answers, deadlines, memos, alerts (`data` is the object `GET /api/digest?days=1` returns with no presentation on); the monitor posts it once a day to the endpoints that take it and skips a quiet day |
| `ping` | the Settings page's Test button — one synchronous attempt, always delivered whatever the endpoint subscribes to |

An endpoint with no kinds subscribes to every event.

## The request

```
POST <your URL>
Content-Type: application/json
User-Agent: Acre-Webhooks/1.0
X-Acre-Event: site_changed
X-Acre-Delivery: 118
X-Acre-Signature: t=1757370000,v1=5f2c…e9
```

```json
{"alert_id": 42, "at": "2026-09-08T21:40:00Z", "delivery": 118, "event": "site_changed",
 "text": "Bell R12345 in “Central Texas DC”: readiness 61 → 74, INVESTIGATE → LIKELY GO — 345 kV line confirmed at 1.2 mi",
 "data": {"county": "Bell", "apn": "R12345", "readiness": 74.0, "verdict": "LIKELY GO", "was": 61.0, "was_verdict": "INVESTIGATE"},
 "site": {"id": 7, "county": "Bell", "apn": "R12345", "project_id": 3, "project": "Central Texas DC", "stage": "contacted", "acres": 412.0, "readiness": 74.0, "verdict": "LIKELY GO"},
 "search": null}
```

`site` is set when the alert is about a site in a pipeline; `search` (`{id,
name, project_id}`) when it came from a saved search. `data` carries what the
alert knows: the county and account, the readiness and verdict, a document id
and its blocking and material counts, a task id and its due date. Nothing in a
delivery is licensed roll data and nothing is about an owner — the same rule
as the alerts page. A presentation changes what the portal's pages show, and
which events its saved searches raise (the table above), not what a post holds:
`site` carries the readiness and the verdict in one too.

Answer with any 2xx within ten seconds; the body is not read. A 3xx is a
failure (redirects are never followed), as is any other status, a timeout or a
refused connection.

## Verifying the signature

The header is `t=<unix seconds>,v1=<hex HMAC-SHA256 over "<t>.<raw body>">`
with the endpoint's secret (`whsec_…`, shown once when the endpoint is added
or its secret rotated). Recompute it over the raw bytes you received — not a
re-serialised copy — compare in constant time, and reject a `t` more than five
minutes from your clock:

```python
import hashlib, hmac, time

def verify(secret: str, header: str, body: bytes, tolerance: int = 300) -> bool:
    parts = dict(kv.split("=", 1) for kv in header.split(",") if "=" in kv)
    t = int(parts.get("t", "0"))
    if abs(time.time() - t) > tolerance:
        return False
    expect = hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expect, parts.get("v1", ""))
```

`hooks.verify()` is the same function, and the portal suite runs it against
real deliveries. `X-Acre-Delivery` is unique per delivery; a receiver that
stores it can drop a repeat.

## Retries, pausing, the log

A failed delivery is tried again after 30 seconds and once more after five
minutes; after the third failure it is marked `failed`. Ten failed deliveries
in a row pause the endpoint — it stops receiving, the Settings page says
"paused after 10 failures", and the workspace's activity records it. Resume
from Settings (or `PATCH /api/webhooks/{id} {"active": true}`); the failure
count resets. A delivered event resets it too. Each endpoint keeps its last
200 deliveries (`GET /api/webhooks/{id}/deliveries`: event, status, attempts,
HTTP code, error, milliseconds) — the **Log** button on Settings.

The monitor (`monitor.py`) waits for its own alerts' deliveries before it
writes up a pass (`webhooks_pending` in the pass line is how many it left
queued, normally 0).

## Reach

The portal will post only to an endpoint it can defend: the URL must be
`https`, must not carry credentials, and its host must not resolve to a
loopback, private, link-local, multicast or reserved address — the portal is
never pointed at its own network or a cloud metadata service. A URL that
breaks a rule is refused by name when it is added or changed. Set
`ACRE_HOOK_ALLOW_LOCAL=1` for a development receiver on `localhost` (the
portal suite runs one): it admits plain `http` and a loopback host, and
nothing else — a private range or the metadata address stays refused with it
on. Never set it in production. The rules run when the URL is saved and again
on every delivery: the name is resolved at send time, every address it returns
must pass, and the connection is made to that address with the hostname in the
`Host` header and the TLS handshake — a name that later points inside cannot
turn a delivery around (DNS rebinding); the delivery fails and says so.
Deliveries connect directly and do not use an egress proxy.

## Managing endpoints (admins, under the session)

| route | what |
|---|---|
| `GET /api/webhooks` | the endpoints with their counts and state, the events, the retry and pause rules |
| `POST /api/webhooks {url, kinds?}` | add one; returns `{id, secret}` — the secret is shown once |
| `PATCH /api/webhooks/{id} {active?, kinds?, url?}` | pause or resume (resuming clears the failures), change the kinds or the URL |
| `POST /api/webhooks/{id}/test` | one synchronous ping; `{status, http, error, ms}` |
| `POST /api/webhooks/{id}/rotate` | a new secret, shown once; the old one signs nothing from then on |
| `GET /api/webhooks/{id}/deliveries` | the last 50 deliveries |
| `DELETE /api/webhooks/{id}` | remove it and its log |

Secrets are stored as written (the portal signs with them), in the portal's
own database beside the workspace's pipeline — back it up as
`platform/docs/deploy.md` says, and rotate a secret the moment a receiver's
copy may have leaked.
