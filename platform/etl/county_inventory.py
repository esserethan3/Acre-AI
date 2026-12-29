#!/usr/bin/env python3
"""
county_inventory — every parcel record a county has on disk, reconciled into one
inventory, with each acreage measure kept beside the others.

    python3 platform/etl/county_inventory.py Burnet \\
        --stratmap <stratmap26-landparcels_48053_lp.zip> \\
        --regrid cad_local/regrid/burnet [--formats] [--min-acres 500]

Two independent sources are read, never merged silently:

  StratMap (TxGIO "Land Parcels")  the appraisal district's roll as published by
      the state: PROP_ID, GEO_ID, LEGAL_AREA (the district's recorded acres) and
      the outline, whose acres are measured (until 2026-12-28 GIS_AREA was taken
      for them). Public, so its values may be committed.
  Regrid export (licensed)  parcelnumb, geo_id, ll_gisacre (Regrid's polygon
      area), gisacre, deeded_acres and the legal description. Licensed: its raw
      values stay in cad_local and are never written into the committed output.

Keys: PROP_ID is the join (Regrid's parcelnumb is the same district property
id); GEO_ID is checked as a second key and disagreements are listed. A
StratMap PROP_ID that spans several rows (a parcel published as several
polygons) is one parcel: legal acres are the district's single figure, GIS
acres are summed over its distinct polygons.

ACREAGE ELIGIBILITY. The primary measure is the district's LEGAL_AREA (what
the roll says the tract is); where it is absent, the GIS area. Every other
measure is kept, and a parcel whose measures disagree about the threshold is
listed as DISCREPANT and carried into the candidate set rather than decided by
whichever number happened to be first. A parcel with no measure at all is
UNRESOLVED and counted separately.

ONE ACQUISITION ACREAGE (--stamp-cad). The same rule is stamped on the county
file so the search, the property page and the memo read the acreage the
inventory decided eligibility on, with the others beside it:

    parcel.legal_acres                  the district's LEGAL_AREA from StratMap
                                        (through the polygon pairing in
                                        <county>_reconciliation.csv where the
                                        two sources key the parcel differently)
    parcel.acquisition_acres            the acreage a buyer is quoted: legal
                                        acres where recorded, else the mapped
                                        polygon (parcel.gross_acres)
    parcel.acquisition_acres_basis      which of the two it is
    parcel.acres_discrepancy_pct        |polygon - legal| / the larger, per
                                        cent; 10 or more is shown as material

The mapped polygon stays parcel.gross_acres and stays the engine's basis for
NET DEVELOPABLE acres (ground that can be measured), so no score moves.

Writes (committed, public values only):
    data/inventory/<county>_inventory.json   counts, per-source totals, key and
                                             acreage discrepancies, the files
                                             read and their dates
    data/inventory/<county>_candidates.csv   every parcel at or over the
                                             threshold by ANY measure, with the
                                             StratMap measures and the reason
"""
from __future__ import annotations
import argparse, csv, hashlib, json, os, re, sys, time, zipfile, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)
OUT = os.path.join(ROOT, "data", "inventory")
# ".542 AC" is half an acre: a figure may start at its decimal point, and the
# first version read it as 542.
ACRE_RE = re.compile(r"(?<![\d.])(\d*\.\d+|\d+)\s*(?:AC|ACS|ACRES?)\b")
PLACEHOLDER_IDS = {"", "0", "00", "000", "none", "null", "n/a", "na", "unknown"}


def num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def to_acres(v, unit):
    from landingest import unit_acres
    a = num(v)
    if a is None or a <= 0:
        return None
    return unit_acres(a, unit)


PARENT_RE = re.compile(r"(?:PT|PART|PORTION)\s+OF\s+[\d.]+\s*(?:AC|ACS|ACRES?)\b|\(\s*PT[^)]*\)|[\d.]+\s*AC\s+TRACT")


def legal_desc_acres(text):
    """The acreage a legal description states for THIS parcel, or None: the
    last figure, after removing the parent tract it is cut from ("PT OF 1274.2
    AC", "(PT OF 891.065 AC TRACT)") — taking the largest read 345 Burnet lots
    as 500+ acre tracts because their survey's total was in the text."""
    t = PARENT_RE.sub(" ", str(text or "").upper())
    vals = [float(m.group(1)) for m in ACRE_RE.finditer(t)]
    return vals[-1] if vals else None


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def stratmap_rows(z: zipfile.ZipFile):
    """Each row of a StratMap archive as (the inventory's key, the row's columns, its outline or None)."""
    from stratmap_convert import archive_rows
    for n, (r, oid, said) in enumerate(archive_rows(z, {"PROP_ID", "GEO_ID", "LEGAL_AREA", "LGL_AREA_U", "TAX_YEAR",
                                                        "DATE_ACQ", "LEGAL_DESC"}), 1):
        pid, geo = (str(said.get(column) or "").strip() for column in ("PROP_ID", "GEO_ID"))
        # A placeholder property id ("0") is not an identity: grouped on it,
        # every unnumbered row in the county became one 500+ acre "parcel".
        if pid.lower() in PLACEHOLDER_IDS:
            pid = ""
        try:
            outline = r.shape(oid)
        except Exception:                                       # a polygon written with no points at all
            outline = None
        yield pid or (f"geo:{geo}" if geo else f"row:{n}"), {**said, "PROP_ID": pid, "GEO_ID": geo}, outline


