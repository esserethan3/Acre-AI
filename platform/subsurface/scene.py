"""A subsurface scene: the land, the wells under and around it, the formations, the water wells, and the events, all
in one local frame, each with its basis.

    scene.for_property("tx:48317:a346:bB:s70")        # a researched tract (a dossier on this machine)
    scene.for_point(32.43, -101.89, radius_mi=1.5)    # any place the wells store covers

What a scene holds, and what each part rests on:

  property     the survey's polygon (the Railroad Commission's map service, data/subsurface/rrcgis) and the appraisal
               parcel's (the portal's outline cache, where it holds one), each with its own acreage, and the roll's
               acres; never one acreage for all three.
  wells        every well bore whose surface location or bottom-hole spot lies within the radius, each with its
               geometry class and construction (trajectory.py), its dates, depths, completion, production on its
               reporting basis, formation tops by canonical unit, and its relation to the property.
  formations   the tops the wells' filings give, as surfaces where enough picks lie (formations.py), with their
               cross-validation; and each horizontal's landing read against them.
  water        the drillers' reports for water wells within the radius (TWDB SDR): depth, screens, levels, yield.
  timeline     each well's recorded events with the date it happened and, where the record has one, the date the
               record reached the Commission.

Never in a scene: an operator's, lease's or well's name; a survey's name (a grantee's); a party to an instrument.
"""

from __future__ import annotations

import datetime as _dt
import glob
import gzip
import json
import math
import os
import re
import statistics
import sys

from . import formations as F, geodesy, measure, quality, store, trajectory as T, units, wellid
from . import production as PR

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RRCGIS = os.path.join(ROOT, "data", "subsurface", "rrcgis")
RECORDS = os.path.join(ROOT, "data", "records")
SDR = os.path.join(ROOT, "data", "water", "sdr_tech")
SCENE_VERSION = "subsurface-scene-1"
DEFAULT_RADIUS_MI = 1.5
FORMATION_BOX_MI = 4.0
SURFACE_UNITS = [
    "San Andres",
    "Clear Fork",
    "Spraberry",
    "Lower Spraberry",
    "Dean",
    "Wolfcamp",
    "Strawn",
    "Mississippian",
]
GRID_FT = 500.0
MI_FT = 5280.0
EWA = "https://webapps2.rrc.texas.gov/EWA"


# ------------------------------------------------------------------------------------------------- the property --
_PID = re.compile(r"tx:(48[0-9]{3}):a([0-9A-Za-z]+):b([0-9A-Za-z]+):s([0-9A-Za-z]+)")


def _integration():
    p = os.path.join(ROOT, "platform")
    if p not in sys.path:
        sys.path.insert(0, p)
    from integration.sources import acre_records as AR, acre_outline as AO

    return AR, AO


def _dossier_for(fips: str, abstract: str, block: str, section: str) -> tuple[str, str] | None:
    AR, _ = _integration()
    county = AR.county_name(fips)
    if not county:
        return None
    for did in AR.dossiers(county.lower()):
        m = (AR.scope(county.lower(), did) or {}).get("match") or {}
        if (
            str(m.get("abstract")) == abstract
            and str(m.get("block")).upper() == block.upper()
            and str(m.get("section")) == section
        ):
            return county.lower(), did
    return None


def _survey_polygons(fips: str, abstract: str, block: str, section: str) -> list[dict]:
    code = fips[2:]
    out = []
    for p in sorted(glob.glob(os.path.join(RRCGIS, "*.json"))):
        try:
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        for s in d.get("surveys") or []:
            ab = str(s.get("abstract") or "")
            if (
                ab in (code + abstract, abstract)
                and str(s.get("block") or "").upper() == block.upper()
                and str(s.get("section") or "") == section
            ):
                out.append({**s, "read": (d.get("meta") or {}).get("read"), "file": os.path.relpath(p, ROOT)})
    return out


