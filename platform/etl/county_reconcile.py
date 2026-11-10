#!/usr/bin/env python3
"""
county_reconcile — account, parcel by parcel, for every record that is in one
parcel source and not the other, by matching its polygon against the other
source's polygons.

    python3 platform/etl/county_reconcile.py Burnet --stratmap <zip> [--cad cad_local/Burnet.json]

county_inventory counts unique parcel KEYS: StratMap's PROP_ID and Regrid's
parcelnumb, joined as text. 51,210 keys is not 51,210 parcels. A key on one side
only can be:

  invalid             no polygon, or a polygon of no area
  same_parcel_other_id  its polygon is the other source's parcel (each covers
                      >= 90% of the other) under a different identifier — a
                      duplicate identity, not a second parcel
  split_or_merged     the same ground, divided differently: one parcel here is
                      several there (or part of one larger one) — a source-
                      vintage difference (StratMap's roll is 2026-03-01, the
                      Regrid export 2026-07-10) or a sub-account
  boundary_revision   overlaps the other source's parcels by 10-90% — a redrawn
                      line, also vintage
  no_counterpart      < 10% of it is covered by any parcel in the other source:
                      ground one source maps and the other does not

The portal index is built from the Regrid county file, so every StratMap-only
key is absent from it; this says which of those are real ground the index does
not hold, and how big each is. Writes data/inventory/<county>_reconciliation.csv
(one row per one-sided key; public StratMap values and derived overlaps only)
and a summary into <county>_inventory.json under "reconciliation".
"""
from __future__ import annotations
import argparse, csv, json, os, sys, tempfile, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "platform", "bulk"), os.path.dirname(os.path.abspath(__file__))):
    sys.path.insert(0, _p)
import county_inventory as ci                                        # noqa: E402

SQM_PER_ACRE = 4046.8564224


def classify(area: float, inter_best: float, inter_total: float, best_area: float) -> str:
    """The category for one one-sided polygon (pure; tested)."""
    if not area or area <= 0:
        return "invalid"
    cov = inter_total / area
    share_best = inter_best / area
    best_cover = inter_best / best_area if best_area else 0.0
    if share_best >= 0.9 and best_cover >= 0.9:
        return "same_parcel_other_id"
    if cov >= 0.9:
        return "split_or_merged"
    if share_best >= 0.9:
        return "split_or_merged"
    if cov < 0.1:
        return "no_counterpart"
    return "boundary_revision"


def stratmap_shapes(zip_path: str, to_alb) -> dict:
    """{inventory key: (geometry in EPSG:5070, legal acres, gis acres, n rows)} keyed the way
    county_inventory keys StratMap."""
    import fiona
    from shapely.geometry import shape
    from shapely.ops import transform, unary_union
    groups, n = {}, 0
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(zip_path) as z:
            shp = [m for m in z.namelist() if m.endswith(".shp")][0]
            for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                if shp[:-4] + ext in z.namelist():
                    z.extract(shp[:-4] + ext, tmp)
        with fiona.open(os.path.join(tmp, shp)) as src:
            for f in src:
                n += 1
                p = f["properties"]
                pid = str(p.get("PROP_ID") or "").strip()
                geo = str(p.get("GEO_ID") or "").strip()
                if pid.lower() in ci.PLACEHOLDER_IDS:
                    pid = ""
                key = pid or (f"geo:{geo}" if geo else f"row:{n}")
                g = groups.setdefault(key, {"geoms": [], "legal": None, "gis": 0.0, "rows": 0, "placeholder": not pid})
                g["rows"] += 1
                la = ci.to_acres(p.get("LEGAL_AREA"), p.get("LGL_AREA_U"))
                if la is not None:
                    g["legal"] = max(g["legal"] or 0.0, la)
                if f["geometry"]:
                    try:
                        geom = transform(to_alb, shape(f["geometry"]))
                        if not geom.is_valid:
                            geom = geom.buffer(0)
                        g["geoms"].append(geom)
                    except Exception:
                        pass
    out = {}
    for k, g in groups.items():
        geom = unary_union(g["geoms"]) if g["geoms"] else None
        out[k] = {"geom": geom, "legal": g["legal"], "rows": g["rows"], "placeholder": g["placeholder"]}
    return out


def regrid_shapes(cad_path: str, to_alb) -> dict:
    import cadio
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    out = {}
    for apn, rec in cadio.iter_records(cad_path):
        if not isinstance(rec, dict):
            continue
        key = str(apn)
        if len(key) == 36 and key.count("-") == 4:                 # county_inventory keys a numberless row by its uuid
            key = f"uuid:{key}"
        polys = []
        for rings in [rec.get("rings")] + list(rec.get("parcel.part_rings") or []):
            if not rings:
                continue
            try:
                p = Polygon([to_alb(x, y) for x, y in rings[0]], [[to_alb(x, y) for x, y in h] for h in rings[1:] if len(h) >= 4])
                polys.append(p if p.is_valid else p.buffer(0))
            except Exception:
                pass
        out[key] = {"geom": unary_union(polys) if polys else None, "apn": str(apn)}
    return out