def read_stratmap(zip_path):
    from landingest import outline_acres, shape_rings
    from stratmap_convert import geom_id
    rows = {}
    n = 0
    with zipfile.ZipFile(zip_path) as z:
        for key, p, outline in stratmap_rows(z):
            n += 1
            r = rows.setdefault(key, {"prop_id": p["PROP_ID"], "geo_ids": set(), "legal": None, "legal_values": set(),
                                      "gis": 0.0, "gis_parts": 0, "tax_year": p.get("TAX_YEAR"), "_pieces": set(),
                                      "date_acq": str(p.get("DATE_ACQ") or ""), "legal_desc": p.get("LEGAL_DESC")})
            if p["GEO_ID"]:
                r["geo_ids"].add(p["GEO_ID"])
            la = to_acres(p.get("LEGAL_AREA"), p.get("LGL_AREA_U"))
            if la is not None:
                r["legal_values"].add(round(la, 4))
                r["legal"] = max(r["legal"] or 0.0, la)
            # A key's rows can repeat the SAME polygon; sum each distinct
            # piece once, or a parcel published four times reads four times
            # its size.
            piece = geom_id(outline)
            ga = outline_acres(shape_rings(outline)) if piece else None
            if ga is not None and piece not in r["_pieces"]:
                r["_pieces"].add(piece)
                r["gis"] += ga
                r["gis_parts"] += 1
    for r in rows.values():
        r.pop("_pieces", None)
        if not r["gis_parts"]:
            r["gis"] = None
    return rows, n


def read_regrid(regrid_dir):
    """The licensed export's acreage-bearing fields, from its CSV (one row per
    Regrid parcel; the same 50,601 as the GeoJSON)."""
    path = os.path.join(regrid_dir, "tx_burnet.csv")
    out, n = {}, 0
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            n += 1
            pid = (row.get("parcelnumb") or "").strip()
            key = pid if pid and pid.lower() not in ("0", "none", "null") else f"uuid:{row.get('ll_uuid')}"
            r = out.setdefault(key, {"rows": 0, "geo_ids": set(), "ll_gisacre": None, "gisacre": None,
                                     "deeded": None, "desc_acres": None, "taxyear": row.get("taxyear"),
                                     "ll_updated_at": row.get("ll_updated_at")})
            r["rows"] += 1
            for g in (row.get("geo_id"), row.get("alt_parcelnumb1")):
                if g:
                    r["geo_ids"].add(g.strip())
            for k, col in (("ll_gisacre", "ll_gisacre"), ("gisacre", "gisacre"), ("deeded", "deeded_acres")):
                v = num(row.get(col))
                if v and v > 0:
                    r[k] = (r[k] or 0.0) + v if r["rows"] > 1 and k == "ll_gisacre" else max(r[k] or 0.0, v)
            d = legal_desc_acres(row.get("legaldesc"))
            if d:
                r["desc_acres"] = max(r["desc_acres"] or 0.0, d)
    return out, n


def format_counts(regrid_dir):
    """How many parcels each delivered format of the same export holds."""
    import fiona
    counts = {}
    for name in sorted(os.listdir(regrid_dir)):
        p = os.path.join(regrid_dir, name)
        try:
            if name.endswith(".geojson"):
                counts[name] = len(json.load(open(p))["features"])
            elif name.endswith(".csv"):
                with open(p, encoding="utf-8") as fh:
                    counts[name] = sum(1 for _ in csv.DictReader(fh))
            elif name.endswith(".zip"):
                with zipfile.ZipFile(p) as z:
                    inner = z.namelist()
                    with tempfile.TemporaryDirectory() as tmp:
                        z.extractall(tmp)
                        f0 = os.path.join(tmp, inner[0])
                        if name.endswith((".gpkg.zip", ".shp.zip")):
                            target = f0 if name.endswith(".gpkg.zip") else os.path.join(tmp, [m for m in inner if m.endswith(".shp")][0])
                            with fiona.open(target) as src:
                                counts[name] = len(src)
                        elif name.endswith(".kml.zip"):
                            counts[name] = open(f0, encoding="utf-8", errors="replace").read().count("<Placemark")
                        elif name.endswith(".sql.zip"):
                            txt = open(f0, encoding="utf-8", errors="replace").read()
                            m = re.search(r"COPY .*? FROM stdin;\n(.*?)\n\\\.", txt, re.S)
                            counts[name] = (len(m.group(1).splitlines()) if m
                                            else txt.count("INSERT INTO"))
                        elif name.endswith((".geojson.zip", ".csv.zip")):
                            counts[name] = "same file as the unzipped copy"
        except Exception as e:                      # a format that will not open is listed, not fatal
            counts[name] = f"unreadable: {type(e).__name__}: {e}"
    return counts


