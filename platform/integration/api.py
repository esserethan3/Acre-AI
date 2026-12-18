"""The integration's API, version 1, mounted by the portal at /api/v1/integration when ACRE_INTEGRATION is on.

Every route needs a signed-in user or a bearer key (the portal's own `current`), answers only within the caller's
workspace, and checks the workspace's plan for the feature it serves (entitlements). Writes need an analyst or an
admin, and are written to the portal's activity log. Each answer carries an X-Correlation-ID (the caller's, or a
new one). A source that cannot be read makes its section unavailable, with the reason; it never fails the request.

    GET    /health                                flags and the sources' availability
    GET    /coverage?county=                      what each data family holds for a county
    GET    /search?county=&abstract=&block=&section=&account=
    GET    /property/{uid}?min_acres=&max_acres=&demand=&unit=&days=&peak=&yield_gpm=
    GET    /property/{uid}/report.md | report.html | instruments.csv | places.geojson
    GET    /reviews                               the identity matches waiting for a person, with decisions made
    POST   /reviews/{match_id}                    {"uid", "decision": "confirm" | "reject", "note"}
    GET    /saved                                 properties saved in the workspace
    POST   /saved                                 {"uid", "project_id", "min_acres", "max_acres", "demand", "note"}
    DELETE /saved/{id}
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from typing import Callable

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, PlainTextResponse

from . import accounts as ACC
from . import entitlements as E
from . import flags as F
from . import identity as I
from . import monitor as MON
from . import pilot as PILOT
from . import report as REP
from . import search as SEARCH
from . import store
from . import workspace as WS
from .sources import acre_land as LAND
from .sources import acre_records as REC
from .provenance import plural
from .sources import renovo as RENOVO

router = APIRouter(prefix="/api/v1/integration", tags=["integration"])
_h: dict[str, Callable] = {}
_cache: dict = {}
_cache_lock = threading.Lock()
CACHE_SECONDS = 600
UNITS = ("gpm", "gpd", "bbl_per_day", "afy", "mgd")


def bind(*, q, q1, x, log, current, require, project_for, con) -> None:
    """The portal's helpers: queries through its lock, its activity log, and its access checks."""
    _h.update(q=q, q1=q1, x=x, log=log, current=current, require=require, project_for=project_for)
    store.ensure(con)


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
    _cid(request, response)
    _user(request, "land")
    c = county.strip().lower()
    base = os.path.join(REC.RECORDS, c)
    books = os.path.join(base, "index_books")
    inv = 0
    try:
        import csv
        import gzip
        with gzip.open(REC.INVENTORY, "rt", encoding="utf-8") as fh:
            inv = sum(1 for r in csv.DictReader(fh) if r["county"].strip().lower() == c)
    except OSError:
        pass
    renovo = "not_configured" if not F.renovo_url() else "configured"
    return {"county": county, "families": {
        "parcel maps": {"status": "incomplete" if inv else "unavailable",
                        "detail": f"{inv} large-tract accounts in the inventory; outlines are read live"},
        "mineral data": {"status": "unavailable" if renovo == "not_configured" else "configured",
                         "detail": "Renovo's mineral reads, when its API is configured"},
        "clerk indexes": {"status": "available" if os.path.isdir(books) else "unavailable",
                          "detail": f"{len(os.listdir(books)) if os.path.isdir(books) else 0} index books read"},
        "document images": {"status": "restricted", "detail": "page images are not held in the repository"},
        "title research": {"status": "available" if REC.dossiers(c) else "unavailable",
                           "detail": plural(len(REC.dossiers(c)), "research dossier")},
        "water evidence": {"status": "available", "detail": "statewide overlays and the district rules store"},
        "infrastructure data": {"status": "unavailable", "detail": "read live per tract by the portal"}}}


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
    return {"query": {"county": county, "abstract": abstract, "block": block, "section": section,
                      "account": account}, "results": out,
            "renovo": {"status": "not_configured" if not F.renovo_url() else "not queried"}}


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
    for name, v in (("min_acres", min_acres), ("max_acres", max_acres), ("water_afy", water_afy)):
        if v is not None and (v < 0 or v > 1e9):
            raise HTTPException(422, f"{name} is out of range")
    counties = [c for c in (county or "").split(",") if c.strip()] or None
    key = ("project", (q or "")[:500], tuple(counties or ()), min_acres, max_acres, water_afy, max(1, min(limit, 200)))
    try:
        out = _cached(key, lambda: SEARCH.project((q or "")[:500] or None, counties=counties, acres_min=min_acres,
                                                  acres_max=max_acres, water_afy=water_afy, limit=limit))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {**out, "correlation_id": cid}


@router.get("/water/search")
def water_search(request: Request, response: Response, county: str, aquifer: str | None = None,
                 brackish: bool | None = None, district: str | None = None, rule: str | None = None,
                 min_acres: float | None = None, limit: int = 100):
    """The water evidence at each outline's point in a county, narrowed by its facts: never a supply claim."""
    cid = _cid(request, response)
    _user(request, "water.advanced")
    if rule not in (None, "", "no_cap", "cap"):
        raise HTTPException(422, "rule is no_cap or cap")
    if not REC.county_fips(county):
        raise HTTPException(404, "no such county")
    key = ("water", county.strip().lower(), (aquifer or "")[:60], brackish, (district or "")[:80], rule or None,
           min_acres, max(1, min(limit, 500)))
    out = _cached(key, lambda: SEARCH.water(county, aquifer=(aquifer or None), brackish=brackish,
                                            district=(district or None), rule=(rule or None), acres_min=min_acres,
                                            limit=limit))
    return {**out, "correlation_id": cid}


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


def _report_ws(request: Request, uid: str, lens: bool = False) -> tuple[dict, dict]:
    """The workspace a report is written from; lens: the written reports carry the oilfield lens (when the plan
    has advanced water), the CSV and the places file do not wait for it."""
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
    _h["log"](u["workspace_id"], u.get("id"), f"integration report of {uid}")
    return u, ws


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


@router.get("/saved")
def saved(request: Request, response: Response):
    _cid(request, response)
    u = _user(request, "land")
    rows = _h["q"]("select * from integ_saved where workspace_id=? order by at desc", (u["workspace_id"],))
    if u.get("role") == "external":
        rows = [r for r in rows if r.get("project_id") and _allowed_project(u, r["project_id"])]
    for r in rows:
        for k in ("requirement_json", "demand_json"):
            r[k.removesuffix("_json")] = json.loads(r.pop(k) or "null")
    return {"saved": rows}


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
    # its snapshots go with it: SQLite gives a freed id to the next saved row, which must not inherit them
    _h["x"]("delete from integ_snapshots where saved_id=? and workspace_id=?", (sid, u["workspace_id"]))
    _h["log"](u["workspace_id"], u.get("id"), f"integration: removed saved {row['uid']}")
    return {"deleted": sid}
