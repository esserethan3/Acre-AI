#!/usr/bin/env python3
"""
hooks — outbound webhooks: an alert the portal raises (a parcel entering or
leaving a saved search's Tier 1, a live site whose score moved, an acquisition
deadline, a blocking or material finding in the data room) is delivered to the
endpoints a workspace's admin registered, as a signed JSON POST, so a customer's
Slack, Teams, CRM or pipeline hears about it without polling the alerts route.

Delivery. Every active endpoint of the workspace that subscribes to the event's
kind (or to every kind) gets one delivery row; a worker thread posts it with a
ten-second timeout and no redirects, retries twice (30 s, then 5 min) after a
failure, and records the status, the HTTP code, the error and the milliseconds.
Ten failed deliveries in a row pause the endpoint (active=0, an activity line);
an admin resumes it from Settings. A test ping is one synchronous attempt.

Signature. X-Acre-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256 of "<t>.<body>">
with the endpoint's secret (whsec_…); X-Acre-Event names the kind and
X-Acre-Delivery the delivery id. A receiver recomputes the HMAC over t and the
raw body, compares in constant time (verify() below is the reference) and
rejects a t more than five minutes old.

Reach. The URL must be https, must not carry credentials, and its host must not
resolve to a loopback, private, link-local, multicast or reserved address — the
portal will not be pointed at its own network or a cloud metadata service. The
rules run when the URL is saved and again on every delivery: the name is
resolved at send time, every address it returns must pass, and the connection
is made to that address with the hostname in the Host header and the TLS
handshake, so a name that later points inside cannot turn a delivery around.
ACRE_HOOK_ALLOW_LOCAL=1 admits plain http and a loopback host for a development
receiver and the tests — every other private or link-local address stays
refused — and is never set in production. The response body is never read
past its status.

Payload. The alert's kind, id, time and text; its data (county, account,
readiness, verdict, a document id, a due date); the site (id, county, account,
project, stage, readiness, verdict) and the saved search (id, name) when the
alert has one. Nothing licensed and nothing about an owner.
"""
from __future__ import annotations
import hashlib, hmac, http.client, ipaddress, json, os, secrets, socket, ssl, sys, threading, time, urllib.parse
from typing import Callable

EVENTS = {
    "new_tier1": "a parcel entered a saved search's Tier 1",
    "left_tier1": "a parcel left a saved search's Tier 1",
    "site_changed": "a live site's readiness moved five points or more, or its verdict changed",
    "deadline": "an acquisition deadline is within two days, or past",
    "diligence": "a document in the data room carries a blocking or material finding",
    "assigned": "a site was assigned to a person (the payload names them under `for`)",
    "mention": "a person was named with @ in a site note (the payload names them under `for`)",
    "digest": "the day's changes as one summary — posted by the monitor once a day, skipped on a quiet day",
}
# Where a presentation is on (present.py) a saved search is not scored, and the tract that came onto its list or left it
# is the event, in place of Tier 1's: an endpoint made there may choose them.
LIST_EVENTS = {
    "list_entered": "a tract came onto a saved search's list",
    "list_left": "a tract left a saved search's list",
}
PING = "ping"
RETRY: tuple[float, ...] = (30.0, 300.0)      # seconds before the second and the third attempt
TIMEOUT = 10.0                                # seconds an endpoint has to answer
PAUSE_AFTER = 10                              # failed deliveries in a row that pause an endpoint
MAX_PER_WORKSPACE = 10
MAX_URL = 500
TOLERANCE = 300                               # seconds a receiver should accept a timestamp for
USER_AGENT = "Acre-Webhooks/1.0"
DELIVERIES_KEPT = 200                         # rows per endpoint; older ones are trimmed

_q: Callable[..., list] | None = None
_q1: Callable[..., dict | None] | None = None
_x: Callable[..., int] | None = None
_log: Callable[[int, str], None] | None = None


def bind(q: Callable[..., list], q1: Callable[..., dict | None], x: Callable[..., int], log: Callable[[int, str], None]) -> None:
    """The portal's own query helpers (they hold its connection lock), so the worker thread writes through the same door."""
    global _q, _q1, _x, _log
    _q, _q1, _x, _log = q, q1, x, log


def _db() -> tuple[Callable[..., list], Callable[..., dict | None], Callable[..., int]]:
    if _q is None or _q1 is None or _x is None:
        raise RuntimeError("hooks.bind() first")
    return _q, _q1, _x


# ------------------------------------------------------------------ reach --

def allow_local() -> bool:
    return os.environ.get("ACRE_HOOK_ALLOW_LOCAL") == "1"


def _bad_ip(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip.split("%", 1)[0])
    except ValueError:
        return True
    return a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or a.is_reserved or a.is_unspecified