def resolve(pid: str) -> dict:
    """A property id read into what this machine holds for it: county, polygons, accounts and acres."""
    m = _PID.fullmatch(pid or "")
    if not m:
        raise ValueError("a property id is tx:<county fips>:a<abstract>:b<block>:s<section>")
    fips, abstract, block, section = m.groups()
    out: dict = {
        "pid": pid,
        "fips": fips,
        "unit": {"abstract": abstract, "block": block, "section": section},
        "boundaries": [],
        "accounts": [],
        "acreage": {},
        "dossier": None,
        "notes": [],
    }
    for s in _survey_polygons(fips, abstract, block, section)[:1]:
        out["boundaries"].append(
            {
                "kind": "survey",
                "rings": s["rings"],
                "source": "Railroad Commission map service, Surveys layer (the General Land Office's survey drawing)",
                "read": s["read"],
                "file": s["file"],
                "basis": "measured from the drawing",
            }
        )
    try:
        hit = _dossier_for(fips, abstract, block, section)
    except Exception as exc:  # noqa: BLE001 — the integration layer may be absent
        hit = None
        out["notes"].append(f"county records not read: {type(exc).__name__}")
    if hit:
        county, did = hit
        AR, AO = _integration()
        sc = AR.scope(county, did) or {}
        out["county"] = county.title()
        # the title from the unit's numbers: a survey's name is a grantee's, and is not shown (DATA_RIGHTS.md)
        dossier: dict = {
            "county": county,
            "id": did,
            "title": f"Section {section}, Block {block}, Abstract {abstract}, {county.title()} County",
        }
        out["dossier"] = dossier
        accts = sc.get("accounts") or []
        try:
            inv = {a["account"]: a for a in AR.accounts_for_acreage(county, did)}
        except Exception:  # noqa: BLE001
            inv = {}
        out["accounts"] = [
            {
                "account": a.get("apn"),
                "roll_acres": a.get("legal_acres"),
                "drawn_acres": a.get("drawn_acres"),
                "in_parcel_inventory": (inv.get(a.get("apn")) or {}).get("in_parcel_inventory"),
            }
            for a in accts
        ]
        roll = [a.get("legal_acres") for a in accts if isinstance(a.get("legal_acres"), (int, float))]
        drawn = sorted({round(a["drawn_acres"], 1) for a in accts if isinstance(a.get("drawn_acres"), (int, float))})
        out["acreage"] = {
            "roll_acres_total": round(sum(roll), 2) if roll else None,
            "roll_accounts": len(roll),
            "drawn_acres_distinct": drawn,
            "drawn_minus_roll": round(drawn[0] - sum(roll), 1) if roll and len(drawn) == 1 else None,
            "basis": "the roll's acres as the appraisal district records them, and the outline's acres "
            "measured from the parcel layer's drawing (the dossier's scope)",
        }
        try:
            ol = AO.for_accounts(county, [a["account"] for a in out["accounts"] if a.get("account")])
            for p in ol.get("outlines") or []:
                out["boundaries"].append(
                    {
                        "kind": "appraisal",
                        "rings": p["rings"],
                        "accounts": p["accounts"],
                        "source": p.get("source"),
                        "read": p.get("fetched"),
                        "basis": "measured",
                    }
                )
            if not ol.get("outlines"):
                out["notes"].append(
                    "no appraisal outline is cached on this machine (the portal caches one when the "
                    "account's site page opens); the survey polygon is drawn"
                )
        except Exception as exc:  # noqa: BLE001
            out["notes"].append(f"appraisal outlines not read: {type(exc).__name__}")
        try:
            rrc = AR._json(os.path.join(AR.dossier_dir(county, did), "rrc.json"), {}) or {}
            dossier["rrc"] = {
                "retrieved": rrc.get("retrieved"),
                "wells": {
                    wellid.api8(w.get("api10")): {
                        **{
                            k: w.get(k)
                            for k in (
                                "on_tract",
                                "lateral_under",
                                "profile",
                                "spud",
                                "completed",
                                "issued",
                                "total_depth_ft",
                                "horizontal",
                            )
                        },
                        "p16": _p16(w.get("p16")),
                    }
                    for w in rrc.get("wells") or []
                },
            }
        except Exception:  # noqa: BLE001
            pass
        dossier["research"] = _research(AR, county, did, pid)
    if not out["boundaries"]:
        out["notes"].append("no polygon for this survey unit is held: run platform/subsurface/rrcgis.py for its area")
    return out


P16_TRACT_KEYS = ("tract", "id", "beginning_acres", "allocated_acres")


def _research(AR, county: str, did: str, pid: str) -> dict:
    """What the county research holds, by count only: its findings quote documents, its checks name who read them,
    and its scope's prose names the survey (a grantee's name), so none of them is read into a scene. The research
    itself is the property workspace's (integration)."""
    d = AR.dossier_dir(county, did)
    sc = AR._json(os.path.join(d, "scope.json"), {}) or {}
    findings = AR._json(os.path.join(d, "findings.json"), []) or []
    checks = AR._json(os.path.join(d, "checks.json"), {}) or {}
    docs = [k for k in checks if k != "privacy_boxes"]
    return {
        "collections_searched": len(sc.get("collections") or []),
        "findings": len(findings) if isinstance(findings, list) else None,
        "documents_checked": len(docs),
        "search_limits": len(sc.get("search_limits") or []),
        "workspace": f"/property?uid={pid}",
        "said_as": "the county's deed, lease and title research for the tract: its findings, documents, ownership and "
        "minerals tabs are in the property workspace. Nothing here determines a mineral or leasehold interest.",
    }


def _p16(p) -> dict | None:
    """A P-16's link and its tracts' acres, and nothing else: the filing also lists the leases of the wells it
    carries, by name, which never leave the county record (DATA_RIGHTS.md)."""
    if not isinstance(p, dict):
        return None
    return {
        "url": p.get("url"),
        "file": p.get("file"),
        "tracts": [{k: t.get(k) for k in P16_TRACT_KEYS} for t in p.get("tracts") or [] if isinstance(t, dict)],
    }


def _centroid(rings) -> tuple[float, float]:
    from shapely.geometry import Polygon

    c = Polygon(rings[0], rings[1:]).centroid
    return c.x, c.y


# ------------------------------------------------------------------------------------------------------- wells --
def _date(v):
    return v if isinstance(v, str) and v else None


def _status(r: dict, cls: str) -> str:
    if cls == "D":
        return "permitted (no completion on file)"
    if r.get("plugged"):
        return "plugged"
    p = r.get("production") or {}
    last12 = p.get("last12") if isinstance(p.get("last12"), list) else None
    if last12 and any((v or 0) > 0 for v in last12):
        return "producing (in the dump's last twelve months)"
    if r.get("shut_in"):
        return f"shut in since {r['shut_in']} (its last filing)"
    if p:
        return "no production in the dump's last twelve months"
    return "no production on file"