def reconcile(county, sm, sm_rows, rg, rg_rows, min_acres):
    keys = set(sm) | set(rg)
    inv = {"unique_parcels": len(keys), "stratmap_rows": sm_rows, "stratmap_parcels": len(sm),
           "regrid_rows": rg_rows, "regrid_parcels": len(rg),
           "in_both": len(set(sm) & set(rg)), "stratmap_only": len(set(sm) - set(rg)),
           "regrid_only": len(set(rg) - set(sm))}
    geo_conflicts, cand, unresolved = [], [], []
    tallies = {"eligible": 0, "discrepant": 0, "below": 0, "unresolved": 0}
    for k in sorted(keys):
        s, r = sm.get(k), rg.get(k)
        if s and r and s["geo_ids"] and r["geo_ids"] and not (s["geo_ids"] & r["geo_ids"]):
            geo_conflicts.append({"prop_id": k, "stratmap": sorted(s["geo_ids"]), "regrid": sorted(r["geo_ids"])})
        m = {"stratmap_legal": s and s["legal"], "stratmap_gis": s and s["gis"],
             "regrid_polygon": r and r["ll_gisacre"], "regrid_county_gis": r and r["gisacre"],
             "regrid_deeded": r and r["deeded"], "legal_text": r and r["desc_acres"]}
        primary = m["stratmap_legal"] or m["stratmap_gis"] or m["regrid_polygon"] or m["regrid_county_gis"] or m["regrid_deeded"]
        basis = ("stratmap_legal" if m["stratmap_legal"] else "stratmap_gis" if m["stratmap_gis"] else
                 "regrid_polygon" if m["regrid_polygon"] else "regrid_county_gis" if m["regrid_county_gis"] else
                 "regrid_deeded" if m["regrid_deeded"] else None)
        vals = [v for v in m.values() if v]
        if not vals:
            tallies["unresolved"] += 1
            unresolved.append(k)
            continue
        over = [n for n, v in m.items() if v and v >= min_acres]
        if primary >= min_acres and len(over) == len(vals):
            status = "eligible"
        elif over:
            status = "discrepant"
        else:
            status = "below"
        tallies[status] += 1
        if status != "below":
            cand.append({"prop_id": k, "status": status, "primary_basis": basis,
                         "primary_acres": round(primary, 3),
                         "measures_over_threshold": ";".join(over),
                         "stratmap_legal_acres": m["stratmap_legal"] and round(m["stratmap_legal"], 3),
                         "stratmap_gis_acres": m["stratmap_gis"] and round(m["stratmap_gis"], 3),
                         "in_regrid": bool(r), "in_stratmap": bool(s),
                         "stratmap_legal_values": ";".join(str(v) for v in sorted(s["legal_values"])) if s else ""})
    inv.update({"min_acres": min_acres, "acreage": tallies, "unresolved_acreage": unresolved[:500],
                "geo_id_conflicts": len(geo_conflicts), "geo_id_conflict_examples": geo_conflicts[:25]})
    return inv, cand


MATERIAL_DISCREPANCY_PCT = 10.0
LEGAL_BASIS = "district legal acreage (StratMap LEGAL_AREA, roll 2026-03-01)"
POLYGON_BASIS = "mapped polygon (no legal acreage recorded)"


def acreage_fields(legal, polygon) -> dict:
    """The stamp for one parcel (pure; tested)."""
    legal = legal if legal and legal > 0 else None
    polygon = polygon if polygon and polygon > 0 else None
    out = {"parcel.legal_acres": None if legal is None else round(legal, 3)}
    if legal is not None:
        out["parcel.acquisition_acres"] = round(legal, 3)
        out["parcel.acquisition_acres_basis"] = LEGAL_BASIS
    elif polygon is not None:
        out["parcel.acquisition_acres"] = round(polygon, 3)
        out["parcel.acquisition_acres_basis"] = POLYGON_BASIS
    if legal is not None and polygon is not None:
        out["parcel.acres_discrepancy_pct"] = round(100.0 * abs(polygon - legal) / max(polygon, legal), 1)
    return {k: v for k, v in out.items() if v is not None}