def _is_loopback(ip: str) -> bool:
    try:
        return ipaddress.ip_address(ip.split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def check_url(url: str) -> str | None:
    """Why the URL cannot be an endpoint, or None when it can."""
    url = (url or "").strip()
    if len(url) > MAX_URL:
        return f"the URL is over {MAX_URL} characters"
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        return "not a URL"
    if p.scheme not in ("https", "http") or not p.hostname:
        return "the endpoint must be an https URL with a host"
    if p.scheme == "http" and not allow_local():
        return "the endpoint must use https"
    if p.username or p.password:
        return "credentials in the URL are not accepted — verify the signature instead"
    return _addresses(p.hostname, p.port or (443 if p.scheme == "https" else 80))[1]   # the development allowance admits a loopback receiver, nothing else


def new_secret() -> str:
    return "whsec_" + secrets.token_urlsafe(24)


def host(url: str) -> str:
    return urllib.parse.urlsplit(url or "").hostname or "?"


# -------------------------------------------------------------- signature --

def sign(secret: str, t: int, body: bytes) -> str:
    mac = hmac.new(secret.encode("utf-8"), f"{t}.".encode("utf-8") + body, hashlib.sha256).hexdigest()
    return f"t={t},v1={mac}"


def verify(secret: str, header: str, body: bytes, now: float | None = None, tolerance: int = TOLERANCE) -> bool:
    """The receiver's side: True when the header signs this body with this secret and its timestamp is fresh."""
    parts = dict(kv.split("=", 1) for kv in (header or "").split(",") if "=" in kv)
    try:
        t = int(parts.get("t", ""))
    except ValueError:
        return False
    if abs((now if now is not None else time.time()) - t) > tolerance:
        return False
    expect = sign(secret, t, body).split("v1=", 1)[1]
    return hmac.compare_digest(expect, parts.get("v1", ""))


# --------------------------------------------------------------- delivery --

def _addresses(host: str, port: int) -> tuple[list[str], str | None]:
    """The addresses a name resolves to now, each held to the reach rules — or why not."""
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, OSError):
        return [], f"{host} does not resolve"
    ips = []
    for info in infos:
        ip = str(info[4][0])
        if not (allow_local() and _is_loopback(ip)) and _bad_ip(ip):
            return [], f"{host} resolves to a private or local address ({ip}); an endpoint must be on the public internet"
        ips.append(ip)
    return ips, (None if ips else f"{host} does not resolve")


def _post(url: str, body: bytes, headers: dict) -> tuple[int | None, str | None]:
    """One POST to the endpoint. The name is resolved here, at send time, every address it returns is held to the reach
    rules again, and the connection is made to that address — the hostname goes in the Host header and the TLS handshake —
    so a name that has come to point inside since it was checked cannot turn a delivery around (DNS rebinding). Redirects
    are a failure, never followed; the body is never read past its status; no proxy is consulted."""
    p = urllib.parse.urlsplit(url); https = p.scheme == "https"; host = p.hostname or ""; port = p.port or (443 if https else 80)
    path = (p.path or "/") + (f"?{p.query}" if p.query else "")
    ips, why = _addresses(host, port)
    if why or not ips:
        return None, why
    sock = None
    try:
        sock = socket.create_connection((ips[0], port), timeout=TIMEOUT)
        if https:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
        conn = http.client.HTTPSConnection(host, port, timeout=TIMEOUT) if https else http.client.HTTPConnection(host, port, timeout=TIMEOUT)
        conn.sock = sock                                                    # the socket to the checked address; the name never resolves twice
        conn.request("POST", path, body=body, headers=headers)
        code = conn.getresponse().status
        conn.close()
    except (OSError, ssl.SSLError, http.client.HTTPException) as e:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        return None, str(e)[:200]
    if 300 <= code < 400:
        return code, f"HTTP {code} (redirects are not followed)"
    if code >= 400 or code < 200:
        return code, f"HTTP {code}"
    return code, None


def _row(h: dict, event: str, payload: dict) -> int:
    """One delivery row for an endpoint, its body fixed now so every attempt sends the same bytes."""
    q, q1, x = _db()
    did = x("insert into webhook_deliveries (webhook_id, workspace_id, event, at, status, attempts, body_json) values (?,?,?,?,?,?,?)",
            (h["id"], h["workspace_id"], event, time.time(), "queued", 0, ""))
    body = json.dumps(dict(payload, delivery=did, event=event), separators=(",", ":"), sort_keys=True)
    x("update webhook_deliveries set body_json=? where id=?", (body, did))
    x("delete from webhook_deliveries where webhook_id=? and id not in (select id from webhook_deliveries where webhook_id=? order by id desc limit ?)", (h["id"], h["id"], DELIVERIES_KEPT))
    return did


