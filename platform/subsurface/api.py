"""The subsurface API, version 1, mounted by the portal at /api/v1/subsurface when ACRE_SUBSURFACE is on.

Every route needs a signed-in user or a bearer key (the portal's own `current`) on a plan the module is open to
(flags.plan_allowed). A source that cannot be read is said to be unavailable, with its reason, and never fails the
scene. Nothing here writes to the portal's database.

    GET  /health                                   flags, brand, the stores' dates
    GET  /properties                               the researched properties a scene can open, with their polygons held
    GET  /scene?pid=&radius_mi=                    the property's scene (scene.py)
    GET  /scene/point?lat=&lon=&radius_mi=&county= a scene round any place the wells store covers
    GET  /well/{api}?pid=                          one well as the scene holds it, with its events
    GET  /measure?pid=&a=&b=                       two wells: minimum separation, and spacing for two horizontals
    GET  /water/demand?pid=&lateral_ft=&wells=&since=   the area's reported intensity, and an estimate
    GET  /screen?pid=&...                          the scene's wells through structured filters (screen.py)
    POST /screen/parse   {"q": "..."}              a sentence read into those filters, deterministically, never answered
    GET  /report?pid=&fmt=html|md|json|pdf         the property's subsurface report (report.py)
    GET  /export?pid=&fmt=csv|geojson|kml|points|months|xlsx   wells, paths, model points, months, a workbook
    GET  /production?pid=&api=&bootstrap=          a well's months, figures, decline curves (production.py)
    GET  /production/area?pid=                     every well's months, compactly, for colouring by a month
    GET  /production/compare?pid=&by=              the wells in groups: landing, vintage, lateral, operator
    GET  /production/typecurve?pid=&unit=&...      P90, P50 and P10 by month since first production
    GET  /operators?pid=                           the wells by operator number (P-5), numbers only
    POST /surveys        {"api", "text", ...}      a person's directional survey: read, validated, held for review
    GET  /surveys?status=                          the workspace's review queue
    GET  /surveys/{id}                             one upload with its evaluation
    POST /surveys/{id}/decision {"decision", "note"}   an administrator, not the uploader, accepts or rejects it
"""

from __future__ import annotations

import json
import threading
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response

from . import flags as FL, measure as M, report as REP, scene as SC, screen as SCR, store, water as W, wellid
from . import geodesy, production as PR, surveys as SV

router = APIRouter(prefix="/api/v1/subsurface", tags=["subsurface"])
_h: dict = {}
_cache: dict = {}
_lock = threading.Lock()
CACHE_SECONDS = 900


def bind(*, current, require=None, chrome: str | None = None, q=None, q1=None, x=None, con=None) -> None:
    """The portal's helpers: its user, role check and headless browser; and, where given, its database through its
    lock, in which the survey review queue keeps its one table (surveys.py)."""
    _h.update(current=current, require=require, chrome=chrome, q=q, q1=q1, x=x)
    if con is not None:
        SV.ensure(con)


def _user(request: Request) -> dict:
    if not _h:
        raise HTTPException(503, "the subsurface module is not bound to the portal")
    u = _h["current"](request)
    if not FL.plan_allowed((u.get("workspace") or {}).get("plan")):
        raise HTTPException(403, "the workspace's plan does not include the subsurface module")
    return u


def _radius(r: float | None) -> float:
    r = SC.DEFAULT_RADIUS_MI if r is None else float(r)
    if not 0.25 <= r <= 3.0:
        raise HTTPException(422, "radius_mi is from 0.25 to 3")
    return r


def _accepted(u: dict | None) -> dict:
    if not u or not _h.get("q") or u.get("workspace_id") is None:
        return {}
    return SV.accepted(_h["q"], u["workspace_id"])


def scene_for(pid: str, radius_mi: float, u: dict | None = None) -> dict:
    acc = _accepted(u)
    key = ("pid", pid, radius_mi, (u or {}).get("workspace_id") if acc else None,
           tuple(sorted((a, r["id"]) for a, r in acc.items())))
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return hit[1]
    try:
        sc = SC.for_property(pid, radius_mi, surveys=acc or None)
    except ValueError as e:
        raise HTTPException(422, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))
    with _lock:
        _cache[key] = (time.time(), sc)
        while len(_cache) > 16:
            _cache.pop(next(iter(_cache)))
    return sc