def _production(r: dict) -> dict | None:
    p = r.get("production")
    if not isinstance(p, dict):
        return None
    vols = lambda v: (
        {"oil_bbl": v[0], "gas_mcf": v[1], "condensate_bbl": v[2], "casinghead_mcf": v[3]}
        if isinstance(v, list) and len(v) >= 4
        else None
    )
    basis = p.get("basis") or "unstated"
    return {
        "basis": basis,
        "first_month": p.get("first"),
        "last_month": p.get("last"),
        "months": p.get("months"),
        "cumulative": vols(p.get("cum")),
        "first_6_months": vols(p.get("m6")),
        "first_12_months": vols(p.get("m12")),
        "first_24_months": vols(p.get("m24")),
        "last_12_months": {"oil_and_condensate_bbl": p["last12"][0], "gas_mcf": p["last12"][1]}
        if isinstance(p.get("last12"), list) and len(p["last12"]) >= 2
        else None,
        "peak_month": {"oil_and_condensate_bbl": p["peak"][0], "month": p["peak"][1]}
        if isinstance(p.get("peak"), list) and len(p["peak"]) >= 2
        else None,
        "first_12_months_filed": p.get("y12"),
        "leases_summed": p.get("leases"),
        "shared": basis.startswith("lease of"),
        "note": (
            "the lease's production, shared by its wells and never split among them here"
            if basis.startswith("lease of")
            else "this well's own production (its lease has one well)"
            if basis == "well"
            else basis
        ),
        "source": "RRC Production Data Query dump, months flagged filed only (data/oil/wells.meta.json)",
    }


def _completion(r: dict) -> dict | None:
    f = r.get("frac") if isinstance(r.get("frac"), dict) else None
    out = {}
    if f:
        out["frac"] = {
            "start": f.get("start"),
            "end": f.get("end"),
            "tvd_ft": f.get("tvd"),
            "base_water_gal": f.get("water_gal"),
            "proppant_lb": f.get("proppant_lb"),
            "proppant_basis": f.get("proppant_method"),
            "proppant_types": f.get("proppant_types"),
            "fluid": f.get("fluid"),
            "acid": f.get("acid"),
            "disclosures": f.get("disclosures"),
            "source": "FracFocus registry download, the job's disclosure (no trade names, suppliers or "
            "ingredients kept)",
        }
    for k in ("proppant_lb_per_ft", "fluid_bbl_per_ft"):
        if isinstance(r.get(k), (int, float)):
            out[k] = r[k]
    if r.get("perf_top") is not None:
        out["perforations"] = {
            "top_md_ft": r.get("perf_top"),
            "bottom_md_ft": r.get("perf_bottom"),
            "intervals": r.get("perf_intervals"),
            "gross_ft": r.get("lateral_ft"),
            "basis": "the current completion's gross perforated interval (Full Wellbore file)",
        }
    if r.get("casing"):
        out["casing"] = [
            {
                "size_in": c[0],
                "weight_lb_ft": c[1],
                "set_md_ft": c[2],
                "stage_tool_ft": c[3],
                "cement_sacks": c[4],
                "hole_in": c[5],
                "top_of_cement": c[6],
            }
            for c in r["casing"]
            if isinstance(c, list) and len(c) >= 7
        ]
    return out or None


def _events(r: dict, cls: str, dossier: dict | None) -> list[dict]:
    ev = []
    hz: dict = r.get("hz_permit") if isinstance(r.get("hz_permit"), dict) else {}  # type: ignore[assignment]
    if hz.get("issued"):
        ev.append(
            {
                "kind": "permit_issued",
                "date": hz["issued"],
                "available": hz["issued"],
                "source": "RRC horizontal drilling permits (DAF318)",
            }
        )
    if dossier and dossier.get("spud"):
        ev.append(
            {
                "kind": "spud",
                "date": dossier["spud"],
                "available": None,
                "source": "RRC Drilling Permit (W-1) query, as retrieved for the dossier",
            }
        )
    if _date(r.get("drl_compl")):
        ev.append(
            {
                "kind": "drilling_completed",
                "date": r["drl_compl"],
                "available": _date(r.get("w2g1")),
                "source": "RRC Full Wellbore file (W-2/G-1)",
            }
        )
    if r.get("frac") and isinstance(r["frac"], dict) and r["frac"].get("start"):
        ev.append(
            {
                "kind": "frac_job",
                "date": r["frac"]["start"],
                "end": r["frac"].get("end"),
                "available": None,
                "source": "FracFocus disclosure",
            }
        )
    if _date(r.get("compl")):
        ev.append(
            {
                "kind": "completed",
                "date": r["compl"],
                "available": _date(r.get("w2g1")),
                "source": "RRC Full Wellbore file (the current completion filing)",
            }
        )
    p = r.get("production") or {}
    if p.get("first"):
        ev.append(
            {
                "kind": "first_production",
                "date": p["first"] + "-01",
                "month": p["first"],
                "available": None,
                "source": "RRC Production Data Query dump",
                "basis": p.get("basis"),
            }
        )
    for pl in r.get("plugs") or []:
        if isinstance(pl, list) and pl and pl[0]:
            ev.append(
                {
                    "kind": "plugged",
                    "date": pl[0],
                    "available": pl[1] if len(pl) > 1 else None,
                    "source": "RRC W-3 plugging record",
                }
            )
    if r.get("shut_in"):
        ev.append(
            {
                "kind": "shut_in",
                "date": str(r["shut_in"]) + "-01",
                "month": r["shut_in"],
                "available": None,
                "source": "RRC Full Wellbore file",
            }
        )
    ev.sort(key=lambda e: e["date"])
    return ev


