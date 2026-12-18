"""The integration's API, version 1, mounted by the portal at /api/v1/integration when ACRE_INTEGRATION is on.

Every route needs a signed-in user or a bearer key (the portal's own `current`), answers only within the caller's
workspace, and checks the workspace's plan for the feature it serves (entitlements). Writes need an analyst or an
admin, and are written to the portal's activity log. Each answer carries an X-Correlation-ID (the caller's, or a
new one). A source that cannot be read makes its section unavailable, with the reason; it never fails the request.

    GET    /health                                flags and the sources' availability
    GET    /coverage?county=                      what this machine holds for a county, kind by kind
    GET    /coverage/statewide                    every county's seven kinds, and the totals
    GET    /search?county=&abstract=&block=&section=&account=&county_fips=
    GET    /projects/search?q=                    land for a project described in a sentence
    GET    /water/search?county=&aquifer=&brackish=&district=&rule=
    GET    /water/near?uid=|api=|lat=&lon=&within_mi=&demand=&unit=&days=&yield_gpm=&aquifer=   supply to investigate
    GET    /pilot?county=Martin                   the 25 tracts chosen by rule
    GET    /property/{uid}?min_acres=&max_acres=&demand=&unit=&days=&peak=&yield_gpm=
    GET    /property/{uid}/oilfield-lens
    GET    /compare?uid=&uid=...                  two to six properties side by side, no combined score
    GET    /property/{uid}/feasibility?base.price_per_acre=&...  the user's scenarios through stated formulas
    GET    /property/{uid}/report.md | report.html | report.pdf | instruments.csv | places.geojson | places.kml
                                                  | workbook.xlsx
    GET    /reviews                               the identity matches waiting for a person, with decisions made
    POST   /reviews/{match_id}                    {"uid", "decision": "confirm" | "reject", "note"}
    GET    /saved                                 properties saved in the workspace
    POST   /saved                                 {"uid", "project_id", "min_acres", "max_acres", "demand", "note"}
    GET    /property/{uid}/requests               the checklist items this workspace tracks, and their states
    POST   /property/{uid}/requests               {"item"}: track a checklist item (open)
    PATCH  /requests/{id}                         {"status", "note", "source"}: open, requested, received, verified
    GET    /saved/{id}/changes                    what changed in its records since the snapshot
    POST   /saved/{id}/snapshot                   acknowledge: the next check is held against now
    PATCH  /saved/{id}                            {"stage", "reason"}: move it along the portal's pipeline stages
    GET    /saved/{id}/history                    saved, its snapshots and its moves, newest first
    DELETE /saved/{id}
    GET    /searches                              searches kept in the workspace, each with its matches' count
    POST   /searches                              {"kind": project | water | near, "name", "params", "project_id"}
    GET    /searches/{id}/changes                 run it again: the tracts that entered or left its matches
    POST   /searches/{id}/snapshot                acknowledge: the next check is held against now
    DELETE /searches/{id}
    GET    /notices                               the workspace's notices, newest first, and how many are unread
    POST   /notices/sweep                         check each saved property and kept search; notice what changed
    POST   /notices/{id}/read

The public preview (ACRE_INTEGRATION_PREVIEW; no sign-in; a per-address allowance; ACRE_PREVIEW_ORIGINS):
    GET    /preview/coverage | /preview/check | /preview/find | /preview/demo
    POST   /preview/demo-request                  kept for the operator's workspace (ACRE_PREVIEW_WORKSPACE)
    GET    /preview/analytics | /preview/requests  for an admin of the operator's workspace
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
import time
import uuid
from typing import Callable

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, PlainTextResponse

from . import accounts as ACC
from . import compare as CMP
from . import coverage as COV
from . import entitlements as E
from . import feasibility as FEAS
from . import flags as F
from . import identity as I
from . import monitor as MON
from . import notify as NOTIFY
from . import pilot as PILOT
from . import preview as PREV
from . import report as REP
from . import search as SEARCH
from . import store
from . import workspace as WS
from .sources import acre_land as LAND
from .sources import acre_records as REC
from .sources import renovo as RENOVO

router = APIRouter(prefix="/api/v1/integration", tags=["integration"])
_h: dict[str, Callable] = {}
_cache: dict = {}
_cache_lock = threading.Lock()
CACHE_SECONDS = 600
UNITS = ("gpm", "gpd", "bbl_per_day", "afy", "mgd")


def bind(*, q, q1, x, log, current, require, project_for, con, chrome: str | None = None) -> None:
    """The portal's helpers: queries through its lock, its activity log, and its access checks; and the headless
    browser the portal prints its reports with, where it has one."""
    _h.update(q=q, q1=q1, x=x, log=log, current=current, require=require, project_for=project_for)
    _printer["chrome"] = chrome
    store.ensure(con)


_printer: dict[str, str | None] = {"chrome": None}     # the portal's headless browser, for the PDF


def _user(request: Request, feature: str) -> dict:
    if not _h:
        raise HTTPException(503, "the integration is not bound to the portal")
    u = _h["current"](request)
    plan = (u.get("workspace") or {}).get("plan")
    if not E.allowed(plan, feature):
        raise HTTPException(403, f"the workspace's plan does not include {feature}")
    return u


def _cid(request: Request, response: Response) -> str:
    cid = (request.headers.get("x-correlation-id") or "").strip()[:64] or uuid.uuid4().hex
    response.headers["X-Correlation-ID"] = cid
    return cid


def registry() -> dict:
    """Every dossier-backed property on the machine, by canonical id."""
    out = {}
    for county in sorted(os.listdir(REC.RECORDS)) if os.path.isdir(REC.RECORDS) else []:
        for did in REC.dossiers(county):
            try:
                sc = REC.scope(county, did)
                s = sc.get("survey") or {}
                uid = I.property_uid(I.survey_unit(sc.get("county_fips"), s.get("abstract"), s.get("block"),
                                                   s.get("section")))
            except (ValueError, FileNotFoundError):
                continue
            out[uid] = {"county": sc.get("county"), "dossier": did, "title": sc.get("title"),
                        "accounts": [a["apn"] for a in sc.get("accounts") or []]}
    return out


CAD_UID = re.compile(r"^tx:(48\d{3}):cad:([A-Za-z0-9.-]+)$")


def _resolve(uid: str) -> dict:
    """A researched property by its canonical id; or a property known by an appraisal account
    ('tx:48317:cad:<account>'), built from the inventory. An account a dossier holds resolves to the dossier."""
    reg = registry()
    hit = reg.get(uid)
    if hit:
        return hit
    m = CAD_UID.match(uid or "")
    county = REC.county_name(m.group(1)) if m else None
    if m and county:
        account = m.group(2)
        for duid, d in reg.items():
            if d["county"].lower() == county.lower() and account in d["accounts"]:
                return dict(d, uid=duid)
        group = REC.outline_group(county, account)
        if group:
            accounts = [account] + [r["account"] for r in group if r["account"] != account]
            return {"county": county, "dossier": None, "kind": "account", "accounts": accounts, "uid": uid,
                    "title": f"Appraisal account {account}, {county} County"}
    raise HTTPException(404, "no such property")


def _params(min_acres, max_acres, demand, unit, days, peak, yield_gpm) -> dict:
    for name, v in (("min_acres", min_acres), ("max_acres", max_acres), ("demand", demand), ("days", days),
                    ("yield_gpm", yield_gpm)):
        if v is not None and (v < 0 or v > 1e9):
            raise HTTPException(422, f"{name} is out of range")
    if demand is not None and unit not in UNITS:
        raise HTTPException(422, f"unit is one of {', '.join(UNITS)}")
    if peak is not None and not 1.0 <= peak <= 20.0:
        raise HTTPException(422, "peak is a factor from 1 to 20")
    dem = None
    if demand:
        dem = {"value": demand, "unit": unit, "days": days, "peak_factor": peak or 1.0, "well_yield_gpm": yield_gpm}
    return {"min_acres": min_acres, "max_acres": max_acres, "demand": dem}


def _workspace(hit: dict, p: dict) -> dict:
    key = (hit["county"], hit.get("dossier") or ",".join(hit["accounts"]), json.dumps(p, sort_keys=True))
    with _cache_lock:
        got = _cache.get(key)
        if got and time.time() - got[0] < CACHE_SECONDS:
            return json.loads(got[1])
    ws = (WS.build(hit["county"], hit["dossier"], **p) if hit.get("dossier")
          else ACC.build(hit["county"], hit["accounts"], **p))
    frozen = json.dumps(ws)
    with _cache_lock:
        _cache[key] = (time.time(), frozen)
        while len(_cache) > 64:
            _cache.pop(next(iter(_cache)))
    return json.loads(frozen)


def _restrict(ws: dict, plan: str | None) -> dict:
    """The tabs a plan does not include, replaced by their restriction. Each request has its own copy."""
    for tab, feature in (("minerals", "minerals"), ("title", "title")):
        if not E.allowed(plan, feature):
            ws["tabs"][tab] = {"availability": {"status": "restricted", "reason": "not in the plan"}}
    return ws


def _with_reviews(ws: dict, workspace_id: int) -> dict:
    """The workspace's crosswalk with this workspace's review decisions applied: a decided match leaves the queue
    and carries the decision. The decisions are the workspace's own; another workspace's never apply."""
    rows = _h["q"]("select match_id, decision, note, at, reviewer_id from integ_reviews where workspace_id=? and uid=? "
                   "order by at", (workspace_id, ws["uid"]))
    if not rows:
        return ws
    last = {r["match_id"]: r for r in rows}
    cw = ws["identity"]["crosswalk"]
    for m in cw["matches"]:
        r = last.get(m["id"])
        if r:
            m["verification"] = "confirmed" if r["decision"] == "confirm" else "rejected"
            m["needs_review"] = False
            m["linked"] = r["decision"] == "confirm"
            m["decided_at"] = r["at"]
            m["decided_by"] = r["reviewer_id"]
            m["decision_note"] = r["note"] or ""
    cw["review_queue"] = [m["id"] for m in cw["matches"] if m["needs_review"]]
    return ws


@router.get("/health")
def health(request: Request, response: Response):
    _cid(request, response)
    _user(request, "land")
    client = RENOVO.RenovoClient(F.renovo_url(), timeout=2.0, retries=0)
    return {"flags": F.snapshot(), "sources": {
        "acre.records": {"status": "available" if registry() else "unavailable"},
        "acre.overlays": {"status": "available" if os.path.isdir(os.path.join(LAND.ROOT, "data", "overlays"))
                          else "unavailable"},
        "renovo": client.health().to_dict()}}


@router.get("/coverage")
def coverage(request: Request, response: Response, county: str):
    """What this machine holds for one county, kind by kind (parcel maps, mineral data, clerk indexes, document
    images, title research, water evidence, infrastructure data), each with its status and the parts it is made
    of. Counts and dates only: no record's content, so no party's name."""
    cid = _cid(request, response)
    _user(request, "land")
    one = COV.county(county)
    if one is None:
        raise HTTPException(404, f"{county.strip()[:60]!r} is not a Texas county")
    return {"county": one["county"], "fips": one["fips"], "families": one["categories"], "note": one["note"],
            "correlation_id": cid}


@router.get("/coverage/statewide")
def coverage_statewide(request: Request, response: Response):
    """Every county's seven kinds by status, and how many counties hold each kind at each status."""
    cid = _cid(request, response)
    _user(request, "land")
    return {**COV.statewide(), "correlation_id": cid}


