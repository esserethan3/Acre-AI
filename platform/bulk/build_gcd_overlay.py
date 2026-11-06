#!/usr/bin/env python3
"""
build_gcd_overlay — the groundwater conservation districts' boundaries from TCEQ's own layer, in place of TWDB's
November 2019 shapefile:

    python3 platform/bulk/build_gcd_overlay.py

    data/overlays/gcd.geojson      every district on TCEQ's layer (101 when read on 2026-11-06), at full precision:
                                   the polygons TCEQ's server returns in WGS 84, rounded to 5 decimals (about 1 m), the
                                   same on both sides of a shared edge, never simplified
    data/overlays/gcd.meta.json    source, layer, read time, the newest boundary-change date on the layer, the count

WHY TCEQ'S. TCEQ keeps the districts' boundaries; TWDB's GIS page republishes them, and its file still says "Dataset
current as of November 2019". TCEQ's own layer has the changes since (platform/docs/oilfield-water.md, "The district
boundaries from TCEQ"): Starr County GCD dissolved and the Starr County Drainage and Groundwater Conservation District
in its place (HB 5320, 2025), boundary changes recorded to December 2025, two districts the 2019 file had without a
district number, and the names TCEQ now gives five districts. Districts change by election and by statute, so the
layer is read again on the schedule freshness.yaml sets rather than kept as a vintage.

THE SCHEMA IS KEPT. Every reader keys on the 2019 file's property names (SHORTNAM, DISTNAME, DIST_NUM and the rest).
TCEQ's service gives four fields the names the shapefile's ten-character DBF columns cut short, and they are written
the old way: TCEQ_REGISTRY as TCEQ_REGIS, ORIGIN_DESCRIPTION as ORIGIN_DES, ALPHAAUG2016 as ALPHAAUG20 and GCD_HOME as
GCD_HOME_1. Its two dates (EST_DATE, BNDCHGDT), epoch milliseconds on the service, are written YYYY-MM-DD as the 2019
file had them. TCEQ's WDDLINK (the district's page in TCEQ's Water Districts Database) is kept. OBJECTID, TRANS and
the projected SHAPE.AREA and SHAPE.LEN are not; TWDB's TWDB_Label, SHAPE_AREA and SHAPE_LEN, which no reader used, are
gone with its file.

FORMER NAMES, AND A SUCCESSOR. Each district is matched to its record in the file this one replaces, by DIST_NUM, else
by SHORTNAM. Where TCEQ now writes its SHORTNAM or DISTNAME differently, the earlier names go in FORMER_NAMES:
gcdnames.py pairs them with the current ones, so a store keyed on an earlier name (district_rules.yaml, the fee stores)
still finds the district, and parcel.gcd carries TCEQ's current name. Where the enabling act differs, the district is
not the same one: the earlier district's names, act and establishment date go in SUCCEEDS instead, and are never
paired, so a dissolved district's rules are not read as its successor's. Both are carried forward by every rebuild.

A short name and a long name on every row; a polygon on every row; the count the layer states, and at least 100; or
nothing is written. Queries follow the network rule (arcgis_pull.query): a 403 or 407 is refused at once.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from arcgis_pull import query                                      # noqa: E402
from tx_geom import bbox, simplify_geometry                        # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "data", "overlays", "gcd.geojson")
META = os.path.join(ROOT, "data", "overlays", "gcd.meta.json")
LAYER = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/GCDs/MapServer/0"
RENAME = {"TCEQ_REGISTRY": "TCEQ_REGIS", "ORIGIN_DESCRIPTION": "ORIGIN_DES", "ALPHAAUG2016": "ALPHAAUG20",
          "GCD_HOME": "GCD_HOME_1"}
DATES = ("EST_DATE", "BNDCHGDT")
DROP = ("OBJECTID", "TRANS", "SHAPE.AREA", "SHAPE.LEN", "Shape.STArea()", "Shape.STLength()")
PAGE = 25


def _day(ms) -> str | None:
    if ms in (None, ""):
        return None
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def props(attrs: dict) -> dict:
    """TCEQ's attributes in the 2019 file's names: strings stripped, the two dates as YYYY-MM-DD."""
    out = {}
    for k, v in attrs.items():
        if k in DROP:
            continue
        k2 = RENAME.get(k, k)
        if k in DATES:
            v = _day(v)
        elif isinstance(v, str):
            v = v.strip()
        out[k2] = v
    return out


def _earlier(new: dict, old_feats: list[dict]) -> dict | None:
    """The earlier file's record of this district: by DIST_NUM, else by SHORTNAM; None unless exactly one matches."""
    num, short = str(new.get("DIST_NUM") or "").strip(), str(new.get("SHORTNAM") or "").strip()
    match = [p for p in old_feats if num and str(p.get("DIST_NUM") or "").strip() == num]
    if len(match) != 1:
        match = [p for p in old_feats if str(p.get("SHORTNAM") or "").strip() == short]
    return match[0] if len(match) == 1 else None