def _formations_of(r: dict, basin: str) -> dict:
    tops, unread = [], 0
    e = r.get("elev")
    elev = float(e[0]) if isinstance(e, list) and e and isinstance(e[0], (int, float)) else None
    for f in r.get("forms") or []:
        if not isinstance(f, list) or len(f) < 2:
            continue
        u = F.read_name(f[0], basin)
        if u is None:
            unread += 1
            continue
        if isinstance(f[1], (int, float)) and f[1] > 0:
            tops.append({"unit": u, "depth_ft": f[1], "subsea_ft": (elev - f[1]) if elev is not None else None})
        else:
            tops.append({"unit": u, "depth_ft": None, "subsea_ft": None})
    return {
        "tops": tops,
        "names_not_read": unread,
        "basis": "the operator's formation record on the completion filing, read into canonical units; a name "
        "the crosswalk does not read is counted, not shown",
    }


def _documents(api: str, dossier: dict | None) -> list[dict]:
    a8 = wellid.api8(api)
    docs = [
        {
            "kind": "map",
            "label": "RRC public GIS viewer",
            "url": "https://gis.rrc.texas.gov/GISViewer/",
            "how": f"search API {a8}",
        },
        {
            "kind": "permits",
            "label": "RRC drilling permit (W-1) query",
            "url": f"{EWA}/drillingPermitsQueryAction.do",
            "how": f"search API {a8}",
        },
        {
            "kind": "wellbore",
            "label": "RRC wellbore query",
            "url": f"{EWA}/wellboreQueryAction.do",
            "how": f"search API {a8}",
        },
        {
            "kind": "completion",
            "label": "RRC completion records (W-2, G-1, directional surveys, plats)",
            "url": "https://webapps.rrc.texas.gov/CMPL/publicHomeAction.do",
            "how": "a person opens it: its robots.txt bars automated retrieval, so nothing here reads it",
        },
    ]
    p16 = (dossier or {}).get("p16")
    if isinstance(p16, dict) and p16.get("url"):
        docs.append(
            {
                "kind": "p16",
                "label": "P-16 acreage designation (the filing's attachment)",
                "url": p16["url"],
                "how": "a person opens it",
            }
        )
    return docs


def _rrc_lines(lon: float, lat: float) -> dict:
    """The Commission's drawn lines with an API, from every held map-service read whose box holds the point."""
    out = {}
    for p in sorted(glob.glob(os.path.join(RRCGIS, "*.json"))):
        try:
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        bb = (d.get("meta") or {}).get("box_wgs84")
        if not bb or not (bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3]):
            continue
        for ln in d.get("lines") or []:
            if ln.get("api8"):
                out.setdefault(ln["api8"], {**ln, "read": d["meta"].get("read")})
    return out


def _line_check(ln: dict, g: dict, frame: geodesy.Frame, rings) -> dict:
    """The Commission's drawing of the hole beside the store's positions: how far apart their ends are, and the
    footage the drawing puts under the property. Two records of one hole agreeing is evidence; disagreeing is a
    question for the record."""
    pts = [frame.to_local(x, y) for x, y in ln["path"]]
    out = {
        "vertices": len(pts),
        "read": ln.get("read"),
        "match_m": ln.get("match_m"),
        "source": "Railroad Commission map service, Horizontal/Directional Lines layer (drawn from the filed plat)",
    }
    if g.get("surface"):
        out["start_vs_surface_ft"] = round(
            math.hypot(pts[0][0] - g["surface"]["x"], pts[0][1] - g["surface"]["y"]), 1
        )
    if g.get("bottom"):
        out["end_vs_bottom_ft"] = round(math.hypot(pts[-1][0] - g["bottom"]["x"], pts[-1][1] - g["bottom"]["y"]), 1)
    if rings:
        fi = measure.footage_inside([[x, y, 0.0] for x, y in pts], rings)
        out["under_property_plan_ft"] = round(fi["plan_ft"], 1)
    return out


def _box_ll(frame: geodesy.Frame, half_ft: float) -> tuple[float, float, float, float]:
    lon0, lat0 = frame.to_geo(-half_ft, -half_ft)
    lon1, lat1 = frame.to_geo(half_ft, half_ft)
    return lon0, lat0, lon1, lat1