def _account_hit(uid: str, hit: dict, account: str) -> dict:
    """A roll account found in a dossier's scope is said the way the property's crosswalk says it: an account sits
    on the tract by the outline it was drawn on, which is evidence and not proof, so the hit carries the
    crosswalk's own method, confidence and conflicts, and stays open for review."""
    sc = REC.scope(hit["county"], hit["dossier"])
    _, _, cw = WS.identity_for(hit["county"], hit["dossier"], sc, WS._wells_with_surveys(hit["county"], hit["dossier"]))
    m = next((m for m in cw.to_dict()["matches"]
              if m["identifier"]["kind"] == "cad_account" and m["identifier"]["value"] == account), None)
    out = {"uid": uid, "title": hit["title"], "county": hit["county"], "matched": ["cad_account"]}
    if m is None:
        return {**out, "method": "spatial_overlap", "confidence": I.METHODS["spatial_overlap"][0],
                "needs_review": True, "conflicts": []}
    return {**out, "method": m["method"], "confidence": m["confidence"], "needs_review": m["needs_review"],
            "conflicts": m["conflicts"]}


@router.get("/search")
def search(request: Request, response: Response, county: str | None = None, abstract: str | None = None,
           block: str | None = None, section: str | None = None, account: str | None = None,
           county_fips: str | None = None):
    _cid(request, response)
    _user(request, "land")
    if not any((abstract, block, section, account)):
        raise HTTPException(422, "search by abstract, block, section or account")
    out = _find(county, abstract, block, section, account, county_fips)
    return {"query": {"county": county, "abstract": abstract, "block": block, "section": section,
                      "account": account}, "results": out,
            "renovo": {"status": "not_configured" if not F.renovo_url() else "not queried"}}


def _find(county: str | None, abstract: str | None, block: str | None, section: str | None, account: str | None,
          county_fips: str | None) -> list[dict]:
    """The properties a survey unit or an account names: dossiers first, then the inventory's accounts."""
    fips = I.norm_fips(county_fips) if county_fips else (REC.county_fips(county) if county else None)
    if (county or county_fips) and not fips:
        raise HTTPException(404, "no such county")
    want = I.survey_unit(fips, abstract, block, section)
    out = []
    for uid, hit in registry().items():
        if fips and REC.county_fips(hit["county"]) != fips:
            continue
        if account:
            if account.strip() in hit["accounts"]:
                out.append(_account_hit(uid, hit, account.strip()))
            continue
        sc = REC.scope(hit["county"], hit["dossier"])
        s = sc.get("survey") or {}
        theirs = I.survey_unit(sc.get("county_fips"), s.get("abstract"), s.get("block"), s.get("section"))
        cmp = I.compare_units({k: v for k, v in want.items() if v}, theirs)
        if cmp["conflict"] or not cmp["agree"]:
            continue
        given = [k for k in ("abstract", "block", "section") if want.get(k)]
        if not all(k in cmp["agree"] for k in given):
            continue
        out.append({"uid": uid, "title": hit["title"], "county": hit["county"],
                    "method": cmp["method"] or "survey_partial", "matched": cmp["agree"],
                    "confidence": "high" if cmp["method"] == "survey_section" else "medium"})
    if account and not out:
        for row in REC.find_account(account, county):
            fips = REC.county_fips(row["county"])
            if fips:
                out.append({"uid": I.property_uid(county_fips=fips, cad_account=row["account"]),
                            "title": f"Appraisal account {row['account']}, {row['county']} County",
                            "county": row["county"], "kind": "account", "method": "exact_identifier",
                            "matched": ["cad_account"], "confidence": "high", "needs_review": False,
                            "conflicts": [], "note": "no research dossier: built from the inventory and the records"})
    return out


_search_cache: dict = {}


def _cached(key: tuple, fn):
    with _cache_lock:
        got = _search_cache.get(key)
    if got and time.time() - got[0] < CACHE_SECONDS:
        return json.loads(got[1])
    out = fn()
    with _cache_lock:
        _search_cache[key] = (time.time(), json.dumps(out))
        while len(_search_cache) > 64:
            _search_cache.pop(next(iter(_search_cache)))
    return out


@router.get("/projects/search")
def project_search(request: Request, response: Response, q: str | None = None, county: str | None = None,
                   min_acres: float | None = None, max_acres: float | None = None, water_afy: float | None = None,
                   limit: int = 25):
    """A project's requirement, in a sentence or in fields, held against every outline of the named counties."""
    cid = _cid(request, response)
    _user(request, "land")
    return {**_run_project(q, county, min_acres, max_acres, water_afy, limit), "correlation_id": cid}


def _run_project(q: str | None, county: str | None, min_acres: float | None, max_acres: float | None,
                 water_afy: float | None, limit: int, *, only_uids: bool = False) -> dict:
    for name, v in (("min_acres", min_acres), ("max_acres", max_acres), ("water_afy", water_afy)):
        if v is not None and (v < 0 or v > 1e9):
            raise HTTPException(422, f"{name} is out of range")
    counties = [c for c in (county or "").split(",") if c.strip()] or None

    def run():
        return SEARCH.project((q or "")[:500] or None, counties=counties, acres_min=min_acres, acres_max=max_acres,
                              water_afy=water_afy, limit=limit, only_uids=only_uids)
    key = ("project", (q or "")[:500], tuple(counties or ()), min_acres, max_acres, water_afy, max(1, min(limit, 200)))
    try:
        return run() if only_uids else _cached(key, run)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.get("/water/search")
def water_search(request: Request, response: Response, county: str, aquifer: str | None = None,
                 brackish: bool | None = None, district: str | None = None, rule: str | None = None,
                 min_acres: float | None = None, limit: int = 100):
    """The water evidence at each outline's point in a county, narrowed by its facts: never a supply claim."""
    cid = _cid(request, response)
    _user(request, "water.advanced")
    return {**_run_water(county, aquifer, brackish, district, rule, min_acres, limit), "correlation_id": cid}