@router.get("/health")
def health(request: Request):
    _user(request)
    return {"flags": FL.snapshot(), "store": store.as_of(), "scene_version": SC.SCENE_VERSION}


@router.get("/properties")
def properties(request: Request):
    _user(request)
    out = []
    import glob, os

    for p in sorted(glob.glob(os.path.join(SC.RRCGIS, "*.json"))):
        try:
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        center = (d.get("meta") or {}).get("center")
        out.append(
            {
                "area": os.path.basename(p)[:-5],
                "center": center,
                "read": (d.get("meta") or {}).get("read"),
                "surveys": len(d.get("surveys") or []),
            }
        )
    demos = [
        {
            "pid": "tx:48317:a346:bB:s70",
            "title": "Martin County, Section 70, Block B, Abstract 346",
            "why": "the researched tract: county records, the Commission's export, and the wells store",
        }
    ]
    return {"areas": out, "demonstrations": demos}


@router.get("/scene")
def scene(request: Request, pid: str, radius_mi: float | None = None):
    u = _user(request)
    return scene_for(pid, _radius(radius_mi), u)


@router.get("/scene/point")
def scene_point(request: Request, lat: float, lon: float, radius_mi: float | None = None, county: str | None = None):
    u = _user(request)
    if not (25.5 <= lat <= 36.6 and -106.7 <= lon <= -93.4):
        raise HTTPException(422, "the point is outside Texas")
    return SC.for_point(lat, lon, _radius(radius_mi), county=county, surveys=_accepted(u) or None)


def _well(sc: dict, api: str) -> dict:
    a8 = wellid.api8(api)
    for w in sc["wells"]:
        if w["api8"] == a8:
            return w
    raise HTTPException(404, "no such well in this scene")


@router.get("/well/{api}")
def well(request: Request, api: str, pid: str, radius_mi: float | None = None):
    u = _user(request)
    return _well(scene_for(pid, _radius(radius_mi), u), api)


@router.get("/measure")
def measure(request: Request, pid: str, a: str, b: str, radius_mi: float | None = None):
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    wa, wb = _well(sc, a), _well(sc, b)
    out = {"a": wa["api"], "b": wb["api"], "classes": [wa["class"], wb["class"]]}
    if wa["class"] in ("A", "B") and wb["class"] in ("A", "B"):
        out["separation"] = M.min_separation(wa["path"], wb["path"])
        out["spacing"] = M.lateral_spacing(wa, wb)
        out["qualifier"] = (
            "measured on surveyed paths"
            if wa["class"] == wb["class"] == "A"
            else "indicative: at least one path is a construction from records, not a survey"
        )
    else:
        out["why"] = "a limited or planned well has no as-drilled path to measure"
        if wa.get("surface") and wb.get("surface"):
            out["surface_distance_ft"] = M.dist2(
                [wa["surface"]["x"], wa["surface"]["y"]], [wb["surface"]["x"], wb["surface"]["y"]]
            )
    out["is_not"] = "anti-collision analysis or an engineering design: a research measurement"
    return out


@router.get("/water/demand")
def water_demand(
    request: Request,
    pid: str,
    lateral_ft: float | None = None,
    wells: int = 1,
    since: int | None = None,
    radius_mi: float | None = None,
):
    u = _user(request)
    if lateral_ft is not None and not 500 <= lateral_ft <= 30000:
        raise HTTPException(422, "lateral_ft is from 500 to 30,000")
    if not 1 <= wells <= 200:
        raise HTTPException(422, "wells is from 1 to 200")
    sc = scene_for(pid, _radius(radius_mi), u)
    ints = W.intensity(sc["wells"], since)
    out = {
        "intensity": {k: v for k, v in ints.items() if k != "wells"},
        "comparables": ints.get("wells", []),
        "planned": W.planned(sc["wells"], ints),
    }
    if lateral_ft:
        out["estimate"] = W.estimate(lateral_ft, ints, wells)
    return out