def _water_wells(county: str | None, frame: geodesy.Frame, half_ft: float, ground: float) -> dict:
    if not county:
        return {"wells": [], "availability": "no county"}
    p = os.path.join(SDR, f"{county.title()}.json.gz")
    try:
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {"wells": [], "availability": f"no driller's reports are held for {county.title()} County"}
    out = []
    for wid, lat, lon in d.get("points") or []:
        x, y = frame.to_local(lon, lat)
        if abs(x) > half_ft or abs(y) > half_ft:
            continue
        w = (d.get("wells") or {}).get(str(wid)) or {}
        bh = [b.get("bottom_ft") for b in w.get("borehole") or [] if isinstance(b.get("bottom_ft"), (int, float))]
        depth = max(bh) if bh else None
        lv = [l for l in w.get("levels") or [] if isinstance(l.get("ft"), (int, float))]
        tests = [t for t in w.get("tests") or [] if isinstance(t.get("gpm"), (int, float))]
        out.append(
            {
                "id": f"sdr:{wid}",
                "x": x,
                "y": y,
                "lon": lon,
                "lat": lat,
                "z": ground,
                "depth_ft": depth,
                "screens": [
                    {"top_ft": s[0], "bottom_ft": s[1], "kind": s[2] if len(s) > 2 else None}
                    for s in w.get("screened") or []
                    if isinstance(s, list) and len(s) >= 2
                ],
                "water_strata": [
                    {"top_ft": s.get("top_ft"), "bottom_ft": s.get("bottom_ft"), "quality": s.get("water")}
                    for s in w.get("strata") or []
                ],
                "levels": [{"ft_below_surface": l["ft"], "date": l.get("date")} for l in lv],
                "tests": [
                    {
                        "type": t.get("type"),
                        "gpm": t.get("gpm"),
                        "basis": t.get("form"),
                        "drawdown_ft": t.get("drawdown_ft"),
                        "hours": t.get("hours"),
                    }
                    for t in tests
                ],
                "drilling_method": [m.get("method") for m in w.get("drilling_method") or []],
            }
        )
    return {
        "wells": out,
        "availability": "available",
        "count": len(out),
        "source": "TWDB Submitted Drillers Reports, held statewide (data/water/sdr_tech)",
        "z_basis": f"drawn from the scene's ground level ({ground:,.0f} ft): a driller's report gives depths below "
        f"land surface and no elevation",
        "is_not": "evidence of sustainable supply, of a water right, or of any connection to an oil or gas well",
    }