def _run_water(county: str, aquifer: str | None, brackish: bool | None, district: str | None, rule: str | None,
               min_acres: float | None, limit: int, *, only_uids: bool = False) -> dict:
    if rule not in (None, "", "no_cap", "cap"):
        raise HTTPException(422, "rule is no_cap or cap")
    if not REC.county_fips(county):
        raise HTTPException(404, "no such county")

    def run():
        return SEARCH.water(county, aquifer=(aquifer or None), brackish=brackish, district=(district or None),
                            rule=(rule or None), acres_min=min_acres, limit=limit, only_uids=only_uids)
    key = ("water", county.strip().lower(), (aquifer or "")[:60], brackish, (district or "")[:80], rule or None,
           min_acres, max(1, min(limit, 500)))
    return run() if only_uids else _cached(key, run)


WELL_API = re.compile(r"^\s*(?:42[- ]?)?(\d{3})[- ]?(\d{5})\s*$")


def _near_center(uid: str | None, api: str | None, lat: float | None,
                 lon: float | None) -> tuple[tuple[float, float], dict, str | None]:
    """The point a supply search runs around: a property's, a Commission well's, or one given in Texas."""
    given = [x for x in (uid or None, api or None, (lat, lon) if lat is not None or lon is not None else None) if x]
    if len(given) != 1:
        raise HTTPException(422, "give one place: uid, api, or lat and lon")
    if uid:
        hit = _resolve(uid)
        pt = SEARCH.point_of(hit["county"], hit["accounts"])
        if not pt:
            raise HTTPException(422, "no point is held for that property")
        return pt, {"uid": uid, "title": hit.get("title"), "county": hit["county"]}, uid
    if api:
        m = WELL_API.match(api)
        if not m:
            raise HTTPException(422, "an API number is 42-ccc-nnnnn")
        w = REC.well_point(m.group(1), m.group(2))
        if not w:
            raise HTTPException(404, "no such well in the county's well store")
        return w["point"], {"api10": w["api10"], "county": w["county"]}, None
    if lat is None or lon is None or not (25.8 <= lat <= 36.6 and -106.7 <= lon <= -93.5):
        raise HTTPException(422, "a point is a latitude and longitude in Texas")
    return (lat, lon), {"given": "a point"}, None


@router.get("/water/near")
def water_near(request: Request, response: Response, uid: str | None = None, api: str | None = None,
               lat: float | None = None, lon: float | None = None, within_mi: float = 10.0,
               demand: float | None = None, unit: str = "gpd", days: float | None = None, peak: float | None = None,
               yield_gpm: float | None = None, aquifer: str | None = None, min_acres: float | None = None,
               limit: int = 25):
    """Tracts within a radius of a property, a well or a point, as places to investigate for a supply of the
    stated demand: the evidence at each and the questions to ask, never a supply claim."""
    cid = _cid(request, response)
    _user(request, "water.advanced")
    out = _run_near(uid, api, lat, lon, within_mi, demand, unit, days, peak, yield_gpm, aquifer, min_acres, limit)
    return {**out, "correlation_id": cid}


def _run_near(uid: str | None, api: str | None, lat: float | None, lon: float | None, within_mi: float,
              demand: float | None, unit: str, days: float | None, peak: float | None, yield_gpm: float | None,
              aquifer: str | None, min_acres: float | None, limit: int, *, only_uids: bool = False) -> dict:
    if not 0 < within_mi <= SEARCH.MAX_MI:
        raise HTTPException(422, f"within_mi is above nought and at most {SEARCH.MAX_MI:g}")
    if min_acres is not None and not 0 <= min_acres <= 1e7:
        raise HTTPException(422, "min_acres is out of range")
    dem = _params(None, None, demand, unit, days, peak, yield_gpm)["demand"]
    center, about, exclude = _near_center(uid, api, lat, lon)
    lim = max(1, min(limit, 50))

    def run():
        return SEARCH.water_near(center, within_mi=within_mi, demand=dem, aquifer=aquifer[:60] if aquifer else None,
                                 acres_min=min_acres, limit=lim, exclude_uid=exclude,
                                 exclude_point=exclude is not None, only_uids=only_uids)
    key = ("near", round(center[0], 6), round(center[1], 6), exclude, within_mi, json.dumps(dem, sort_keys=True),
           (aquifer or "")[:60], min_acres, lim)
    try:
        out = run() if only_uids else _cached(key, run)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if "center" in out:
        out["center"].update(about)
    return out


_pilot_cache: dict = {}


@router.get("/pilot")
def pilot(request: Request, response: Response, county: str = "Martin"):
    """The pilot's tracts, chosen by rule from the records, with the reason each was chosen."""
    _cid(request, response)
    _user(request, "land")
    if county.strip().lower() != "martin":
        raise HTTPException(404, "the pilot is of Martin County")
    man = PILOT.manifest()
    if man:
        return {**man, "from": "data/integration/martin_pilot.json"}
    with _cache_lock:
        got = _pilot_cache.get("martin")
    if not got or time.time() - got[0] > CACHE_SECONDS:
        got = (time.time(), PILOT.select("Martin"))
        with _cache_lock:
            _pilot_cache["martin"] = got
    return {**got[1], "from": "computed now"}


@router.get("/property/{uid}")
def property_workspace(request: Request, response: Response, uid: str, min_acres: float | None = None,
                       max_acres: float | None = None, demand: float | None = None, unit: str = "gpd",
                       days: float | None = None, peak: float | None = None, yield_gpm: float | None = None):
    cid = _cid(request, response)
    u = _user(request, "land")
    hit = _resolve(uid)
    ws = _with_reviews(_workspace(hit, _params(min_acres, max_acres, demand, unit, days, peak, yield_gpm)),
                       u["workspace_id"])
    ws = _restrict(ws, (u.get("workspace") or {}).get("plan"))
    ws["correlation_id"] = cid
    return ws


@router.get("/compare")
def compare(request: Request, response: Response, min_acres: float | None = None, max_acres: float | None = None,
            demand: float | None = None, unit: str = "gpd", days: float | None = None, peak: float | None = None,
            yield_gpm: float | None = None):
    """Two to six properties side by side (uid repeated), each read from its own workspace with this workspace's
    review decisions and plan; the columns keep the order asked."""
    cid = _cid(request, response)
    u = _user(request, "land")
    uids = list(dict.fromkeys(x for x in request.query_params.getlist("uid") if x))
    if not 2 <= len(uids) <= 6:
        raise HTTPException(422, "compare two to six properties: uid=...&uid=...")
    p = _params(min_acres, max_acres, demand, unit, days, peak, yield_gpm)
    plan = (u.get("workspace") or {}).get("plan")
    wss = [_restrict(_with_reviews(_workspace(_resolve(x), p), u["workspace_id"]), plan) for x in uids]
    return CMP.compare(wss) | {"correlation_id": cid}


_lens_cache: dict = {}


def _lens(hit: dict) -> dict:
    """The oilfield lens at the tract's point, cached like the workspace. The point and the district stamp are the
    ones the workspace reads: the parcel inventory's centroid of the accounts' outline, stamped where it lies."""
    key = (hit["county"], hit.get("dossier") or ",".join(hit["accounts"]))
    with _cache_lock:
        got = _lens_cache.get(key)
        if got and time.time() - got[0] < CACHE_SECONDS:
            return json.loads(got[1])
    if hit.get("dossier"):
        cen = next((a["centroid"] for a in REC.accounts_for_acreage(hit["county"], hit["dossier"])
                    if a.get("centroid")), None)
    else:
        cen = next(((r["lat"], r["lon"]) for r in REC.outline_group(hit["county"], hit["accounts"][0])
                    if r["lat"] is not None), None)
    gcd = None
    if cen:
        try:
            gcd = LAND.stamps(cen[0], cen[1]).get("parcel.gcd")
        except Exception:                                           # noqa: BLE001
            gcd = None
    out = LAND.oilfield_lens(cen[0] if cen else None, cen[1] if cen else None, hit["county"], gcd)
    frozen = json.dumps(out)
    with _cache_lock:
        _lens_cache[key] = (time.time(), frozen)
        while len(_lens_cache) > 64:
            _lens_cache.pop(next(iter(_lens_cache)))
    return json.loads(frozen)


@router.get("/property/{uid}/oilfield-lens")
def property_oilfield_lens(request: Request, response: Response, uid: str):
    cid = _cid(request, response)
    _user(request, "water.advanced")
    hit = _resolve(uid)
    return {"uid": uid, **_lens(hit), "correlation_id": cid}


