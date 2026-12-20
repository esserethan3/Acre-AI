"""The subsurface API, version 1, mounted by the portal at /api/v1/subsurface when ACRE_SUBSURFACE is on.

Every route needs a signed-in user or a bearer key (the portal's own `current`) on a plan the module is open to
(flags.plan_allowed). A source that cannot be read is said to be unavailable, with its reason, and never fails the
scene. Nothing here writes to the portal's database.

    GET  /health                                   flags, brand, the stores' dates
    GET  /properties                               the researched properties a scene can open, with their polygons held
    GET  /scene?pid=&radius_mi=                    the property's scene (scene.py)
    GET  /scene/point?lat=&lon=&radius_mi=&county= a scene round any place the wells store covers
    GET  /county?pid=&code=                        every bore of the property's county, or a county within the basin's
                                                   reach, as overview sticks in the scene's frame (county.py)
    GET  /basin?pid=&miles=                        the counties within miles of the property, nearest first (basin.py)
    GET  /well/{api}?pid=                          one well as the scene holds it, with its events
    GET  /measure?pid=&a=&b=                       two wells: minimum separation, and spacing for two horizontals
    GET  /water/demand?pid=&lateral_ft=&wells=&since=   the area's reported intensity, and an estimate
    GET  /screen?pid=&...                          the scene's wells through structured filters (screen.py)
    POST /screen/parse   {"q": "..."}              a sentence read into those filters, deterministically, never answered
    POST /screen     {"pid", "filters", ...}       the same with a drawn area, a point and distance, CSV (fmt csv)
    POST /screens, GET /screens                    saved screens: what entered and left since last marked seen
    POST /screens/{id}/seen|remove                 keep the wells matched now as seen; forget the screen
    GET  /tracts?pid=                              the tracts round the property by number (the survey drawing)
    GET  /uic?pid=                                 injection and disposal wells round the property (UIC), numbers
    GET  /protection?pid=                          each well's protection depth, shoe, H-15 and W-3, as filed
    GET  /footage?pid=&api=                        a well's path by tract in plan, by number (the survey drawing)
    GET  /xsection?pid=&ax=&ay=&bx=&by=&corridor_ft=&fmt=   a cross-section along a line: JSON, SVG or CSV
    GET  /point?pid=&x=&y=&z=&api=                 where a point lies: depth, property edge, tract, unit, thickness
    GET  /aquifers?pid=&within_mi=                 aquifer tops interpolated from TWDB BRACS picks, with their error
    GET  /groundwater?pid=&within_mi=&fmt=json|csv TWDB GWDB wells round the property: levels over time, samples
    GET  /districts?pid=&within_mi=                the groundwater districts round the property (TCEQ's layer)
    GET  /pipelines?pid=&within_mi=&fmt=json|csv   the Commission's pipelines round the property, numbers only
    GET  /supply?pid=&planned_mi=&fmt=json|csv     the tracts round the property as supply leads near planned activity
    GET  /sources?pid=&fmt=json|csv                where completion water comes from, filed and estimated apart
    GET  /report/well?pid=&api=&fmt=html|md|json|pdf   one well's report from the scene's record of it; no name
    GET  /stories?pid=, GET /stories/{id}           a workspace's own stories over a property: views and words
    POST /stories, /stories/{id}, /stories/{id}/remove   keep, change, forget a story (analysts, administrators)
    GET  /report?pid=&fmt=html|md|json|pdf         the property's subsurface report (report.py)
    GET  /export?pid=&fmt=csv|geojson|kml|points|months|xlsx|glb   wells, paths, points, months, workbook, model
    GET  /production?pid=&api=&bootstrap=          a well's months, figures, decline curves (production.py)
    GET  /production/area?pid=                     every well's months, compactly, for colouring by a month
    GET  /production/compare?pid=&by=              the wells in groups: landing, vintage, lateral, operator
    GET  /production/typecurve?pid=&unit=&...      P90, P50 and P10 by month since first production
    GET  /operators?pid=                           the wells by operator number (P-5), numbers only
    GET  /operators/bores?pid=                     the scene's bores with their operator number of record
    GET  /operators/compare?a=&b=                  two numbers side by side, statewide (operators.py)
    GET  /operators/watch                          the numbers this workspace follows, with what is new
    POST /operators/watch    {"operator_no", ...}  follow a number; nothing is sent
    POST /operators/watch/{id}/seen|remove         keep what is listed now as seen; stop following
    GET  /operators/{no}?pid=                      a number's profile, statewide, and its bores in the scene
    POST /inventory {"pid", "unit", ...}           hypothetical development corridors, research only (inventory.py)
    POST /sweep                                    check what the workspace follows, once; notices of what is new
    GET  /notices, POST /notices/{id}/read         the workspace's notices (notices.py); nothing is sent
    GET  /formations/map?pid=&kind=&unit=&lower=   a unit's structure, the interval to a deeper top, or the distance to
                                                   the nearest pick, gridded, with contours and the picks
    POST /articles/generate  {"pid", "since"}      drafts from the records round a property; never published
    GET  /articles?status=                         the workspace's review queue
    GET  /articles/{id}                            one article, its facts worked out again from the current records
    POST /articles/{id}/decision {"decision"}      an administrator approves (if every fact holds) or rejects it
    POST /alerts             {"label", "lat", ...} a supply location to watch for permits near it (alerts.py)
    GET  /alerts, /alerts/{id}                     saved supplies with what the records hold near them now
    POST /alerts/{id}/acknowledge|note|status      keep the permits seen, a note, the follow-up; nothing is sent
    GET  /economics/inputs                         the economics' inputs: units, ranges, defaults and their sources
    POST /economics/well     {"pid", "api", ...}   a well's fitted months priced on stated inputs (economics.py)
    POST /economics/typecurve {"pid", "lateral_ft"} a new well from the area's type curve, on stated inputs
    POST /economics/water    {"pid", "demand"}     a water-supply scenario's preliminary revenue and costs
    POST /surveys        {"api", "text", ...}      a person's directional survey: read, validated, held for review
    GET  /surveys?status=                          the workspace's review queue
    GET  /surveys/{id}                             one upload with its evaluation
    POST /surveys/{id}/decision {"decision", "note"}   an administrator, not the uploader, accepts or rejects it
"""

from __future__ import annotations

import functools
import json
import os
import statistics
import threading
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response

from . import flags as FL, measure as M, report as REP, scene as SC, screen as SCR, store, water as W, wellid
from . import alerts as AL, aquifers as AQ, articles as AR, economics as EC, formations as F, geodesy, production as PR
from . import basin as BA, county as CO, gltf as GL, inventory as INV, notices as NO, operators as OP, surveys as SV
from . import protection as PROT, quality as QU, stories as ST, uic as UIC, well_report as WR, xsection as XS
from . import districts as GCD, groundwater as GW, pipelines as PIPE, sources as SRC, supply as SUP