def build(
    center_lonlat: tuple[float, float],
    *,
    radius_mi: float = DEFAULT_RADIUS_MI,
    boundaries: list[dict] | None = None,
    property_info: dict | None = None,
    basin: str = "midland",
    county: str | None = None,
    with_formations: bool = True,
    with_water: bool = True,
    surveys: dict | None = None,
) -> dict:
    lon0, lat0 = center_lonlat
    frame = geodesy.Frame(round(lat0, 6), round(lon0, 6))
    half = radius_mi * MI_FT
    bb = _box_ll(frame, half * 1.6)
    raw = store.in_box(*bb)
    dossier_wells = ((property_info or {}).get("dossier") or {}).get("rrc", {}).get("wells") or {}
    # place every bore; keep those within the radius of the centre in plan, by any point of their path
    elevs = [
        float(r["elev"][0])
        for r in raw
        if isinstance(r.get("elev"), list) and r["elev"] and isinstance(r["elev"][0], (int, float))
    ]
    ground = statistics.median(elevs) if elevs else None
    bounds_local = []
    for b in boundaries or []:
        bounds_local.append(
            {
                **{k: v for k, v in b.items() if k != "rings"},
                "rings": [[list(frame.to_local(x, y)) for x, y in ring] for ring in b["rings"]],
                "rings_wgs84": b["rings"],
            }
        )
    for b in bounds_local:
        from shapely.geometry import Polygon

        b["acres"] = round(Polygon(b["rings"][0], b["rings"][1:]).area / units.SQFT_PER_ACRE, 1)
    lines = _rrc_lines(lon0, lat0)
    wells = []
    from . import surveys as SV

    for r in raw:
        acc = (surveys or {}).get(wellid.STATE_TX + r["api"])
        g = SV.geometry(r, frame, acc, default_ground=ground) if acc else T.build(r, frame, default_ground=ground)
        pts = [[g["surface"]["x"], g["surface"]["y"]]] if g.get("surface") else []
        pts += [[p[0], p[1]] for p in g["path"]]
        if g.get("bottom"):
            pts.append([g["bottom"]["x"], g["bottom"]["y"]])
        if not pts:
            continue
        near = min(math.hypot(x, y) for x, y in pts)
        if near > half and g.get("surface") and g.get("bottom"):
            # a hole drawn as points only still counts where the line between its two locations passes near
            near = measure.segment_distance(
                [g["surface"]["x"], g["surface"]["y"], 0.0],
                [g["bottom"]["x"], g["bottom"]["y"], 0.0],
                [0.0, 0.0, 0.0],
                [0.0, 0.0, 0.0],
            )[0]
        if near > half:
            continue
        api = wellid.display(r["api"])
        dos = dossier_wells.get(r["api"])
        rel: dict = {"in_dossier": dos is not None}
        if dos:
            rel.update({"dossier_on_tract": dos.get("on_tract"), "dossier_lateral_under": dos.get("lateral_under")})
            if isinstance(dos.get("p16"), dict):
                rel["p16_tracts"] = dos["p16"].get("tracts")
        if bounds_local:
            main = bounds_local[0]
            sx, sy = g["surface"]["x"], g["surface"]["y"]
            from shapely.geometry import Point, Polygon

            poly = Polygon(main["rings"][0], main["rings"][1:]).buffer(0)
            rel["surface_on_property"] = bool(poly.contains(Point(sx, sy)))
            if g["path"]:
                fi = measure.footage_inside(g["path"], main["rings"])
                rel["path_under_property_plan_ft"] = round(fi["plan_ft"], 1)
                rel["path_under_property_along_hole_ft"] = round(fi["along_hole_ft"], 1)
                if g.get("heel") and g.get("toe"):
                    lat_path = [
                        [g["heel"]["x"], g["heel"]["y"], g["heel"]["z"]],
                        [g["toe"]["x"], g["toe"]["y"], g["toe"]["z"]],
                    ]
                    rel["lateral_under_property_ft"] = round(
                        measure.footage_inside(lat_path, main["rings"])["plan_ft"], 1
                    )
                if g["perforations"]:
                    pp = g["perforations"][0]["path"]
                    rel["perforated_under_property_ft"] = round(
                        measure.footage_inside(pp, main["rings"])["plan_ft"], 1
                    )
            rel["basis"] = (
                "footage measured on the constructed path against the survey polygon in plan: a research "
                "figure, not a production allocation, which is the operator's and the Commission's"
            )
        rl = lines.get(r["api"])
        if rl:
            rel["rrc_line"] = _line_check(rl, g, frame, bounds_local[0]["rings"] if bounds_local else None)
        cls = g["class"]
        wells.append(
            {
                "uid": wellid.well_uid(r["api"]),
                "api": api,
                "api8": r["api"],
                "class": cls,
                "class_name": quality.CLASSES[cls]["name"],
                "construction": g["construction"],
                "horizontal": bool(r.get("horizontal")),
                "status": _status(r, cls),
                "play": r.get("play"),
                "path": [[round(v, 2) for v in p] for p in g["path"]],
                "md": [round(v, 1) for v in g["md"]],
                "segments": g["segments"],
                "perforations": g["perforations"],
                "surface": g.get("surface"),
                "bottom": g.get("bottom"),
                "heel": g.get("heel"),
                "toe": g.get("toe"),
                "derived": g["derived"],
                "checks": g["checks"],
                "assumptions": g["assumptions"],
                "limitations": g["limitations"],
                "depth_reference": g.get("depth_reference"),
                "depths": {
                    "total_depth_ft": r.get("td"),
                    "plugback_ft": r.get("plugback"),
                    "perf_top_md_ft": r.get("perf_top"),
                    "perf_bottom_md_ft": r.get("perf_bottom"),
                    "lateral_ft": r.get("lateral_ft"),
                    "displacement_ft": r.get("displacement_ft"),
                    "permitted_td_ft": (r.get("hz_permit") or {}).get("permitted_td")
                    if isinstance(r.get("hz_permit"), dict)
                    else None,
                },
                "dates": {
                    "permit_issued": (r.get("hz_permit") or {}).get("issued")
                    if isinstance(r.get("hz_permit"), dict)
                    else None,
                    "spud": (dos or {}).get("spud"),
                    "drilling_completed": _date(r.get("drl_compl")),
                    "original_completion": _date(r.get("orig_compl")),
                    "completed": _date(r.get("compl")),
                    "filing_received": _date(r.get("w2g1")),
                    "first_production": (r.get("production") or {}).get("first"),
                },
                "survey_on_file": {
                    "directional_survey": bool(r.get("dir_survey")),
                    "inclination_report": bool(r.get("w12")),
                    "held_here": False,
                },
                "survey": g.get("survey"),
                "production": _production(r),
                "completion": _completion(r),
                "formations": _formations_of(r, basin),
                "parent_child": r.get("parent_child"),
                "events": _events(r, cls, dos),
                "relation": rel,
                "documents": _documents(api or r["api"], dos),
            }
        )
    wells.sort(
        key=lambda w: (
            not w["relation"].get("surface_on_property", False),
            -(w["relation"].get("path_under_property_plan_ft") or 0),
            w["api"],
        )
    )
    scene = {
        "version": SCENE_VERSION,
        "built": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "frame": frame.to_dict(),
        "radius_mi": radius_mi,
        "ground_ft": ground,
        "ground_basis": "the median of the filed elevations of the wells read; no terrain model is held, so the "
        "surface is drawn flat at it",
        "property": property_info,
        "boundaries": bounds_local,
        "wells": wells,
        "legend": quality.legend(),
        "store": store.as_of(),
        "basin": basin,
    }
    counts = {}
    for w in wells:
        counts[w["class"]] = counts.get(w["class"], 0) + 1
    scene["counts"] = {
        "wells": len(wells),
        "by_class": counts,
        "horizontal": sum(1 for w in wells if w["horizontal"]),
        "under_property": sum(1 for w in wells if (w["relation"].get("path_under_property_plan_ft") or 0) > 0),
        "drilled_under_property": sum(
            1
            for w in wells
            if w["class"] in ("A", "B") and (w["relation"].get("path_under_property_plan_ft") or 0) > 0
        ),
        "surface_on_property": sum(1 for w in wells if w["relation"].get("surface_on_property")),
        "class_a": counts.get("A", 0),
    }
    if with_formations:
        scene["formations"] = _formations(raw, frame, basin, wells)
    if with_water and ground is not None:
        scene["water"] = _water_wells(county, frame, half, ground)
    scene["production"] = _monthly_all(wells, {r["api"]: r for r in raw})
    n_a = scene["counts"]["class_a"]
    scene["limitations"] = [
        (
            f"{n_a} well{'s are' if n_a != 1 else ' is'} drawn from directional surveys accepted in this workspace "
            "(surveys.py); every other path is built from records. "
            if n_a
            else "No directional survey is held for any well here: no path is class A. "
        )
        + "The Commission's completion packets, where surveys are filed, bar automated retrieval (robots.txt); a "
        "person can open them from each well's links and upload a survey for review.",
        "Class B paths are constructions from the records (trajectory.py): their kickoffs, curves and lateral courses "
        "are estimated, and each well says which parts are.",
        "Operator, lease and well names are not stored or shown (docs/subsurface/DATA_RIGHTS.md).",
        "Production is on its reporting basis: a lease's oil is the lease's, shared by its wells, never split here.",
        "No terrain model is held: the ground is drawn flat at the wells' median filed elevation.",
    ]
    return scene