def _report_ws(request: Request, uid: str, lens: bool = False,
               scenarios: bool = False) -> tuple[dict, dict]:
    """The workspace a report is written from; lens: the written reports carry the oilfield lens (when the plan
    has advanced water), the CSV and the places file do not wait for it; scenarios: the user's feasibility
    scenarios are worked in (the written reports and the workbook)."""
    u = _user(request, "reports")
    hit = _resolve(uid)
    qp = request.query_params

    def f(k: str) -> float | None:
        try:
            return float(qp[k]) if qp.get(k) else None
        except ValueError:
            raise HTTPException(422, f"{k} is a number")
    p = _params(f("min_acres"), f("max_acres"), f("demand"), qp.get("unit", "gpd"), f("days"), f("peak"),
                f("yield_gpm"))
    plan = (u.get("workspace") or {}).get("plan")
    ws = _restrict(_with_reviews(_workspace(hit, p), u["workspace_id"]), plan)
    if lens and E.allowed(plan, "water.advanced"):
        ws["tabs"]["water"]["oilfield_lens"] = _lens(hit)
    tracked = {r["item"]: r["status"] for r in _tracked(u["workspace_id"], uid)}
    for c in ws.get("checklist") or []:
        if c["item"] in tracked:
            c["tracked"] = tracked[c["item"]]
    if lens or scenarios:
        fz = _feasibility(qp, ws)
        if fz["scenarios"]:
            ws["tabs"]["financial"]["feasibility"] = fz
    _h["log"](u["workspace_id"], u.get("id"), f"integration report of {uid}")
    return u, ws


REQUEST_MOVES = {"open": ("requested",), "requested": ("received", "open"), "received": ("verified", "requested"),
                 "verified": ("received",)}


def _tracked(workspace_id: int, uid: str) -> list[dict]:
    return _h["q"]("select id, item, why, kind, status, note, source, created, updated from integ_requests "
                   "where workspace_id=? and uid=? order by id", (workspace_id, uid))


@router.get("/property/{uid}/requests")
def property_requests(request: Request, response: Response, uid: str):
    """The checklist items this workspace tracks for the property, each with its state, note and source."""
    cid = _cid(request, response)
    u = _user(request, "land")
    _resolve(uid)
    return {"uid": uid, "requests": _tracked(u["workspace_id"], uid), "moves": REQUEST_MOVES,
            "note": "tracked here only: nothing is sent, and a request is verified only with the source named",
            "correlation_id": cid}


@router.post("/property/{uid}/requests")
async def property_request_add(request: Request, response: Response, uid: str, min_acres: float | None = None,
                               max_acres: float | None = None, demand: float | None = None, unit: str = "gpd",
                               days: float | None = None, peak: float | None = None,
                               yield_gpm: float | None = None):
    """Track one item of the property's checklist (as read with the page's parameters), starting open."""
    cid = _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    try:
        d = await request.json()
    except ValueError:
        d = None
    item = str((d or {}).get("item") or "").strip() if isinstance(d, dict) else ""
    ws = _workspace(_resolve(uid), _params(min_acres, max_acres, demand, unit, days, peak, yield_gpm))
    row = next((c for c in ws.get("checklist") or [] if c["item"] == item), None)
    if row is None:
        raise HTTPException(422, "that is not an item of this property's checklist")
    if _h["q1"]("select id from integ_requests where workspace_id=? and uid=? and item=?",
                (u["workspace_id"], uid, item)):
        raise HTTPException(409, "that item is already tracked")
    now = time.time()
    rid = _h["x"]("insert into integ_requests (workspace_id, uid, item, why, kind, status, created_by, created, "
                  "updated) values (?,?,?,?,?,?,?,?,?)", (u["workspace_id"], uid, item, row.get("why"),
                                                          row.get("kind"), "open", u.get("id"), now, now))
    _h["log"](u["workspace_id"], u.get("id"), f"integration: tracking a checklist item of {uid}")
    return {"id": rid, "uid": uid, "item": item, "status": "open", "correlation_id": cid}


@router.patch("/requests/{rid}")
async def request_move(request: Request, response: Response, rid: int):
    """Move a tracked item along (open, requested, received, verified, and back a step), with a note; verified
    needs the source the answer came from."""
    cid = _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    row = _h["q1"]("select * from integ_requests where id=? and workspace_id=?", (rid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "no such request")
    try:
        d = await request.json()
    except ValueError:
        d = None
    d = d if isinstance(d, dict) else {}
    status = d.get("status") or row["status"]
    if status != row["status"] and status not in REQUEST_MOVES[row["status"]]:
        raise HTTPException(422, f"a request that is {row['status']} moves to "
                                 f"{' or '.join(REQUEST_MOVES[row['status']])}")
    note = str(d["note"])[:2000] if "note" in d else row.get("note")
    source = str(d["source"]).strip()[:500] if "source" in d else row.get("source")
    if status == "verified" and not (source or "").strip():
        raise HTTPException(422, "a request is verified only with the source the answer came from")
    _h["x"]("update integ_requests set status=?, note=?, source=?, updated=? where id=? and workspace_id=?",
            (status, note, source, time.time(), rid, u["workspace_id"]))
    _h["log"](u["workspace_id"], u.get("id"), f"integration: a checklist item of {row['uid']} is {status}")
    return {"id": rid, "status": status, "note": note, "source": source, "correlation_id": cid}


def _feasibility(qp, ws: dict) -> dict:
    scenarios, problems = FEAS.parse(dict(qp))
    if problems:
        raise HTTPException(422, "; ".join(problems))
    t = ws.get("tabs") or {}
    dem = (t.get("water") or {}).get("demand") or {}
    return FEAS.model(scenarios, (t.get("overview") or {}).get("acreage") or {}, (dem.get("average") or {}).get("afy"))


@router.get("/property/{uid}/feasibility")
def property_feasibility(request: Request, response: Response, uid: str, min_acres: float | None = None,
                         max_acres: float | None = None, demand: float | None = None, unit: str = "gpd",
                         days: float | None = None, peak: float | None = None, yield_gpm: float | None = None):
    """The user's own scenarios (low, base, high; keys like base.price_per_acre) worked through stated formulas on
    the property's acreage by each measure and the project's water demand. The platform supplies no price or cost."""
    cid = _cid(request, response)
    _user(request, "land")
    ws = _workspace(_resolve(uid), _params(min_acres, max_acres, demand, unit, days, peak, yield_gpm))
    return _feasibility(request.query_params, ws) | {"uid": uid, "correlation_id": cid}


@router.get("/property/{uid}/report.md")
def report_md(request: Request, response: Response, uid: str):
    _cid(request, response)
    _, ws = _report_ws(request, uid, lens=True)
    return PlainTextResponse(REP.markdown(ws), media_type="text/markdown", headers=dict(response.headers))


@router.get("/property/{uid}/report.html")
def report_html(request: Request, response: Response, uid: str):
    _cid(request, response)
    _, ws = _report_ws(request, uid, lens=True)
    return HTMLResponse(REP.to_html(ws), headers=dict(response.headers))


@router.get("/property/{uid}/instruments.csv")
def report_csv(request: Request, response: Response, uid: str):
    _cid(request, response)
    _, ws = _report_ws(request, uid)
    return PlainTextResponse(REP.instruments_csv(ws), media_type="text/csv", headers=dict(response.headers))


@router.get("/property/{uid}/places.geojson")
def report_geojson(request: Request, response: Response, uid: str):
    _cid(request, response)
    _, ws = _report_ws(request, uid)
    return PlainTextResponse(REP.geojson(ws), media_type="application/geo+json", headers=dict(response.headers))


@router.get("/property/{uid}/places.kml")
def report_kml(request: Request, response: Response, uid: str):
    _cid(request, response)
    _, ws = _report_ws(request, uid)
    return Response(REP.kml(ws), media_type="application/vnd.google-earth.kml+xml",
                    headers={**dict(response.headers), "content-disposition": 'attachment; filename="places.kml"'})


@router.get("/property/{uid}/workbook.xlsx")
def report_xlsx(request: Request, response: Response, uid: str):
    _cid(request, response)
    _, ws = _report_ws(request, uid, scenarios=True)
    return Response(REP.workbook(ws),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={**dict(response.headers), "content-disposition": 'attachment; filename="property.xlsx"'})


@router.get("/property/{uid}/report.pdf")
def report_pdf(request: Request, response: Response, uid: str):
    """The printable report printed to PDF by the headless browser the portal prints its own reports with."""
    _cid(request, response)
    chrome = _printer["chrome"]
    if not chrome:
        raise HTTPException(501, "no headless browser on this host: print the HTML report from a browser")
    _, ws = _report_ws(request, uid, lens=True)
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "report.html"), os.path.join(d, "report.pdf")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(REP.to_html(ws))
        flags = ["--headless=new", "--disable-gpu", "--no-pdf-header-footer"] + (
            [] if os.environ.get("ACRE_CHROME_SANDBOX") == "1" else ["--no-sandbox"])
        subprocess.run([chrome, *flags, f"--print-to-pdf={out}", "file://" + src], check=False, timeout=120,
                       capture_output=True)
        if not os.path.exists(out):
            raise HTTPException(500, "the browser did not produce a PDF")
        with open(out, "rb") as fh:
            body = fh.read()
    return Response(body, media_type="application/pdf",
                    headers={**dict(response.headers), "content-disposition": 'inline; filename="report.pdf"'})


