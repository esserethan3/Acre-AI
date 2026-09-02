#!/usr/bin/env python3
"""
build_tceq — TCEQ's point registries as one local layer: data/facilities/tceq_sites.geojson.

    python3 platform/bulk/build_tceq.py

What a Phase I environmental site assessment starts from, minus the Phase I:
the agency's own lists of where waste is handled, where tanks are buried,
where contamination is open, and where treated effluent is discharged.

    kind         source layer                                   count (2026-09)
    outfall      permitted wastewater outfalls                  4,625
    superfund    state and federal Superfund sites                168
    brownfield   Brownfields Site Assessment sites                213
    ihw          industrial and hazardous waste permitted sites   192
    msw          municipal solid waste facilities                 384
    landfill     permitted landfills                              193
    drycleaner   Dry Cleaner Remediation Program sites            389
    gw_contam    active groundwater contamination cases (2023)  2,870
    pst          petroleum storage tank facilities             19,405
    water_right  surface-water right diversion points          15,787

A second file, data/facilities/tceq_water_rights.geojson, holds the diversion
points; they answer a different question (is there a surface-water right
near here) and are kept apart from the environmental list.

Every point carries KIND, NAME, ID and whatever status the source has, plus
the source's own horizontal-accuracy note where it gives one: several of
these layers locate a facility at its mailing address or a map digitisation,
and a distance of 80 m to a point with a 300 m error is not 80 m.

WHAT THIS IS NOT. Presence on a registry is not contamination, absence is
not a clean site, and a wastewater outfall nearby is not a sewer connection.
environment_bulk stamps distances; the popup says which registry and that a
Phase I is the answer.
"""
from __future__ import annotations
import json, os, ssl, sys, urllib.parse, urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FACILITIES = os.path.join(ROOT, "data", "facilities")
_CA = "/root/.ccr/ca-bundle.crt"
BASE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/"

# kind -> (layer path, name field, id field, status field, extra fields)
LAYERS = {
    "outfall": ("Outfalls/Outfalls/MapServer/0", "PERMITTEE", "PERMIT_NUM", "STATUS", ("DTYPE", "COUNTY")),
    "superfund": ("REM/SuperfundPoints/MapServer/0", "SITE_NAME", "SF_ID", None, ("REM_PROG", "COUNTY")),
    "brownfield": ("Public/Brownfield/MapServer/0", "SITE_NAME", "BSA_ID", None, ("COUNTY",)),
    "ihw": ("IHW/IHW_PRD/MapServer/0", "SITE_NAME", "RN", "PHYSICAL_S", ("PHYSICAL_T", "COUNTY")),
    "msw": ("Regulated_Facilities_Viewer/Regulated_Facilities_Viewer/MapServer/2", "REG_ENT_NAME", "RN", "ADDN_STATUS", ("FAC_TYPE", "COUNTY")),
    "landfill": ("Public/Landfills/MapServer/0", "FACILITY_N", "PERMIT_NUM", None, ("LANDFILL_T", "COUNTY")),
    "drycleaner": ("Public/DryCleaner/MapServer/0", "SITE_NAME", "DCRP_ID", None, ("COUNTY",)),
    "gw_contam": ("GW/GW_Contam_Viewer_PRD/MapServer/23", "FILE_NAME", "FILE_NUMBER", "ACTIVITY_STATUS", ("CONTAMINANTS", "COUNTY")),
    "pst": ("PST/PSTViewer/MapServer/0", "REGULATED_ENTITY_NAME", "REGULATED_ENTITY_NO", "FAC_STATUS_CD", ("TANK_STATUS", "COUNTY")),
}
WATER_RIGHTS = ("WaterRights/WaterRightsViewer/MapServer/3", "WR_ID", "TCEQ_ID", None, ("TYPE",))