def lineage(new: dict, old_feats: list[dict]) -> tuple[list[str], dict | None]:
    """(FORMER_NAMES, SUCCEEDS) for one district against the file it replaces.

    A different enabling act under the same district number is a different district: the statute that made the one
    on the earlier file was replaced, as HB 5320 (2025) dissolved Starr County GCD and gave its assets to the renamed
    drainage district. Its names go in SUCCEEDS, with the act and the date it was established, and never in
    FORMER_NAMES, so nothing keyed on the dissolved district's name is read as the successor's. Any other difference
    in SHORTNAM or DISTNAME is the same district written another way, and its earlier names go in FORMER_NAMES. Both
    are carried forward from the earlier file."""
    o = _earlier(new, old_feats)
    if o is None:
        return [], None
    cur = {str(new.get("SHORTNAM") or "").strip(), str(new.get("DISTNAME") or "").strip()}
    succeeds = o.get("SUCCEEDS")
    act_o, act_n = str(o.get("ENABLACT") or "").strip(), str(new.get("ENABLACT") or "").strip()
    if act_o and act_n and act_o != act_n:
        succeeds = {"names": [n for n in (str(o.get("SHORTNAM") or "").strip(), str(o.get("DISTNAME") or "").strip())
                              if n and n not in cur],
                    "enabling_act": act_o, "established": o.get("EST_DATE")}
        return [], succeeds
    names = [n for n in (o.get("FORMER_NAMES") or []) if n not in cur]
    for k in ("SHORTNAM", "DISTNAME"):
        v = str(o.get(k) or "").strip()
        if v and v not in cur and v not in names:
            names.append(v)
    return names, succeeds


def features(rows: list[dict], old_feats: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        p = props(r.get("properties") or {})
        name = p.get("SHORTNAM") or "?"
        if not all(str(p.get(k) or "").strip() for k in ("SHORTNAM", "DISTNAME")):
            raise RuntimeError(f"a district on TCEQ's layer has no short or long name ({p.get('DIST_NUM')!r}); "
                               "nothing is written")
        g = r.get("geometry") or {}
        if g.get("type") not in ("Polygon", "MultiPolygon"):
            raise RuntimeError(f"{name}: TCEQ's layer gives a {g.get('type')!r}, not a polygon; nothing is written")
        g = simplify_geometry(g, 0, nd=5)
        if g is None:
            raise RuntimeError(f"{name}: no ring survives rounding to 5 decimals; nothing is written")
        fn, succ = lineage(p, old_feats)
        if fn:
            p["FORMER_NAMES"] = fn
        if succ:
            p["SUCCEEDS"] = succ
        f = {"type": "Feature", "properties": p, "geometry": g}
        bb = bbox(g)
        if bb:
            f["bbox"] = [round(v, 5) for v in bb]
        out.append(f)
    out.sort(key=lambda f: (str(f["properties"].get("SHORTNAM")), str(f["properties"].get("DIST_NUM"))))
    return out


def fetch() -> tuple[list[dict], int]:
    n = int(query(LAYER, {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    rows: list[dict] = []
    while len(rows) < n:
        d = query(LAYER, {"where": "1=1", "outFields": "*", "orderByFields": "OBJECTID", "returnGeometry": "true",
                          "outSR": "4326", "resultOffset": len(rows), "resultRecordCount": PAGE, "f": "geojson"})
        page = d.get("features") or []
        if not page:
            raise RuntimeError(f"TCEQ's layer stopped at {len(rows)} of {n} districts; nothing is written")
        rows.extend(page)            # a page the server cut short (exceededTransferLimit) is continued from its end
    return rows, n


def build(out_path: str = OUT, meta_path: str = META, previous: str = OUT) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows, n = fetch()
    if len(rows) != n or n < 100:
        raise RuntimeError(f"{len(rows)} districts read against the {n} TCEQ's layer counts (101 on 2026-11-06); "
                           "nothing is written")
    old = []
    if previous and os.path.exists(previous):
        with open(previous, encoding="utf-8") as fh:
            old = [f.get("properties") or {} for f in json.load(fh).get("features") or []]
    feats = features(rows, old)
    changed = sorted(d for d in (f["properties"].get("BNDCHGDT") for f in feats) if d)
    meta = {
        "source": "Texas Commission on Environmental Quality — Groundwater Conservation Districts (TCEQ's GIS map "
                  "service, Public/GCDs)",
        "source_url": LAYER,
        "read_at": read_at,
        "vintage": f"TCEQ's layer as read {read_at[:10]}; newest boundary change recorded on it {changed[-1] if changed else 'none'}",
        "note": ("TCEQ's own layer of the districts' boundaries, read live. Districts change by election and by "
                 "statute; the layer is read again on the schedule freshness.yaml sets. Replaces TWDB's GCD_Shapefiles "
                 "(TWDB_GCD_NOV2019), whose page still says the dataset is current as of November 2019. Property "
                 "names are the 2019 file's; FORMER_NAMES keeps a district's earlier names where TCEQ writes them "
                 "differently, and SUCCEEDS the district an enabling act replaced. Coordinates as TCEQ's server "
                 "returns them in WGS 84, rounded to 5 decimals, never simplified."),
        "retrieved": read_at[:10],
        "features": len(feats),
        "simplify_tolerance_m": 0,
        "renamed": {f["properties"]["SHORTNAM"]: f["properties"]["FORMER_NAMES"] for f in feats
                    if f["properties"].get("FORMER_NAMES")},
        "succeeded": {f["properties"]["SHORTNAM"]: f["properties"]["SUCCEEDS"] for f in feats
                      if f["properties"].get("SUCCEEDS")},
    }
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    os.replace(tmp, out_path)
    with open(meta_path + ".part", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    os.replace(meta_path + ".part", meta_path)
    return meta


if __name__ == "__main__":
    print("TCEQ groundwater conservation districts →", os.path.relpath(OUT, ROOT))
    m = build()
    print(f"  {m['features']} districts; {m['vintage']}; renamed: {m['renamed']}; succeeded: {m['succeeded']}")