def _crosswalk(uid: str, hit: dict) -> dict:
    """The property's crosswalk alone, without building its workspace: what the review queue needs."""
    if not hit.get("dossier"):
        return {"uid": uid, "identity": {"crosswalk": ACC.crosswalk(hit["county"], hit["accounts"])[1].to_dict()}}
    sc = REC.scope(hit["county"], hit["dossier"])
    _, _, cw = WS.identity_for(hit["county"], hit["dossier"], sc, WS._wells_with_surveys(hit["county"], hit["dossier"]))
    return {"uid": uid, "identity": {"crosswalk": cw.to_dict()}}


@router.get("/reviews")
def reviews(request: Request, response: Response, uid: str | None = None):
    _cid(request, response)
    u = _user(request, "land")
    queue = []
    props = registry()
    if uid is not None:
        props = {uid: _resolve(uid)}
    for uid_, hit in props.items():
        ws = _with_reviews(_crosswalk(uid_, hit), u["workspace_id"])
        for m in ws["identity"]["crosswalk"]["matches"]:
            if m["needs_review"] or m.get("decided_at"):
                queue.append({"uid": uid_, "title": hit["title"], **{k: m[k] for k in (
                    "id", "identifier", "method", "confidence", "conflicts", "evidence", "verification",
                    "needs_review")}, **{k: m[k] for k in ("decided_at", "decided_by", "decision_note") if k in m}})
    return {"matches": queue}


@router.post("/reviews/{match_id}")
async def decide(request: Request, response: Response, match_id: str):
    _cid(request, response)
    u = _user(request, "reviews.write")
    _h["require"](u, "admin", "analyst")
    body = await request.json()
    uid, decision = str(body.get("uid") or ""), str(body.get("decision") or "")
    if decision not in ("confirm", "reject"):
        raise HTTPException(422, "decision is confirm or reject")
    hit = _resolve(uid)
    ws = _crosswalk(uid, hit)
    if not any(m["id"] == match_id for m in ws["identity"]["crosswalk"]["matches"]):
        raise HTTPException(404, "no such match for that property")
    note = str(body.get("note") or "")[:2000]
    rid = _h["x"]("insert into integ_reviews (workspace_id, match_id, uid, decision, reviewer_id, note, at) "
                  "values (?,?,?,?,?,?,?)",
                  (u["workspace_id"], match_id, uid, decision, u.get("id"), note, time.time()))
    _h["log"](u["workspace_id"], u.get("id"), f"integration review: {decision} match {match_id} of {uid}")
    return {"id": rid, "match_id": match_id, "decision": decision}


# the portal's own pipeline stages (platform/portal/db.py STAGES; the suite holds them equal), in its own words
STAGES = ("identified", "viewed", "contacted", "interested", "loi", "diligence", "rejected", "closed")
STAGE_LABEL = {"identified": "identified", "viewed": "viewed", "contacted": "contacted",
               "interested": "owner interested", "loi": "LOI", "diligence": "diligence", "rejected": "rejected",
               "closed": "closed"}


def _last_moves(workspace_id: int) -> dict:
    """Each saved property's latest move along the pipeline in the workspace, by saved id."""
    out = {}
    for m in _h["q"]("select * from integ_stage_moves where workspace_id=? order by at, id", (workspace_id,)):
        out[m["saved_id"]] = m
    return out


@router.get("/saved")
def saved(request: Request, response: Response):
    _cid(request, response)
    u = _user(request, "land")
    rows = _h["q"]("select * from integ_saved where workspace_id=? order by at desc", (u["workspace_id"],))
    if u.get("role") == "external":
        rows = [r for r in rows if r.get("project_id") and _allowed_project(u, r["project_id"])]
    moves = _last_moves(u["workspace_id"])
    for r in rows:
        for k in ("requirement_json", "demand_json"):
            r[k.removesuffix("_json")] = json.loads(r.pop(k) or "null")
        m = moves.get(r["id"])
        r["stage"] = m["to_stage"] if m else "identified"
        r["stage_at"] = m["at"] if m else r["at"]
        r["stage_reason"] = m["reason"] if m else None
    return {"saved": rows, "stages": [{"id": s, "label": STAGE_LABEL[s]} for s in STAGES]}


def _allowed_project(u: dict, pid: int) -> bool:
    try:
        _h["project_for"](u, pid)
        return True
    except HTTPException:
        return False


@router.post("/saved")
async def save(request: Request, response: Response):
    _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    body = await request.json()
    uid = str(body.get("uid") or "")
    hit = _resolve(uid)
    pid = body.get("project_id")
    if pid is not None:
        if not (isinstance(pid, int) and not isinstance(pid, bool)):
            raise HTTPException(400, "project_id is a project's id")
        _h["project_for"](u, pid)
    req = {k: body.get(k) for k in ("min_acres", "max_acres") if body.get(k) is not None}
    dem = body.get("demand") if isinstance(body.get("demand"), dict) else None
    sid = _h["x"]("insert into integ_saved (workspace_id, project_id, uid, county, dossier, requirement_json, "
                  "demand_json, note, created_by, at) values (?,?,?,?,?,?,?,?,?,?)",
                  (u["workspace_id"], pid, uid, hit["county"], hit["dossier"], json.dumps(req or None),
                   json.dumps(dem), str(body.get("note") or "")[:2000], u.get("id"), time.time()))
    _snap(u, sid, uid, hit)
    _h["log"](u["workspace_id"], u.get("id"), f"integration: saved {uid}" + (f" to project {pid}" if pid else ""))
    return {"id": sid, "uid": uid, "project_id": pid}


def _snap(u: dict, sid: int, uid: str, hit: dict) -> dict:
    """Keep what the saved property's records say now, for a later check to be held against."""
    snap = MON.snapshot(_workspace(hit, _params(None, None, None, "gpd", None, None, None)))
    _h["x"]("insert into integ_snapshots (workspace_id, saved_id, uid, taken_by, at, snapshot_json) "
            "values (?,?,?,?,?,?)", (u["workspace_id"], sid, uid, u.get("id"), time.time(), json.dumps(snap)))
    return snap