def _get(url: str, params: dict, timeout: int = 180) -> dict:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-tceq)"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def pull(kind: str, spec: tuple) -> list:
    path, name_f, id_f, status_f, extra = spec
    url = BASE + path + "/query"
    meta = _get(BASE + path, {"f": "json"})
    page = min(int(meta.get("maxRecordCount") or 1000), 2000)
    have = {f["name"] for f in meta.get("fields", [])}
    # Only fields the layer actually has: the PST layer carries no HORZ_ACC and
    # ArcGIS answers an unknown outField with "Failed to execute query".
    fields = ",".join(f for f in ("OBJECTID", name_f, id_f, status_f, "HORZ_ACC", *extra) if f and f in have)
    feats, offset, skipped = [], 0, 0
    while True:
        d = _get(url, {"where": "1=1", "outFields": fields, "outSR": "4326", "f": "json",
                       "orderByFields": "OBJECTID", "returnGeometry": "true",
                       "resultRecordCount": page, "resultOffset": offset})
        got = d.get("features")
        if got is None:
            raise SystemExit(f"{kind}: no features at offset {offset} — {str(d)[:120]}")
        for f in got:
            g = f.get("geometry") or {}
            a = f.get("attributes") or {}
            # ArcGIS serialises a missing coordinate as JSON NaN, which json
            # parses without complaint and which then sorts FIRST in every
            # nearest-point search — one NaN point made every parcel in Coke
            # read "no water right within 40 km".
            if g.get("x") is None or g.get("y") is None or g["x"] != g["x"] or g["y"] != g["y"]:
                skipped += 1
                continue
            acc = a.get("HORZ_ACC")
            try:
                acc = float(acc) if acc not in (None, "", "-9999", -9999.0) else None
            except (TypeError, ValueError):
                acc = None
            props = {"KIND": kind, "NAME": str(a.get(name_f) or "").strip() or None,
                     "ID": str(a.get(id_f) or "").strip() or None,
                     "STATUS": (str(a.get(status_f)).strip() if status_f and a.get(status_f) is not None else None),
                     "ACC_M": acc}
            for e in extra:
                v = a.get(e)
                if v not in (None, ""):
                    props[e] = v if not isinstance(v, str) else v.strip()
            feats.append({"type": "Feature", "properties": {k: v for k, v in props.items() if v is not None},
                          "geometry": {"type": "Point", "coordinates": [round(float(g["x"]), 6), round(float(g["y"]), 6)]}})
        if len(got) < page:
            break
        offset += page
    if skipped:
        print(f"    {kind}: {skipped:,} record(s) without a coordinate skipped")
    return feats


def _write(dest: str, feats: list, meta: dict) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    with open(dest[:-len(".geojson")] + ".meta.json", "w", encoding="utf-8") as fh:
        json.dump({**meta, "retrieved": date.today().isoformat(), "features": len(feats)}, fh, indent=1)
    print(f"  {os.path.basename(dest):<28} {len(feats):>7,} features  {os.path.getsize(dest)/1e6:.1f} MB")


def build() -> None:
    all_feats, counts = [], {}
    for kind, spec in LAYERS.items():
        feats = pull(kind, spec)
        counts[kind] = len(feats)
        all_feats += feats
        print(f"    {kind:<11} {len(feats):>7,}")
    _write(os.path.join(FACILITIES, "tceq_sites.geojson"), all_feats, {
        "source": "TCEQ ArcGIS REST services (gisweb.tceq.texas.gov): Outfalls, REM Superfund, Brownfield, "
                  "IHW, Regulated Facilities (MSW), Landfills, DryCleaner, GW contamination cases (2023), PST",
        "source_url": BASE,
        "layers": {k: BASE + v[0] for k, v in LAYERS.items()},
        "counts": counts,
        "note": ("Registry presence is not contamination and absence is not a clean site; several layers "
                 "locate a facility at its address or a map digitisation (ACC_M carries the source's "
                 "horizontal accuracy where given). A permitted wastewater outfall nearby is a plant, "
                 "not a sewer tap. environment_bulk stamps distances; a Phase I ESA is the answer."),
    })
    wr = pull("water_right", WATER_RIGHTS)
    _write(os.path.join(FACILITIES, "tceq_water_rights.geojson"), wr, {
        "source": "TCEQ Water Rights Viewer — water rights as single points (diversion points)",
        "source_url": BASE + WATER_RIGHTS[0],
        "note": ("Surface-water right diversion points with the right's id. A point nearby says a "
                 "permitted surface diversion exists there; it says nothing about the right's "
                 "priority, amount, or whether any of it is for sale."),
    })


if __name__ == "__main__":
    build()