def stamp_cad(cad_path: str, sm: dict, pairs: dict) -> dict:
    """Lay acreage_fields over every record of the county file."""
    sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
    import cadio
    st = cadio.stamp_of(cad_path)
    lite = cadio.read_lite(cad_path, ("parcel.gross_acres",))[0]
    updates, legal_n, paired = {}, 0, 0
    for apn, r in lite.items():
        key = str(apn) if not (len(str(apn)) == 36 and str(apn).count("-") == 4) else f"uuid:{apn}"
        s = sm.get(key)
        if s is None and key in pairs:
            s = sm.get(pairs[key]); paired += s is not None
        u = acreage_fields(s and s.get("legal"), r.get("parcel.gross_acres"))
        legal_n += "parcel.legal_acres" in u
        if u:
            updates[apn] = u
    cadio.stamp(cad_path, updates, st)
    return {"stamped": len(updates), "with_legal_acres": legal_n, "legal_through_pairing": paired,
            "material_discrepancies": sum(1 for u in updates.values() if (u.get("parcel.acres_discrepancy_pct") or 0) >= MATERIAL_DISCREPANCY_PCT)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("county")
    ap.add_argument("--stratmap", required=True, help="the StratMap Land Parcels zip for the county")
    ap.add_argument("--regrid", required=True, help="folder holding the Regrid export (tx_<county>.csv and the zips)")
    ap.add_argument("--min-acres", type=float, default=500.0)
    ap.add_argument("--formats", action="store_true", help="also count every Regrid format (slow: opens each)")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--stamp-cad", help="also stamp the acquisition acreage on this county file (cad_local/<County>.json)")
    a = ap.parse_args(argv)
    t0 = time.time()
    sm, sm_rows = read_stratmap(a.stratmap)
    rg, rg_rows = read_regrid(a.regrid)
    inv, cand = reconcile(a.county, sm, sm_rows, rg, rg_rows, a.min_acres)
    inv["sources"] = {
        "stratmap": {"file": os.path.basename(a.stratmap), "sha256": sha256(a.stratmap),
                     "tax_years": sorted({str(s["tax_year"]) for s in sm.values() if s["tax_year"]}),
                     "date_acq": sorted({s["date_acq"] for s in sm.values() if s["date_acq"]})[:5],
                     "publisher": "TxGIO DataHub, StratMap Land Parcels 2026 (collection 2026-09-25)"},
        "regrid": {"folder": os.path.relpath(a.regrid, ROOT), "license": "proprietary:regrid (values not written here)",
                   "tax_years": sorted({str(r["taxyear"]) for r in rg.values() if r["taxyear"]})}}
    if a.formats:
        inv["regrid_format_counts"] = format_counts(a.regrid)
    inv["built"] = time.strftime("%Y-%m-%d %H:%M:%S")
    inv["seconds"] = round(time.time() - t0, 1)
    os.makedirs(a.out, exist_ok=True)
    slug = a.county.lower().replace(" ", "_")
    try:                                    # county_reconcile's section survives a re-run of the inventory
        inv["reconciliation"] = json.load(open(os.path.join(a.out, f"{slug}_inventory.json")))["reconciliation"]
    except (OSError, ValueError, KeyError):
        pass
    with open(os.path.join(a.out, f"{slug}_inventory.json"), "w") as fh:
        json.dump(inv, fh, indent=1, default=list)
    with open(os.path.join(a.out, f"{slug}_candidates.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(cand[0].keys()) if cand else ["prop_id"])
        w.writeheader()
        w.writerows(sorted(cand, key=lambda c: -c["primary_acres"]))
    if a.stamp_cad:
        pairs = {}
        rp = os.path.join(a.out, f"{slug}_reconciliation.csv")
        if os.path.exists(rp):
            with open(rp, newline="") as fh:
                pairs = {r["key"]: r["best_match_key"] for r in csv.DictReader(fh)
                         if r["side"] == "regrid_only" and r["category"].endswith("(pair)")}
        inv["acreage_stamp"] = stamp_cad(a.stamp_cad, sm, pairs)
        with open(os.path.join(a.out, f"{slug}_inventory.json"), "w") as fh:
            json.dump(inv, fh, indent=1, default=list)
    print(json.dumps({k: v for k, v in inv.items() if k not in ("unresolved_acreage", "geo_id_conflict_examples")}, indent=1, default=list))
    return 0


if __name__ == "__main__":
    sys.exit(main())