def completed_length(w: dict) -> tuple[float | None, str | None]:
    """The length a per-foot figure divides by: the gross perforated interval where the record has both ends, else
    the lateral length on file; said with which it is."""
    d = w.get("depths") or {}
    top, bot = d.get("perf_top_md_ft"), d.get("perf_bottom_md_ft")
    if isinstance(top, (int, float)) and isinstance(bot, (int, float)) and bot - top > 100:
        return float(bot - top), "gross perforated interval (measured depths on the completion filing)"
    if isinstance(d.get("lateral_ft"), (int, float)) and d["lateral_ft"] > 100:
        return float(d["lateral_ft"]), "lateral length on file"
    return None, None


def operator_changes(leases: list[dict]) -> list[dict]:
    """Each change of the operator number on a lease's filed months, as an event of the wells on it: the first month
    of the new number's run, the numbers before and after (no name). When the change reached the Commission is not
    held, so it has no arrival date."""
    out = []
    for L in leases:
        hist = L.get("operator_history") or []
        for prev, run in zip(hist, hist[1:]):
            if run[0] and run[2] and prev[2] and run[2] != prev[2]:
                out.append({"kind": "operator_change", "date": f"{run[0]}-01", "available": None,
                            "lease": L.get("lease"), "from_no": prev[2], "to_no": run[2],
                            "source": "RRC Production Data Query dump: the operator number on the lease's filed "
                                      "months"})
    return out


def _monthly_all(wells: list[dict], raw_by_api: dict) -> dict:
    """Each well's monthly figures where an extract of the production dump holds its leases (prodmonthly.py), and a
    modified hyperbolic curve for a well-basis well with a year of months from its peak; the months themselves are
    served by /production."""
    held = fitted = 0
    extracts = set()
    for w in wells:
        p = w.get("production")
        s = PR.series(w["api8"])
        if s is None:
            if isinstance(p, dict):
                p["monthly"] = {"held": False, "why": "no extract of the production dump covers this well"}
            continue
        held += 1
        extracts.add(s["extract"])
        ft, basis = completed_length(w)
        r = raw_by_api.get(w["api8"]) or {}
        m = PR.metrics(s, completed_ft=ft if w.get("horizontal") else None, completed_basis=basis,
                       test=r.get("test") if isinstance(r.get("test"), dict) else None)
        dec = None
        if s["basis"] == "well" and m.get("state") == "reported" and (m.get("producing_months") or 0) >= 12:
            f = PR.fit(s, models=["modified_hyperbolic"])
            mm = (f.get("models") or {}).get("modified_hyperbolic") or {}
            if mm.get("state") == "fitted":
                fitted += 1
                dec = {
                    "model": "modified_hyperbolic",
                    "qi_bpd": mm["qi_bpd"],
                    "di_nominal_a_year": mm["di_nominal_a_year"],
                    "b": mm["b"],
                    "first_year_decline": mm["first_year_decline"],
                    "r2_log": mm["r2_log"],
                    "months_fitted": f["months_fitted"],
                    "modelled_recovery_bbl": mm["forecast"]["modelled_recovery_bbl"],
                    "months_forecast": mm["forecast"]["months_forecast"],
                    "quality": mm["quality"],
                    "at_bound": mm["at_bound"],
                    "said_as": "modelled: a curve fitted to the reported months, a research estimate, not reserves",
                }
        ops = sorted({L["operator_no"] for L in s["leases"] if L.get("operator_no") and L.get("counted")})
        alloc = None
        if w.get("horizontal") and (s["basis"] == "lease" or s.get("own_months_start_late")):
            al = PR.allocated_series(w["api8"], s)
            if al:
                per = {}
                for meth, ser in al["series"].items():
                    mm = PR.metrics(ser, completed_ft=ft, completed_basis=basis)
                    pf = mm.get("per_1000_ft") or {}
                    per[meth] = {
                        "first_12_liquids_bbl": ((mm.get("first_months") or {}).get("12") or {}).get("liquids_bbl"),
                        "cumulative_liquids_bbl": (mm.get("cumulative") or {}).get("liquids_bbl"),
                        "first_12_per_1000_ft": pf.get("first_12_liquids_bbl"),
                        "cumulative_per_1000_ft": pf.get("cumulative_liquids_bbl"),
                    }
                rng = {}
                for k in ("first_12_per_1000_ft", "cumulative_per_1000_ft", "first_12_liquids_bbl",
                          "cumulative_liquids_bbl"):
                    vals = [v[k] for v in per.values() if v.get(k) is not None]
                    rng[k] = [min(vals), max(vals)] if vals else None
                alloc = {
                    "state": "modelled",
                    "lease": al["lease"],
                    "methods": per,
                    "range": rng,
                    "bores_sharing": al["bores_with_months"],
                    "bores_on_lease": len(al["bores"]),
                    "said_as": "modelled: the lease's months given out among its bores by three rules; the spread "
                    "between them is the allocation's uncertainty. Not a reported figure.",
                }
        mon = {
            "held": True,
            "extract": s["extract"],
            "basis": s["basis"],
            "leases": [{**{k: L[k] for k in ("lease", "kind", "bores_on_it", "operator_no", "field_no")},
                        "operator_history": L.get("operator_history") or []} for L in s["leases"]],
            "operator_no": ops[0] if len(ops) == 1 else None,
            "operators_now": ops,
            "metrics": m,
            "decline": dec,
            "allocated": alloc,
            "own_months_start_late": s.get("own_months_start_late"),
            "also_on": [{k: L[k] for k in ("lease", "bores_on_it", "liquids_bbl")} for L in s.get("also_on") or []],
            "newest_month": s["newest_month"],
            "dump": s.get("dump"),
        }
        w.setdefault("events", []).extend(operator_changes(s["leases"]))
        if isinstance(p, dict):
            p["monthly"] = mon
        else:
            w["production"] = {"basis": s["basis"], "monthly": mon,
                               "note": "not in the wells store's summary; the months are the extract's"}
    return {
        "wells_with_months": held,
        "wells_fitted": fitted,
        "wells_allocated": sum(
            1 for w in wells if (((w.get("production") or {}).get("monthly") or {}).get("allocated"))
        ),
        "extracts": sorted(extracts),
        "rules": PR.__doc__.split("\n\n")[1].strip() if PR.__doc__ else None,
        "assumptions": {"terminal_decline_a_year": PR.D_MIN, "stops_at_bpd": PR.Q_LIMIT_BPD,
                        "horizon_years": PR.HORIZON_YEARS, "boe_mcf": PR.BOE_MCF},
    }