def _saved_row(u: dict, sid: int) -> dict:
    row = _h["q1"]("select * from integ_saved where id=? and workspace_id=?", (sid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "no such saved property")
    if u.get("role") == "external" and not (row.get("project_id") and _allowed_project(u, row["project_id"])):
        raise HTTPException(404, "no such saved property")
    return row


@router.get("/saved/{sid}/changes")
def saved_changes(request: Request, response: Response, sid: int):
    """What has changed in a saved property's records since its snapshot: each fact that differs, before and after.
    Only changes observed in the records held here are reported, and nothing is sent anywhere."""
    cid = _cid(request, response)
    u = _user(request, "land")
    row = _saved_row(u, sid)
    last = _h["q1"]("select * from integ_snapshots where workspace_id=? and saved_id=? order by at desc, id desc",
                    (u["workspace_id"], sid))
    hit = _resolve(row["uid"])
    now = MON.snapshot(_workspace(hit, _params(None, None, None, "gpd", None, None, None)))
    if not last:
        return {"saved_id": sid, "uid": row["uid"], "since": None, "changes": [], "current": now,
                "note": "no snapshot was kept for this saved property; take one to watch it", "correlation_id": cid}
    before = json.loads(last["snapshot_json"])
    return {"saved_id": sid, "uid": row["uid"], "since": before.get("taken"), "changes": MON.compare(before, now),
            "checked": now["taken"], "correlation_id": cid,
            "note": "only changes observed between two reads of the records held here; nothing is sent"}


@router.post("/saved/{sid}/snapshot")
def saved_snapshot(request: Request, response: Response, sid: int):
    """Acknowledge the saved property's records as they are now: the next check is held against this read."""
    cid = _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    row = _saved_row(u, sid)
    snap = _snap(u, sid, row["uid"], _resolve(row["uid"]))
    _h["log"](u["workspace_id"], u.get("id"), f"integration: snapshot of saved {row['uid']}")
    return {"saved_id": sid, "taken": snap["taken"], "correlation_id": cid}


@router.patch("/saved/{sid}")
async def saved_stage(request: Request, response: Response, sid: int):
    """Move a saved property along the pipeline: to any of the portal's stages, saying why (which rejecting or
    closing it needs). Each move is kept; nothing is sent."""
    cid = _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    row = _saved_row(u, sid)
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(422, "a move is an object")
    stage = body.get("stage")
    if stage not in STAGES:
        raise HTTPException(422, f"stage is one of {', '.join(STAGES)}")
    reason = " ".join(str(body.get("reason") or "").split())[:500]
    if stage in ("rejected", "closed") and not reason:
        raise HTTPException(422, f"say why it was {stage}")
    last = _h["q1"]("select to_stage from integ_stage_moves where workspace_id=? and saved_id=? "
                    "order by at desc, id desc", (u["workspace_id"], sid))
    was = last["to_stage"] if last else "identified"
    if stage == was:
        raise HTTPException(409, f"it is already {STAGE_LABEL[stage]}")
    t = time.time()
    _h["x"]("insert into integ_stage_moves (workspace_id, saved_id, at, user_id, from_stage, to_stage, reason) "
            "values (?,?,?,?,?,?,?)", (u["workspace_id"], sid, t, u.get("id"), was, stage, reason or None))
    _h["log"](u["workspace_id"], u.get("id"), f"integration: saved {row['uid']} moved {was} to {stage}")
    return {"saved_id": sid, "from": was, "stage": stage, "reason": reason or None, "at": t, "correlation_id": cid}


@router.get("/saved/{sid}/history")
def saved_history(request: Request, response: Response, sid: int):
    """A saved property's history, newest first, from its own rows: when it was saved, each snapshot of its records
    kept, and each move along the pipeline. No one is named: each entry is the caller's own or another member's."""
    cid = _cid(request, response)
    u = _user(request, "land")
    row = _saved_row(u, sid)
    me = u.get("id")
    ev: list[dict] = [{"at": row["at"], "kind": "saved", "to": "identified", "by_you": row.get("created_by") == me}]
    ev += [{"at": s["at"], "kind": "snapshot", "by_you": s.get("taken_by") == me}
           for s in _h["q"]("select at, taken_by from integ_snapshots where workspace_id=? and saved_id=?",
                            (u["workspace_id"], sid))]
    ev += [{"at": m["at"], "kind": "stage", "from": m["from_stage"], "to": m["to_stage"], "reason": m["reason"],
            "by_you": m.get("user_id") == me}
           for m in _h["q"]("select * from integ_stage_moves where workspace_id=? and saved_id=? order by at, id",
                            (u["workspace_id"], sid))]
    rank = {"saved": 0, "snapshot": 1, "stage": 2}
    ev.sort(key=lambda e: (e["at"], rank[e["kind"]]), reverse=True)
    stage = next(e["to"] for e in ev if e["kind"] in ("stage", "saved"))
    return {"saved_id": sid, "uid": row["uid"], "stage": stage, "events": ev, "labels": STAGE_LABEL,
            "note": "from this workspace's own rows; each time is when it was done here; nothing is sent",
            "correlation_id": cid}


@router.delete("/saved/{sid}")
def unsave(request: Request, response: Response, sid: int):
    _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    row = _h["q1"]("select * from integ_saved where id=? and workspace_id=?", (sid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "no such saved property")
    if row.get("project_id"):
        _h["project_for"](u, row["project_id"])
    _h["x"]("delete from integ_saved where id=? and workspace_id=?", (sid, u["workspace_id"]))
    # its snapshots and moves go with it: SQLite gives a freed id to the next saved row, which must not inherit them
    _h["x"]("delete from integ_snapshots where saved_id=? and workspace_id=?", (sid, u["workspace_id"]))
    _h["x"]("delete from integ_stage_moves where saved_id=? and workspace_id=?", (sid, u["workspace_id"]))
    _h["log"](u["workspace_id"], u.get("id"), f"integration: removed saved {row['uid']}")
    return {"deleted": sid}


# ---- saved searches: a search kept, run again, and held against the tracts it matched when last acknowledged ------

# kind -> (the feature its route needs, its parameters and their types: the route's own query parameters)
SEARCH_KINDS: dict[str, tuple[str, dict[str, type]]] = {
    "project": ("land", {"q": str, "county": str, "min_acres": float, "max_acres": float, "water_afy": float,
                         "limit": int}),
    "water": ("water.advanced", {"county": str, "aquifer": str, "brackish": bool, "district": str, "rule": str,
                                 "min_acres": float, "limit": int}),
    "near": ("water.advanced", {"uid": str, "api": str, "lat": float, "lon": float, "within_mi": float,
                                "demand": float, "unit": str, "days": float, "peak": float, "yield_gpm": float,
                                "aquifer": str, "min_acres": float, "limit": int}),
}
SEARCH_NOTE = ("only the tracts that entered or left the search's matches between two runs over the records held "
               "here; the times are when the search ran, not when anything happened on the ground; nothing is sent")


def _need(u: dict, feature: str) -> None:
    if not E.allowed((u.get("workspace") or {}).get("plan"), feature):
        raise HTTPException(403, f"the workspace's plan does not include {feature}")


def _search_params(kind: str, raw) -> dict:
    """A saved search's parameters, held to the names and types its route takes; an empty one is dropped."""
    if not isinstance(raw, dict):
        raise HTTPException(422, "params is an object of the search's own parameters")
    types = SEARCH_KINDS[kind][1]
    out: dict = {}
    for k, v in raw.items():
        if k not in types:
            raise HTTPException(422, f"{k} is not a parameter of the {kind} search")
        if v is None or v == "":
            continue
        t = types[k]
        try:
            if t is bool:
                if isinstance(v, str) and v.lower() in ("true", "false"):
                    v = v.lower() == "true"
                if not isinstance(v, bool):
                    raise ValueError(k)
                out[k] = v
            elif t is str:
                out[k] = " ".join(str(v).split())[:500]
            elif isinstance(v, bool):
                raise ValueError(k)
            elif t is int:
                out[k] = int(v)
            else:
                f = float(v)
                if not math.isfinite(f):
                    raise ValueError(k)
                out[k] = f
        except (TypeError, ValueError):
            raise HTTPException(422, f"{k} is not a {'number' if t in (int, float) else t.__name__}")
    return out


def _run_search(kind: str, p: dict) -> dict:
    """A saved search run as its route would run it: the counts and every matching tract's id."""
    if kind == "project":
        return _run_project(p.get("q"), p.get("county"), p.get("min_acres"), p.get("max_acres"), p.get("water_afy"),
                            p.get("limit", 25), only_uids=True)
    if kind == "water":
        if not p.get("county"):
            raise HTTPException(422, "a water evidence search names a county")
        return _run_water(p["county"], p.get("aquifer"), p.get("brackish"), p.get("district"), p.get("rule"),
                          p.get("min_acres"), p.get("limit", 100), only_uids=True)
    return _run_near(p.get("uid"), p.get("api"), p.get("lat"), p.get("lon"), p.get("within_mi", 10.0),
                     p.get("demand"), p.get("unit", "gpd"), p.get("days"), p.get("peak"), p.get("yield_gpm"),
                     p.get("aquifer"), p.get("min_acres"), p.get("limit", 25), only_uids=True)


def _search_row(u: dict, sid: int) -> dict:
    row = _h["q1"]("select * from integ_searches where id=? and workspace_id=?", (sid, u["workspace_id"]))
    if not row or (u.get("role") == "external"
                   and not (row.get("project_id") and _allowed_project(u, row["project_id"]))):
        raise HTTPException(404, "no such saved search")
    return row


def _search_out(r: dict) -> dict:
    return {"id": r["id"], "kind": r["kind"], "name": r["name"], "params": json.loads(r["params_json"]),
            "project_id": r["project_id"], "at": r["at"], "checked_at": r["checked_at"],
            "matched": len(json.loads(r["uids_json"] or "[]")), "counts": json.loads(r["counts_json"] or "null")}


@router.get("/searches")
def searches(request: Request, response: Response):
    """The searches kept in the workspace, newest first, each with the count of tracts it matched when last
    acknowledged."""
    cid = _cid(request, response)
    u = _user(request, "land")
    rows = _h["q"]("select * from integ_searches where workspace_id=? order by at desc, id desc", (u["workspace_id"],))
    if u.get("role") == "external":
        rows = [r for r in rows if r.get("project_id") and _allowed_project(u, r["project_id"])]
    return {"searches": [_search_out(r) for r in rows], "correlation_id": cid}


@router.post("/searches")
async def save_search(request: Request, response: Response):
    """Keep a search: run it once as its route would, and hold the tracts it matches for the next check."""
    cid = _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(422, "a saved search is an object")
    kind = str(body.get("kind") or "")
    if kind not in SEARCH_KINDS:
        raise HTTPException(422, "kind is project, water or near")
    _need(u, SEARCH_KINDS[kind][0])
    name = " ".join(str(body.get("name") or "").split())[:120]
    if not name:
        raise HTTPException(422, "a saved search has a name")
    pid = body.get("project_id")
    if pid is not None:
        if not (isinstance(pid, int) and not isinstance(pid, bool)):
            raise HTTPException(400, "project_id is a project's id")
        _h["project_for"](u, pid)
    p = _search_params(kind, body.get("params") or {})
    got = _run_search(kind, p)
    now = time.time()
    sid = _h["x"]("insert into integ_searches (workspace_id, project_id, kind, name, params_json, created_by, at, "
                  "checked_at, uids_json, counts_json) values (?,?,?,?,?,?,?,?,?,?)",
                  (u["workspace_id"], pid, kind, name, json.dumps(p, sort_keys=True), u.get("id"), now, now,
                   json.dumps(got["matched_uids"]), json.dumps(got["counts"])))
    _h["log"](u["workspace_id"], u.get("id"), f"integration: kept the {kind} search {sid}")
    return {"id": sid, "kind": kind, "name": name, "params": p, "project_id": pid,
            "matched": len(got["matched_uids"]), "correlation_id": cid}


@router.get("/searches/{sid}/changes")
def search_changes(request: Request, response: Response, sid: int):
    """Run a kept search again and say which tracts entered or left its matches since it was last acknowledged:
    only what two runs over the records held here observed; nothing is sent."""
    cid = _cid(request, response)
    u = _user(request, "land")
    row = _search_row(u, sid)
    _need(u, SEARCH_KINDS[row["kind"]][0])
    now = _run_search(row["kind"], json.loads(row["params_json"]))
    before, after = set(json.loads(row["uids_json"] or "[]")), set(now["matched_uids"])
    return {"search_id": sid, "kind": row["kind"], "name": row["name"], "since": row["checked_at"],
            "checked": time.time(), "entered": sorted(after - before), "left": sorted(before - after),
            "kept": len(after & before), "counts_then": json.loads(row["counts_json"] or "null"),
            "counts_now": now["counts"], "note": SEARCH_NOTE, "correlation_id": cid}


@router.post("/searches/{sid}/snapshot")
def search_snapshot(request: Request, response: Response, sid: int):
    """Acknowledge a kept search's matches as they are now: the next check is held against this run."""
    cid = _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    row = _search_row(u, sid)
    _need(u, SEARCH_KINDS[row["kind"]][0])
    now = _run_search(row["kind"], json.loads(row["params_json"]))
    t = time.time()
    _h["x"]("update integ_searches set checked_at=?, uids_json=?, counts_json=? where id=? and workspace_id=?",
            (t, json.dumps(now["matched_uids"]), json.dumps(now["counts"]), sid, u["workspace_id"]))
    _h["log"](u["workspace_id"], u.get("id"), f"integration: acknowledged the kept search {sid}")
    return {"search_id": sid, "checked_at": t, "matched": len(now["matched_uids"]), "correlation_id": cid}


@router.delete("/searches/{sid}")
def search_delete(request: Request, response: Response, sid: int):
    cid = _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    row = _search_row(u, sid)
    if row.get("project_id"):
        _h["project_for"](u, row["project_id"])
    _h["x"]("delete from integ_searches where id=? and workspace_id=?", (sid, u["workspace_id"]))
    _h["log"](u["workspace_id"], u.get("id"), f"integration: removed the kept search {sid}")
    return {"deleted": sid, "correlation_id": cid}


# ---- notices: a change two reads observed, kept in the workspace's outbox and handed to the configured provider ---

SWEEP_NOTE = ("only a change two reads observed makes a notice, and each change once; every notice is kept in the "
              "outbox, and the provider decides what leaves the machine, which in development is nothing")


def _saved_diff(u: dict, row: dict) -> tuple[str | None, list[dict]]:
    """A saved property's changes observed since its last snapshot; none without a snapshot."""
    last = _h["q1"]("select * from integ_snapshots where workspace_id=? and saved_id=? order by at desc, id desc",
                    (u["workspace_id"], row["id"]))
    if not last:
        return None, []
    now = MON.snapshot(_workspace(_resolve(row["uid"]), _params(None, None, None, "gpd", None, None, None)))
    before = json.loads(last["snapshot_json"])
    return before.get("taken"), MON.compare(before, now)


def _notice(u: dict, kind: str, row: dict, uid: str | None, change, summary: str, prov) -> dict | None:
    """Keep one notice of an observed change and hand it to the provider, unless the same change of the same row
    was noticed before (the row's own time is in the digest, so a later row given a freed id starts afresh)."""
    dg = NOTIFY.digest(kind, row["id"], [row["at"], change])
    if _h["q1"]("select id from integ_notices where workspace_id=? and digest=?", (u["workspace_id"], dg)):
        return None
    t = time.time()
    body = {"kind": kind, "target_id": row["id"], "uid": uid, "summary": summary, "change": change, "at": t}
    status = prov.deliver(body)
    nid = _h["x"]("insert into integ_notices (workspace_id, kind, target_id, uid, at, digest, summary, detail_json, "
                  "provider, status) values (?,?,?,?,?,?,?,?,?,?)",
                  (u["workspace_id"], kind, row["id"], uid, t, dg, summary, json.dumps(change), prov.name, status))
    return {"id": nid, **body, "provider": prov.name, "status": status}


@router.post("/notices/sweep")
def notices_sweep(request: Request, response: Response):
    """Check every saved property and kept search of the workspace once, and make a notice of each change observed
    that was not noticed before. A scheduler may call this with an analyst's key; none is set up here."""
    cid = _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    prov = NOTIFY.provider()
    plan = (u.get("workspace") or {}).get("plan")
    made: list[dict] = []
    before_ = 0
    saved_rows = _h["q"]("select * from integ_saved where workspace_id=? order by id", (u["workspace_id"],))
    for row in saved_rows:
        since, changes = _saved_diff(u, row)
        if not changes:
            continue
        n = _notice(u, "saved", row, row["uid"], changes, NOTIFY.saved_summary(row["uid"], since, changes), prov)
        made += [n] if n else []
        before_ += 0 if n else 1
    kept = _h["q"]("select * from integ_searches where workspace_id=? order by id", (u["workspace_id"],))
    for row in kept:
        if not E.allowed(plan, SEARCH_KINDS[row["kind"]][0]):
            continue
        now = _run_search(row["kind"], json.loads(row["params_json"]))
        was, got = set(json.loads(row["uids_json"] or "[]")), set(now["matched_uids"])
        ent, lft = sorted(got - was), sorted(was - got)
        if not (ent or lft):
            continue
        n = _notice(u, "search", row, None, {"entered": ent, "left": lft},
                    NOTIFY.search_summary(row["name"], ent, lft), prov)
        made += [n] if n else []
        before_ += 0 if n else 1
    _h["log"](u["workspace_id"], u.get("id"), f"integration: notices checked, {len(made)} new by {prov.name}")
    return {"checked": {"saved": len(saved_rows), "searches": len(kept)}, "new": made, "noticed_before": before_,
            "provider": prov.name, "note": SWEEP_NOTE, "correlation_id": cid}


@router.get("/notices")
def notices(request: Request, response: Response):
    """The workspace's notices, newest first (the latest 200), and how many are unread. They are the workspace's
    own: an external user sees none."""
    cid = _cid(request, response)
    u = _user(request, "land")
    rows = [] if u.get("role") == "external" else _h["q"](
        "select * from integ_notices where workspace_id=? order by at desc, id desc limit 200", (u["workspace_id"],))
    out = [{"id": r["id"], "kind": r["kind"], "target_id": r["target_id"], "uid": r["uid"], "at": r["at"],
            "summary": r["summary"], "change": json.loads(r["detail_json"]), "provider": r["provider"],
            "status": r["status"], "read_at": r["read_at"]} for r in rows]
    return {"notices": out, "unread": sum(1 for r in out if not r["read_at"]), "provider": NOTIFY.provider().name,
            "correlation_id": cid}


@router.post("/notices/{nid}/read")
def notice_read(request: Request, response: Response, nid: int):
    cid = _cid(request, response)
    u = _user(request, "land")
    _h["require"](u, "admin", "analyst")
    if not _h["q1"]("select id from integ_notices where id=? and workspace_id=?", (nid, u["workspace_id"])):
        raise HTTPException(404, "no such notice")
    _h["x"]("update integ_notices set read_at=coalesce(read_at, ?) where id=? and workspace_id=?",
            (time.time(), nid, u["workspace_id"]))
    return {"id": nid, "correlation_id": cid}


# ---- the public preview: no sign-in, a per-address allowance, the website's origins allowed back -------------------

def _preview(request: Request, response: Response, kind: str = "read") -> str:
    if not F.preview():
        raise HTTPException(404, "Not Found")
    cid = _cid(request, response)
    origin = (request.headers.get("origin") or "").rstrip("/")
    allow = {"Access-Control-Allow-Origin": origin, "Vary": "Origin"} if origin and origin in PREV.origins() else {}
    response.headers.update(allow)
    wait = PREV.limited(PREV.client(request.headers, request.client.host if request.client else None), kind)
    if wait:
        raise HTTPException(429, f"too many requests from this address; try again in {wait} s",
                            headers={"Retry-After": str(wait), **allow})
    return cid


def _event(kind: str, session: str | None, county: str | None, outcome: str) -> None:
    _h["x"]("insert into integ_events (at, kind, session, county, outcome) values (?,?,?,?,?)",
            (time.time(), kind, PREV.session(session), (county or "")[:200] or None, outcome))


def _operator(u: dict | None = None) -> int | None:
    """The operator's workspace (ACRE_PREVIEW_WORKSPACE, an id or a slug), which alone keeps demonstration requests;
    with a user, whether that user is one of its admins."""
    cfg = os.environ.get("ACRE_PREVIEW_WORKSPACE", "").strip()
    if not cfg:
        return None
    if u is not None:
        ws = u.get("workspace") or {}
        mine = str(u.get("workspace_id")) == cfg or ws.get("slug") == cfg
        return u["workspace_id"] if mine and u.get("role") == "admin" else None
    if cfg.isdigit():
        return int(cfg)
    try:
        row = _h["q1"]("select id from workspaces where slug=?", (cfg,))
    except Exception:                                                     # noqa: BLE001 — no such table: not set up
        row = None
    return row["id"] if row else None


@router.options("/preview/{rest:path}")
def preview_preflight(request: Request, rest: str):
    """A browser's preflight from an allowed website origin; anything else gets no allowance."""
    origin = (request.headers.get("origin") or "").rstrip("/")
    if not F.preview() or origin not in PREV.origins():
        return Response(status_code=204)
    return Response(status_code=204, headers={"Access-Control-Allow-Origin": origin, "Vary": "Origin",
                                              "Access-Control-Allow-Methods": "GET, POST",
                                              "Access-Control-Allow-Headers": "Content-Type",
                                              "Access-Control-Max-Age": "600"})


@router.get("/preview/coverage")
def preview_coverage(request: Request, response: Response):
    """The coverage explorer, for anyone: each county's seven kinds by status, and the totals."""
    cid = _preview(request, response)
    sw = COV.statewide()
    return {k: sw[k] for k in ("categories", "counties", "totals", "note")} | {"correlation_id": cid}


@router.get("/preview/check")
def preview_check(request: Request, response: Response, county: str, abstract: str | None = None,
                  block: str | None = None, section: str | None = None, account: str | None = None,
                  session: str | None = None):
    """Check a tract: whether it is held, and what is held for it and its county, as counts and dates."""
    cid = _preview(request, response)
    one = COV.county(county)
    if one is None:
        raise HTTPException(404, f"{county.strip()[:60]!r} is not a Texas county")
    if not any((abstract, block, section, account)):
        raise HTTPException(422, "name the tract by abstract, block and section, or by appraisal account")
    hits = _find(one["county"], abstract, block, section, account, None)
    out = {"county": one["county"], "found": bool(hits),
           "kinds": {k: v["status"] for k, v in one["categories"].items()}, "next": PREV.NEXT, "not": PREV.NOT_A}
    if hits:
        h = hits[0]
        ws = _workspace(_resolve(h["uid"]), _params(None, None, None, "gpd", None, None, None))
        out["tract"] = {"title": h["title"], "kind": "account" if h.get("kind") == "account" else "researched"}
        out["holds"] = PREV.holds(ws)
    else:
        out["holds"] = []
        out["note"] = "no tract with those numbers is held here; the county's kinds say what is"
    _event("check", session, one["county"], "found" if hits else "not_found")
    return out | {"correlation_id": cid}


@router.get("/preview/find")
def preview_find(request: Request, response: Response, q: str, session: str | None = None):
    """Find land for a project: what the sentence was read as, and how many tracts meet it; never which."""
    cid = _preview(request, response)
    text = (q or "").strip()[:500]
    if not text:
        raise HTTPException(422, "describe the project in a sentence")
    try:
        res = _cached(("project", text, (), None, None, None, 25),
                      lambda: SEARCH.project(text, counties=None, acres_min=None, acres_max=None, water_afy=None,
                                             limit=25))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    c = res.get("counts") or {}
    _event("find", session, ",".join((res.get("query") or {}).get("counties") or []), "met" if c.get("met") else "none")
    return {"understood": res.get("understood") or [], "query": res.get("query"), "counts": c,
            "note": "how many tracts meet the project by the acreage measures held for them; which ones, and why, "
                    "is read signed in", "next": PREV.NEXT_FIND, "correlation_id": cid}


@router.get("/preview/demo")
def preview_demo(request: Request, response: Response):
    """The Martin County demonstration: the pilot tract read step by step from its records."""
    cid = _preview(request, response)
    man = PILOT.manifest() or {}
    uid = ((man.get("tracts") or [{}])[0]).get("uid") or next(iter(registry()), None)
    if not uid:
        raise HTTPException(404, "no demonstration tract is held here")
    ws = _workspace(_resolve(uid), _params(PREV.DEMO_ACRES, None, None, "gpd", None, None, None))
    return PREV.demonstration(ws) | {"correlation_id": cid}


@router.post("/preview/demo-request")
async def preview_demo_request(request: Request, response: Response):
    """A demonstration request, kept for the operator's workspace; nothing is sent from here."""
    cid = _preview(request, response, "request")
    ws_id = _operator()
    if ws_id is None:
        raise HTTPException(503, "demonstration requests are not taken here yet")
    try:
        d = await request.json()
    except ValueError:
        d = None
    if not isinstance(d, dict):
        raise HTTPException(422, "a JSON object is expected")
    got, why = PREV.validate_request(d, {c["county"].lower() for c in COV.counties()})
    if got is None:
        raise HTTPException(422, why)
    done = _h["q1"]("select 1 as y from integ_events where session=? and outcome in ('found', 'met') limit 1",
                    (got["session"],)) if got["session"] else None
    rid = _h["x"]("insert into integ_demo_requests (workspace_id, at, session, email, role, organisation, use, "
                  "counties, note, qualified) values (?,?,?,?,?,?,?,?,?,?)",
                  (ws_id, time.time(), got["session"], got["email"], got["role"], got["organisation"], got["use"],
                   json.dumps(got["counties"]), got["note"], 1 if done else 0))
    _h["log"](ws_id, None, "integration: a demonstration request from the preview")
    return {"received": True, "id": rid, "qualified": bool(done),
            "note": "kept for the team; no message is sent from here", "correlation_id": cid}


def _operator_admin(request: Request) -> dict:
    u = _h["current"](request) if _h else None
    if u is None or _operator(u) is None:
        raise HTTPException(403, "the preview's figures belong to the operator's workspace")
    return u


@router.get("/preview/analytics")
def preview_analytics(request: Request, response: Response, days: int = 30):
    """Search completion and qualified demonstration requests over the last days (an operator admin's)."""
    cid = _cid(request, response)
    if not F.preview():
        raise HTTPException(404, "Not Found")
    u = _operator_admin(request)
    since = time.time() - max(1, min(days, 3650)) * 86400
    ev = _h["q"]("select at, kind, session, outcome from integ_events where at >= ?", (since,))
    rq = _h["q"]("select at, session from integ_demo_requests where workspace_id=? and at >= ?",
                 (u["workspace_id"], since))
    return PREV.analytics(ev, rq) | {"days": days, "correlation_id": cid}


@router.get("/preview/requests")
def preview_requests(request: Request, response: Response):
    """The demonstration requests kept for the operator's workspace, newest first (an operator admin's)."""
    cid = _cid(request, response)
    if not F.preview():
        raise HTTPException(404, "Not Found")
    u = _operator_admin(request)
    rows = _h["q"]("select id, at, email, role, organisation, use, counties, note, qualified from "
                   "integ_demo_requests where workspace_id=? order by at desc, id desc limit 500", (u["workspace_id"],))
    for r in rows:
        r["counties"] = json.loads(r["counties"] or "[]")
    return {"requests": rows, "correlation_id": cid}
