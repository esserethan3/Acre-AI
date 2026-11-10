#!/usr/bin/env python3
"""TCEQ's watershed protection plans — where a watershed has a written,
EPA-accepted plan to protect its water → data/water/watershed_plans.json
and data/overlays/watershed_plans.geojson (+ .meta.json).

What. Under Clean Water Act §319, TCEQ and the Texas State Soil and Water
Conservation Board sponsor watershed protection plans: locally led,
stakeholder-written plans that identify nonpoint sources of pollution in a
named watershed and set out what the partners will do about them. TCEQ
publishes each plan's watershed boundary with the plan's sponsor, the local
lead that wrote it, the project website, the boundary's own source, the
acreage TCEQ records, and — for the plans EPA has accepted — the acceptance
date. 55 plans on 2026-09-17, 45 of them EPA-accepted.

WHAT A PLAN IS NOT. A watershed protection plan is VOLUNTARY and
NONREGULATORY. It is not a permit, not a discharge limit, not a restriction
on any parcel inside the watershed, and it grants no water to anyone. Being
inside a plan's watershed means a plan exists over the land — which is worth
knowing, because the partners' measures and the funding that follows them
are real — and nothing more. The plan is also not a statement about the
water's quality: a watershed with a plan usually has an identified
impairment, and one without a plan may be impaired and unplanned.

ACCEPTED IS NOT THE SAME AS WRITTEN. EPA acceptance is the point at which a
plan meets the nine elements §319 requires, and it is what unlocks §319
implementation funding. Ten of the 55 carry no acceptance date: they are
plans in development, and this store keeps them apart rather than counting
them as accepted.

THE BOUNDARY IS NOT ALWAYS A WATERSHED. TCEQ records where each boundary
came from, and for 25 of the 55 that source is "TMDL Catchment" — the
boundary was taken from a Total Maximum Daily Load catchment, not delineated
for the plan. That provenance is carried per plan.

Counties. TCEQ publishes no county field, so counties are computed here by
intersecting each plan's own polygon with the county boundaries in
data/boundaries/tx_counties.geojson and measuring the overlap geodesically
(WGS84 ellipsoid, pyproj.Geod). A county is attached only where the overlap
is at least MIN_OVERLAP_ACRES, so a boundary that grazes a neighbouring
county by a digitizing sliver does not become a county with a plan. Every
attachment carries its measured overlap, so the basis of the attachment can
be read rather than trusted.

Sources (read 2026-09-17):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/WatershedPP/MapServer/0

Usage:
  python3 platform/bulk/build_watershed_plans.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP  # noqa: E402
from build_gam_boundaries import rings_to_geometry  # noqa: E402

VERSION = "watershed-plans-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "watershed_plans.json")
GEO_PATH = os.path.join(ROOT, "data", "overlays", "watershed_plans.geojson")
META_PATH = os.path.join(ROOT, "data", "overlays", "watershed_plans.meta.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "tceq_watershed_pp")
LAYER = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/WatershedPP/MapServer/0"

# A plan boundary and a county boundary are digitized separately, so adjacent
# polygons overlap by slivers. 640 acres is one square mile: large enough that
# no sliver survives it, small enough that a genuine corner of a watershed in a
# county does. Every overlap is reported, so the cut can be re-read.
MIN_OVERLAP_ACRES = 640.0
SIMPLIFY_DEG = 0.0002          # about 20 m; these are watersheds tens of km across
ACRES_PER_SQ_M = 1.0 / 4046.8564224


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def _iso(v) -> str | None:
    """TCEQ writes the acceptance date as M/D/YYYY text. A value that does not
    parse is kept verbatim under epa_accepted_raw rather than dropped."""
    t = _s(v)
    if not t:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return _dt.datetime.strptime(t, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _acres(geom) -> float:
    """Geodesic area on the WGS84 ellipsoid, in acres. Chosen over a projected
    area so no projection has to be picked for a state-wide set of watersheds."""
    from pyproj import Geod
    g = Geod(ellps="WGS84")
    a, _ = g.geometry_area_perimeter(geom)
    return abs(a) * ACRES_PER_SQ_M


def load_counties(path: str = COUNTIES) -> list:
    """[(county name, shapely geometry)] from the canonical county file."""
    from shapely.geometry import shape
    with open(path, encoding="utf-8") as fh:
        fc = json.load(fh)
    out = []
    for f in fc["features"]:
        g = shape(f["geometry"])
        if not g.is_valid:
            g = g.buffer(0)
        out.append((f["properties"]["name"], g))
    return out


def counties_for(geom, counties: list, min_acres: float = MIN_OVERLAP_ACRES) -> tuple[list, list]:
    """(attached, rejected) county overlaps for one plan polygon.

    Each entry is {county, overlap_acres, share_of_plan}. A county whose
    measured overlap falls under min_acres is returned in the second list, so
    the ones that were not attached are visible rather than absent."""
    plan_acres = _acres(geom)
    hit, near = [], []
    for name, cg in counties:
        if not geom.intersects(cg):
            continue
        try:
            inter = geom.intersection(cg)
        except Exception:                                   # noqa: BLE001 - shapely topology
            inter = geom.buffer(0).intersection(cg.buffer(0))
        if inter.is_empty:
            continue
        ac = _acres(inter)
        row = {"county": name, "overlap_acres": round(ac, 1),
               "share_of_plan": round(ac / plan_acres, 4) if plan_acres else None}
        (hit if ac >= min_acres else near).append(row)
    hit.sort(key=lambda r: -r["overlap_acres"])
    near.sort(key=lambda r: -r["overlap_acres"])
    return hit, near


def _round(c):
    return [_round(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 4), round(c[1], 4)]


def collect(feats: list[dict], counties: list) -> tuple[dict, list, dict]:
    """(plans keyed by TCEQ's VISION_ID, geojson features, reconciliation)."""
    from shapely.geometry import mapping
    plans, gj, no_geom, dup = {}, [], [], []
    area_ratio = []
    for f in feats:
        a = f.get("attributes") or {}
        vid = _s(a.get("VISION_ID"))
        rings = (f.get("geometry") or {}).get("rings")
        name = _s(a.get("WATERSHED"))
        if not vid:
            no_geom.append({"watershed": name, "why": "no VISION_ID"})
            continue
        if vid in plans:
            dup.append(vid)
            continue
        geom = rings_to_geometry(rings) if rings else None
        hit, near = counties_for(geom, counties) if geom is not None else ([], [])
        measured = round(_acres(geom), 1) if geom is not None else None
        reported = a.get("ACREAGE") if a.get("ACREAGE") else None
        if measured and reported:
            area_ratio.append((vid, round(measured / float(reported), 3)))
        accepted = _iso(a.get("EPA_ACCEPT"))
        plans[vid] = {
            "vision_id": vid,
            "watershed": name,
            "type": _s(a.get("TYPE")),
            "sponsor": _s(a.get("SPONSOR")),
            "local_lead": _s(a.get("LOCAL_LEAD")),
            "website": _s(a.get("WEBSITE")),
            "boundary_source": _s(a.get("BOUNDARYSO")) or None,
            "acreage_reported": int(reported) if reported else None,
            "acreage_measured": measured,
            "epa_accepted": accepted,
            "epa_accepted_raw": _s(a.get("EPA_ACCEPT")) or None,
            "plan_stage": "EPA accepted" if accepted else "in development or acceptance not published",
            "counties": [r["county"] for r in hit],
            "county_overlap": hit,
            "county_overlap_below_threshold": near,
            "has_boundary": geom is not None,
        }
        if geom is not None:
            g = geom.simplify(SIMPLIFY_DEG, preserve_topology=True)
            if not g.is_empty:
                m = mapping(g)
                gj.append({"type": "Feature", "bbox": [round(x, 4) for x in g.bounds],
                           "properties": {"VISION_ID": vid, "WATERSHED": name,
                                          "SPONSOR": plans[vid]["sponsor"],
                                          "EPA_ACCEPTED": accepted or ""},
                           "geometry": {"type": m["type"], "coordinates": _round(m["coordinates"])}})
        else:
            no_geom.append({"vision_id": vid, "watershed": name, "why": "no rings on the feature"})
    gj.sort(key=lambda x: x["properties"]["VISION_ID"])
    ratios = [r for _, r in area_ratio]
    recon = {
        "method": ("each plan's geodesic area (WGS84 ellipsoid) against the ACREAGE integer TCEQ publishes. "
                   "TCEQ's figure is kept as acreage_reported and never replaced; the measured figure sits "
                   "beside it so the two can disagree in the open"),
        "compared": len(ratios),
        "within_5_percent": sum(1 for r in ratios if 0.95 <= r <= 1.05),
        "within_10_percent": sum(1 for r in ratios if 0.90 <= r <= 1.10),
        "min_ratio": min(ratios) if ratios else None,
        "max_ratio": max(ratios) if ratios else None,
        "worst": sorted(area_ratio, key=lambda t: abs(t[1] - 1.0), reverse=True)[:5],
    }
    return plans, gj, {"reconciliation": recon, "features_without_a_plan_record": no_geom, "duplicate_vision_ids": dup}


def build(out_path: str = OUT_PATH, geo_path: str = GEO_PATH, meta_path: str = META_PATH,
          raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    feats = AP.pull(LAYER, raw_dir, do_download, page=50, precision=5)
    counties = load_counties()
    plans, gj, notes = collect(feats, counties)
    today = _dt.date.today().isoformat()
    accepted = sum(1 for p in plans.values() if p["epa_accepted"])
    covered = sorted({c for p in plans.values() for c in p["counties"]})
    by_sponsor: dict = {}
    for p in plans.values():
        by_sponsor[p["sponsor"] or "(none)"] = by_sponsor.get(p["sponsor"] or "(none)", 0) + 1
    by_boundary: dict = {}
    for p in plans.values():
        by_boundary[p["boundary_source"] or "(not stated)"] = by_boundary.get(p["boundary_source"] or "(not stated)", 0) + 1
    meta = {
        "version": VERSION, "retrieved": today, "source_url": LAYER,
        "source": "Texas Commission on Environmental Quality — Watershed Protection Plans (Clean Water Act §319 nonpoint source program)",
        "features": len(feats), "plans": len(plans),
        "epa_accepted": accepted, "not_accepted": len(plans) - accepted,
        "acceptance_dates": sorted({p["epa_accepted"] for p in plans.values() if p["epa_accepted"]})[:1]
                            + sorted({p["epa_accepted"] for p in plans.values() if p["epa_accepted"]})[-1:],
        "by_sponsor": dict(sorted(by_sponsor.items(), key=lambda kv: -kv[1])),
        "by_boundary_source": dict(sorted(by_boundary.items(), key=lambda kv: -kv[1])),
        "counties_with_a_plan": len(covered), "counties_total": 254,
        "county_method": ("computed here: each plan's TCEQ polygon intersected with data/boundaries/tx_counties.geojson, "
                          f"overlap measured geodesically, attached at {MIN_OVERLAP_ACRES:.0f} acres or more. TCEQ publishes "
                          "no county field. Every overlap is stored, including the ones below the threshold, so no attachment "
                          "rests on a name or on a boundary touch"),
        "min_overlap_acres": MIN_OVERLAP_ACRES,
        "limitations": [
            "A watershed protection plan is voluntary and nonregulatory: it is not a permit, not a discharge limit, "
            "not a restriction on any parcel in the watershed, and it grants no water to anyone.",
            "A plan is not a water-quality finding. A planned watershed usually has an identified impairment; an "
            "unplanned one may be impaired and simply unplanned.",
            "EPA acceptance is a status with a date, and the two are kept apart from the plans that have neither: "
            f"{accepted} accepted, {len(plans) - accepted} without a published acceptance date.",
            "The boundary is the plan's project area as TCEQ maps it. For the plans whose boundary_source is "
            "'TMDL Catchment' the outline came from a TMDL catchment rather than a delineation made for the plan.",
            "acreage_reported is TCEQ's own integer and is never replaced; acreage_measured is computed here and the "
            "two are reconciled rather than reconciled away.",
            "Counties are a measured spatial overlap computed here, not a TCEQ attribution.",
            "Organization names and boundary sources are kept exactly as TCEQ publishes them, including the ones that "
            "look wrong: 'TexasAgriLife Research' and 'TexasAgriLife Extension' carry no space, and one boundary source "
            "is 'TMDL Catchment*' with a trailing asterisk TCEQ does not explain. Correcting them here would publish a "
            "spelling TCEQ did not.",
            "TCEQ publishes a named watershed coordinator on each record. That person's name is not carried here: it "
            "identifies an individual and answers nothing about the water.",
        ],
        **notes,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "plans": plans}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    os.makedirs(os.path.dirname(geo_path), exist_ok=True)
    with open(geo_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": gj}, fh, separators=(",", ":"))
    os.replace(geo_path + ".tmp", geo_path)
    gmeta = {"source": meta["source"], "source_url": LAYER, "vintage": f"TCEQ map service as read {today}",
             "retrieved": today, "features": len(gj), "simplify_tolerance_m": 20, "coordinate_decimals": 4,
             "note": ("The project area of each Clean Water Act §319 watershed protection plan, with TCEQ's VISION_ID, the "
                      "watershed name, the sponsor and the EPA acceptance date where one is published (blank means the plan "
                      "is in development or its acceptance is not published). A plan is voluntary and nonregulatory: inside "
                      "one means a plan exists over the land, not that the land is restricted or that its water is impaired. "
                      "Attributes and per-county overlaps are in data/water/watershed_plans.json.")}
    with open(meta_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(gmeta, fh, indent=1)
    os.replace(meta_path + ".tmp", meta_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['plans']} watershed protection plans ({m['epa_accepted']} EPA-accepted, {m['not_accepted']} not) "
          f"over {m['counties_with_a_plan']} of {m['counties_total']} counties → {OUT_PATH}")
    print(f"   area reconciliation: {m['reconciliation']['within_10_percent']}/{m['reconciliation']['compared']} "
          f"within 10% of TCEQ's own acreage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