@router.get("/screen")
def screen(
    request: Request,
    pid: str,
    radius_mi: float | None = None,
    unit: str | None = None,
    klass: str | None = None,
    horizontal: bool | None = None,
    completed_since: str | None = None,
    completed_before: str | None = None,
    under_property: bool | None = None,
    min_lateral_ft: float | None = None,
    status: str | None = None,
    sort: str | None = None,
    limit: int = 200,
):
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    f = {
        k: v
        for k, v in {
            "unit": unit,
            "class": klass,
            "horizontal": horizontal,
            "completed_since": completed_since,
            "completed_before": completed_before,
            "under_property": under_property,
            "min_lateral_ft": min_lateral_ft,
            "status": status,
            "sort": sort,
        }.items()
        if v is not None
    }
    try:
        return SCR.run(sc["wells"], f, limit=max(1, min(limit, 1000)))
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.post("/screen/parse")
async def screen_parse(request: Request):
    _user(request)
    try:
        d = await request.json()
    except Exception:  # noqa: BLE001
        raise HTTPException(400, 'a JSON body {"q": ...} is expected')
    q = str((d or {}).get("q") or "")[:500]
    return SCR.parse(q)


@router.get("/report")
def report(request: Request, pid: str, fmt: str = "html", radius_mi: float | None = None):
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    if fmt == "json":
        return REP.facts(sc)
    if fmt == "md":
        return PlainTextResponse(REP.markdown(sc), media_type="text/markdown; charset=utf-8")
    if fmt == "html":
        return HTMLResponse(REP.html(sc))
    if fmt == "pdf":
        return Response(_pdf(REP.html(sc)), media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="subsurface_{pid.replace(":", "_")}.pdf"'})
    raise HTTPException(422, "fmt is html, md, json or pdf")


def _pdf(page: str) -> bytes:
    """The printable report printed to PDF by the headless browser the portal prints its own reports with."""
    import os
    import subprocess
    import tempfile

    chrome = _h.get("chrome")
    if not chrome:
        raise HTTPException(501, "no headless browser on this host: print the HTML report from a browser")
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "report.html"), os.path.join(d, "report.pdf")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(page)
        flags = ["--headless=new", "--disable-gpu", "--no-pdf-header-footer"] + (
            [] if os.environ.get("ACRE_CHROME_SANDBOX") == "1" else ["--no-sandbox"]
        )
        subprocess.run([chrome, *flags, f"--print-to-pdf={out}", "file://" + src], check=False, timeout=120,
                       capture_output=True)
        if not os.path.exists(out):
            raise HTTPException(500, "the browser did not produce a PDF")
        with open(out, "rb") as fh:
            return fh.read()


@router.get("/export")
def export(request: Request, pid: str, fmt: str = "csv", radius_mi: float | None = None):
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    name = pid.replace(":", "_")
    if fmt == "csv":
        body, mt, ext = REP.wells_csv(sc), "text/csv; charset=utf-8", "csv"
    elif fmt == "geojson":
        body, mt, ext = json.dumps(REP.geojson(sc)), "application/geo+json", "geojson"
    elif fmt == "kml":
        body, mt, ext = REP.kml(sc), "application/vnd.google-earth.kml+xml", "kml"
    elif fmt == "points":
        body, mt, ext = REP.points_csv(sc), "text/csv; charset=utf-8", "points.csv"
    elif fmt == "months":
        body, mt, ext = REP.months_csv(sc), "text/csv; charset=utf-8", "months.csv"
    elif fmt == "xlsx":
        body = REP.workbook(sc)
        mt, ext = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    else:
        raise HTTPException(422, "fmt is csv, geojson, kml, points, months or xlsx")
    return Response(
        body, media_type=mt, headers={"Content-Disposition": f'attachment; filename="subsurface_{name}.{ext}"'}
    )


def _months_or_none(w: dict) -> dict | None:
    return PR.series(w["api8"])


@router.get("/production")
def production(request: Request, pid: str, api: str, bootstrap: bool = False, radius_mi: float | None = None):
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    w = _well(sc, api)
    s = _months_or_none(w)
    if s is None:
        return {
            "api": w["api"],
            "state": "unavailable",
            "why": "no extract of the production dump holds this well's months (prodmonthly.py)",
            "summary": w.get("production"),
        }
    ft, basis = SC.completed_length(w)
    r = store.well(w["api8"]) or {}
    m = PR.metrics(s, completed_ft=ft if w.get("horizontal") else None, completed_basis=basis,
                   test=r.get("test") if isinstance(r.get("test"), dict) else None)
    f = PR.fit(s)
    al = PR.allocated_series(w["api8"], s) if w.get("horizontal") else None
    allocated = None
    if al:
        allocated = {
            "lease": al["lease"],
            "allocation": al["allocation"],
            "bores": al["bores"],
            "methods": {meth: {"months": ser["months"], "note": ser["note"],
                               "metrics": PR.metrics(ser, completed_ft=ft, completed_basis=basis)}
                        for meth, ser in al["series"].items()},
        }
    return {
        "api": w["api"],
        "state": "reported" if m.get("state") == "reported" else "unavailable",
        "series": s,
        "metrics": m,
        "fit": f,
        "allocated": allocated,
        "curves": {model: PR.curve_points(s, f, model) for model in PR.MODELS},
        "bootstrap": PR.bootstrap(s) if bootstrap else None,
        "events": [e for e in w.get("events") or [] if e.get("kind") in ("spud", "frac_job", "completed",
                                                                          "first_production", "plugged", "shut_in")],
        "summary": {k: v for k, v in (w.get("production") or {}).items() if k != "monthly"},
    }