def match(one_sided: dict, other: dict) -> dict:
    """For each one-sided key: the other source's best-overlapping key and the shares."""
    from shapely.strtree import STRtree
    keys = [k for k, v in other.items() if v["geom"] is not None and not v["geom"].is_empty]
    tree = STRtree([other[k]["geom"] for k in keys])
    res = {}
    for k, v in one_sided.items():
        g = v["geom"]
        if g is None or g.is_empty or g.area <= 0:
            res[k] = {"area": 0.0, "best": None, "inter_best": 0.0, "inter_total": 0.0, "best_area": 0.0}
            continue
        best, ib, tot = None, 0.0, 0.0
        for i in tree.query(g):
            o = other[keys[int(i)]]["geom"]
            try:
                a = g.intersection(o).area
            except Exception:
                a = g.buffer(0).intersection(o.buffer(0)).area
            tot += a
            if a > ib:
                best, ib = keys[int(i)], a
        res[k] = {"area": g.area, "best": best, "inter_best": ib, "inter_total": min(tot, g.area),
                  "best_area": other[best]["geom"].area if best else 0.0}
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("county"); ap.add_argument("--stratmap", required=True)
    ap.add_argument("--cad"); ap.add_argument("--out-dir", default=os.path.join(ROOT, "data", "inventory"))
    a = ap.parse_args(argv)
    import pyproj
    tr = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
    to_alb_pt = lambda x, y: tr.transform(x, y)                     # noqa: E731
    to_alb_geom = lambda x, y, z=None: tr.transform(x, y)            # noqa: E731
    sm = stratmap_shapes(a.stratmap, to_alb_geom)
    rg = regrid_shapes(a.cad or os.path.join(ROOT, "cad_local", f"{a.county}.json"), to_alb_pt)
    sm_only = {k: v for k, v in sm.items() if k not in rg}
    rg_only = {k: v for k, v in rg.items() if k not in sm}
    m_sm = match(sm_only, rg)
    m_rg = match(rg_only, sm)
    rows = []
    for side, only, mm, other_only in (("stratmap_only", sm_only, m_sm, rg_only), ("regrid_only", rg_only, m_rg, sm_only)):
        for k, v in sorted(only.items()):
            x = mm[k]
            cat = classify(x["area"], x["inter_best"], x["inter_total"], x["best_area"])
            if cat == "same_parcel_other_id":
                cat = "same_parcel_other_id (pair)" if x["best"] in other_only else "same_parcel_other_id (duplicate of a joined parcel)"
            rows.append({"key": k, "side": side, "category": cat,
                         "placeholder_id": v.get("placeholder", False),
                         "polygon_acres": round(x["area"] / SQM_PER_ACRE, 3),
                         "legal_acres": (round(v["legal"], 3) if side == "stratmap_only" and v.get("legal") else ""),
                         "covered_by_other_pct": round(100 * x["inter_total"] / x["area"], 1) if x["area"] else "",
                         "best_match_key": x["best"] or "",
                         "best_match_share_pct": round(100 * x["inter_best"] / x["area"], 1) if x["area"] else "",
                         "best_match_acres": round(x["best_area"] / SQM_PER_ACRE, 3) if x["best"] else "",
                         "in_portal_index": side == "regrid_only" or (side == "stratmap_only" and False)})
    os.makedirs(a.out_dir, exist_ok=True)
    path = os.path.join(a.out_dir, f"{a.county.lower()}_reconciliation.csv")
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    summ = {}
    for r in rows:
        summ.setdefault(r["side"], {}).setdefault(r["category"], 0)
        summ[r["side"]][r["category"]] += 1
    big = [r for r in rows if r["side"] == "stratmap_only" and max(float(r["polygon_acres"] or 0), float(r["legal_acres"] or 0)) >= 500]
    nocp = [r for r in rows if r["side"] == "stratmap_only" and r["category"] == "no_counterpart"]
    pair = sum(1 for r in rows if r["side"] == "stratmap_only" and r["category"].endswith("(pair)"))
    out = {"stratmap_keys": len(sm), "regrid_keys": len(rg), "stratmap_only": len(sm_only), "regrid_only": len(rg_only),
           "by_category": summ, "id_pairs": pair,
           "stratmap_only_no_counterpart_acres": round(sum(float(r["polygon_acres"] or 0) for r in nocp), 1),
           "stratmap_only_no_counterpart_max_acres": max([float(r["polygon_acres"] or 0) for r in nocp] or [0]),
           "stratmap_only_500_acres_or_more": [r["key"] for r in big],
           "file": os.path.relpath(path, ROOT)}
    inv_path = os.path.join(a.out_dir, f"{a.county.lower()}_inventory.json")
    if os.path.exists(inv_path):
        inv = json.load(open(inv_path)); inv["reconciliation"] = out
        json.dump(inv, open(inv_path, "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
