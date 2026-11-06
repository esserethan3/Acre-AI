#!/usr/bin/env python3
"""
build_sole_source_aquifers — the sole source aquifers EPA has designated in Texas, read from EPA's national Sole Source
Aquifer layer as EPA's NEPAssist map service serves it:

    python3 platform/bulk/build_sole_source_aquifers.py

    data/overlays/sole_source_aquifers.geojson   every mapped area of a Texas designation: the aquifer, the zone and the
                                                  Federal Register notice

WHAT IT IS. Section 1424(e) of the Safe Drinking Water Act lets EPA determine that an area's aquifer is "the sole or
principal drinking water source for the area"; after the notice "no commitment for federal financial assistance
(through a grant, contract, loan guarantee, or otherwise) may be entered into for any project which the Administrator
determines may contaminate such aquifer through a recharge zone so as to create a significant hazard to public health".
EPA "reviews proposed projects that will both: Be located within the review area; Receive federal funding"; "If
negotiations are not successful, federal funding can be denied"; and a project funded "Entirely by state, local or
private entities" is excluded from review (EPA's program overview and project review pages, read 2026-11-06).

Texas has two designations, both of the Edwards. Edwards Aquifer I (San Antonio Area), 40 FR 58344 (1975), is mapped as
its recharge zone and its streamflow source area, and 40 CFR part 149 subpart B sets its review: "all projects located
in the recharge or streamflow source zone of the aquifer for which a draft or final EIS is submitted which may have an
impact on ground water quality and which involve Federal financial assistance" (§ 149.105(a)), where a loan "to a
developer by a lending institution which in turn receives Federal assistance not specifically related to the project in
question is not Federal financial assistance" (§ 149.101(g)). Edwards Aquifer II (Austin Area), 53 FR 20897 (1988), is
mapped as its streamflow source, recharge and artesian zones.

WHAT IT IS NOT. Not TCEQ's Edwards Aquifer rules (30 TAC ch. 213, data/overlays/edwards_zones.geojson): the two maps
differ, and on 2026-11-06 four fifths of the San Antonio streamflow source area lay outside every TCEQ Edwards zone.
EPA's 2009 metadata for the national layer gives its horizontal positional accuracy as unknown.

The layer is queried within Texas's bounding box. A polygon there is an Edwards designation's, kept, or one of the three
neighbours' (Arbuckle-Simpson in Oklahoma, Chicot in Louisiana, whose edge on the Sabine overlaps Texas counties by a
digitizing sliver, Española in New Mexico), left out. Any other name stops the build, as do a zone name not read here, a
missing Federal Register citation, or fewer than five Texas polygons. Only the identifier, the name and the citation
are read: the layer's coordinator, phone and e-mail fields are not. Geometry is kept to 0.5 m and six decimals. Queries
follow the network rule (arcgis_pull.query). Public domain (U.S. Government work); EPA's metadata states no access or
use constraints.
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, _feature, OVERLAYS     # noqa: E402
from build_geology import more                               # noqa: E402
from arcgis_pull import query                                # noqa: E402

LAYER_URL = "https://geopub.epa.gov/ArcGIS/rest/services/NEPAssist/Water/MapServer/6"
TEXAS_BBOX = "-106.65,25.83,-93.50,36.51"
FIELDS = "OBJECTID,SSA_ID,SSA_NAME,FR_ID"
KEEP = re.compile(r"^Edwards Aquifer I{1,2} \((?:San Antonio|Austin) Area\) SSA\b")
NEIGHBOURS = ("Arbuckle-Simpson Aquifer SSA", "Chicot Aquifer System SSA", "Espanola Basin Aquifer System SSA")
ZONES = ("Streamflow Source Area", "Streamflow Source Zone", "Recharge Zone", "Artesian Zone")
PAGE = 2000                                  # the layer's maxRecordCount, as build_geology.more pages it
PAGES = ("https://www.epa.gov/dwssa/overview-drinking-water-sole-source-aquifer-program",
         "https://www.epa.gov/dwssa/sole-source-aquifer-project-review",
         "https://www.ecfr.gov/current/title-40/chapter-I/subchapter-D/part-149/subpart-B",
         "https://edg.epa.gov/EPADataCommons/public/OW/Archive/ssa_national_Metadata%20Description.htm")


def split_name(name: str) -> tuple[str, str | None]:
    """'Edwards Aquifer II (Austin Area) SSA -Recharge Zone' -> ('Edwards Aquifer II (Austin Area)', 'Recharge Zone');
    a name with no zone part keeps None."""
    m = re.match(r"^(.*?)\s+SSA(?:\s*-\s*(.+))?$", name.strip())
    if not m:
        raise RuntimeError(f"a sole source aquifer name {name!r} is not 'NAME SSA - ZONE'; nothing is written")
    return m.group(1).strip(), (m.group(2) or "").strip() or None


def features(raw: list[dict]) -> tuple[list[dict], list[str]]:
    """The overlay's features from the layer's polygons in Texas's box, and the neighbours' names left out."""
    feats, left = [], set()
    for f in raw:
        p = f.get("properties") or {}
        name = str(p.get("SSA_NAME") or "").strip()
        if not name:
            raise RuntimeError("a sole source aquifer polygon in Texas's box has no name; nothing is written")
        if name.startswith(NEIGHBOURS):
            left.add(name)
            continue
        if not KEEP.match(name):
            raise RuntimeError(f"{name!r} lies in Texas's box and is neither an Edwards designation nor a known "
                               "neighbour's: a new designation is read before it is kept or left out; nothing is written")
        aquifer, zone = split_name(name)
        if zone not in ZONES:
            raise RuntimeError(f"{name!r}: zone {zone!r} is not one this build reads; nothing is written")
        fr = str(p.get("FR_ID") or "").strip()
        if not re.fullmatch(r"\d+ FR \d+ \(\d{4}\)", fr):
            raise RuntimeError(f"{name!r}: Federal Register citation {fr!r} is missing or unread; nothing is written")
        ff = _feature(f.get("geometry"), {"SSA_ID": str(p.get("SSA_ID") or "").strip() or None, "AQUIFER": aquifer,
                                          "ZONE": zone, "FR": fr}, 0.5, nd=6)
        if ff:
            feats.append(ff)
    return feats, sorted(left)


def build() -> dict:
    raw: list[dict] = []
    offset = 0
    while True:
        d = query(LAYER_URL, {"where": "1=1", "geometry": TEXAS_BBOX, "geometryType": "esriGeometryEnvelope",
                              "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "outFields": FIELDS,
                              "orderByFields": "OBJECTID", "resultRecordCount": PAGE, "resultOffset": offset,
                              "returnGeometry": "true", "outSR": "4326", "f": "geojson"})
        got = d.get("features")
        if got is None:
            raise RuntimeError(f"EPA's layer answered without features: {str(d)[:160]}; nothing is written")
        raw.extend(got)
        if not more(d, got):
            break
        offset += len(got)
    feats, left = features(raw)
    if len(feats) < 5:
        raise RuntimeError(f"EPA's layer holds {len(feats)} Texas sole source aquifer polygons, fewer than on 2026-11-06 "
                           "(5); nothing is written")
    meta = {
        "source": "USEPA national Sole Source Aquifer layer as EPA's NEPAssist map service serves it — the designations "
                  "in Texas (Edwards Aquifer I and II); public domain (U.S. Government work)",
        "layer": LAYER_URL,
        "bbox": TEXAS_BBOX,
        "pages": list(PAGES),
        "simplified_m": 0.5,
        "fields": {"SSA_ID": "EPA's identifier for the polygon (EPA: there are no official IDs for the SSAs)",
                   "AQUIFER": "the designation", "ZONE": "the designation's mapped zone",
                   "FR": "the Federal Register notice of the designation"},
        "polygons": {f"{f['properties']['AQUIFER']} — {f['properties']['ZONE']}": f["properties"]["FR"] for f in feats},
        "left_out": left,
        "positional_accuracy": "EPA's 2009 metadata for the national layer: positional accuracy varies for individual "
                               "features, and actual horizontal positional accuracy is unknown",
        "use_constraints": "none stated (EPA's metadata: Access_Constraints: None. Use_Constraints: None.)",
        "note": "an area where EPA reviews projects that receive federal financial assistance; not TCEQ's Edwards rules, "
                "not a permit and not a finding about the water under a parcel",
    }
    _write(os.path.join(OVERLAYS, "sole_source_aquifers.geojson"), feats, meta)
    return meta


if __name__ == "__main__":
    print("USEPA sole source aquifers → Texas overlay")
    m = build()
    for k, v in m["polygons"].items():
        print(f"  {k}: {v}")
    print(f"  left out: {', '.join(m['left_out']) or 'none'}")