router = APIRouter(prefix="/api/v1/subsurface", tags=["subsurface"])
_h: dict = {}
_cache: dict = {}
_lock = threading.Lock()
CACHE_SECONDS = 900


def bind(*, current, require=None, chrome: str | None = None, q=None, q1=None, x=None, con=None) -> None:
    """The portal's helpers: its user, role check and headless browser; and, where given, its database through its
    lock, in which the survey review queue keeps its one table (surveys.py)."""
    _h.update(current=current, require=require, chrome=chrome, q=q, q1=q1, x=x)
    # TCEQ's district layer takes about two seconds to read: read it once, off the request path, while the portal starts
    if not _h.get("gcd_warm"):
        _h["gcd_warm"] = True
        threading.Thread(target=GCD._load, name="gcd-layer", daemon=True).start()
    if con is not None:
        SV.ensure(con)
        AR.ensure(con)
        AL.ensure(con)
        OP.ensure(con)
        NO.ensure(con)
        SCR.ensure(con)
        ST.ensure(con)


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


@router.get("/county")
def county_overview(request: Request, pid: str, radius_mi: float | None = None, code: str | None = None):
    """The property's county at once, or with code a county within the basin's reach: every bore the store holds,
    as overview sticks in the scene's own frame."""
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    fips = str((sc.get("property") or {}).get("fips") or "")
    fr = sc["frame"]
    if code is not None:
        if code not in {t["code"] for t in BA.near(fr["lat0"], fr["lon0"], BA.MAX_MILES)}:
            raise HTTPException(422, f"county {code} is not within {BA.MAX_MILES:g} miles of the property")
        cc = code
    elif len(fips) == 5:
        cc = fips[2:]
    else:
        raise HTTPException(422, "the property's county is not known")
    try:
        return CO.overview(cc, fr["lat0"], fr["lon0"])
    except LookupError as e:
        raise HTTPException(404, str(e))


@router.get("/basin")
def basin_tiles(request: Request, pid: str, miles: float = BA.DEFAULT_MILES, radius_mi: float | None = None):
    """The counties within miles of the property, nearest first: a tile a county for the viewer's basin scale, each
    read with /county?code=, and the drawing budget the viewer keeps to."""
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    fr = sc["frame"]
    try:
        tiles = BA.near(fr["lat0"], fr["lon0"], float(miles))
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"tiles": tiles, "miles": miles, "frame": fr, "budget_segments": BA.BUDGET_SEGMENTS,
            "said_as": "a tile a county, read nearest first until the drawing budget; the distance is to the county's "
            "outline from the scene's centre; overview sticks, not paths"}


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


@router.get("/point")
def point(request: Request, pid: str, x: float, y: float, z: float, api: str | None = None,
          radius_mi: float | None = None):
    """Where a point lies: its depth below the ground and elevation, inside or outside the property and the distance
    to its edge, the survey drawing's tract by number, and the unit it falls in with that unit's thickness there."""
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    w = _well(sc, api) if api else None
    try:
        return M.place(sc, x, y, z, tracts=_tracts(sc), well=w)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.get("/aquifers")
def aquifers(request: Request, pid: str, within_mi: float = AQ.RADIUS_MI, radius_mi: float | None = None):
    """The aquifer tops round the property, interpolated from TWDB's BRACS stratigraphic picks at wells within
    within_mi, each with its cross-validated error: never the base of usable-quality water."""
    u = _user(request)
    if not 5 <= within_mi <= 30:
        raise HTTPException(422, "within_mi is from 5 to 30")
    return AQ.for_scene(scene_for(pid, _radius(radius_mi), u), within_mi)


@router.get("/groundwater")
def groundwater(request: Request, pid: str, within_mi: float = GW.RADIUS_MI, fmt: str = "json",
                radius_mi: float | None = None):
    """The water wells TWDB's Groundwater Database holds within within_mi of the property: each one's water levels
    over the years and its quality samples, by state well number, with what they are not. fmt=csv gives every
    reading, one a row."""
    u = _user(request)
    if not 2 <= within_mi <= GW.MAX_MI:
        raise HTTPException(422, f"within_mi is from 2 to {GW.MAX_MI:g}")
    if fmt not in ("json", "csv"):
        raise HTTPException(422, "fmt is json or csv")
    d = GW.for_scene(scene_for(pid, _radius(radius_mi), u), within_mi)
    if fmt == "csv":
        return PlainTextResponse(GW.csv_text(d), media_type="text/csv",
                                 headers={"Content-Disposition": 'attachment; filename="groundwater-levels.csv"'})
    return d


@router.get("/districts")
def districts(request: Request, pid: str, within_mi: float = GCD.RADIUS_MI, radius_mi: float | None = None):
    """The groundwater conservation districts whose polygons reach within_mi of the property on TCEQ's layer:
    the one the property lies in first, each with its boundary inside the square as lines in the scene's frame."""
    u = _user(request)
    if not 2 <= within_mi <= GCD.MAX_MI:
        raise HTTPException(422, f"within_mi is from 2 to {GCD.MAX_MI:g}")
    return GCD.for_scene(scene_for(pid, _radius(radius_mi), u), within_mi)


@router.get("/pipelines")
def pipelines(request: Request, pid: str, within_mi: float | None = None, fmt: str = "json",
              radius_mi: float | None = None):
    """The Railroad Commission's pipelines within within_mi of the property, as far as the area's read reaches: each
    line drawn in the scene's frame with its commodity, diameter, system type, status, T-4 permit and operator's P-5
    number, its distance from the property and whether it crosses it. Never a name. fmt=csv gives a line a row."""
    u = _user(request)
    if within_mi is not None and not 0.5 <= within_mi <= PIPE.MAX_MI:
        raise HTTPException(422, f"within_mi is from 0.5 to {PIPE.MAX_MI:g}")
    if fmt not in ("json", "csv"):
        raise HTTPException(422, "fmt is json or csv")
    d = PIPE.for_scene(scene_for(pid, _radius(radius_mi), u), within_mi)
    if fmt == "csv":
        return PlainTextResponse(PIPE.csv_text(d), media_type="text/csv",
                                 headers={"Content-Disposition": 'attachment; filename="pipelines.csv"'})
    return d


@router.get("/supply")
def supply(request: Request, pid: str, planned_mi: float = SUP.PLANNED_MI, fmt: str = "json",
           radius_mi: float | None = None):
    """The tracts round the property on the survey drawing as supply leads near planned activity, by number: each with
    the horizontal permits within planned_mi of its centre and their demand range, the GWDB wells and drillers'
    reports round it, its district and the nearest pipeline in service, and the questions and verification each lead
    still needs. Research leads, never a supply, a seller or a price. fmt=csv gives a tract a row."""
    u = _user(request)
    if not 2 <= planned_mi <= 10:
        raise HTTPException(422, "planned_mi is from 2 to 10")
    if fmt not in ("json", "csv"):
        raise HTTPException(422, "fmt is json or csv")
    sc = scene_for(pid, _radius(radius_mi), u)
    d = SUP.candidates(sc, _tracts(sc), planned_mi)
    if fmt == "csv":
        return PlainTextResponse(SUP.csv_text(d), media_type="text/csv",
                                 headers={"Content-Disposition": 'attachment; filename="supply-leads.csv"'})
    return d