@router.get("/production/area")
def production_area(request: Request, pid: str, radius_mi: float | None = None):
    u = _user(request)
    return PR.area_months(scene_for(pid, _radius(radius_mi), u)["wells"])


@router.get("/production/compare")
def production_compare(request: Request, pid: str, by: str = "landing", horizontal_only: bool = True,
                       radius_mi: float | None = None):
    u = _user(request)
    try:
        return PR.compare(scene_for(pid, _radius(radius_mi), u)["wells"], by, horizontal_only)
    except KeyError as e:
        raise HTTPException(422, str(e).strip("'\""))


@router.get("/production/typecurve")
def production_typecurve(
    request: Request,
    pid: str,
    unit: str | None = None,
    since: str | None = None,
    until: str | None = None,
    min_lateral_ft: float | None = None,
    max_lateral_ft: float | None = None,
    months: int = 36,
    per_1000_ft: bool = True,
    radius_mi: float | None = None,
):
    u = _user(request)
    if not 6 <= months <= 120:
        raise HTTPException(422, "months is from 6 to 120")
    sc = scene_for(pid, _radius(radius_mi), u)
    items = []
    picked = []
    for w in sc["wells"]:
        if not w.get("horizontal") or w.get("class") not in ("A", "B"):
            continue
        if unit and (w.get("landing") or {}).get("unit") != unit:
            continue
        c = (w.get("dates") or {}).get("completed") or ""
        if since and (not c or c[: len(since)] < since):
            continue
        if until and (not c or c[: len(until)] > until):
            continue
        lat = (w.get("depths") or {}).get("lateral_ft")
        if min_lateral_ft and not (lat and lat >= min_lateral_ft):
            continue
        if max_lateral_ft and not (lat and lat <= max_lateral_ft):
            continue
        s = _months_or_none(w)
        if s is None:
            continue
        ft, _b = SC.completed_length(w)
        items.append((s, ft))
        picked.append(w["api"])
    out = PR.type_curve(items, months=months, per_1000_ft=per_1000_ft)
    out["filters"] = {"unit": unit, "since": since, "until": until, "min_lateral_ft": min_lateral_ft,
                      "max_lateral_ft": max_lateral_ft}
    out["wells"] = picked
    return out


@router.get("/operators")
def operators(request: Request, pid: str, radius_mi: float | None = None):
    u = _user(request)
    return PR.operators(scene_for(pid, _radius(radius_mi), u)["wells"])


# ---------------------------------------------------------------------------------------------- the surveys --
def _db() -> tuple:
    if not (_h.get("q") and _h.get("q1") and _h.get("x")):
        raise HTTPException(503, "the survey queue needs the portal's database, which is not bound here")
    return _h["q"], _h["q1"], _h["x"]


def _roles(u: dict, *roles: str) -> None:
    if _h.get("require"):
        _h["require"](u, *roles)
    elif u.get("role") not in roles:
        raise HTTPException(403, f"this needs one of: {', '.join(roles)}")