def _attempt(did: int, attempt: int, final: bool = False) -> dict:
    """One POST; the row and the endpoint are updated; the next attempt is scheduled when one is left (never after a final one)."""
    q, q1, x = _db()
    d = q1("select d.*, h.url, h.secret, h.failures, h.workspace_id as ws from webhook_deliveries d join webhooks h on h.id=d.webhook_id where d.id=?", (did,))
    if not d or d["status"] in ("delivered", "failed"):
        return {"status": d["status"] if d else "gone"}
    body = (d["body_json"] or "").encode("utf-8"); t = int(time.time())
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT, "X-Acre-Event": d["event"], "X-Acre-Delivery": str(did), "X-Acre-Signature": sign(d["secret"], t, body)}
    t0 = time.time(); code, err = _post(d["url"], body, headers); ms = int((time.time() - t0) * 1000)
    ok = code is not None and 200 <= code < 300 and err is None
    if ok:
        x("update webhook_deliveries set status='delivered', attempts=?, http=?, error=null, ms=?, delivered_at=? where id=?", (attempt, code, ms, time.time(), did))
        x("update webhooks set failures=0, last_status='delivered', last_at=? where id=?", (time.time(), d["webhook_id"]))
        return {"status": "delivered", "http": code, "error": None, "ms": ms, "attempts": attempt}
    if attempt <= len(RETRY) and not final:
        x("update webhook_deliveries set status='retrying', attempts=?, http=?, error=?, ms=? where id=?", (attempt, code, err, ms, did))
        _schedule(did, attempt + 1, time.time() + RETRY[attempt - 1])
        return {"status": "retrying", "http": code, "error": err, "ms": ms, "attempts": attempt}
    x("update webhook_deliveries set status='failed', attempts=?, http=?, error=?, ms=? where id=?", (attempt, code, err, ms, did))
    failures = int(d["failures"] or 0) + 1
    paused = failures >= PAUSE_AFTER
    x("update webhooks set failures=?, last_status='failed', last_at=?, active=case when ? then 0 else active end where id=?", (failures, time.time(), 1 if paused else 0, d["webhook_id"]))
    if paused and _log:
        _log(int(d["ws"]), f"webhook paused after {failures} failed deliveries: {urllib.parse.urlsplit(d['url']).hostname}")
    return {"status": "failed", "http": code, "error": err, "ms": ms, "attempts": attempt, "paused": paused}


_pending: list[tuple[float, int, int]] = []   # (not before, delivery id, attempt)
_cv = threading.Condition()
_busy = 0
_thread: threading.Thread | None = None


def _schedule(did: int, attempt: int, not_before: float) -> None:
    global _thread
    with _cv:
        _pending.append((not_before, did, attempt)); _pending.sort()
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_worker, name="acre-webhooks", daemon=True); _thread.start()
        _cv.notify_all()


def _worker() -> None:
    global _busy
    while True:
        with _cv:
            while not _pending:
                _cv.wait()
            not_before, did, attempt = _pending[0]
            wait = not_before - time.time()
            if wait > 0:
                _cv.wait(timeout=wait); continue
            _pending.pop(0); _busy += 1
        try:
            _attempt(did, attempt)
        except Exception as e:                                             # a worker must not die on one row
            print(f"webhooks: delivery {did}: {e}", file=sys.stderr)
            try:
                _db()[2]("update webhook_deliveries set status='failed', error=? where id=? and status not in ('delivered','failed')", (str(e)[:200], did))
            except Exception:
                pass
        finally:
            with _cv:
                _busy -= 1; _cv.notify_all()


def flush(timeout: float = 30.0) -> bool:
    """Wait until every queued delivery has been attempted (the monitor calls this before it exits). True when the queue drained."""
    end = time.time() + timeout
    with _cv:
        while (_pending or _busy) and time.time() < end:
            _cv.wait(timeout=0.05)
        return not _pending and not _busy


def pending() -> int:
    with _cv:
        return len(_pending) + _busy


def dispatch(ws_id: int, event: str, payload: dict) -> int:
    """Queue the event to every active endpoint of the workspace that subscribes to it. Returns how many."""
    if _q is None:
        return 0
    n = 0
    for h in _q("select * from webhooks where workspace_id=? and active=1 order by id", (ws_id,)):
        kinds = json.loads(h.get("kinds_json") or "[]")
        if kinds and event not in kinds:
            continue
        _schedule(_row(h, event, payload), 1, time.time()); n += 1
    return n


def ping(h: dict) -> dict:
    """The Settings page's Test: one synchronous attempt, no retry, the result returned."""
    did = _row(h, PING, {"text": "Acre webhook test", "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "data": {}, "site": None, "search": None, "alert_id": None})
    out = _attempt(did, 1, final=True)
    out["delivery"] = did
    return out
