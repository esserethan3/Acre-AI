#!/usr/bin/env python3
"""
app — the Acre customer portal (app.acreai.com): the private web app an
enterprise customer logs into. One process serves the single-page front end
(static/index.html), the JSON API it calls, the share links for reports and
the bearer-key API (/api/v1) an integrator calls.

    python3 platform/portal/app.py                      # http://127.0.0.1:8300, bootstraps a demo workspace on first run
    python3 platform/portal/app.py --port 8300 --host 0.0.0.0
    python3 platform/portal/app.py --create-workspace "Acme Data Centers" --admin cto@acme.com --admin-name "A. Chen"
    uvicorn platform.portal.app:app --port 8300         # the same app under any ASGI server

What it is built on: the statewide index (cad_local/index, DuckDB over the
Parquet files), the readiness engine (readiness.py), the natural-language
criteria parser and funnel (criteria.py), the site sentences (sitelines),
the buyer personas, the industrial engine's card, the price card, the
county gates (county_rules.yaml) and the memo builder (memo.py). The
portal's own state — workspaces, people, projects, the site pipeline,
saved searches, alerts, reports, keys — is SQLite (db.py).

What never leaves: owner names, mailing addresses, situs and legal
descriptions are not in the index and are not served. A site page carries
the ownership FLAGS (entity, out-of-state, tenure), which is what a buyer
needs to decide whether to pick up the phone; the roll itself stays in the
county file behind the licence. The acquisition CRM (offers.py) is the one
place a workspace writes a name — its own contacts on its own deal — and
those rows are read by the acquisition routes alone, for that workspace.
"""
from __future__ import annotations
import argparse, calendar, contextlib, copy, functools, hashlib, io, json, math, os, re, secrets, subprocess, sys
import unicodedata, urllib.parse
import threading, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (ROOT, os.path.join(ROOT, "platform", "bulk"), os.path.join(ROOT, "platform", "etl"), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
from fastapi import FastAPI, Request, HTTPException, Query               # noqa: E402
from fastapi.responses import HTMLResponse, JSONResponse, Response, PlainTextResponse   # noqa: E402
from fastapi.staticfiles import StaticFiles                              # noqa: E402
from starlette.concurrency import run_in_threadpool                        # noqa: E402
from starlette.middleware.base import BaseHTTPMiddleware                  # noqa: E402
import db                                                                 # noqa: E402
import memo as memo_mod                                                   # noqa: E402
import present                                                            # noqa: E402
import oilfieldlens                                                       # noqa: E402
import aerial                                                             # noqa: E402
import outline                                                            # noqa: E402
import evidence as evidence_mod                                            # noqa: E402
import locate                                                             # noqa: E402
import assembly                                                           # noqa: E402
import costs                                                              # noqa: E402
import verify                                                             # noqa: E402
import geometry                                                           # noqa: E402
import pads                                                               # noqa: E402
import concept                                                            # noqa: E402
import underwrite                                                         # noqa: E402
import timeline                                                           # noqa: E402
import edwardsplan                                                        # noqa: E402
import elecprovider                                                       # noqa: E402
import lcra                                                               # noqa: E402
import diligence                                                          # noqa: E402
import encumbrances                                                       # noqa: E402
import landrecords                                                        # noqa: E402
import instruments                                                        # noqa: E402
import docarchive                                                         # noqa: E402
import dossier                                                            # noqa: E402
import waterdesk                                                          # noqa: E402
import changes                                                            # noqa: E402
import offers                                                             # noqa: E402
import research                                                           # noqa: E402
import knowledge                                                          # noqa: E402
import hooks                                                              # noqa: E402
import digest                                                             # noqa: E402
import guest                                                              # noqa: E402
import wsexport                                                           # noqa: E402
import totp                                                               # noqa: E402
import ical                                                               # noqa: E402
import texasday                                                           # noqa: E402
import readiness as rd                                                    # noqa: E402
import movement                                                          # noqa: E402
import criteria as cr                                                     # noqa: E402
from sitelines import LINES                                               # noqa: E402
import hazards                                                            # noqa: E402
import programgeo                                                          # noqa: E402
import market as housingmarket                                            # noqa: E402
import levees                                                             # noqa: E402
import heritage                                                           # noqa: E402
import packedrows                                                          # noqa: E402
import sdrwell                                                             # noqa: E402
from personas import fits, fit_line                                       # noqa: E402
import industrialscore as isc                                             # noqa: E402
import landspec                                                          # noqa: E402
from landingest import outline_geometry                                  # noqa: E402
import strategyscore as sts                                              # noqa: E402
from pricecard import price_card, load_market, market_path                # noqa: E402
import values                                                             # noqa: E402
import incentives                                                         # noqa: E402
import power_econ                                                         # noqa: E402
import propertyreport                                                     # noqa: E402
import market_import as mkimp                                             # noqa: E402
from site_memo import gates_for, _rules_spec                              # noqa: E402
from export_industrial_leads import screen_bands                          # noqa: E402

INDEX = os.environ.get("ACRE_INDEX") or cr.INDEX
TILES = os.environ.get("ACRE_TILES") or os.path.join(ROOT, "cad_local", "tiles")   # PMTiles built from the index (build_tiles.py); never in git
REPORTS_DIR = os.environ.get("ACRE_REPORTS") or os.path.join(ROOT, "cad_local", "portal_reports")
# the browser the memo PDF prints with: ACRE_CHROME, else the Playwright browser this host carries (its build number moves
# with Playwright, so the directory is found, not named), else a system Chromium or Chrome
def _find_chrome() -> str | None:
    import glob as _glob
    cands = [os.environ.get("ACRE_CHROME") or "", "/opt/pw-browsers/chromium"]
    cands += sorted(_glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome"), reverse=True)
    cands += ["/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome"]
    return next((p for p in cands if p and os.path.exists(p)), None)


CHROME = _find_chrome()
COOKIE = "acre_session"
SEARCH_LIMIT = int(os.environ.get("ACRE_SEARCH_LIMIT") or 15000)
DEMO_EMAIL = "demo@acreai.com"
DEMO_CRITERIA = ("Data center site 200 to 600 acres in Central Texas, 345 kV within 3 miles, under 5% floodplain, "
                 "no floodway, an interstate within 15 miles, 150 MW, strong groundwater")


@contextlib.asynccontextmanager
async def lifespan(_app: FastAPI):
    """Fold the write-ahead log back into the store on the way out.

    THE RESTORE THIS EXISTS FOR. The store runs in WAL mode, so a live
    deployment's rows are split between portal.sqlite and portal.sqlite-wal,
    and a portal killed without checkpointing leaves nearly all of them in the
    log — measured on a real stop, a 233 KB store with a 931 KB log beside it
    and 4 KB in the file itself. Two things go wrong then, and both were seen:
    a `cp` of portal.sqlite alone is not a copy of the store, and a restore
    that puts a good store back WITHOUT clearing the log has that stale log
    replayed over it, so the restore silently un-restores itself and the rows
    an operator meant to roll back come straight back. deploy/restore.sh
    handles the second case for a deployment that died; this handles the first
    for one that was asked to stop, which is the ordinary case: after a clean
    SIGTERM the file on disk IS the whole store and the log is empty.
    """
    yield
    try:
        with _dblock:
            _dbcon.execute("pragma wal_checkpoint(truncate)")
    except Exception:                            # noqa: BLE001 — never let a stop fail on the way out
        pass


# (the generated list of the routes goes with its pages: until 2026-12-28 it was open to anyone, notes and all)
app = FastAPI(title="Acre AI portal", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
COOKIE_SECURE = os.environ.get("ACRE_COOKIE_SECURE", "").lower() in ("1", "true", "yes")
LOGIN_WINDOW, LOGIN_LOCK = 600, 600                              # bad passwords within ten minutes lock for ten: five on an email, twenty on an address (an office shares one)
LOGIN_FAILS = {"e": 5, "a": 20}
_login_fails: dict = {}


def _of_another_mode(request: Request) -> Response | None:
    """The refusal of a page that was opened before the portal was started again in another mode, or None. The page says
    with each call which mode it was drawn in, or "none". Where a presentation shows a text on file short or not at all,
    its form holds a blank, which the ordinary portal would take for what was typed and save over the text; a
    presentation would take what a page opened without it sends for what it had shown there itself; and a page left
    open would go on listing what the mode it still seems to be in leaves out."""
    drawn = request.headers.get("x-acre-presentation") or request.query_params.get("drawn")      # (a link's file)
    path = request.url.path
    if not drawn or drawn == (present.MODE if present.ON else "none") or not path.startswith("/api/") \
            or path == "/api/logout":
        return None
    then = (": open the page again" if request.method == "GET" else
            ", so nothing was saved: copy what you typed, open the page again and save it there")
    return JSONResponse({"detail": "the portal was started again in another mode after this page was opened" + then},
                        status_code=409)


class Headers(BaseHTTPMiddleware):
    """The response headers a reviewer looks for first; the API is never cached. And no page of another mode is
    answered."""
    async def dispatch(self, request, call_next):
        resp = _of_another_mode(request) or await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        elif request.url.path.startswith("/r/"):
            # a share link's token is the key to the memo: no referrer carries it to a page the memo links to, no cache
            # or crawler keeps a copy, and the server does not write request lines to its log (log_level="warning")
            resp.headers["Referrer-Policy"] = "no-referrer"
            resp.headers.setdefault("Cache-Control", "private, no-store")
            resp.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
        elif request.url.path.startswith("/static/") and request.url.path.endswith((".js", ".css")):
            resp.headers.setdefault("Cache-Control", "no-cache")          # kept, and asked about each time (_versioned)
        elif (resp.headers.get("content-type") or "").startswith("text/html"):
            resp.headers.setdefault("Content-Security-Policy", CSP)
        return resp


# Scripts only from this origin (the page's script is a file, not inline);
# styles inline too, because the page and the memo set them in markup and
# MapLibre's basemap and glyphs need their hosts named.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "font-src 'self' data:; img-src 'self' data: blob: https://basemap.nationalmap.gov; "
       "connect-src 'self' https://basemap.nationalmap.gov; worker-src 'self' blob:; frame-ancestors 'self'; base-uri 'self'; form-action 'self'; object-src 'none'")


app.add_middleware(Headers)


class Presentation(BaseHTTPMiddleware):
    """The presentation modes (present.py, ACRE_PRESENTATION=developer or oilfield): every /api/ JSON response is
    passed through present.scrub_response, so the scoring model never reaches a screen, and in the developer mode
    neither do oil, gas and mineral subjects. Nothing stored changes; with the variable unset this middleware is not
    installed."""
    async def dispatch(self, request, call_next):
        resp = await call_next(request)
        path = request.url.path
        if not path.startswith("/api/") or not (resp.headers.get("content-type") or "").startswith("application/json"):
            return resp
        body_iter = getattr(resp, "body_iterator", None)     # a streamed response from call_next; anything else passes
        if body_iter is None:
            return resp
        raw = b"".join([chunk async for chunk in body_iter])
        try:
            data = json.loads(raw)
        except ValueError:
            return Response(content=raw, status_code=resp.status_code, headers=dict(resp.headers))
        hdrs = {k: v for k, v in resp.headers.items() if k.lower() not in ("content-length", "content-type")}
        return JSONResponse(present.scrub_response(data, path), status_code=resp.status_code, headers=hdrs)


if present.ON:
    app.add_middleware(Presentation)


class _Serialised:
    """The store's one connection, and the promise that one thread uses it at a time.

    THE RACE THIS CLOSES. sqlite3 is opened check_same_thread=False, so every
    request thread shares ONE connection. Two threads committing on one
    connection is not contention the database arbitrates — it is a data race
    inside the driver. Measured: 16 people creating a project at the same
    instant, and 2 of the 16 came back `OperationalError: cannot commit - no
    transaction is active` and a bare `SystemError: error return without
    exception set`. Both rows had in fact been written. The customer saw a
    failure for work that had succeeded, and the obvious thing to do about a
    failed create is to do it again.

    q/q1/x already took the lock. The sixty-eight call sites that hand _dbcon
    straight to db.log / db.open_session / db.set_password did not, and a
    sixty-ninth would not have either — which is why the guarantee is moved
    here rather than sprinkled over the call sites: every execute and every
    commit goes through the same re-entrant lock, wherever it is called from.

    The lock is an RLock because several routes already hold it across a call
    that reaches the connection again (`with _dblock: db.create_workspace(...)`),
    and a plain Lock would turn this fix into a deadlock.
    """

    def __init__(self, con, lock):
        self._con, self._lock = con, lock

    def execute(self, *a, **k):
        with self._lock:
            return self._con.execute(*a, **k)

    def executescript(self, *a, **k):
        with self._lock:
            return self._con.executescript(*a, **k)

    def commit(self):
        with self._lock:
            return self._con.commit()

    def __getattr__(self, name):                 # cursor(), close(), row_factory, ...
        return getattr(self._con, name)


_dblock = threading.RLock()
_dbcon = _Serialised(db.connect(), _dblock)
_dbcon.create_function("said", 1, guest.said)            # (guest.ALERT_TEXT)
_index_con = None
_index_lock = threading.Lock()
_report_lock = threading.Lock()                            # one property report at a time: each reads whole map layers
_gates_cache: dict = {}
_market_cache: dict = {}
_search_cache: dict = {}
_counties_cache: dict = {}


# ------------------------------------------------------------------ helpers --

def index_con():
    global _index_con
    if _index_con is None:
        _index_con = cr.connect(INDEX)
    return _index_con


# Warming the index. Cold, a statewide screen costs about two minutes on this hardware and almost
# none of it is the query: DuckDB spends ~29 s building the view over 253 Parquet files, then ~99 s
# reading the screen's columns off disk for the first time. The same screen run again takes 0.7 s.
# That whole cost used to land on whoever searched first after a restart. It is paid here instead,
# on a daemon thread at start-up, by counting each column the funnel reads — one pass that pulls
# exactly those columns into the page cache. ACRE_INDEX_WARM=0 turns it off (the test index is two
# parcels, so the work is milliseconds there and the flag is for hosts that would rather not).
WARM_COLUMNS = ('"parcel.gross_acres"', '"parcel.grid_hv_m"', '"parcel.grid_hv_kv"', '"parcel.sfha_fraction"',
                '"parcel.floodway_fraction"', '"parcel.interchange_m"', '"parcel.land_value"',
                '"parcel.special_appraisal"', '"ownership.tenure_min_years"', '"location.lon"', '"location.lat"')
_index_warm: dict = {"state": "cold", "seconds": None, "at": None, "error": None}


def _told_failure(e: Exception) -> str:
    """A failure as /ready and /health tell it to anybody who asks: without the folder that a file lies in."""
    return re.sub(r"(?:/[\w.@+-]+)+/", "", str(e))


def warm_index() -> dict:
    """Read the screen's own columns once, so the first search does not have to."""
    if _index_warm["state"] in ("warming", "warm"):
        return _index_warm
    _index_warm["state"] = "warming"
    t0 = now()
    try:
        with _index_lock:
            con = index_con()
            con.execute("select " + ", ".join(f"count({c})" for c in WARM_COLUMNS) + " from parcels").fetchone()
        _index_warm.update({"state": "warm", "seconds": round(now() - t0, 1), "at": now(), "error": None})
    except Exception as e:                       # a missing or half-built index must not stop the portal
        _index_warm.update({"state": "cold", "seconds": round(now() - t0, 1), "at": now(), "error": _told_failure(e)[:200]})
    return _index_warm


# The evidence stores behind the site lines (the drillers' reports, the USGS and GWDB
# well sets, the BRACS geology, the water-system areas, the water-quality stations …)
# are statewide files each module loads on first use and keeps. Measured on 2026-12-26:
# read whole, the 143 site lines of a fresh process took 33 s and 4.3 GB, most of it for
# the first parcel. The long tables are now held packed (platform/etl/packedrows.py) and
# Python's cycle collector is held off while they are read (packedrows.steady): 20 s and
# 1.1 GB. Whoever opened the first parcel paid it. They are loaded here instead, on the
# start-up thread after the index, by rendering every line once for one real parcel the
# index holds (the first with a position — not a demo parcel, not a fixture). A site
# request that arrives before that is done waits for it rather than loading the same
# stores a second time on another thread.
_stores_warm: dict = {"state": "cold", "seconds": None, "at": None, "error": None, "lines": None}
_stores_ready = threading.Event()
STORES_WAIT = 180.0                              # longest a site request waits on the warm before loading for itself


def warm_stores() -> dict:
    """Load every site line's evidence stores once, off the request path."""
    if _stores_warm["state"] in ("warming", "warm"):
        return _stores_warm
    if os.environ.get("ACRE_STORES_WARM") == "0":
        _stores_warm.update({"state": "off"}); _stores_ready.set()
        return _stores_warm
    _stores_warm["state"] = "warming"; _stores_ready.clear()
    t0 = now(); failed = []
    try:
        with _index_lock:
            row = index_con().execute('select county, apn from parcels where "location.lat" is not null limit 1').fetchone()
        rec = index_row(row[0], row[1]) if row else None
        if rec is None:
            raise RuntimeError("no parcel with a position in the index")
        with packedrows.steady():
            for k, fn in LINES.items():
                try:
                    fn(rec)
                except Exception:                # noqa: BLE001 — one store failing must not stop the others warming
                    failed.append(k)
            for name, fn in (("county_rules", _rules_spec), ("district_rules", rd.district_rules)):
                try:
                    fn()                         # the rule files: YAML, parsed here rather than by the first report
                except Exception:                # noqa: BLE001
                    failed.append(name)
        try:
            prewarm_counties([r["county"] for r in q("select county, max(updated) as u from sites group by county order by u desc limit ?", (COUNTY_WARM_MAX,))])
        except Exception:                        # noqa: BLE001
            pass
        _stores_warm.update({"state": "warm", "seconds": round(now() - t0, 1), "at": now(), "lines": len(LINES),
                             "error": ("lines that raised while warming: " + ", ".join(failed)) if failed else None})
    except Exception as e:                       # noqa: BLE001 — a failed warm leaves the lazy path, never a dead portal
        _stores_warm.update({"state": "cold", "seconds": round(now() - t0, 1), "at": now(), "error": _told_failure(e)[:200]})
    finally:
        _stores_ready.set()
    return _stores_warm


_county_warm: dict = {}                          # county (lower) -> seconds its first-touch stores took
_county_warm_lock = threading.Lock()
COUNTY_WARM_MAX = 12                             # counties per call: a search's top counties, not the state


def prewarm_counties(counties) -> None:
    """Load a county's first-touch stores (the drillers'-report shard, the
    screen bands, the gate rows) on a background thread, so the first report
    opened from a search or a saved site does not pay for them. Keyed on the
    county alone; the stores themselves check their own file versions."""
    todo = []
    with _county_warm_lock:
        for c in counties or []:
            k = str(c or "").strip().lower()
            if k and k not in _county_warm and len(todo) < COUNTY_WARM_MAX:
                _county_warm[k] = None; todo.append(str(c).strip())
    if not todo:
        return

    def run():
        for c in todo:
            t0 = now()
            for fn in (lambda: sdrwell._shard(c), lambda: _market(c), lambda: _gates(c)):
                try:
                    fn()
                except Exception:                # noqa: BLE001 — a warm that fails leaves the lazy path
                    pass
            _county_warm[c.lower()] = round(now() - t0, 2)
    threading.Thread(target=run, name="acre-county-warm", daemon=True).start()


def await_stores() -> None:
    """A site request that lands while the stores warm, or while the index opens before them, waits for them (bounded)
    instead of loading them twice: until the index is open it would wait for that all the same."""
    if _stores_warm["state"] in ("queued", "warming"):
        _stores_ready.wait(timeout=STORES_WAIT)


def parcel_ready() -> bool:
    """Process readiness is not first-parcel readiness: the index must be warm (or its warm off) and the stores loaded."""
    index_ok = _index_warm["state"] == "warm" or os.environ.get("ACRE_INDEX_WARM") == "0"
    return index_ok and _stores_warm["state"] in ("warm", "off")


def open_index() -> None:
    """Build the DuckDB view off the request path.

    Opening the connection is itself work — 253 Parquet files become one view,
    about half a minute on this hardware — and whoever asks first pays it.
    That used to be the first searcher, who was going to wait anyway. With a
    readiness probe in the picture it could instead be the container's
    HEALTHCHECK, which allows five seconds. So the open happens here, on the
    start-up thread, in every configuration: ACRE_INDEX_WARM=0 turns off the
    column read below, not the open.
    """
    try:
        with _index_lock:
            index_con()
    except Exception as e:                       # a missing or half-built index must not stop the portal
        _index_warm.update({"state": "cold", "at": now(), "error": _told_failure(e)[:200]})


def start_warm() -> None:
    if not os.path.isdir(INDEX):
        return

    def run() -> None:
        open_index()
        if os.environ.get("ACRE_INDEX_WARM") != "0":
            warm_index()
            warm_stores()
        else:
            _stores_warm.update({"state": "off"}); _stores_ready.set()

    if _stores_warm["state"] == "cold" and "0" not in (os.environ.get("ACRE_INDEX_WARM"),
                                                       os.environ.get("ACRE_STORES_WARM")):
        _stores_warm["state"] = "queued"
    threading.Thread(target=run, name="acre-index-warm", daemon=True).start()


def index_status() -> dict:
    try:
        with open(os.path.join(INDEX, ".meta.json"), encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        meta = {"counties": {}}
    done = meta.get("counties", {})
    tiles = os.path.join(TILES, "parcels.pmtiles")
    return {"counties": len(done), "parcels": sum(v.get("rows", 0) for v in done.values()),
            "bytes": sum(v.get("bytes", 0) for v in done.values()), "fields": len(meta.get("fields") or []),
            "tiles": {"parcels": os.path.exists(tiles), "bytes": os.path.getsize(tiles) if os.path.exists(tiles) else 0},
            "latest": max((v.get("indexed", "") for v in done.values()), default=None)}


# ------------------------------------------------------------- readiness --
#
# LIVE IS NOT READY. The portal answers on :8300 the moment uvicorn binds, and
# it answered /health with {"ok": true} whether or not the parcel index was
# under it. So a deployment whose read-only county mount was absent, empty or
# half-copied came up green: the container reported healthy, Caddy served it,
# and the first person to search got a 500 from DuckDB. The index is not
# optional scenery — it IS the product — so a host without a usable one is not
# ready and now says so.
#
# WHAT IS CHECKED, cheapest first, stopping at the first failure:
#   1. the index directory exists
#   2. it holds at least one county parquet
#   3. .meta.json is there, parses, and names at least one county
#   4. DuckDB can open the view and read one row
#
# (4) is what "unusable" means and the others cannot catch: a truncated file,
# a version DuckDB will not read, a mount that lists but does not read. It is
# a real query, so it is cached — the container's HEALTHCHECK asks every 30 s.
#
# AND IT IS BOUNDED. See the note on READY_PROBE_WAIT below: a readiness probe
# that can block is not a readiness probe.
READY_TTL = 20.0
READY_PROBE_WAIT = 2.0         # how long step 4 waits for the index lock, and no longer
READY_BUSY_TTL = 3.0           # ...and how briefly a deferred answer is cached, so the real read resumes
_ready: dict = {"at": 0.0, "state": None, "read_at": None}


def index_ready(force: bool = False) -> dict:
    """Whether this deployment can answer a search. Cached for READY_TTL."""
    cached = _ready["state"]
    if not force and cached is not None and now() - _ready["at"] < cached.get("ttl", READY_TTL):
        return cached
    why: list = []
    counties = 0
    probe = "not reached — an earlier check failed"
    if not os.path.isdir(INDEX):
        why.append("the parcel index directory is not there (ACRE_INDEX)")
    else:
        parquets = [f for f in os.listdir(INDEX) if f.endswith(".parquet")]
        if not parquets:
            why.append("the parcel index holds no county files (ACRE_INDEX)")
        meta_path = os.path.join(INDEX, ".meta.json")
        if not why:
            try:
                with open(meta_path, encoding="utf-8") as fh:
                    meta = json.load(fh)
                counties = len(meta.get("counties") or {})
                if not counties:
                    why.append("the parcel index's .meta.json names no counties")
            except FileNotFoundError:
                why.append("the parcel index has no .meta.json — it was never finished")
            except (OSError, ValueError) as e:
                why.append(f"the parcel index's .meta.json cannot be read ({type(e).__name__})")
        if not why:
            # STEP 4 MUST NOT QUEUE BEHIND THE WARM-UP.
            #
            # `_index_lock` serialises every reader of the one DuckDB
            # connection, and the start-up warm holds it for the whole first
            # pass over the county files. A probe that simply took the lock
            # therefore did not answer until that pass finished — measured on
            # the real 253-county index, /health first answered after 173.6 s,
            # while the image's HEALTHCHECK allows 5 s and three tries. A
            # deployment doing exactly what it is supposed to do at start-up
            # was reported unhealthy, and an orchestrator set to restart on
            # that would have killed it and started the warm again, forever.
            #
            # So the probe waits READY_PROBE_WAIT for the lock and no longer.
            # Not getting it is not silence: it means ANOTHER THREAD IS READING
            # THE INDEX RIGHT NOW, which is the very thing this step sets out
            # to establish. The deferred answer is cached for seconds rather
            # than the usual TTL, so the real read resumes the moment the warm
            # or the search that held the lock is done.
            probe = "read"
            if _index_lock.acquire(timeout=READY_PROBE_WAIT):
                try:
                    index_con().execute("select county, apn from parcels limit 1").fetchone()
                    _ready["read_at"] = round(now(), 3)
                except Exception as e:                  # noqa: BLE001 — ANY failure to read the index is unreadiness
                    why.append(f"the parcel index cannot be queried ({type(e).__name__}: {_told_failure(e)[:160]})")
                finally:
                    _index_lock.release()
            elif _index_warm.get("error"):
                # the lock is busy AND the warm already failed on this index:
                # that error is the answer, and it is unreadiness.
                why.append(f"the parcel index could not be read ({_index_warm['error'][:160]})")
            else:
                probe = "deferred: the index is in use by another thread"
    state = {"ready": not why, "why": why, "counties": counties, "index": INDEX,
             "probe": probe, "read_at": _ready["read_at"], "checked": round(now(), 3),
             "ttl": READY_TTL if probe == "read" else READY_BUSY_TTL}
    _ready.update({"at": now(), "state": state})
    return state


def require_index(where: str = "this") -> None:
    """Refuse a request that needs the index when there is no usable one.

    A 503 naming the reason, not a 500 from three layers down: "the parcel
    index cannot be queried" is something an operator can act on, and
    "KeyError" is not.
    """
    st = index_ready()
    if not st["ready"]:
        raise HTTPException(503, f"{where} needs the parcel index, which is not ready: " + "; ".join(st["why"]),
                            headers={"Retry-After": "30"})


_meta_counties: dict = {}


def index_counties() -> dict:
    """Each county's indexed parcel count, from the index's own meta file. It is the denominator
    that turns a count of matching parcels into a rate — a big county holds more of everything."""
    path = os.path.join(INDEX, ".meta.json")
    try:
        key = os.path.getmtime(path)
    except OSError:
        return {}
    if _meta_counties.get("key") != key:
        try:
            with open(path, encoding="utf-8") as fh:
                meta = json.load(fh)
        except (OSError, ValueError):
            return {}
        _meta_counties.clear()
        _meta_counties.update({"key": key, "rows": {k: v.get("rows", 0) for k, v in (meta.get("counties") or {}).items()}})
    return _meta_counties.get("rows") or {}


def q(sql: str, args: tuple = ()) -> list:
    with _dblock:
        return db.rows(_dbcon.execute(sql, args))


def q1(sql: str, args: tuple = ()):
    with _dblock:
        r = _dbcon.execute(sql, args).fetchone()
    return dict(r) if r else None


def x(sql: str, args: tuple = ()) -> int:
    with _dblock:
        cur = _dbcon.execute(sql, args); _dbcon.commit()
        return cur.lastrowid or 0


def now() -> float:
    return time.time()


hooks.bind(q, q1, x, lambda ws, text: db.log(_dbcon, ws, None, text))


def alert(ws_id: int, kind: str, text: str, data: dict | None, site_id: int | None = None, saved_search_id: int | None = None, user_id: int | None = None) -> int:
    """An alert row — and its delivery to the workspace's webhook endpoints (hooks.py),
    which never fails the action that raised it. With user_id the alert is one person's
    (an assignment, a mention): they alone see it, count it and read it, and the payload
    names them under `for` so a relay can route it."""
    aid = x("insert into alerts (workspace_id, saved_search_id, site_id, at, kind, text, data_json, user_id) values (?,?,?,?,?,?,?,?)",
            (ws_id, saved_search_id, site_id, now(), kind, text, json.dumps(data or {}), user_id))
    payload: dict = {"alert_id": aid, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "text": text, "data": data or {}, "site": None, "search": None,
                     "for": q1("select id, coalesce(name, email) as name, email from users where id=?", (user_id,)) if user_id else None}
    if site_id:
        payload["site"] = q1("select s.id, s.county, s.apn, s.project_id, p.name as project, s.stage, s.acres, s.readiness, s.verdict, coalesce(a.name, a.email) as assignee "
                          "from sites s left join projects p on p.id=s.project_id left join users a on a.id=s.assigned_to where s.id=?", (site_id,))
    if saved_search_id:
        payload["search"] = q1("select id, name, project_id from saved_searches where id=?", (saved_search_id,))
    try:
        hooks.dispatch(ws_id, kind, payload)
    except Exception as e:
        print(f"webhooks: {kind}: {e}", file=sys.stderr)
    return aid


def _county_file(county: str) -> str | None:
    """The county's own Parquet file, matched without regard to case — or None where there is none."""
    want = str(county or "").strip().lower() + ".parquet"
    try:
        for fn in os.listdir(INDEX):
            if fn.lower() == want:
                return os.path.join(INDEX, fn)
    except OSError:
        return None
    return None


def index_row(county: str, apn: str) -> dict | None:
    # One parcel is read from its own county's file, not from the view over all 253:
    # measured, the view spent 1.5 s of a 2.0 s warm site page finding one row, the
    # county file a few milliseconds. The view is the fallback where no file matches.
    path = _county_file(county)
    with _index_lock:
        if path:
            cur = index_con().execute("select * from read_parquet(?) where apn=?", (path, apn))
        else:
            cur = index_con().execute('select * from parcels where lower(county)=lower(?) and apn=?', (county, apn))
        cols = [d[0] for d in cur.description]
        row = cur.fetchone()
    if not row:
        return None
    rec = cr.decoded({c: v for c, v in zip(cols, row)})
    rec["parcel.county"] = rec.get("county") or county
    return rec


def _bare(apn) -> str:
    """An account number as its letters and digits alone, in capitals."""
    return re.sub(r"[^0-9A-Z]", "", str(apn or "").upper())


def index_row_loose(county: str, apn: str) -> dict | None:
    """index_row, then the same account read past the punctuation and the case a broker's
    sheet carries — "r-71307", "R71307 " — and a county named with its word ("Bell County")."""
    county = re.sub(r"\s+county$", "", str(county or "").strip(), flags=re.I)
    apn = str(apn or "").strip()
    if not county or not apn:
        return None
    rec = index_row(county, apn)
    if rec is not None:
        return rec
    key = _bare(apn)
    if not key:
        return None
    with _index_lock:
        cur = index_con().execute("select apn from parcels where lower(county)=lower(?) and regexp_replace(upper(apn), '[^0-9A-Z]', '', 'g')=?", (county, key))
        rows = cur.fetchall()
    if not rows and (path := _county_file(county)):
        # a tract of the large-tract list names the other accounts on its land (platform/docs/large-tracts.md)
        try:
            with _index_lock:
                rows = index_con().execute("""select apn, list_contains(named, ?) from (select apn,
                    from_json("parcel.shared_ground_accounts", '["VARCHAR"]') as named from read_parquet(?)) where
                    list_contains([regexp_replace(upper(x), '[^0-9A-Z]', '', 'g') for x in named], ?)""",
                                           (apn, path, key)).fetchall()
            rows = [r for r in rows if r[1]] or rows           # the very number before one that only reads the same
        except Exception:                                      # noqa: BLE001 — an index built before the column was
            rows = []
    if len(rows) != 1:                      # none, or an ambiguous account: the row says so rather than guessing
        return None
    return index_row(county, rows[0][0])


def _listed_under(county: str, apn: str) -> tuple[str, str | None]:
    """For a number that the index does not have: the end of a sentence that says under which one its land is listed,
    and that number; ("", None) where no tract names it, or more than one does."""
    on = index_row_loose(county, apn)
    return (f"; its land is listed under {on['apn']}", str(on["apn"])) if on else ("", None)


def _gates(county: str) -> list:
    if county not in _gates_cache:
        _gates_cache[county] = gates_for(county)
    return _gates_cache[county]


def _rules_at(gates: list, county: str, here: list[str] | None) -> list:
    """A county's rule items as a tract's page lists them: without the lot rules that are written for another part of the
    county (`here`: the ones that hold at the tract, landspec.rows_here; None = not known), and with the place of one
    that holds in a part only, in words (`place`)."""
    out = []
    for g in gates:
        m = re.match(r"((lot_size_rules|gcd_lot_rules)\[(\d+)\])", str(g.get("path") or ""))
        if m is None:
            out.append(g)
        elif here is None or m[1] in here:
            rows = (_county_rules(county) or {}).get(m[2]) or []
            place = landspec.rule_place(rows[int(m[3])]) if int(m[3]) < len(rows) else None
            out.append({**g, "place": place} if place else g)
    return out


_rules_cache: dict = {}


def _county_rules(county: str) -> dict | None:
    """The county's encoded rule set (county_rules.yaml), read once."""
    try:
        spec = _rules_spec()                     # shared with the gate rows: one parse per file version
    except Exception:
        return None
    if _rules_cache.get("spec") is not spec:
        _rules_cache.update(spec=spec, all={str(c.get("name", "")).lower(): c for c in spec.get("counties") or []})
    return _rules_cache["all"].get(str(county or "").lower())


def _market(county: str) -> tuple[dict, dict]:
    """The operator's market file (re-read when it changes on disk) and the county's screen bands."""
    try:
        mt = os.path.getmtime(market_path(county))
    except OSError:
        mt = 0.0
    hit = _market_cache.get(county)
    if hit is None or hit[0] != mt:
        _market_cache[county] = (mt, load_market(county), screen_bands(county))
    return _market_cache[county][1], _market_cache[county][2]


MARKET_KINDS = {"asking": "Asking price", "sale": "Closed sale of this parcel", "comp": "Comparable closed sale"}


def _fnum(v):
    try:
        s = str(v).replace("$", "").replace(",", "").strip()
        return float(s) if s else None
    except (TypeError, ValueError):
        return None


def _market_for(ws_id: int | None, county: str, apn: str, base: dict | None = None) -> dict:
    """The parcel's market facts: the operator's feed file laid under the
    workspace's own entries — the newest asking and last sale win, the comps
    are unioned — in the shape the price card and the ledger read."""
    m = dict(base if base is not None else (_market(county)[0].get(apn) or {}))
    comps = list(m.get("comps") or [])
    for r in (q("select * from market_facts where workspace_id=? and lower(county)=lower(?) and apn=? order by created", (ws_id, county, apn)) if ws_id is not None else []):
        if r["kind"] == "asking":
            m.update({"asking": r["price"], "asking_source": r["source"], "asking_licence": r["licence"], "asking_date": r["date"]})
            if r["acres"]:
                m["acres"] = r["acres"]
        elif r["kind"] == "sale":
            m.update({"last_sale": r["price"], "last_sale_date": r["date"], "last_sale_source": r["source"], "last_sale_licence": r["licence"]})
        else:
            comps.append({"price_per_acre": r["per_acre"], "date": r["date"], "acres": r["acres"], "distance_mi": r["distance_mi"], "source": r["source"], "licence": r["licence"]})
    if comps:
        m["comps"] = comps
    return m


def target_from(ws: dict, params: dict) -> dict:
    use = params.get("use") or ws.get("default_use") or "data_center"
    if use not in rd.TARGETS:
        use = "data_center"
    t = dict(rd.TARGETS[use], use=use)
    params = dict(params)
    for k in ("load_mw", "water_afy", "acres_min", "acres_max"):        # as typed in an address: a figure, or nothing
        try:
            params[k] = float(params.get(k) or 0)
        except (TypeError, ValueError):
            params[k] = -1.0
        if not 0 <= params[k] < 1e9:                                    # (nor "nan", nor "inf")
            raise HTTPException(400, f"{k} is a number of 0 or more")
    lm = params.get("load_mw") or (ws.get("default_load_mw") if use == ws.get("default_use") else None)
    wa = params.get("water_afy") or (ws.get("default_water_afy") if use == ws.get("default_use") else None)
    if lm:
        t["load_mw"] = float(lm)
    if wa:
        t["water_afy"] = float(wa)
    if params.get("acres_min") or params.get("acres_max"):
        lo = float(params.get("acres_min") or t["acres"][0]); hi = float(params.get("acres_max") or max(t["acres"][1], lo * 3))
        t["acres"] = (lo, hi)
    return t


def target_params(request: Request, use: str | None = None) -> dict:
    """The target a per-site route scores against: every field the page's own hash carries
    (use, load_mw, water_afy, acres_min, acres_max) read off the query string, so the Investigate,
    Acquisition, Verification and text routes score the parcel exactly as the site page does —
    not against the use's default band, which can turn a page's LIKELY GO into a NO-GO."""
    d = {k: v for k, v in request.query_params.items() if k in ("use", "load_mw", "water_afy", "acres_min", "acres_max") and v not in (None, "")}
    if use:
        d["use"] = use
    return d


SECTION_LINES = {
    "power": ("power", "fiber", "utilities"),
    "water": ("groundwater", "groundwater_evidence", "aquifer_condition", "usgs_groundwater", "groundwater_planning", "brackish_evidence", "desired_future_conditions", "recoverable_storage", "water_rights", "watermaster", "ccn_release", "water_system", "water_district", "water_use", "groundwater_pumpage", "entity_pumpage", "water_plan", "water_planning_area", "streams", "watershed", "gauge", "reservoir", "dams", "unique_sites", "springs", "flood_history", "nfip_community", "coastal_barrier", "flood_plan", "flash_flood_risk", "low_water_crossings", "drought", "rainfall", "design_storm", "evaporation", "impaired", "tmdl_watershed", "water_quality_monitoring", "disposal_wells", "enhanced_recovery", "carbon_storage", "storage_brine", "daily_injection", "pws_sources", "source_water_protection", "sole_source_aquifer", "municipal_setting", "aquifer_exemption", "outfalls", "general_permits", "tri_releases", "gw_contamination", "oilfield_supply_wells", "oilfield_demand", "unit_water", "frac_activity", "drilling_permits", "frac_water_ahead", "oilfield_water_quality", "brackish_band", "desal_plant", "ul_water", "produced_water_tests", "produced_water_chemistry", "produced_water_permits", "seismic_response_area", "swd_screen", "oil_gas_wellbores", "orphan_wells", "oilfield_violations", "h8_spills", "salinity_trend", "commercial_waste_sites", "usable_water_bound", "groundwater_model", "subsidence", "drillers_reports", "wetlands"),
    "development": ("floodzones", "flood_map_status", "flood_elevations", "wave_action", "flood_map_changes", "terrain",
                    "soil", "geology", "landcover", "wildfire", "severe_weather", "hazard_index", "seismicity",
                    "shaking", "levees", "sea_level", "tide_station", "storm_surge", "radon", "protected", "historic",
                    "mineral_sites", "aggregate_sites", "property_line_wells", "oil_wells", "offset_design",
                    "ul_surface", "state_lease_bids", "state_minerals", "state_lease_terms", "pooled_units",
                    "state_easement_rates", "habitat", "property_line", "environment", "leaking_tanks",
                    "cleanup_programs", "superfund_site", "air", "highland_lakes", "zoning"),
    "transportation": ("road", "highway", "evacuation", "traffic", "rail", "airport"),
    "commercial": ("growth", "project", "incentives", "incentive_geography", "housing_market", "agriculture", "cropland", "tax", "deeds", "city", "schools", "services"),
}


OUTLINE_LINES = ("property_line", "property_line_wells")   # measured from the tract's own line where one is held


def strategy_payload(county: str, apn: str, rec: dict) -> dict:
    """The develop-and-sell-lots payload for one index row, with the index's own copy of the
    score beside it: they are the same function on the same row, so a difference means the
    index was built before the record changed (or under another model version) and says so."""
    try:
        d = sts.develop_lots(county, apn, rec)
    except Exception as e:                       # noqa: BLE001 — shown, not hidden
        return {"strategy": sts.STRATEGY, "label": sts.LABEL, "score": None, "why_none": f"{type(e).__name__}: {e}"}
    idx, ver = rec.get("score.dsl"), rec.get("score.dsl_version")
    d["index"] = {"score": idx, "model_version": ver,
                  "agrees": None if idx is None else (abs(float(idx) - float(d["score"] or 0)) < 0.05 and ver == d["model_version"]),
                  "note": ("this county's index carries no develop-and-sell-lots score (built without --strategy-scores); the search cannot rank on it"
                           if idx is None else None)}
    return d


def site_for(u: dict, county: str, apn: str, target: dict) -> dict:
    """A tract's payload as the person who asks may read it (guest.py): what the workspace has on file goes to an
    outside consultant where a live project of theirs holds the tract, and the negotiation nowhere."""
    if u["role"] != "external":
        return site_payload(county, apn, target, u["workspace_id"])
    return site_payload(county, apn, target, u["workspace_id"] if _on_tract(u, county, apn) else None,
                        theirs=_member_projects(u))


def site_payload(county: str, apn: str, target: dict, ws_id: int | None = None, theirs: list | None = None) -> dict:
    """What a tract's page, its memo and the routes beside them are made of, with what the workspace `ws_id` has on
    file. `theirs` stands for an outside consultant: the live projects they are on (site_for)."""
    await_stores()
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, f"no parcel {apn} in {county} County in the index{_listed_under(county, apn)[0]}")
    county = rec["parcel.county"]
    found = overlay(rec, ws_id, county, apn)
    if theirs is not None and not ws_id:                  # (off the project there is no data room to add a paper to)
        rec["encumbrance.title_read"] = True
    if present.ON:                                        # as the page tells them, and not as a re-score takes them
        rec.update(verify.confirmations(present.answered(found["verifications"]), rec.get("parcel.water_ccn")))
    verifications = found["verifications"]; geo = found["geo"]; pd = found["pads"]; docs = found["docs"]
    r = rd.readiness(rec, target)
    lines = {k: fn(rec) for k, fn in LINES.items()}
    lines = {k: v.replace("**", "") for k, v in lines.items() if v}      # (two readers mark their heads for Markdown)
    ft = fits(rec)
    sc = isc.score(rec)
    cd = isc.card(rec, sc)
    dsl = strategy_payload(county, apn, rec)
    market, bands = _market(county)
    # The acquisition acreage (the district's legal acreage where recorded, else the mapped
    # polygon) — the same figure the search filtered on; the polygon and the discrepancy stay beside it.
    ac = cr.acres_of(rec)
    mk = _market_for(ws_id, county, apn, market.get(apn) or {})
    pc = price_card({"acres": ac, "land_value": rec.get("parcel.land_value"), **(bands.get(apn) or {})}, mk, dev_score=sc.get("score"))
    gates = _gates(county)
    unverified = [g for g in gates if (g.get("status") or "") != "VERIFIED"]
    load_bearing = _rules_at([g for g in gates if str(g.get("severity") or "").upper() in ("MATERIAL", "BLOCKING")], county,
                             ((dsl or {}).get("lots") or {}).get("rows_here"))
    if present.ON:
        load_bearing = present.named_lots(load_bearing, _county_rules(county))
    subs = {k: {"value": getattr(v, "value", None), "confidence": getattr(v, "confidence", None),
                "drivers": list(getattr(v, "drivers", []) or [])[:4], "penalties": list(getattr(v, "penalties", []) or [])[:4]}
            for k, v in (sc.get("subscores") or {}).items()}
    lv = rd._num(rec.get("parcel.land_value")) if hasattr(rd, "_num") else rec.get("parcel.land_value")
    overview = {
        "acres": ac, "polygon_acres": rec.get("parcel.gross_acres"), "legal_acres": rec.get("parcel.legal_acres"),
        "acres_basis": rec.get("parcel.acquisition_acres_basis") or "mapped polygon", "acres_discrepancy_pct": rec.get("parcel.acres_discrepancy_pct"),
        "site_class": isc.site_class(ac or 0) if ac else None, "lon": rec.get("location.lon"), "lat": rec.get("location.lat"),
        "county": county, "in_city": rec.get("parcel.in_city"), "etj_of": rec.get("parcel.etj_of"), "zoning": rec.get("parcel.zoning_code"),
        "zoning_desc": rec.get("parcel.zoning_desc"), "land_value": lv, "land_value_per_acre": (lv / ac if lv and ac else None),
        "owner_is_entity": rec.get("ownership.owner_is_entity"), "owner_out_of_state": rec.get("ownership.owner_out_of_state"),
        "tenure_years": rec.get("ownership.tenure_years"), "recent_buyer": rec.get("parcel.recent_buyer"),
        "tenure_min_years": rec.get("ownership.tenure_min_years"), "tenure_max_years": rec.get("ownership.tenure_max_years"), "tenure_basis": rec.get("ownership.tenure_basis"),
        "grid_upgrade": rec.get("parcel.grid_upgrade"), "grid_upgrade_m": rec.get("parcel.grid_upgrade_m"),
        "roll_new": rec.get("parcel.roll_new"), "roll_owner_changed": rec.get("parcel.roll_owner_changed"),
        **elecprovider.overview(rec),
        "water_ccn": rec.get("parcel.water_ccn"), "sewer_ccn": rec.get("parcel.sewer_ccn"),
        "septic_permits": lcra.septic(rec),              # (where the county does not; None where it does)
        "aquifer": rec.get("parcel.major_aquifer"), "gcd": rec.get("parcel.gcd"), "elev_m": rec.get("parcel.elev_m"), "slope_pct": rec.get("parcel.dem_slope_pct"),
        "sfha_fraction": rec.get("parcel.sfha_fraction"), "floodway_fraction": rec.get("parcel.floodway_fraction"), "flood_zones_checked": bool(rec.get("parcel.flood_zones_checked")),
        "grid_hv_kv": rec.get("parcel.grid_hv_kv"), "grid_hv_m": rec.get("parcel.grid_hv_m"), "substation_m": rec.get("parcel.substation_m"),
        "interstate_m": rec.get("parcel.interstate_m"), "highway_m": rec.get("parcel.highway_m"), "exit_m": rec.get("parcel.exit_m") or rec.get("parcel.interchange_m"),
        "rail_m": rec.get("parcel.rail_m"), "airport_m": rec.get("parcel.airport_m"), "fiber_m": rec.get("parcel.fiber_m"),
        "growth_score": rec.get("parcel.growth_score"), "city_50k_m": rec.get("parcel.city_50k_m"), "town_5k_m": rec.get("parcel.town_5k_m"),
        "drive_exit_min": rec.get("parcel.drive_exit_min"), "drive_town_min": rec.get("parcel.drive_town_min"), "drive_hospital_min": rec.get("parcel.drive_hospital_min"),
    }
    sections = {}
    for k in ("power", "water", "development", "transportation", "commercial", "land"):
        c = r["detail"][k]
        sections[k] = {"score": c["score"], "coverage": c["coverage"], "facts": c["facts"], "estimates": c["estimates"], "confirm": c["confirm"],
                       "penalties": c["penalties"], "lines": {n: lines[n] for n in SECTION_LINES.get(k, ()) if n in lines}}
    out = {"county": county, "apn": apn, "lon": rec.get("location.lon"), "lat": rec.get("location.lat"), "acres": ac,
           "target": r["target"], "readiness": r["readiness"], "verdict": r["verdict"], "reasons": r["reasons"], "coverage": r["coverage"],
           "components": r["components"], "weights": r["weights"], "success_probability": r["success_probability"],
           "facts": r["facts"], "estimates": r["estimates"], "confirm": r["confirm"], "penalties": r["penalties"], "engine_note": r["note"],
           "decisive": r.get("decisive") or [], "order": r.get("order") or [],
           "overview": overview, "sections": sections, "lines": lines,
           "approvals": [x for x in (lcra.row(rec), edwardsplan.row(rec)) if x],
           "fits": [{"key": k, **v, "line": fit_line(v)} for k, v in ft.items()],
           "development_score": {"kind": "industrial", "label": "Industrial development score", "score": sc.get("score"), "band": sc.get("band"),
                                 "confidence": sc.get("confidence"), "why_none": sc.get("why_none"), "subscores": subs},
           # The land-developer strategy score, kept apart from the industrial one above:
           # strategyscore.develop_lots on this same index row — the number the search
           # ranked by (score.dsl) and the memo prints.
           "strategy_scores": {sts.STRATEGY: dsl},
           "card": {k: v for k, v in cd.items() if k in ("flood_risk", "terrain", "road_access", "highway_access", "power", "water", "rail", "wetlands",
                                                            "land_cover", "environment", "zoning", "not_measured", "potential_entitled_value")},
           "price": pc, "gates": {"n": len(gates), "unverified": len(unverified), "load_bearing": load_bearing[:12],
                                  "note": None if gates else f"no encoded county rules for {county} County yet — the lot-yield engine does not score here"},
           "generated": texasday.minute()}
    # hazard context for the comparison table — area and history figures, never a score input
    out["hazards"] = hazards.summary(rec.get("location.lat"), rec.get("location.lon"), rec.get("parcel.tract_geoid"), county)
    out["incentive_geography"] = programgeo.summary(rec.get("parcel.tract_geoid"), rec.get("location.lat"), rec.get("location.lon"))
    out["housing_market"] = housingmarket.summary(rec.get("parcel.tract_geoid"), county, rec.get("location.lat"), rec.get("location.lon"))
    out["flood_protection"] = levees.summary(rec.get("location.lat"), rec.get("location.lon"), county)
    out["registers"] = heritage.summary(rec.get("location.lat"), rec.get("location.lon"))
    out["geometry"] = geometry.summary(geo) if geo else None; out["geometry_facts"] = geometry.facts(geo) if geo else []
    out["pads"] = pads.summary(pd) if pd else None; out["pads_facts"] = pads.facts(pd) if pd else []
    out["dataroom"] = _room(docs)
    enc = found.get("encumbrances")
    out["encumbrances"] = _encumbered(enc) if enc else None
    out["encumbrance_facts"] = encumbrances.facts(enc) if enc else []
    ch = found.get("changes")
    out["changes"] = changes.summary(ch) if ch else None; out["change_facts"] = changes.facts(ch) if ch else []
    try:
        out["timeline"] = timeline.build(rec, target, _county_rules(county))
    except Exception as e:                                                # a timeline that will not build is a note, not a broken page
        out["timeline"] = {"why_none": f"timeline not built ({type(e).__name__})"}
    fields = ("id", "kind", "authority", "status", "question", "sent_at", "response_at", "summary", "result")
    out["verifications"] = [{k: v.get(k) for k in fields} for v in present.answered(verifications)]
    try:
        out["budget"] = costs.budget(rec, r["target"], pc)
        out["residual"] = costs.residual(rec, r["target"], out["budget"])
    except Exception as e:                                                  # noqa: BLE001 — a budget that cannot be priced says so, never breaks the page
        out["budget"], out["residual"] = {"lines": [], "why_none": f"not priced: {e}"}, {"why_none": "no budget"}
    out["values"] = values.ledger(rec, mk, pc, out.get("residual"))
    if present.ON:      # what is verified is read off the sources as filed, and they are told as the market's page does
        told = values.ledger(rec, present.sourced(mk), pc, out.get("residual"))
        for e, t in zip(out["values"]["entries"], told["entries"]):
            e["source"], e["licence"] = t["source"], t["licence"]
    out["value_facts"] = values.facts(out["values"])
    top = out["values"]["summary"]
    if theirs is not None and not ws_id and not (top["asking"] or top["last_sale"] or top["comps"]):
        top["headline"] = top["headline"].replace("no price on file beyond the roll",
                                                  "no price beyond the roll's is shown to you")
        out["value_facts"] = out["value_facts"][:-1]     # (its last line says that none is on file)
    try:
        out["incentives"] = incentives.build(rec, target, out.get("budget"), out.get("residual")); out["incentive_facts"] = incentives.facts(out["incentives"])
    except Exception as e:                                          # a programmes file that will not load must not take the page down
        out["incentives"] = None; out["incentive_facts"] = [f"incentives not read: {e}"]
    try:
        out["power_economics"] = power_econ.build(rec, target); out["power_facts"] = power_econ.facts(out["power_economics"])
    except Exception as e:
        out["power_economics"] = None; out["power_facts"] = [f"power economics not read: {e}"]
    if ws_id:
        plan = research.merge(research.unknowns(out), verifications, _research_rows(ws_id, county, apn), docs, rec)
        told = present.listed(plan); out["research"] = research.progress(told, len(plan) - len(told))
        fields = ("component", "question", "authority", "method", "status")
        out["research"]["questions"] = [{k: qn.get(k) for k in fields} for qn in told]
        out["research_facts"] = research.facts(out["research"])
    else:
        out["research"], out["research_facts"] = None, []
    try:                                             # one record per finding: the same ids on the page, the comparison and the memo
        out["evidence"] = evidence_mod.findings(out, outline.cached(county, apn))
        told = present.listed(out["evidence"])      # what a presentation shows of it, counted
        out["evidence_summary"] = evidence_mod.summary(told, len(out["evidence"]) - len(told))
    except Exception as e:                           # noqa: BLE001 — the register is a view of the page; it never takes the page down
        out["evidence"], out["evidence_summary"] = [], {"n": 0, "by_status": {}, "registered": 0, "error": type(e).__name__}
    out["analysis"] = memo_mod.analysis(out)
    out["diligence"] = memo_mod.diligence(out)
    return _as_read(out, ws_id, theirs)


def _as_read(out: dict, ws_id: int | None, theirs: list | None) -> dict:
    """The parts of a tract's payload that depend on who reads it, written into it: the saved investment model, the
    negotiation, what the network knows, the next steps and the pipeline (`theirs` as in site_payload)."""
    county, apn = out["county"], out["apn"]
    if theirs is not None:                               # what is not told to a consultant is said, never told as none
        out["kept_back"] = {"deal": guest.DEAL, **({} if ws_id else {"file": guest.FILE})}
    saved = q("select id, name, deal, inputs_json, outputs_json, created from models where workspace_id=? and "
              "lower(county)=lower(?) and apn=? order by created desc", (ws_id, county, apn)) if ws_id else []
    fm = next((m for m in saved if theirs is None or not guest.priced(db.loads(m["inputs_json"]))), None)
    if fm:
        fo = db.loads(fm.pop("outputs_json", None)) or {}
        out["feasibility"] = {"id": fm["id"], "name": fm["name"], "deal": fm["deal"], "created": fm["created"], "verdict": fo.get("verdict"), "text": fo.get("text") or [],
                              "base": {k: v for k, v in (fo.get("cases") or {}).get("base", {}).items() if k != "flows"}, "sensitivity": fo.get("sensitivity") or []}
    else:
        out["feasibility"] = None
    out["acquisition"], out["acquisition_facts"] = (
        _acq_summary(ws_id, county, apn) if ws_id and theirs is None else (None, []))
    if ws_id and theirs is None:                         # the network is not a consultant's to read (/api/knowledge)
        try:
            known = knowledge.aggregate(present.heard(knowledge.entries(q, ws_id)))
            pool = _pooled() if _ws_shares(ws_id) else None
            out["knowledge"] = knowledge.for_site(known, out["overview"], county, pool)
            out["knowledge_facts"] = knowledge.facts(out["knowledge"])
        except Exception as e:                                          # the network is a read-back, never a reason the page fails
            out["knowledge"], out["knowledge_facts"] = None, [f"knowledge network not read: {type(e).__name__}"]
    else:
        out["knowledge"], out["knowledge_facts"] = None, []
    out["next_actions"] = memo_mod.next_actions(out)
    if ws_id:
        out["pipeline"] = q("select s.id, s.project_id, p.name as project, coalesce(p.archived, 0) as archived, s.stage, s.stage_reason, s.stage_at from sites s left join projects p on p.id=s.project_id "
                            "where s.workspace_id=? and lower(s.county)=lower(?) and s.apn=? order by s.updated desc", (ws_id, county, apn))
        if theirs is not None:
            out["pipeline"] = guest.reasons([s for s in out["pipeline"] if s["project_id"] in theirs])
        present.marked(out["pipeline"], "stage_reason")
    return out


def _encumbered(e: dict) -> dict:
    """The encumbrance layer's summary, with how many of the commitment's exceptions a presentation leaves out."""
    s = encumbrances.summary(e)
    n = present.left_out(s.get("recorded") or [])
    return {**s, "not_shown": n} if n else s


AREA_MAX_DEG = 6.0          # a drawn box wider or taller than this is most of the state; a county list says that better
AREA_MAX_MI = 250.0         # and a drawn circle no larger than this


def search_area(d) -> dict | None:
    """The area a search is screened inside, as the map sends it: `{"bbox": [west, south, east, north]}`
    from the view or a drawn rectangle, or `{"circle": [lon, lat, miles]}` from a dropped pin. Degrees,
    checked for shape and size; it narrows whatever the sentence already said, never widens it."""
    if d is None or d == {}:
        return None
    if not isinstance(d, dict):
        raise HTTPException(400, "area is an object with a bbox or a circle")
    if ("bbox" in d) == ("circle" in d):
        raise HTTPException(400, "area carries a bbox ([west, south, east, north]) or a circle ([lon, lat, miles]), one of the two")
    def nums(k: str, n: int) -> list:
        v = d[k]
        if not isinstance(v, (list, tuple)) or len(v) != n:
            raise HTTPException(400, f"area {k} is {n} numbers")
        try:
            return [float(x_) for x_ in v]
        except (TypeError, ValueError):
            raise HTTPException(400, f"area {k} is {n} numbers") from None
    if "bbox" in d:
        x0, y0, x1, y1 = nums("bbox", 4)
        if not (-180 <= x0 < x1 <= 180 and -90 <= y0 < y1 <= 90):
            raise HTTPException(400, "area bbox is [west, south, east, north] in degrees, west under east and south under north")
        if x1 - x0 > AREA_MAX_DEG or y1 - y0 > AREA_MAX_DEG:
            raise HTTPException(400, f"that box is wider than {AREA_MAX_DEG:g}° — zoom in, or name the counties in the sentence")
        w_mi = (x1 - x0) * 111.32 * math.cos(math.radians((y0 + y1) / 2)) / 1.609344
        h_mi = (y1 - y0) * 110.54 / 1.609344
        # Whole miles round a drawn box away: zoom in and a real half-mile
        # selection read "about 0 by 0 miles", which is the map telling the
        # user their own box is nothing. Same ladder as the acreage line.
        return {"bbox": [x0, y0, x1, y1],
                "label": f"inside the area on the map (about {rd.figure(w_mi)} by {rd.figure(h_mi)} miles)"}
    cx, cy, r = nums("circle", 3)
    if not (-180 <= cx <= 180 and -90 <= cy <= 90):
        raise HTTPException(400, "area circle is [lon, lat, miles]")
    if not (0.1 <= r <= AREA_MAX_MI):
        raise HTTPException(400, f"an area circle's radius is 0.1 to {AREA_MAX_MI:g} miles")
    return {"circle": [cx, cy, r], "label": f"within {r:g} miles of the point on the map"}


SCENARIO_KEYS = {                                   # what a scenario may change on a parsed profile: key → (label, unit, low, high)
    "load_mw": ("load", "MW", 0, 5000), "water_afy": ("water", "acre-ft/yr", 0, 100000), "acres_min": ("acres at least", "acres", 0, 100000), "acres_max": ("acres at most", "acres", 1, 200000),
    "transmission_max_mi": ("transmission within", "mi", 0.1, 100), "transmission_min_kv": ("transmission of at least", "kV", 12, 765), "substation_max_mi": ("substation within", "mi", 0.1, 100),
    "interstate_max_mi": ("interstate within", "mi", 0.1, 200), "exit_max_mi": ("freeway exit within", "mi", 0.1, 200), "rail_max_mi": ("rail within", "mi", 0.1, 100), "pipeline_max_mi": ("pipeline within", "mi", 0.1, 100), "hospital_max_mi": ("hospital within", "mi", 0.1, 200),
    "flood_max_pct": ("floodplain at most", "%", 0, 100), "floodway_max_pct": ("floodway at most", "%", 0, 100), "slope_max_pct": ("slope at most", "%", 0, 100), "min_readiness": ("readiness at least", "", 0, 100), "fiber_max_mi": ("fiber within", "mi", 0.1, 100)}
SCENARIO_KEYS |= {f"{thing}_min_mi": (f"{'freeway exit' if thing == 'exit' else thing} no closer than", "mi", 0.1, 200)
                  for thing in cr.THINGS}


def scenario_overrides(d) -> dict:
    """The overrides a scenario body may carry, each checked; anything else is refused."""
    out = {}
    if not isinstance(d, dict):
        return out
    for k, v in d.items():
        if k not in SCENARIO_KEYS:
            raise HTTPException(400, f"a scenario may change {', '.join(SCENARIO_KEYS)} — not {k}")
        if v is None or v == "":
            out[k] = None; continue
        try:
            f = float(v)
        except (TypeError, ValueError):
            raise HTTPException(400, f"{k} must be a number")
        lo, hi = SCENARIO_KEYS[k][2], SCENARIO_KEYS[k][3]
        if not (lo <= f <= hi):
            raise HTTPException(400, f"{k} must be between {lo} and {hi}")
        out[k] = f
    return out


def scenario_label(ov: dict) -> str:
    bits = []
    for k, v in ov.items():
        label, unit = SCENARIO_KEYS[k][0], SCENARIO_KEYS[k][1]
        bits.append(f"{label} dropped" if v is None else f"{label} {v:g}{(' ' + unit) if unit and unit != '%' else unit}")
    return "; ".join(bits) or "as asked"


def _own_use(p: dict, use: str | None) -> dict:
    """A sentence as read, with the workspace's own use where it names none, and saying so."""
    if not p.get("use_stated"):
        p["use"] = use or "data_center"
        p["understood"] = [u for u in p["understood"] if not u.startswith("use not stated")]
        p["understood"].insert(0, f"use: {rd.TARGETS[p['use']]['label']} (the workspace default — say 'data center', 'industrial', 'residential' or 'land' to change it)")
    return p


def asked_as(text: str, area: dict | None, ov: dict | None) -> str | None:
    """An ask as a county's document names it: its words, the map area that it was counted inside, its what-if."""
    also = [area["label"]] if area else []
    return "; ".join([text, *also, *([f"what-if: {scenario_label(ov)}"] if ov else [])]) if text else None


def run_search(text: str, ws: dict, limit: int = SEARCH_LIMIT, project_id: int | None = None,
               overrides: dict | None = None, area: dict | None = None, cached: bool = True) -> dict:
    # Callers validate the project id against the caller (client_project_id);
    # the pipeline read below ALSO scopes to this workspace, so a caller that
    # forgets cannot reach across accounts. Two locks on one door, because the
    # first one was missing for the whole life of this route.
    p = _own_use(cr.parse(text), ws.get("default_use"))
    if p["use"] == ws.get("default_use"):
        p["load_mw"] = p["load_mw"] or ws.get("default_load_mw"); p["water_afy"] = p["water_afy"] or ws.get("default_water_afy")
    if overrides:
        for k, v in overrides.items():
            p[k] = v
        p["scenario"] = overrides
        p["understood"].append("scenario: " + scenario_label(overrides))
    if area:
        # the map's own screen: it replaces whatever region the sentence drew and narrows a county list rather than widening it
        cr.inside(p, area)
        p["area"] = {k_: v_ for k_, v_ in area.items() if k_ in ("bbox", "circle", "label")}
        p["region_label"] = area["label"]
        p["understood"].append(area["label"] + (" (the counties named still apply)" if p.get("counties") else ""))
    key = (json.dumps({k: v for k, v in p.items() if k not in ("understood", "ignored", "text")}, sort_keys=True), limit)
    hit = _search_cache.get(key) if cached else None
    if hit and now() - hit["at"] < 900:
        # every workspace's searches share the cache: the sentence, and what was read of it, are its own asker's
        # (until 2026-12-26 another customer whose search reads the same was given the first one's sentence)
        f = json.loads(json.dumps(hit["f"])); f["profile"].update({k: p[k] for k in ("text", "understood", "ignored")})
    else:
        with _index_lock:
            # the presentation mode lists the tracts that meet the stated requirements by county and acreage, unranked
            if present.ON:
                p["acres_basis"] = "either"             # the roll's acreage or the drawn outline's, whichever is larger (present.MIN_ACRES)
            f = cr.facts_list(p, index_con(), limit=10000, index_dir=INDEX) if present.ON else cr.funnel(p, index_con(), limit=limit, index_dir=INDEX)
        _search_cache[key] = {"at": now(), "f": json.loads(json.dumps(f))}
        if len(_search_cache) > 40:
            _search_cache.pop(next(iter(_search_cache)))
    if present.ON:                                       # the defaults the screen applied, said in words (the SQL itself stays private)
        f["defaults"] = [label for col, label in (("floodway_fraction", "under a quarter regulatory floodway"), ("protected_area_kind", "not public protected land"))
                         if col in (f.get("where") or "")]
        f["profile"]["not_shown"] = present.unsaid(f["profile"])
    f["where"] = None
    if project_id:
        have = {(s["county"].lower(), s["apn"]): s["stage"]
                for s in q("select county, apn, stage from sites where project_id=? and workspace_id=?",
                           (project_id, ws.get("id")))}
        for row in f["tier1"] + f["qualified_rows"]:
            row["stage"] = have.get((row["county"].lower(), row["apn"]))
    return f


# --------------------------------------------------------------------- auth --

API_RATE = (300, 300)                       # a bearer key: this many requests in this many seconds, then 429 with Retry-After
_api_hits: dict[str, list] = {}
_api_lock = threading.Lock()


def _api_limited(key: str) -> int:
    """Seconds until a key may call again, or 0 if it may now. A sliding window per
    key hash — the key itself is never held — so one runaway integration cannot
    take the funnel from every workspace."""
    import hashlib
    kh = hashlib.sha256(key.encode()).hexdigest()
    limit, window = API_RATE
    t = now()
    with _api_lock:
        hits = [h for h in _api_hits.get(kh, []) if t - h < window]
        if len(hits) >= limit:
            _api_hits[kh] = hits
            return int(hits[0] + window - t) + 1
        hits.append(t); _api_hits[kh] = hits
        if len(_api_hits) > 500:
            _api_hits.pop(next(iter(_api_hits)))
    return 0


def current(request: Request) -> dict:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer acre_"):
        key = auth.split(None, 1)[1].strip()
        with _dblock:
            ws = db.workspace_for_key(_dbcon, key)
        if not ws:
            raise HTTPException(401, "invalid API key")
        wait = _api_limited(key)
        if wait:
            raise HTTPException(429, f"API rate limit: {API_RATE[0]} requests in {API_RATE[1] // 60} minutes — retry in {wait} s", headers={"Retry-After": str(wait)})
        scope = ws.pop("key_scope", None) or "write"; kname = ws.pop("key_name", None)
        return {"id": None, "email": "api-key", "name": ws["name"] + " API", "role": "viewer" if scope == "read" else "analyst",
                "workspace_id": ws["id"], "api": True, "scope": scope, "key_name": kname, "workspace": ws}
    with _dblock:
        u = db.user_for_token(_dbcon, request.cookies.get(COOKIE))
    if not u:
        raise HTTPException(401, "sign in")
    if u.get("must_change") and request.url.path not in ("/api/me", "/api/password", "/api/logout") and not (request.method == "GET" and request.url.path == "/api/workspace"):
        # until the temporary password is replaced, only the Settings page's own reads answer — the workspace read it draws the password card from, and nothing that writes
        raise HTTPException(403, "set a password of your own first (Settings)")
    u["workspace"] = q1("select * from workspaces where id=?", (u["workspace_id"],))
    if (u["workspace"] or {}).get("require_2fa") and not u.get("totp_enabled") and request.url.path not in TFA_OPEN and not (request.method == "GET" and request.url.path == "/api/workspace"):
        # the workspace requires the second factor: until this person sets one up, only their session, the password change and the Settings reads answer
        raise HTTPException(403, REQUIRE_2FA_MSG)
    if u["role"] == "external":
        u["workspace"] = guest.workspace(u["workspace"])
    return u


def require(u: dict, *roles: str) -> None:
    if u["role"] not in roles:
        raise HTTPException(403, f"this needs one of: {', '.join(roles)} (you are {u['role']})")


def project_for(u: dict, project_id: int) -> dict:
    p = q1("select * from projects where id=? and workspace_id=?", (project_id, u["workspace_id"]))
    if not p:                                            # (a consultant is not told that there is none of that number)
        raise HTTPException(*((403, "you are not on this project") if u["role"] == "external"
                              else (404, "no such project")))
    if u["role"] == "external" and p["id"] not in _member_projects(u):
        was = p["archived"] and q1("select 1 as ok from project_members where project_id=? and user_id=?",
                                   (p["id"], u["id"]))
        raise HTTPException(403, "archived projects are the workspace's own" if was else "you are not on this project")
    return p


def client_project_id(u: dict, value, field: str = "project_id") -> int | None:
    """A project id a CLIENT sent, checked against the signed-in customer.

    THE RULE THIS EXISTS TO ENFORCE: an id in a request body is a request, not
    a permission. Every /api/projects/{pid} route already ran project_for on
    its path id; the routes that take a project id in the BODY did not, and an
    integer is trivially guessable. A customer who posted somebody else's
    project id got that project's pipeline stages back from /api/search, that
    project's name and target rendered into a memo from /api/reports, and a
    saved search of their own permanently bound to it.

    project_for answers 404 for a project in another workspace — the same
    answer as a project that does not exist, which is the right one: whether a
    given id exists in someone else's account is itself information.
    """
    if value is None:
        return None
    if not (isinstance(value, int) and not isinstance(value, bool)):
        raise HTTPException(400, f"{field} is a project's id")
    project_for(u, int(value))
    return int(value)


def client_site(u: dict, value, field: str = "site_id") -> dict | None:
    """A site id a CLIENT sent, resolved within the signed-in customer only.

    Same rule, same reason: /api/reports took a site_id from its body, read
    that site's project, and then wrote a report row and a site_events row
    against it. A site in another workspace is a 404, and a site in a project
    this person is not on is refused by project_for exactly as it is on the
    site's own route.
    """
    if value is None:
        return None
    if not (isinstance(value, int) and not isinstance(value, bool)):
        raise HTTPException(400, f"{field} is a site's id")
    return _saved_site(u, int(value))


def _saved_site(u: dict, sid: int) -> dict:
    """A site of the workspace by its number, for a person who may read it: a consultant reads those of the live
    projects they are on, and a site in no project is the workspace's own."""
    s = q1("select * from sites where id=? and workspace_id=?", (sid, u["workspace_id"]))
    if u["role"] == "external" and not (s or {}).get("project_id"):              # (as in project_for)
        raise HTTPException(403, "you are not on this project")
    if not s:
        raise HTTPException(404, "no such site")
    if s.get("project_id"):
        project_for(u, s["project_id"])
    return s


def visible_projects_sql(u: dict) -> tuple[str, tuple]:
    if u["role"] == "external":
        return ("select p.* from projects p join project_members m on m.project_id=p.id where p.workspace_id=? and m.user_id=? and p.archived=0 order by p.updated desc",
                (u["workspace_id"], u["id"]))
    return ("select * from projects where workspace_id=? and archived=0 order by updated desc", (u["workspace_id"],))


def _s(v, limit: int = 4000) -> str:
    """A body's text field as text: a string trimmed, a number written out, anything else (a list, an object, a null, a boolean) empty —
    so a wrong type from a client is a 400 with a reason at the route, never a 500 from a method the type does not have."""
    if v is None or isinstance(v, (dict, list, bool)):
        return ""
    return str(v).strip()[:limit]


def _ids(v, cap: int = 200, what: str = "ids") -> list[int]:
    """A body's list of ids as ints: not a list, not integers or past the cap is a 400."""
    if not isinstance(v, list) or len(v) > cap or not all(isinstance(i, int) and not isinstance(i, bool) and 0 < i < 2 ** 53 for i in v):
        raise HTTPException(400, f"{what} is a list of up to {cap} ids")
    return v


def _limit(v, default: int, cap: int = 60000) -> int:
    n = _fnum(v)
    return min(int(n), cap) if n and n > 0 else default


async def body(request: Request) -> dict:
    """The JSON body, and only a JSON body: a cross-site form post (text/plain)
    is read as empty, whatever it carries."""
    if not (request.headers.get("content-type") or "").lower().startswith("application/json"):
        return {}
    try:
        d = await request.json()
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def _client(request: Request) -> str:
    """The client address the sign-in throttle keys on. Behind a proxy it is the LAST
    entry of X-Forwarded-For — the one the proxy in front of the portal appended —
    never the first, which is whatever the client chose to send (Caddy and nginx both
    append, so the first entry of a forged header would let a caller pick a fresh
    address for every twenty attempts)."""
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        parts = [x.strip() for x in fwd.split(",") if x.strip()]
        if parts:
            return parts[-1]
    return request.client.host if request.client else "?"


def _agent(request: Request) -> str:
    """The device a session was opened from, as a short label read off the user agent — the browser and the system, never the string itself."""
    ua = request.headers.get("user-agent") or ""
    browser = next((n for k, n in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari"), ("curl/", "curl"), ("python-requests", "Python"), ("httpx", "Python")) if k in ua), "")
    system = next((n for k, n in (("Windows", "Windows"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Mac OS", "macOS"), ("CrOS", "ChromeOS"), ("Linux", "Linux")) if k in ua), "")
    return f"{browser} on {system}" if browser and system else browser or system or "unknown device"


def _throttled(keys: tuple) -> bool:
    t = now()
    for k in keys:
        n, until = _login_fails.get(k, (0, 0))
        if n >= LOGIN_FAILS[k[0]] and t < until:
            return True
    return False


def _failed(keys: tuple) -> None:
    t = now()
    for k in keys:
        n, until = _login_fails.get(k, (0, 0))
        n = n + 1 if t < until else 1
        _login_fails[k] = (n, t + (LOGIN_LOCK if n >= LOGIN_FAILS[k[0]] else LOGIN_WINDOW))
    if len(_login_fails) > 5000:
        for k in [k for k, (n, until) in _login_fails.items() if t >= until][:2500]:
            _login_fails.pop(k, None)


@app.post("/api/login")
async def login(request: Request):
    d = await body(request)
    email = _s(d.get("email"), 200).lower()
    keys = (f"e:{email}", f"a:{_client(request)}")
    if _throttled(keys):
        raise HTTPException(429, "too many attempts — wait ten minutes")
    with _dblock:
        u = db.check_password(_dbcon, email, _s(d.get("password"), 1000))
    if not u:
        _failed(keys)
        raise HTTPException(401, "that email and password do not match")
    if u.get("totp_enabled"):
        # the second factor: the password is right, and the sign-in still waits for the current code from the person's authenticator
        code = str(d.get("code") or "").strip()
        if not code:
            raise HTTPException(401, SECOND_FACTOR_MSG)
        counter = totp.verify(u.get("totp_secret") or "", code, last=u.get("totp_last"))
        if counter is None:
            _failed(keys)
            raise HTTPException(401, "that code is not right, or has already been used — wait for the next one")
        x("update users set totp_last=? where id=?", (counter, u["id"]))
    with _dblock:
        token = db.open_session(_dbcon, u["id"], agent=_agent(request), ip=_client(request))
    for k in keys:
        _login_fails.pop(k, None)
    for k in ("pw_hash", "salt", "totp_secret", "cal_token"):
        u.pop(k, None)
    db.log(_dbcon, u["workspace_id"], u["id"], f"{u['email']} signed in")
    ws = q1("select * from workspaces where id=?", (u["workspace_id"],))
    resp = JSONResponse({"user": u, "workspace": guest.workspace(ws) if u["role"] == "external" else ws})
    secure = COOKIE_SECURE or request.url.scheme == "https" or (request.headers.get("x-forwarded-proto") or "").lower() == "https"
    resp.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=secure, max_age=14 * 86400, path="/")
    return resp


@app.post("/api/logout")
def logout(request: Request):
    tok = request.cookies.get(COOKIE)
    if tok:
        x("delete from sessions where token=?", (db.session_key(tok),))
    resp = JSONResponse({"ok": True}); resp.delete_cookie(COOKIE, path="/")
    return resp


@app.get("/api/me")
def me(request: Request):
    u = current(request)
    return {"user": {k: v for k, v in u.items() if k != "workspace"}, "workspace": u["workspace"], "index": index_status(),
            "stages": db.STAGES, "roles": db.ROLES, "targets": rd.TARGETS, "unread_alerts": unread_alerts(u)}


# ------------------------------------------------------------ second factor --
# totp.py: a six-digit time-based code (RFC 6238) after the password, turned
# on by each person under Settings. The secret never leaves the store after
# setup, a code is accepted once, the password turns it off, and an admin can
# reset a locked-out colleague from the Team page.

SECOND_FACTOR_MSG = "second factor: enter the six-digit code from your authenticator app"
REQUIRE_2FA_MSG = "your workspace requires a second factor — set it up under Settings before you go on"
TFA_OPEN = ("/api/me", "/api/logout", "/api/password", "/api/2fa/setup", "/api/2fa/enable")   # what answers a person the workspace's requirement still holds back


def _person(u: dict) -> None:
    if u.get("api"):
        raise HTTPException(403, "a bearer key has no second factor")


@app.post("/api/2fa/setup")
def tfa_setup(request: Request):
    u = current(request); _person(u)
    secret = totp.new_secret()
    x("update users set totp_secret=?, totp_enabled=0, totp_last=null where id=?", (secret, u["id"]))
    return {"secret": secret, "uri": totp.uri(secret, u["email"]), "digits": totp.DIGITS, "period": totp.STEP,
            "note": "add the key to your authenticator app, then enter the code it shows to turn the second factor on"}


@app.post("/api/2fa/enable")
async def tfa_enable(request: Request):
    u = current(request); _person(u); d = await body(request)
    row = q1("select totp_secret, totp_enabled from users where id=?", (u["id"],))
    if not row or not row["totp_secret"]:
        raise HTTPException(400, "set the second factor up first")
    if row["totp_enabled"]:
        return {"enabled": True}
    counter = totp.verify(row["totp_secret"], _s(d.get("code"), 12))
    if counter is None:
        raise HTTPException(400, "that code is not right — check the phone's clock and try the next one")
    x("update users set totp_enabled=1, totp_last=? where id=?", (counter, u["id"]))
    db.log(_dbcon, u["workspace_id"], u["id"], f"{u['email']} turned the second factor on")
    return {"enabled": True}


@app.post("/api/2fa/disable")
async def tfa_disable(request: Request):
    u = current(request); _person(u); d = await body(request)
    with _dblock:
        ok = db.check_password(_dbcon, u["email"], _s(d.get("password"), 1000))
    if not ok:
        raise HTTPException(401, "your password is needed to turn the second factor off")
    x("update users set totp_secret=null, totp_enabled=0, totp_last=null where id=?", (u["id"],))
    db.log(_dbcon, u["workspace_id"], u["id"], f"{u['email']} turned the second factor off")
    return {"enabled": False}


@app.post("/api/password")
async def password(request: Request):
    u = current(request); d = await body(request)
    if u.get("api"):
        raise HTTPException(403, "keys have no password")
    pw_ = d.get("password"); pw: str = pw_ if isinstance(pw_, str) else ""
    if len(pw) < 10 or len(pw) > 1000:
        raise HTTPException(400, "use at least ten characters (and at most a thousand)")
    with _dblock:
        db.set_password(_dbcon, u["id"], pw)
    # every other session of this user ends with the old password
    x("delete from sessions where user_id=? and token<>?", (u["id"], db.session_key(request.cookies.get(COOKIE) or "")))
    return {"ok": True}


@app.get("/api/locate")
def locate_parcel(request: Request, q_: str = Query("", alias="q")):
    """A street address or a pair of coordinates → the point, the tract that it lies on, and the parcels of the index
    whose centroids lie nearest it. An address is one public request to the Census Bureau's geocoder (the typed line and
    nothing else); coordinates in either order are read here. The index holds the outline of a tract of 40 acres and
    more (`on_it` marks one that the point is on); a smaller parcel is found by its centroid alone, within a radius and
    with the distance to it, and the site page settles which of them the point is on."""
    current(request)
    text = (q_ or "").strip()
    if not text:
        raise HTTPException(400, "type a street address, or a pair of coordinates")
    if len(text) > locate.MAX_LEN:
        raise HTTPException(400, f"an address is at most {locate.MAX_LEN} characters")
    try:
        pt = locate.resolve(text)
    except Exception as e:                                   # the geocoder did not answer: say so, never a stack
        raise HTTPException(502, f"the geocoder did not answer ({type(e).__name__}); try a pair of coordinates, or the county and account") from e
    if not pt:
        raise HTTPException(404, "no address matched — check the street, the city and the state, or type coordinates")
    if pt.get("outside_texas"):
        raise HTTPException(404, f"{pt['address']} is outside Texas; the index covers Texas parcels")
    files = [(c, _county_file(c)) for c in locate.counties(pt["lon"], pt["lat"])]
    with _index_lock:            # one connection serves every reader, and two at once could be handed each other's rows
        on = locate.holding(index_con(), files, pt["lon"], pt["lat"])
        near, radius = locate.nearest(index_con(), pt["lon"], pt["lat"])
    under = {(p["county"], p["apn"]) for p in on or []}
    parcels = [*(on or []), *(p for p in near if (p["county"], p["apn"]) not in under)][:locate.LIMIT]
    return {"query": text, "point": pt, "parcels": parcels, "radius_m": radius, "note": locate.note(on)}


@app.get("/api/sessions")
def sessions(request: Request):
    """Where this person is signed in: every live session of theirs — the device, the address, when it was opened and last used — with this one marked."""
    u = current(request)
    if u.get("api"):
        raise HTTPException(403, "a key has no session")
    rows = q("select rowid as id, created, last_seen, expires, agent, ip from sessions where user_id=? and expires>? order by coalesce(last_seen, created) desc", (u["id"], now()))
    for r in rows:
        r["this"] = r["id"] == u.get("session_id")
    return {"sessions": rows, "this": u.get("session_id")}


@app.delete("/api/sessions/{sid}")
def session_end(request: Request, sid: int):
    """End one of this person's other sessions — the current one ends by signing out."""
    u = current(request)
    if u.get("api"):
        raise HTTPException(403, "a key has no session")
    if sid == u.get("session_id"):
        raise HTTPException(400, "sign out to end this session")
    if not q1("select 1 as ok from sessions where rowid=? and user_id=?", (sid, u["id"])):
        raise HTTPException(404, "no such session of yours")
    x("delete from sessions where rowid=? and user_id=?", (sid, u["id"]))
    db.log(_dbcon, u["workspace_id"], u["id"], f"{u['email']} ended one of their sessions")
    return {"ok": True}


@app.post("/api/sessions/end_others")
def sessions_end_others(request: Request):
    """Sign out everywhere else: every session of this person but the one asking."""
    u = current(request)
    if u.get("api"):
        raise HTTPException(403, "a key has no session")
    n = int((q1("select count(*) as n from sessions where user_id=? and rowid<>?", (u["id"], u.get("session_id") or -1)) or {}).get("n") or 0)
    x("delete from sessions where user_id=? and rowid<>?", (u["id"], u.get("session_id") or -1))
    if n:
        db.log(_dbcon, u["workspace_id"], u["id"], f"{u['email']} signed out everywhere else ({n} session{'s' if n != 1 else ''})")
    return {"ok": True, "ended": n}


# ------------------------------------------------------------------- search --

def mark_pipeline(u: dict, f: dict) -> None:
    """Every result row says where the parcel already sits in the workspace's pipelines — its furthest stage, and the project —
    so a list does not re-find a site the team rejected last week without saying so."""
    rows = list(f.get("tier1") or []) + list(f.get("qualified_rows") or [])
    if not rows:
        f["in_pipeline"] = 0; return
    rank = {st: i for i, st in enumerate(db.STAGES)}
    held: dict = {}
    for s_ in q("select s.county, s.apn, s.stage, p.name as project from sites s left join projects p on p.id=s.project_id where s.workspace_id=?", (u["workspace_id"],)):
        k = (str(s_["county"]).lower(), s_["apn"]); cur = held.get(k)
        if cur is None or rank.get(s_["stage"], -1) > rank.get(cur["stage"], -1):
            held[k] = {"stage": s_["stage"], "project": s_["project"]}
    seen: set = set(); n = 0
    for r in rows:
        h = held.get((str(r.get("county") or "").lower(), r.get("apn")))
        if h:
            r["stage"] = h["stage"]; r["project"] = h["project"]
            if id(r) not in seen:
                seen.add(id(r)); n += 1
    f["in_pipeline"] = n


@app.post("/api/search")
async def search(request: Request):
    u = current(request); require(u, "admin", "analyst", "viewer"); d = await body(request)
    text = _s(d.get("text"))
    if not text:
        raise HTTPException(400, "say what you are trying to find")
    require_index("a search")
    t0 = now()
    ov = scenario_overrides(d.get("overrides")); ar = search_area(d.get("area"))
    f = run_search(text, u["workspace"], limit=_limit(d.get("limit"), SEARCH_LIMIT),
                   project_id=client_project_id(u, d.get("project_id")), overrides=ov or None, area=ar)
    f["seconds"] = round(now() - t0, 1)
    mark_pipeline(u, f)
    prewarm_counties(dict.fromkeys(r.get("county") for r in (list(f.get("tier1") or []) + list(f.get("qualified_rows") or []))[:40]))
    if not u.get("api"):
        n = f.get("matched") or 0
        db.log(_dbcon, u["workspace_id"], u["id"], f"searched: {text[:120]} → "
               + (f"{n:,} tract{' meets' if n == 1 else 's meet'} it" if present.ON
                  else f"{f['qualified']:,} qualified, {len(f['tier1'])} Tier 1"))
    return f


@app.post("/api/search/counties")
async def search_counties(request: Request):
    """Where to look: the parcels that meet the ask's hard requirements, county by county, with
    each county's median acreage and median distance to high-voltage transmission. One group-by
    over the same screen the funnel counts — no readiness is scored, so it says where the
    inventory is, not which parcel to buy."""
    u = current(request); require(u, "admin", "analyst", "viewer"); d = await body(request)
    text = _s(d.get("text"))
    if not text:
        raise HTTPException(400, "say what you are trying to find")
    ov = scenario_overrides(d.get("overrides")); ar = search_area(d.get("area"))
    p = cr.parse(text)
    if not p.get("use_stated"):
        p["use"] = u["workspace"].get("default_use") or "data_center"
    for k, v in (ov or {}).items():
        p[k] = v
    if ar:
        cr.inside(p, ar)
    if present.ON:
        p["acres_basis"] = "either"                     # the same basis as the presentation's list (run_search), so the counts agree
    key = json.dumps({k: v for k, v in p.items() if k not in ("understood", "ignored", "text")}, sort_keys=True)
    hit = _counties_cache.get(key)
    t0 = now()
    if hit and now() - hit["at"] < 900:
        out = json.loads(json.dumps(hit["out"]))
    else:
        with _index_lock:
            out = cr.by_county(p, index_con(), index_dir=INDEX)
        _counties_cache[key] = {"at": now(), "out": json.loads(json.dumps(out))}
        if len(_counties_cache) > 20:
            _counties_cache.pop(next(iter(_counties_cache)))
    have = index_counties()
    for row in out["counties"]:
        row["parcels"] = have.get(row["county"])
        row["per_1k"] = round(1000 * row["matched"] / row["parcels"], 2) if row.get("parcels") else None
        row["rules"] = county_rules_flag(row["county"])
    out["rules_own"] = sum(1 for r_ in out["counties"] if r_["rules"] == "own")
    out["text"] = text
    out["asked_counties"] = p.get("counties") or []
    out["seconds"] = round(now() - t0, 1)
    return out


@app.post("/api/search/explain")
async def search_explain(request: Request):
    """Why a named parcel is not in the answer: every hard requirement of the ask asked about one
    parcel, with the parcel's own figure beside it. The screen says how many parcels it dropped;
    this says why it dropped the one a broker just named."""
    u = current(request); require(u, "admin", "analyst", "viewer"); d = await body(request)
    text = _s(d.get("text"))
    if not text:
        raise HTTPException(400, "say what you are trying to find")
    county, apn = _s(d.get("county"), 60), _s(d.get("apn"), 80)
    if not county or not apn:
        raise HTTPException(400, "county and apn")
    ov = scenario_overrides(d.get("overrides")); ar = search_area(d.get("area"))
    p = cr.parse(text)
    if not p.get("use_stated"):
        p["use"] = u["workspace"].get("default_use") or "data_center"
    for k, v in (ov or {}).items():
        p[k] = v
    if ar:
        cr.inside(p, ar)
    t0 = now()
    with _index_lock:
        out = cr.explain(p, county, apn, index_con(), index_dir=INDEX)
    out["text"] = text
    out["understood"] = p.get("understood") or []
    out["seconds"] = round(now() - t0, 1)
    return out


@app.post("/api/search/edge")
async def search_edge(request: Request):
    """The ask's own edge: the parcels that meet every hard requirement but one, grouped by the one
    they fail, with how far short they fall in that requirement's own unit. A screen that answers
    with four tracts where the buyer wanted forty leaves the obvious question unasked — what would
    one more mile, or fifty fewer acres, have found — and this answers it in figures rather than by
    running the search again and again."""
    u = current(request); require(u, "admin", "analyst", "viewer"); d = await body(request)
    text = _s(d.get("text"))
    if not text:
        raise HTTPException(400, "say what you are trying to find")
    ov = scenario_overrides(d.get("overrides")); ar = search_area(d.get("area"))
    p = cr.parse(text)
    if not p.get("use_stated"):
        p["use"] = u["workspace"].get("default_use") or "data_center"
    for k, v in (ov or {}).items():
        p[k] = v
    if ar:
        cr.inside(p, ar)
    try:
        within = float(d.get("within") or 0.25)
    except (TypeError, ValueError):
        within = 0.25
    within = min(max(within, 0.01), 1.0)
    t0 = now()
    with _index_lock:
        out = cr.near_misses(p, index_con(), index_dir=INDEX, within=within)
    out["text"] = text
    out["understood"] = p.get("understood") or []
    out["seconds"] = round(now() - t0, 1)
    return out


@app.post("/api/search/scenarios")
async def search_scenarios(request: Request):
    """The Scenario Engine on a search: the ask as parsed against up to six
    variants — 150 → 300 MW, 400 → 600 acres, 3 → 7 miles — each re-run
    through the funnel, with what enters and leaves Tier 1 against the base."""
    u = current(request); require(u, "admin", "analyst", "viewer"); d = await body(request)
    text = _s(d.get("text"))
    if not text:
        raise HTTPException(400, "say what you are trying to find")
    variants = d.get("variants") or []
    if not isinstance(variants, list) or not variants or len(variants) > 6 or not all(isinstance(v_, dict) for v_ in variants):
        raise HTTPException(400, "one to six variants, each an object of overrides")
    limit = _limit(d.get("limit"), SEARCH_LIMIT)
    base_ov = scenario_overrides(d.get("base")) or None; ar = search_area(d.get("area"))
    t0 = now()
    base = run_search(text, u["workspace"], limit=limit, overrides=base_ov, area=ar)
    key = lambda r: (r["county"], r["apn"])
    base_keys = {key(r): r for r in base["tier1"]}

    def counts(f):
        return {"analysed": f["analysed"], "matched": f["matched"], "qualified": f["qualified"], "tier1": len(f["tier1"])}
    out = {"text": text, "base": {"label": scenario_label(base_ov) if base_ov else "as asked", "overrides": base_ov or {}, "counts": counts(base), "target": base["target"],
                                  "understood": base["profile"]["understood"], "top": base["tier1"][:5]}, "variants": []}
    for v in variants:
        ov = scenario_overrides((v or {}).get("overrides"))
        merged = {**(base_ov or {}), **ov}
        f = run_search(text, u["workspace"], limit=limit, overrides=merged or None, area=ar)
        keys = {key(r): r for r in f["tier1"]}
        moved = []
        for k2, r in keys.items():
            b = base_keys.get(k2)
            if b and abs((r.get("readiness") or 0) - (b.get("readiness") or 0)) >= 0.5:
                moved.append({"county": r["county"], "apn": r["apn"], "before": b.get("readiness"), "after": r.get("readiness"), "verdict": r.get("verdict")})
        out["variants"].append({"label": str((v or {}).get("label") or scenario_label(ov)), "overrides": merged, "counts": counts(f), "target": f["target"],
                                "entrants": [r for k2, r in keys.items() if k2 not in base_keys][:25], "leavers": [r for k2, r in base_keys.items() if k2 not in keys][:25],
                                "shared": len(set(keys) & set(base_keys)), "moved": sorted(moved, key=lambda m: -abs(m["after"] - m["before"]))[:10], "top": f["tier1"][:5], "note": f.get("note")})
    out["seconds"] = round(now() - t0, 1)
    if not u.get("api"):
        db.log(_dbcon, u["workspace_id"], u["id"], f"scenarios on: {text[:80]} — {len(variants)} variant(s)")
    return out


@app.post("/api/search/parse")
async def search_parse(request: Request):
    require(current(request), "admin", "analyst", "viewer"); d = await body(request)
    p = cr.parse(_s(d.get("text")))
    return {"profile": p, "target": cr.target_of(p) if p.get("use") else None}


@app.get("/api/search/examples")
def search_examples(request: Request):
    require(current(request), "admin", "analyst", "viewer")
    return {"examples": [
        DEMO_CRITERIA,
        "Industrial site 50 to 300 acres within 10 miles of an interstate exit in the DFW region, rail within 2 miles, 138 kV within 5 miles",
        "Master-planned community land 500 to 2,000 acres between San Antonio and Austin, water CCN, under 10% floodplain, not inside city limits",
        "Land investment 100 to 1,000 acres within 40 miles of Houston, single owner held more than 15 years, under $8,000 per acre",
        "Data center 300+ acres in the Panhandle, 345 kV within 5 miles, 300 MW, strong groundwater, no floodway"]}


# --------------------------------------------------------------------- site --

# --------------------------------------------------------- verification --

REQUEST_FILES = os.environ.get("ACRE_REQUEST_FILES") or os.path.join(ROOT, "cad_local", "portal_requests")   # responses and attachments; never in git
FILE_CAP = 8 * 1024 * 1024
DOCS_DIR = os.environ.get("ACRE_DOCS") or os.path.join(ROOT, "cad_local", "portal_docs")                     # the data room's files; never in git
DOC_CAP = 20 * 1024 * 1024


def _room(docs: list) -> dict | None:
    """The data room as the page and the memo tell it, of the findings a presentation shows where one is on."""
    if not docs:
        return None
    told = present.room(docs)
    return {"n": len(docs), "kinds": sorted({d.get("kind") or "other" for d in docs}), "summary": _room_line(told),
            "lines": diligence.lines(told)}


def _room_line(told: list) -> str:
    """Documents' findings by severity, in a line, with how many are not shown."""
    found = [f for d in told for f in d.get("findings") or []]
    return diligence.summary(found, sum(d.get("not_shown") or 0 for d in told))["line"]


def _doc_rows(ws_id: int, county: str, apn: str) -> list:
    rows = q("select id, kind, name, size, text_chars, method, findings_json, passed_json, uploaded_by, uploaded "
             "from documents where workspace_id=? and lower(county)=lower(?) and apn=? order by uploaded",
             (ws_id, county, apn))
    for r in rows:
        r["findings"] = db.loads(r.pop("findings_json", None)) or []
        r["passed"] = db.loads(r.pop("passed_json", None)) or []
        r["uploaded_on"] = texasday.day(r["uploaded"]) if r.get("uploaded") else None
    return rows


def read_again(project_id: int | None = None, workspace_id: int | None = None) -> int:
    """The data room's papers that an older reader read, read again before a tract is scored by what they say: of a
    project's tracts, of a workspace, or all. Answers how many there were. A blocking or a material finding that the
    older reader missed is told to the team as a new paper's is; what else changed stands in the activity log and in the
    tract's history. A paper whose file is not to be had here, or gives no text any more, is left as it was."""
    where: list[str] = ["coalesce(reader, 1) < ?"]
    args: list = [diligence.READER]
    if workspace_id is not None:
        where.append("workspace_id=?"); args.append(workspace_id)
    if project_id is not None:
        where.append("exists (select 1 from sites s where s.project_id=? and s.workspace_id=documents.workspace_id "
                     "and lower(s.county)=lower(documents.county) and s.apn=documents.apn)"); args.append(project_id)
    n = 0
    for d in q("select id, workspace_id, county, apn, kind, name, path, text_chars, findings_json from documents where "
               + " and ".join(where) + " order by id", tuple(args)):
        if not os.path.exists(d["path"]):
            continue
        text, method = diligence.extract_text(d["path"], d["name"])
        if not text.strip() and d["text_chars"]:
            continue
        fs, passed = diligence.read(d["kind"], text)
        with _dblock:                                        # (the monitor and a press of "Re-score" may both be at it)
            mine = _dbcon.execute("update documents set findings_json=?, passed_json=?, text_chars=?, method=?, "
                                  "reader=? where id=? and coalesce(reader, 1) < ?",
                                  (json.dumps(fs), json.dumps(passed), len(text.strip()), method, diligence.READER,
                                   d["id"], diligence.READER)).rowcount
            _dbcon.commit()
        if not mine:
            continue
        n += 1
        was, new = {f.get("key") for f in db.loads(d["findings_json"]) or []}, {f["key"] for f in fs}
        if was == new:
            continue
        kind, sm = diligence.KINDS.get(d["kind"], "Document"), diligence.summary(fs)
        db.log(_dbcon, d["workspace_id"], None,
               f"read again: a {kind.lower()} for {d['county']} {d['apn']}: {sm['line']}")
        site = q1("select id from sites where workspace_id=? and lower(county)=lower(?) and apn=? "
                  "order by updated desc", (d["workspace_id"], d["county"], d["apn"]))
        if site:
            x("insert into site_events (site_id, at, kind, text) values (?,?,?,?)",
              (site["id"], now(), "document", f"{kind} read again: {sm['line']}"))
        grave = [f["label"] for f in fs if f["key"] in new - was and f["severity"] in ("blocking", "material")]
        if grave:
            alert(d["workspace_id"], "diligence",
                  f"{kind} on {d['county']} {d['apn']}, read again: {sm['line']} — " + "; ".join(grave)[:300],
                  {"county": d["county"], "apn": d["apn"], "document_id": d["id"], "blocking": sm["blocking"],
                   "material": sm["material"]}, site_id=site["id"] if site else None)
    return n


def overlay(rec: dict, ws_id: int | None, county: str, apn: str) -> dict:
    """What the workspace knows that the index does not: the verified answers,
    the outline's measurement, the pads, the data room's findings — laid over
    the record before the engine runs. Returns what was found for the payload."""
    found: dict = {"verifications": [], "geo": None, "pads": None, "docs": []}
    if ws_id:
        found["verifications"] = _request_rows(ws_id, county, apn)
        rec.update(verify.confirmations(found["verifications"], rec.get("parcel.water_ccn")))
        found["docs"] = _doc_rows(ws_id, county, apn)
        rec.update(diligence.overlay(found["docs"]))
    o = outline.cached(county, apn)
    rec.update(outline.own(o, rec))
    geo = geometry.cached(county, apn)
    if geo and geo.get("complete") and geo.get("net_developable_acres") is not None:
        rec["geometry.gross_acres"] = geo.get("gross_acres"); rec["geometry.net_developable_acres"] = geo["net_developable_acres"]
        rec["geometry.net_share"] = geo.get("net_share"); rec["geometry.net_pieces"] = geo.get("net_pieces")
        rec["geometry.taken"] = ", ".join(c["label"].lower() for c in geo.get("constraints") or [] if c.get("excluded") and c.get("acres"))
        found["geo"] = geo
        pd = pads.cached(county, apn)
        if pd and pd.get("pads"):
            rec["geometry.largest_pad_acres"] = pd["pads"][0]["acres"]; rec["geometry.largest_pad_ft"] = f"{pd['pads'][0]['long_ft']:,} × {pd['pads'][0]['short_ft']:,} ft"; rec["geometry.pads"] = len(pd["pads"])
            found["pads"] = pd
        try:
            enc = encumbrances.build(county, apn, geo, found["docs"], (o or {}).get("rings"), fetch=False)
        except Exception:
            enc = None
        if enc:
            rec.update(encumbrances.overlay(enc)); found["encumbrances"] = enc
    found.setdefault("encumbrances", None)
    ch = changes.cached(county, apn)
    if ch:
        rec.update(changes.overlay(ch)); found["changes"] = ch
    found.setdefault("changes", None)
    return found


def _request_rows(ws_id: int, county: str, apn: str) -> list:
    rows = q("select * from requests where workspace_id=? and lower(county)=lower(?) and apn=? order by created", (ws_id, county, apn))
    for r in rows:
        r["result"] = db.loads(r.pop("result_json", None)) or {}
        r["files"] = q("select id, name, size, uploaded from request_files where request_id=? order by uploaded", (r["id"],))
        r["summary"] = verify.summary(present.answered([r])[0])
    return rows


def _request_told(r: dict) -> dict:
    """A request as a write answers it: with its line, and what a person typed in it as the mode shows it."""
    r["summary"] = verify.summary(present.answered([r])[0])
    return present.own_words([r], "question", "recipient", "response", "responded_by", "result")[0]


def _live_requests(ws_id: int, county: str, apn: str) -> list:
    """The site's requests that stand: every one not withdrawn."""
    return [r for r in _request_rows(ws_id, county, apn) if r["status"] != "withdrawn"]


def _as_seen(d: dict, row: dict, what: str) -> None:
    """A save from a page stands on what that page showed. It says the state it moves the row from (`was`), so that a
    colleague's move since is not taken back; and with a verification the hour that the row was last changed (`seen`),
    so that an answer corrected since is not verified unread."""
    if d.get("was") not in (None, row["status"]):
        raise HTTPException(409, f"this {what} was {d['was']} when the page was opened and is {row['status']} now, so "
                                 "nothing was saved: copy what you typed, open the page again and save it there")
    if d.get("seen") not in (None, row["updated"]):
        raise HTTPException(409, "this answer was changed after the page was opened, so nothing was saved: copy what "
                                 "you typed, open the page again and read it there")


def _request(rid: int, u: dict) -> dict:
    r = q1("select * from requests where id=? and workspace_id=?", (rid, u["workspace_id"]))
    if not r:                                            # (as in project_for)
        raise HTTPException(*((403, guest.FILE) if u["role"] == "external" else (404, "no such request")))
    _their_tract(u, r["county"], r["apn"])
    r["result"] = db.loads(r.pop("result_json", None)) or {}
    return r


@app.get("/api/site/{county}/{apn}/requests")
def site_requests(request: Request, county: str, apn: str, use: str | None = None):
    """The requests this site has made and the ones its facts suggest."""
    u = current(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    _their_tract(u, rec["parcel.county"], apn)
    site = site_for(u, county, apn, target_from(u["workspace"], target_params(request, use)))
    rows = _request_rows(u["workspace_id"], rec["parcel.county"], apn)
    # what is still to ask is worked out from the requests as they stand on file; one whose question a presentation does
    # not show (the utility's, of a load) is only counted
    sugg = verify.still_to_ask(verify.plan(site), [r for r in rows if r["status"] != "withdrawn"])
    told = present.own_words(present.listed(rows), "question", "recipient", "response", "responded_by", "result")
    return {"requests": told, "suggested": present.own_words(present.listed(sugg), "question"), "kinds": verify.KINDS,
            "states": verify.STATES, **({"not_shown": n} if (n := len(rows) - len(told)) else {})}


@app.post("/api/site/{county}/{apn}/requests")
async def request_create(request: Request, county: str, apn: str):
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    kind = str(d.get("kind") or "")
    if kind not in verify.KINDS:
        raise HTTPException(400, f"kind must be one of {', '.join(verify.KINDS)}")
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    site = site_for(u, county, apn, target_from(u["workspace"], target_params(request, d.get("use"))))
    planned, made = verify.plan(site), _live_requests(u["workspace_id"], rec["parcel.county"], apn)
    sugg = next((p for p in [*verify.still_to_ask(planned, made), *planned] if p["kind"] == kind), None)
    if present.asks(d.get("body"), (sugg or {}).get("question")):  # a suggestion shown short, and sent as it was shown
        present.put_back(d, sugg or {}, "question")
    authority = str(d.get("authority") or (sugg or {}).get("authority") or "")
    question = str(d.get("question") or (sugg or {}).get("question") or verify.KINDS[kind]["label"])
    return _draft_request(u, rec, site, kind, authority, question, d.get("recipient"), d.get("body"))


def _draft_request(u: dict, rec: dict, site: dict, kind: str, authority: str, question: str, recipient=None, body_text=None) -> dict:
    """A request drafted with its letter — by hand from the Verification card or by the research agent."""
    apn = str(site.get("apn") or rec.get("parcel.apn") or "")
    text = str(body_text or verify.letter(kind, site, authority or "the authority", question, sender=u["workspace"].get("name") or ""))
    site_id = q1("select id from sites where workspace_id=? and lower(county)=lower(?) and apn=? order by updated desc", (u["workspace_id"], rec["parcel.county"], apn))
    rid = x("insert into requests (workspace_id, site_id, county, apn, kind, question, authority, recipient, body, status, created_by, created, updated) values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], site_id["id"] if site_id else None, rec["parcel.county"], apn, kind, question, authority, recipient, text, "draft", u["id"], now(), now()))
    db.log(_dbcon, u["workspace_id"], u["id"], f"drafted a {verify.KINDS[kind]['label'].lower()} for {rec['parcel.county']} {apn}")
    return {"id": rid, "status": "draft", "body": text, "authority": authority, "question": question}


@app.patch("/api/requests/{rid}")
async def request_update(request: Request, rid: int):
    """Move a request along: draft → requested → received → verified; a
    response and, for verification, a structured result."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    r = _request(rid, u)
    _as_seen(d, r, "request")
    # what a presentation showed short, or not at all, comes back so from a program, or from a page opened before the
    # forms sent only what was changed: the text on file is kept
    present.put_back(d, r, "recipient", "question", "response", "responded_by")
    if isinstance(d.get("result"), dict):
        present.put_back_answer(d["result"], r["result"])
        left, on_file = d.get("result_left"), r["result"] or {}      # the boxes that the form left as they were: what
        for k in map(str, left if isinstance(left, list) else ()):   # is on file by now stays, a colleague's too
            d["result"].pop(k, None)
            if k in on_file:
                d["result"][k] = on_file[k]
    texts = {k: str(d[k]) if d[k] is not None else None
             for k in ("recipient", "authority", "question", "body", "response", "responded_by") if k in d}
    sets = [f"{k}=?" for k in texts]; args: list = [*texts.values()]
    if "result" in d:
        if not isinstance(d["result"], dict):
            raise HTTPException(400, "result must be an object")
        sets.append("result_json=?"); args.append(json.dumps(d["result"]))
    status = d.get("status"); corrected = status == r["status"] == "received"
    moves = verify.TRANSITIONS.get(r["status"], ())
    if status and not corrected and (status not in verify.STATES or status not in moves):
        raise HTTPException(400, f"a {r['status']} request cannot become {status}")
    # the row as it will stand: an amendment without a move does not empty the answer either, which is told as a fact
    to, result = status or r["status"], d.get("result", r["result"])
    said = (texts.get("response", r.get("response")) or "").strip()
    if to in ("received", "verified") and not said and (status == "received" or "response" in d):
        raise HTTPException(400, f"a {to} request carries the response text")
    if to == "verified" and (status or "result" in d) and not verify.structured(r["kind"], result):
        fields = ", ".join(f[0] for f in verify.KINDS[r["kind"]]["result_fields"])
        raise HTTPException(400, f"a verified {r['kind']} request needs its structured result ({fields})")
    if corrected:
        # "Save as received" on an answer already received corrects it where it stands: no move, and no new day
        status = None
        if {k: r.get(k) for k in texts} == texts and result == r["result"]:
            return _request_told(r)                                  # nothing was changed
    if status:
        if status == "requested":
            sets.append("sent_at=?"); args.append(now())
        if status == "received":
            sets.append("response_at=?"); args.append(now())
        sets.append("status=?"); args.append(status)
    if not sets:
        raise HTTPException(400, "nothing to change")
    sets.append("updated=?"); args.append(now()); args.append(rid)
    x(f"update requests set {', '.join(sets)} where id=?", tuple(args))
    if corrected:                       # it moves nothing, so the site's history has no line of it; the log has one
        db.log(_dbcon, u["workspace_id"], u["id"],
               f"{verify.KINDS[r['kind']]['label'].lower()} for {r['county']} {r['apn']}: the answer on file corrected")
    if status:
        db.log(_dbcon, u["workspace_id"], u["id"], f"{verify.KINDS[r['kind']]['label'].lower()} for {r['county']} {r['apn']}: {r['status']} → {status}")
        if r.get("site_id"):
            x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (r["site_id"], u["id"], now(), "request", f"{verify.KINDS[r['kind']]['label']}: {status}"))
            if status == "verified":
                _tell_watchers(q1("select * from sites where id=?", (r["site_id"],)), u["id"], f"{verify.KINDS[r['kind']]['label']} verified — {verify.summary(_request(rid, u)) or r.get('authority') or ''}".rstrip(" —"), {"request_id": rid, "kind": r["kind"], "by": u.get("name") or u.get("email")})
    return _request_told(_request(rid, u))


@app.get("/api/requests/{rid}/letter")
def request_letter(request: Request, rid: int):
    u = current(request)
    r = _request(rid, u)
    return PlainTextResponse(r.get("body") or "", headers={"Content-Disposition": f'attachment; filename="request-{rid}-{r["kind"]}.txt"'})


def _safe_name(name: str) -> str:
    """The last path segment, letters with their marks, digits, dash, dot, underscore and space only, no leading dots.
    A long one is cut before its ending, by which the data room knows how to read it."""
    base = unicodedata.normalize("NFC", str(name or "file")).replace("\\", "/").rsplit("/", 1)[-1]
    keep = "".join(ch if ch.isalnum() or ch in "-_. " or unicodedata.category(ch)[0] == "M" else "_"
                   for ch in base).strip(" .") or "file"
    stem, ext = os.path.splitext(keep)
    if len(ext) > 10:
        stem, ext = keep, ""
    stem = stem[:120 - len(ext)]
    while len((stem + ext).encode("utf-8")) > 200:         # (a file's name on the disk has at most 255 bytes)
        stem = stem[:-1]
    return stem + ext


def _file(name: str, how: str = "attachment") -> dict:
    """The header that a file leaves under. It is Latin-1 text and a paper's name need not be (a "CO₂ line.txt" was
    filed, and could never be opened): the name goes in UTF-8, beside a plain one for a program that reads no other."""
    base, ext = os.path.splitext(name)
    plain = [re.sub(r'["\\]', "", unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode())
             for x in (base, ext)]
    plain = (plain[0].strip() or "file") + plain[1]
    own = "" if plain == name else f"; filename*=UTF-8''{urllib.parse.quote(name, safe='')}"
    return {"Content-Disposition": f'{how}; filename="{plain}"{own}'}


@app.post("/api/requests/{rid}/files")
async def request_file_add(request: Request, rid: int):
    """An attachment — the utility's letter, the district's email, an
    engineering study — as JSON with the content base64-encoded (the portal
    takes JSON bodies only), capped at 8 MB, kept outside git."""
    import base64
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    r = _request(rid, u)
    name = _safe_name(str(d.get("name") or "file"))
    try:
        blob = base64.b64decode(str(d.get("content_b64") or ""), validate=True)
    except Exception:
        raise HTTPException(400, "content_b64 must be base64")
    if not blob or len(blob) > FILE_CAP:
        raise HTTPException(400, "a file between one byte and 8 MB")
    folder = os.path.join(REQUEST_FILES, str(u["workspace_id"]), str(rid))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{int(now())}-{name}")
    with open(path, "wb") as fh:
        fh.write(blob)
    fid = x("insert into request_files (request_id, name, path, size, uploaded, user_id) values (?,?,?,?,?,?)", (rid, name, path, len(blob), now(), u["id"]))
    return {"id": fid, "name": name, "size": len(blob), "request": r["id"]}


@app.get("/api/requests/{rid}/files/{fid}")
def request_file_get(request: Request, rid: int, fid: int):
    u = current(request)
    _request(rid, u)
    f = q1("select * from request_files where id=? and request_id=?", (fid, rid))
    if not f or not os.path.exists(f["path"]):
        raise HTTPException(404, "no such file")
    with open(f["path"], "rb") as fh:
        return Response(fh.read(), media_type="application/octet-stream", headers=_file(_safe_name(f["name"])))


# ------------------------------------------------------------ knowledge --
# The knowledge network (knowledge.py): what the workspace has learned,
# read back by authority, by county and for one parcel; the pooled view is
# built from, and open to, the workspaces that share, and carries
# aggregates only.

def _ws_shares(ws_id: int) -> bool:
    w = q1("select share_knowledge from workspaces where id=?", (ws_id,))
    return bool(w and w.get("share_knowledge"))


def _pooled() -> dict:
    ents: list = []; n_ws = 0; named: dict = {}
    for w in q("select id from workspaces where share_knowledge=1", ()):
        own = present.heard(knowledge.entries(q, w["id"])); ents += own; n_ws += 1
        for a in {e["authority"] for e in own if e.get("authority")}:
            named[a] = named.get(a, 0) + 1
    agg = knowledge.aggregate(ents, pooled=True); agg["workspaces"] = n_ws
    # the office that a letter went to is typed: a name that one customer alone uses may be a person's
    agg["by_authority"] = {k: v for k, v in agg["by_authority"].items() if named.get(k, 0) > 1}
    return agg


@app.get("/api/knowledge")
def knowledge_get(request: Request, county: str | None = None, pooled: int = 0):
    """The workspace's own intelligence by authority and county, and the pooled network where the workspace shares."""
    u = current(request); require(u, "admin", "analyst", "viewer")
    ents = present.heard(knowledge.entries(q, u["workspace_id"]))
    own = knowledge.aggregate(ents)
    out = {"own": own, "n": len(ents), "kinds": knowledge.KINDS, "shares": _ws_shares(u["workspace_id"]), "pool_min": knowledge.POOL_MIN}
    if pooled:
        if not out["shares"]:
            raise HTTPException(403, "the pooled network is open to the workspaces that share into it — turn sharing on in Settings")
        out["pooled"] = _pooled()
    if county:
        for key in ("own", "pooled"):
            if key in out:
                out[key]["by_county"] = {k: v for k, v in out[key]["by_county"].items() if k.lower() == county.lower()}
                out[key]["by_authority"] = {k: v for k, v in out[key]["by_authority"].items() if county.lower() in [c.lower() for c in v.get("counties") or []] or key == "pooled"}
    return out


@app.get("/api/knowledge/export")
def knowledge_export(request: Request, format: str = "csv"):
    """The workspace's own entries as flat rows — CSV or JSON."""
    u = current(request); require(u, "admin", "analyst")
    rows = knowledge.flat(present.learned(knowledge.entries(q, u["workspace_id"])))     # what the page says
    if format == "json":
        return JSONResponse({"entries": rows, "n": len(rows)}, headers={"Content-Disposition": 'attachment; filename="acre-knowledge.json"'})
    if format != "csv":
        raise HTTPException(400, "format is csv or json")
    import csv
    cols = list(dict.fromkeys(k for r in rows for k in r))
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=cols); w.writeheader(); w.writerows([{k: memo_mod._cell(v) for k, v in r.items()} for r in rows])   # the same formula-safe cells as every export
    return Response(buf.getvalue().encode("utf-8"), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="acre-knowledge.csv"'})


@app.get("/api/site/{county}/{apn}/knowledge.json")
def site_knowledge(request: Request, county: str, apn: str):
    u = current(request); require(u, "admin", "analyst", "viewer")
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    site = site_for(u, county, apn, target_from(u["workspace"], {}))
    return {"knowledge": site.get("knowledge"), "facts": site.get("knowledge_facts"), "summary": knowledge.summary(site.get("knowledge"))}


# ------------------------------------------------------------- research --
# The research agent (research.py): every open question on the site, who
# answers it and how; "Investigate site" drafts the letters the verification
# workflow writes and sets a task for each lookup, order and call. A letter's
# state is the request's; the rest is recorded here with its source.

def _research_rows(ws_id: int, county: str, apn: str) -> list:
    return q("select * from research where workspace_id=? and lower(county)=lower(?) and apn=? order by created", (ws_id, county, apn))


def _plan(u: dict, county: str, apn: str, use: str | None = None, params: dict | None = None) -> tuple[dict, dict, list]:
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    _their_tract(u, rec["parcel.county"], apn)
    site = site_for(u, county, apn, target_from(u["workspace"], dict(params or {}, use=use) if use else (params or {})))
    plan = research.merge(research.unknowns(site), _request_rows(u["workspace_id"], rec["parcel.county"], apn), _research_rows(u["workspace_id"], rec["parcel.county"], apn),
                          _doc_rows(u["workspace_id"], rec["parcel.county"], apn))
    return rec, site, plan


@app.get("/api/site/{county}/{apn}/research")
def research_get(request: Request, county: str, apn: str, use: str | None = None):
    u = current(request)
    _, _, plan = _plan(u, county, apn, use, target_params(request))
    told = present.own_words(present.listed(plan), "answer", "source")
    return {"plan": told, "progress": research.progress(told, len(plan) - len(told)), "states": research.STATES,
            "methods": research.METHODS, "transitions": research.TRANSITIONS}


@app.post("/api/site/{county}/{apn}/investigate")
async def investigate(request: Request, county: str, apn: str):
    """Turn every unknown into work: a letter drafted for each kind the
    verification workflow writes and not yet on file, a task and a plan row
    for every lookup, order and call — idempotent, so a second run adds nothing."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    rec, site, plan = _plan(u, county, apn, d.get("use"), target_params(request))
    site_id = q1("select id from sites where workspace_id=? and lower(county)=lower(?) and apn=? order by updated desc", (u["workspace_id"], rec["parcel.county"], apn))
    planned, made = verify.plan(site), _live_requests(u["workspace_id"], rec["parcel.county"], apn)
    drafted: list = []; tasks_set = 0; rows_set = 0; already = 0
    due = now() + research.DUE_DAYS * 86400
    for qn in plan:
        kind = qn.get("request_kind")
        if kind and kind in verify.KINDS:
            todo = [] if kind in drafted else verify.letters_for(qn, planned, made)
            if not todo:
                already += 1; continue
            for p in todo:                                # two where two utilities' certificates overlap, a letter each
                _draft_request(u, rec, site, kind, str(p.get("authority") or qn["authority"]),
                               str(p.get("question") or qn["question"]))
                drafted.append(kind)
            continue
        if qn.get("research_id"):
            already += 1; continue
        task_id = None
        if qn["method"] != "measure":
            task_id = x("insert into tasks (workspace_id, site_id, county, apn, kind, title, due_at, created_by, created) values (?,?,?,?,?,?,?,?,?)",
                        (u["workspace_id"], site_id["id"] if site_id else None, rec["parcel.county"], apn, "custom", f"Research: {qn['question'][:150]}", due, u["id"], now()))
            tasks_set += 1
        x("insert or ignore into research (workspace_id, site_id, county, apn, key, component, question, authority, method, request_kind, status, task_id, created_by, created, updated) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (u["workspace_id"], site_id["id"] if site_id else None, rec["parcel.county"], apn, qn["key"], qn["component"], qn["question"], qn["authority"], qn["method"], None, "unknown", task_id, u["id"], now(), now()))
        rows_set += 1
    if drafted or rows_set:
        db.log(_dbcon, u["workspace_id"], u["id"], f"investigated {rec['parcel.county']} {apn}: {len(plan)} questions, {len(drafted)} letter(s) drafted, {tasks_set} task(s) set")
        if site_id:
            x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (site_id["id"], u["id"], now(), "research", f"investigated: {len(plan)} questions, {len(drafted)} letters drafted, {tasks_set} tasks set"))
    _, _, plan = _plan(u, county, apn, d.get("use"), target_params(request))
    told = present.own_words(present.listed(plan), "answer", "source")
    return {"questions": len(plan), "letters_drafted": drafted, "tasks_set": tasks_set, "rows_set": rows_set,
            "already": already, "progress": research.progress(told, len(plan) - len(told))}


@app.patch("/api/research/{rid}")
async def research_patch(request: Request, rid: int):
    """Move a lookup, an order or a call along: unknown → requested → received → verified, with the answer and its source."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    row = q1("select * from research where id=? and workspace_id=?", (rid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "no such question")
    _as_seen(d, row, "question")
    present.put_back(d, row, "answer", "source")                   # (as in request_update)
    status = d.get("status")
    answer = _cut(d.get("answer"), 4000) if "answer" in d else None
    source = _cut(d.get("source"), 300) if "source" in d else None
    why = research.validate(row, status, (answer or "") if "answer" in d else None,
                            (source or "") if "source" in d else None)
    if why:
        raise HTTPException(400, why)
    sets, args = [], []
    if "answer" in d:
        sets.append("answer=?"); args.append(answer)
    if "source" in d:
        sets.append("source=?"); args.append(source)
    if "authority" in d:
        sets.append("authority=?"); args.append(_cut(d["authority"], 200))
    if status:
        sets.append("status=?"); args.append(status)
        if status == "received":
            sets.append("answered_at=?"); args.append(now())
        if status == "verified":
            sets.append("verified_at=?"); args.append(now())
            if row.get("task_id"):
                x("update tasks set done_at=? where id=? and done_at is null", (now(), row["task_id"]))
        if status in ("unknown", "requested") and row.get("task_id"):
            x("update tasks set done_at=null where id=?", (row["task_id"],))
    if not sets:
        raise HTTPException(400, "nothing to change")
    sets.append("updated=?"); args += [now(), rid]
    x(f"update research set {', '.join(sets)} where id=?", tuple(args))
    if status:
        db.log(_dbcon, u["workspace_id"], u["id"], f"research on {row['county']} {row['apn']}: {row['question'][:60]} — {row['status']} → {status}")
        if row.get("site_id"):
            x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (row["site_id"], u["id"], now(), "research", f"{row['question'][:80]}: {status}"))
    return present.own_words([q1("select * from research where id=?", (rid,)) or {}], "answer", "source")[0]


# ---------------------------------------------------------- acquisition --
# The CRM and the offer generator (offers.py). Contacts are the one table an
# owner's name or address is written to; these routes are the only readers,
# they answer the caller's own workspace only, and an external consultant is
# refused the negotiation altogether. The engine, the index, the memo and the
# exports never touch this block: the site payload carries offers.summary —
# prices, dates and counts — and nothing with a name in it.

def _acq_site(u: dict, county: str, apn: str) -> tuple[dict, dict | None]:
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    site_id = q1("select id from sites where workspace_id=? and lower(county)=lower(?) and apn=? order by updated desc", (u["workspace_id"], rec["parcel.county"], apn))
    return rec, site_id


def _acq_rows(ws_id: int, county: str, apn: str) -> dict:
    offs = q("select * from offers where workspace_id=? and lower(county)=lower(?) and apn=? order by created", (ws_id, county, apn))
    for o in offs:
        o["contingencies"] = db.loads(o.pop("contingencies_json", None)) or []
        o["per_acre"] = round(o["price"] / o["acres"]) if o.get("acres") and o.get("price") else None
        o["has_letter"] = bool(o.pop("letter", None))
    comms = q("select c.*, u.name as user from comms c left join users u on u.id=c.created_by where c.workspace_id=? and lower(c.county)=lower(?) and c.apn=? order by c.at desc", (ws_id, county, apn))
    tasks = q("select t.*, u.name as assignee from tasks t left join users u on u.id=t.assigned_to where t.workspace_id=? and lower(t.county)=lower(?) and t.apn=? "
              "order by t.done_at is not null, t.due_at is null, t.due_at", (ws_id, county, apn))
    for t_ in tasks:
        t_["overdue"] = bool(t_.get("due_at") and not t_.get("done_at") and t_["due_at"] < texasday.midnight())
    contacts = q("select * from contacts where workspace_id=? and lower(county)=lower(?) and apn=? order by created", (ws_id, county, apn))
    return {"offers": offs, "comms": comms, "tasks": tasks, "contacts": contacts}


def _acq_summary(ws_id: int, county: str, apn: str) -> tuple[dict | None, list]:
    """What the site payload and the memo carry: the figures, never a name."""
    rows = _acq_rows(ws_id, county, apn)
    for t in present.marked(rows["tasks"], "title") if present.ON else ():      # counted, and due on its day
        if t["title"] == present.NOT_SHOWN:
            t["title"] = f"a task {present.NOT_SHOWN}"
    h = offers.history(rows["offers"], rows["tasks"], rows["comms"])
    return offers.summary(h), offers.facts(h)


def _when(v) -> float | None:
    """A due date: an epoch number, or a YYYY-MM-DD read as the end of that day (UTC). A number at midnight in universal
    time is a day too, as a program writes it: read so, for it lies in the evening before in Texas."""
    if v in (None, ""):
        return None
    f = _fnum(v)
    if f is not None and f > 1e9:
        return f if f % 86400 else f + 86340
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(v).strip())
    if not m:
        raise HTTPException(400, "a date is YYYY-MM-DD or an epoch time")
    import calendar
    try:
        return calendar.timegm((int(m[1]), int(m[2]), int(m[3]), 23, 59, 0)) + 0.0
    except (ValueError, OverflowError):
        raise HTTPException(400, "a date is YYYY-MM-DD")


def _tell_watchers(site: dict | None, actor_id: int | None, what: str, data: dict | None = None, skip: set | None = None) -> int:
    """The people following a site each get an alert of their own when it moves — a stage, a note,
    an offer, a verified answer — never the person who did it, and never one already told another way
    (a mention, an assignment). Returns how many were told. An outside consultant is told of the sites of
    their live projects, and nothing of the deal (guest.py)."""
    if not site:
        return 0
    told = 0
    for w in q("select w.user_id, u.role from site_watch w join users u on u.id=w.user_id where w.site_id=? and u.workspace_id=?", (site["id"], site["workspace_id"])):
        if w["user_id"] == actor_id or (skip and w["user_id"] in skip):
            continue
        said = what
        if w["role"] == "external":
            on = _member_projects({"id": w["user_id"], "role": w["role"], "workspace_id": site["workspace_id"]})
            if "offer_id" in (data or {}) or site.get("project_id") not in on:
                continue
            said = guest.said(what)
        alert(site["workspace_id"], "watched", f"{site['county']} {site['apn']}: {said}", {"county": site["county"], "apn": site["apn"], **(data or {})}, site_id=site["id"], user_id=w["user_id"])
        told += 1
    return told


def _follower(u: dict) -> None:
    if u.get("api"):
        raise HTTPException(403, "a key is not a person; following is for the people of the workspace")


def _watch_site(u: dict, sid: int) -> dict:
    """The site a person may follow: in their workspace, and in a project they can see."""
    _follower(u)
    return _saved_site(u, sid)


def _county_name(raw) -> str:
    name = str(raw or "").strip()
    if not re.fullmatch(r"[A-Za-z .'-]{2,40}", name):
        raise HTTPException(400, "county is a Texas county's name")
    return name


@app.get("/api/counties/watching")
def counties_watching(request: Request):
    """The counties this person follows, each with what the platform knows of its rules. Following a
    county is how a prospector hears about a place before they hold anything in it."""
    u = current(request)
    rows = q("select county, at from county_watch where workspace_id=? and user_id=? order by county", (u["workspace_id"], u["id"]))
    theirs, ids = _scope(u, "project_id")
    for r_ in rows:
        r_["rules"] = county_rules_flag(r_["county"])
        r_["sites"] = (q1("select count(*) as n from sites where workspace_id=? and county=? "
                          "and stage not in ('rejected','closed')" + theirs,
                          (u["workspace_id"], r_["county"], *ids)) or {}).get("n", 0)
    return {"counties": rows, "note": "A county's own rules changing reaches every follower, whether or not they hold a site there."}


@app.post("/api/counties/{county}/watch")
def county_watch_on(request: Request, county: str):
    """Follow a county: when its own subdivision or septic order is read at last, or a figure in it
    moves, the change reaches this person as an alert of their own."""
    u = current(request); _follower(u); require(u, "admin", "analyst", "viewer"); name = _county_name(county)
    if not _county_rules(name) and not os.path.exists(os.path.join(INDEX, f"{name}.parquet")):
        raise HTTPException(404, f"{name} is not a county this platform holds")
    had = q1("select 1 from county_watch where workspace_id=? and county=? and user_id=?", (u["workspace_id"], name, u["id"]))
    if not had:
        x("insert into county_watch (workspace_id, county, user_id, at) values (?,?,?,?)", (u["workspace_id"], name, u["id"], now()))
    return {"county": name, "watching": True, "was": bool(had), "rules": county_rules_flag(name)}


@app.delete("/api/counties/{county}/watch")
def county_watch_off(request: Request, county: str):
    """Stop following a county."""
    u = current(request); _follower(u); require(u, "admin", "analyst", "viewer"); name = _county_name(county)
    had = q1("select 1 from county_watch where workspace_id=? and county=? and user_id=?", (u["workspace_id"], name, u["id"]))
    x("delete from county_watch where workspace_id=? and county=? and user_id=?", (u["workspace_id"], name, u["id"]))
    return {"county": name, "watching": False, "was": bool(had)}


@app.post("/api/sites/{sid}/watch")
def site_watch(request: Request, sid: int):
    """Follow a site: from now on its stage moves, notes, offers and verified answers reach the caller as alerts of their own."""
    u = current(request); s = _watch_site(u, sid)
    had = q1("select 1 from site_watch where site_id=? and user_id=?", (sid, u["id"]))
    if not had:
        x("insert into site_watch (site_id, user_id, at) values (?,?,?)", (sid, u["id"], now()))
    return {"id": sid, "watching": True, "watchers": (q1("select count(*) as n from site_watch where site_id=?", (sid,)) or {}).get("n", 0), "was": bool(had), "county": s["county"], "apn": s["apn"]}


@app.delete("/api/sites/{sid}/watch")
def site_unwatch(request: Request, sid: int):
    """Stop following a site."""
    u = current(request); s = _watch_site(u, sid)
    had = q1("select 1 from site_watch where site_id=? and user_id=?", (sid, u["id"]))
    x("delete from site_watch where site_id=? and user_id=?", (sid, u["id"]))
    return {"id": sid, "watching": False, "watchers": (q1("select count(*) as n from site_watch where site_id=?", (sid,)) or {}).get("n", 0), "was": bool(had), "county": s["county"], "apn": s["apn"]}


def _watching(rows: list, u: dict) -> None:
    """Stamp each site row with `watchers` (how many follow it) and `watching` (whether the caller does)."""
    if not rows:
        return
    ids = [r["id"] for r in rows]; ph = ",".join("?" * len(ids))
    n = {r["site_id"]: r["n"] for r in q(f"select site_id, count(*) as n from site_watch where site_id in ({ph}) group by site_id", tuple(ids))}
    me = {r["site_id"] for r in q(f"select site_id from site_watch where user_id=? and site_id in ({ph})", (u.get("id") or -1, *ids))}
    for r in rows:
        r["watchers"] = n.get(r["id"], 0); r["watching"] = r["id"] in me


def _move_stage(site_id: dict | None, u: dict, to: str, why: str) -> None:
    """Advance the pipeline when the deal does — never backwards, never off a closed or rejected site."""
    if not site_id:
        return
    s = q1("select * from sites where id=?", (site_id["id"],))
    if not s or s["stage"] in ("rejected", "closed") or db.STAGES.index(to) <= db.STAGES.index(s["stage"]):
        return
    x("update sites set stage=?, stage_reason=?, stage_at=?, updated=? where id=?", (to, why, now(), now(), s["id"]))
    x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (s["id"], u["id"], now(), "stage", f"{s['stage']} → {to}: {why}"))
    db.log(_dbcon, u["workspace_id"], u["id"], f"{s['county']} {s['apn']}: {s['stage']} → {to} ({why})")
    _tell_watchers(s, u["id"], f"{memo_mod.STAGE_LABEL.get(s['stage'], s['stage'])} → {memo_mod.STAGE_LABEL.get(to, to)} — {why}", {"stage": to, "from": s["stage"], "by": u.get("name") or u.get("email")})


def _site_event(site_id: dict | None, u: dict, kind: str, text: str) -> None:
    if site_id:
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (site_id["id"], u["id"], now(), kind, text))


def _cut(v, n: int) -> str | None:
    return (str(v).strip()[:n] or None) if v is not None else None


@app.get("/api/site/{county}/{apn}/acquisition")
def acquisition(request: Request, county: str, apn: str, use: str | None = None):
    """The deal on this parcel: the contacts, the offers and counters, the
    communications, the tasks, the history and the opening the evidence suggests."""
    u = current(request); require(u, "admin", "analyst", "viewer")
    rec, _ = _acq_site(u, county, apn)
    site = site_for(u, county, apn, target_from(u["workspace"], target_params(request, use)))
    rows = _acq_rows(u["workspace_id"], rec["parcel.county"], apn)
    present.own_words(rows["offers"], "note"); present.own_words(rows["contacts"], "org", "phone", "address", "notes")
    present.marked(rows["comms"], "summary", "body"); present.marked(rows["tasks"], "title")
    for o in rows["offers"]:
        if n := present.left_out(o["contingencies"]):
            o["not_shown"] = n
    sugg = offers.suggest(site)
    # an offer drafted here carries these too (offer_create)
    if n := present.left_out(sugg.get("contingencies") or []):
        sugg["not_shown"] = n
    return {**rows, "history": offers.history(rows["offers"], rows["tasks"], rows["comms"]), "suggested": sugg,
            "kinds": offers.KINDS, "states": offers.STATES, "transitions": offers.TRANSITIONS, "roles": offers.ROLE_LABEL, "comm_kinds": offers.COMM_KINDS, "task_kinds": offers.TASK_KINDS,
            "buyer": u["workspace"].get("name") or ""}


@app.post("/api/site/{county}/{apn}/contacts")
async def contact_create(request: Request, county: str, apn: str):
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    rec, site_id = _acq_site(u, county, apn)
    role = str(d.get("role") or "other")
    if role not in offers.CONTACT_ROLES:
        raise HTTPException(400, f"role must be one of {', '.join(offers.CONTACT_ROLES)}")
    name = _cut(d.get("name"), 120)
    if not name:
        raise HTTPException(400, "a contact needs a name")
    cid = x("insert into contacts (workspace_id, site_id, county, apn, role, name, org, email, phone, address, notes, created_by, created, updated) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], site_id["id"] if site_id else None, rec["parcel.county"], apn, role, name, _cut(d.get("org"), 160), _cut(d.get("email"), 160), _cut(d.get("phone"), 40),
             _cut(d.get("address"), 300), _cut(d.get("notes"), 2000), u["id"], now(), now()))
    db.log(_dbcon, u["workspace_id"], u["id"], f"contact added on {rec['parcel.county']} {apn} ({offers.ROLE_LABEL.get(role, role).lower()})")
    return {"id": cid}


@app.patch("/api/contacts/{cid}")
async def contact_patch(request: Request, cid: int):
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    c = q1("select * from contacts where id=? and workspace_id=?", (cid, u["workspace_id"]))
    if not c:
        raise HTTPException(404, "no such contact")
    present.put_back(d, c, "org", "phone", "address", "notes")     # (as in request_update)
    sets, args = [], []
    for k, n in (("name", 120), ("org", 160), ("email", 160), ("phone", 40), ("address", 300), ("notes", 2000)):
        if k in d:
            v = _cut(d[k], n)
            if k == "name" and not v:
                raise HTTPException(400, "a contact needs a name")
            sets.append(f"{k}=?"); args.append(v)
    if "role" in d:
        if d["role"] not in offers.CONTACT_ROLES:
            raise HTTPException(400, f"role must be one of {', '.join(offers.CONTACT_ROLES)}")
        sets.append("role=?"); args.append(d["role"])
    if not sets:
        raise HTTPException(400, "nothing to change")
    sets.append("updated=?"); args += [now(), cid]
    x(f"update contacts set {', '.join(sets)} where id=?", tuple(args))
    return {"ok": True}


@app.delete("/api/contacts/{cid}")
def contact_delete(request: Request, cid: int):
    u = current(request); require(u, "admin", "analyst")
    if not q1("select id from contacts where id=? and workspace_id=?", (cid, u["workspace_id"])):
        raise HTTPException(404, "no such contact")
    x("delete from contacts where id=?", (cid,)); x("update offers set contact_id=null where contact_id=?", (cid,)); x("update comms set contact_id=null where contact_id=?", (cid,))
    return {"ok": True}


def _offer(oid: int, u: dict) -> dict:
    o = q1("select * from offers where id=? and workspace_id=?", (oid, u["workspace_id"]))
    if not o:
        raise HTTPException(404, "no such offer")
    o["contingencies"] = db.loads(o.pop("contingencies_json", None)) or []
    return o


def _contingencies(d: dict, suggested: list) -> list:
    """The contingencies asked for: full objects, or keys picked from the suggestion."""
    raw = d.get("contingencies")
    if raw is None:
        return suggested
    if not isinstance(raw, list):
        raise HTTPException(400, "contingencies is a list")
    by_key = {c["key"]: c for c in suggested}
    out = []
    for c in raw:
        if isinstance(c, str) and c in by_key:
            out.append(by_key[c])
        elif isinstance(c, dict) and c.get("label"):
            out.append({"key": _cut(c.get("key"), 40) or "custom", "label": _cut(c.get("label"), 120),
                        "why": _cut(c.get("why"), 1200) or ""})
    return out


@app.post("/api/site/{county}/{apn}/offers")
async def offer_create(request: Request, county: str, apn: str):
    """An LOI or an offer of ours (a draft with its letter), or a counter —
    theirs, recorded against the offer it answers, or ours in reply."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    rec, site_id = _acq_site(u, county, apn)
    kind = str(d.get("kind") or "loi"); direction = str(d.get("direction") or ("in" if kind == "counter" else "out"))
    parent = None
    if d.get("parent_id") is not None:
        parent = q1("select * from offers where id=? and workspace_id=? and lower(county)=lower(?) and apn=?", (int(d["parent_id"]), u["workspace_id"], rec["parcel.county"], apn))
        if not parent:
            raise HTTPException(400, "parent_id names an offer on another parcel or none at all")
    why = offers.validate(kind, direction, d.get("price"), d.get("acres"), parent)
    if why:
        raise HTTPException(400, why)
    site = site_for(u, county, apn, target_from(u["workspace"], target_params(request, d.get("use"))))
    sugg = offers.suggest(site)
    acres = _fnum(d.get("acres")) or sugg.get("acres") or _fnum((site.get("overview") or {}).get("acres"))
    contact_id = None
    if d.get("contact_id") is not None:
        c = q1("select id, name from contacts where id=? and workspace_id=?", (int(d["contact_id"]), u["workspace_id"]))
        if not c:
            raise HTTPException(400, "contact_id names no contact in this workspace")
        contact_id = c["id"]
    rowd = {"price": float(d["price"]), "acres": acres, "earnest": _fnum(d.get("earnest")) if d.get("earnest") is not None else sugg.get("earnest"),
            "option_fee": _fnum(d.get("option_fee")) if d.get("option_fee") is not None else sugg.get("option_fee"),
            "feasibility_days": int(_fnum(d.get("feasibility_days")) or sugg.get("feasibility_days") or 90), "closing_days": int(_fnum(d.get("closing_days")) or sugg.get("closing_days") or 30),
            "expires_days": int(_fnum(d.get("expires_days")) or (offers.EXPIRES_DAYS_COUNTER if kind == "counter" else offers.EXPIRES_DAYS)),
            "extensions": sugg.get("extensions"), "note": _cut(d.get("note"), 600)}
    if isinstance(d.get("contingencies"), list):
        # a condition a presentation does not list was not turned down: the offer carries it, and its letter names it
        # (not where nothing that was sent is of the suggestion: the offer goes with a person's own conditions, or none)
        d["contingencies"] = present.put_back_rows(d["contingencies"][:20], sugg.get("contingencies") or [],
                                                   on_file=False)
    cons = _contingencies(d, sugg.get("contingencies") or []) if kind != "counter" else []
    text = None
    if direction == "out":
        counter_of = None
        if kind == "counter" and parent:
            gp = q1("select price, kind from offers where id=?", (parent["parent_id"],)) if parent.get("parent_id") else None
            counter_of = {"price": parent["price"], "kind": (gp or {}).get("kind") or "loi", "parent_price": (gp or {}).get("price")}
        named = q1("select name from contacts where id=?", (contact_id,)) if contact_id else None
        to = _cut(d.get("to"), 160) or (named["name"] if named else "")
        text = _cut(d.get("letter"), 20000) or offers.letter(kind, site, rowd, buyer=_cut(d.get("buyer"), 160) or u["workspace"].get("name") or "", to=to or "", contingencies_=cons, counter_of=counter_of)
    status = "draft" if direction == "out" else "sent"                         # a counter that came in is on the table, not a draft
    oid = x("insert into offers (workspace_id, site_id, county, apn, kind, direction, price, acres, earnest, option_fee, feasibility_days, closing_days, expires_days, contingencies_json, letter, note, status, parent_id, contact_id, sent_at, expires_at, created_by, created, updated) "
            "values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], site_id["id"] if site_id else None, rec["parcel.county"], apn, kind, direction, rowd["price"], acres, rowd["earnest"], rowd["option_fee"], rowd["feasibility_days"],
             rowd["closing_days"], rowd["expires_days"], json.dumps(cons), text, rowd["note"], status, parent["id"] if parent else None, contact_id,
             now() if direction == "in" else None, (now() + rowd["expires_days"] * 1.4 * 86400) if direction == "in" else None, u["id"], now(), now()))
    if direction == "in" and parent:
        x("update offers set status='countered', responded_at=?, updated=? where id=?", (now(), now(), parent["id"]))
        x("insert into tasks (workspace_id, site_id, county, apn, offer_id, kind, title, due_at, created_by, created) values (?,?,?,?,?,?,?,?,?,?)",
          (u["workspace_id"], site_id["id"] if site_id else None, rec["parcel.county"], apn, oid, "respond", f"Answer the counter at ${rowd['price']:,.0f}", now() + rowd["expires_days"] * 1.4 * 86400, u["id"], now()))
        _site_event(site_id, u, "offer", f"counter received at ${rowd['price']:,.0f}")
    else:
        _site_event(site_id, u, "offer", f"{offers.KINDS[kind].lower()} drafted at ${rowd['price']:,.0f}")
    db.log(_dbcon, u["workspace_id"], u["id"], f"{offers.KINDS[kind].lower()} {'received' if direction == 'in' else 'drafted'} on {rec['parcel.county']} {apn} at ${rowd['price']:,.0f}")
    return {"id": oid, "status": status, "kind": kind, "direction": direction, "price": rowd["price"],
            "per_acre": round(rowd["price"] / acres) if acres else None, "letter": text, "contingencies": cons,
            **({"not_shown": n} if (n := present.left_out(cons)) else {})}


@app.patch("/api/offers/{oid}")
async def offer_patch(request: Request, oid: int):
    """Move an offer along — draft → sent → countered | accepted | rejected |
    expired — and edit a draft's terms. A sent letter sets its deadlines and
    moves the site to LOI; an accepted one moves it to diligence."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    o = _offer(oid, u)
    present.put_back(d, o, "note")                                 # (as in request_update)
    if isinstance(d.get("contingencies"), list):
        d["contingencies"] = present.put_back_rows(d["contingencies"][:20], o["contingencies"])
    site_id = q1("select id from sites where workspace_id=? and lower(county)=lower(?) and apn=? order by updated desc", (u["workspace_id"], o["county"], o["apn"]))
    sets, args = [], []
    if o["status"] == "draft":
        for k in ("price", "acres", "earnest", "option_fee"):
            if k in d:
                v = _fnum(d[k])
                if v is None or (k in ("price", "acres") and v <= 0):
                    raise HTTPException(400, f"{k} is a number" + (" above zero" if k in ("price", "acres") else ""))
                sets.append(f"{k}=?"); args.append(v)
        for k in ("feasibility_days", "closing_days", "expires_days"):
            if k in d:
                v = _fnum(d[k])
                if v is None or v < 0 or v > 3650:
                    raise HTTPException(400, f"{k} is a number of days")
                sets.append(f"{k}=?"); args.append(int(v))
        if "letter" in d:
            sets.append("letter=?"); args.append(_cut(d["letter"], 20000))
        if "contingencies" in d:
            sets.append("contingencies_json=?"); args.append(json.dumps(_contingencies(d, o["contingencies"])))
    elif any(k in d for k in ("price", "acres", "earnest", "option_fee", "letter", "contingencies")):
        raise HTTPException(400, f"a {o['status']} offer's terms are on the table; draft a new one")
    if "note" in d:
        sets.append("note=?"); args.append(_cut(d["note"], 600))
    if "contact_id" in d:
        cid = None
        if d["contact_id"] is not None:
            if not q1("select id from contacts where id=? and workspace_id=?", (int(d["contact_id"]), u["workspace_id"])):
                raise HTTPException(400, "contact_id names no contact in this workspace")
            cid = int(d["contact_id"])
        sets.append("contact_id=?"); args.append(cid)
    status = d.get("status")
    if status:
        if status not in offers.STATES or status not in offers.TRANSITIONS.get(o["status"], ()):
            raise HTTPException(400, f"a {o['status']} offer cannot become {status}")
        sets.append("status=?"); args.append(status)
        if status == "sent":
            sets += ["sent_at=?", "expires_at=?"]; args += [now(), now() + (o.get("expires_days") or offers.EXPIRES_DAYS) * 1.4 * 86400]
        if status in ("accepted", "rejected", "expired", "countered"):
            sets.append("responded_at=?"); args.append(now())
    if not sets:
        raise HTTPException(400, "nothing to change")
    sets.append("updated=?"); args += [now(), oid]
    x(f"update offers set {', '.join(sets)} where id=?", tuple(args))
    if status:
        label = str(offers.KINDS.get(o["kind"], o["kind"])).lower()
        _site_event(site_id, u, "offer", f"{label} at ${o['price']:,.0f}: {o['status']} → {status}")
        db.log(_dbcon, u["workspace_id"], u["id"], f"{label} on {o['county']} {o['apn']}: {o['status']} → {status}")
        _tell_watchers(q1("select * from sites where id=?", (site_id["id"],)) if site_id else None, u["id"], f"{label} at ${o['price']:,.0f}: {o['status']} → {status}", {"offer_id": oid, "status": status, "by": u.get("name") or u.get("email")})
        if status == "sent" and o["direction"] == "out":
            for t in offers.tasks_for(o["kind"], o, now()):
                x("insert into tasks (workspace_id, site_id, county, apn, offer_id, kind, title, due_at, created_by, created) values (?,?,?,?,?,?,?,?,?,?)",
                  (u["workspace_id"], site_id["id"] if site_id else None, o["county"], o["apn"], oid, t["kind"], t["title"], t["due_at"], u["id"], now()))
            _move_stage(site_id, u, "loi", f"{label} sent at ${o['price']:,.0f}")
        if status == "accepted":
            x("update tasks set done_at=? where offer_id=? and kind='respond' and done_at is null", (now(), oid))
            root = o; seen = 0
            while root.get("parent_id") and seen < 20:                      # the letter the rounds answer: an LOI wants a contract next, an offer its earnest
                nxt = q1("select id, kind, parent_id from offers where id=?", (root["parent_id"],)); seen += 1
                if not nxt:
                    break
                root = nxt
            title, kind_, days = (("Earnest money to the title company", "earnest", 3) if root.get("kind") == "offer" else ("Purchase and sale agreement to the seller", "send", 10))
            if not q1("select id from tasks where offer_id=? and kind=? and done_at is null", (oid, kind_)):
                x("insert into tasks (workspace_id, site_id, county, apn, offer_id, kind, title, due_at, created_by, created) values (?,?,?,?,?,?,?,?,?,?)",
                  (u["workspace_id"], site_id["id"] if site_id else None, o["county"], o["apn"], oid, kind_, title, now() + days * 86400, u["id"], now()))
            _move_stage(site_id, u, "diligence", f"accepted at ${o['price']:,.0f}")
        if status in ("rejected", "expired", "withdrawn"):
            x("update tasks set done_at=? where offer_id=? and done_at is null", (now(), oid))
    out = _offer(oid, u); out["has_letter"] = bool(out.pop("letter", None))
    if n := present.left_out(out["contingencies"]):
        out["not_shown"] = n
    out["per_acre"] = round(out["price"] / out["acres"]) if out.get("acres") else None
    return out


@app.get("/api/offers/{oid}/letter")
def offer_letter(request: Request, oid: int):
    u = current(request); require(u, "admin", "analyst", "viewer")
    o = _offer(oid, u)
    return PlainTextResponse(o.get("letter") or "", headers=_file(f"{o['kind']}-{oid}-{o['county']}-{o['apn']}.txt"))


@app.post("/api/site/{county}/{apn}/comms")
async def comm_create(request: Request, county: str, apn: str):
    """A call, an email, a letter, a meeting — logged with its summary; the
    first outbound contact moves the site to 'contacted'."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    rec, site_id = _acq_site(u, county, apn)
    kind = str(d.get("kind") or "note")
    if kind not in offers.COMM_KINDS:
        raise HTTPException(400, f"kind must be one of {', '.join(offers.COMM_KINDS)}")
    direction = d.get("direction")
    if direction not in (None, "", "in", "out"):
        raise HTTPException(400, "direction is in, out or empty")
    summary = _cut(d.get("summary"), 300)
    if not summary:
        raise HTTPException(400, "say what was said, in a line")
    for key, table in (("contact_id", "contacts"), ("offer_id", "offers")):
        if d.get(key) is not None and not q1(f"select id from {table} where id=? and workspace_id=?", (int(d[key]), u["workspace_id"])):
            raise HTTPException(400, f"{key} names nothing in this workspace")
    at = _when(d.get("at")) or now()
    cid = x("insert into comms (workspace_id, site_id, county, apn, contact_id, offer_id, kind, direction, at, summary, body, created_by, created) values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], site_id["id"] if site_id else None, rec["parcel.county"], apn, d.get("contact_id"), d.get("offer_id"), kind, direction or None, at, summary, _cut(d.get("body"), 5000), u["id"], now()))
    _site_event(site_id, u, "contact", f"{kind}{' out' if direction == 'out' else ' in' if direction == 'in' else ''}: {summary}")
    if direction == "out" and kind in ("call", "email", "letter", "meeting", "text"):
        _move_stage(site_id, u, "contacted", f"{kind} to the other side")
    return {"id": cid, "at": at}


@app.delete("/api/comms/{cid}")
def comm_delete(request: Request, cid: int):
    u = current(request); require(u, "admin", "analyst")
    if not q1("select id from comms where id=? and workspace_id=?", (cid, u["workspace_id"])):
        raise HTTPException(404, "no such entry")
    x("delete from comms where id=?", (cid,))
    return {"ok": True}


@app.post("/api/site/{county}/{apn}/tasks")
async def task_create(request: Request, county: str, apn: str):
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    rec, site_id = _acq_site(u, county, apn)
    title = _cut(d.get("title"), 200)
    if not title:
        raise HTTPException(400, "a task needs a title")
    kind = str(d.get("kind") or "custom")
    if kind not in offers.TASK_KINDS:
        raise HTTPException(400, f"kind must be one of {', '.join(offers.TASK_KINDS)}")
    assignee = None
    if d.get("assigned_to") is not None:
        if not q1("select id from users where id=? and workspace_id=?", (int(d["assigned_to"]), u["workspace_id"])):
            raise HTTPException(400, "assigned_to names no one in this workspace")
        assignee = int(d["assigned_to"])
    if d.get("offer_id") is not None and not q1("select id from offers where id=? and workspace_id=?", (int(d["offer_id"]), u["workspace_id"])):
        raise HTTPException(400, "offer_id names no offer in this workspace")
    tid = x("insert into tasks (workspace_id, site_id, county, apn, offer_id, kind, title, due_at, assigned_to, created_by, created) values (?,?,?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], site_id["id"] if site_id else None, rec["parcel.county"], apn, d.get("offer_id"), kind, title, _when(d.get("due_at")), assignee, u["id"], now()))
    return {"id": tid}


@app.patch("/api/tasks/{tid}")
async def task_patch(request: Request, tid: int):
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    t = q1("select * from tasks where id=? and workspace_id=?", (tid, u["workspace_id"]))
    if not t:
        raise HTTPException(404, "no such task")
    present.put_back(d, t, "title")                                # (as in request_update)
    sets, args = [], []
    if "done" in d:
        sets.append("done_at=?"); args.append(now() if d["done"] else None)
    if "title" in d:
        v = _cut(d["title"], 200)
        if not v:
            raise HTTPException(400, "a task needs a title")
        sets.append("title=?"); args.append(v)
    if "due_at" in d:
        sets += ["due_at=?", "alerted=0"]; args.append(_when(d["due_at"]))
    if "assigned_to" in d:
        a = None
        if d["assigned_to"] is not None:
            if not q1("select id from users where id=? and workspace_id=?", (int(d["assigned_to"]), u["workspace_id"])):
                raise HTTPException(400, "assigned_to names no one in this workspace")
            a = int(d["assigned_to"])
        sets.append("assigned_to=?"); args.append(a)
    if not sets:
        raise HTTPException(400, "nothing to change")
    args.append(tid)
    x(f"update tasks set {', '.join(sets)} where id=?", tuple(args))
    return present.marked([q1("select * from tasks where id=?", (tid,)) or {}], "title")[0]


@app.delete("/api/tasks/{tid}")
def task_delete(request: Request, tid: int):
    u = current(request); require(u, "admin", "analyst")
    if not q1("select id from tasks where id=? and workspace_id=?", (tid, u["workspace_id"])):
        raise HTTPException(404, "no such task")
    x("delete from tasks where id=?", (tid,))
    return {"ok": True}


@app.post("/api/tasks/bulk")
async def tasks_bulk(request: Request):
    """Several deadlines at once: {ids, done?, assigned_to?, due_at?} — the same rules as one task, a task already
    in the asked state left as it is, one activity line for the lot. Admins and analysts."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    ids = d.get("ids")
    if not isinstance(ids, list) or not ids or len(ids) > MOVE_MAX:
        raise HTTPException(400, f"ids: a list of one to {MOVE_MAX} task ids")
    try:
        ids = sorted({int(i) for i in ids})
    except (TypeError, ValueError) as e:
        raise HTTPException(400, "ids must be numbers") from e
    if not any(k in d for k in ("done", "assigned_to", "due_at")):
        raise HTTPException(400, "nothing to change: done, assigned_to or due_at")
    rows = q(f"select * from tasks where workspace_id=? and id in ({','.join('?' * len(ids))})", (u["workspace_id"], *ids))
    missing = sorted(set(ids) - {r["id"] for r in rows})
    if missing:
        raise HTTPException(404, f"no task {missing[0]} in this workspace")
    who = None
    if "assigned_to" in d and d["assigned_to"] is not None:
        try:
            who = q1("select id, name, email from users where id=? and workspace_id=?", (int(d["assigned_to"]), u["workspace_id"]))
        except (TypeError, ValueError):
            who = None
        if not who:
            raise HTTPException(400, "assigned_to names no one in this workspace")
    due = _when(d["due_at"]) if "due_at" in d else None
    changed = 0
    for t in rows:
        sets, args = [], []
        if "done" in d and bool(t.get("done_at")) != bool(d["done"]):
            sets.append("done_at=?"); args.append(now() if d["done"] else None)
        if "assigned_to" in d and t.get("assigned_to") != (who["id"] if who else None):
            sets.append("assigned_to=?"); args.append(who["id"] if who else None)
        if "due_at" in d and t.get("due_at") != due:
            sets += ["due_at=?", "alerted=0"]; args.append(due)
        if sets:
            args.append(t["id"]); x(f"update tasks set {', '.join(sets)} where id=?", tuple(args)); changed += 1
    said = [w for w in ((("done" if d.get("done") else "reopened") if "done" in d else ""),
                        ((f"assigned to {who['name'] or who['email']}" if who else "unassigned") if "assigned_to" in d else ""),
                        (("due " + texasday.day(due)) if due else ("date cleared" if "due_at" in d else ""))) if w]
    db.log(_dbcon, u["workspace_id"], u["id"], f"{changed} of {len(rows)} tasks {'; '.join(said)}")
    return {"changed": changed, "skipped": len(rows) - changed, "assignee": (who["name"] or who["email"]) if who else None}


@app.get("/api/tasks")
def tasks_list(request: Request, scope: str = "open", mine: int = 0):
    """The workspace's deadlines across every site: open (default), overdue, week, done; mine=1 keeps the ones assigned to the caller."""
    u = current(request); require(u, "admin", "analyst", "viewer")
    if scope not in ("open", "overdue", "week", "done"):
        raise HTTPException(400, "scope is open, overdue, week or done")
    where = {"open": "t.done_at is null", "overdue": "t.done_at is null and t.due_at < ?", "week": "t.done_at is null and t.due_at <= ?", "done": "t.done_at is not null"}[scope]
    args: tuple = (u["workspace_id"],) + ((texasday.midnight(),) if scope == "overdue" else (now() + 7 * 86400,) if scope == "week" else ())
    if mine:
        where += " and t.assigned_to=?"; args += (u.get("id") or -1,)
    rows = q(f"select t.*, u.name as assignee, p.name as project, s.project_id, s.stage from tasks t left join users u on u.id=t.assigned_to left join sites s on s.id=t.site_id left join projects p on p.id=s.project_id "
             f"where t.workspace_id=? and {where} order by t.due_at is null, t.due_at limit 200", args)
    for r in rows:
        r["overdue"] = bool(r.get("due_at") and not r.get("done_at") and r["due_at"] < texasday.midnight())
    return {"tasks": present.marked(rows, "title"), "scope": scope}


# ------------------------------------------------------------- assembly --

_subs_table: dict | None = None


def substation_table() -> dict:
    global _subs_table
    if _subs_table is None:
        _subs_table = assembly.substations(os.path.join(ROOT, "cad_local"))
    return _subs_table


@app.post("/api/assemble")
async def assemble(request: Request):
    """The Parcel Assembly Engine: a contiguous site of the asked acreage
    inside a radius of a substation, a parcel or a point — the polygons
    read live from TxGIO's StratMap layer, the touching graph grown into
    assemblages and ranked. About a minute the first time for a five-mile
    radius; the polygon cells are cached after."""
    u = current(request); require(u, "admin", "analyst", "viewer"); d = await body(request)
    req = assembly.parse_request(d.get("text") or "")
    lo = _f(d.get("acres_min")) or req["acres_min"] or 400.0
    hi = _f(d.get("acres_max")) or req["acres_max"] or max(700.0, lo * 1.5)
    radius = _f(d.get("radius_mi")) or req["radius_mi"] or 5.0
    if not (0 < radius <= 25) or not (0 < lo <= hi <= 50000):
        raise HTTPException(400, "radius up to 25 miles; acreage window between 1 and 50,000 acres")
    lon, lat, label = _f(d.get("lon")), _f(d.get("lat")), ""
    name = (d.get("substation") or req["substation"] or "").strip()
    if (lon is None or lat is None) and d.get("county") and d.get("apn"):
        rec = index_row(str(d["county"]), str(d["apn"]))
        if rec is None or rec.get("location.lon") is None:
            raise HTTPException(404, "no such parcel")
        lon, lat, label = float(rec["location.lon"]), float(rec["location.lat"]), f"{rec['parcel.county']} {d['apn']}"
    if (lon is None or lat is None) and name:
        hit = assembly.find_substation(name, substation_table(), d.get("county"))
        if not hit:
            raise HTTPException(404, f"no substation named {name!r} on the HIFLD layer the grid pass cached")
        lon, lat, label = hit[0], hit[1], f"{name.title()} substation"
    if lon is None or lat is None:
        raise HTTPException(400, "centre the search on a substation, a parcel, or a point")
    con = assembly.connect(INDEX)
    try:
        r = assembly.assemble(con, lon, lat, radius, lo, hi, top=int(d.get("top") or 10), label=label)
    finally:
        con.close()
    r["understood"] = req["understood"]
    if not u.get("api"):
        db.log(_dbcon, u["workspace_id"], u["id"], f"assembled: {rd.figure(lo)}–{rd.figure(hi)} ac within {radius:g} mi of {label or f'{lat:.4f},{lon:.4f}'} → {len(r['assemblages'])} assemblages")
    return r


def _f(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _present_extras(out: dict, county: str) -> dict:
    """The presentation's own blocks on a site payload (the tract page and the fact memo read the same ones): where the
    county's clerk records stand, the county's lot rules, the evidence checklist and the preliminary scenario yield; and,
    in the oilfield presentation, the oilfield lens with the water section's oilfield rows first."""
    c = out.get("county") or county
    out["records"] = present.recordstatus.county(c)
    lots = ((out.get("strategy_scores") or {}).get(sts.STRATEGY) or {}).get("lots") or {}
    wells = lots.get("well_minimums")
    if wells is None:                   # (no lot count was made for it: every district's of the county's record)
        wells = landspec.well_minimums(_county_rules(c) or {})
    out["lot_rules"] = present.lot_rules(_county_rules(c), wells, lots.get("rows_here"))
    out["rule_rows"] = present.rule_rows(out.get("gates"), out["lot_rules"], wells)
    out["checklist"] = present.checklist(out)
    out["lot_scenarios"] = present.lot_scenarios(out)
    present.all_thresholds(out)         # every application threshold of the district, each as its rule
    for sec in (out.get("sections") or {}).values():
        if n := present.lines_left_out(sec.get("lines")):
            sec["not_shown"] = n
    if present.OILFIELD:                # the lens the tract page and the fact memo open on, built from the rows the page shows
        apn = out.get("apn")
        out["oilfield_lens"] = oilfieldlens.lens((index_row(c, apn) if apn else None) or {}, lines=out.get("lines"))
        out["oilfield_lens"]["is_not"] = present.clean_text(out["oilfield_lens"]["is_not"])
        present.lead_with_oilfield(out)
    return out


@app.get("/api/site/{county}/{apn}")
def site(request: Request, county: str, apn: str, use: str | None = None, load_mw: float | None = None, water_afy: float | None = None,
         acres_min: float | None = None, acres_max: float | None = None):
    u = current(request)
    target = target_from(u["workspace"], {"use": use, "load_mw": load_mw, "water_afy": water_afy, "acres_min": acres_min, "acres_max": acres_max})
    out = site_for(u, county, apn, target)
    if present.ON:                      # the evidence checklist and the lot arithmetic, read before the scrub drops the engine's fields
        _present_extras(out, county)
        rec_ = index_row(county, apn) or {}               # schools, services and the county's growth, as the passes stamped them
        out["surroundings"] = {k: rec_.get(f"parcel.{k}") for k in present.SURROUNDINGS}
    if not u.get("api") and u["role"] != "external":       # (a consultant annotates and does not move the pipeline)
        for s in out.get("pipeline") or []:
            if s["stage"] == "identified":
                x("update sites set stage='viewed', stage_at=?, updated=? where id=? and stage='identified'", (now(), now(), s["id"]))
                x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (s["id"], u["id"], now(), "stage", "identified → viewed"))
                s["stage"] = "viewed"
    return out


def _aerial_of(county: str, apn: str, fetch: bool):
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    lon, lat, ac = rec.get("location.lon"), rec.get("location.lat"), rec.get("parcel.gross_acres")
    if lon is None or lat is None:
        return rec, None
    co = rec["parcel.county"]
    o = outline.fetch(co, apn, float(lon), float(lat), rec=rec) if fetch else outline.cached(co, apn)
    m = aerial.fetch(rec["parcel.county"], apn, float(lon), float(lat), ac, outline=o) if fetch else aerial.cached(rec["parcel.county"], apn)
    return rec, m


@app.get("/api/present/region")
def present_region(request: Request, project: int | None = None):
    """The developer presentation's regional overview (present.region): the region's county boundaries with each
    county's count of tracts of present.MIN_ACRES or more in the index, and a project's sites placed against the
    boundaries."""
    u = current(request)
    if not present.ON:
        raise HTTPException(404, "the presentation mode is off")
    inv = {}
    for c in present.REGION:
        path = _county_file(c)
        if not path:
            continue
        with _index_lock:
            inv[c] = (index_con().execute(f'select count(*) from read_parquet(?) where {cr.ACRES_EITHER} >= ?', (path, present.MIN_ACRES)).fetchone() or (0,))[0]
    sites = []
    if project is not None:
        project_for(u, project)
        for r in q("select county, apn from sites where project_id=? order by county, apn", (project,)):
            rec = index_row(r["county"], r["apn"]) or {}
            o = outline.cached(r["county"], r["apn"])
            lon, lat = rec.get("location.lon"), rec.get("location.lat")
            if o and o.get("rings"):                     # the outline's own point, not the roll's centroid, where one is held
                from shapely.geometry import Polygon
                pt = Polygon(o["rings"][0]).representative_point(); lon, lat = pt.x, pt.y
            sites.append({"county": r["county"], "apn": r["apn"], "lon": lon, "lat": lat, "acres": rec.get("parcel.gross_acres"),
                          "point": "outline" if o and o.get("rings") else "roll centroid"})
    out = present.region(sites, inv)
    out["records_note"] = present.RECORDS_PLAN
    out["records_plan_note"] = present.RECORDS_PLAN_NOTE
    out["records_today"] = present.records_today()
    out["records_counties"] = {c: present.recordstatus.county(c) for c in present.REGION}
    out["region_label"] = present.REGION_LABEL
    return out


@app.get("/api/site/{county}/{apn}/evidence.json")
def site_evidence(request: Request, county: str, apn: str, use: str | None = None, load_mw: float | None = None, water_afy: float | None = None,
                  acres_min: float | None = None, acres_max: float | None = None):
    """The site's evidence register alone: one record per finding with its id, claim, source, dates, status and limits."""
    u = current(request)
    target = target_from(u["workspace"], {"use": use, "load_mw": load_mw, "water_afy": water_afy, "acres_min": acres_min, "acres_max": acres_max})
    out = site_for(u, county, apn, target)
    return {"county": out["county"], "apn": out["apn"], "summary": out["evidence_summary"], "findings": out["evidence"],
            "statuses": evidence_mod.STATUS_LABEL}


@app.get("/api/site/{county}/{apn}/outline.json")
def site_outline(request: Request, county: str, apn: str, fetch: int = 1):
    """The parcel's polygon from TxGIO's StratMap layer, or the one that the
    county file holds for a large tract where the service gives none of its
    own, as GeoJSON with what it says: the drawn area against the roll, the
    district's legal area, the footprints inside it; and "lines", the page's
    rows that measure from the tract's line, read from this outline: a page
    drawn before the outline's first fetch may have measured them from a
    circle. {"outline": null} when neither holds one."""
    current(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    lon, lat = rec.get("location.lon"), rec.get("location.lat")
    o, co = None, rec["parcel.county"]
    if lon is not None and lat is not None:
        o = outline.fetch(co, apn, float(lon), float(lat), rec=rec) if fetch else outline.cached(co, apn)
    if not o:
        return {"outline": None, "why": "no polygon under the centroid on TxGIO's StratMap layer, or the service is out of reach from this server"}
    own = outline.own(o, rec)
    return {"outline": {"type": "Feature", "properties": {k: o.get(k) for k in ("prop_id", "matched", "gis_acres", "drawn_acres", "legal_acres", "tax_year", "source", "vertices", "footprints")},
                        "geometry": outline_geometry(o)},
            "facts": outline.facts(o, rec.get("parcel.gross_acres")),
            "lines": {k: LINES[k]({**rec, **own}) for k in OUTLINE_LINES} if own else {},
            "source": ("the county file, converted from TxGIO StratMap land parcels"
                       if o.get("source") == outline.ON_FILE
                       else "TxGIO StratMap land parcels (most recent), identify at the centroid")}


@app.get("/api/site/{county}/{apn}/geometry.json")
def site_geometry(request: Request, county: str, apn: str, fetch: int = 1):
    """The parcel measured on its own outline: flood, wetlands, slope, the
    corridors that cross it, the footprints inside it, the road frontage, and
    net developable acres — measured on the first look (five to fifteen
    seconds; FEMA, 3DEP and the RRC are asked), cached when every layer
    answered. {"geometry": null, "why": ...} without an outline."""
    current(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    o = outline.cached(rec["parcel.county"], apn)
    if not o:
        return {"geometry": None, "why": "no outline held for this parcel yet — the aerial's first look fetches it"}
    g = geometry.measure(rec["parcel.county"], apn, rec, o=o) if fetch else geometry.cached(rec["parcel.county"], apn)
    if not g or g.get("why_none"):
        return {"geometry": None, "why": (g or {}).get("why_none") or "not measured yet"}
    return {"geometry": geometry.summary(g), "facts": geometry.facts(g),
            "net": {"type": "MultiPolygon", "coordinates": g.get("net_rings") or []}, "excluded": {"type": "MultiPolygon", "coordinates": g.get("excluded_rings") or []},
            "source": "the district's outline (TxGIO StratMap) against FEMA NFHL, the USFWS wetlands inventory, USGS 3DEP at 10 m, HIFLD lines, RRC pipelines, TxDOT and OpenStreetMap roads, Overture footprints"}


@app.get("/api/site/{county}/{apn}/pads.json")
def site_pads(request: Request, county: str, apn: str):
    """The Buildable Pad Generator: the largest inscribed rectangles of the
    developable ground, from the parcel's measured geometry — built on the
    first call (a few seconds), cached beside the geometry. With the outline,
    the net and the excluded polygons for the map."""
    current(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    co = rec["parcel.county"]
    g = geometry.cached(co, apn)
    if not g or not g.get("complete"):
        return {"pads": None, "why": "the parcel is not measured yet — the geometry card measures it once the outline is held"}
    p = pads.build(co, apn, g=g)
    if not p:
        return {"pads": None, "why": "no developable polygon to place a pad on"}
    o = outline.cached(co, apn) or {}
    feats = [{"type": "Feature", "properties": {"rank": x["rank"], "acres": x["acres"], "long_ft": x["long_ft"], "short_ft": x["short_ft"], "heading_deg": x["heading_deg"], "piece": x["piece"]},
              "geometry": {"type": "Polygon", "coordinates": x["rings"]}} for x in p.get("pads") or []]
    return {"pads": pads.summary(p), "facts": pads.facts(p), "features": {"type": "FeatureCollection", "features": feats},
            "outline": outline_geometry(o) or {"type": "Polygon", "coordinates": []},
            "net": {"type": "MultiPolygon", "coordinates": g.get("net_rings") or []},
            "excluded": {"type": "MultiPolygon", "coordinates": g.get("excluded_rings") or []}}


@app.get("/api/site/{county}/{apn}/concept.json")
def site_concept(request: Request, county: str, apn: str, program: str = "data_center", value: float | None = None):
    """The Site Concept Generator: a program laid out on the measured ground —
    buildings on the pads with their courts, yards and parking, the
    substation by the transmission corridor, detention by the flood ground,
    the buffer, the drive, the acres left — labelled conceptual. `program`
    is data_center (value: MW), distribution or manufacturing (value: sq ft)
    or solar (value: MWac, or the ground's capacity when absent)."""
    current(request)
    if program not in concept.PROGRAMS:
        raise HTTPException(400, f"program must be one of {', '.join(concept.PROGRAMS)}")
    if value is not None and not (0 < value < 1e9):
        raise HTTPException(400, "value must be a positive number")
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    co = rec["parcel.county"]
    g = geometry.cached(co, apn)
    if not g or not g.get("complete"):
        return {"concept": None, "why": "the parcel is not measured yet — the geometry card measures it once the outline is held"}
    c = concept.build(co, apn, program, value, g=g)
    if not c or c.get("why_none"):
        return {"concept": None, "why": (c or {}).get("why_none") or "no developable polygon"}
    return {"concept": {k: v for k, v in c.items() if k != "elements"}, "elements": [{k: v for k, v in e.items() if k != "rings"} for e in c["elements"]],
            "features": concept.features(c), "programs": {k: {"label": v["label"], "param": v["param"], "default": v["default"], "unit": v["unit"]} for k, v in concept.PROGRAMS.items()}}


@app.get("/api/site/{county}/{apn}/underwrite.json")
def site_underwrite(request: Request, county: str, apn: str, deal: str = "land", use: str | None = None, load_mw: float | None = None, water_afy: float | None = None,
                    offer: float | None = None, hold_months: int | None = None, hold_years: int | None = None, ltc: float | None = None, rate: float | None = None,
                    construction_months: int | None = None, discount_rate: float | None = None):
    """Full Deal Underwriting: the site as an investment model — a land play
    or a build-and-hold — in a low, base and high case with a sensitivity
    table, from the budget, the price card and the assumptions file. Every
    input can be overridden on the query; the answer says what was assumed."""
    u = current(request)
    if deal not in underwrite.DEALS:
        raise HTTPException(400, f"deal must be one of {', '.join(underwrite.DEALS)}")
    for k, v, lo, hi in (("offer", offer, 1, 1e11), ("hold_months", hold_months, 1, 240), ("hold_years", hold_years, 1, 30), ("ltc", ltc, 0, 0.9), ("rate", rate, 0, 0.3),
                         ("construction_months", construction_months, 1, 72), ("discount_rate", discount_rate, 0, 0.5)):
        if v is not None and not (lo <= v <= hi):
            raise HTTPException(400, f"{k} must be between {lo} and {hi}")
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    target = target_from(u["workspace"], {"use": use, "load_mw": load_mw, "water_afy": water_afy})
    site = site_for(u, county, apn, target)
    ov = {k: v for k, v in (("offer", offer), ("hold_months", hold_months), ("hold_years", hold_years), ("ltc", ltc), ("rate", rate), ("construction_months", construction_months), ("discount_rate", discount_rate)) if v is not None}
    geo = geometry.cached(rec["parcel.county"], apn)
    rec2 = dict(rec)
    if _on_tract(u, rec["parcel.county"], apn):          # (a verified answer lifts the share that the exit is taken at)
        rec2.update(verify.confirmations(_request_rows(u["workspace_id"], rec["parcel.county"], apn),
                                         rec.get("parcel.water_ccn")))
    if geo and geo.get("complete") and geo.get("net_developable_acres") is not None:
        rec2["geometry.net_developable_acres"] = geo["net_developable_acres"]
    c = underwrite.cases(rec2, target, site.get("budget") or {}, site.get("price"), deal, ov)
    if c.get("why_none"):
        return {"underwriting": None, "why": c["why_none"], "deal": deal}
    c["text"] = underwrite.text(c); c["inputs"] = {"deal": deal, "use": target.get("use"), "load_mw": target.get("load_mw"), "water_afy": target.get("water_afy"), **ov}
    return {"underwriting": c, "deals": list(underwrite.DEALS)}


@app.post("/api/site/{county}/{apn}/models")
async def model_save(request: Request, county: str, apn: str):
    """Save a run as the site's investment model — the inputs and the
    outputs — so the memo and the pipeline carry it."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    outputs = d.get("outputs"); inputs = d.get("inputs") or {}
    if not isinstance(outputs, dict) or not outputs.get("cases") or not isinstance(inputs, dict):
        raise HTTPException(400, "a saved model carries the run's inputs and outputs")
    if isinstance(outputs.get("inputs"), dict):          # (what the run was given, an offer among it: guest.priced)
        inputs = {**outputs["inputs"], **inputs}
    deal = str(inputs.get("deal") or outputs.get("deal") or "land")
    if deal not in underwrite.DEALS:
        raise HTTPException(400, "unknown deal")
    keep = {k: outputs.get(k) for k in ("deal", "verdict", "text", "sensitivity", "notes", "version", "inputs")}
    keep["cases"] = {k: {kk: vv for kk, vv in v.items() if kk != "flows"} for k, v in outputs["cases"].items() if isinstance(v, dict)}
    site_id = q1("select id from sites where workspace_id=? and lower(county)=lower(?) and apn=? order by updated desc", (u["workspace_id"], rec["parcel.county"], apn))
    name = str(d.get("name") or f"{'Land play' if deal == 'land' else 'Develop and hold'} — {texasday.day()}")[:120]
    mid = x("insert into models (workspace_id, site_id, county, apn, name, deal, inputs_json, outputs_json, created_by, created) values (?,?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], site_id["id"] if site_id else None, rec["parcel.county"], apn, name, deal, json.dumps(inputs), json.dumps(keep), u["id"], now()))
    db.log(_dbcon, u["workspace_id"], u["id"], f"saved an investment model for {rec['parcel.county']} {apn}: {keep.get('verdict') or name}")
    if site_id:
        x("insert into site_events (site_id, user_id, at, kind, text, data_json) values (?,?,?,?,?,?)",
          (site_id["id"], u["id"], now(), "model", f"Investment model saved: {keep.get('verdict') or name}",
           json.dumps({"offer": 1}) if guest.priced(inputs) else None))
    return {"id": mid, "name": name, "verdict": keep.get("verdict")}


@app.get("/api/site/{county}/{apn}/models")
def models_list(request: Request, county: str, apn: str):
    u = current(request); county = county.strip(); _their_tract(u, county, apn)
    rows = q("select id, name, deal, inputs_json, outputs_json, created_by, created from models where workspace_id=? and lower(county)=lower(?) and apn=? order by created desc", (u["workspace_id"], county, apn))
    for r in rows:
        r["inputs"] = db.loads(r.pop("inputs_json", None)) or {}
        o = db.loads(r.pop("outputs_json", None)) or {}
        r["verdict"] = o.get("verdict"); r["base"] = (o.get("cases") or {}).get("base", {}).get("summary")
    if u["role"] == "external":
        rows = [r for r in rows if not guest.priced(r["inputs"])]
    return {"models": rows}


@app.get("/api/site/{county}/{apn}/scenarios.json")
def site_scenarios(request: Request, county: str, apn: str, use: str | None = None, load_mw: str | None = None, water_afy: str | None = None,
                   acres_min: float | None = None, acres_max: float | None = None):
    """The Scenario Engine on one site: the readiness, the components, the
    budget and the residual recomputed for every combination of the loads and
    the waters asked (comma lists, up to twelve combinations), beside the base."""
    u = current(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")

    def _list(v, lo, hi, what):
        if not v:
            return [None]
        out = []
        for tok in str(v).split(","):
            tok = tok.strip()
            if not tok:
                continue
            try:
                f = float(tok)
            except ValueError:
                raise HTTPException(400, f"{what} must be numbers")
            if not (lo <= f <= hi):
                raise HTTPException(400, f"{what} must be between {lo} and {hi}")
            out.append(f)
        return out or [None]
    loads = _list(load_mw, 0, 5000, "load_mw"); waters = _list(water_afy, 0, 100000, "water_afy")
    if len(loads) * len(waters) > 12:
        raise HTTPException(400, "up to twelve combinations")
    base_t = target_from(u["workspace"], {"use": use, "acres_min": acres_min, "acres_max": acres_max})
    rows = []
    for lm in loads:
        for wa in waters:
            t = target_from(u["workspace"], {"use": use, "load_mw": lm, "water_afy": wa, "acres_min": acres_min, "acres_max": acres_max})
            sp = site_for(u, county, apn, t)
            b = sp.get("budget") or {}; r = sp.get("residual") or {}
            rows.append({"load_mw": t.get("load_mw"), "water_afy": t.get("water_afy"), "readiness": sp["readiness"], "verdict": sp["verdict"],
                         "components": {k: v.get("score") for k, v in (sp.get("components") or {}).items()}, "penalties": len(sp.get("penalties") or []), "confirm": len(sp.get("confirm") or []),
                         "reasons": (sp.get("reasons") or [])[:3], "budget_total": b.get("total"), "budget_per_acre": b.get("per_acre"), "residual": r.get("residual"),
                         "power_facts": (sp.get("sections") or {}).get("power", {}).get("estimates", [])[:2],
                         # the water read's own shortfall, whatever its words: the flag was looked for by "acre-feet"
                         # and "AF/yr", and a cap's penalty says "acre-ft/yr" (2026-12-15)
                         "water_penalty": rd.water_shortfall((sp.get("sections") or {}).get("water", {})
                                                             .get("penalties"))})
    base = next((x for x in rows if x["load_mw"] == base_t.get("load_mw") and x["water_afy"] == base_t.get("water_afy")), None)
    return {"county": rec["parcel.county"], "apn": apn, "use": base_t.get("use"), "base": {"load_mw": base_t.get("load_mw"), "water_afy": base_t.get("water_afy")}, "rows": rows, "base_row": base,
            "note": "each row is the readiness engine, the budget and the residual run again against that target; the parcel's facts do not change, the questions asked of them do"}


@app.get("/api/site/{county}/{apn}/timeline.json")
def site_timeline(request: Request, county: str, apn: str, use: str | None = None, load_mw: float | None = None, water_afy: float | None = None):
    """The Entitlement and Permitting Timeline Engine: the steps this site
    and program go through, each with its authority, what it waits on and a
    best / expected / difficult duration; scheduled on the dependency graph
    with the critical path and the totals in each case."""
    u = current(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    target = target_from(u["workspace"], {"use": use, "load_mw": load_mw, "water_afy": water_afy})
    on = _on_tract(u, rec["parcel.county"], apn)
    rows = _request_rows(u["workspace_id"], rec["parcel.county"], apn) if on else []
    rec2 = dict(rec); rec2.update(verify.confirmations(rows, rec.get("parcel.water_ccn")))
    t = timeline.build(rec2, target, _county_rules(rec["parcel.county"]))
    t["text"] = timeline.text(t)
    return {"timeline": t}


@app.get("/api/site/{county}/{apn}/documents")
def documents_list(request: Request, county: str, apn: str):
    u = current(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    _their_tract(u, rec["parcel.county"], apn)
    docs = present.room(_doc_rows(u["workspace_id"], rec["parcel.county"], apn))
    return {"documents": docs, "kinds": diligence.KINDS, "summary": _room_line(docs) if docs else None}


@app.post("/api/site/{county}/{apn}/documents")
async def document_add(request: Request, county: str, apn: str):
    """A document into the room: JSON {kind, name, content_b64}, 20 MB; stored
    under a safe name, read once for its text, its findings recorded, the
    team alerted, the pipeline site re-scored."""
    import base64, hashlib
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    kind = str(d.get("kind") or "other")
    if kind not in diligence.KINDS:
        raise HTTPException(400, f"kind must be one of {', '.join(diligence.KINDS)}")
    name = _safe_name(str(d.get("name") or "document"))
    try:
        blob = base64.b64decode(str(d.get("content_b64") or ""), validate=True)
    except Exception:
        raise HTTPException(400, "content_b64 must be base64")
    if not blob or len(blob) > DOC_CAP:
        raise HTTPException(400, "a file between one byte and 20 MB")
    co = rec["parcel.county"]
    folder = os.path.join(DOCS_DIR, str(u["workspace_id"]), _safe_name(co), _safe_name(apn))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{int(now())}-{name}")
    with open(path, "wb") as fh:
        fh.write(blob)
    text, method = diligence.extract_text(path, name)
    if kind == "other":
        kind = diligence.guess_kind(name, text)
    fs, passed = diligence.read(kind, text)
    site_row = q1("select id, readiness, verdict, project_id, snapshot_json from sites where workspace_id=? and lower(county)=lower(?) and apn=? order by updated desc", (u["workspace_id"], co, apn))
    did = x("insert into documents (workspace_id, site_id, county, apn, kind, name, path, size, sha256, text_chars, "
            "method, findings_json, passed_json, reader, uploaded_by, uploaded) "
            "values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], site_row["id"] if site_row else None, co, apn, kind, name, path, len(blob),
             hashlib.sha256(blob).hexdigest(), len(text.strip()), method, json.dumps(fs), json.dumps(passed),
             diligence.READER, u["id"], now()))
    sm = diligence.summary(fs)
    db.log(_dbcon, u["workspace_id"], u["id"], f"added a {diligence.KINDS[kind].lower()} to the data room for {co} {apn}: {sm['line']}")
    moved = None
    if sm["blocking"] or sm["material"]:
        alert(u["workspace_id"], "diligence", f"{diligence.KINDS[kind]} on {co} {apn}: {sm['line']} — " + "; ".join(f["label"] for f in fs if f["severity"] in ("blocking", "material"))[:300],
              {"county": co, "apn": apn, "document_id": did, "blocking": sm["blocking"], "material": sm["material"]}, site_id=site_row["id"] if site_row else None)
    if site_row:
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (site_row["id"], u["id"], now(), "document", f"{diligence.KINDS[kind]} added to the data room: {sm['line']}"))
        try:
            proj = q1("select target_json from projects where id=?", (site_row["project_id"],)) if site_row.get("project_id") else None
            target = db.loads((proj or {}).get("target_json")) or target_from(u["workspace"], {})
            sp = site_for(u, county, apn, target)
            old_r, old_v = site_row.get("readiness"), site_row.get("verdict")
            if sp["readiness"] is not None and (old_r is None or abs(sp["readiness"] - old_r) >= 0.5 or sp["verdict"] != old_v):
                snap = db.loads(site_row.get("snapshot_json")) or {}
                snap.update({"readiness": sp["readiness"], "verdict": sp["verdict"], "reasons": sp["reasons"], "components": sp["components"], "as_of": texasday.day()})
                x("update sites set readiness=?, verdict=?, updated=?, snapshot_json=? where id=?", (sp["readiness"], sp["verdict"], now(), json.dumps(snap), site_row["id"]))
                moved = {"from": old_r, "to": sp["readiness"], "verdict": sp["verdict"]}
                x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (site_row["id"], u["id"], now(), "rescored", f"readiness {old_r if old_r is None else round(old_r)} → {round(sp['readiness'])}, {old_v} → {sp['verdict']} after the {diligence.KINDS[kind].lower()}"))
        except HTTPException:
            pass
    # (with not_shown, where a presentation leaves some out, and there without what the paper only names)
    read = present.room([{"findings": fs, "passed": passed}])
    return {"id": did, "kind": kind, "name": name, "size": len(blob), "text_chars": len(text.strip()),
            "method": method, **read[0], "summary": _room_line(read), "moved": moved}


@app.get("/api/documents/{did}")
def document_get(request: Request, did: int):
    u = current(request)
    dr = q1("select * from documents where id=? and workspace_id=?", (did, u["workspace_id"]))
    if not dr or not os.path.exists(dr["path"]):         # (as in project_for)
        raise HTTPException(*((403, guest.FILE) if u["role"] == "external" and not dr
                              else (404, "no such document")))
    _their_tract(u, dr["county"], dr["apn"])
    with open(dr["path"], "rb") as fh:
        return Response(fh.read(), media_type="application/octet-stream", headers=_file(_safe_name(dr["name"])))


# ------------------------------------------------------------ land records --
# The land desk (landrecords.py, instruments.py): the original survey and
# abstract under a tract, the wells on and around it with the RRC's permit
# detail, and the recorded instruments matched to it, read and put in order.
# Party names come only from clerk index rows (public records) and the sample
# set, and are served by these routes to the signed-in workspace alone — never
# the appraisal roll's owner, which stays in the county file (see the top).
_RECORDS_WARM: dict = {}
_RECORDS_ZONES: dict = {}


def _rec_tract(county: str, apn: str) -> dict:
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    return rec


def _in_index(county: str, apn: str) -> bool:
    try:
        return index_row(county, apn) is not None
    except Exception:                                              # noqa: BLE001
        return False


def _rec_header(rec: dict, county: str, apn: str) -> dict:
    sv: dict
    try:
        sv = landrecords.surveys_on(rec["parcel.county"], apn)
    except landrecords.NoAnswer as e:                              # (the rest of the page does not need them)
        sv = {"error": _no_surveys(e).detail}
    s0 = (sv.get("surveys") or [None])[0]
    try:
        dsl = strategy_payload(rec["parcel.county"], apn, rec)
    except Exception:                                              # noqa: BLE001
        dsl = None
    return {"county": rec["parcel.county"], "apn": apn, "acres": rec.get("parcel.acquisition_acres") or rec.get("parcel.gross_acres"),
            "lat": rec.get("location.lat"), "lon": rec.get("location.lon"), "surveys": sv.get("surveys") or [],
            "survey_label": landrecords.survey_label(s0) if s0 else None, "legal_terms": sv.get("legal_terms"),
            "dsl_score": (dsl or {}).get("score") if isinstance(dsl, dict) else None,
            **({"surveys_error": sv["error"]} if sv.get("error") else {})}


@app.get("/api/records/stats")
def records_stats(request: Request):
    """The desk's reach: surveys and wells the RRC maps statewide, parcels in the index, counties with clerk rows loaded."""
    current(request)
    out = {}
    try:
        out["surveys_mapped"] = landrecords._gis(landrecords.L_SURVEYS, {"where": "1=1", "returnCountOnly": "true"}).get("count")
        out["wells_located"] = landrecords._gis(landrecords.L_WELLS, {"where": "1=1", "returnCountOnly": "true"}).get("count")
    except RuntimeError as e:
        out["rrc_error"] = str(e)
    with _index_lock:
        row = index_con().execute("select count(*) from parcels").fetchone()
    out["parcels_mapped"] = row[0] if row else None
    import glob as _g
    out["clerk_counties"] = sorted(os.path.basename(p).split(".")[0] for p in _g.glob(os.path.join(ROOT, "cad_local", "*.instruments.json")))
    out["counties"] = 254
    out["sources"] = {"surveys": "RRC public map service, Surveys layer (GLO original surveys)", "wells": "RRC public map service, well locations",
                      "parcels": "Acre AI index (TxGIO StratMap and enriched county rolls)", "clerk": "county clerk index rows loaded into Acre AI"}
    return out


@app.get("/api/records/counties")
def records_counties(request: Request):
    current(request)
    return {"counties": landrecords.county_names()}


@app.get("/api/records/well")
def records_well(request: Request, api: str):
    """One well by API number: the RRC's permit and completion detail, and the survey it names."""
    current(request)
    a = re.sub(r"[^0-9]", "", api)
    a = a[2:] if len(a) == 10 and a.startswith("42") else a
    if len(a) != 8:
        return {"well": None, "why": "an API number is 42, a three-digit county code and five digits: 42-329-37813"}
    try:
        p = landrecords.permit(a)
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    s = landrecords.well_summary(p)
    return {"api10": landrecords.api10(a), "well": s if (s.get("operator") or s.get("fields")) else None,
            "why": None if s.get("operator") else "the RRC holds no permit or wellbore record for that API number", "source": (p or {}).get("source")}


def _no_surveys(e: RuntimeError) -> HTTPException:
    """The map of the original surveys gave no answer. It is the Railroad Commission's, a name that the developer
    presentation leaves out with the sentence it stands in: said by what the map shows, and why."""
    why = str(e).partition("did not answer: ")[2]
    return HTTPException(502, "the map of the original surveys did not answer" + (why and f": {why}"))


@app.exception_handler(landrecords.NoAnswer)
async def _map_gave_no_answer(_request: Request, e: landrecords.NoAnswer):
    return JSONResponse({"detail": _no_surveys(e).detail}, 502)


@app.get("/api/records/surveys")
def records_surveys(request: Request, county: str, abstract: str | None = None, survey: str | None = None, block: str | None = None,
                    section: str | None = None, parcels: int = 1):
    """Find an abstract: the survey polygons that answer, and the appraisal accounts drawn inside the first."""
    current(request)
    try:
        r = landrecords.survey_search(county, abstract, survey, block, section)
    except RuntimeError as e:
        raise _no_surveys(e)
    if parcels and r.get("surveys"):
        try:
            r["parcels"] = landrecords.parcels_in(county, r["surveys"][0]["rings"], _in_index)
        except Exception as e:                                     # noqa: BLE001
            r["parcels"], r["parcels_error"] = [], f"the parcel layer did not answer: {e}"
    return r


@app.post("/api/records/search")
async def records_search(request: Request):
    """Advanced search across abstracts, parcels, documents and wells. Every field is optional; the
    county anchors the survey search, and documents and wells are searched on the tracts it finds."""
    u = current(request); d = await body(request)
    # (in a thread: it waits on the State's maps, and every other request waited with it)
    return await run_in_threadpool(_records_found, u, d)


def _records_found(u: dict, d: dict) -> dict:
    county = str(d.get("county") or "").strip()
    within = set(d.get("search_in") or ["abstracts", "parcels", "documents", "wells"])
    out: dict = {"abstracts": [], "parcels": [], "documents": [], "wells": [], "notes": []}
    if not county:
        raise HTTPException(400, "name a county")
    has_survey = any(d.get(k) for k in ("abstract", "survey", "block", "section"))
    tracts: list[tuple[str, str]] = []
    if d.get("apn"):
        rec = index_row_loose(county, str(d["apn"]))
        if rec:
            tracts.append((rec["parcel.county"], rec["apn"]))
            if _bare(rec["apn"]) != _bare(d["apn"]):
                out["notes"].append(f"account {d['apn']} is listed under {rec['apn']}")
        else:
            out["notes"].append(f"no account {d['apn']} in the index for {county}")
    if has_survey:
        try:
            r = landrecords.survey_search(county, d.get("abstract"), d.get("survey"), d.get("block"), d.get("section"))
        except RuntimeError as e:
            raise _no_surveys(e)
        out["abstracts"] = [{k: v for k, v in s.items() if k != "rings"} | {"rings": s["rings"]} for s in r.get("surveys") or []]
        if "parcels" in within or "documents" in within or "wells" in within:
            for s in (r.get("surveys") or [])[:3]:
                try:
                    inside = landrecords.parcels_in(county, s["rings"], _in_index)
                except Exception as e:                         # noqa: BLE001 — said as records_surveys says it
                    out["notes"].append(f"the parcel layer did not answer: {e}")
                    break
                for p in inside:
                    amin, amax = d.get("acres_min"), d.get("acres_max")
                    ac = p.get("legal_acres") or p.get("drawn_acres")
                    if amin not in (None, "") and (ac or 0) < float(amin):
                        continue
                    if amax not in (None, "") and (ac or 0) > float(amax):
                        continue
                    p["abstract"] = s.get("abstract"); p["survey_label"] = s.get("label")
                    out["parcels"].append({k: v for k, v in p.items() if k != "rings"} | {"rings": p["rings"]})
                    if p.get("apn") and (county, p["apn"]) not in tracts:
                        tracts.append((county, p["apn"]))
    sample = bool(d.get("sample"))
    docf = {k: str(d.get(k) or "").strip().upper() for k in ("grantor", "grantee", "party", "term", "text", "volume", "page", "inst", "film")}
    types = [t.lower() for t in d.get("doc_types") or []]
    rfrom, rto = str(d.get("recorded_from") or ""), str(d.get("recorded_to") or "")
    unread: set[str] = set()
    if "documents" in within:
        pools: list[tuple[str, str | None, list]] = [(c, a, instruments.for_tract(c, a, sample)["instruments"]) for c, a in tracts[:12]]
        if not tracts and any(docf[k] for k in ("grantor", "grantee", "party", "volume", "page", "inst", "film")):
            # a party or a recording reference with no land named: the county's whole index, not one tract's
            rows = instruments.clerk_rows(county) or (instruments.sample_rows(*instruments.sample_tract()) if sample and county.lower() == instruments.sample_tract()[0].lower() else [])
            pools.append((county, None, [{**r, "class": instruments.kind_of(r.get("type"))[0], "chip": instruments.kind_of(r.get("type"))[1], "ref": instruments.ref_of(r),
                                          "match": None, "no": i + 1} for i, r in enumerate(rows)]))
        for c, a, rows_ in pools:
            for r in rows_:
                names_g = " ".join(r.get("grantors") or []).upper(); names_e = " ".join(r.get("grantees") or []).upper()
                if docf["grantor"] and docf["grantor"] not in names_g: continue
                if docf["grantee"] and docf["grantee"] not in names_e: continue
                if docf["party"] and docf["party"] not in names_g + " " + names_e: continue
                if docf["volume"] and docf["volume"] != str(r.get("volume") or "").upper(): continue
                if docf["page"] and docf["page"] != str(r.get("page") or "").upper(): continue
                if docf["inst"] and docf["inst"] not in str(r.get("inst") or "").upper(): continue
                if docf["film"] and docf["film"] not in str(r.get("film_code") or "").upper(): continue
                if types and not any(tt in (r.get("type") or "").lower() or tt == (r.get("chip") or "").lower().rstrip("s") for tt in types): continue
                f = r.get("filed") or ""
                if rfrom and f and f < rfrom: continue
                if rto and f and f > rto: continue
                if docf["term"]:                           # (the private keys hold sets, and no word of the index)
                    if docf["term"] not in json.dumps({k: v for k, v in r.items() if k[:1] != "_"}).upper(): continue
                if docf["text"]:
                    pg = instruments.pages_of(r)
                    said = instruments.read(r, pg) if pg else {}
                    unread |= {said["unread"]} if said.get("unread") else set()
                    if docf["text"].lower() not in said.get("text", "").lower():
                        continue
                out["documents"].append({**{k: v for k, v in r.items()}, "county": c, "apn": a, "sample": r.get("sample")})
    out["notes"] += [f"some pages were not searched for the words ({why})" for why in sorted(unread)]
    if "wells" in within:
        wf = {k: str(d.get(k) or "").strip().upper() for k in ("api", "operator", "field", "rrc_lease")}
        cfrom, cto = str(d.get("completed_from") or ""), str(d.get("completed_to") or "")
        for c, a in tracts[:6]:
            try:
                pz = landrecords.pay_zones(c, a, 0.0)
            except RuntimeError as e:
                out["notes"].append(str(e)); continue
            for w in pz["wells"]:
                if wf["api"] and wf["api"].replace("-", "")[-8:] not in (w.get("api") or ""): continue
                if wf["operator"] and wf["operator"] not in (w.get("operator") or "").upper(): continue
                if wf["field"] and not any(wf["field"] in (f.get("field") or "").upper() for f in w.get("fields") or []): continue
                if wf["rrc_lease"] and wf["rrc_lease"] not in (w.get("lease") or "").upper(): continue
                comp = w.get("completed") or ""
                if cfrom and (not comp or comp < cfrom): continue
                if cto and (not comp or comp > cto): continue
                out["wells"].append({**w, "county": c, "apn": a})
    out["counts"] = {k: len(out[k]) for k in ("abstracts", "parcels", "documents", "wells")}
    out["sample"] = sample
    db.log(_dbcon, u["workspace_id"], u["id"], f"records search in {county}: " + ", ".join(f"{v} {k}" for k, v in out["counts"].items()))
    return out


@app.get("/api/records/searches")
def records_searches_list(request: Request):
    """The workspace's searches of the desk; a consultant's own."""
    u = current(request)
    own, who = (" and user_id=?", (u["id"],)) if u["role"] == "external" else ("", ())
    rows = q(f"select * from records_searches where workspace_id=?{own} order by created desc",
             (u["workspace_id"], *who))
    filed = [dict(r) | {"params": json.loads(r["params_json"])} for r in rows]
    told = present.desk_searches(filed)
    return {"searches": told, **({"not_shown": {"searches": n}} if (n := len(filed) - len(told)) else {})}


@app.post("/api/records/searches")
async def records_search_save(request: Request):
    u = current(request); d = await body(request)
    if u.get("api"):                                     # (a key that only reads writes nothing; a person's own)
        require(u, "admin", "analyst")
    name = str(d.get("name") or "").strip()[:120] or "Records search"
    sid = x("insert into records_searches (workspace_id, user_id, name, params_json, created) values (?,?,?,?,?)",
            (u["workspace_id"], u["id"], name, json.dumps(d.get("params") or {}), now()))
    return {"id": sid, "name": name}


@app.get("/api/records/tract/{county}/{apn}")
def records_tract(request: Request, county: str, apn: str, sample: int = 0):
    current(request)
    rec = _rec_tract(county, apn)
    h = _rec_header(rec, county, apn)
    try:
        t = instruments.for_tract(rec["parcel.county"], apn, bool(sample))
    except landrecords.NoAnswer:           # (the clerk's rows are matched by the surveys: which are its own is open)
        t = {"instruments": [], "source": None, "sample_available": False, "clerk_loaded": True, "unmatched": True}
    try:
        w = landrecords.wells_around(rec["parcel.county"], apn, 2.0)
        h["wells"] = w.get("counts"); h["wells_notes"] = w.get("notes")
    except RuntimeError as e:
        h["wells"], h["wells_error"] = None, str(e)
    chips: dict = {}
    # the developer presentation leaves a tract's oil and gas instruments out of its list: the header counts what the
    # list shows, and says how many it does not
    rows = present.desk_rows(t["instruments"])
    for r in rows:
        chips[r["chip"]] = chips.get(r["chip"], 0) + 1
    h.update({"documents": None if t.get("unmatched") else len(rows), "chips": chips, "source": t["source"],
              "sample_available": t["sample_available"],
              "clerk_loaded": t["clerk_loaded"], "probate": len(t.get("probate") or []), "court": len(t.get("court") or [])})
    if len(rows) < len(t["instruments"]):
        h["not_shown"] = {"instruments": len(t["instruments"]) - len(rows)}
    ds = dossier.for_apn(rec["parcel.county"], apn)
    if ds:
        h["dossier"] = {"id": ds["id"], "title": ds["title"], "apns": ds["apns"], "appraisal_source": ds.get("appraisal_source")}
    return h


@app.get("/api/records/tract/{county}/{apn}/documents")
def records_documents(request: Request, county: str, apn: str, sample: int = 0):
    current(request)
    rec = _rec_tract(county, apn)
    t = instruments.for_tract(rec["parcel.county"], apn, bool(sample))
    for r in t["instruments"]:
        r["readable"] = bool(instruments.pages_of(r))
    return {"instruments": t["instruments"], "source": t["source"], "sample_available": t["sample_available"], "clerk_loaded": t["clerk_loaded"],
            "probate": t.get("probate") or [], "court": t.get("court") or [], "built": t.get("built"),
            "labels": {"EXACT": "the legal description names this tract's survey unit (abstract or survey, and its section and block)",
                       "ABSTRACT": "the legal description names the abstract or survey only — it may cover another part of it",
                       "NAME ONLY": "no legal description names the tract; a party on it is in the tract's chain"},
            "copy_fee_per_page": instruments.COPY_FEE_PER_PAGE}


@app.get("/api/records/tract/{county}/{apn}/doc/{inst}")
def records_doc(request: Request, county: str, apn: str, inst: str, sample: int = 0):
    """One instrument, read: its page images, the terms pulled from them, what needs a person. An
    instrument is a public record matched to the tract, not a workspace row, so its key is no id."""
    iid = inst
    current(request)
    rec = _rec_tract(county, apn)
    t = instruments.for_tract(rec["parcel.county"], apn, bool(sample))
    r = next((x for x in t["instruments"] if x["id"] == iid), None)
    if r is None:
        raise HTTPException(404, "no such instrument on this tract")
    pg = instruments.pages_of(r)
    if not pg:
        return {"instrument": r, "read": None, "why": "index row only: the copy is not in hand — add it to a copy request to read it"}
    rd = instruments.read(r, pg)
    known = {instruments.ref_of(x) for x in t["instruments"]} | {f"Inst. {x.get('inst')}" for x in t["instruments"] if x.get("inst")}
    missing = [f["value"] for f in rd["fields"] if f["key"] == "refers_to" and f["value"] not in known]
    looks = list(rd["needs_look"]) + [{"page": None, "what": "refers to an earlier instrument not in this set", "text": m, "confidence": None} for m in missing]
    by = {x.get("inst") and f"Inst. {x['inst']}": x["no"] for x in t["instruments"]} | {instruments.ref_of(x): x["no"] for x in t["instruments"]}
    for f in rd["fields"]:
        if f["key"] == "refers_to":
            f["row"] = by.get(f["value"])
    page_id = f"{rec['parcel.county']}-{iid}" if r["source"] == "clerk" else iid
    # the reading's boxes are in the rendered page's own pixels, so the reader places them on the page's own size: a
    # legal-size scan renders 1280 x 2100 at 150 dpi, not the letter page's 1275 x 1650
    from PIL import Image as _Image
    with _Image.open(pg[0]) as _im:
        size = list(_im.size)
    rd = {k: v for k, v in rd.items() if k != "read_at"}      # (one reading serves every customer: not its time)
    return {"instrument": r, "read": {**rd, "needs_look": looks}, "page_urls": [f"/api/records/page/{r['source']}/{page_id}/{i + 1}.png" for i in range(len(pg))],
            "page_size": size}


# A county's delivered archive (docarchive.py): every supplied file and page, the page readings and
# the instruments assembled from them, searchable whether or not a document matches any tract.
def _arch_county(county: str) -> str:
    c = re.sub(r"[^A-Za-z ]", "", county).strip().title()
    if not c or not os.path.exists(os.path.join(ROOT, "data", "records", c.lower(), "manifest", "files.jsonl")):
        raise HTTPException(404, "no delivered archive is loaded for that county")
    return c


@app.get("/api/archive/{county}/coverage")
def archive_coverage(request: Request, county: str):
    current(request)
    c = _arch_county(county)
    docarchive.build(c)
    return docarchive.coverage(c)


@app.get("/api/archive/{county}/search")
def archive_search(request: Request, county: str, q: str = "", series: str | None = None, kind: str | None = None, status: str | None = None,
                   date_from: str | None = None, date_to: str | None = None, field: str | None = None, limit: int = 50, offset: int = 0):
    current(request)
    c = _arch_county(county)
    docarchive.build(c)
    look = 16 * _OTHER_PAGES if present.ON and not present.OILFIELD else _OTHER_PAGES
    def ask(n: int, at: int, pages: int = look) -> dict:
        return docarchive.search(c, q, series, kind, status, date_from, date_to, field, n, at, pages)
    out = _asked_on(ask, "docs", max(1, min(limit, 200)), max(0, offset))
    pages, on = out.get("other_pages") or [], []
    while True:                                           # further, where the first hold too few that are listed
        on += _pages_told(c, [p["page_id"] for p in pages[len(on):]])
        if sum(on) >= _OTHER_PAGES or len(pages) < look:
            break
        look *= 8
        pages = ask(1, 0, look)["other_pages"]
    n = _as_many(on, _OTHER_PAGES).stop
    told = [p for p, yes in zip(pages[:n], on) if yes]
    if len(told) < n:
        out["not_shown"] = {"other_pages": n - len(told)}
    out["other_pages"] = told
    return out


_OTHER_PAGES = 25                                        # the pages a search lists apart (docarchive.search)


def _as_many(on: list[bool], limit: int, offset: int = 0) -> slice:
    """The part of a list that holds `limit` of the rows that are listed, from the `offset`-th on, and those left out
    between them."""
    at = [i for i, yes in enumerate(on) if yes]
    return slice(0 if not offset else at[offset - 1] + 1 if offset <= len(at) else len(on),
                 at[offset + limit - 1] + 1 if offset + limit <= len(at) else len(on))


def _asked_on(ask, name: str, limit: int, offset: int) -> dict:
    """A list of a delivered archive, `limit` of its rows from the `offset`-th on. A presentation that leaves
    instruments out is answered with as many of those that it lists: cut before they were left out, the fifty best
    answers to "royalty" held five, with four thousand more behind them. The rows left out in between stay in the
    answer, for the presentation to take out and to count (present.desk)."""
    if not present.ON or present.OILFIELD:
        return ask(limit, offset)
    n = max(1000, limit + offset)
    while True:
        out = ask(n, 0)
        on = [bool(present.desk_rows([r])) for r in out[name]]
        if sum(on) >= limit + offset or len(on) < n:
            return {**out, name: out[name][_as_many(on, limit, offset)]}
        n *= 8


def _pages_told(c: str, pages: list[str]) -> list[bool]:
    """Whether a presentation opens each of these pages of a delivered archive (present.page_told), by the instruments
    that stand on it; a page of the clerk's index, by the entries it lists."""
    if not present.ON or present.OILFIELD:
        return [True] * len(pages)
    con = docarchive.connect(c)
    try:
        out = []
        for p in pages:
            pg = docarchive.page(c, p, con) or {}
            if str(pg.get("path") or "").startswith("Index Books/"):
                on = [dict(e) for e in dossier.index_page_entries(c, p)]
            else:
                on = [dict(r) for r in con.execute("select title, index_types from docs where source_id=? "
                                                   "and instr(pages, ?) > 0", (p.partition("#p")[0], json.dumps(p)))]
            out.append(present.page_told(on, pg.get("text")))
        return out
    finally:
        con.close()


def _paper_told(r: dict | None) -> bool:
    """Whether a presentation lists a recorded instrument of the desk, read as the tract's own list reads it."""
    if r is None:
        return True                                    # (no such instrument: the caller says so)
    kind, chip = instruments.kind_of(r.get("type"))
    return bool(present.desk_rows([{**r, "class": kind, "chip": chip}]))


_PAGE_NOT_PART = f"this page is {present.NOT_PART}"


@app.get("/api/archive/{county}/doc/{doc}.csv")
def archive_doc_csv(request: Request, county: str, doc: str):
    current(request)
    c = _arch_county(county)
    docarchive.build(c)
    body = docarchive.export_doc_csv(c, doc)
    if not body:
        raise HTTPException(404, "no such document")
    body = present.desk_csv(body, docarchive.doc(c, doc) or {})
    if body is None:
        raise HTTPException(409, f"this instrument is {present.NOT_PART}")
    return Response(body, media_type="text/csv", headers={"content-disposition": f'attachment; filename="{re.sub(r"[^A-Za-z0-9_-]", "_", doc)}.csv"'})


@app.get("/api/archive/{county}/doc/{doc}")
def archive_doc(request: Request, county: str, doc: str):
    current(request)
    c = _arch_county(county)
    docarchive.build(c)
    d = docarchive.doc(c, doc)
    if d is None:
        raise HTTPException(404, "no such document")
    d["research"] = dossier.for_doc(c, doc)
    near = dossier.page_parties(c, dossier.pages_around(d.get("pages") or []))
    for other in {x.get("to_doc") for x in d.get("cites") or []} | {x.get("from_doc") for x in d.get("cited_by") or []}:
        if other:                                                       # a release names the parties of the lease it releases
            od = docarchive.doc(c, other) or {}
            near += [n for e in od.get("index") or [] for n in (e.get("grantors") or []) + (e.get("grantees") or [])]
    d["page_parties"] = sorted(set(near))
    d["privacy_boxes"] = dossier.privacy_boxes(c, d.get("pages") or [])
    return d


@app.get("/api/archive/{county}/tract/{apn}")
def archive_tract(request: Request, county: str, apn: str):
    current(request)
    c = _arch_county(county)
    docarchive.build(c)
    return docarchive.tract_docs(c, apn)


@app.get("/api/archive/{county}/tract/{apn}/history")
def archive_tract_history(request: Request, county: str, apn: str):
    current(request)
    c = _arch_county(county)
    docarchive.build(c)
    return docarchive.tract_history(c, apn)


@app.post("/api/archive/{county}/by_index")
async def archive_by_index(request: Request, county: str):
    current(request)
    c = _arch_county(county)
    body = await request.json()
    ids = [str(i) for i in (body.get("ids") or [])][:20000]
    docarchive.build(c)
    return docarchive.by_index(c, ids)


_DOSSIER_CACHE: dict = {}


def _dossier(county: str, name: str) -> dict:
    """A property's research register, rebuilt when the archive, the reconciliation or the dossier's own files change.
    A package is named by a slug (sec70-blk-b): shared county research, like the archive's documents, not a workspace row."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
        raise HTTPException(404, "no such research package")
    d = dossier.dossier_dir(county, name)
    if not os.path.exists(os.path.join(d, "scope.json")):
        raise HTTPException(404, "no such research package")
    docarchive.build(county)
    files = [os.path.join(d, f) for f in sorted(os.listdir(d))] + [docarchive.db_path(county),
             os.path.join(ROOT, "cad_local", "reconcile", f"{county}.index_links_all.jsonl.gz")]
    stamp = tuple(os.path.getmtime(f) if os.path.exists(f) else None for f in files)
    hit = _DOSSIER_CACHE.get((county, name))
    if hit and hit[0] == stamp:
        return hit[1]
    reg = dossier.register(county, name)
    _DOSSIER_CACHE[(county, name)] = (stamp, reg)
    return reg


@app.get("/api/records/dossier/{county}/{name}")
def records_dossier(request: Request, county: str, name: str):
    current(request)
    return _dossier(_arch_county(county), name)


@app.get("/api/records/dossier/{county}/{name}/register.csv")
def records_dossier_csv(request: Request, county: str, name: str):
    current(request)
    _refused("package")
    reg = _dossier(_arch_county(county), name)
    return PlainTextResponse(dossier.register_csv(reg), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}-register.csv"'})


@app.get("/api/records/dossier/{county}/{name}/package.zip")
def records_dossier_package(request: Request, county: str, name: str):
    current(request)
    _refused("package")
    c = _arch_county(county)
    reg = _dossier(c, name)
    data = dossier.package(c, reg, portal_base=str(request.base_url).rstrip("/") + "/")
    return Response(data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}-research-package.zip"'})


@app.get("/api/archive/{county}/review")
def archive_review(request: Request, county: str, kind: str | None = None, limit: int = 100, offset: int = 0):
    current(request)
    c = _arch_county(county)
    docarchive.build(c)
    return _asked_on(lambda n, at: docarchive.review_queue(c, kind, n, at), "items", max(1, min(limit, 500)),
                     max(0, offset))


@app.get("/api/archive/{county}/volumes")
def archive_volumes(request: Request, county: str):
    current(request)
    c = _arch_county(county)
    docarchive.build(c)
    return {"volumes": docarchive.volumes(c), "coverage": docarchive.coverage(c)}


@app.get("/api/archive/{county}/report.json")
def archive_report(request: Request, county: str):
    """The machine-readable coverage report: the delivery, the pages read by state, the index both ways, the links."""
    current(request)
    c = _arch_county(county)
    docarchive.build(c)
    base = os.path.join(ROOT, "data", "records", c.lower())
    def j(*p):
        f = os.path.join(base, *p)
        return json.load(open(f)) if os.path.exists(f) else None
    return {"county": c, "manifest": j("manifest", "summary.json"), "pages": j("pages", "_status.json"), "coverage": docarchive.coverage(c),
            "volumes": docarchive.volumes(c), "index_reconciliation": j("reconcile", "summary.json"), "links": j("links", "summary.json"),
            "definitions": {"pages_by_status": "each page read is in exactly one state: transcribed, partial, handwriting_unreadable, image_mostly, blank, duplicate, failed",
                            "pages_awaiting": "pages counted in the manifest and not yet read",
                            "paged_files_unknown_count": "files whose page count is not known yet; while any remain no complete-coverage claim is made"}}


ARCHIVE_VERDICTS = ("correct", "wrong", "unsure")


@app.get("/api/archive/{county}/doc/{doc}/reviews")
def archive_doc_reviews(request: Request, county: str, doc: str):
    """People's checks of this instrument's extracted values, oldest first (the last for a value is its standing verdict)."""
    u = current(request)
    c = _arch_county(county)
    if u["role"] == "external":            # the workspace's own work, on no project, with its people's addresses
        return {"reviews": []}
    rows = [dict(r) for r in q("select id, target, value_as_read, verdict, corrected, note, by_email, at "
                               "from archive_reviews where workspace_id=? and county=? and doc_id=? order by id",
                               (u["workspace_id"], c, doc))]
    return {"reviews": rows if present.OILFIELD else present.marked(rows, "corrected", "note")}


@app.post("/api/archive/{county}/doc/{doc}/reviews")
async def archive_doc_review_add(request: Request, county: str, doc: str):
    u = current(request); require(u, "admin", "analyst")
    c = _arch_county(county); d = await body(request)
    target = str(d.get("target") or "")[:60]; verdict = str(d.get("verdict") or "")
    if not re.fullmatch(r"(field|clause):\d+|boundary|land:[A-Za-z0-9_.-]+|page:[A-Za-z0-9_#.-]+", target) or verdict not in ARCHIVE_VERDICTS:
        raise HTTPException(400, "target is field:<n>, clause:<n>, boundary, land:<apn> or page:<id>; verdict is correct, wrong or unsure")
    if present.ON and str(d.get("value_as_read") or "") == present.NOT_SHOWN:
        raise HTTPException(400, "a value that is not shown cannot be checked here")
    x("insert into archive_reviews (workspace_id, county, doc_id, target, value_as_read, verdict, corrected, note, by_user, by_email, at) values (?,?,?,?,?,?,?,?,?,?,?)",
      (u["workspace_id"], c, doc, target, str(d.get("value_as_read") or "")[:2000], verdict, (str(d["corrected"])[:2000] if d.get("corrected") else None),
       (str(d["note"])[:2000] if d.get("note") else None), u["id"], u.get("email"), now()))
    return {"ok": True}


@app.get("/api/archive/{county}/reviews.jsonl")
def archive_reviews_export(request: Request, county: str):
    """Every review in the workspace, for the accuracy report (lgs_verify.py --reviews)."""
    u = current(request); require(u, "admin", "analyst"); _refused("reviews")
    c = _arch_county(county)
    rows = q("select doc_id, target, value_as_read, verdict, corrected, note, by_email, at from archive_reviews where workspace_id=? and county=? order by id",
             (u["workspace_id"], c))
    return Response("".join(json.dumps({**dict(r), "review_kind": "human"}) + "\n" for r in rows), media_type="application/x-ndjson")


@app.get("/api/archive/{county}/page/{page}.png")
def archive_page_png(request: Request, county: str, page: str):
    current(request)
    c = _arch_county(county)
    if present.ON and not present.OILFIELD:
        docarchive.build(c)
        if not _pages_told(c, [page])[0]:
            raise HTTPException(409, _PAGE_NOT_PART)
    import lgs_pageimg
    try:
        p = lgs_pageimg.page_png(c, page)
    except KeyError:
        raise HTTPException(404, "no such page in the delivery")
    except Exception as e:                                                     # noqa: BLE001 - the drive is out of reach, or the page will not render
        raise HTTPException(503, f"the page image could not be fetched from the delivery: {type(e).__name__}")
    with open(p, "rb") as fh:
        return Response(fh.read(), media_type="image/png", headers={"cache-control": "private, max-age=86400"})


@app.get("/api/archive/{county}/page/{page}")
def archive_page(request: Request, county: str, page: str):
    current(request)
    c = _arch_county(county)
    docarchive.build(c)
    pg = docarchive.page(c, page)
    if pg is None:
        raise HTTPException(404, "no such page")
    if not _pages_told(c, [page])[0]:
        return {"why": present.NOT_PART}
    if str(pg.get("path") or "").startswith("Index Books/"):
        pg["index_entries"] = dossier.index_page_entries(c, page)
    return pg


@app.get("/api/records/page/{source}/{inst}/{n}.png")
def records_page(request: Request, source: str, inst: str, n: int):
    current(request)
    iid = inst
    if source == "clerk":
        # C<file number>: the instrument's pages from the county's held volume, found through its own record
        m = re.match(r"^([A-Za-z ]+?)-C([0-9A-Za-z.\-]+)$", iid)
        if not m:
            raise HTTPException(404, "a clerk page is addressed as <County>-C<file number>")
        county, fno = m.group(1), m.group(2)
        r = next((x for x in instruments.clerk_rows(county) if x["id"] == f"C{fno}"), None)
        if not _paper_told(r):
            raise HTTPException(409, _PAGE_NOT_PART)
        pg = instruments.pages_of(r) if r else []
        if not pg or n < 1 or n > len(pg):
            raise HTTPException(404, "no page image held")
        with open(pg[n - 1], "rb") as fh:
            return Response(fh.read(), media_type="image/png", headers={"cache-control": "private, max-age=3600"})
    if source != "sample":
        raise HTTPException(404, "no page image held")
    iid = re.sub(r"[^A-Z0-9]", "", iid.upper())
    if not _paper_told(next((r for r in instruments.sample_rows(*instruments.sample_tract()) if r["id"] == iid), None)):
        raise HTTPException(409, _PAGE_NOT_PART)
    pg = instruments.render_sample(iid)
    if not pg or n < 1 or n > len(pg):
        raise HTTPException(404, "no such page")
    with open(pg[n - 1], "rb") as fh:
        return Response(fh.read(), media_type="image/png", headers={"cache-control": "private, max-age=3600"})


@app.get("/api/records/tract/{county}/{apn}/analysis")
def records_analysis(request: Request, county: str, apn: str, sample: int = 0):
    current(request)
    rec = _rec_tract(county, apn)
    try:
        w = landrecords.wells_around(rec["parcel.county"], apn, 0.0)
    except RuntimeError:
        w = None
    return instruments.analysis(rec["parcel.county"], apn, bool(sample), w)


def _warm(county: str, apn: str, radius: float) -> None:
    k = (county, apn)
    try:
        landrecords.warm(county, apn, radius, verbose=False)
    finally:
        _RECORDS_WARM.pop(k, None)


@app.get("/api/records/tract/{county}/{apn}/wells")
def records_wells(request: Request, county: str, apn: str, radius: float = 2.0):
    current(request)
    rec = _rec_tract(county, apn)
    key = (rec["parcel.county"], apn, max(0.0, min(radius, 5.0)))
    hit = _RECORDS_ZONES.get(key)
    if hit and time.time() - hit[0] < 600 and key[:2] not in _RECORDS_WARM:   # six hundred permits read from disk: a second, kept ten minutes
        pz = dict(hit[1])
    else:
        try:
            pz = landrecords.pay_zones(*key)
        except RuntimeError as e:
            raise HTTPException(502, str(e))
        _RECORDS_ZONES[key] = (time.time(), dict(pz))
    pz["fetching"] = (rec["parcel.county"], apn) in _RECORDS_WARM
    t = landrecords.tract(rec["parcel.county"], apn) or {}
    pz["tract_rings"] = t.get("rings")
    return pz


@app.post("/api/records/tract/{county}/{apn}/wells/fetch")
def records_wells_fetch(request: Request, county: str, apn: str, radius: float = 2.0):
    """Ask the RRC for every well's permit detail, one at a time, in the background."""
    u = current(request); require(u, "admin", "analyst")
    rec = _rec_tract(county, apn)
    k = (rec["parcel.county"], apn)
    if k not in _RECORDS_WARM:
        th = threading.Thread(target=_warm, args=(k[0], apn, max(0.0, min(radius, 5.0))), daemon=True)
        _RECORDS_WARM[k] = th; th.start()
    return {"fetching": True}


@app.get("/api/records/tract/{county}/{apn}/water")
def records_water(request: Request, county: str, apn: str, radius: float = 2.0):
    """The water desk: the supply wells drillers reported around the tract, what they found, and the
    water available to it — provider, aquifer, regional plan, conditions now — from the site's own lines."""
    current(request)
    rec = _rec_tract(county, apn)
    key = ("water", rec["parcel.county"], apn, max(0.25, min(radius, 5.0)))
    hit = _RECORDS_ZONES.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    try:
        w = waterdesk.water_wells(rec["parcel.county"], apn, key[3])
    except RuntimeError as e:
        w = {"wells": [], "summary": None, "why": str(e)}
    try:                                   # the answer is kept for whoever asks next, so no workspace has a part in it
        lines = site_payload(county, apn, target_from({}, {"use": "residential"})).get("lines") or {}
    except HTTPException:
        lines = {}
    t = landrecords.tract(rec["parcel.county"], apn) or {}
    out = {**w, "availability": waterdesk.availability(lines, rec), "tract_rings": t.get("rings")}
    _RECORDS_ZONES[key] = (time.time(), out)
    return out


@app.get("/api/records/tract/{county}/{apn}/notes")
def records_notes(request: Request, county: str, apn: str):
    u = current(request); co = _rec_tract(county, apn)["parcel.county"]
    if not _on_tract(u, co, apn):
        return {"notes": {}, "kept_back": {"file": guest.FILE}}
    notes = _rec_notes(u, co, apn)
    # a person's note the presentation does not show whole
    gone = [k for k, v in notes.items() if present.withheld(v)]
    return {"notes": {k: present.typed(v) if k in gone else v for k, v in notes.items()},
            **({"left_out": gone} if gone else {})}


@app.post("/api/records/tract/{county}/{apn}/notes")
async def records_note_set(request: Request, county: str, apn: str):
    """An instrument has one note, so a save replaces what a colleague wrote: not a viewer's to do, and a
    consultant's on the tracts of their projects alone."""
    u = current(request); require(u, "admin", "analyst", "external"); d = await body(request)
    rec = _rec_tract(county, apn); _their_tract(u, rec["parcel.county"], apn)
    iid = str(d.get("id") or "")[:40]
    sent = str(d.get("note") or "")[:2000]
    note = present.put_back({"note": sent}, {"note": _rec_notes(u, rec["parcel.county"], apn).get(iid)}, "note")["note"]
    x("insert into records_notes (workspace_id, county, apn, inst_id, note, by_user, at) values (?,?,?,?,?,?,?) "
      "on conflict (workspace_id, county, apn, inst_id) do update set note=excluded.note, by_user=excluded.by_user, at=excluded.at",
      (u["workspace_id"], rec["parcel.county"], apn, iid, note, u["id"], now()))
    return {"ok": True, **({"kept": True} if note != sent else {})}      # (the note on file, sent back as it was shown)


def _rec_notes(u: dict, county: str, apn: str) -> dict:
    """The workspace's notes on a tract's instruments, by instrument."""
    return {r["inst_id"]: r["note"] for r in q("select inst_id, note from records_notes where workspace_id=? and "
                                               "lower(county)=lower(?) and apn=?", (u["workspace_id"], county, apn))}


@app.get("/api/records/tract/{county}/{apn}/runsheet")
def records_runsheet_rows(request: Request, county: str, apn: str, sample: int = 0):
    """The runsheet's page: the rows its files hold, and what is said at their head."""
    current(request)
    an = present.runsheet(instruments.analysis(_rec_tract(county, apn)["parcel.county"], apn, bool(sample)))
    an["counts"] = {k: an["counts"][k] for k in ("documents", "first_year", "last_year")}
    return {k: an[k] for k in ("instruments", "counts", "source", "note", "not_shown", "not_whole") if k in an}


@app.get("/api/records/tract/{county}/{apn}/runsheet.{fmt}")
def records_runsheet(request: Request, county: str, apn: str, fmt: str, sample: int = 0):
    u = current(request)
    rec = _rec_tract(county, apn)
    co = rec["parcel.county"]
    an = present.runsheet(instruments.analysis(co, apn, bool(sample)))
    notes = {k: present.told(v) for k, v in _rec_notes(u, co, apn).items()} if _on_tract(u, co, apn) else {}
    name = f"runsheet-{co}-{apn}".replace(" ", "_") + ("-SAMPLE" if an.get("source") == "sample" else "")
    kinds = {"csv": (instruments.runsheet_csv, "text/csv"), "pdf": (instruments.runsheet_pdf, "application/pdf"),
             "xlsx": (instruments.runsheet_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    if fmt not in kinds:
        raise HTTPException(400, "csv, xlsx or pdf")
    write, mime = kinds[fmt]
    try:
        data = write(co, apn, an, notes)
    except ImportError:                                    # PyMuPDF, which the container of deploy/ does not hold
        raise HTTPException(501, "this host has no PDF writer (PyMuPDF): the CSV and the Excel file hold the same rows")
    db.log(_dbcon, u["workspace_id"], u["id"], f"exported the runsheet for {co} {apn} as {fmt}")
    return Response(data, media_type=mime, headers=_file(f"{name}.{fmt}"))


@app.post("/api/records/tract/{county}/{apn}/copy-request")
async def records_copy_request(request: Request, county: str, apn: str):
    """The copies to ask the clerk for, priced at the statutory page rate. A draft: nothing is ordered, paid or sent."""
    u = current(request); d = await body(request)
    rec = _rec_tract(county, apn)
    t = instruments.for_tract(rec["parcel.county"], apn, bool(d.get("sample")))
    cr = instruments.copy_request(t["instruments"], [str(i) for i in d.get("ids") or []])
    if d.get("save") and u.get("api"):
        require(u, "admin", "analyst")
    if d.get("save") and cr["instruments"] and _on_tract(u, rec["parcel.county"], apn):
        cr["id"] = x("insert into copy_requests (workspace_id, county, apn, items_json, pages, fee_estimate, status, created_by, created) values (?,?,?,?,?,?,?,?,?)",
                     (u["workspace_id"], rec["parcel.county"], apn, json.dumps(cr["instruments"]), cr["pages"], cr["fee_estimate"], "draft", u["id"], now()))
    return cr


@app.get("/api/site/{county}/{apn}/encumbrances.json")
def site_encumbrances(request: Request, county: str, apn: str, fetch: int = 1):
    """Title and Easement Intelligence: the encumbrance layer on the parcel's
    outline — the transmission and pipeline easements, the floodway and the
    floodplain, the wetlands, a drainage corridor along each mapped stream
    (USGS NHD, fetched once), the building line off the road — and the data
    room's title commitment matched against them. GeoJSON for the map, a
    table, the facts."""
    u = current(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    co = rec["parcel.county"]
    g = geometry.cached(co, apn); o = outline.cached(co, apn)
    if not g or not g.get("complete") or not o:
        return {"encumbrances": None, "why": "the parcel is not measured yet — the geometry card measures it once the outline is held"}
    on = _on_tract(u, co, apn)
    docs = _doc_rows(u["workspace_id"], co, apn) if on else []
    e = encumbrances.build(co, apn, g, docs, o.get("rings"), fetch=bool(fetch))
    if not e:
        return {"encumbrances": None, "why": "no layer could be built"}
    return {"encumbrances": _encumbered(e), "features": encumbrances.features(e), "facts": encumbrances.facts(e),
            "kinds": {k: {"label": v["label"], "colour": v["colour"]} for k, v in encumbrances.KINDS.items()},
            **({} if on else {"kept_back": {"file": guest.FILE}})}


@app.get("/api/site/{county}/{apn}/aerial.json")
def site_aerial_meta(request: Request, county: str, apn: str, fetch: int = 1):
    """The aerial's date, size and alt text — fetched from NAIP on the first
    look (about ten seconds), cached after; {"aerial": null, "why": ...} when
    NAIP has no scene there or the services are out of reach."""
    current(request)
    rec, m = _aerial_of(county, apn, bool(fetch))
    if not m:
        return {"aerial": None, "why": "no NAIP scene at the centroid, or the Planetary Computer is out of reach from this server"}
    ac = rec.get("parcel.gross_acres")
    return {"aerial": {k: m.get(k) for k in ("scene", "date", "gsd_m", "side_m", "radius_m", "source", "outline")},
            "alt": aerial.alt_text(m, rec["parcel.county"], apn, ac), "url": f"/api/site/{rec['parcel.county']}/{apn}/aerial.png"}


@app.get("/api/site/{county}/{apn}/aerial.png")
def site_aerial_png(request: Request, county: str, apn: str):
    current(request)
    _, m = _aerial_of(county, apn, True)
    if not m:
        raise HTTPException(404, "no aerial for this parcel")
    with open(m["png"], "rb") as fh:
        return Response(fh.read(), media_type="image/png", headers={"Cache-Control": "private, max-age=86400", "X-Aerial-Date": m.get("date") or ""})


def _changes_of(county: str, apn: str, fetch: bool, years: tuple[str, str] | None = None):
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    lon, lat, ac = rec.get("location.lon"), rec.get("location.lat"), rec.get("parcel.gross_acres")
    if lon is None or lat is None:
        return rec, None
    o = outline.cached(rec["parcel.county"], apn)
    m = changes.build(rec["parcel.county"], apn, float(lon), float(lat), ac, outline=o, years=years, fetch=fetch)
    return rec, m


@app.get("/api/site/{county}/{apn}/changes.json")
def site_changes(request: Request, county: str, apn: str, from_year: str | None = None, to_year: str | None = None, fetch: int = 1):
    """Historical Change Detection: two NAIP years on the parcel's window
    compared for what was cleared, built, paved, dug or planted, on the
    tract and around it — the image, the patches, the facts and the
    controls (the shift applied, the fits, the threshold, the sensitivity,
    the season). The first look reads two windows (ten to twenty seconds);
    cached after; a different pair of years is read for whoever asks for it,
    and kept beside the pair that the page and the memo show."""
    current(request)
    years = None
    if from_year or to_year:
        ok = bool(from_year and to_year and from_year.isdigit() and to_year.isdigit() and len(from_year) == 4 and len(to_year) == 4 and from_year < to_year)
        if not ok:
            raise HTTPException(400, "from_year and to_year are four-digit years, the first before the second")
        years = (str(from_year), str(to_year))
    rec, m = _changes_of(county, apn, bool(fetch), years)
    if not m:
        return {"changes": None, "why": "fewer than two NAIP years at the centroid, or the Planetary Computer is out of reach from this server"}
    return {"changes": changes.summary(m), "facts": changes.facts(m), "alt": changes.alt_text(m, rec["parcel.county"], apn),
            "url": f"/api/site/{rec['parcel.county']}/{apn}/changes.png?v={m.get('from')}-{m.get('to')}",
            "kinds": {k: {"label": v["label"], "colour": v["hex"], "means": v["means"]} for k, v in changes.KINDS.items()}}


@app.get("/api/site/{county}/{apn}/changes.png")
def site_changes_png(request: Request, county: str, apn: str, v: str = ""):
    current(request)
    pair = re.fullmatch(r"(\d{4})-(\d{4})", v)             # the pair that the page shows: its own picture, or none
    _, m = _changes_of(county, apn, False, (pair[1], pair[2]) if pair else None)
    if not m:
        raise HTTPException(404, "no comparison for this parcel")
    with open(m["png"], "rb") as fh:
        return Response(fh.read(), media_type="image/png", headers={"Cache-Control": "private, max-age=86400", "X-Change-Years": f"{m.get('from')}-{m.get('to')}"})


@app.get("/api/site/{county}/{apn}/values.json")
def site_values(request: Request, county: str, apn: str, use: str | None = None):
    """The value ledger: assessed, asking, transaction and modeled figures
    side by side with their sources, and the price card they feed."""
    u = current(request)
    out = site_for(u, county, apn, target_from(u["workspace"], target_params(request, use)))
    file = (out.get("kept_back") or {}).get("file")
    return {"values": out.get("values"), "facts": out.get("value_facts"), "price": out.get("price"),
            **({"kept_back": {"file": file}} if file else {})}


@app.get("/api/site/{county}/{apn}/market")
def market_list(request: Request, county: str, apn: str):
    """The workspace's own market facts on the parcel, what the operator's feed file holds, and the two merged."""
    u = current(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    co = rec["parcel.county"]; _their_tract(u, co, apn)
    rows = [dict(r) for r in q("select * from market_facts where workspace_id=? and lower(county)=lower(?) and apn=? order by created desc", (u["workspace_id"], co, apn))]
    feed = _market(co)[0].get(apn) or {}
    merged = _market_for(u["workspace_id"], co, apn, feed)
    if present.ON:
        present.marked(rows, "source", "licence")
        feed, merged = present.sourced(feed), present.sourced(merged)
    return {"facts": rows, "feed": feed, "kinds": MARKET_KINDS, "merged": merged}


@app.post("/api/site/{county}/{apn}/market")
async def market_add(request: Request, county: str, apn: str):
    """A market fact by hand: an asking price, a closed sale of the parcel or
    a comparable closed sale — a price, its date, the acres, the miles away,
    and the source it comes from with its licence. Nothing is guessed: a
    fact without a source, or a sale without its date, is refused."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, "no such parcel")
    co = rec["parcel.county"]
    kind = str(d.get("kind") or "")
    if kind not in MARKET_KINDS:
        raise HTTPException(400, f"kind must be one of {', '.join(MARKET_KINDS)}")
    price, ppa, acres, dist = _fnum(d.get("price")), _fnum(d.get("price_per_acre")), _fnum(d.get("acres")), _fnum(d.get("distance_mi"))
    date = str(d.get("date") or "").strip()[:10]
    source = str(d.get("source") or "").strip()[:200]
    licence = str(d.get("licence") or "").strip()[:200] or None
    if not source:
        raise HTTPException(400, "the source is required — where the figure comes from")
    if kind in ("sale", "comp") and not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", date):
        raise HTTPException(400, "a closed sale needs its date (YYYY-MM-DD)")
    if kind == "comp":
        if ppa is None and price and acres:
            ppa = price / acres
        if not ppa or ppa <= 0:
            raise HTTPException(400, "a comparable needs its price per acre, or its price and its acres")
        if price is None and acres:
            price = ppa * acres
        if price is None:
            price = ppa
    else:
        if price is None or price <= 0:
            raise HTTPException(400, "the price must be a positive number")
        ppa = round(price / acres, 2) if acres else None
    site_row = q1("select id from sites where workspace_id=? and lower(county)=lower(?) and apn=? order by updated desc", (u["workspace_id"], co, apn))
    fid = x("insert into market_facts (workspace_id, site_id, county, apn, kind, price, per_acre, date, acres, distance_mi, source, licence, created_by, created) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], site_row["id"] if site_row else None, co, apn, kind, float(price), round(float(ppa), 2) if ppa else None, date or None, acres, dist, source, licence, u["id"], now()))
    db.log(_dbcon, u["workspace_id"], u["id"], f"added a market fact on {co} {apn}: {MARKET_KINDS[kind].lower()} ${float(price):,.0f} ({source})")
    if site_row:
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (site_row["id"], u["id"], now(), "market", f"{MARKET_KINDS[kind]} recorded: ${float(price):,.0f} — {source}" + (f" ({licence})" if licence else "")))
    market, bands = _market(co)
    pc = price_card({"acres": rec.get("parcel.gross_acres"), "land_value": rec.get("parcel.land_value"), **(bands.get(apn) or {})}, _market_for(u["workspace_id"], co, apn, market.get(apn) or {}), dev_score=isc.score(rec).get("score"))
    return {"id": fid, "kind": kind, "price": float(price), "per_acre": ppa, "tier": pc.get("tier"), "price_card": pc}


@app.delete("/api/market/{fid}")
def market_delete(request: Request, fid: int):
    u = current(request); require(u, "admin", "analyst")
    r = q1("select * from market_facts where id=? and workspace_id=?", (fid, u["workspace_id"]))
    if r is None:
        raise HTTPException(404, "no such market fact in this workspace")
    x("delete from market_facts where id=?", (fid,))
    db.log(_dbcon, u["workspace_id"], u["id"], f"removed a market fact on {r['county']} {r['apn']}: {MARKET_KINDS.get(r['kind'], r['kind'])} ${r['price']:,.0f}")
    return {"ok": True}


@app.post("/api/market/import")
async def market_import_csv(request: Request):
    """A licensed feed or a hand-kept sheet as CSV — asking prices, closed
    sales or comparable sales for a county — read by the same parser the
    command-line importer uses and stored as this workspace's market facts,
    each row under the source and licence given. Rows without an apn or a
    number are rejected and named, never guessed."""
    import base64, csv
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    county = str(d.get("county") or "").strip()[:80]; kind = str(d.get("kind") or "asking")
    source = str(d.get("source") or "").strip()[:200]; licence = str(d.get("licence") or "").strip()[:200]
    if not county or kind not in mkimp.KINDS or not source or not licence:
        raise HTTPException(400, "county, kind (asking, sales or comps), source and licence are required")
    try:
        blob = base64.b64decode(str(d.get("content_b64") or ""), validate=True)
    except Exception:
        raise HTTPException(400, "content_b64 is not base64")
    if not blob or len(blob) > 5 * 1024 * 1024:
        raise HTTPException(400, "a CSV up to 5 MB")
    new, rejected = mkimp.parse_rows(csv.DictReader(io.StringIO(blob.decode("utf-8-sig", "replace"))), kind, source, licence)
    n = 0
    for apn, f in new.items():
        site_row = q1("select id from sites where workspace_id=? and lower(county)=lower(?) and apn=? order by updated desc", (u["workspace_id"], county, apn))
        sid = site_row["id"] if site_row else None
        if kind == "asking":
            ac = f.get("acres"); x("insert into market_facts (workspace_id, site_id, county, apn, kind, price, per_acre, date, acres, source, licence, created_by, created) values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                   (u["workspace_id"], sid, county, apn, "asking", f["asking"], round(f["asking"] / ac, 2) if ac else None, f.get("asking_date"), ac, source, licence, u["id"], now())); n += 1
        elif kind == "sales":
            ac = f.get("acres"); x("insert into market_facts (workspace_id, site_id, county, apn, kind, price, per_acre, date, acres, source, licence, created_by, created) values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                   (u["workspace_id"], sid, county, apn, "sale", f["last_sale"], round(f["last_sale"] / ac, 2) if ac else None, f.get("last_sale_date"), ac, source, licence, u["id"], now())); n += 1
        else:
            for c in f.get("comps") or []:
                ac = c.get("acres")
                x("insert into market_facts (workspace_id, site_id, county, apn, kind, price, per_acre, date, acres, distance_mi, source, licence, created_by, created) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (u["workspace_id"], sid, county, apn, "comp", c["price_per_acre"] * ac if ac else c["price_per_acre"], c["price_per_acre"], c.get("date"), ac, c.get("distance_mi"), source, licence, u["id"], now())); n += 1
    db.log(_dbcon, u["workspace_id"], u["id"], f"imported a market feed for {county}: {n} {kind} facts on {len(new)} parcels from {source} ({licence}); {len(rejected)} rows rejected")
    return {"county": county, "kind": kind, "parcels": len(new), "facts": n, "rejected": rejected[:20]}


@app.get("/api/site/{county}/{apn}/incentives.json")
def site_incentives(request: Request, county: str, apn: str, use: str | None = None, load_mw: float | None = None):
    """The Developer Incentives Engine for this parcel and this program: the
    programmes in reach with what each needs and is worth at typical terms,
    the discretionary ones with who to ask, and the net effective development
    cost after the valued ones."""
    u = current(request)
    out = site_for(u, county, apn, target_from(u["workspace"], {"use": use, "load_mw": load_mw}))
    return {"incentives": out.get("incentives"), "facts": out.get("incentive_facts"), "lines": incentives.lines(out.get("incentives")), "statuses": incentives.STATUS_LABEL}


@app.get("/api/incentives/compare")
def incentives_compare(request: Request, sites: str, use: str | None = None, load_mw: float | None = None):
    """Up to eight sites as County:APN, comma-separated, compared on what they
    cost after the incentives each jurisdiction usually grants."""
    u = current(request)
    keys = [k for k in str(sites or "").split(",") if ":" in k][:8]
    if not keys:
        raise HTTPException(400, "sites is a comma-separated list of County:APN")
    target = target_from(u["workspace"], {"use": use, "load_mw": load_mw})
    blocks, rows = [], []
    for k in keys:
        co, apn = k.split(":", 1)
        try:
            sp = site_for(u, co, apn, target)
        except HTTPException:
            rows.append({"county": co, "apn": apn, "why": "no such parcel"}); continue
        b = sp.get("incentives")
        if b:
            blocks.append(b); rows.append({"apn": apn, **incentives.compare([b])[0], "readiness": sp.get("readiness"), "verdict": sp.get("verdict")})
        else:
            rows.append({"county": co, "apn": apn, "why": "no incentives read"})
    best = min((r for r in rows if r.get("net_per_mw") or r.get("net_effective")), key=lambda r: (r.get("net_per_mw") or r.get("net_effective") or [0])[0], default=None)
    return {"use": target.get("use"), "load_mw": target.get("load_mw"), "rows": rows, "best": (best or {}).get("apn"),
            "note": "each site's figures are estimates at typical terms on its own jurisdiction's rates and programmes; the authorities decide, and the site with the lowest net is the one to ask first, not the one to buy"}


@app.get("/api/site/{county}/{apn}/power.json")
def site_power(request: Request, county: str, apn: str, use: str | None = None, load_mw: float | None = None):
    """Industrial Power Economics for this parcel and this load: the ERCOT
    zone and its prices year by year, the congestion, the mix and the plants
    around the site, the county's queue, and the annual cost under each
    scenario."""
    u = current(request)
    out = site_for(u, county, apn, target_from(u["workspace"], {"use": use, "load_mw": load_mw}))
    return {"power": out.get("power_economics"), "facts": out.get("power_facts"), "summary": power_econ.summary(out.get("power_economics"))}


@app.get("/api/site/{county}/{apn}/text")
def site_text(request: Request, county: str, apn: str, use: str | None = None):
    u = current(request)
    out = site_for(u, county, apn, target_from(u["workspace"], target_params(request, use)))
    return PlainTextResponse(_site_markdown(out, county, u["workspace"]))


def _site_markdown(out: dict, county: str, ws: dict) -> str:
    """A tract's memo as text: the fact memo where a presentation is on, as the memo itself is written
    (report_create)."""
    if not present.ON:
        return memo_mod.markdown(out, ws)
    return memo_mod.facts_markdown(_present_extras(out, county), ws)


def _refused(what: str) -> None:
    """Say why, where the presentation that is on does not write a file (present.refusal)."""
    why = present.refusal(what)
    if why:
        raise HTTPException(409, why)


def _told(col: str) -> str:
    """The clause that leaves out what the scoring model raised, where a presentation is on (present.SCORE_KINDS)."""
    kinds = ", ".join(f"'{k}'" for k in sorted(present.SCORE_KINDS))
    return f" and coalesce({col}, '') not in ({kinds})" if present.ON else ""


# ----------------------------------------------------------------- projects --

@app.get("/api/projects")
def projects(request: Request, archived: int = 0):
    """The workspace's live projects; archived=1 lists the archived ones instead (a consultant sees neither of those)."""
    u = current(request)
    sql, args = visible_projects_sql(u)
    if archived:
        if u["role"] == "external":
            raise HTTPException(403, "archived projects are the workspace's own")
        sql = sql.replace("archived=0", "archived=1")
    ps = q(sql, args)
    for p in ps:
        p["profile"] = db.loads(p.pop("profile_json", None)); p["target"] = db.loads(p.pop("target_json", None))
        p["counts"] = {r["stage"]: r["n"] for r in q("select stage, count(*) as n from sites where project_id=? group by stage", (p["id"],))}
        p["sites"] = sum(p["counts"].values())
        p["members"] = q("select u.id, u.name, u.email, u.role from project_members m join users u on u.id=m.user_id where m.project_id=?", (p["id"],))
    return {"projects": present.own_words(ps, "description", "criteria_text")}


def _funnel(ws_id: int, project_ids: list | None = None) -> dict:
    """The live pipelines as one funnel — the whole workspace, or the projects given: sites by stage, the stale ones, closed and
    rejected with the win rate, the median days a site spent at each stage before it moved (from the stage events; a stay still
    running is not counted), the top rejection reasons, and what moved or joined in thirty days."""
    scoped = project_ids is not None
    ids = list(project_ids or [])
    empty = {"by_stage": {}, "live": 0, "stale": 0, "closed": 0, "rejected": 0, "win_rate": None, "days_by_stage": {}, "reasons": [], "moves_30d": 0, "added_30d": 0, "stale_days": STALE_DAYS, "scoped": scoped}
    if scoped and not ids:
        return empty
    ph = ",".join("?" * len(ids)); scope = f"and s.project_id in ({ph})" if scoped else ""; sargs: tuple = tuple(ids)
    sites = q(f"select s.id, s.stage, s.stage_reason, s.stage_at, s.added from sites s left join projects p on p.id=s.project_id where s.workspace_id=? and coalesce(p.archived, 0)=0 {scope}", (ws_id, *sargs))
    _stage_age(sites)
    present.marked(sites, "stage_reason")                 # (before a reason is cut to its first words)
    by_stage: dict = {}
    for s_ in sites:
        by_stage[s_["stage"]] = by_stage.get(s_["stage"], 0) + 1
    closed, rejected = by_stage.get("closed", 0), by_stage.get("rejected", 0)
    ev = q(f"select e.site_id, e.at, e.text, s.added from site_events e join sites s on s.id=e.site_id left join projects p on p.id=s.project_id "
           f"where e.kind='stage' and s.workspace_id=? and coalesce(p.archived, 0)=0 {scope} order by e.site_id, e.at", (ws_id, *sargs))
    stays: dict = {}; prev: dict = {}
    for e in ev:
        text = e.get("text") or ""; sid_ = e["site_id"]
        if "→" in text:
            frm = text.split("→", 1)[0].strip(); at0 = prev.get(sid_, e.get("added") or e["at"])
            if frm in db.STAGES and e["at"] >= at0:
                stays.setdefault(frm, []).append((e["at"] - at0) / 86400)
        prev[sid_] = e["at"]
    import statistics
    days_by_stage = {k: {"median_days": round(statistics.median(v), 1), "n": len(v)} for k, v in stays.items()}
    reasons: dict = {}
    for s_ in sites:
        if s_["stage"] == "rejected" and (s_.get("stage_reason") or "").strip():
            k = s_["stage_reason"].strip()[:80]
            reasons[k] = reasons.get(k, 0) + 1
    since = now() - 30 * 86400
    moves = q1(f"select count(*) as n from site_events e join sites s on s.id=e.site_id left join projects p on p.id=s.project_id where e.kind='stage' and e.text like '%→%' and e.at>=? and s.workspace_id=? and coalesce(p.archived, 0)=0 {scope}", (since, ws_id, *sargs)) or {}
    return {"by_stage": by_stage, "live": sum(1 for s_ in sites if s_["stage"] not in ("closed", "rejected")), "stale": sum(1 for s_ in sites if s_["stale"]), "closed": closed, "rejected": rejected,
            "win_rate": round(closed / (closed + rejected), 3) if closed + rejected else None, "days_by_stage": days_by_stage,
            "reasons": present.commonest([{"reason": k, "n": v} for k, v in
                                          sorted(reasons.items(), key=lambda kv: -kv[1])], 8),
            "moves_30d": int(moves.get("n") or 0), "added_30d": sum(1 for s_ in sites if (s_.get("added") or 0) >= since), "stale_days": STALE_DAYS, "scoped": scoped}


@app.get("/api/pipeline")
def pipeline_stats(request: Request):
    """The pipelines as one funnel across the live projects the caller can see (a consultant's: the projects they are on) — see _funnel."""
    u = current(request)
    return _funnel(u["workspace_id"], _member_projects(u) if u["role"] == "external" else None)


@app.post("/api/projects")
async def project_create(request: Request):
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    name = _s(d.get("name"), 120)
    if not name:
        raise HTTPException(400, "a project needs a name")
    text = _s(d.get("criteria_text"))
    p = _own_use(cr.parse(text), u["workspace"].get("default_use")) if text else None
    target = cr.target_of(p) if p else target_from(u["workspace"], {"use": d.get("use")})
    pid = x("insert into projects (workspace_id, name, description, criteria_text, profile_json, use, target_json, created_by, created, updated) values (?,?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], name, _s(d.get("description")) or None, text or None, json.dumps(p) if p else None, target["use"], json.dumps(target), u["id"], now(), now()))
    db.log(_dbcon, u["workspace_id"], u["id"], f"project created: {name}")
    return {"id": pid}


@app.get("/api/projects/{pid}")
def project_get(request: Request, pid: int):
    u = current(request); p = project_for(u, pid)
    p["profile"] = db.loads(p.pop("profile_json", None)); p["target"] = db.loads(p.pop("target_json", None))
    sites = q("select * from sites where project_id=? order by case stage when 'closed' then 0 when 'diligence' then 1 when 'loi' then 2 when 'interested' then 3 "
              "when 'contacted' then 4 when 'viewed' then 5 when 'identified' then 6 else 7 end, " + ("county, apn" if present.ON else "readiness desc"), (pid,))
    for s in sites:
        s["snapshot"] = db.loads(s.pop("snapshot_json", None))
    _assignees(sites); _stage_age(sites)
    outside = u["role"] == "external"                   # a consultant's page: nothing of the negotiation (guest.py)
    if outside:
        guest.reasons(sites)
    p["sites"] = present.marked(sites, "stage_reason")
    present.own_words([p], "description", "criteria_text")
    p["members"] = q("select u.id, u.name, u.email, u.role from project_members m join users u on u.id=m.user_id where m.project_id=?", (pid,))
    p["searches"] = q("select id, name, text, {} as last_run, {} as last_counts_json, monitor from saved_searches "
                      "where project_id=? order by created desc".format(*_run_cols()), (pid,))
    for s in present.own_words(p["searches"], "text"):
        s["last_counts"] = db.loads(s.pop("last_counts_json", None))
    memos = q("select id, county, apn, project_id, title, token, guest_token, created, path" + (", kind" if present.ON else "")
              + " from reports where workspace_id=? and (project_id=? or site_id in "
                "(select id from sites where project_id=?)) order by created desc", (u["workspace_id"], pid, pid))
    if outside:
        memos, on_file = guest.memos(memos), len(memos)
        p["kept_back"] = {"deal": guest.DEAL, **({"memos": n} if (n := on_file - len(memos)) else {})}
    p["reports"] = present.told_memos(memos)
    for m in memos:
        m.pop("path")
    if n := len(memos) - len(p["reports"]):
        p["not_shown"] = {"reports": n}
    ev = q("select e.*, u.name as user from site_events e left join users u on u.id=e.user_id "
           "where e.site_id in (select id from sites where project_id=?)" + _told("e.kind")
           + (guest.EVENTS if outside else "") + " order by e.at desc limit 60", (pid,))
    p["activity"] = present.marked(guest.history(ev) if outside else ev, "text")
    p["tasks"] = q("select t.id, t.county, t.apn, t.kind, t.title, t.due_at, t.offer_id, u.name as assignee from tasks t left join users u on u.id=t.assigned_to "
                   "where t.done_at is null and t.site_id in (select id from sites where project_id=?)"
                   + (guest.TASKS if outside else "") + " order by t.due_at is null, t.due_at limit 40",
                   (pid, u["id"]) if outside else (pid,))
    for t_ in present.marked(p["tasks"], "title"):
        t_["overdue"] = bool(t_.get("due_at") and t_["due_at"] < texasday.midnight())
    return p


@app.patch("/api/projects/{pid}")
async def project_patch(request: Request, pid: int):
    u = current(request); require(u, "admin", "analyst"); on_file = project_for(u, pid); d = await body(request)
    present.put_back(d, on_file, "description", "criteria_text")   # (as in request_update)
    sets, args = [], []
    for k in ("name", "description", "criteria_text"):
        if k in d:
            d[k] = _s(d[k], 120 if k == "name" else 4000)
            if k == "name" and not d[k]:
                raise HTTPException(400, "a project needs a name")
            sets.append(f"{k}=?"); args.append(d[k] or None if k != "name" else d[k])
    if "criteria_text" in d and d["criteria_text"]:
        p = _own_use(cr.parse(d["criteria_text"]), u["workspace"].get("default_use"))
        sets += ["profile_json=?", "use=?", "target_json=?"]; args += [json.dumps(p), p["use"], json.dumps(cr.target_of(p))]
    if "archived" in d:
        sets.append("archived=?"); args.append(1 if d["archived"] else 0)
    if "members" in d and isinstance(d["members"], list):
        x("delete from project_members where project_id=?", (pid,))
        for uid in d["members"]:
            if q1("select 1 as ok from users where id=? and workspace_id=?", (uid, u["workspace_id"])):
                x("insert or ignore into project_members (project_id, user_id) values (?,?)", (pid, uid))
    if sets:
        sets.append("updated=?"); args.append(now()); args.append(pid)
        x(f"update projects set {', '.join(sets)} where id=?", tuple(args))
    return {"ok": True}


COPY_STAGE = ("reset", "keep")


@app.post("/api/projects/{pid}/copy")
async def project_copy(request: Request, pid: int):
    """The project again under a new name — the criteria, the profile, the target, the use, the description and the consultants on it —
    and, unless sites=false, its pipeline: each site with its score, verdict, tier, snapshot and holder, at identified (stage=reset, the
    default) or where it stands (stage=keep). The tasks, offers, contacts, documents, questions, memos and saved searches stay with the original."""
    u = current(request); require(u, "admin", "analyst"); p = project_for(u, pid); d = await body(request)
    name = (str(d.get("name") or "")).strip()[:120] or f"{p['name']} (copy)"
    stage = str(d.get("stage") or "reset")
    if stage not in COPY_STAGE:
        raise HTTPException(400, "stage is reset (every site starts at identified) or keep (each site where it stands)")
    with_sites = d.get("sites", True)
    if not isinstance(with_sites, bool):
        raise HTTPException(400, "sites is true (the pipeline comes along) or false (the project alone)")
    npid = x("insert into projects (workspace_id, name, description, criteria_text, profile_json, use, target_json, created_by, created, updated) values (?,?,?,?,?,?,?,?,?,?)",
             (u["workspace_id"], name, p.get("description"), p.get("criteria_text"), p.get("profile_json"), p.get("use"), p.get("target_json"), u["id"], now(), now()))
    members = [m["user_id"] for m in q("select user_id from project_members where project_id=?", (pid,))]
    for uid in members:
        x("insert or ignore into project_members (project_id, user_id) values (?,?)", (npid, uid))
    n = 0
    if with_sites:
        for s in q("select * from sites where project_id=? and workspace_id=? order by id", (pid, u["workspace_id"])):
            st = s["stage"] if stage == "keep" else "identified"
            nsid = x("insert into sites (workspace_id, project_id, county, apn, lon, lat, acres, readiness, verdict, tier, stage, stage_reason, stage_at, assigned_to, added_by, added, updated, snapshot_json) "
                     "values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (u["workspace_id"], npid, s["county"], s["apn"], s.get("lon"), s.get("lat"), s.get("acres"), s.get("readiness"), s.get("verdict"), s.get("tier"), st,
                      s.get("stage_reason") if stage == "keep" else None, s.get("stage_at") if stage == "keep" else now(), s.get("assigned_to"), u["id"], now(), now(), s.get("snapshot_json")))
            x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (nsid, u["id"], now(), "stage", f"{st} (copied from {p['name']})"))
            n += 1
    db.log(_dbcon, u["workspace_id"], u["id"], f"project copied: {name} from {p['name']} ({n} site{'' if n == 1 else 's'})")
    return {"id": npid, "name": name, "sites": n, "members": len(members), "stage": stage}


def _add_site(u: dict, pid: int, target: dict, rec: dict, apn: str, tier=None, how: str = "added", note: str | None = None) -> int:
    """One parcel into a project's pipeline at 'identified', scored against the project's target."""
    r = rd.readiness(rec, target)
    snap = {"readiness": r["readiness"], "verdict": r["verdict"], "reasons": r["reasons"], "components": r["components"], "coverage": r["coverage"],
            "highlights": r["facts"][:6], "penalties": r["penalties"][:4], "target": r["target"], "as_of": texasday.day()}
    sid = x("insert into sites (workspace_id, project_id, county, apn, lon, lat, acres, readiness, verdict, tier, stage, stage_at, added_by, added, updated, snapshot_json) "
            "values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], pid, rec["parcel.county"], apn, rec.get("location.lon"), rec.get("location.lat"), rec.get("parcel.gross_acres"),
             r["readiness"], r["verdict"], tier, "identified", now(), u["id"], now(), now(), json.dumps(snap)))
    x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (sid, u["id"], now(), "stage", f"identified ({how})"))
    if note:
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (sid, u["id"], now(), "note", note[:500]))
    return sid


@app.post("/api/projects/{pid}/sites")
async def project_add_sites(request: Request, pid: int):
    """Add one or many sites (county, apn) to a project's pipeline at 'identified'."""
    u = current(request); require(u, "admin", "analyst"); p = project_for(u, pid); d = await body(request)
    sites_ = d.get("sites")
    items: list = sites_ if isinstance(sites_, list) else ([{"county": d.get("county"), "apn": d.get("apn")}] if d.get("county") and d.get("apn") else [])
    target = db.loads(p.get("target_json")) or target_from(u["workspace"], {})
    added, skipped = [], 0
    for it in items[:200]:
        if not isinstance(it, dict):
            skipped += 1; continue
        county, apn = _s(it.get("county"), 60), _s(it.get("apn"), 80)
        if not county or not apn:
            continue
        if q1("select id from sites where workspace_id=? and project_id=? and lower(county)=lower(?) and apn=?", (u["workspace_id"], pid, county, apn)):
            skipped += 1; continue
        rec = index_row(county, apn)
        if rec is None:
            skipped += 1; continue
        added.append(_add_site(u, pid, target, rec, apn, it.get("tier"), it.get("how") or "added"))
    x("update projects set updated=? where id=?", (now(), pid))
    if added:
        db.log(_dbcon, u["workspace_id"], u["id"], f"{len(added)} site(s) added to {p['name']}")
    return {"added": len(added), "skipped": skipped, "ids": added}


IMPORT_COUNTY = ("county", "cnty", "co")
IMPORT_APN = ("apn", "account", "account number", "account no", "account_no", "acct", "acct no", "prop id", "prop_id", "propid", "property id", "property_id",
              "parcel", "parcel id", "parcel_id", "parcel number", "pid", "geo id", "geo_id", "geoid", "r number", "quick ref id")
IMPORT_NOTE = ("note", "notes", "comment", "comments", "remarks", "broker", "source", "status")
IMPORT_ROWS = 500


def _import_rows(text: str) -> list[tuple[int, str, str, str]]:
    """A broker's list as rows of (line, county, account, note). A header naming a county
    column and an account column is read by name; a sheet without one is read as
    county, account and, if there is one, a note — the way a person would."""
    import csv
    rows = list(csv.reader(io.StringIO(text)))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return []
    head = [c.strip().lower().replace("-", " ").replace("_", " ").replace("#", "").strip() for c in rows[0]]
    ci = next((i for i, h in enumerate(head) if h in IMPORT_COUNTY), None)
    ai = next((i for i, h in enumerate(head) if h in IMPORT_APN or h.replace(" ", "_") in IMPORT_APN), None)
    ni = next((i for i, h in enumerate(head) if h in IMPORT_NOTE), None)
    if ci is not None and ai is not None:
        body_rows, start = rows[1:], 2
    else:
        ci, ai, ni, body_rows, start = 0, 1, 2, rows, 1
    out = []
    for n, r in enumerate(body_rows, start):
        g = lambda i: r[i].strip() if i is not None and i < len(r) else ""       # noqa: E731
        out.append((n, g(ci), g(ai), g(ni)))
    return out[:IMPORT_ROWS]


MOVE_MAX = 200
STALE_DAYS = digest.STALE_DAYS     # a live site that has not moved in this many days is flagged on the board, the list and the digest


def _stage_age(rows: list) -> None:
    """Days each site has sat at its stage (`days_in_stage`) and whether that is stale — a live stage past STALE_DAYS; a rejected or closed site never is."""
    t = now()
    for r in rows:
        at = r.get("stage_at") or r.get("added") or t
        r["days_in_stage"] = int(max(0.0, t - at) // 86400)
        r["stale"] = bool(r.get("stage") not in ("rejected", "closed") and r["days_in_stage"] >= STALE_DAYS)


def _stage_reason(d: dict, s: dict) -> str:
    """The reason that a move was sent with. The one a presentation lists for the site, sent back as it stands there, is
    the one on file (present.put_back), and the word that a reason is not shown is nobody's reason."""
    reason = (d.get("reason") or "").strip()
    if reason and present.ON:
        reason = present.put_back({"reason": reason}, {"reason": s.get("stage_reason")}, "reason")["reason"]
    return "" if present.ON and reason == present.NOT_SHOWN else reason


@app.post("/api/projects/{pid}/move")
async def project_move(request: Request, pid: int):
    """Several sites through the pipeline at once: {ids, stage, reason?}. The same rules as one site —
    a reason is required on the way out — and a site already at the stage is left where it is."""
    u = current(request); require(u, "admin", "analyst"); p = project_for(u, pid); d = await body(request)
    ids = d.get("ids")
    if not isinstance(ids, list) or not ids or len(ids) > MOVE_MAX:
        raise HTTPException(400, f"ids is a list of 1 to {MOVE_MAX} site ids")
    try:
        ids = sorted({int(i) for i in ids})
    except (TypeError, ValueError):
        raise HTTPException(400, "ids are integers")
    stage = d.get("stage")
    if stage not in db.STAGES:
        raise HTTPException(400, f"stage must be one of {db.STAGES}")
    unsaid = HTTPException(400, f"say why the sites were {stage} — the reason is what Acre learns from")
    if stage in ("rejected", "closed") and not (d.get("reason") or "").strip():
        raise unsaid
    ph = ",".join("?" * len(ids))
    rows = q("select id, county, apn, stage, stage_reason from sites "
             f"where project_id=? and workspace_id=? and id in ({ph})", (pid, u["workspace_id"], *ids))
    have = {r["id"] for r in rows}
    missing = [i for i in ids if i not in have]
    if missing:
        raise HTTPException(400, f"{len(missing)} of the ids are not sites in this project: {missing[:5]}")
    why = {r["id"]: _stage_reason(d, r) for r in rows if r["stage"] != stage}
    if stage in ("rejected", "closed") and not all(why.values()):
        raise unsaid
    moved, skipped = [], []
    for r in rows:
        if r["stage"] == stage:
            skipped.append(r["id"]); continue
        reason = why[r["id"]]
        x("update sites set stage=?, stage_reason=?, stage_at=?, updated=? where id=?", (stage, reason or None, now(), now(), r["id"]))
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (r["id"], u["id"], now(), "stage", f"{r['stage']} → {stage}" + (f": {reason}" if reason else "")))
        _tell_watchers({**r, "workspace_id": u["workspace_id"], "project_id": pid}, u["id"], f"{memo_mod.STAGE_LABEL.get(r['stage'], r['stage'])} → {memo_mod.STAGE_LABEL.get(stage, stage)}" + (f" — {reason}" if reason else ""), {"stage": stage, "from": r["stage"], "by": u.get("name") or u.get("email")})
        moved.append(r["id"])
    if moved:
        said = set(why.values())                              # one for all of them, but where each kept its own
        reason = said.pop() if len(said) == 1 else ""
        db.log(_dbcon, u["workspace_id"], u["id"], f"{p['name']}: {len(moved)} site{'s' if len(moved) != 1 else ''} → {stage}" + (f": {reason[:80]}" if reason else ""))
    return {"moved": len(moved), "skipped": len(skipped), "ids": moved, "stage": stage}


@app.post("/api/projects/{pid}/import")
async def project_import(request: Request, pid: int):
    """A parcel list — a broker's sheet, a client's target list, a county's surplus
    list — as CSV (`text`, or `content_b64` for a file), each row a county and an
    account with an optional note. Every account found in the index joins the
    project's pipeline at 'identified' scored against the project's target, with the
    note on its record; every row is answered — added, already in the project, not in
    the index (or ambiguous), or missing its county or account — so a list of two
    hundred comes back as two hundred lines, never a silent count."""
    import base64
    u = current(request); require(u, "admin", "analyst"); p = project_for(u, pid); d = await body(request)
    if d.get("content_b64"):
        try:
            blob = base64.b64decode(str(d.get("content_b64") or ""), validate=True)
        except Exception:
            raise HTTPException(400, "content_b64 is not base64")
        if len(blob) > 2 * 1024 * 1024:
            raise HTTPException(400, "a CSV up to 2 MB")
        text = blob.decode("utf-8-sig", "replace")
    else:
        text = str(d.get("text") or "")[:2 * 1024 * 1024]
    rows = _import_rows(text)
    if not rows:
        raise HTTPException(400, "no rows: a CSV with a county and an account per line")
    target = db.loads(p.get("target_json")) or target_from(u["workspace"], {})
    results, ids = [], []
    for line, county, apn, note in rows:
        if not county or not apn:
            results.append({"line": line, "county": county, "apn": apn, "status": "missing", "why": "no county" if not county else "no account"}); continue
        rec = index_row_loose(county, apn)
        if rec is None:
            results.append({"line": line, "county": county, "apn": apn, "status": "not_found", "why": "not in the index for that county, or more than one account reads the same"}); continue
        found_apn, found_county = str(rec.get("apn") or apn), rec["parcel.county"]
        # another account's tract holds this one's land (platform/docs/large-tracts.md): the line says which was asked
        under = ({} if _bare(apn) == _bare(found_apn) else
                 {"asked": apn, "why": f"account {apn} is listed under {found_apn}"})
        if q1("select id from sites where workspace_id=? and project_id=? and lower(county)=lower(?) and apn=?", (u["workspace_id"], pid, found_county, found_apn)):
            results.append({"line": line, "county": found_county, "apn": found_apn, "status": "already", **under,
                            "why": "already in this project" + (f": {under['why']}" if under else "")}); continue
        how = "imported list" + (f", as account {apn}" if under else "")
        sid = _add_site(u, pid, target, rec, found_apn, None, how, note or None)
        ids.append(sid)
        s = q1("select readiness, verdict, acres from sites where id=?", (sid,)) or {}
        results.append({"line": line, "county": found_county, "apn": found_apn, "status": "added", **under, "site_id": sid, "readiness": s.get("readiness"), "verdict": s.get("verdict"), "acres": s.get("acres")})
    x("update projects set updated=? where id=?", (now(), pid))
    counts = {k: sum(1 for r in results if r["status"] == k) for k in ("added", "already", "not_found", "missing")}
    if ids:
        db.log(_dbcon, u["workspace_id"], u["id"], f"{len(ids)} site(s) imported from a list into {p['name']}")
    return {"rows": len(results), **counts, "ids": ids, "results": results}


def _assignees(rows: list) -> None:
    """Name the person each site is assigned to (`assignee`), from the workspace's users; nobody is None."""
    ids = {r.get("assigned_to") for r in rows if r.get("assigned_to")}
    names = {}
    if ids:
        names = {u_["id"]: (u_["name"] or u_["email"]) for u_ in q(f"select id, name, email from users where id in ({','.join('?' * len(ids))})", tuple(ids))}
    for r in rows:
        r["assignee"] = names.get(r.get("assigned_to"))


@app.get("/api/sites")
def sites(request: Request, stage: str | None = None, mine: int = 0, stale: int = 0, watching: int = 0):
    """Every site of the workspace's live pipelines (a consultant's: the projects they are on) — an archived project's sites are set
    aside with it and come back when it is reopened; `stage=` keeps one stage, `mine=1` the sites assigned to the caller, `stale=1`
    the ones that have sat at a live stage for STALE_DAYS or more, `watching=1` the ones the caller follows. Each carries `days_in_stage`,
    `stale`, `watchers` and `watching`."""
    u = current(request)
    if u["role"] == "external":
        rows = q("select s.*, p.name as project from sites s join projects p on p.id=s.project_id join project_members m on m.project_id=p.id "
                 "where s.workspace_id=? and m.user_id=? and p.archived=0 order by s.updated desc", (u["workspace_id"], u["id"]))
    else:
        rows = q("select s.*, p.name as project from sites s left join projects p on p.id=s.project_id where s.workspace_id=? and coalesce(p.archived, 0)=0 order by s.updated desc", (u["workspace_id"],))
    if stage:
        rows = [r for r in rows if r["stage"] == stage]
    if mine:
        rows = [r for r in rows if r.get("assigned_to") == u["id"]]
    for s in rows:
        s["snapshot"] = db.loads(s.pop("snapshot_json", None))
    _assignees(rows); _stage_age(rows); _watching(rows, u)
    if stale:
        rows = [r for r in rows if r["stale"]]
    if watching:
        rows = [r for r in rows if r["watching"]]
    if u["role"] == "external":
        guest.reasons(rows)
    return {"sites": present.marked(rows, "stage_reason"), "stages": db.STAGES}


@app.get("/api/sites/{sid}")
def site_get(request: Request, sid: int):
    u = current(request); s = _saved_site(u, sid)
    s["snapshot"] = db.loads(s.pop("snapshot_json", None))
    outside = u["role"] == "external"
    ev = q("select e.*, u.name as user from site_events e left join users u on u.id=e.user_id where e.site_id=?"
           + _told("e.kind") + (guest.EVENTS if outside else "") + " order by e.at desc", (sid,))
    if outside:                                          # (nothing of the negotiation: guest.py)
        guest.history(ev); guest.reasons([s])
    s["events"] = present.marked(ev, "text")
    present.marked([s], "stage_reason"); _assignees([s]); _watching([s], u)
    return s


@app.patch("/api/sites/{sid}")
async def site_patch(request: Request, sid: int):
    """Move a site through the pipeline. A stage change carries its reason —
    that reason is the outcome the success model learns from. With the stage it has, a site is not moved: a reason
    that comes takes the place of the one on file, and where none comes nothing is changed."""
    u = current(request); d = await body(request); s = _saved_site(u, sid)
    # who may, and where to, before the first write: what is refused is refused whole
    if any(k in d for k in ("stage", "project_id", "assigned_to")) or isinstance(d.get("contact"), dict):
        require(u, "admin", "analyst")
    to = project_for(u, int(d["project_id"]))["id"] if "project_id" in d else None
    if "assigned_to" in d:
        _assignee(u, d["assigned_to"])
    if "stage" in d:
        require(u, "admin", "analyst")
        stage = d["stage"]
        if stage not in db.STAGES:
            raise HTTPException(400, f"stage must be one of {db.STAGES}")
        reason = _stage_reason(d, s)
    if "stage" in d and stage == s["stage"]:
        if reason and reason != s.get("stage_reason"):
            # a note, not a move: the days at the stage are counted from the day it came there
            label, by = memo_mod.STAGE_LABEL.get(stage, stage), u.get("name") or u.get("email")
            x("update sites set stage_reason=?, updated=? where id=?", (reason, now(), sid))
            x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)",
              (sid, u["id"], now(), "note", f"{label}: {reason}"))
            db.log(_dbcon, u["workspace_id"], u["id"], f"{s['county']} {s['apn']}: the reason for {stage} written anew")
            _tell_watchers(s, u["id"], f"{label} — {reason}", {"stage": stage, "from": stage, "by": by})
    elif "stage" in d:
        if stage in ("rejected", "closed") and not reason:
            raise HTTPException(400, f"say why the site was {stage} — the reason is what Acre learns from")
        x("update sites set stage=?, stage_reason=?, stage_at=?, updated=? where id=?", (stage, reason or None, now(), now(), sid))
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (sid, u["id"], now(), "stage", f"{s['stage']} → {stage}" + (f": {reason}" if reason else "")))
        db.log(_dbcon, u["workspace_id"], u["id"], f"{s['county']} {s['apn']}: {s['stage']} → {stage}")
        _tell_watchers(s, u["id"], f"{memo_mod.STAGE_LABEL.get(s['stage'], s['stage'])} → {memo_mod.STAGE_LABEL.get(stage, stage)}" + (f" — {reason}" if reason else ""), {"stage": stage, "from": s["stage"], "by": u.get("name") or u.get("email")})
    if "note" in d and (d["note"] or "").strip():
        if u.get("api"):                                 # (a key that only reads writes nothing; a person may annotate)
            require(u, "admin", "analyst")
        note = d["note"].strip()
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (sid, u["id"], now(), "note", note))
        x("update sites set updated=? where id=?", (now(), sid))
        named = set()
        for who in _mentions(u["workspace_id"], note, u.get("id")):
            # an @ in a note tells that person: an alert of their own, on the site, with the note's first line
            alert(u["workspace_id"], "mention", f"{u.get('name') or u.get('email')} mentioned you on {s['county']} {s['apn']}: {note.splitlines()[0][:140]}",
                  {"county": s["county"], "apn": s["apn"], "by": u.get("name") or u.get("email"), "note": note[:300]}, site_id=sid, user_id=who["id"]); named.add(who["id"])
        _tell_watchers(s, u["id"], f"a note from {u.get('name') or u.get('email')}: {note.splitlines()[0][:140]}", {"by": u.get("name") or u.get("email"), "note": note[:300]}, skip=named)
    if "contact" in d and isinstance(d["contact"], dict):
        require(u, "admin", "analyst")
        x("insert into site_events (site_id, user_id, at, kind, text, data_json) values (?,?,?,?,?,?)",
          (sid, u["id"], now(), "contact", d["contact"].get("summary") or "contact logged", json.dumps(d["contact"])))
    if to is not None:
        x("update sites set project_id=?, updated=? where id=?", (to, now(), sid))
        if to != s["project_id"]:
            # the copies of its memos name the project that it leaves, and its score is at that one's target
            for r in q("select * from reports where site_id=? and guest_token is not null", (sid,)):
                _drop_files(guest.copy(r)["path"])
                x("update reports set guest_token=null where id=?", (r["id"],))
            x("update sites set snapshot_json=json_remove(snapshot_json, '$.target') where id=?", (sid,))
    if "assigned_to" in d:
        # who is working the site: a person of the workspace, or nobody; the board and the Sites page say who, and the site's history records the hand-over
        require(u, "admin", "analyst")
        t = _assignee(u, d["assigned_to"])
        _assign_site(u, s, t)
        db.log(_dbcon, u["workspace_id"], u["id"], f"{s['county']} {s['apn']}: " + ("assigned" if t else "unassigned"))
    return site_get(request, sid)


def _assignee(u: dict, who) -> dict | None:
    """The person of the workspace a site goes to, or None for nobody; anyone else is refused."""
    if who in (None, "", 0, "0"):
        return None
    try:
        t = q1("select id, name, email from users where id=? and workspace_id=?", (int(who), u["workspace_id"]))
    except (TypeError, ValueError):
        t = None
    if not t:
        raise HTTPException(400, "assign the site to someone in this workspace")
    return t


def _assign_site(u: dict, s: dict, t: dict | None) -> bool:
    """One site to a person or to nobody: the row, the history line and the person's own alert;
    False when the site already stood that way, so nothing is written twice."""
    sid = s["id"]
    if t is None:
        if s.get("assigned_to") is None:
            return False
        x("update sites set assigned_to=null, updated=? where id=?", (now(), sid))
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (sid, u["id"], now(), "assigned", "unassigned"))
        return True
    if s.get("assigned_to") == t["id"]:
        return False
    x("update sites set assigned_to=?, updated=? where id=?", (t["id"], now(), sid))
    x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (sid, u["id"], now(), "assigned", f"assigned to {t['name'] or t['email']}"))
    if t["id"] != u.get("id"):
        # the person it went to hears about it — an alert of their own; nobody is told about their own hand-over to themselves
        alert(u["workspace_id"], "assigned", f"{u.get('name') or u.get('email')} assigned you {s['county']} {s['apn']}" + (f" ({memo_mod.STAGE_LABEL.get(s['stage'], s['stage'])})" if s.get("stage") else ""),
              {"county": s["county"], "apn": s["apn"], "by": u.get("name") or u.get("email"), "stage": s.get("stage")}, site_id=sid, user_id=t["id"])
    return True


@app.post("/api/sites/assign")
async def sites_assign(request: Request):
    """Several sites to one person at once — {ids, assigned_to} — under the same rules as one: a person of
    the workspace or nobody, a site already with them left as it is, a hand-over on each site's history
    and an alert to the person, one activity line for the lot. Up to MOVE_MAX sites a call."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    ids = d.get("ids")
    if not isinstance(ids, list) or not ids or len(ids) > MOVE_MAX:
        raise HTTPException(400, f"ids: a list of one to {MOVE_MAX} site ids")
    try:
        ids = sorted({int(i) for i in ids})
    except (TypeError, ValueError) as e:
        raise HTTPException(400, "every id must be a number") from e
    t = _assignee(u, d.get("assigned_to"))
    rows = q(f"select * from sites where workspace_id=? and id in ({','.join('?' * len(ids))})", (u["workspace_id"], *ids))
    missing = sorted(set(ids) - {r["id"] for r in rows})
    if missing:
        raise HTTPException(404, f"no site {missing[0]} in this workspace")
    for r in rows:
        if r.get("project_id"):
            project_for(u, r["project_id"])
    changed = sum(1 for r in rows if _assign_site(u, r, t))
    who = (t["name"] or t["email"]) if t else None
    db.log(_dbcon, u["workspace_id"], u["id"], f"{changed} of {len(rows)} sites " + (f"assigned to {who}" if t else "unassigned"))
    return {"assigned": changed, "skipped": len(rows) - changed, "assignee": who, "assigned_to": t["id"] if t else None}


@app.delete("/api/sites/{sid}")
def site_delete(request: Request, sid: int):
    u = current(request); require(u, "admin", "analyst")
    s = q1("select * from sites where id=? and workspace_id=?", (sid, u["workspace_id"]))
    if not s:
        raise HTTPException(404, "no such site")
    x("delete from site_events where site_id=?", (sid,)); x("delete from sites where id=?", (sid,))
    return {"ok": True}


# ------------------------------------------------------------ saved searches --

def _member_projects(u: dict) -> list:
    """The live projects that an outside consultant is on; an archived one is the workspace's own."""
    if u["role"] != "external":
        return []
    return [r["id"] for r in q("select p.id from projects p join project_members m on m.project_id=p.id "
                               "where m.user_id=? and p.workspace_id=? and p.archived=0", (u["id"], u["workspace_id"]))]


def _scope(u: dict, col: str) -> tuple[str, tuple]:
    """An SQL clause restricting an external consultant to their projects."""
    if u["role"] != "external":
        return "", ()
    ids = _member_projects(u) or [-1]
    return f" and {col} in ({','.join('?' * len(ids))})", tuple(ids)


def _on_tract(u: dict, county: str, apn: str) -> bool:
    """Whether what the workspace has on file for a tract is told to this person (guest.py): always to its own
    people, to an outside consultant where a live project of theirs holds the tract."""
    if u["role"] != "external":
        return True
    theirs, ids = _scope(u, "project_id")
    return bool(q1("select 1 as ok from sites where workspace_id=? and lower(county)=lower(?) and apn=?" + theirs,
                   (u["workspace_id"], county.strip(), apn, *ids)))


def _their_tract(u: dict, county: str, apn: str) -> None:
    """Refuse an outside consultant what is on file for a tract that no live project of theirs holds."""
    if not _on_tract(u, county, apn):
        raise HTTPException(403, guest.FILE)


def _run_cols() -> tuple[str, str, str]:
    """Where a saved search's last run is kept: when it was, its counts and its keys. A presentation lists what meets
    the search and has no Tier 1, so its runs have a place of their own: each portal says what entered and left since
    its own last run, and neither writes over the other's."""
    if present.ON:
        return "list_run", "list_counts_json", "list_keys_json"
    return "last_run", "last_counts_json", "last_keys_json"


@app.get("/api/searches")
def searches(request: Request):
    u = current(request)
    sc, sa = _scope(u, "s.project_id")
    rows = q(f"select s.*, p.name as project from saved_searches s left join projects p on p.id=s.project_id where s.workspace_id=?{sc} order by s.created desc", (u["workspace_id"],) + sa)
    at, counts, _ = _run_cols()
    for s in rows:
        s["profile"] = db.loads(s.pop("profile_json", None))
        s["last_run"], s["last_counts"] = s[at], db.loads(s[counts])
        for k in ("last_counts_json", "last_keys_json", "list_run", "list_counts_json", "list_keys_json"):
            s.pop(k)
        s["area"] = db.loads(s.pop("area_json", None))
    ran = monitor_status() if rows else {}                 # (that none has run at all is said on the Data page)
    note = ran.get("note") if ran.get("last") else None    # that no pass re-runs them for this portal
    return {"searches": present.own_words(rows, "text"), **({"monitor_note": note} if note else {})}


@app.post("/api/searches")
async def search_save(request: Request):
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    text = _s(d.get("text"))
    if not text:
        raise HTTPException(400, "nothing to save")
    p = cr.parse(text)
    pid_ = client_project_id(u, d.get("project_id"))
    ar = search_area(d.get("area"))
    sid = x("insert into saved_searches (workspace_id, project_id, name, text, profile_json, created_by, created, monitor, area_json) values (?,?,?,?,?,?,?,?,?)",
            (u["workspace_id"], pid_, _s(d.get("name"), 120) or text[:60], text, json.dumps(p), u["id"], now(), 1 if d.get("monitor", True) else 0, json.dumps(ar) if ar else None))
    if isinstance(d.get("counts"), dict) and isinstance(d.get("keys"), list):
        # saved from a result: that result is the baseline, so the next run's newcomers alert even when Tier 1 was empty
        x("update saved_searches set {}=?, {}=?, {}=? where id=?".format(*_run_cols()),
          (now(), json.dumps(d["counts"]), json.dumps(d["keys"]), sid))
    return {"id": sid}


@app.post("/api/searches/{sid}/run")
def search_run(request: Request, sid: int):
    u = current(request)
    s = q1("select * from saved_searches where id=? and workspace_id=?", (sid, u["workspace_id"]))
    if not s or (u["role"] == "external" and s.get("project_id") not in _member_projects(u)):
        raise HTTPException(404, "no such saved search")
    # (read anew: an answer kept from before the index was renewed would say that a tract had left, and the next run
    # that it had come back)
    # (and by the workspace's own target whoever presses Run: it is kept as the last run of the workspace)
    ws = q("select * from workspaces where id=?", (u["workspace_id"],))[0]
    f = run_search(s["text"], ws, project_id=s.get("project_id"), area=db.loads(s.get("area_json")), cached=False)
    new_alerts = record_run(s, f, u["id"])
    f["new_alerts"] = new_alerts
    if u["role"] == "external":              # the target that the sentence leaves to the workspace is its own
        said = cr.parse(s["text"])
        f["profile"].update({k: said[k] for k in ("load_mw", "water_afy")})
        f["target"] = cr.target_of(f["profile"])
        for r in f["tier1"] + f["qualified_rows"]:       # ("... against 23,451 needed", "... against a 345 kV need")
            r["penalties"] = [p for p in r.get("penalties") or [] if " need" not in p]
    return f


def _read_anew(s: dict) -> str:
    """A saved search is its sentence, and asks for what that says to the reader of the day. Where an older reader took
    it otherwise, the team is told once and the runs kept so far are put aside: what entered or left since the last one
    would be the reader's doing, not the tracts'. Answers what it no longer asks for and what it does, or nothing."""
    kept, p = s.get("profile_json"), cr.parse(s["text"])
    line = cr.read_otherwise(db.loads(kept), p)
    if not line:
        return ""
    with _dblock:                                            # (the monitor and a press of "Run" may both be at it)
        mine = _dbcon.execute("update saved_searches set profile_json=?, last_run=null, last_counts_json=null, "
                              "last_keys_json=null, list_run=null, list_counts_json=null, list_keys_json=null "
                              "where id=? and profile_json=?", (json.dumps(p), s["id"], kept)).rowcount
        _dbcon.commit()
    if not mine:
        return ""
    alert(s["workspace_id"], "search_read", f"“{s['name']}” is read differently now: {line}. What enters or leaves "
          "it is told from the next run on", {}, saved_search_id=s["id"])
    return line


def record_run(s: dict, f: dict, user_id: int | None) -> int:
    """Store the run's counts and keys; a Tier 1 site that was not there last
    time, or one that left, becomes an alert."""
    anew = _read_anew(s)
    # the last run as it stands now: a monitor's pass reads its searches before it starts, and a person may have pressed
    # Run on one of them since
    s = {**s, **(q1("select last_run, last_keys_json, list_run, list_counts_json, list_keys_json "
                    "from saved_searches where id=?", (s["id"],)) or {})}
    if present.ON:                                       # the presentation has no Tier 1: it watches the unranked list itself
        n = _record_run_list(s, f) + bool(anew)
        f["since"].update({"read_anew": present.typed(anew) or present.NOT_SHOWN} if anew else {})
        return n
    keys = [f"{r['county']}|{r['apn']}" for r in f["tier1"]]
    prev = set(db.loads(s.get("last_keys_json")) or [])
    counts = {"analysed": f["analysed"], "matched": f["matched"], "qualified": f["qualified"], "tier1": len(f["tier1"])}
    n = int(bool(anew))
    # what changed since the last run rides on the answer: each Tier 1 row says whether it is new, and `since` lists the entrants and the leavers
    ran_before = bool(s.get("last_run"))
    entered = [k for k in keys if k not in prev] if ran_before else []
    left = [k for k in prev if k not in set(keys)] if ran_before else []
    for r in f["tier1"]:
        r["new"] = ran_before and f"{r['county']}|{r['apn']}" not in prev
    f["since"] = {"search_id": s["id"], "name": s["name"], "last_run": s.get("last_run"), "first": not ran_before,
                  **({"read_anew": anew} if anew else {}),
                  "entered": [{"county": k.split("|", 1)[0], "apn": k.split("|", 1)[1]} for k in entered],
                  "left": [{"county": k.split("|", 1)[0], "apn": k.split("|", 1)[1]} for k in left]}
    if ran_before:
        by_key = {f"{r['county']}|{r['apn']}": r for r in f["tier1"]}
        for k in keys:
            if k not in prev:
                r = by_key[k]
                alert(s["workspace_id"], "new_tier1", # "or 0" made an unrecorded acreage read as zero, and ",.0f"
                      # made a sub-acre tract read as zero as well — two ways to
                      # assert something the roll does not say, in one alert.
                      f"New Tier 1 site for “{s['name']}”: {r['county']} {r['apn']}, "
                      f"{rd.acres_phrase(r.get('acres'))}, readiness {r['readiness']:.0f} ({r['verdict']})",
                      {"county": r["county"], "apn": r["apn"], "acres": r.get("acres"), "readiness": r["readiness"], "verdict": r["verdict"]}, saved_search_id=s["id"])
                n += 1
        for k in prev - set(keys):
            c, a = k.split("|", 1)
            alert(s["workspace_id"], "left_tier1",
                  f"{c} {a} left Tier 1 for “{s['name']}” (its readiness or the data under it changed, or other "
                  "tracts took its place)", {"county": c, "apn": a}, saved_search_id=s["id"])
            n += 1
    x("update saved_searches set last_run=?, last_counts_json=?, last_keys_json=? where id=?", (now(), json.dumps(counts), json.dumps(keys), s["id"]))
    return n


def _record_run_list(s: dict, f: dict) -> int:
    """record_run in the presentation mode: the keys are every tract on the list (criteria.facts_list), and a tract
    that entered or left the list since the last run is the alert, said with its acreage and nothing scored."""
    rows = f.get("rows") or []
    keys = [f"{r['county']}|{r['apn']}" for r in rows]
    prev, listed = set(db.loads(s.get("list_keys_json")) or []), set(keys)
    ran_before = bool(s.get("list_run"))
    # the list is in the order of the counties and may be cut at its limit: it is whole up to the county it was cut
    # in, and a tract past that one which another pushed off the list has not stopped meeting the search
    was = db.loads(s.get("list_counts_json")) or {}
    cuts = [max(k.split("|", 1)[0] for k in ks)
            for ks, n in ((listed, f.get("matched")), (prev, was.get("matched"))) if ks and (n or 0) > len(ks)]
    known = keys + sorted(prev - listed) if ran_before else []; cut_in = min(cuts) if cuts and ran_before else None
    whole = [k for k in known if not cuts or k.split("|", 1)[0] < min(cuts)]
    entered, left = [k for k in whole if k not in prev], [k for k in whole if k not in listed]
    f["since"] = {"search_id": s["id"], "name": s["name"], "last_run": s.get("list_run"), "first": not ran_before,
                  **({"cut_in": cut_in} if cut_in else {}),                 # compared as far as the county before
                  "entered": [{"county": k.split("|", 1)[0], "apn": k.split("|", 1)[1]} for k in entered],
                  "left": [{"county": k.split("|", 1)[0], "apn": k.split("|", 1)[1]} for k in left]}
    by_key = {f"{r['county']}|{r['apn']}": r for r in rows}
    for k in entered:
        r = by_key[k]
        alert(s["workspace_id"], "list_entered", f"{r['county']} {r['apn']} now meets “{s['name']}”: {rd.acres_phrase(r.get('acres'))}",
              {"county": r["county"], "apn": r["apn"], "acres": r.get("acres")}, saved_search_id=s["id"])
    for k in left:
        c, a = k.split("|", 1)
        alert(s["workspace_id"], "list_left", f"{c} {a} no longer meets “{s['name']}” (the tract or the data under it changed)", {"county": c, "apn": a}, saved_search_id=s["id"])
    counts = {"analysed": f.get("analysed"), "matched": f.get("matched"), "listed": len(rows)}
    if rows and (f.get("matched") or 0) > len(rows):
        counts["cut_in"] = max(r["county"] for r in rows)
    x("update saved_searches set list_run=?, list_counts_json=?, list_keys_json=? where id=?",
      (now(), json.dumps(counts), json.dumps(keys), s["id"]))
    return len(entered) + len(left)


@app.patch("/api/searches/{sid}")
async def search_patch(request: Request, sid: int):
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    if not q1("select id from saved_searches where id=? and workspace_id=?", (sid, u["workspace_id"])):
        raise HTTPException(404, "no such saved search")
    if "project_id" in d:
        d["project_id"] = client_project_id(u, d["project_id"])
    for k in ("name", "monitor", "project_id"):
        if k in d:
            x(f"update saved_searches set {k}=? where id=?", (d[k], sid))
    return {"ok": True}


@app.delete("/api/searches/{sid}")
def search_delete(request: Request, sid: int):
    u = current(request); require(u, "admin", "analyst")
    if not q1("select id from saved_searches where id=? and workspace_id=?", (sid, u["workspace_id"])):
        raise HTTPException(404, "no such search")            # not {"ok": true} for a search that is not this customer's
    x("delete from saved_searches where id=? and workspace_id=?", (sid, u["workspace_id"]))
    return {"ok": True}


# ------------------------------------------------------------------- alerts --

def _alerts_sql(u: dict) -> tuple[str, tuple]:
    """The alerts this person can see, with their own read mark: a consultant sees their projects' alone, and none of
    the negotiation (guest.py). Read marks are per person (alert_reads); the alerts table's own read flag is the mark
    every earlier reader left, kept as read for all."""
    frm = ("from alerts a left join saved_searches s on s.id=a.saved_search_id left join sites t on t.id=a.site_id "
           "left join projects p on p.id=coalesce(t.project_id, s.project_id, "
           "json_extract(a.data_json, '$.project_id')) left join alert_reads r on r.alert_id=a.id and r.user_id=?")
    # a personal alert is its person's alone; a key sees the workspace's only; a presentation, none of the scoring's
    mine = "and (a.user_id is null or a.user_id=?)" + _told("a.kind")
    if u["role"] == "external":
        ids = _member_projects(u) or [-1]; ph = ",".join("?" * len(ids))
        return (f"{frm} where a.workspace_id=? {mine} and (s.project_id in ({ph}) or t.project_id in ({ph}))"
                + guest.ALERTS, (u.get("id"), u["workspace_id"], u.get("id") or -1, *ids, *ids, u["id"]))
    return (f"{frm} where a.workspace_id=? {mine}", (u.get("id"), u["workspace_id"], u.get("id") or -1))


# the kinds an alert row carries (the digest is a webhook event alone; the last two are a presentation's searches':
# _record_run_list)
ALERT_KINDS = ("new_tier1", "left_tier1", "search_read", "site_changed", "number_gone", "deadline", "diligence",
               "assigned", "mention", "watched", "rules", "list_entered", "list_left")
MENTION = re.compile(r"(?<![\w.])@([\w.+-]+@[\w-]+(?:\.[\w-]+)+|[A-Za-z][\w.'-]*)")


def _mentions(ws_id: int, text: str, actor_id: int | None) -> list[dict]:
    """The people of the workspace an @ in a note names — by email, or by the first word of their name when it names one other person
    alone (the writer is never a candidate, so "@Demo" from Demo Admin can only mean Demo Analyst)."""
    words = {m.group(1).rstrip(".").lower() for m in MENTION.finditer(text or "")}
    if not words:
        return []
    people = [p for p in q("select id, name, email from users where workspace_id=?", (ws_id,)) if p["id"] != actor_id]; out: dict = {}
    for w in words:
        hits = [p for p in people if (p.get("email") or "").lower() == w] or [p for p in people if ((p.get("name") or "").split() or [""])[0].lower() == w]
        if len(hits) == 1:
            out[hits[0]["id"]] = hits[0]
    return list(out.values())
ALERTS_MAX = 500


def unread_alerts(u: dict) -> int:
    if not u.get("id"):
        return 0                     # a key reads the alerts and holds no read mark: nothing is unread for it
    frm, args = _alerts_sql(u)
    return int((q1(f"select count(*) as n {frm} and a.read=0 and r.user_id is null", args) or {}).get("n") or 0)


@app.get("/api/alerts")
def alerts(request: Request, kind: str = "", unread: int = 0, q_: str = Query("", alias="q"), limit: int = 200, offset: int = 0):
    """The alerts this person can see, newest first — filtered by kind, by their own unread mark and by a word (the text,
    the site's county or account, the search's name), a page at a time; with the count under the filter, the person's
    unread count and the count by kind (under the unread and word filters, so the chips say what a kind holds)."""
    u = current(request); frm, args = _alerts_sql(u)
    kind = (kind or "").strip().lower()
    if kind and kind not in ALERT_KINDS:
        raise HTTPException(400, "kind is one of " + ", ".join(ALERT_KINDS))
    limit = max(1, min(int(limit if limit is not None else 200), ALERTS_MAX)); offset = max(0, int(offset or 0))
    where: list[str] = []; wargs: list = []
    if unread:
        where.append("a.read=0 and r.user_id is null")
    word = (q_ or "").strip()[:80]
    if word:
        text = guest.ALERT_TEXT if u["role"] == "external" else "a.text"
        where.append(f"({text} like ? or t.county like ? or t.apn like ? or s.name like ?)")
        wargs += [f"%{word}%"] * 4
    base_where = "".join(" and " + w for w in where)
    kinds = {r["kind"]: int(r["n"]) for r in q(f"select a.kind, count(*) as n {frm}{base_where} group by a.kind", (*args, *wargs))}
    kw = base_where + (" and a.kind=?" if kind else ""); kargs = (*args, *wargs, *([kind] if kind else []))
    total = int((q1(f"select count(*) as n {frm}{kw}", kargs) or {}).get("n") or 0)
    rows = q(f"select a.id, a.workspace_id, a.saved_search_id, a.site_id, a.at, a.kind, a.text, a.data_json, s.name as search, "
             f"t.county as site_county, t.apn as site_apn, t.stage as site_stage, p.id as project_id, p.name as project, "
             f"case when a.read=1 or r.user_id is not null then 1 else 0 end as read {frm}{kw} order by a.at desc, a.id desc limit ? offset ?", (*kargs, limit, offset))
    for a in present.alerts_told(guest.alerts(rows) if u["role"] == "external" else rows):
        a["data"] = db.loads(a.pop("data_json", None))
    present.marked([a["data"] for a in rows if isinstance(a["data"], dict)], "note")
    return {"alerts": rows, "total": total, "unread": unread_alerts(u), "kinds": kinds, "limit": limit, "offset": offset, "kind": kind or None, "q": word or None}


@app.post("/api/alerts/read")
async def alerts_read(request: Request):
    """Mark alerts read — for the person asking, not the workspace: {ids} or everything they can see."""
    u = current(request); d = await body(request)
    if not u.get("id"):
        raise HTTPException(403, "a key reads alerts; a person marks them")
    if d.get("ids"):
        for i in _ids(d["ids"], 500):
            x("insert or ignore into alert_reads (alert_id, user_id, at) select id, ?, ? from alerts where id=? and workspace_id=?", (u["id"], now(), i, u["workspace_id"]))
    else:
        frm, args = _alerts_sql(u)
        x(f"insert or ignore into alert_reads (alert_id, user_id, at) select a.id, ?, ? {frm} and r.user_id is null", (u["id"], now(), *args))
    return {"ok": True, "unread": unread_alerts(u)}


# ------------------------------------------------------------------ reports --

SHARE_ACCESS = {"link": "anyone with the link", "workspace": "members of the workspace, signed in"}
SHARE_MAX_DAYS = 365


def share_settings(d: dict) -> tuple[str, float | None]:
    """(access, expires) from a request body: access 'link' (the default, as every link was) or
    'workspace'; expires_days 1–365 from now, or none for a link that does not lapse."""
    access = _s(d.get("access"), 12) or "link"
    if access not in SHARE_ACCESS:
        raise HTTPException(400, f"access is one of: {', '.join(SHARE_ACCESS)}")
    days = d.get("expires_days")
    if days in (None, "", 0):
        return access, None
    try:
        days = float(days)
    except (TypeError, ValueError):
        raise HTTPException(400, "expires_days is a number of days")
    if not 0 < days <= SHARE_MAX_DAYS:
        raise HTTPException(400, f"expires_days is between 1 and {SHARE_MAX_DAYS}")
    return access, now() + days * 86400


def _tract_memo(pay: dict, ws: dict, author: str | None, project: dict | None, **found) -> tuple[str, str]:
    """A tract's memo and its Markdown twin, scored against the same target; in a presentation the fact memo: no score,
    verdict, rank or oil, gas and mineral subject (present.py)."""
    if present.ON:
        _present_extras(pay, pay["county"])
        return memo_mod.facts_html(pay, ws, author=author, project=project), memo_mod.facts_markdown(pay, ws)
    return memo_mod.html(pay, ws, author=author, project=project, **found), memo_mod.markdown(pay, ws)


def _for_guests(pay: dict, ws_id: int, pid: int | None) -> dict:
    """The payload that a colleague's memo is written of, as the consultants of the memo's project read the tract: what
    its copy for them is written of (guest.py). Taken before the memo is written, which adds to the payload."""
    return _as_read(copy.deepcopy(pay), ws_id, [pid] if pid else [])


def _kept_memo(html: str, md: str) -> tuple[str, str]:
    """A memo's HTML and Markdown on file under a token of their own: the token and the HTML's path."""
    token = secrets.token_urlsafe(12)
    os.makedirs(REPORTS_DIR, exist_ok=True)
    path = os.path.join(REPORTS_DIR, f"{token}.html")
    for name, text in ((path, html), (path[:-5] + ".md", md)):
        with open(name, "w", encoding="utf-8") as fh:
            fh.write(text)
    return token, path


def _drop_files(base: str) -> None:
    """The files of a memo, or of its copy, gone: the HTML, the Markdown and the PDF printed of it."""
    for f in ([base, base[:-5] + ".md", base[:-5] + ".pdf"] if base.endswith(".html") else [base]):
        try:
            if f and os.path.exists(f):
                os.remove(f)
        except OSError:
            pass


def _drop_memo(r: dict) -> None:
    """A memo's row and files gone, and those of its copy."""
    for base in (r.get("path") or "", guest.copy(r)["path"] if r.get("guest_token") else ""):
        _drop_files(base)
    x("delete from reports where id=?", (r["id"],))


def apply_share(rid: int, d: dict) -> None:
    """A new memo's share settings, when its request named them. Settings that do not parse
    take the new memo back out rather than leave it open to anyone with the link."""
    if d.get("access") is None and d.get("expires_days") in (None, ""):
        return
    try:
        access, expires = share_settings(d)
    except HTTPException:
        _drop_memo(q1("select * from reports where id=?", (rid,)) or {"id": rid})
        raise
    x("update reports set access=?, expires=? where id=?", (access, expires, rid))


def shared_report(request: Request, token: str) -> dict:
    """The report behind a share token, if this request may read it. The check is the server's,
    on every form of the memo (HTML, PDF, markdown): an expired link answers 410; a workspace-only
    link answers 401 without a session and 404 to a member of another workspace — the same answer
    as a token that never existed, so a stranger learns nothing from trying one.

    A memo's copy for the project's consultants has a link of its own, which opens for whom the memo
    opens and as long; a consultant who comes by the workspace's link is given the copy too (guest.py)."""
    r = q1("select * from reports where token=? or guest_token=?", (token, token))
    if not r:
        raise HTTPException(404, "no such report")
    if r.get("expires") is not None and r["expires"] < now():
        raise HTTPException(410, "this share link has expired — ask the workspace that sent it for a new one")
    theirs = token == r.get("guest_token")
    if (r.get("access") or "link") == "workspace":
        try:
            u = current(request)
        except HTTPException as e:
            if e.status_code == 401:
                raise HTTPException(401, "this memo is shared with its workspace only — sign in to read it")
            raise
        if u["workspace_id"] != r["workspace_id"]:
            raise HTTPException(404, "no such report")
        if u["role"] == "external":                 # a project guest reads the memos of the projects they are on, as /api/reports lists them
            pid = r.get("project_id")
            if pid is None and r.get("site_id"):
                pid = (q1("select project_id from sites where id=?", (r["site_id"],)) or {}).get("project_id")
            if pid is None or pid not in _member_projects(u):
                raise HTTPException(404, "no such report")
            if not r.get("guest_token"):
                raise HTTPException(403, guest.MEMO)
            theirs = True
    return guest.copy(r) if theirs else r


@app.patch("/api/reports/{rid}")
async def report_share_settings(request: Request, rid: int):
    """Who a share link opens for, and when it stops: {access: 'link'|'workspace', expires_days: 1–365 or null}."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    r = q1("select * from reports where id=? and workspace_id=?", (rid, u["workspace_id"]))
    if not r:
        raise HTTPException(404, "no such report")
    if r.get("project_id"):
        project_for(u, int(r["project_id"]))
    access, expires = share_settings({"access": d.get("access", r.get("access") or "link"), "expires_days": d.get("expires_days")})
    x("update reports set access=?, expires=? where id=?", (access, expires, rid))
    db.log(_dbcon, u["workspace_id"], u["id"], f"share link for report {rid} opens for {SHARE_ACCESS[access]}"
           + (f", until {texasday.day(expires)}" if expires else ", with no expiry"))
    return {"id": rid, "access": access, "expires": expires}


@app.delete("/api/reports/{rid}")
def report_revoke(request: Request, rid: int):
    """Revoke a share link: the memo's row and its HTML, markdown and PDF go, its copy's for the consultants too, and
    /r/{token} answers 404 from then on."""
    u = current(request); require(u, "admin", "analyst")
    r = q1("select * from reports where id=? and workspace_id=?", (rid, u["workspace_id"]))
    if not r:
        raise HTTPException(404, "no such report")
    if r.get("project_id"):
        project_for(u, int(r["project_id"]))
    _drop_memo(r)
    db.log(_dbcon, u["workspace_id"], u["id"], f"share link revoked: {r.get('title') or 'report ' + str(rid)}")
    return {"ok": True, "revoked": rid}


@app.get("/api/reports")
def reports(request: Request):
    u = current(request)
    # a presentation's own two hundred, however many newer memos of the scoring there are, and a consultant's, however
    # many are kept back
    cut = "" if present.ON or u["role"] == "external" else " limit 200"
    if u["role"] == "external":
        ids = _member_projects(u) or [-1]
        ph = ",".join("?" * len(ids))
        rows = q("select r.*, u.name as author from reports r left join users u on u.id=r.created_by left join sites t "
                 f"on t.id=r.site_id where r.workspace_id=? and (t.project_id in ({ph}) or r.project_id in ({ph})) "
                 f"order by r.created desc{cut}", (u["workspace_id"], *ids, *ids))
    else:
        rows = q("select r.*, u.name as author from reports r left join users u on u.id=r.created_by where "
                 f"r.workspace_id=? order by r.created desc{cut}", (u["workspace_id"],))
    kept = {}
    if u["role"] == "external":
        rows, on_file = guest.memos(rows), len(rows)
        if n := on_file - len(rows):
            kept["kept_back"] = {"deal": guest.DEAL, "memos": n}
    told = present.told_memos(rows)
    if n := len(rows) - len(told):
        kept["not_shown"] = n
    for r_ in rows:
        r_.pop("path")                                   # where it lies on the server is nobody's to read
    return {"reports": told[:200], "pdf": bool(CHROME), **kept}


@app.post("/api/reports")
async def report_create(request: Request):
    """The acquisition memo: every section, generated from the site page, kept
    as HTML under a share token, printed to PDF on request."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    county, apn = _s(d.get("county"), 60), _s(d.get("apn"), 80)
    if not county or not apn:
        raise HTTPException(400, "county and apn")
    t0 = now()
    target = target_from(u["workspace"], d)
    site_row = client_site(u, d.get("site_id"))
    site_id = site_row["id"] if site_row else None
    pid_ = client_project_id(u, d.get("project_id"))
    project = project_for(u, pid_) if pid_ else None
    if site_row and not project and site_row.get("project_id"):
        project = project_for(u, site_row["project_id"])
    if project and project.get("target_json") and not d.get("use"):
        target = db.loads(project["target_json"]) or target
    out = site_for(u, county, apn, target)
    # Written from a develop-and-sell-lots search: the memo leads with that score (readiness beside it).
    if d.get("strategy") == sts.STRATEGY and (out.get("strategy_scores") or {}).get(sts.STRATEGY, {}).get("score") is not None:
        out["strategy_context"] = sts.STRATEGY
    author = u.get("name") or u.get("email"); found = {k: d.get(k) for k in ("rank", "top_pct", "funnel")}
    # a saved site's memo is read by the consultants of the site's project: their copy, at the project's own target and
    # without the search that found the tract: what the client screens for is the client's own. (Written for another
    # project than the site's, or for none, it has no copy: it names that one, or stands on the workspace's target)
    theirs = None
    if site_row and project and project["id"] == site_row["project_id"]:
        of = db.loads(project.get("target_json")) or target_from(guest.workspace(u["workspace"]) or {}, {})
        theirs = _for_guests(out if of == target else site_for(u, county, apn, of), u["workspace_id"], project["id"])
        if "strategy_context" in out:
            theirs["strategy_context"] = out["strategy_context"]
    token, path = _kept_memo(*_tract_memo(out, u["workspace"], author, project, **found))
    guests = _kept_memo(*_tract_memo(theirs, u["workspace"], author, project))[0] if theirs else None
    title = f"{out['county']} County {apn} — {out['verdict']} {out['readiness'] or '—'}/100"
    if present.ON:
        title = f"{out['county']} County {apn} — {present.FACT_MEMO}"
    elif out.get("strategy_context"):
        title = f"{out['county']} County {apn} — develop and sell lots {out['strategy_scores'][sts.STRATEGY]['score']:.1f}/100"
    rid = x("insert into reports (workspace_id, site_id, county, apn, token, created_by, created, path, title, kind, "
            "guest_token) values (?,?,?,?,?,?,?,?,?,'site',?)",
            (u["workspace_id"], site_id, out["county"], apn, token, u["id"], now(), path, title, guests))
    apply_share(rid, d)
    if site_id:
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (site_id, u["id"], now(), "report", f"memo generated (report {rid})"))
    db.log(_dbcon, u["workspace_id"], u["id"], f"memo: {title}")
    return {"id": rid, "token": token, "url": f"/r/{token}", "title": title, "seconds": round(now() - t0, 1), "pdf": bool(CHROME)}


def _property_report(rec: dict, county: str, apn: str, more: bool) -> tuple[str, str]:
    """A tract's property report as HTML and Markdown (propertyreport.py). It is written of the public record alone, on
    the outline and the measured acreage where a person has had them made: nothing that the workspace has on file is
    in it."""
    geo = propertyreport.lay(rec, county, apn)
    with _index_lock:
        con = index_con().cursor()                         # (its own: no search waits for the neighbours' rows)
    with _report_lock:
        r = propertyreport.build(rec, county, apn, geo, (con, propertyreport.files_near(INDEX, rec)), more=more)
    return propertyreport.html(r), propertyreport.markdown(r)


@app.post("/api/reports/property")
async def property_report(request: Request):
    """The property report: a tract in plain words, measured from its own line, with the source of each figure, whom to
    call and what is not known. It holds no score, no price, no owner's name and nothing the workspace has on file, so
    that it can be handed to a developer, a buyer or a lender as it is. {short: true} leaves the full record off."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    if present.OILFIELD:                                   # (whose pages leave lots out: this report is about lots)
        raise HTTPException(409, f"the property report is {present.NOT_PART}")
    county, apn = _s(d.get("county"), 60), _s(d.get("apn"), 80)
    if not county or not apn:
        raise HTTPException(400, "county and apn")
    t0 = now(); site_row = client_site(u, d.get("site_id"))
    await run_in_threadpool(await_stores)
    rec = index_row(county, apn)
    if rec is None:
        raise HTTPException(404, f"no parcel {apn} in {county} County in the index{_listed_under(county, apn)[0]}")
    county = str(rec["parcel.county"])
    try:
        kept = await run_in_threadpool(_property_report, rec, county, apn, not d.get("short"))
    except ValueError as e:                                # (a tract without a position)
        raise HTTPException(400, str(e))
    token, path = _kept_memo(*kept)
    # the consultants of a saved site's project read the same text: there is nothing in it to keep from them
    guests = _kept_memo(*kept)[0] if site_row and site_row.get("project_id") else None
    title = f"{county} County {apn} — {present.FACT_REPORT if present.ON else 'property report'}"
    rid = x("insert into reports (workspace_id, site_id, county, apn, token, created_by, created, path, title, kind, "
            "guest_token) values (?,?,?,?,?,?,?,?,?,'property',?)",
            (u["workspace_id"], site_row["id"] if site_row else None, county, apn, token, u["id"], now(), path, title,
             guests))
    apply_share(rid, d)
    if site_row:
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)",
          (site_row["id"], u["id"], now(), "report", f"property report generated (report {rid})"))
    db.log(_dbcon, u["workspace_id"], u["id"], f"property report: {title}")
    return {"id": rid, "token": token, "url": f"/r/{token}", "title": title, "seconds": round(now() - t0, 1),
            "pdf": bool(CHROME)}


PACKET_SITES = 12                  # what a person actually reads in one sitting, and what a browser prints without dying


@app.post("/api/projects/{pid}/packet")
async def project_packet(request: Request, pid: int):
    """The packet: a project's sites bound into one document — a cover, a contents and each site's
    own memo in full, under a single share token with a PDF and a markdown twin. The pipeline memo
    is what the committee reads; the packet is what the client is sent."""
    u = current(request); require(u, "admin", "analyst"); p = project_for(u, pid); d = await body(request)
    t0 = now()
    p["target"] = db.loads(p.get("target_json")); target = p["target"] or target_from(u["workspace"], {})
    want = d.get("sites")
    rows = q("select * from sites where project_id=? order by "
             + ("county, apn, id" if present.ON else "readiness is null, readiness desc, id"), (pid,))
    if want is not None:
        ids = set(_ids(want, cap=PACKET_SITES, what="sites"))
        rows = [r_ for r_ in rows if r_["id"] in ids]
        if not rows:
            raise HTTPException(400, "none of those sites is in this project")
    else:
        rows = [r_ for r_ in rows if r_["stage"] in memo_mod.LIVE_STAGES]
    if not rows:
        raise HTTPException(400, "the project has no live site to put in a packet")
    if len(rows) > PACKET_SITES:
        raise HTTPException(400, f"a packet holds {PACKET_SITES} sites at most — name the ones to send")
    _assignees(rows)
    note = _s(d.get("note"), 600)
    author = u.get("name") or u.get("email")
    parts, theirs, missed = [], [], []                   # (theirs: of the copy for the project's consultants)
    for r_ in rows:
        r_["snapshot"] = db.loads(r_.pop("snapshot_json", None))
        try:
            pay = site_for(u, r_["county"], r_["apn"], target)
        except Exception:
            missed.append(f"{r_['county']} {r_['apn']}")        # a parcel no longer in the index is left out and said so
            continue
        r_["verdict"] = pay.get("verdict"); r_["readiness"] = pay.get("readiness")
        guests = _for_guests(pay, u["workspace_id"], pid)
        for bound, site, of in ((parts, r_, pay), (theirs, guest.reasons([dict(r_)])[0], guests)):
            html, md = _tract_memo(of, u["workspace"], author, p)
            bound.append({"site": site, "html": html, "md": md})
    if not parts:
        raise HTTPException(400, "no site in the packet is still in the index")
    fn = _funnel(u["workspace_id"], [pid])
    def packet(of: list) -> tuple[str, str]:
        return (memo_mod.packet_html(p, of, u["workspace"], author=author, funnel=fn, note=note, facts=present.ON),
                memo_mod.packet_markdown(p, of, u["workspace"], funnel=fn, note=note, facts=present.ON))
    token, path = _kept_memo(*packet(parts)); guests = _kept_memo(*packet(theirs))[0]
    sites_ = f"{len(parts)} site{'' if len(parts) == 1 else 's'}"
    title = (f"{p['name'][:120]} — {sites_} — {present.FACT_PACKET}" if present.ON
             else f"Packet: {p['name']} — {sites_}")
    rid = x("insert into reports (workspace_id, site_id, county, apn, token, created_by, created, path, title, project_id, "
            "kind, guest_token) values (?,?,?,?,?,?,?,?,?,?,'packet',?)",
            (u["workspace_id"], None, None, None, token, u["id"], now(), path, title[:200], pid, guests))
    apply_share(rid, d)
    for pt in parts:
        x("insert into site_events (site_id, user_id, at, kind, text) values (?,?,?,?,?)", (pt["site"]["id"], u["id"], now(), "report", f"packet sent (report {rid})"))
    db.log(_dbcon, u["workspace_id"], u["id"], f"packet: {p['name']} ({len(parts)} sites)")
    return {"id": rid, "token": token, "url": f"/r/{token}", "title": title, "sites": len(parts), "left_out": missed,
            "seconds": round(now() - t0, 1), "pdf": bool(CHROME)}


RESCORE_MOVE = 5.0


def criteria_again(project_id: int | None = None, workspace_id: int | None = None) -> int:
    """The live projects whose criteria an older reader took otherwise, read again before their tracts are scored at
    the target that the sentence sets: of one project, of a workspace, or all. The team is told of each once; where the
    sentence asks for the same, what the page says of it is renewed without a word. Answers how many were told."""
    where, args = ["p.archived=0 and p.criteria_text is not null and p.profile_json is not null"], []
    if project_id is not None:
        where.append("p.id=?"); args.append(project_id)
    if workspace_id is not None:
        where.append("p.workspace_id=?"); args.append(workspace_id)
    n = 0
    for r in q("select p.id, p.workspace_id, p.name, p.criteria_text, p.profile_json, p.use, w.default_use from "
               "projects p join workspaces w on w.id=p.workspace_id where " + " and ".join(where) + " order by p.id",
               tuple(args)):
        was, p = db.loads(r["profile_json"]) or {}, cr.parse(r["criteria_text"])
        line = cr.read_otherwise(was, p)
        _own_use(p, r["default_use"] if line and was.get("use_stated") else r["use"])
        if not line and all(was.get(k) == p[k] for k in ("understood", "ignored")):
            continue
        new = {"profile_json": json.dumps(p),
               **({"use": p["use"], "target_json": json.dumps(cr.target_of(p))} if line else {})}
        with _dblock:
            mine = _dbcon.execute(f"update projects set {', '.join(k + '=?' for k in new)} "
                                  "where id=? and profile_json=?",
                                  (*new.values(), r["id"], r["profile_json"])).rowcount
            _dbcon.commit()
        if mine and line:
            n += 1
            alert(r["workspace_id"], "search_read", f"The criteria of the project “{r['name']}” are read "
                  f"differently now: {line}. Its sites are held to that from now on", {"project_id": r["id"]})
    return n


def rescore_live(project_id: int | None = None, workspace_id: int | None = None) -> dict:
    """Every live pipeline site re-scored against its project's target with the
    verified answers, the measurement and the room's findings laid over the
    record; a verdict change or a move of five points or more becomes an alert
    and a site event. The monitor runs it every six hours over every workspace;
    the project page runs it for one project on demand. The room's papers that an
    older reader read, and the criteria that one took otherwise, are read again first."""
    papers = read_again(project_id, workspace_id); criteria_again(project_id, workspace_id)
    where = ["s.stage in (%s)" % ",".join("'%s'" % st for st in ("identified", "viewed", "contacted", "interested", "loi", "diligence"))]
    args: list = []
    if project_id is not None:
        where.append("s.project_id=?"); args.append(project_id)
    if workspace_id is not None:
        where.append("s.workspace_id=?"); args.append(workspace_id)
    n = n_alerts = gone = 0; moved_sites = []
    for s_ in q("select s.*, p.target_json, p.name as project from sites s left join projects p on p.id=s.project_id where " + " and ".join(where), tuple(args)):
        target = db.loads(s_.get("target_json")) or dict(rd.TARGETS["data_center"], use="data_center")
        rec = index_row(s_["county"], s_["apn"])
        if rec is None:
            # the county's file was built anew without this number: said once, where it was passed over without a word
            snap = db.loads(s_.get("snapshot_json")) or {}
            if _county_file(s_["county"]) and not snap.get("number_gone"):
                there, on = _listed_under(s_["county"], s_["apn"])
                text = (f"{s_['county']} {s_['apn']} in “{s_['project'] or 'saved sites'}”: no tract has this "
                        f"number any more{there}")
                x("insert into site_events (site_id, at, kind, text) values (?,?,?,?)",
                  (s_["id"], now(), "number_gone", text))
                x("update sites set snapshot_json=? where id=?", (json.dumps({**snap, "number_gone": True}), s_["id"]))
                alert(s_["workspace_id"], "number_gone", text, {"county": s_["county"], "apn": s_["apn"], "now": on},
                      site_id=s_["id"])
                gone += 1
            continue
        overlay(rec, s_["workspace_id"], rec["parcel.county"], s_["apn"])
        r = rd.readiness(rec, target); n += 1
        old_r, old_v = s_.get("readiness"), s_.get("verdict")
        snap = db.loads(s_.get("snapshot_json")) or {}; snap.pop("number_gone", None)
        # WHY it moved, measured against the fingerprints stored with the last
        # score: the record, the target, or us. See platform/portal/movement.py.
        att = movement.attribute(snap, rec, target)
        moved = (r["readiness"] is not None and old_r is not None and abs(r["readiness"] - old_r) >= RESCORE_MOVE) or (r["verdict"] != old_v)
        if not moved:
            # The fingerprint is stored even when nothing moved. Without this a
            # site that holds steady never gets one, and its first real move is
            # reported as FIRST_SEEN — unattributable forever.
            snap.update({"record_print": att["record_print"], "target_print": att["target_print"],
                         "record_values": att["record_values"]})
            x("update sites set snapshot_json=? where id=?", (json.dumps(snap), s_["id"]))
            continue
        why = movement.sentence(att)
        text = (f"{s_['county']} {s_['apn']} in “{s_['project'] or 'saved sites'}”: readiness {old_r if old_r is None else round(old_r)} → {round(r['readiness']) if r['readiness'] is not None else '—'}, {old_v} → {r['verdict']}"
                + (" — " + "; ".join(r["reasons"][:2]) if r["reasons"] else "")
                + f" · {why}")
        x("insert into site_events (site_id, at, kind, text) values (?,?,?,?)", (s_["id"], now(), "rescored", text))
        snap.update({"readiness": r["readiness"], "verdict": r["verdict"], "reasons": r["reasons"], "components": r["components"], "coverage": r["coverage"],
                     "highlights": r["facts"][:6], "penalties": r["penalties"][:4], "as_of": texasday.day(),
                     "record_print": att["record_print"], "target_print": att["target_print"], "record_values": att["record_values"]})
        x("update sites set readiness=?, verdict=?, updated=?, snapshot_json=? where id=?", (r["readiness"], r["verdict"], now(), json.dumps(snap), s_["id"]))
        alert(s_["workspace_id"], "site_changed", text, {"county": s_["county"], "apn": s_["apn"], "readiness": r["readiness"], "verdict": r["verdict"], "was": old_r, "was_verdict": old_v,
                                                         "cause": att["cause"], "why": att["why"], "basis": att["basis"], "changed_fields": att["fields"]}, site_id=s_["id"])
        n_alerts += 1; moved_sites.append({"id": s_["id"], "county": s_["county"], "apn": s_["apn"], "from": old_r, "to": r["readiness"], "verdict": r["verdict"], "was": old_v,
                                           "cause": att["cause"], "changed_fields": att["fields"]})
    return {"sites": n, "alerts": n_alerts, "moved": moved_sites, "gone": gone, "papers_read_again": papers}


@app.post("/api/projects/{pid}/rescore")
def project_rescore(request: Request, pid: int):
    """Re-score the project's live sites now — after a utility's or a district's answer
    lands, a document is read or a pass re-runs — rather than at the monitor's next
    six-hour pass. Answers with the sites read, the alerts raised and who moved, and how many
    stand under a number that the index no longer has (an alert of its own, once a site)."""
    u = current(request); require(u, "admin", "analyst"); p = project_for(u, pid)
    t0 = now()
    out = rescore_live(pid, u["workspace_id"])
    x("update projects set updated=? where id=?", (now(), pid))
    if out["alerts"]:
        db.log(_dbcon, u["workspace_id"], u["id"], f"{p['name']}: {out['sites']} site(s) re-scored, {out['alerts']} moved")
    return {**out, "seconds": round(now() - t0, 1)}


PROJECT_MEMO_PAYLOADS = 40


@app.post("/api/projects/{pid}/report")
async def project_report(request: Request, pid: int):
    """The pipeline memo: every site in a project on one page for the committee —
    the pipeline at a glance, each live site's verdict, reasons, offer, research
    plan and next action, the sites set aside with their reasons, the deadlines —
    kept as HTML and markdown under a share token, printed to PDF on request."""
    u = current(request); require(u, "admin", "analyst"); p = project_for(u, pid)
    _refused("memo")
    t0 = now()
    p["target"] = db.loads(p.get("target_json")); target = p["target"] or target_from(u["workspace"], {})
    rows = q("select * from sites where project_id=? order by case stage when 'closed' then 0 when 'diligence' then 1 when 'loi' then 2 when 'interested' then 3 "
             "when 'contacted' then 4 when 'viewed' then 5 when 'identified' then 6 else 7 end, readiness desc", (pid,))
    if not rows:
        raise HTTPException(400, "the project has no sites yet — add a search's Tier 1 list or import a parcel list")
    _assignees(rows)
    entries = []
    for i, s_ in enumerate(rows):
        s_["snapshot"] = db.loads(s_.pop("snapshot_json", None))
        pay = None
        if i < PROJECT_MEMO_PAYLOADS and s_["stage"] in memo_mod.LIVE_STAGES:
            try:
                pay = site_for(u, s_["county"], s_["apn"], target)
            except Exception:
                pay = None                                  # a parcel no longer in the index: the snapshot stands in, and the memo says so
        entries.append({"site": s_, "payload": pay})
    author = u.get("name") or u.get("email")
    fn = _funnel(u["workspace_id"], [pid])

    def pipeline(of: dict, sites: list, which: str = "") -> tuple[str, str]:
        tasks = q("select t.id, t.county, t.apn, t.kind, t.title, t.due_at, u.name as assignee from tasks t left join users u on u.id=t.assigned_to "
                  f"where t.done_at is null and t.site_id in (select id from sites where project_id=?){which} order by t.due_at is null, t.due_at limit 40", (pid,))
        for t_ in tasks:
            t_["overdue"] = bool(t_.get("due_at") and t_["due_at"] < texasday.midnight())
        return (memo_mod.project_html(of, sites, u["workspace"], author=author, tasks=tasks, funnel=fn),
                memo_mod.project_markdown(of, sites, u["workspace"], tasks=tasks, funnel=fn))
    token, path = _kept_memo(*pipeline(p, entries))
    theirs = [{"site": guest.reasons([dict(e["site"])])[0],
               "payload": e["payload"] and _for_guests(e["payload"], u["workspace_id"], pid)} for e in entries]
    guests = _kept_memo(*pipeline({**p, "kept_back": {"deal": guest.DEAL}}, theirs, " and t.offer_id is null"))[0]
    live = sum(1 for e in entries if e["site"]["stage"] in memo_mod.LIVE_STAGES)
    go = sum(1 for e in entries if e["site"]["stage"] in memo_mod.LIVE_STAGES and ((e["payload"] or {}).get("verdict") or e["site"].get("verdict")) == "LIKELY GO")
    title = f"{p['name']} — pipeline memo: {len(entries)} site{'s' if len(entries) != 1 else ''}, {live} live, {go} likely go"
    rid = x("insert into reports (workspace_id, site_id, county, apn, token, created_by, created, path, title, project_id, "
            "kind, guest_token) values (?,?,?,?,?,?,?,?,?,?,'pipeline',?)",
            (u["workspace_id"], None, None, None, token, u["id"], now(), path, title, pid, guests))
    apply_share(rid, await body(request))
    x("update projects set updated=? where id=?", (now(), pid))
    db.log(_dbcon, u["workspace_id"], u["id"], f"pipeline memo: {title}")
    return {"id": rid, "token": token, "url": f"/r/{token}", "title": title, "sites": len(entries), "live": live, "likely_go": go, "seconds": round(now() - t0, 1), "pdf": bool(CHROME)}


COMPARE_MEMO_SITES = 8


@app.post("/api/reports/compare")
async def compare_report(request: Request):
    """The comparison memo: the compare tray's sites — two to eight, from any project or
    none — on one page in the pipeline memo's form, scored against the workspace's
    target (or the use asked), with each site's stage where it is in a pipeline."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    _refused("memo")
    items = [(str(x.get("county") or "").strip(), str(x.get("apn") or "").strip()) for x in (d.get("sites") or []) if isinstance(x, dict)]
    items = [(c, a) for c, a in items if c and a][:COMPARE_MEMO_SITES]
    if len(items) < 2:
        raise HTTPException(400, "two to eight sites (county and apn each) to compare")
    t0 = now()
    target = target_from(u["workspace"], d)
    entries = []
    for county, apn in items:
        try:
            pay = site_for(u, county, apn, target)
        except HTTPException:
            continue
        pipes = [x_ for x_ in (pay.get("pipeline") or []) if x_.get("stage")]
        pipe = max(pipes, key=lambda x_: db.STAGES.index(x_["stage"]) if x_["stage"] in db.STAGES else -1) if pipes else {}   # a site in two pipelines: its furthest stage
        row = {"county": pay["county"], "apn": apn, "stage": pipe.get("stage") or "compared", "stage_reason": pipe.get("stage_reason"),
               "acres": (pay.get("overview") or {}).get("acres"), "readiness": pay.get("readiness"), "verdict": pay.get("verdict"), "snapshot": {}}
        entries.append({"site": row, "payload": pay})
    if len(entries) < 2:
        raise HTTPException(400, "fewer than two of those sites are in the index")
    named = ", ".join(e["site"]["county"] + " " + e["site"]["apn"] for e in entries)
    project = {"name": "Comparison — " + named, "criteria_text": d.get("text") or "", "target": target}
    author = u.get("name") or u.get("email")
    html = memo_mod.project_html(project, entries, u["workspace"], author=author, tasks=None, kind="comparison")
    md = memo_mod.project_markdown(project, entries, u["workspace"], tasks=None, kind="comparison")
    token = secrets.token_urlsafe(12)
    os.makedirs(REPORTS_DIR, exist_ok=True)
    path = os.path.join(REPORTS_DIR, f"{token}.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    with open(path[:-5] + ".md", "w", encoding="utf-8") as fh:
        fh.write(md)
    go = sum(1 for e in entries if e["payload"].get("verdict") == "LIKELY GO")
    title = f"Comparison memo: {len(entries)} sites, {go} likely go — " + named
    rid = x("insert into reports (workspace_id, site_id, county, apn, token, created_by, created, path, title, project_id, kind) values (?,?,?,?,?,?,?,?,?,?,'comparison')",
            (u["workspace_id"], None, None, None, token, u["id"], now(), path, title[:200], None))
    apply_share(rid, d)
    db.log(_dbcon, u["workspace_id"], u["id"], f"comparison memo: {len(entries)} sites")
    return {"id": rid, "token": token, "url": f"/r/{token}", "title": title, "sites": len(entries), "likely_go": go, "stages": [e["site"]["stage"] for e in entries],
            "seconds": round(now() - t0, 1), "pdf": bool(CHROME)}


# What the platform actually knows about a county: one row per read, the share of the county's
# parcels the pass stamped, and whether a blank means "the pass did not run" or "it ran and found
# nothing in range". A pass that writes a `_checked_m` (or `_checked`) marker answers the first
# question outright; the others are read from the value itself and say so.
COVERAGE_GROUPS = [
    ("Flood zones", "FEMA NFHL", ["parcel.sfha_fraction", "parcel.floodway_fraction"], "value"),
    ("Terrain", "USGS 3DEP", ["parcel.dem_slope_pct", "parcel.elev_m"], "value"),
    ("Transmission", "HIFLD lines", ["parcel.grid_hv_m", "parcel.grid_line_m"], "value"),
    ("Buildings", "Overture footprints", ["parcel.bldg_checked_m"], "ran"),
    ("Wetlands", "USFWS NWI", ["parcel.wetland_checked_m"], "ran"),
    ("Roads", "TxDOT roadway inventory", ["parcel.road_checked_m"], "ran"),
    ("Streams", "USGS NHD", ["parcel.stream_checked_m"], "ran"),
    ("Fiber", "FCC Form 477 (June 2021)", ["parcel.fiber_checked_m"], "ran"),
    ("Power plants", "EIA-860", ["parcel.plant_checked_m"], "ran"),
    ("Environmental sites", "TCEQ registry", ["parcel.env_checked_m"], "ran"),
    ("Traffic counts", "TxDOT stations", ["parcel.aadt_checked_m"], "ran"),
    ("Drive time", "OpenStreetMap routing", ["parcel.drive_checked"], "ran"),
    ("Tenure", "older StratMap rolls", ["ownership.tenure_checked"], "ran"),
    ("Exemptions and open-space", "the district's own roll", ["parcel.taxroll_asof"], "ran"),
    ("Land cover", "NLCD 2021", ["parcel.tree_pct", "parcel.developed_pct"], "value"),
    ("Wildfire fuels", "LANDFIRE LF2024", ["parcel.fuel_model"], "value"),
    ("Water and sewer CCN", "TWDB / PUC", ["parcel.water_ccn", "parcel.sewer_ccn"], "value"),
    ("Schools", "TEA ratings", ["parcel.school_district"], "value"),
]
_coverage_cache: dict = {}


def county_coverage(county: str) -> dict:
    """One county's stamped coverage, read from its own Parquet file: the parcels, each read's
    share, and the terrain resolution the county carries. Cached until the index is rebuilt."""
    path = os.path.join(INDEX, f"{county}.parquet")
    if not os.path.exists(path):
        raise HTTPException(404, f"{county} is not in the index")
    key = (county, os.path.getmtime(path))
    hit = _coverage_cache.get(county)
    if hit and hit["key"] == key:
        return hit["out"]
    con = index_con()
    have = {r[0] for r in con.execute(f"describe select * from read_parquet('{path}')").fetchall()}
    sel, groups = ["count(*) as n"], []
    for i, (label, source, fields, kind) in enumerate(COVERAGE_GROUPS):
        cols = [f for f in fields if f in have]
        if not cols:
            continue
        any_ = " or ".join(f'"{c}" is not null' for c in cols)          # stamped = any of the group's fields carries a value
        sel.append(f"sum(case when {any_} then 1 else 0 end) as g{i}")
        groups.append((i, label, source, cols, kind))
    res = (con.execute(f"select {', '.join(sel)} from read_parquet('{path}')").fetchone() or ())
    cols_ = [d[0] for d in (con.description or [])]
    row = dict(zip(cols_, res))
    n = int(row.get("n") or 0)
    out_rows = []
    for i, label, source, cols, kind in groups:
        stamped = min(int(row.get(f"g{i}") or 0), n)
        out_rows.append({"label": label, "source": source, "fields": cols, "stamped": stamped, "share": round(stamped / n, 4) if n else None,
                         "means": "the pass ran on this parcel" if kind == "ran" else "the read found something to write",
                         "blank": "the pass has not run here" if kind == "ran" else "the pass did not run, or ran and found nothing in range — this read cannot tell the two apart"})
    dem = con.execute(f'select cast("parcel.dem_res_m" as varchar) as r, count(*) as n from read_parquet(\'{path}\') where "parcel.dem_res_m" is not null group by 1 order by 2 desc').fetchall() if "parcel.dem_res_m" in have else []
    meta = {}
    try:
        with open(os.path.join(INDEX, ".meta.json"), encoding="utf-8") as fh:
            meta = (json.load(fh).get("counties") or {}).get(county) or {}
    except (OSError, ValueError):
        meta = {}
    out = {"county": county, "parcels": n, "indexed": meta.get("indexed"), "reads": out_rows,
           "terrain_res_m": [{"metres": r[0], "parcels": r[1]} for r in dem],
           "note": "Every figure is the share of this county's parcels the read stamped, from the index itself. A read at 0% is one this county is missing, not one that found nothing."}
    _coverage_cache[county] = {"key": key, "out": out}
    if len(_coverage_cache) > 40:
        _coverage_cache.pop(next(iter(_coverage_cache)))
    return out


COUNTY_BANDS = ((10, 100), (100, 200), (200, 400), (400, 1000), (1000, None))


def county_facts(county: str) -> dict:
    """The county read as a county, not as a list of parcels: what land there is by size band,
    what the roll says about it, and what the grid is doing there. One scan of the county's own
    Parquet file; every figure is the index's own, and a figure the passes never stamped is null
    rather than guessed."""
    path = os.path.join(INDEX, f"{county}.parquet")
    if not os.path.exists(path):
        raise HTTPException(404, f"{county} is not in the index")
    bands = ", ".join(
        f'sum(case when "parcel.gross_acres" >= {lo}' + (f' and "parcel.gross_acres" < {hi}' if hi else "") + f' then 1 else 0 end) as b{i}'
        for i, (lo, hi) in enumerate(COUNTY_BANDS))
    row = index_con().execute(
        f'select count(*) as n, {bands}, '
        f'median(case when "parcel.gross_acres" >= 10 then "parcel.gross_acres" end) as acres_median, '
        f'max("parcel.gross_acres") as acres_max, '
        f'median(case when "parcel.gross_acres" >= 10 then "parcel.land_value" / nullif("parcel.gross_acres", 0) end) as lv_acre, '
        f'sum(case when "parcel.grid_hv_m" < 4828 and "parcel.grid_hv_kv" >= 345 then 1 else 0 end) as hv345_3mi, '
        f'sum(case when "parcel.grid_hv_m" < 4828 then 1 else 0 end) as hv_3mi, '
        f'max("parcel.ercot_queue_mw") as queue_mw, max("parcel.ercot_queue_ia_mw") as queue_ia_mw, max("parcel.grid_upgrade") as grid_upgrade, '
        f'sum(case when "parcel.special_appraisal" is not null and "parcel.special_appraisal" not in (\'\', \'NONE\') then 1 else 0 end) as ag, '
        f'sum(case when "parcel.homestead" then 1 else 0 end) as homestead, '
        f'sum(case when "ownership.tenure_min_years" >= 7 then 1 else 0 end) as held7, '
        f'max("parcel.county_growth_5yr_pct") as growth_5yr_pct, max("parcel.county_pop_2024") as pop_2024, max("parcel.county_permits_per_1k") as permits_per_1k '
        f"from read_parquet('{path}')").fetchone() or ()
    cols = [d[0] for d in (index_con().description or [])]
    r = dict(zip(cols, row))
    n = int(r.get("n") or 0)
    share = lambda k: (round(int(r.get(k) or 0) / n, 4) if n else None)
    num = lambda k, d=1: (round(float(r[k]), d) if r.get(k) is not None else None)
    return {"county": county, "parcels": n,
            "bands": [{"from": lo, "to": hi, "parcels": int(r.get(f"b{i}") or 0)} for i, (lo, hi) in enumerate(COUNTY_BANDS)],
            "acres_median_10plus": num("acres_median"), "acres_max": num("acres_max"),
            "land_value_per_acre_median": (round(float(r["lv_acre"])) if r.get("lv_acre") is not None else None),
            "hv345_within_3mi": int(r.get("hv345_3mi") or 0), "hv_within_3mi": int(r.get("hv_3mi") or 0),
            "queue_mw": num("queue_mw", 0), "queue_signed_mw": num("queue_ia_mw", 0), "grid_upgrade": r.get("grid_upgrade"),
            "special_appraisal_share": share("ag"), "homestead_share": share("homestead"), "held_7yr_share": share("held7"),
            "growth_5yr_pct": num("growth_5yr_pct"), "pop_2024": (int(r["pop_2024"]) if r.get("pop_2024") is not None else None),
            "permits_per_1k": num("permits_per_1k", 2)}


PWS_PATH = os.path.join(ROOT, "data", "pws", "pws.json")
DEBT_PATH = os.path.join(ROOT, "data", "debt", "debt.json")
SPILLS_PATH = os.path.join(ROOT, "data", "spills", "spills.json")
_PWS_CACHE: dict | None = None
_DEBT_CACHE: dict | None = None
_SPILLS_CACHE: dict | None = None


def spill_facts(county: str) -> dict | None:
    """How often TCEQ's emergency responders were called out in this county.

    A COUNTY RATE, never a distance. TCEQ publishes these incidents with a
    county and a ZIP and no coordinate, so there is no honest way to say one
    happened near a given tract — and a ZIP centroid would put every release in
    a ZIP at one invented point. The parcel-level environmental facts stay
    where they are: registry distances and facility compliance histories.
    """
    global _SPILLS_CACHE
    if _SPILLS_CACHE is None:
        try:
            with open(SPILLS_PATH, encoding="utf-8") as fh:
                _SPILLS_CACHE = json.load(fh)
        except (OSError, json.JSONDecodeError):
            _SPILLS_CACHE = {}
    return (_SPILLS_CACHE or {}).get(county) or (_SPILLS_CACHE or {}).get(county.title())


def debt_facts(county: str) -> dict | None:
    """What the county government owes, fiscal 2025, or None.

    Only `tax_supported` is pledged against the ad valorem taxing power — the
    part a landowner there stands behind. `revenue_supported` is repaid from
    project receipts or by a private borrower and includes whatever toll or
    finance corporation the Bond Review Board folds into the county's record;
    see build_debt.py. The two are printed apart and never summed.
    """
    global _DEBT_CACHE
    if _DEBT_CACHE is None:
        try:
            with open(DEBT_PATH, encoding="utf-8") as fh:
                _DEBT_CACHE = json.load(fh)
        except (OSError, json.JSONDecodeError):
            _DEBT_CACHE = {}
    return (_DEBT_CACHE or {}).get(county) or (_DEBT_CACHE or {}).get(county.title())


def pws_facts(county: str) -> dict | None:
    """How the public water systems serving one county are performing, or None.

    Read from data/pws/pws.json once and held, because it is 318 KB of counts
    that never change between builds and the brief asks for one county of it.

    NOTHING HERE IS JOINED TO A PARCEL. SDWIS keys on its own system ids and the
    parcel keys on a PUC certificate holder; the two registries share no key, so
    this is a county fact and is printed as one. See build_pws.py's join_note.
    """
    global _PWS_CACHE
    if _PWS_CACHE is None:
        try:
            with open(PWS_PATH, encoding="utf-8") as fh:
                _PWS_CACHE = json.load(fh)
        except (OSError, json.JSONDecodeError):
            _PWS_CACHE = {}
    return (_PWS_CACHE or {}).get(county) or (_PWS_CACHE or {}).get(county.title())


def county_rules_fingerprint(county: str) -> dict:
    """What the platform currently knows of one county's own rules, in a form two passes can compare:
    the standing, the lot minimums, and how many of its cited nodes are verified. A change here is a
    county answering a question that has been open — the thing every holder of land there wants told."""
    rules = _county_rules(county) or {}
    lot = sorted(((r_.get("water_source") or "", (r_.get("min_lot_acres") or {}).get("value"),
                   ((r_.get("min_lot_acres") or {}).get("provenance") or {}).get("source_type") or "")
                  for r_ in (rules.get("lot_size_rules") or [])), key=lambda t: t[0])
    # the groundwater districts' minimum tracts for a new lot's well: in the print only where the record holds one, since
    # a key more in every county's would tell all their followers of a change that nobody made
    wells = [(w["district"], w["acres"], w["aquifer"] or "") for w in landspec.well_minimums(rules)]
    # the minimums as a follower is told them: a water source whose figure hangs on where the tract lies, by its range
    said = []
    for water in dict.fromkeys(w for w, v, _ in lot if v is not None):
        of, name = [v for w, v, _ in lot if w == water and v is not None], water.replace("_", " ")
        by_place = any(landspec.rule_place(r_) for r_ in rules.get("lot_size_rules") or [] if r_.get("water_source") == water)
        said += ([f"{name} {min(of):g} to {max(of):g} acres by where the tract lies"] if by_place and len(set(of)) > 1
                 else [f"{name} {v} acres" for v in of])
    gates = _gates(county)
    ok = sum(1 for g in gates if (g.get("status") or "") == "VERIFIED")
    seen = {"s": county_rules_flag(county), "l": lot, "n": len(gates), "v": ok, **({"w": wells} if wells else {})}
    return {"standing": county_rules_flag(county), "lot": lot, "said": said, "wells": wells, "nodes": len(gates), "verified": ok,
            "print": json.dumps(seen, sort_keys=True)}


def county_rules_flag(county: str) -> str:
    """"own", "floor" or "none" for one county, from the cached rule file alone — no gate walk, so it
    is cheap enough to stamp on every row of a two-hundred-county roll-up."""
    rules = _county_rules(county)
    if not rules:
        return "none"
    lot = rules.get("lot_size_rules") or []
    if not lot:
        return "none"
    if any(((r_.get("min_lot_acres") or {}).get("provenance") or {}).get("source_type") not in (None, "state_rule")
           for r_ in lot):
        return "own"
    # TWO KINDS OF FLOOR, AND THE DIFFERENCE IS THE WHOLE POINT. "floor" means
    # somebody read this county's instruments and found nothing above 30 TAC
    # 285.4 — Tyler is not an OSSF authorized agent at all; Brown's 2023 order
    # was read and its more-stringent section contains no lot size; Kinney's 141
    # pages do not carry the figure. "assumed" means nobody has looked, and the
    # statute is standing in for a rule that may not resemble it. Sutton sat in
    # the second group at one acre until its own regulations turned out to say
    # TEN, so the two must never render the same.
    return "assumed" if any(
        ((r_.get("min_lot_acres") or {}).get("provenance") or {}).get("floor_basis") == "assumed"
        for r_ in lot) else "floor"


def county_rules_standing(county: str) -> dict:
    """How well the platform knows this county's own rules, as opposed to the state's. The engine
    scores a state-floor county and a county read from its own order alike; a buyer choosing between
    them should be able to see which is which, so this says it plainly."""
    rules = _county_rules(county)
    if not rules:
        return {"encoded": False, "standing": "not encoded",
                "note": "No rule set for this county: the engine reads the statutory floors and says so on every parcel here."}
    lot = []
    floor_only, assumed = True, False
    for r_ in (rules.get("lot_size_rules") or []):
        m = r_.get("min_lot_acres") or {}
        pv = m.get("provenance") or {}
        lot.append({"water": r_.get("water_source"), "sewer": r_.get("sewer_source"),
                    "acres": m.get("value"), "measured_on": r_.get("measured_on") or "gross", "place": landspec.rule_place(r_),
                    "source_type": pv.get("source_type"), "as_of": landspec.read_on(pv)})
        if pv.get("source_type") not in (None, "state_rule"):
            floor_only = False
        if pv.get("floor_basis") == "assumed":
            assumed = True
    gates = _gates(county)
    ok = sum(1 for g in gates if (g.get("status") or "") == "VERIFIED")
    read = ((rules.get("platting") or {}).get("county_instrument_read") or {}).get("value")
    # A THIRD STATE BETWEEN "ASSUMED" AND "CHECKED". Somebody has now looked at
    # these counties, found a live OSSF programme or an adoption in motion, and
    # failed to recover the number. That is worse than a checked floor — a live
    # local programme is exactly where a stricter figure lives — and better than
    # an untouched one, because the search itself is evidence about where to
    # look next. Rendering it as "ASSUMED" throws away the search; rendering it
    # as "checked" would claim a finding nobody made.
    rec = rules.get("county_rule_recovery") or {}
    outstanding = str(rec.get("status") or "") in ("RECORDS_REQUIRED", "PARTIAL")
    # THE STANDING IS THE WORST ROW, NOT THE BEST. A county can hold a mix: two
    # rows still standing on the assumed floor and a third read from a report.
    # `floor_only` goes False on the first non-floor row, so testing it first
    # would have Aransas — whose well-and-septic row is still an assumption —
    # announce "the county's own order" on the strength of a public-sewer row
    # that bulk scoring never reaches, because bulk scoring assumes a well.
    # Any row still assumed is what the reader needs to hear about.
    standing = ("the state floor, its own rules SOUGHT AND NOT RECOVERED" if outstanding else
                ("some rows the county's own, some the state floor ASSUMED" if not floor_only
                 else "the state floor, ASSUMED") if assumed else
                "the county's own order" if not floor_only else "the state floor, checked")
    return {"encoded": True, "standing": standing, "floor_only": floor_only,
            "floor_assumed": bool(assumed),
            "recovery_status": rec.get("status"),
            "documents_required": list(rec.get("documents_required") or []),
            "county_instrument_read": (True if read is None and not floor_only else bool(read)),
            "lot_rules": lot, "well_minimums": landspec.well_minimums(rules),
            "cited_nodes": len(gates), "verified_nodes": ok,
            "confidence": round(ok / len(gates), 2) if gates else None,
            "note": ("Read from this county's own instrument, so the minimum is the county's own figure."
                     if not floor_only else
                     "NOBODY HAS READ THIS COUNTY'S RULES. The figures are 30 TAC 285.4's statewide "
                     "minimum standing in for a county rule that has not been looked for. A county may "
                     "raise that floor and may not go below it, so these are LOWER bounds on the "
                     "minimum and any lot yield taken from them is an UPPER bound — Sutton sat here at "
                     "one acre until its own regulations turned out to require ten. Treat a yield here "
                     "as a ceiling, not an estimate."
                     if assumed and not outstanding else
                     "THIS COUNTY'S RULES WERE SOUGHT AND THE NUMBER WAS NOT RECOVERED. A live local "
                     "programme or an adoption in motion was found, so a stricter county figure is more "
                     "likely here than in a county nobody has examined — and the figures below are still "
                     "only 30 TAC 285.4's floor, so every lot yield from them is an UPPER bound. What is "
                     "outstanding is named in documents_required, not left as a shrug."
                     if outstanding else
                     "This county's instruments were read and set nothing above the statewide floor of "
                     "30 TAC 285.4, so the state's figure is the county's figure. That is a finding, "
                     "not an assumption.")}


@app.get("/api/coverage")
def coverage(request: Request, county: str | None = None):
    """What Acre knows, county by county: with `county=`, that county's reads and their shares;
    without it, the counties the index holds with their parcel counts and index dates."""
    u = current(request); require(u, "admin", "analyst", "viewer")
    if not county:
        try:
            with open(os.path.join(INDEX, ".meta.json"), encoding="utf-8") as fh:
                done = json.load(fh).get("counties") or {}
        except (OSError, ValueError):
            done = {}
        rows = sorted(({"county": k, "parcels": v.get("rows", 0), "indexed": v.get("indexed")} for k, v in done.items()), key=lambda r: r["county"])
        return {"counties": rows, "reads": [{"label": g[0], "source": g[1]} for g in COVERAGE_GROUPS]}
    name = str(county).strip()          # not truncated: a name that is too long is not a county's, it is a mistake
    if not re.fullmatch(r"[A-Za-z .'-]{2,40}", name):
        raise HTTPException(400, "county is a Texas county's name")
    with _index_lock:
        out = county_coverage(name)
    out["rules"] = county_rules_standing(name)
    return out


SHORTLIST_MEMO_SITES = 25          # Tier 1's own size: the shortlist is what the screen put at the top


@app.post("/api/reports/search")
async def search_report(request: Request):
    """The shortlist memo: a search's Tier 1 on one page for whoever asked for it —
    the funnel that produced it, the ask as the parser read it, each site's score,
    verdict and reasons, and the stage where the workspace already holds one. The
    figures are the screen's own, not a parcel opened one at a time; the footer
    says so, and every site links to its own page."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    _refused("memo")
    text = _s(d.get("text"))
    if not text:
        raise HTTPException(400, "say what you are trying to find")
    t0 = now()
    ov = scenario_overrides(d.get("overrides")); ar = search_area(d.get("area"))
    f = run_search(text, u["workspace"], limit=_limit(d.get("limit"), SEARCH_LIMIT), overrides=ov or None, area=ar)
    mark_pipeline(u, f)
    rows = (f.get("tier1") or [])[:SHORTLIST_MEMO_SITES]
    if not rows:
        raise HTTPException(400, "that ask put nothing in Tier 1 — there is no shortlist to send")
    entries = []
    for r_ in rows:
        pay = {"readiness": r_.get("readiness"), "verdict": r_.get("verdict"), "overview": {"acres": r_.get("acres")},
               "analysis": list(r_.get("highlights") or [])[:2], "reasons": list(r_.get("reasons") or [])[:3]}
        site = {"county": r_["county"], "apn": r_["apn"], "acres": r_.get("acres"), "readiness": r_.get("readiness"), "verdict": r_.get("verdict"),
                "stage": r_.get("stage") or "shortlist", "stage_reason": (f"in {r_['project']}" if r_.get("project") else None), "snapshot": {}}
        entries.append({"site": site, "payload": pay})
    p_ = f["profile"]
    lead = [f"{f['analysed']:,} Texas parcels analysed; {f['matched']:,} met the hard requirements; {f['qualified']:,} qualified; the {len(entries)} below are Tier 1.",
            "The ask was read as: " + "; ".join(p_.get("understood") or ["no screen read"]) + "."]
    if p_.get("ignored"):
        lead.append("Not read (no stamped layer answers it, or it may mean more than one thing): "
                    + ", ".join(p_["ignored"]) + ".")
    if f.get("in_pipeline"):
        lead.append(f"{f['in_pipeline']} of the results are already in one of this workspace's pipelines, at the stage the table names.")
    project = {"name": "Shortlist — " + text[:80], "criteria_text": text, "target": f.get("target"), "lead_lines": lead}
    author = u.get("name") or u.get("email")
    html = memo_mod.project_html(project, entries, u["workspace"], author=author, tasks=None, kind="shortlist")
    md = memo_mod.project_markdown(project, entries, u["workspace"], tasks=None, kind="shortlist")
    token = secrets.token_urlsafe(12)
    os.makedirs(REPORTS_DIR, exist_ok=True)
    path = os.path.join(REPORTS_DIR, f"{token}.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    with open(path[:-5] + ".md", "w", encoding="utf-8") as fh:
        fh.write(md)
    go = sum(1 for e in entries if (e["payload"].get("verdict") == "LIKELY GO"))
    title = f"Shortlist memo: {len(entries)} sites, {go} likely go — {text[:110]}"
    rid = x("insert into reports (workspace_id, site_id, county, apn, token, created_by, created, path, title, project_id, kind) values (?,?,?,?,?,?,?,?,?,?,'shortlist')",
            (u["workspace_id"], None, None, None, token, u["id"], now(), path, title[:200], None))
    apply_share(rid, d)
    db.log(_dbcon, u["workspace_id"], u["id"], f"shortlist memo: {len(entries)} sites — {text[:80]}")
    return {"id": rid, "token": token, "url": f"/r/{token}", "title": title, "sites": len(entries), "likely_go": go,
            "analysed": f["analysed"], "matched": f["matched"], "qualified": f["qualified"], "seconds": round(now() - t0, 1), "pdf": bool(CHROME)}


@app.post("/api/reports/county")
async def county_report(request: Request):
    """The county brief: one county read as a county — the land by size band, what an ask (if one
    is given) finds there, the grid, the roll, the county's own encoded rules and which of Acre's
    reads have run — under the same share token, PDF and markdown as every other memo."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    name = str(d.get("county") or "").strip()
    if not re.fullmatch(r"[A-Za-z .'-]{2,40}", name):
        raise HTTPException(400, "county is a Texas county's name")
    t0 = now()
    with _index_lock:
        facts = county_facts(name)
        cov = county_coverage(name)
    text = _s(d.get("text"))
    ov, ar = (scenario_overrides(d.get("overrides")), search_area(d.get("area"))) if text else (None, None)
    ask: dict | None = None
    if text:
        p_ = cr.parse(text)
        if not p_.get("use_stated"):
            p_["use"] = u["workspace"].get("default_use") or "data_center"
        for k, v in (ov or {}).items():
            p_[k] = v
        if ar:
            cr.inside(p_, ar)
        p_["counties"] = [name]
        with _index_lock:
            w = cr.by_county(p_, index_con(), index_dir=INDEX)
        here = next((c_ for c_ in w["counties"] if c_["county"].lower() == name.lower()), None)
        ask = dict(here or {"county": name, "matched": 0})
    brief = {"facts": facts, "coverage": cov, "gates": _gates(name), "ask": ask, "text": asked_as(text, ar, ov),
             "rules": county_rules_standing(name), "water": pws_facts(name),
             "debt": debt_facts(name), "spills": spill_facts(name)}
    author = u.get("name") or u.get("email")
    html = memo_mod.county_html(brief, u["workspace"], author=author)
    md = memo_mod.county_markdown(brief, u["workspace"])
    token = secrets.token_urlsafe(12)
    os.makedirs(REPORTS_DIR, exist_ok=True)
    path = os.path.join(REPORTS_DIR, f"{token}.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    with open(path[:-5] + ".md", "w", encoding="utf-8") as fh:
        fh.write(md)
    meet = f", {ask['matched']:,} meet the ask" if ask else ""
    title = (f"{name} County — {facts['parcels']:,} parcels{meet} — {present.FACT_BRIEF}" if present.ON
             else f"County brief: {name} — {facts['parcels']:,} parcels{meet}")
    rid = x("insert into reports (workspace_id, site_id, county, apn, token, created_by, created, path, title, project_id, kind) values (?,?,?,?,?,?,?,?,?,?,'county')",
            (u["workspace_id"], None, None, None, token, u["id"], now(), path, title[:200], None))
    apply_share(rid, d)
    db.log(_dbcon, u["workspace_id"], u["id"], f"county brief: {name}")
    return {"id": rid, "token": token, "url": f"/r/{token}", "title": title, "county": name, "parcels": facts["parcels"],
            "matched": (ask or {}).get("matched"), "gates": len(brief["gates"]), "seconds": round(now() - t0, 1), "pdf": bool(CHROME)}


COMPARE_COUNTIES_MAX = 4


@app.post("/api/reports/counties")
async def counties_report(request: Request):
    """Two to four counties side by side on the rows the brief carries — the land by size, what an
    ask (if one is given, with the map area and the what-if of the search it was) finds in each, the grid,
    the roll, the rules each county has encoded and what Acre knows there — so a shortlist of counties can be
    settled on one page."""
    u = current(request); require(u, "admin", "analyst"); d = await body(request)
    names = d.get("counties")
    if not isinstance(names, list) or not 2 <= len(names) <= COMPARE_COUNTIES_MAX:
        raise HTTPException(400, f"name two to {COMPARE_COUNTIES_MAX} counties to compare")
    want = []
    for raw in names:
        nm = str(raw or "").strip()
        if not re.fullmatch(r"[A-Za-z .'-]{2,40}", nm):
            raise HTTPException(400, "each county is a Texas county's name")
        if nm.lower() in {w.lower() for w in want}:
            raise HTTPException(400, "name each county once")
        want.append(nm)
    t0 = now()
    text = _s(d.get("text"))
    ov, ar = (scenario_overrides(d.get("overrides")), search_area(d.get("area"))) if text else (None, None)
    asks: dict = {}
    if text:
        p_ = cr.parse(text)
        if not p_.get("use_stated"):
            p_["use"] = u["workspace"].get("default_use") or "data_center"
        for k, v in (ov or {}).items():
            p_[k] = v
        if ar:
            cr.inside(p_, ar)
        p_["counties"] = list(want)
        with _index_lock:
            w = cr.by_county(p_, index_con(), index_dir=INDEX)
        asks = {c_["county"].lower(): c_ for c_ in w["counties"]}
    cols = []
    with _index_lock:
        for nm in want:
            facts = county_facts(nm)                     # a county not in the index is a 404 here as everywhere
            cols.append({"county": nm, "facts": facts, "coverage": county_coverage(nm), "gates": _gates(nm),
                         "ask": dict(asks.get(nm.lower()) or {"county": nm, "matched": 0}) if text else None})
    cmp_ = {"columns": cols, "text": asked_as(text, ar, ov)}
    author = u.get("name") or u.get("email")
    html = memo_mod.counties_html(cmp_, u["workspace"], author=author)
    md = memo_mod.counties_markdown(cmp_, u["workspace"])
    token = secrets.token_urlsafe(12)
    os.makedirs(REPORTS_DIR, exist_ok=True)
    path = os.path.join(REPORTS_DIR, f"{token}.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    with open(path[:-5] + ".md", "w", encoding="utf-8") as fh:
        fh.write(md)
    meet = f" — {sum((c_['ask'] or {}).get('matched') or 0 for c_ in cols):,} meet the ask" if text else ""
    title = (f"{', '.join(want)[:150]}{meet} — {present.FACT_COUNTIES}" if present.ON
             else f"Counties compared: {', '.join(want)}{meet}")
    rid = x("insert into reports (workspace_id, site_id, county, apn, token, created_by, created, path, title, project_id, kind) values (?,?,?,?,?,?,?,?,?,?,'counties')",
            (u["workspace_id"], None, None, None, token, u["id"], now(), path, title[:200], None))
    apply_share(rid, d)
    db.log(_dbcon, u["workspace_id"], u["id"], "counties compared: " + ", ".join(want))
    return {"id": rid, "token": token, "url": f"/r/{token}", "title": title, "counties": want,
            "matched": {c_["county"]: (c_["ask"] or {}).get("matched") for c_ in cols} if text else None,
            "seconds": round(now() - t0, 1), "pdf": bool(CHROME)}


@app.get("/r/{token}.pdf")
def report_pdf(request: Request, token: str):
    r = shared_report(request, token)
    if not os.path.exists(r["path"]):
        raise HTTPException(404, "no such report")
    if not CHROME:
        raise HTTPException(501, "no headless browser on this host — the share link prints from the browser")
    pdf = r["path"][:-5] + ".pdf"
    if not os.path.exists(pdf) or os.path.getmtime(pdf) < os.path.getmtime(r["path"]):
        # the container trade-off: Chromium's own sandbox needs user namespaces; ACRE_CHROME_SANDBOX=1 keeps it where the host allows
        flags = ["--headless=new", "--disable-gpu", "--no-pdf-header-footer"] + ([] if os.environ.get("ACRE_CHROME_SANDBOX") == "1" else ["--no-sandbox"])
        subprocess.run([CHROME, *flags, f"--print-to-pdf={pdf}", "file://" + r["path"]], check=False, timeout=120, capture_output=True)
        if not os.path.exists(pdf):
            raise HTTPException(500, "the browser did not produce a PDF")
    with open(pdf, "rb") as fh:
        name = f"{'property-report' if r.get('kind') == 'property' else 'acre-memo'}-{r['county']}-{r['apn']}"
        if not r.get("apn"):
            name = f"acre-pipeline-memo-{r['project_id']}" if r.get("project_id") else "acre-comparison-memo"
        return Response(fh.read(), media_type="application/pdf", headers=_file(f"{name}.pdf", "inline"))


@app.get("/r/{token}.md")
def report_md(request: Request, token: str):
    r = shared_report(request, token)
    mdp = (r.get("path") or "")[:-5] + ".md"
    if os.path.exists(mdp):                                             # written beside the HTML at generation, against the same target
        with open(mdp, encoding="utf-8") as fh:
            return PlainTextResponse(fh.read())
    if not r.get("apn") or r.get("kind") == "property":                 # a pipeline or comparison memo without its twin
        raise HTTPException(404, "no such report")
    # A site memo from before the twin was written: regenerated against the workspace default target,
    # which is the only target this table records. The HTML and PDF are the memo of record. It tells what is on file
    # today and not when the memo was sent, the negotiation too: that is for the workspace's own people alone.
    ws = q1("select * from workspaces where id=?", (r["workspace_id"],))
    try:
        u = current(request)
    except HTTPException:                                               # (a share link opens without a session)
        u = {}
    if not ws or u.get("workspace_id") != r["workspace_id"] or u["role"] == "external":
        raise HTTPException(404, "this memo was written before memos had a Markdown twin — open the memo itself")
    out = site_payload(r["county"], r["apn"], target_from(ws, {}), r["workspace_id"])
    if "guest_token" not in r:                                          # (come by the link of the copy: guest.copy)
        out = _for_guests(out, r["workspace_id"],
                          (q1("select project_id from sites where id=?", (r["site_id"],)) or {}).get("project_id"))
    return PlainTextResponse(_site_markdown(out, r["county"], ws))


SHARE_PAGE = ("<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>Acre memo</title>"
              "<style>body{{font:15px/1.5 -apple-system,'Segoe UI',Helvetica,Arial,sans-serif;color:#16232e;background:#f4f6f7;margin:0}}"
              "main{{max-width:520px;margin:12vh auto;padding:24px 16px}}a{{color:#1f5560}}</style></head><body><main><h1 style='font-size:20px'>{title}</h1><p>{text}</p>{link}</main></body></html>")


@app.get("/r/{token}")
def report_share(request: Request, token: str):
    try:
        r = shared_report(request, token)
    except HTTPException as e:
        if e.status_code == 401:                     # a person with a browser, not a script: say what to do, keep the status
            return HTMLResponse(SHARE_PAGE.format(title="Shared with its workspace", text="This memo opens for members of the workspace that wrote it. Sign in to Acre AI, then open the link again.",
                                                  link="<p><a href='/'>Sign in</a></p>"), status_code=401)
        if e.status_code == 410 or e.detail == guest.MEMO:
            title = "This link has lapsed" if e.status_code == 410 else "Kept by the client"
            return HTMLResponse(SHARE_PAGE.format(title=title, text=e.detail, link=""), status_code=e.status_code)
        raise
    if not os.path.exists(r["path"]):
        raise HTTPException(404, "no such report")
    with open(r["path"], encoding="utf-8") as fh:
        return HTMLResponse(fh.read())


# ------------------------------------------------------------------ exports --

@app.post("/api/export")
async def export(request: Request):
    """Rows (a search result, a project's pipeline or an explicit list) as
    CSV, GeoJSON, KML or Excel."""
    u = current(request); require(u, "admin", "analyst", "viewer"); d = await body(request)
    fmt = (_s(d.get("format"), 12) or "csv").lower()
    rows_ = d.get("rows")
    rows: list = [r for r in rows_ if isinstance(r, dict)] if isinstance(rows_, list) else []
    if d.get("text") is not None:
        d["text"] = _s(d.get("text"))
    if d.get("project_id"):
        if not (isinstance(d["project_id"], int) and not isinstance(d["project_id"], bool)):
            raise HTTPException(400, "project_id is a project's id")
        p = project_for(u, int(d["project_id"]))
        for s in q("select * from sites where project_id=?", (p["id"],)):
            snap = db.loads(s.get("snapshot_json")) or {}
            rows.append({"county": s["county"], "apn": s["apn"], "lon": s["lon"], "lat": s["lat"], "acres": s["acres"], "readiness": s["readiness"],
                         "verdict": s["verdict"], "stage": s["stage"], "stage_reason": s["stage_reason"], "components": snap.get("components"),
                         "highlights": snap.get("highlights"), "reasons": snap.get("reasons")})
        name = f"acre-{db.slugify(p['name'])}"
    elif d.get("text"):
        f = run_search(d["text"], u["workspace"], area=search_area(d.get("area")),
                       overrides=scenario_overrides(d.get("overrides")) or None)
        mark_pipeline(u, f)
        rows = f["tier1"] + [r for r in f["qualified_rows"] if r not in f["tier1"]] if d.get("all") else f["tier1"]
        if present.ON:                                     # the presentation lists every tract that meets the ask, unranked
            rows = list(f["qualified_rows"])
        name = "acre-search"
    else:
        name = "acre-sites"
    if present.ON:                                         # no score column and no oil, gas or mineral subject in the file
        present.marked(rows, "stage_reason")
        rows = [r_ for r_ in (present.scrub(r) for r in rows) if isinstance(r_, dict)]
    if not rows:
        raise HTTPException(400, "nothing to export")
    try:
        data, mime, ext = memo_mod.export_rows(rows, fmt, facts=present.ON)
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.log(_dbcon, u["workspace_id"], u["id"], f"export: {len(rows)} rows as {fmt}")
    return Response(data, media_type=mime, headers=_file(f"{name}.{ext}"))


_NOT_IN_THE_LIST = re.compile(r"POST /api/v1/(?:projects/\{id\}/report|reports/compare)\b|"
                              r"GET /api/(?:workspace/export|incentives/compare)\b")
MONITOR_STALE = 12 * 3600      # a monitor pass older than this is called stale on the Data page and /health
MONITOR_OWN = 36 * 3600        # how far back a pass of the portal's own counts: a monitor may run once a day


def _passed(row: dict) -> dict | None:
    """What a pass of the monitor said of itself in its line of the activity table."""
    try:
        return json.loads(row["text"][len("monitor:"):].strip())
    except ValueError:
        return None


def monitor_status() -> dict:
    """The monitor's last pass, from the line it writes to the activity table: when, what it did, and whether that is stale."""
    row = q1("select at, text from activity where workspace_id=0 and text like 'monitor:%' order by at desc limit 1")
    if not row:
        return {"last": None, "pass": None, "stale": True,
                "note": "the monitor has not run yet — start platform/portal/monitor.py --every 6h"
                        + (f" with ACRE_PRESENTATION={present.MODE}" if present.ON else "")
                        + ", or the compose service"}
    passed = _passed(row)
    age = now() - float(row["at"] or 0)
    out = {"last": row["at"], "pass": passed, "stale": age > MONITOR_STALE, "age_hours": round(age / 3600, 1)}

    # a saved search has a last run for each portal apart (_run_cols), and a pass writes the one it was started for; a
    # presentation and the ordinary portal can stand over one store, each with a monitor of its own
    def of_the_other(p) -> bool:
        return isinstance(p, dict) and "presentation" in p and bool(p["presentation"]) != present.ON
    lately = q("select text from activity where workspace_id=0 and text like 'monitor:%' and at>=?",
               (now() - MONITOR_OWN,))
    if of_the_other(passed) and all(of_the_other(_passed(r)) for r in lately):
        out["note"] = "The monitor's last pass ran " + (
            "without the presentation, so it re-ran no saved search for this portal: start monitor.py with "
            f"ACRE_PRESENTATION={present.MODE}" if present.ON else
            "in a presentation, so it re-ran no saved search for this portal: start monitor.py without "
            "ACRE_PRESENTATION")
    return out


@app.get("/api/data")
def data(request: Request):
    u = current(request)
    st = index_status()
    try:
        with open(os.path.join(ROOT, "cad_local", ".intake_done.json"), encoding="utf-8") as fh:
            done = json.load(fh)
        passes: dict = {}
        for c, pv in done.items():
            for k, v in (pv or {}).items():
                passes.setdefault(k, 0)
                passes[k] += 1 if v == "ok" else 0
        st["passes"] = dict(sorted(passes.items()))
        st["county_files"] = len(done)
    except (OSError, ValueError):
        st["passes"] = {}
    try:
        st["rule_counties"] = len(_rules_spec().get("counties") or [])     # (kept: the file takes a second to parse)
    except Exception:
        st["rule_counties"] = None
    st["exports"] = ["csv", "geojson", "kml", "xlsx"]
    st["api"] = {"base": "/api/v1", "auth": "Authorization: Bearer acre_…", "endpoints": ["POST /api/v1/search {text, area?} (area is {bbox: [west, south, east, north]} or {circle: [lon, lat, miles]} — the map's own screen)", "GET /api/v1/site/{county}/{apn}?use=", "POST /api/v1/readiness {record, use}", "GET /api/v1/projects",
                                  "POST /api/v1/projects/{id}/import {text | content_b64}", "POST /api/v1/projects/{id}/report", "POST /api/v1/projects/{id}/rescore", "POST /api/v1/projects/{id}/move {ids, stage, reason}", "POST /api/v1/reports/compare {sites}", "GET /api/v1/locate?q= (a street address or coordinates → the nearest parcels)"],
                     "rate": f"{API_RATE[0]} requests in {API_RATE[1] // 60} minutes per key; 429 with Retry-After past that",
                     "webhooks": "an admin registers endpoints under Settings (GET/POST/PATCH/DELETE /api/webhooks); every alert is posted as JSON signed with X-Acre-Signature — platform/docs/webhooks.md",
                 # the portal's own reads, under the signed-in session (the cookie), for a customer's scripts and integrations
                 "session": ["GET /api/site/{county}/{apn}/{geometry,pads,concept,underwrite,scenarios,timeline,encumbrances,changes,values,incentives,power,knowledge}.json",
                             "GET /api/site/{county}/{apn}/{requests,market,acquisition,research}", "GET /api/incentives/compare?sites=", "GET /api/workspace/export?format=zip|json (admins)", "GET /api/knowledge?county=&pooled=", "GET /api/knowledge/export?format=", "GET /api/tasks?scope=&mine= (POST /api/tasks/bulk {ids, done | assigned_to | due_at} for several at once)",
                             "GET /api/projects?archived= (POST /api/projects/{id}/copy {name, sites, stage} makes one again under a new name — a template, with or without its pipeline)",
                             "GET /api/calendar (your calendar-feed link's state; POST issues or replaces it, DELETE ends it — the feed a calendar app reads is /cal/{link}.ics, or ?mine=1 for your own deadlines)",
                             "GET /api/alerts?kind=&unread=&q=&limit=&offset=", "GET /api/sessions (a person's own; DELETE …/{id}, POST …/end_others)", "GET /api/activity?from=&to=&user=&q=&limit=&offset=&format=json|csv (the audit log; CSV for admins)", "GET /api/locate?q= (a street address or coordinates → the nearest parcels; a key reads the same under the v1 base)",  "GET /api/pipeline (the pipelines as one funnel: sites by stage, the stale ones, closed and rejected with the win rate, median days at each stage, the top rejection reasons, thirty days of moves)", "GET /api/sites?stage=&mine=&stale=&watching= (every site of the pipeline with its days at its stage, stale past 30, and who follows it; POST /api/sites/assign {ids, assigned_to} hands several to one person at once; POST or DELETE /api/sites/{id}/watch follows a site or stops)","GET /api/digest?days= and /api/digest.md", "POST /api/search/counties {text, overrides?, area?} (where the parcels that meet the ask's hard requirements are, county by county, with each county's median acreage and median miles to high-voltage transmission)", "GET /api/coverage (the counties the index holds) and ?county= (that county's reads, each with the share of its parcels the pass stamped)"]}
    if present.ON:                                        # not those that a presentation answers with why it does not
        for part in ("endpoints", "session"):
            st["api"][part] = [r.replace("incentives,power,", "") for r in st["api"][part]
                               if not _NOT_IN_THE_LIST.match(r)]
    st["api"]["docs"] = "platform/docs/api.md"
    st["api"]["scopes"] = "A key is made with a scope: write acts as an analyst of the workspace; read acts as a viewer — the search, the sites and the lists answer, every write is refused."
    st["monitor"] = monitor_status()
    if u["role"] == "external":                          # (it counts the rows of every project, the deal's among them)
        st["monitor"]["pass"] = None
    st["index_warm"] = {k: v for k, v in _index_warm.items() if k != "at"}
    st["stores_warm"] = {k: v for k, v in _stores_warm.items() if k != "at"}
    st["county_warm"] = {"counties": sum(1 for v in _county_warm.values() if v is not None), "pending": sum(1 for v in _county_warm.values() if v is None)}
    st["sources"] = "platform/docs/data-rights.md"
    return st


# --------------------------------------------------------------------- team --

@app.get("/api/team")
def team(request: Request):
    """The workspace's people with what each carries: live sessions, the sites assigned to them in the live pipelines, their open
    deadlines and how many of those are overdue — and the audit log's latest hundred lines."""
    u = current(request); require(u, "admin", "analyst", "viewer")
    return {"users": q("select u.id, u.email, u.name, u.role, u.created, u.last_login, u.must_change, u.totp_enabled, "
                       "(select count(*) from sessions s where s.user_id=u.id and s.expires>?) as sessions, "
                       "(select count(*) from sites s2 left join projects p2 on p2.id=s2.project_id where s2.assigned_to=u.id and coalesce(p2.archived, 0)=0) as sites, "
                       "(select count(*) from tasks t where t.assigned_to=u.id and t.done_at is null) as open_tasks, "
                       "(select count(*) from tasks t where t.assigned_to=u.id and t.done_at is null and t.due_at < ?) as overdue_tasks "
                       "from users u where u.workspace_id=? order by u.created",
                       (now(), texasday.midnight(), u["workspace_id"])),
            "activity": present.marked(q("select a.*, u.name as user from activity a left join users u on "
                                         "u.id=a.user_id where a.workspace_id=? order by a.at desc limit 100",
                                         (u["workspace_id"],)), "text")}


ACTIVITY_MAX = 1000


def _day_bound(s: str, end: bool = False) -> float | None:
    """A YYYY-MM-DD bound as an epoch (UTC): the start of that day, or the end of it."""
    s = (s or "").strip()
    if not s:
        return None
    try:
        t = time.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(400, "a date is YYYY-MM-DD")
    return calendar.timegm(t) + (86400 if end else 0)


@app.get("/api/activity")
def activity(request: Request, q_: str = Query("", alias="q"), user: int = 0, from_: str = Query("", alias="from"), to: str = "",
             limit: int = 100, offset: int = 0, format: str = "json"):
    """The audit log: every line the portal wrote about the workspace — who did what and when — filtered by a window of days,
    a person and a word, a page at a time; as CSV for an admin (the same formula-safe cells as every export). A key
    reads none of it."""
    u = current(request); require(u, "admin", "analyst", "viewer")
    if u.get("api"):
        raise HTTPException(403, "the audit log answers to a signed-in person")
    fmt = (format or "json").lower()
    if fmt not in ("json", "csv"):
        raise HTTPException(400, "format is json or csv")
    if fmt == "csv":
        require(u, "admin")
    where = ["a.workspace_id=?"]; args: list = [u["workspace_id"]]
    lo = _day_bound(from_); hi = _day_bound(to, end=True)
    if lo is not None:
        where.append("a.at>=?"); args.append(lo)
    if hi is not None:
        where.append("a.at<?"); args.append(hi)
    if user:
        where.append("a.user_id=?"); args.append(int(user))
    word = (q_ or "").strip()[:80]
    if word:
        where.append("(a.text like ? or u.name like ? or u.email like ?)"); args += [f"%{word}%"] * 3
    frm = "from activity a left join users u on u.id=a.user_id where " + " and ".join(where)
    total = int((q1(f"select count(*) as n {frm}", tuple(args)) or {}).get("n") or 0)
    limit = max(1, min(int(limit if limit is not None else 100), ACTIVITY_MAX)); offset = max(0, int(offset or 0))
    sel = "select a.id, a.at, a.user_id, coalesce(u.name, u.email) as user, u.email, a.text"
    if fmt == "csv":
        rows = q(f"{sel} {frm} order by a.at desc, a.id desc", tuple(args))
        if present.ON:                                     # the file says what the page says
            rows = [present.scrub_dict(r) for r in present.marked(rows, "text")]
        for r in rows:
            r["at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(r["at"] or 0))
        db.log(_dbcon, u["workspace_id"], u["id"], f"audit log exported ({len(rows)} line{'s' if len(rows) != 1 else ''})")
        name = f"acre-audit-{texasday.day().replace('-', '')}"
        return Response(wsexport._csv(rows, ["id", "at", "user", "email", "text"]), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    rows = q(f"{sel} {frm} order by a.at desc, a.id desc limit ? offset ?", (*args, limit, offset))
    present.marked(rows, "text")
    people = q("select id, coalesce(name, email) as name from users where workspace_id=? order by name", (u["workspace_id"],))
    return {"activity": rows, "total": total, "limit": limit, "offset": offset, "from": from_ or None, "to": to or None, "q": word or None,
            "user": int(user) or None, "users": people}


@app.post("/api/team")
async def team_invite(request: Request):
    u = current(request); require(u, "admin"); d = await body(request)
    email = _s(d.get("email"), 200).lower(); role = _s(d.get("role"), 20) or "analyst"
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HTTPException(400, "an email address")
    if q1("select id from users where email=?", (email,)):
        raise HTTPException(409, "that address already has a login")
    # a consultant is put on ONE of this workspace's projects, never on a project id that happens to exist in somebody
    # else's account; asked before the login is made, which would stand though the invitation was refused
    on = client_project_id(u, d.get("project_id")) if role == "external" else None
    with _dblock:
        try:
            nu = db.create_user(_dbcon, u["workspace_id"], email, _s(d.get("name"), 120) or email.split("@")[0], role, None, must_change=True)
        except ValueError as e:
            raise HTTPException(400, str(e))
    if on is not None:
        x("insert or ignore into project_members (project_id, user_id) values (?,?)", (on, nu["id"]))
    db.log(_dbcon, u["workspace_id"], u["id"], f"invited {email} as {role}")
    return nu


def _go_on(ws_id: int, uid: int) -> dict:
    """What a person set up as an admin and goes on telling whoever holds it, once they are no longer a colleague:
    the keys that stand and the webhooks that are on. They are the workspace's, so none is ended unasked."""
    keys = q("select k.id, k.name, k.prefix, k.scope from api_keys k where k.workspace_id=? and k.revoked=0 and exists "
             "(select 1 from activity a where a.workspace_id=k.workspace_id and a.user_id=? "
             "and a.text like 'API key created: ' || k.prefix || '%') order by k.id", (ws_id, uid))
    hooked = q("select id, url from webhooks where workspace_id=? and created_by=? and active=1 order by id",
               (ws_id, uid))
    return {"go_on": {"keys": keys, "webhooks": hooked}} if keys or hooked else {}


@app.patch("/api/team/{uid}")
async def team_patch(request: Request, uid: int):
    u = current(request); require(u, "admin"); d = await body(request)
    t = q1("select * from users where id=? and workspace_id=?", (uid, u["workspace_id"]))
    if not t:
        raise HTTPException(404, "no such user")
    if "role" in d:
        if d["role"] not in db.ROLES:
            raise HTTPException(400, f"role must be one of {db.ROLES}")
        if t["id"] == u["id"] and d["role"] != "admin":
            raise HTTPException(400, "you cannot demote yourself")
        x("update users set role=? where id=?", (d["role"], uid))
        if d["role"] == "external":                      # (a county is followed by the workspace's own people)
            x("delete from county_watch where user_id=?", (uid,))
    if "name" in d:
        x("update users set name=? where id=?", (d["name"], uid))
    if d.get("reset_2fa"):
        # a locked-out colleague: the factor comes off, the password stands, and they set it up again on their next visit
        x("update users set totp_secret=null, totp_enabled=0, totp_last=null where id=?", (uid,))
        db.log(_dbcon, u["workspace_id"], u["id"], f"second factor reset for {t['email']}")
    if d.get("sign_out"):
        # a lost laptop, a leaver: every session of this person ends now; their own sessions are theirs to end from Settings
        if uid == u["id"]:
            raise HTTPException(400, "end your own sessions from Settings")
        n = int((q1("select count(*) as n from sessions where user_id=?", (uid,)) or {}).get("n") or 0)
        x("delete from sessions where user_id=?", (uid,))
        db.log(_dbcon, u["workspace_id"], u["id"], f"signed {t['email']} out everywhere ({n} session{'s' if n != 1 else ''})")
        return {"ok": True, "signed_out": n}
    if d.get("reset_password"):
        with _dblock:
            pw = secrets.token_urlsafe(10); db.set_password(_dbcon, uid, pw)
            _dbcon.execute("update users set must_change=1 where id=?", (uid,)); _dbcon.commit()
        x("delete from sessions where user_id=?", (uid,))                        # a reset signs the person out everywhere
        return {"ok": True, "temporary_password": pw}
    return {"ok": True, **(_go_on(u["workspace_id"], uid) if d.get("role") not in (None, "admin") else {})}


@app.delete("/api/team/{uid}")
def team_remove(request: Request, uid: int):
    """Remove a person from THIS workspace.

    THE TARGET IS RESOLVED BEFORE ANYTHING IS DELETED, and that ordering is the
    whole fix. This route used to delete the sessions and the project
    memberships FIRST, keyed on the user id alone, and only then run a
    workspace-scoped delete of the user row. So the row survived — and every
    session and every project membership of a person in ANOTHER customer's
    account did not. An admin of any workspace could walk the integers and sign
    out every user on the platform, and strip every consultant off every
    project, as often as they liked, and the route answered {"ok": true} each
    time because nothing checked what the deletes had actually matched.

    Proved before the fix: B's admin went from one live session to none and
    B's own /api/me answered 401; B's consultant lost the project membership
    that was their entire access. Nothing in the response said so.
    """
    u = current(request); require(u, "admin")
    if uid == u["id"]:
        raise HTTPException(400, "you cannot remove yourself")
    if not q1("select id from users where id=? and workspace_id=?", (uid, u["workspace_id"])):
        raise HTTPException(404, "no such person")            # the same answer for another account's id as for none
    x("delete from sessions where user_id=?", (uid,)); x("delete from project_members where user_id=?", (uid,))
    x("delete from users where id=? and workspace_id=?", (uid, u["workspace_id"]))
    return {"ok": True, **_go_on(u["workspace_id"], uid)}


# ----------------------------------------------------------------- settings --

# ---------------------------------------------------------- workspace export --
# wsexport.py: every table the workspace owns as CSV files in a zip or one JSON
# document, from explicit column lists — no hash, secret, session, path,
# excerpt, letter or contact. An admin under a session; a bearer key is refused.

@app.get("/api/workspace/export")
def workspace_export(request: Request, format: str = "zip"):
    u = current(request)
    if u.get("api"):
        raise HTTPException(403, "the workspace export is for an admin signed in to the portal, not a bearer key")
    require(u, "admin")
    if format not in ("zip", "json"):
        raise HTTPException(400, "format is zip or json")
    _refused("workspace")
    out = wsexport.build(q, u["workspace"], u)
    db.log(_dbcon, u["workspace_id"], u["id"], f"workspace export: {out['rows']} rows in {len(out['tables'])} tables as {format}")
    name = f"acre-{u['workspace'].get('slug') or u['workspace_id']}-{texasday.day(out['exported'])}"
    if format == "json":
        return JSONResponse(out, headers=_file(f"{name}.json"))
    return Response(wsexport.zip_bytes(out), media_type="application/zip", headers=_file(f"{name}.zip"))


@app.get("/api/workspace")
def workspace(request: Request):
    u = current(request)
    if u["role"] == "external":
        return {"workspace": {"name": u["workspace"]["name"], "plan": u["workspace"]["plan"], "default_use": u["workspace"]["default_use"]}, "keys": [], "targets": rd.TARGETS, "weights": rd.WEIGHTS}
    return {"workspace": u["workspace"], "keys": q("select id, name, prefix, created, last_used, revoked, scope from api_keys where workspace_id=? order by created desc", (u["workspace_id"],)),
            "targets": rd.TARGETS, "weights": rd.WEIGHTS}


@app.patch("/api/workspace")
async def workspace_patch(request: Request):
    u = current(request); require(u, "admin"); d = await body(request)
    for k in ("name", "default_use", "default_load_mw", "default_water_afy"):
        if k in d:
            v = d[k]
            if k == "default_use" and v not in rd.TARGETS:
                raise HTTPException(400, f"use must be one of {list(rd.TARGETS)}")
            if k == "name":
                v = _s(v, 120)
                if not v:
                    raise HTTPException(400, "a workspace needs a name")
            if k in ("default_load_mw", "default_water_afy"):
                if v is not None and _fnum(v) is None:
                    raise HTTPException(400, f"{k} is a number, or null")
                v = _fnum(v) if v is not None else None
            x(f"update workspaces set {k}=? where id=?", (v, u["workspace_id"]))
    if "share_knowledge" in d:
        x("update workspaces set share_knowledge=? where id=?", (1 if d["share_knowledge"] else 0, u["workspace_id"]))
        db.log(_dbcon, u["workspace_id"], u["id"], "knowledge sharing " + ("on" if d["share_knowledge"] else "off"))
    if "require_2fa" in d and bool(d["require_2fa"]) != bool(u["workspace"].get("require_2fa")):
        if d["require_2fa"] and not u.get("totp_enabled"):
            raise HTTPException(400, "turn your own second factor on first — requiring it now would lock you out")
        x("update workspaces set require_2fa=? where id=?", (1 if d["require_2fa"] else 0, u["workspace_id"]))
        db.log(_dbcon, u["workspace_id"], u["id"], "second factor required for the workspace" if d["require_2fa"] else "second factor no longer required for the workspace")
    return {"ok": True}


KEY_SCOPES = ("write", "read")   # write: the key acts as an analyst of the workspace; read: as a viewer — the search, the sites, the lists, every write refused


@app.post("/api/keys")
async def key_create(request: Request):
    u = current(request); require(u, "admin"); d = await body(request)
    scope = str(d.get("scope") or "write").lower()
    if scope not in KEY_SCOPES:
        raise HTTPException(400, "scope is write (an analyst of the workspace) or read (a viewer: the search, the sites and the lists — no writes)")
    with _dblock:
        key = db.create_api_key(_dbcon, u["workspace_id"], d.get("name") or "integration", scope)
    db.log(_dbcon, u["workspace_id"], u["id"], f"API key created: {key[:10]}… ({scope})")
    return {"key": key, "scope": scope, "note": "shown once — store it now"}


@app.delete("/api/keys/{kid}")
def key_revoke(request: Request, kid: int):
    u = current(request); require(u, "admin")
    if not q1("select id from api_keys where id=? and workspace_id=?", (kid, u["workspace_id"])):
        raise HTTPException(404, "no such key")               # likewise: a key of another account's is not ours to report on
    x("update api_keys set revoked=1 where id=? and workspace_id=?", (kid, u["workspace_id"]))
    return {"ok": True}


# ------------------------------------------------------------ calendar feed --
# ical.py: the open deadlines as an iCalendar feed under a person's own link,
# for Outlook, Google Calendar or Apple Calendar to subscribe to. The link is
# the secret: the store keeps its hash, the link is shown once, a new one ends
# the old, and removing the person removes the feed. A bearer key has none.

CAL_ROLES = ("admin", "analyst", "viewer")
CAL_MSG = "the calendar feed is a person's own: it is issued under a signed-in session, not a key"


def _cal_person(u: dict) -> dict:
    if u.get("api"):
        raise HTTPException(403, CAL_MSG)
    if u["role"] not in CAL_ROLES:
        raise HTTPException(403, "a consultant reads the deadlines on the pages of the sites they are on; the feed is the workspace's own people's")
    return u


@app.get("/api/calendar")
def calendar_state(request: Request):
    """Whether the caller has a calendar-feed link and when it was issued — never the link itself, which is shown once."""
    u = current(request)
    if u.get("api"):
        raise HTTPException(403, CAL_MSG)
    row = q1("select cal_token, cal_issued from users where id=?", (u["id"],)) or {}
    return {"available": u["role"] in CAL_ROLES, "active": bool(row.get("cal_token")) and u["role"] in CAL_ROLES, "issued": row.get("cal_issued"), "ttl": ical.TTL}


@app.post("/api/calendar")
async def calendar_issue(request: Request):
    """Issue the caller's feed link, or a new one in place of the old: the deadlines of the workspace, or with `?mine=1` the caller's own."""
    u = _cal_person(current(request))
    had = bool((q1("select cal_token from users where id=?", (u["id"],)) or {}).get("cal_token"))
    tok = secrets.token_urlsafe(24)
    x("update users set cal_token=?, cal_issued=? where id=?", (db.session_key(tok), now(), u["id"]))
    db.log(_dbcon, u["workspace_id"], u["id"], "calendar feed " + ("rotated" if had else "issued"))
    return {"url": f"/cal/{tok}.ics", "mine_url": f"/cal/{tok}.ics?mine=1", "rotated": had,
            "note": "shown once — add it to your calendar now; a new link ends this one"}


@app.delete("/api/calendar")
def calendar_remove(request: Request):
    """End the caller's feed link: the calendar app is answered 404 from then on."""
    u = _cal_person(current(request))
    if not (q1("select cal_token from users where id=?", (u["id"],)) or {}).get("cal_token"):
        raise HTTPException(404, "no feed link to remove")
    x("update users set cal_token=null, cal_issued=null where id=?", (u["id"],))
    db.log(_dbcon, u["workspace_id"], u["id"], "calendar feed removed")
    return {"ok": True}


@app.get("/cal/{token}.ics")
def calendar_feed(request: Request, token: str, mine: int = 0):
    """The feed itself, read by the calendar app under the link alone: every open task with a date that the link's person can see
    (the workspace's; `mine=1` those assigned to them), an all-day entry each. An unknown, rotated or removed link is 404."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,80}", token or ""):
        raise HTTPException(404, "no such feed")
    p = q1("select u.id, u.name, u.role, u.workspace_id, w.name as ws_name, w.slug from users u join workspaces w on w.id=u.workspace_id where u.cal_token=?", (db.session_key(token),))
    if not p or p["role"] not in CAL_ROLES:
        raise HTTPException(404, "no such feed")
    where = "t.workspace_id=? and t.done_at is null and t.due_at is not null" + (" and t.assigned_to=?" if mine else "")
    args: tuple = (p["workspace_id"],) + ((p["id"],) if mine else ())
    rows = q(f"select t.id, t.title, t.county, t.apn, t.due_at, t.done_at, t.kind, u.name as assignee, pr.name as project, s.stage from tasks t "
             f"left join users u on u.id=t.assigned_to left join sites s on s.id=t.site_id left join projects pr on pr.id=s.project_id where {where} order by t.due_at limit 2000", args)
    base = str(request.base_url).rstrip("/")
    body_ = ical.feed(f"Acre — {p['ws_name']}" + (" — mine" if mine else ""), rows, base=base, slug=p.get("slug") or "acre")
    return Response(body_, media_type="text/calendar; charset=utf-8",
                    headers={"content-disposition": 'inline; filename="acre-deadlines.ics"', "cache-control": "private, no-store", "x-robots-tag": "noindex"})


# ------------------------------------------------------------------- digest --

def _digest_days(days: float) -> float:
    if not (0 < days <= digest.DAYS_MAX):
        raise HTTPException(400, f"days is more than 0 and at most {digest.DAYS_MAX}")
    return days


def _digest_scope(u: dict) -> list[int] | None:
    return (_member_projects(u) or []) if u["role"] == "external" else None


def _digest_for(u: dict, days: float, project: int | None) -> dict:
    """The window's digest for the workspace, a consultant's projects, or one project (checked against the caller)."""
    p = project_for(u, int(project)) if project else None
    d = digest.build(q, u["workspace_id"], _digest_days(days), [p["id"]] if p else _digest_scope(u),
                     user_id=u.get("id"), shown=present if present.ON else None,
                     guest=guest if u["role"] == "external" else None)
    if u["role"] == "external":
        d["kept_back"] = {"deal": guest.DEAL}
        d["headline"] = d["headline"].replace("a quiet week —", "a quiet week in what is told to you —")
    if p:
        d["project"] = {"id": p["id"], "name": p["name"]}
    return present.scrub_dict(d) if present.ON else d      # the page's answer and the page to paste say the same


@app.get("/api/digest")
def digest_get(request: Request, days: float = 7.0, project: int | None = None):
    """What changed in the window — the workspace's, a consultant's projects', or one project's (`project=`)."""
    u = current(request)
    return _digest_for(u, days, project)


@app.get("/api/digest.md")
def digest_md(request: Request, days: float = 7.0, project: int | None = None):
    """The same as a markdown page, for an email."""
    u = current(request)
    d = _digest_for(u, days, project)
    return PlainTextResponse(digest.markdown(d, u["workspace"]["name"] + (f" — {d['project']['name']}" if d.get("project") else "")), media_type="text/markdown; charset=utf-8",
                             headers={"content-disposition": f'attachment; filename="acre-digest-{d["from"]}-{d["to"]}.md"'})


# ----------------------------------------------------------------- webhooks --

def _hook(u: dict, hid: int) -> dict:
    h = q1("select * from webhooks where id=? and workspace_id=?", (hid, u["workspace_id"]))
    if not h:
        raise HTTPException(404, "no such endpoint")
    return h


def _hook_out(h: dict) -> dict:
    counts = q1("select sum(case when status='delivered' then 1 else 0 end) as delivered, sum(case when status='failed' then 1 else 0 end) as failed from webhook_deliveries where webhook_id=?", (h["id"],)) or {}
    return {"id": h["id"], "url": h["url"], "kinds": db.loads(h.get("kinds_json")) or [], "active": bool(h["active"]), "failures": h.get("failures") or 0, "last_status": h.get("last_status"),
            "last_at": h.get("last_at"), "created": h.get("created"), "delivered": counts.get("delivered") or 0, "failed": counts.get("failed") or 0}


def _hook_kinds(d: dict) -> list:
    kinds = d.get("kinds")
    if kinds is None:
        return []
    if not isinstance(kinds, list) or any(k not in hooks.EVENTS and k not in hooks.LIST_EVENTS for k in kinds):
        known = [*hooks.EVENTS, *hooks.LIST_EVENTS]
        raise HTTPException(400, f"kinds is a list from {known}, or empty for every event")
    return sorted(set(kinds))


@app.get("/api/webhooks")
def webhooks_list(request: Request):
    """The workspace's endpoints, the events they can subscribe to and the delivery rules (admins)."""
    u = current(request); require(u, "admin")
    events = hooks.EVENTS
    if present.ON:                                         # its searches' events, none of the scoring's
        events = {k: present.EVENT_SAID.get(k, v) for k, v in {**hooks.LIST_EVENTS, **events}.items()
                  if k not in present.SCORE_KINDS}
    rows = q("select * from webhooks where workspace_id=? order by id", (u["workspace_id"],))
    return {"webhooks": [_hook_out(h) for h in rows], "events": events,
            "retry": list(hooks.RETRY), "pause_after": hooks.PAUSE_AFTER, "max": hooks.MAX_PER_WORKSPACE}


@app.post("/api/webhooks")
async def webhooks_add(request: Request):
    """Register an endpoint: {url, kinds?}. The secret is returned once."""
    u = current(request); require(u, "admin"); d = await body(request)
    url = str(d.get("url") or "").strip()
    why = hooks.check_url(url)
    if why:
        raise HTTPException(400, why)
    if int((q1("select count(*) as n from webhooks where workspace_id=?", (u["workspace_id"],)) or {}).get("n") or 0) >= hooks.MAX_PER_WORKSPACE:
        raise HTTPException(400, f"{hooks.MAX_PER_WORKSPACE} endpoints at most — remove one first")
    kinds = _hook_kinds(d); secret = hooks.new_secret()
    hid = x("insert into webhooks (workspace_id, url, secret, kinds_json, active, failures, created_by, created) values (?,?,?,?,1,0,?,?)", (u["workspace_id"], url, secret, json.dumps(kinds), u["id"], now()))
    db.log(_dbcon, u["workspace_id"], u["id"], f"webhook added: {hooks.host(url)}")
    return {"id": hid, "secret": secret, "kinds": kinds, "note": "shown once — store it now; every delivery is signed with it"}


@app.patch("/api/webhooks/{hid}")
async def webhooks_patch(request: Request, hid: int):
    """{active?, kinds?, url?}; resuming a paused endpoint clears its failure count."""
    u = current(request); require(u, "admin"); d = await body(request); h = _hook(u, hid)
    if "url" in d:
        url = str(d.get("url") or "").strip(); why = hooks.check_url(url)
        if why:
            raise HTTPException(400, why)
        x("update webhooks set url=? where id=?", (url, hid))
    if "kinds" in d:
        x("update webhooks set kinds_json=? where id=?", (json.dumps(_hook_kinds(d)), hid))
    if "active" in d:
        on = 1 if d["active"] else 0
        x("update webhooks set active=?, failures=case when ? then 0 else failures end where id=?", (on, on, hid))
        db.log(_dbcon, u["workspace_id"], u["id"], f"webhook {'resumed' if on else 'paused'}: {hooks.host(h['url'])}")
    return {"webhook": _hook_out(_hook(u, hid))}


@app.post("/api/webhooks/{hid}/rotate")
def webhooks_rotate(request: Request, hid: int):
    u = current(request); require(u, "admin"); h = _hook(u, hid); secret = hooks.new_secret()
    x("update webhooks set secret=? where id=?", (secret, hid))
    db.log(_dbcon, u["workspace_id"], u["id"], f"webhook secret rotated: {hooks.host(h['url'])}")
    return {"id": hid, "secret": secret, "note": "shown once — the old secret signs nothing from now on"}


@app.post("/api/webhooks/{hid}/test")
def webhooks_test(request: Request, hid: int):
    """One synchronous ping; the answer says what the endpoint did with it."""
    u = current(request); require(u, "admin"); h = _hook(u, hid)
    return hooks.ping(h)


@app.get("/api/webhooks/{hid}/deliveries")
def webhooks_deliveries(request: Request, hid: int):
    u = current(request); require(u, "admin"); _hook(u, hid)
    return {"deliveries": q("select id, event, at, status, attempts, http, error, ms, delivered_at from webhook_deliveries where webhook_id=? order by id desc limit 50", (hid,))}


@app.delete("/api/webhooks/{hid}")
def webhooks_delete(request: Request, hid: int):
    u = current(request); require(u, "admin"); h = _hook(u, hid)
    x("delete from webhook_deliveries where webhook_id=?", (hid,)); x("delete from webhooks where id=?", (hid,))
    db.log(_dbcon, u["workspace_id"], u["id"], f"webhook removed: {hooks.host(h['url'])}")
    return {"ok": True}


# ------------------------------------------------------------------- api v1 --

@app.post("/api/v1/search")
async def v1_search(request: Request):
    return await search(request)


@app.get("/api/v1/site/{county}/{apn}")
def v1_site(request: Request, county: str, apn: str, use: str | None = None, load_mw: float | None = None, water_afy: float | None = None):
    return site(request, county, apn, use, load_mw, water_afy)


@app.get("/api/v1/projects")
def v1_projects(request: Request):
    return projects(request)


@app.post("/api/v1/projects/{pid}/import")
async def v1_project_import(request: Request, pid: int):
    """A parcel list (CSV as `text` or `content_b64`) into a project's pipeline, every line answered."""
    return await project_import(request, pid)


@app.get("/api/v1/locate")
def v1_locate(request: Request, q_: str = Query("", alias="q")):
    """A street address or coordinates → the tract under the point and the nearest parcels of the index."""
    return locate_parcel(request, q_)


@app.post("/api/v1/projects/{pid}/report")
async def v1_project_report(request: Request, pid: int):
    """The pipeline memo, with its share link."""
    return await project_report(request, pid)


@app.post("/api/v1/projects/{pid}/rescore")
def v1_project_rescore(request: Request, pid: int):
    return project_rescore(request, pid)


@app.post("/api/v1/projects/{pid}/move")
async def v1_project_move(request: Request, pid: int):
    return await project_move(request, pid)


@app.post("/api/v1/reports/compare")
async def v1_compare_report(request: Request):
    """The comparison memo for two to eight sites, with its share link."""
    return await compare_report(request)


@app.post("/api/v1/readiness")
async def v1_readiness(request: Request):
    """Score a record the caller holds (the engine's field names) against a use."""
    u = current(request); d = await body(request)
    rec = d.get("record") or {}
    if not isinstance(rec, dict):
        raise HTTPException(400, "record: {field: value}")
    return rd.readiness(rec, target_from(u["workspace"], d))


# --------------------------------------------------------------------- pages --

_page_cache: dict = {}


def _static(name: str) -> str:
    p = os.path.join(HERE, "static", name)
    m = os.path.getmtime(p)
    if _page_cache.get(name, (0, ""))[0] != m:
        with open(p, encoding="utf-8") as fh:
            _page_cache[name] = (m, fh.read())
    return _page_cache[name][1]


OWN_FILES = {"static": os.path.join(HERE, "static"), "vendor": os.path.join(ROOT, "platform", "app", "vendor")}


@functools.lru_cache(maxsize=64)
def _digest(path: str, changed: float) -> str:
    """A short name for a file as it stands since it changed."""
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:10]


def _versioned(page: str) -> str:
    """The page with each of its scripts and style sheets asked for at an address that changes with the file. A browser
    uses a file that it has kept, without asking, for a tenth of the time since the file last changed. So after an
    upgrade the old scripts went on drawing the pages from the new answers, and some of them did not open. app.js alone
    keeps its plain address, which other programs know: records.js sees to one from before 2026-12-27, and since then
    a browser asks about each (Headers)."""
    def named(m: re.Match[str]) -> str:
        path = os.path.join(OWN_FILES[m[1]], m[2])
        return f"{m[0]}?v={_digest(path, os.path.getmtime(path))}" if os.path.isfile(path) else m[0]
    return re.sub(r'(?<=")/(static|vendor)/(?!app\.js")([\w./-]+\.(?:js|css))(?=")', named, page)


@app.get("/", response_class=HTMLResponse)
def index():
    page = _versioned(_static("index.html"))
    return page.replace("The Texas Site Readiness Engine. ", "", 1) if present.ON else page


def _health_payload() -> dict:
    m = monitor_status()
    rd_ = index_ready()
    return {"ok": rd_["ready"], "ready": rd_["ready"], "why": rd_["why"],
            "index": index_status(), "index_warm": {k: v for k, v in _index_warm.items() if k != "at"},
            "stores_warm": {k: v for k, v in _stores_warm.items() if k != "at"}, "parcel_ready": parcel_ready(),
            "reports": bool(CHROME), "monitor_last": m["last"], "monitor_stale": m["stale"]}


@app.get("/health")
def health(response: Response):
    """Liveness AND readiness, because this is the endpoint the container's
    HEALTHCHECK already asks. A deployment with no usable parcel index answers
    503 here, so `docker compose ps` shows it unhealthy instead of green —
    which was the whole failure: a host that came up serving nothing looked
    exactly like a host that came up serving Texas."""
    payload = _health_payload()
    if not payload["ready"]:
        response.status_code = 503
    return payload


@app.get("/ready")
def ready(response: Response):
    """Readiness alone, for an orchestrator that wants it separate from
    liveness. Same answer, smaller body, without the index's place on the
    server: anyone may ask."""
    st = index_ready()
    if not st["ready"]:
        response.status_code = 503
    return {k: v for k, v in st.items() if k != "index"}


def _mountable(mount: str, d: str) -> bool:
    """Whether a static mount's directory is there. The tiles directory is made if it
    can be — the archive can arrive after start-up and the mount must exist for it —
    but on the image the county files are a read-only mount, so a host whose tiles
    are not built yet must not stop the portal from starting: /api/me says the
    archive is missing, and a restart mounts it once it is built."""
    if mount == "/tiles":
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            return False
    return os.path.isdir(d)


for _mount, _dir in (("/vendor", os.path.join(ROOT, "platform", "app", "vendor")), ("/tx", os.path.join(ROOT, "platform", "app", "tx")),
                     ("/static", os.path.join(HERE, "static")), ("/tiles", TILES)):   # /tiles: PMTiles by byte range (Starlette serves Range)
    if _mountable(_mount, _dir):
        app.mount(_mount, StaticFiles(directory=_dir), name=_mount.strip("/"))


# ---------------------------------------------------------------- bootstrap --

def bootstrap() -> dict | None:
    """First run: a demo workspace with an admin, a project and a saved
    search, so the portal opens on a working screen rather than an empty one."""
    if q1("select id from workspaces limit 1"):
        return None
    pw = os.environ.get("ACRE_DEMO_PASSWORD") or secrets.token_urlsafe(10)
    with _dblock:
        ws = db.create_workspace(_dbcon, "Acre Demo", DEMO_EMAIL, "Demo Admin", pw, plan="pilot")
        analyst = db.create_user(_dbcon, ws["id"], "analyst@acreai.com", "Demo Analyst", "analyst", pw)
    p = cr.parse(DEMO_CRITERIA)
    pid = x("insert into projects (workspace_id, name, description, criteria_text, profile_json, use, target_json, created_by, created, updated) values (?,?,?,?,?,?,?,?,?,?)",
            (ws["id"], "Acme Hyperscale — Central Texas", "150 MW campus, first phase 2028; three sites to LOI by Q2.", DEMO_CRITERIA, json.dumps(p), p["use"],
             json.dumps(cr.target_of(p)), ws["admin"]["id"], now(), now()))
    x("insert into saved_searches (workspace_id, project_id, name, text, profile_json, created_by, created, monitor) values (?,?,?,?,?,?,?,?)",
      (ws["id"], pid, "Acme — Central Texas 150 MW", DEMO_CRITERIA, json.dumps(p), ws["admin"]["id"], now(), 1))
    note = {"workspace": ws["name"], "admin": DEMO_EMAIL, "analyst": analyst["email"], "password": pw}
    try:
        with open(os.path.join(os.path.dirname(db.PATH), ".portal_bootstrap.json"), "w", encoding="utf-8") as fh:
            json.dump(note, fh, indent=1)
    except OSError:
        pass
    return note


# start-up: pull the screen's columns into the page cache on a daemon thread, so the first
# search after a restart is a warm one. Runs on import, so `uvicorn app:app` gets it too.
start_warm()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=8300)
    ap.add_argument("--create-workspace"); ap.add_argument("--admin"); ap.add_argument("--admin-name"); ap.add_argument("--password"); ap.add_argument("--plan", default="pilot")
    ap.add_argument("--no-bootstrap", action="store_true")
    a = ap.parse_args()
    if a.create_workspace:
        if not a.admin:
            ap.error("--admin EMAIL")
        pw = a.password or secrets.token_urlsafe(10)
        with _dblock:
            ws = db.create_workspace(_dbcon, a.create_workspace, a.admin, a.admin_name or a.admin.split("@")[0], pw, plan=a.plan)
        print(f"workspace {ws['name']} ({ws['slug']}) — admin {a.admin}, password {pw}")
        return
    if not a.no_bootstrap:
        note = bootstrap()
        if note:
            print(f"demo workspace created — sign in as {note['admin']} (or {note['analyst']}) with password {note['password']}", flush=True)
    import uvicorn
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