@router.post("/surveys")
async def survey_upload(request: Request):
    """A directional survey's stations as text, for one well. Read, validated and compared with the records here;
    kept pending until an administrator other than the uploader decides. Nothing is fetched."""
    u = _user(request)
    _roles(u, "admin", "analyst")
    q, q1, x = _db()
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(422, "send JSON: api, text, azimuth_reference and the references it needs")
    a10 = wellid.api10(body.get("api"))
    if not a10:
        raise HTTPException(422, "api is the well's API number")
    r = store.well(a10[2:])
    if not r:
        raise HTTPException(404, "no such well in the wells store")
    ref = str(body.get("azimuth_reference") or "").lower()
    if ref not in ("true", "grid", "magnetic"):
        raise HTTPException(422, "azimuth_reference is true, grid or magnetic")
    text = str(body.get("text") or "")
    try:
        parsed = SV.parse(text, metres=bool(body.get("metres")))
        lat, lon = r.get("lat") or r.get("blat"), r.get("lon") or r.get("blon")
        if lat is None or lon is None:
            raise ValueError("the well has no location on file to tie the survey to")
        frame = geodesy.Frame(round(float(lat), 6), round(float(lon), 6))
        ev = SV.evaluate(
            r, frame, parsed, azimuth_reference=ref, declination=body.get("declination_deg"),
            grid_crs=body.get("grid_crs"), depth_reference_ft=body.get("depth_reference_ft"),
            depth_reference_point=body.get("depth_reference_point"),
        )
    except ValueError as e:
        raise HTTPException(422, str(e))
    sid = SV.store(
        q1, x, workspace_id=u["workspace_id"], api10=a10, user_id=u.get("id"), parsed=parsed, evaluation=ev,
        text=text, azimuth_reference=ref, declination=body.get("declination_deg"), grid_crs=body.get("grid_crs"),
        convergence=ev.get("grid_convergence_deg"), depth_reference_ft=ev["depth_reference"]["elevation_ft"],
        depth_reference_point=ev["depth_reference"]["point"], source_note=body.get("source_note"),
    )
    row = q1("select * from subsurface_surveys where id=? and workspace_id=?", (sid, u["workspace_id"]))
    return {**SV.summary(row), "read": {k: parsed[k] for k in ("columns", "header_row", "metres")},
            "rows_left_out": len(parsed["rows_left_out"]),
            "next": "pending: an administrator other than you accepts or rejects it; until then the well is drawn "
            "from its records"}


@router.get("/surveys")
def survey_list(request: Request, status: str | None = None, api: str | None = None):
    u = _user(request)
    q, _q1, _x = _db()
    if status and status not in ("pending", "accepted", "rejected"):
        raise HTTPException(422, "status is pending, accepted or rejected")
    sql, args = "select * from subsurface_surveys where workspace_id=?", [u["workspace_id"]]
    if status:
        sql, args = sql + " and status=?", args + [status]
    if api:
        a10 = wellid.api10(api)
        if not a10:
            raise HTTPException(422, "api is the well's API number")
        sql, args = sql + " and api10=?", args + [a10]
    rows = q(sql + " order by uploaded_at desc limit 200", tuple(args))
    return {"surveys": [SV.summary(r) for r in rows]}


@router.get("/surveys/{sid}")
def survey_one(request: Request, sid: int):
    u = _user(request)
    _q, q1, _x = _db()
    row = q1("select * from subsurface_surveys where id=? and workspace_id=?", (sid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "no such survey in this workspace")
    return {**SV.summary(row), "stations": json.loads(row["stations_json"])}


@router.post("/surveys/{sid}/decision")
async def survey_decision(request: Request, sid: int):
    u = _user(request)
    _roles(u, "admin")
    _q, q1, x = _db()
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(422, "send JSON: decision (accept or reject) and a note")
    decision = str(body.get("decision") or "")
    if decision not in ("accept", "reject"):
        raise HTTPException(422, "decision is accept or reject")
    row = q1("select * from subsurface_surveys where id=? and workspace_id=?", (sid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "no such survey in this workspace")
    if row["status"] != "pending":
        raise HTTPException(409, f"this survey was already {row['status']}")
    if row["uploaded_by"] is not None and row["uploaded_by"] == u.get("id"):
        raise HTTPException(403, "a survey is decided by someone other than its uploader")
    ev = json.loads(row["evaluation_json"])
    if decision == "accept" and not ev.get("fit_for_review"):
        raise HTTPException(422, "this survey did not compute; it can only be rejected")
    note = str(body.get("note") or "")[:1000] or None
    x("update subsurface_surveys set status=?, decided_by=?, decided_at=?, decision_note=? where id=? and "
      "workspace_id=?", ("accepted" if decision == "accept" else "rejected", u.get("id"), time.time(), note, sid,
                          u["workspace_id"]))
    with _lock:
        _cache.clear()
    return SV.summary(q1("select * from subsurface_surveys where id=?", (sid,)))