@router.get("/sources")
def sources(request: Request, pid: str, fmt: str = "json", radius_mi: float | None = None):
    """Where completion water comes from round the property: what FracFocus 4.0 water-source tables file (the
    county by year and the jobs within 6 mi), the planned demand set out in the newest full year's filed mix as an
    estimate, and the water sources held round the property, each kind apart and by number only. fmt=csv gives the
    filed mix alone, a row per scope, year and category."""
    u = _user(request)
    if fmt not in ("json", "csv"):
        raise HTTPException(422, "fmt is json or csv")
    sc = scene_for(pid, _radius(radius_mi), u)
    d = SRC.for_scene(sc)
    if fmt == "csv":
        return PlainTextResponse(SRC.csv_text(d), media_type="text/csv",
                                 headers={"Content-Disposition": 'attachment; filename="water-sources-filed.csv"'})
    return d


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
        "pads": W.pads(sc["wells"], ints),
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


@router.get("/report/well")
def report_well(request: Request, pid: str, api: str, fmt: str = "html", radius_mi: float | None = None):
    """One well's report from the scene's record of it: its numbers, geometry, dates, completion, production on its
    basis, formations, the property round it, where its filings are, and the open questions. No name."""
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    w = _well(sc, api)
    tr = _tracts(sc)
    try:
        op = OP.of_bore(w["api"])
    except Exception:  # noqa: BLE001 -- a store not built here leaves the number empty, not guessed
        op = None
    f = WR.facts(sc, w, tract=SCR._surface_tracts([w], tr).get(w["api"]) if tr else None, operator=op,
                 nearest_disposal_ft=SCR._nearest(w, SCR._disposal(_injection(sc))),
                 protection=PROT.for_scene(sc)["wells"].get(str(w.get("api8") or "")),
                 tract_footage=SCR.footage_by_tract(w, tr) if tr else None)
    if fmt == "json":
        return f
    if fmt == "md":
        return PlainTextResponse(WR.markdown(f), media_type="text/markdown; charset=utf-8")
    if fmt == "html":
        return HTMLResponse(WR.html(f))
    if fmt == "pdf":
        return Response(_pdf(WR.html(f)), media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="well_{w["api8"]}.pdf"'})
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
    elif fmt == "glb":
        body, mt, ext = GL.scene_glb(sc), "model/gltf-binary", "glb"
    else:
        raise HTTPException(422, "fmt is csv, geojson, kml, points, months, xlsx or glb")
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


def _tc_items(sc: dict, unit: str | None = None, since: str | None = None, until: str | None = None,
              min_lateral_ft: float | None = None, max_lateral_ft: float | None = None) -> tuple[list, list, list]:
    """The scene's drilled horizontals that a type curve's filters keep: [(series, completed ft)], their APIs, and
    their series."""
    items, picked, series = [], [], []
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
        series.append(s)
    return items, picked, series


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
    items, picked, _s = _tc_items(sc, unit, since, until, min_lateral_ft, max_lateral_ft)
    out = PR.type_curve(items, months=months, per_1000_ft=per_1000_ft)
    out["filters"] = {"unit": unit, "since": since, "until": until, "min_lateral_ft": min_lateral_ft,
                      "max_lateral_ft": max_lateral_ft}
    out["wells"] = picked
    return out


@router.get("/operators")
def operators(request: Request, pid: str, radius_mi: float | None = None):
    u = _user(request)
    return PR.operators(scene_for(pid, _radius(radius_mi), u)["wells"])


# --------------------------------------------------------------------------------- operators, statewide --
def _opno(no) -> str:
    try:
        return OP.valid(no)
    except ValueError as e:
        raise HTTPException(422, str(e))


def _in_scene(sc: dict) -> dict:
    """{api: [number, "now" or "last"]} for the scene's bores that have one."""
    out = {}
    for w in sc["wells"]:
        no, how = OP.of_bore(w["api"])
        if no:
            out[w["api"]] = [no, how]
    return out


@router.get("/operators/bores")
def operator_bores(request: Request, pid: str, radius_mi: float | None = None):
    """The scene's bores with the number of record of their lease or gas well now, or the last one before it left
    RRC's cycle. Numbers only."""
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    return {"bores": _in_scene(sc), "as_of": OP.meta().get("latest_month"),
            "said_as": "now: the operator of record of the bore's lease or gas well in the twelve months to the "
            "latest month held; last: the number its last month on file was under. A bore on no lease with a month "
            "on file (a permit, a new lease's first completion) has none here."}


@router.get("/operators/compare")
def operator_compare(request: Request, a: str, b: str):
    _user(request)
    try:
        return OP.compare(_opno(a), _opno(b))
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


def _watch(u: dict, wid: int) -> dict:
    _q, q1, _x = _db()
    row = q1("select * from subsurface_operator_watch where id=? and workspace_id=?", (wid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "this workspace follows no such number")
    return OP.row_to_watch(row)


@router.get("/operators/watch")
def operator_watch_list(request: Request):
    u = _user(request)
    q, _q1, _x = _db()
    rows = q("select * from subsurface_operator_watch where workspace_id=? order by created_at desc limit 100",
             (u["workspace_id"],))
    return {"watching": [OP.watch_view(OP.row_to_watch(r)) for r in rows],
            "said_as": "what the held stores show for each number since it was followed; items already marked seen "
            "are kept apart. Nothing is sent: a store refresh brings what is new."}


@router.post("/operators/watch")
async def operator_watch_add(request: Request):
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, q1, x = _db()
    d = await _body(request, "operator_no, and optionally since (YYYY-MM-DD) and note")
    no = _opno(d.get("operator_no"))
    try:
        OP.profile(no)
        since = OP.check_since(d.get("since"))
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
    if q1("select id from subsurface_operator_watch where workspace_id=? and operator_no=?", (u["workspace_id"], no)):
        raise HTTPException(409, "this workspace already follows that number")
    note = str(d.get("note") or "").strip()[:500] or None
    x("insert into subsurface_operator_watch (workspace_id, operator_no, since, seen_json, note, created_by, "
      "created_at) values (?, ?, ?, ?, ?, ?, ?)", (u["workspace_id"], no, since, "[]", note, u.get("id"), time.time()))
    row = q1("select * from subsurface_operator_watch where workspace_id=? and operator_no=?", (u["workspace_id"], no))
    return OP.watch_view(OP.row_to_watch(row))


@router.post("/operators/watch/{wid}/seen")
def operator_watch_seen(request: Request, wid: int):
    """What is listed for the number now is kept as seen: from here only later items are new."""
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    w = _watch(u, wid)
    keys = OP.watch_view(w)["activity"]
    seen = sorted(set(w["seen"]) | set(OP.item_keys(keys))) if keys else w["seen"]
    x("update subsurface_operator_watch set seen_json=?, seen_at=? where id=? and workspace_id=?",
      (json.dumps(seen), time.time(), wid, u["workspace_id"]))
    return OP.watch_view(_watch(u, wid))


@router.post("/operators/watch/{wid}/remove")
def operator_watch_remove(request: Request, wid: int):
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    _watch(u, wid)
    x("delete from subsurface_operator_watch where id=? and workspace_id=?", (wid, u["workspace_id"]))
    return {"removed": wid}


@router.get("/operators/{no}")
def operator_profile(request: Request, no: str, pid: str | None = None, radius_mi: float | None = None):
    """A number's profile, statewide, from the held stores; with pid, its bores in that property's scene too."""
    u = _user(request)
    try:
        p = OP.profile(_opno(no))
    except LookupError as e:
        raise HTTPException(404, str(e))
    if pid:
        sc = scene_for(pid, _radius(radius_mi), u)
        mine = {a: v for a, v in _in_scene(sc).items() if v[0] == p["no"]}
        ws = [w for w in sc["wells"] if w["api"] in mine]
        p["in_scene"] = {"now": sum(1 for v in mine.values() if v[1] == "now"),
                         "last": sum(1 for v in mine.values() if v[1] == "last"),
                         "horizontal": sum(1 for w in ws if w.get("horizontal")),
                         "under_property": sum(1 for w in ws if ((w.get("relation") or {})
                                                                 .get("path_under_property_plan_ft") or 0) > 0)}
    return p


# ------------------------------------------------------------------------------------- the screener, saved --
def _rings(sc: dict):
    for b in sc.get("boundaries") or []:
        if b.get("kind") == "survey" and b.get("rings"):
            return b["rings"]
    return None


ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@functools.lru_cache(maxsize=8)
def _tracts_at(path: str, lat0: float, lon0: float) -> tuple:
    """The survey drawing's tracts in a scene's frame: section, block and abstract numbers only; no name is held."""
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    fr = geodesy.Frame(lat0, lon0)
    return tuple({"section": s.get("section"), "block": s.get("block"), "abstract": s.get("abstract"),
                  "ring": [list(fr.to_local(float(p[0]), float(p[1]))) for p in s["rings"][0]]}
                 for s in d.get("surveys") or [] if s.get("rings"))


def _tracts(sc: dict):
    """The tracts round the scene's property, from the drawing file its survey boundary was read from, or None."""
    for b in sc.get("boundaries") or []:
        if b.get("kind") == "survey" and b.get("file"):
            p = os.path.join(ROOT, b["file"])
            if os.path.exists(p):
                return list(_tracts_at(p, float(sc["frame"]["lat0"]), float(sc["frame"]["lon0"])))
    return None


def _injection(sc: dict) -> dict:
    """The UIC wells in the scene's square, each interval read against the scene's interpolated tops."""
    return UIC.near(float(sc["frame"]["lat0"]), float(sc["frame"]["lon0"]), float(sc["radius_mi"]) * 5280.0 * 1.15,
                    ground_ft=sc.get("ground_ft"), surfaces=(sc.get("formations") or {}).get("surfaces"))


def _pipe_lines(sc: dict) -> dict | None:
    """The area's read of the Commission's pipeline layer in the scene's frame, for the screener; None where none."""
    try:
        return PIPE.frame_lines(sc)
    except (OSError, ValueError, ImportError):
        return None


def _screen_filters(d: dict, sc: dict) -> dict:
    """The filters as stated, with a drawn area and a point turned into the scene's frame."""
    if not isinstance(d.get("filters") or {}, dict):
        raise ValueError("filters is an object")
    f = dict(d.get("filters") or {})
    fr = geodesy.Frame(sc["frame"]["lat0"], sc["frame"]["lon0"])
    if d.get("polygon_lonlat"):
        f["polygon"] = [list(fr.to_local(float(p[0]), float(p[1]))) for p in d["polygon_lonlat"]]
    elif d.get("polygon"):
        f["polygon"] = d["polygon"]
    n = d.get("near")
    if n:
        try:
            x, y = fr.to_local(float(n["lon"]), float(n["lat"]))
            f["near"] = {"x": x, "y": y, "ft": float(n["miles"]) * 5280.0}
        except (KeyError, TypeError, ValueError):
            raise ValueError("near is a point and a distance: lat, lon, miles")
    return f


@router.post("/screen")
async def screen_post(request: Request):
    """The screener with all it can state, a drawn area among it: {"pid", "filters", "polygon" ([[x, y], ...] in
    the scene's frame) or "polygon_lonlat", "near" ({"lat", "lon", "miles"}), "limit", "fmt": "csv"}. Numbers and
    codes only; a well without a figure a filter needs is left out, never taken as nought."""
    u = _user(request)
    d = await _body(request, "pid, filters, and optionally polygon or polygon_lonlat, near, limit, fmt")
    sc = scene_for(str(d.get("pid") or ""), _radius(d.get("radius_mi")), u)
    try:
        out = SCR.run(sc["wells"], _screen_filters(d, sc), limit=int(d.get("limit") or 500), rings=_rings(sc),
                      tracts=_tracts(sc), injection=_injection(sc), pipelines=_pipe_lines(sc))
    except (ValueError, TypeError) as e:
        raise HTTPException(422, str(e))
    if d.get("fmt") == "csv":
        return PlainTextResponse(SCR.to_csv(out), media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": 'attachment; filename="screen.csv"'})
    return out


def _screen_view(u: dict, row) -> dict:
    s = SCR.row_to_screen(row)
    sc = scene_for(s["pid"], _radius(s["body"].get("radius_mi")), u)
    out = SCR.run(sc["wells"], _screen_filters(s["body"], sc), limit=0, rings=_rings(sc), tracts=_tracts(sc),
                  injection=_injection(sc), pipelines=_pipe_lines(sc))
    now, was = set(out["apis"]), set(s["apis"])
    return {**{k: s[k] for k in ("id", "name", "pid", "body", "created_at", "seen_at")}, "count": out["count"],
            "entered": sorted(now - was), "left": sorted(was - now),
            "said_as": "the wells the screen matches now against those it matched when saved or last marked seen"}


def _screen_row(u: dict, sid: int):
    _q, q1, _x = _db()
    row = q1("select * from subsurface_screens where id=? and workspace_id=?", (sid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "no such saved screen in this workspace")
    return row


@router.post("/screens")
async def screens_save(request: Request):
    """Keep a screen under a name, with the wells it matches now."""
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, q1, x = _db()
    d = await _body(request, "name, pid, filters, and optionally polygon or polygon_lonlat, near")
    name = str(d.get("name") or "").strip()[:120]
    if not name:
        raise HTTPException(422, "a saved screen has a name")
    pid = str(d.get("pid") or "")
    sc = scene_for(pid, _radius(d.get("radius_mi")), u)
    body = {k: d[k] for k in ("filters", "polygon", "polygon_lonlat", "near", "radius_mi") if d.get(k) is not None}
    try:
        out = SCR.run(sc["wells"], _screen_filters(body, sc), limit=0, rings=_rings(sc), tracts=_tracts(sc),
                      injection=_injection(sc))
    except (ValueError, TypeError) as e:
        raise HTTPException(422, str(e))
    sid = x("insert into subsurface_screens (workspace_id, name, pid, body_json, apis_json, created_by, created_at) "
            "values (?, ?, ?, ?, ?, ?, ?)",
            (u["workspace_id"], name, pid, json.dumps(body), json.dumps(out["apis"]), u.get("id"), time.time()))
    return _screen_view(u, _screen_row(u, sid))


@router.get("/screens")
def screens_list(request: Request):
    u = _user(request)
    q, _q1, _x = _db()
    rows = q("select * from subsurface_screens where workspace_id=? order by created_at desc limit 50",
             (u["workspace_id"],))
    return {"screens": [_screen_view(u, r) for r in rows],
            "said_as": "saved screens with the wells that entered and left since each was last marked seen"}


@router.post("/screens/{sid}/seen")
def screens_seen(request: Request, sid: int):
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    v = _screen_view(u, _screen_row(u, sid))
    now = sorted((set(SCR.row_to_screen(_screen_row(u, sid))["apis"]) | set(v["entered"])) - set(v["left"]))
    x("update subsurface_screens set apis_json=?, seen_at=? where id=? and workspace_id=?",
      (json.dumps(now), time.time(), sid, u["workspace_id"]))
    return _screen_view(u, _screen_row(u, sid))


def _story_row(u: dict, sid: int):
    _q, q1, _x = _db()
    row = q1("select * from subsurface_stories where id=? and workspace_id=?", (sid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "no such story in this workspace")
    return row


@router.get("/stories")
def stories_list(request: Request, pid: str):
    """The workspace's stories over a property, newest first."""
    u = _user(request)
    q, _q1, _x = _db()
    rows = q("select * from subsurface_stories where workspace_id=? and pid=? order by updated_at desc limit 100",
             (u["workspace_id"], pid))
    return {"stories": [ST.row_brief(r) for r in rows],
            "said_as": "stories kept in this workspace for this property; a story's link opens for its members alone"}


@router.get("/stories/{sid}")
def stories_get(request: Request, sid: int):
    u = _user(request)
    return ST.row_full(_story_row(u, sid))


@router.post("/stories")
async def stories_save(request: Request):
    """Keep a story: {"pid", "title", "steps": [{"view", "text"}]}; views and words only."""
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    d = await _body(request, "pid, title, steps")
    pid = str(d.get("pid") or "")
    scene_for(pid, _radius(None), u)
    try:
        title, steps = ST.clean(d)
    except ValueError as e:
        raise HTTPException(422, str(e))
    now = time.time()
    sid = x("insert into subsurface_stories (workspace_id, pid, title, steps_json, created_by, created_at, updated_at) "
            "values (?, ?, ?, ?, ?, ?, ?)", (u["workspace_id"], pid, title, json.dumps(steps), u.get("id"), now, now))
    return ST.row_full(_story_row(u, sid))


@router.post("/stories/{sid}")
async def stories_update(request: Request, sid: int):
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    _story_row(u, sid)
    d = await _body(request, "title, steps")
    try:
        title, steps = ST.clean(d)
    except ValueError as e:
        raise HTTPException(422, str(e))
    x("update subsurface_stories set title=?, steps_json=?, updated_at=? where id=? and workspace_id=?",
      (title, json.dumps(steps), time.time(), sid, u["workspace_id"]))
    return ST.row_full(_story_row(u, sid))


@router.post("/stories/{sid}/remove")
def stories_remove(request: Request, sid: int):
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    _story_row(u, sid)
    x("delete from subsurface_stories where id=? and workspace_id=?", (sid, u["workspace_id"]))
    return {"removed": sid}


@router.get("/uic")
def uic_get(request: Request, pid: str, radius_mi: float | None = None):
    """Injection and disposal wells round the property from the Commission's UIC records: numbers, the permitted
    interval, rate and pressure, what the H-10 reports carried, and the unit each interval lies in (inferred)."""
    u = _user(request)
    return _injection(scene_for(pid, _radius(radius_mi), u))


@router.get("/footage")
def footage(request: Request, pid: str, api: str, radius_mi: float | None = None):
    """The tracts a well's path crosses in plan, by number, with the plan length inside each and its perforated part:
    a research figure from the Commission's survey drawing, not an allocation or an entitlement."""
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    w = _well(sc, api)
    tr = _tracts(sc)
    if not tr:
        raise HTTPException(404, "no tract outlines are held round this property")
    return {"api": w["api"], "class": w["class"], "basis": QU.footage_basis(w["class"]),
            "tracts": SCR.footage_by_tract(w, tr), "is_not": SCR.FOOTAGE_IS_NOT}


@router.get("/xsection")
def xsection(request: Request, pid: str, ax: float, ay: float, bx: float, by: float, corridor_ft: float = 1000,
             fmt: str = "json", top_ft: float | None = None, base_ft: float | None = None,
             radius_mi: float | None = None):
    """A vertical cross-section from A to B in the scene's frame (feet east and north of its origin): the wells within
    the corridor projected onto the plane, each with its distance off it; the interpolated tops along the line; the
    survey drawing's tract lines and the property's edges. JSON, SVG (top_ft and base_ft, feet below the scene's
    ground, narrow the drawing) or CSV. A research and screening drawing, never a design."""
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    if fmt not in ("json", "svg", "csv"):
        raise HTTPException(422, "fmt is json, svg or csv")
    try:
        line = XS.line_from(ax, ay, bx, by)
        rng = XS.depth_range(top_ft, base_ft)
        sec = XS.section(sc, line, corridor_ft, tracts=_tracts(sc))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    name = pid.replace(":", "_")
    if fmt == "svg":
        return Response(XS.svg(sec, top_ft=rng[0], base_ft=rng[1]), media_type="image/svg+xml",
                        headers={"Content-Disposition": f'inline; filename="section_{name}.svg"'})
    if fmt == "csv":
        return Response(XS.csv_text(sec), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="section_{name}.csv"'})
    return sec


@router.get("/protection")
def protection_get(request: Request, pid: str, radius_mi: float | None = None):
    """Groundwater protection at each well as the Commission's records give it: the depth its letters set, the
    surface shoe, the casing strings, the latest H-15 and W-3, and the distance down to the completed interval; and
    each injection well's own letter against its permitted interval. Filed figures side by side, never a finding."""
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    out = PROT.for_scene(sc)
    out["injection"] = PROT.for_uic(_injection(sc)["wells"])
    return out


@router.get("/tracts")
def tracts_get(request: Request, pid: str, radius_mi: float | None = None):
    """The tracts round the property by section, block and abstract, in the scene's frame, from the Commission's
    survey drawing that the property's own outline was read from."""
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    ts = _tracts(sc) or []
    return {"tracts": [{**SCR.tract_label(t), "ring": [[round(v, 1) for v in p] for p in t["ring"]]} for t in ts],
            "count": len(ts),
            "source": "the Railroad Commission's map service, Surveys layer (the General Land Office's survey drawing)",
            "is_not": "a survey on the ground or a title boundary; a survey's name is a grantee's and is not kept"}


@router.post("/screens/{sid}/remove")
def screens_remove(request: Request, sid: int):
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    _screen_row(u, sid)
    x("delete from subsurface_screens where id=? and workspace_id=?", (sid, u["workspace_id"]))
    return {"removed": sid}


# ------------------------------------------------------------------------------------------- the inventory --
@router.post("/inventory")
async def inventory(request: Request):
    """Hypothetical development corridors in one landing unit inside the property, on the person's stated spacing,
    orientation, buffer and clearance (or the unit's own existing figures, said so), with the unit's development and
    what the records cannot settle. Research only, never a drilling design; "format": "md" gives the research
    report as Markdown."""
    u = _user(request)
    d = await _body(request, "pid, unit, and optionally lateral_ft, min_lateral_ft, azimuth_deg, spacing_ft, "
                    "buffer_ft, clearance_ft, exclude_unread_permits, format")
    pid = str(d.get("pid") or "")
    sc = scene_for(pid, _radius(d.get("radius_mi")), u)
    try:
        r = INV.evaluate(sc, INV.check_inputs(d, sc))
    except ValueError as e:
        raise HTTPException(422, str(e))
    except LookupError as e:
        raise HTTPException(404, str(e))
    if d.get("format") == "md":
        title = ((sc.get("property") or {}).get("dossier") or {}).get("title") or pid
        return PlainTextResponse(INV.markdown(r, title), media_type="text/markdown; charset=utf-8")
    return r


# ------------------------------------------------------------------------------------------------- notices --
@router.post("/sweep")
def notices_sweep(request: Request):
    """Check once what the workspace follows (operator numbers, saved water supplies, the properties it drafts
    articles for) and keep a notice of each change not noticed before. A scheduler may call this after the stores
    are refreshed, or run notices.py; none is set up here."""
    u = _user(request)
    _roles(u, "admin", "analyst")
    q, q1, x = _db()
    return NO.sweep(u["workspace_id"], q, q1, x, user_id=u.get("id"),
                    scene_for=lambda pid: scene_for(pid, ARTICLE_RADIUS_MI, u))


@router.get("/notices")
def notices_list(request: Request):
    u = _user(request)
    q, _q1, _x = _db()
    rows = q("select * from subsurface_notices where workspace_id=? order by at desc, id desc limit 200",
             (u["workspace_id"],))
    out = [NO.row_to_notice(r) for r in rows]
    return {"notices": out, "unread": sum(1 for n in out if not n["read_at"]), "provider": NO.provider().name,
            "said_as": NO.SAID_AS}


@router.post("/notices/{nid}/read")
def notice_read(request: Request, nid: int):
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, q1, x = _db()
    if not q1("select id from subsurface_notices where id=? and workspace_id=?", (nid, u["workspace_id"])):
        raise HTTPException(404, "no such notice in this workspace")
    x("update subsurface_notices set read_at=coalesce(read_at, ?) where id=? and workspace_id=?",
      (time.time(), nid, u["workspace_id"]))
    return {"id": nid}


# ------------------------------------------------------------------------------------------- the formation maps --
@router.get("/formations/map")
def formations_map(request: Request, pid: str, kind: str = "structure", unit: str | None = None,
                   lower: str | None = None, interval_ft: float | None = None, radius_mi: float | None = None):
    """A map drawn from the surfaces: a unit's top (structure), the interval from its top to a deeper unit's
    (isopach), or each node's distance to the nearest pick the surface rests on (coverage); with contours, the picks
    (used or set aside) and the property's outline. Each carries the surfaces' limits and errors."""
    u = _user(request)
    sc = scene_for(pid, _radius(radius_mi), u)
    fo = sc.get("formations") or {}
    fs = fo.get("surfaces") or {}
    order = [x for x in F.MIDLAND_ORDER if x in fs] + sorted(x for x in fs if x not in F.MIDLAND_ORDER)
    if not order:
        raise HTTPException(422, "no formation surface is mapped here")
    unit = unit or order[0]
    if unit not in fs:
        raise HTTPException(422, f"unit is one of the mapped units: {', '.join(order)}")
    if interval_ft is not None and not 1 <= interval_ft <= 5000:
        raise HTTPException(422, "interval_ft is from 1 to 5,000")

    def used(un: str) -> set:
        aside = {a["api"] for a in fs[un].get("set_aside") or []}
        return {p["api"] for p in fo.get("picks") or [] if p["unit"] == un and p["subsea_ft"] is not None
                and p["api"] not in aside}

    shown = [unit]
    if kind == "structure":
        s = fs[unit]
        grid, value = s["grid"], "subsea_ft"
        stats = {"picks": s["picks"], "set_aside": len(s.get("set_aside") or []), "cross_validation":
                 s.get("cross_validation"), "subsea_range_ft": s.get("subsea_range_ft")}
        said = (f"the {unit} top, feet against sea level (below it is negative), interpolated from operators' "
                "filed tops inside their hull; not a geologist's pick or a seismic surface")
    elif kind == "isopach":
        below = [x for x in order[order.index(unit) + 1:]]
        lower = lower or (below[0] if below else None)
        if lower not in fs or lower not in below:
            raise HTTPException(422, f"lower is a mapped unit below {unit}: {', '.join(below) or 'none is mapped'}")
        iso = F.isopach(fs[unit], fs[lower])
        grid, value = iso["grid"], "thickness_ft"
        stats = {k: iso[k] for k in ("nodes", "crossed_nodes", "thickness_ft", "error_ft_indication")}
        said = iso["said_as"]
        shown = [unit, lower]
    elif kind == "coverage":
        ok = used(unit)
        xy = [(p["x"], p["y"]) for p in fo.get("picks") or [] if p["unit"] == unit and p["api"] in ok]
        cov = F.coverage(fs[unit], xy)
        grid, value = cov["grid"], "distance_ft"
        stats = {"picks": cov["picks"], "distance_ft": cov["distance_ft"]}
        said = cov["said_as"]
    else:
        raise HTTPException(422, "kind is structure, isopach or coverage")
    picks = []
    for un in shown:
        ok = used(un)
        picks += [{"api": p["api"], "unit": un, "x": p["x"], "y": p["y"], "subsea_ft": p["subsea_ft"],
                   "used": p["api"] in ok} for p in fo.get("picks") or [] if p["unit"] == un]
    return {
        "kind": kind,
        "unit": unit,
        "lower": lower if kind == "isopach" else None,
        "units": order,
        "value": value,
        "grid": grid,
        "contours": F.contour_lines(grid, interval_ft),
        "picks": picks,
        "stats": stats,
        "said_as": said,
        "boundaries": sc.get("boundaries") or [],
        "is_not": fo.get("is_not"),
        "method": fo.get("method"),
    }


# --------------------------------------------------------------------------------------------- the articles --
ARTICLE_RADIUS_MI = 3.0


@router.post("/articles/generate")
async def articles_generate(request: Request):
    """Drafts from the records round a property: a pad's new permits, a pad's new completions, the open permits'
    water. New stories are added, changed ones revised, unchanged ones left; nothing is published."""
    u = _user(request)
    _roles(u, "admin", "analyst")
    q, q1, x = _db()
    d = await _body(request, "pid, and since (YYYY-MM-DD; a year before the records were taken if left out)")
    pid = str(d.get("pid") or "")
    sc = scene_for(pid, _radius(d.get("radius_mi") or ARTICLE_RADIUS_MI), u)
    since = str(d.get("since") or AR.default_since(sc))
    try:
        time.strptime(since, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(422, "since is a date, YYYY-MM-DD")
    out = AR.generate(sc, pid, since, q, q1, x, workspace_id=u["workspace_id"], user_id=u.get("id"))
    out["said_as"] = "drafts for review, held in this workspace; nothing is published or sent"
    return out


@router.get("/articles")
def articles_list(request: Request, status: str | None = None):
    u = _user(request)
    q, _q1, _x = _db()
    if status and status not in AR.STATUSES:
        raise HTTPException(422, f"status is one of {', '.join(AR.STATUSES)}")
    sql, args = "select * from subsurface_articles where workspace_id=?", [u["workspace_id"]]
    if status:
        sql, args = sql + " and status=?", args + [status]
    rows = q(sql + " order by created_at desc, id desc limit 300", tuple(args))
    return {"articles": [AR.summary(r) for r in rows],
            "said_as": "drafts from the records by fixed templates; approval keeps an article in this workspace"}


def _article(u: dict, aid: int) -> dict:
    _q, q1, _x = _db()
    row = q1("select * from subsurface_articles where id=? and workspace_id=?", (aid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "no such article in this workspace")
    return row


@router.get("/articles/{aid}")
def article_one(request: Request, aid: int):
    u = _user(request)
    row = _article(u, aid)
    body = json.loads(row["body_json"])
    sc = scene_for(row["pid"], ARTICLE_RADIUS_MI, u)
    return {**AR.summary(row), "body": body, "check": AR.check(sc, body, row["pid"])}


@router.post("/articles/{aid}/decision")
async def article_decision(request: Request, aid: int):
    u = _user(request)
    _roles(u, "admin")
    _q, q1, x = _db()
    d = await _body(request, "decision (approve or reject) and a note")
    decision = str(d.get("decision") or "")
    if decision not in ("approve", "reject"):
        raise HTTPException(422, "decision is approve or reject")
    row = _article(u, aid)
    if row["status"] != "draft":
        raise HTTPException(409, f"this article is {row['status']}; only a draft is decided")
    if decision == "approve":
        ck = AR.check(scene_for(row["pid"], ARTICLE_RADIUS_MI, u), json.loads(row["body_json"]), row["pid"])
        if not ck["ok"]:
            raise HTTPException(422, "a fact no longer holds against the records: "
                                + "; ".join(f"{c['fact']} was {c['was']}, now {c['now']}" for c in ck["differs"])
                                + ("" if ck.get("sentences_hold", True) else " (its sentences differ)")
                                + ". Generate again for a corrected revision.")
    note = str(d.get("note") or "")[:1000] or None
    x("update subsurface_articles set status=?, decided_by=?, decided_at=?, decision_note=? where id=? and "
      "workspace_id=?", ("approved" if decision == "approve" else "rejected", u.get("id"), time.time(), note, aid,
                         u["workspace_id"]))
    return AR.summary(_article(u, aid))


# ------------------------------------------------------------------------------------------- the water alerts --
def _alert(u: dict, aid: int) -> dict:
    _q, q1, _x = _db()
    row = q1("select * from subsurface_water_alerts where id=? and workspace_id=?", (aid, u["workspace_id"]))
    if not row:
        raise HTTPException(404, "no such alert in this workspace")
    return AL.row_to_alert(row)


@router.post("/alerts")
async def alert_save(request: Request):
    """A supply location to watch: what the person states about it, checked; the permits near it are read when the
    alert is looked at. Nothing is sent."""
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    d = await _body(request, "label, lat, lon, max_miles, and optionally supply_bpd, counties, operators, "
                    "min_demand_bbl, since")
    try:
        a = AL.check_inputs(d)
    except ValueError as e:
        raise HTTPException(422, str(e))
    aid = AL.save(x, workspace_id=u["workspace_id"], user_id=u.get("id"), a=a)
    return {**_alert(u, aid), "evaluation": AL.evaluate(_alert(u, aid))}


@router.get("/alerts")
def alert_list(request: Request):
    u = _user(request)
    q, _q1, _x = _db()
    rows = q("select * from subsurface_water_alerts where workspace_id=? order by created_at desc limit 50",
             (u["workspace_id"],))
    out = []
    for r in rows:
        a = AL.row_to_alert(r)
        ev = AL.evaluate(a) if a["status"] != "closed" else None
        out.append({**a, "evaluation": None if ev is None else {k: ev[k] for k in (
            "count", "new", "due", "message", "demand_bbl", "since")} | {"priority": ev["priority"]["score"]}})
    return {"alerts": out, "said_as": "saved supplies and what the records hold near them now; nothing is sent"}


@router.get("/alerts/{aid}")
def alert_one(request: Request, aid: int):
    u = _user(request)
    a = _alert(u, aid)
    return {**a, "evaluation": AL.evaluate(a)}


@router.post("/alerts/{aid}/acknowledge")
def alert_ack(request: Request, aid: int):
    """The permits near the supply now are kept as seen: from here only later ones are new."""
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    a = _alert(u, aid)
    seen = [p["api"] for p in AL.evaluate(a)["permits"]]
    x("update subsurface_water_alerts set acknowledged_json=?, acknowledged_at=? where id=? and workspace_id=?",
      (json.dumps(seen), time.time(), aid, u["workspace_id"]))
    return {**_alert(u, aid), "acknowledged_now": len(seen)}


@router.post("/alerts/{aid}/note")
async def alert_note(request: Request, aid: int):
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    d = await _body(request, "text")
    text = str(d.get("text") or "").strip()[:2000]
    if not text:
        raise HTTPException(422, "a note has text")
    a = _alert(u, aid)
    notes = a["notes"] + [{"at": time.time(), "by": u.get("id"), "text": text}]
    x("update subsurface_water_alerts set notes_json=? where id=? and workspace_id=?",
      (json.dumps(notes[-200:]), aid, u["workspace_id"]))
    return _alert(u, aid)


@router.post("/alerts/{aid}/status")
async def alert_status(request: Request, aid: int):
    u = _user(request)
    _roles(u, "admin", "analyst")
    _q, _q1, x = _db()
    d = await _body(request, "status")
    st = str(d.get("status") or "")
    if st not in AL.STATUSES:
        raise HTTPException(422, f"status is one of: {', '.join(AL.STATUSES)}")
    _alert(u, aid)
    x("update subsurface_water_alerts set status=? where id=? and workspace_id=?", (st, aid, u["workspace_id"]))
    return _alert(u, aid)


# -------------------------------------------------------------------------------------------- the economics --
async def _body(request: Request, what: str) -> dict:
    try:
        d = await request.json()
    except ValueError:
        raise HTTPException(422, f"send JSON: {what}")
    if not isinstance(d, dict):
        raise HTTPException(422, f"send a JSON object: {what}")
    return d


def _num(v) -> float:
    """A JSON number (or its text) as a float; anything else, nought included only when given, is refused."""
    if v is None or isinstance(v, bool):
        raise ValueError("not a number")
    return float(v)


def _obj(d: dict, k: str) -> dict | None:
    v = d.get(k)
    if v is None:
        return None
    if not isinstance(v, dict):
        raise HTTPException(422, f"{k} is an object of inputs")
    return v


@router.get("/economics/inputs")
def economics_inputs(request: Request):
    _user(request)
    return {"well": EC.spec_rows(EC.WELL_INPUTS), "water": EC.spec_rows(EC.WATER_INPUTS), "is_not": EC.IS_NOT,
            "examples": "a default marked example is a placeholder to replace: no price, cost or interest here is a "
            "quote, a forecast or anyone's"}


@router.post("/economics/well")
async def economics_well(request: Request):
    """A well on production: its fitted curve's remaining months priced and costed on stated inputs."""
    u = _user(request)
    d = await _body(request, "pid, api, interest (working or royalty), inputs, and optional low and high")
    sc = scene_for(str(d.get("pid") or ""), _radius(d.get("radius_mi")), u)
    w = _well(sc, str(d.get("api") or ""))
    try:
        out = EC.well(_months_or_none(w), interest=str(d.get("interest") or "working"), inputs=_obj(d, "inputs"),
                      low=_obj(d, "low"), high=_obj(d, "high"), model=str(d.get("model") or "modified_hyperbolic"),
                      monthly=bool(d.get("monthly")))
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
    out["api"] = w["api"]
    out["basis"] = ((w.get("production") or {}).get("monthly") or {}).get("basis")
    return out


@router.post("/economics/typecurve")
async def economics_typecurve(request: Request):
    """A new well from the area's type curve, scaled to a stated lateral."""
    u = _user(request)
    d = await _body(request, "pid, lateral_ft, the type curve's filters, interest, inputs, and optional low and high")
    sc = scene_for(str(d.get("pid") or ""), _radius(d.get("radius_mi")), u)
    try:
        lateral = _num(d.get("lateral_ft"))
    except (TypeError, ValueError):
        raise HTTPException(422, "lateral_ft is the new well's completed lateral, in feet")
    f = {k: (None if d.get(k) in (None, "") else d.get(k)) for k in ("unit", "since", "until", "min_lateral_ft",
                                                                    "max_lateral_ft")}
    for k in ("since", "until", "unit"):
        f[k] = None if f[k] is None else str(f[k])
    try:
        for k in ("min_lateral_ft", "max_lateral_ft"):
            f[k] = None if f[k] is None else _num(f[k])
    except (TypeError, ValueError):
        raise HTTPException(422, "min_lateral_ft and max_lateral_ft are in feet")
    items, picked, series = _tc_items(sc, f["unit"] or None, f["since"], f["until"], f["min_lateral_ft"],
                                      f["max_lateral_ft"])
    tc = PR.type_curve(items, months=120, per_1000_ft=True)
    gors = [g["scf_per_bbl"] for g in (PR.gor(s, "first", 12) for s in series if s["basis"] == "well") if g]
    ev = {"scf_per_bbl": round(statistics.median(gors)) if gors else None, "bores": len(gors)}
    try:
        out = EC.typecurve(tc, lateral, gor_evidence=ev, interest=str(d.get("interest") or "working"),
                           inputs=_obj(d, "inputs"), low=_obj(d, "low"), high=_obj(d, "high"),
                           monthly=bool(d.get("monthly")))
    except ValueError as e:
        raise HTTPException(422, str(e))
    out["filters"] = f
    out["wells"] = picked
    return out


@router.post("/economics/water")
async def economics_water(request: Request):
    """A water-supply scenario: the area's demand estimate, the share a source would serve, stated prices and
    costs."""
    u = _user(request)
    d = await _body(request, "pid, demand ({from: permits | lateral | stated}), inputs, and optional low and high")
    sc = scene_for(str(d.get("pid") or ""), _radius(d.get("radius_mi")), u)
    dem = _obj(d, "demand") or {"from": "permits"}
    since = dem.get("since")
    ints = W.intensity(sc["wells"], int(since) if since else None)
    kind = str(dem.get("from") or "permits")
    if kind == "permits":
        pl = W.planned(sc["wells"], ints)
        if not pl.get("available") or not pl.get("count"):
            raise HTTPException(422, "no permit without a completion on file here to size a demand from: state one")
        demand = {k: pl["total"][k]["bbl"] for k in ("low", "median", "high")}
        demand.update(basis=pl["basis"], permits=pl["count"], comparables=ints.get("n"))
    elif kind == "lateral":
        try:
            lat, n = _num(dem.get("lateral_ft")), int(_num(dem.get("wells") or 1))
        except (TypeError, ValueError):
            raise HTTPException(422, "a lateral demand states lateral_ft and wells")
        if not 500 <= lat <= 30000 or not 1 <= n <= 200:
            raise HTTPException(422, "lateral_ft is from 500 to 30,000 and wells from 1 to 200")
        e = W.estimate(lat, ints, n)
        if not e.get("available"):
            raise HTTPException(422, "no comparable completion with a disclosure here: state the demand")
        demand = {k: e[k]["bbl"] for k in ("low", "median", "high")}
        demand.update(basis=e["basis"], lateral_ft=lat, wells=n, comparables=ints.get("n"))
    elif kind == "stated":
        try:
            vals = {k: float(dem[k] if dem.get(k) is not None else dem["bbl"]) for k in ("low", "median", "high")}
        except (KeyError, TypeError, ValueError):
            raise HTTPException(422, "a stated demand gives bbl, or low, median and high, in barrels")
        if any(not 0 < x <= 1e10 for x in vals.values()):
            raise HTTPException(422, "a stated demand is above nought")
        demand = dict(vals, basis="stated by the person")
    else:
        raise HTTPException(422, "demand.from is permits, lateral or stated")
    try:
        out = EC.water(demand, inputs=_obj(d, "inputs"), low=_obj(d, "low"), high=_obj(d, "high"),
                       lift=EC.lift_evidence((sc.get("water") or {}).get("wells") or []))
    except ValueError as e:
        raise HTTPException(422, str(e))
    return out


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