def _formations(raw: list[dict], frame: geodesy.Frame, basin: str, wells: list[dict]) -> dict:
    half = FORMATION_BOX_MI * MI_FT
    near = []
    for r in raw:
        if r.get("lat") is None:
            continue
        x, y = frame.to_local(r["lon"], r["lat"])
        if abs(x) <= half and abs(y) <= half:
            near.append(r)
    ps, counts = F.picks(near, frame, basin)
    surfaces = {}
    for unit in SURFACE_UNITS:
        s = F.surface(unit, ps, GRID_FT, (-half, -half, half, half))
        if s:
            s["contours"] = F.contour_lines(s["grid"])
            surfaces[unit] = s
    for w in wells:
        if w["horizontal"] and w.get("heel") and w["class"] in ("A", "B"):
            if (w.get("derived") or {}).get("tvd_conflict_ft"):
                w["landing"] = {
                    "unit": None,
                    "why": f"the well's vertical-depth records disagree by "
                    f"{w['derived']['tvd_conflict_ft']:,.0f} ft: the bench is not read",
                }
                continue
            mid = [(w["heel"]["x"] + w["toe"]["x"]) / 2, (w["heel"]["y"] + w["toe"]["y"]) / 2, w["heel"]["z"]]
            w["landing"] = F.bench_at(mid[2], mid[0], mid[1], surfaces)
    return {
        "surfaces": surfaces,
        "picks": [
            {
                "api": p.api,
                "unit": p.unit,
                "x": round(p.x, 1),
                "y": round(p.y, 1),
                "subsea_ft": p.subsea_ft,
                "depth_ft": p.depth_ft,
            }
            for p in ps
            if p.unit in SURFACE_UNITS
        ],
        "counts": {**counts, "wells_read": len(near), "box_mi": FORMATION_BOX_MI * 2},
        "method": "inverse distance weighting (power 2) inside the picks' hull, 500 ft grid; leave-one-out "
        "cross-validation per surface; picks more than 400 ft from their neighbours set aside",
        "is_not": "a geological model: these are operators' filed tops interpolated, with their stated error",
        "basin": basin,
    }


def for_property(pid: str, radius_mi: float = DEFAULT_RADIUS_MI, **kw) -> dict:
    info = resolve(pid)
    bounds = info["boundaries"]
    if bounds:
        center = _centroid(bounds[0]["rings"])
    else:
        raise LookupError("no polygon is held for this property: " + "; ".join(info["notes"]))
    return build(center, radius_mi=radius_mi, boundaries=bounds, property_info=info, county=info.get("county"), **kw)


def for_point(lat: float, lon: float, radius_mi: float = DEFAULT_RADIUS_MI, county: str | None = None, **kw) -> dict:
    return build((lon, lat), radius_mi=radius_mi, boundaries=None, property_info=None, county=county, **kw)
