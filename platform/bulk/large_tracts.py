#!/usr/bin/env python3
"""
large_tracts — every Texas tract of 500+ acres, from TxGIO StratMap, with its boundary.

    python3 platform/bulk/large_tracts.py pull --all [--workers 3]
    python3 platform/bulk/large_tracts.py pull --counties Blanco,Llano
    python3 platform/bulk/large_tracts.py status

WHY A SEPARATE PULL. statewide_pull converts every parcel in a county, about
thirteen million statewide, and the JSON for all of it is several times the
disk this host has. A land-developer screen asks about tracts of 500 acres or
more, which is a few tens of thousands. So each county's archive is read once
and only the tracts that reach the floor by ANY measure are converted:

  1. Attributes only (no geometry): each account key's legal acreage (largest
     LEGAL_AREA on its rows) and polygon acreage (GIS_AREA summed over distinct
     pieces; stacked rows that repeat one polygon count once). A key reaching
     the floor by either is kept. GIS_AREA is planar and Web-Mercator counties
     overstate it, so this step over-includes, never under-includes; the
     converter's acreage settles it in step 3.
  2. Those keys' rows are written to a small shapefile and run through
     stratmap_convert, so identity, Mercator handling and the county-geometry
     check are the converter's own, unchanged.
  3. Pieces the converter split off a key (`<apn>~<k>`) are folded back into
     one tract: polygon acres summed, every piece's boundary kept (`rings` for
     the largest, `parcel.part_rings` for the rest). The acquisition acreage is
     stamped as in Burnet (county_inventory.acreage_fields): legal where
     recorded, else the polygon.

The county file holds ONLY these tracts and says so (`_large_tracts` header in
the ledger), so nothing mistakes it for a full roll. A county that already has a
file (Burnet's enriched one) is never touched.

Writes cad_local/<County>.json (gitignored), the ledger cad_local/.large_tracts.json,
and data/inventory/statewide_large_tracts.csv.gz (public-source, no owner names).

Fields this pull stamps, beside the converter's own:

    parcel.gross_acres_method      how the polygon acreage was measured: on the
                                   StratMap boundary, every piece, never GIS_AREA
    parcel.legal_acres_rejected    a recorded legal acreage not used as this account's: 20x or
                                   more from the measured boundary (a unit or placeholder error),
                                   or a parent tract's figure repeated on several accounts
    parcel.large_tract_source      the source and pull that produced the record
    parcel.shared_ground_accounts  other account numbers on the identical boundary
                                   (undivided interests, repeated accounts), folded in
    parcel.state_land_use          the district's state land-use category codes
                                   (PTAD: D1 open-space, E rural, F2 industrial, J5 railroad, X exempt)
    parcel.improvement_value       improvement value summed over the account's rows
    parcel.market_value            market value summed over the account's rows
    parcel.land_value_source       where the district published no LAND_VALUE: the land
                                   basis is its market value less improvements
"""

from __future__ import annotations
import argparse, csv, gzip, io, json, math, os, sys, tempfile, threading, time, zipfile
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BULK = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
sys.path.insert(0, BULK)

from statewide_pull import catalogue, county_of, fetch            # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
SRC = os.path.join(CAD, "src")
LEDGER = os.path.join(CAD, ".large_tracts.json")
INVENTORY = os.path.join(ROOT, "data", "inventory", "statewide_large_tracts.csv.gz")
MIN_ACRES = 500.0
SQM_PER_ACRE = 4046.8564224
_lock = threading.Lock()

INV_COLS = ["county", "apn", "acquisition_acres", "acquisition_basis", "legal_acres", "polygon_acres",
            "discrepancy_pct", "pieces", "lat", "lon", "tax_year"]


def _key(rec, ix) -> str:
    """The account key, exactly as stratmap_convert and rings_bulk choose it."""
    for f in ("GEO_ID", "PROP_ID"):
        i = ix.get(f)
        if i is None:
            continue
        v = str(rec[i] if rec[i] is not None else "").strip()
        if v:
            return v
    return ""


def placeholder_legal(v: float) -> bool:
    """A legal acreage that is a fill value, not a measurement: 9999, 99999.9 and the like
    (Blanco records 9,999.2 legal acres on a 73-acre tract). Treated as not recorded."""
    return v >= 9999 and str(int(v)).strip("9") == ""


def _bbox_acres(shape) -> float:
    """Acres of a shape's bounding box: an over-estimate, used only to select rows
    whose GIS_AREA is missing or garbage (Williamson publishes ~1e-11 on every row)."""
    from landingest import normalise_lonlat
    try:
        x0, y0, x1, y1 = shape.bbox
    except Exception:
        return 0.0
    a, b = normalise_lonlat(x0, y0), normalise_lonlat(x1, y1)
    if a[0] is None or b[0] is None:
        return 0.0
    lat = math.radians((a[1] + b[1]) / 2)
    return abs(b[0] - a[0]) * 111_320.0 * math.cos(lat) * abs(b[1] - a[1]) * 110_540.0 / SQM_PER_ACRE


def select_keys(reader, records, ix, min_acres: float) -> dict:
    """Step 1, attributes first. Returns {key: legal acres or None} for every key that
    reaches the floor by its legal acreage, its GIS_AREA pieces, or (where GIS_AREA is
    missing) its bounding box. Over-includes by design; step 3 measures each boundary."""
    from county_inventory import to_acres
    legal: dict = {}
    pieces: dict = {}
    for i, rec in enumerate(records):
        k = _key(rec, ix)
        if not k:
            continue
        la = to_acres(rec[ix["LEGAL_AREA"]], rec[ix["LGL_AREA_U"]] if "LGL_AREA_U" in ix else "") if "LEGAL_AREA" in ix else None
        if la is not None and placeholder_legal(la):
            la = None
        if la is not None:
            legal[k] = max(legal.get(k) or 0.0, la)
        ga = to_acres(rec[ix["GIS_AREA"]], rec[ix["GIS_AREA_U"]] if "GIS_AREA_U" in ix else "") if "GIS_AREA" in ix else None
        if ga is None or ga <= 0.001:
            ga = _bbox_acres(reader.shape(i))
        if ga > 0.001:
            pieces.setdefault(k, set()).add(round(ga, 3))
    poly = {k: sum(v) for k, v in pieces.items()}
    keep = {k for k in set(legal) | set(poly) if (legal.get(k) or 0) >= min_acres or (poly.get(k) or 0) >= min_acres}
    return {k: legal.get(k) for k in keep}


# A recorded legal acreage this far from the measured boundary is a unit or
# placeholder error, not a survey disagreement: Tarrant publishes square feet in
# both LEGAL_AREA and GIS_AREA under the unit "Acres" (1,072,360 "acres" on a
# 24.6-acre lot), and Harris has 20,010 legal acres on a 0.12-acre lot. Ordinary
# discrepancies (Burnet's largest is 2x) are kept and flagged as material.
LEGAL_RATIO_LIMIT = 20.0


def _polygons(shape) -> list:
    """A shapefile shape -> polygons, each [exterior, hole, ...], in lon/lat.

    Shapefile rings are clockwise for an exterior and counter-clockwise for a
    hole, in source coordinates; a new exterior starts a new polygon."""
    from rings_bulk import rings_from
    rings = rings_from(shape)
    if not rings:
        return []
    out = []
    for ring in rings:
        a = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:]))
        if a <= 0 or not out:          # clockwise (negative signed area) = exterior
            out.append([ring])
        else:
            out[-1].append(ring)
    return out


def _poly_acres(poly) -> float:
    """Planar area of one polygon (exterior less holes), lon/lat -> acres at its latitude."""
    def ring_m2(r):
        lat0 = math.radians(sum(p[1] for p in r) / len(r))
        kx, ky = 111_320.0 * math.cos(lat0), 110_540.0
        return abs(sum(x0 * kx * y1 * ky - x1 * kx * y0 * ky for (x0, y0), (x1, y1) in zip(r, r[1:]))) / 2.0
    if not poly:
        return 0.0
    return max(0.0, ring_m2(poly[0]) - sum(ring_m2(h) for h in poly[1:])) / SQM_PER_ACRE


def pull_county(res: dict, min_acres: float = MIN_ACRES) -> dict:
    import shapefile
    from stratmap_convert import convert
    from county_inventory import acreage_fields
    county = county_of(res)
    dest = os.path.join(CAD, f"{county}.json")
    if os.path.exists(dest):
        return {"county": county, "skipped": "a county file already exists (never overwritten)"}
    os.makedirs(SRC, exist_ok=True)
    zp = os.path.join(SRC, os.path.basename(res["resource"]))
    t0 = time.time()
    try:
        if not fetch(res["resource"], zp, expect=int(res.get("filesize") or 0) or None):
            return {"county": county, "error": "download failed"}
        z = zipfile.ZipFile(zp)
        shp = next(n for n in z.namelist() if n.endswith(".shp"))
        stem = shp[:-4]
        r = shapefile.Reader(shp=io.BytesIO(z.read(shp)), dbf=io.BytesIO(z.read(stem + ".dbf")),
                             shx=io.BytesIO(z.read(stem + ".shx")))
        names = [f[0] for f in r.fields[1:]]
        ix = {n.upper(): i for i, n in enumerate(names)}
        recs = [x for x in r.records() if x is not None]   # None only with deleted_as_None
        rows_total = len(recs)
        legal = select_keys(r, recs, ix, min_acres)
        tax_year = next((str(x[ix["TAX_YEAR"]]) for x in recs[:50] if "TAX_YEAR" in ix and x[ix["TAX_YEAR"]]), "")
        if not legal:
            return {"county": county, "rows": rows_total, "tracts": 0, "seconds": round(time.time() - t0, 1)}
        # step 2: the selected keys' rows, through the converter
        rows_idx = [i for i, rec in enumerate(recs) if _key(rec, ix) in legal]
        shapes = {}
        with tempfile.TemporaryDirectory() as tmp:
            base = os.path.join(tmp, "sel")
            w = shapefile.Writer(base, shapeType=r.shapeType)
            for f in r.fields[1:]:
                w.field(*f)  # pyright: ignore[reportArgumentType]  (functools.wraps hides that it binds self)
            for i in rows_idx:
                s = r.shape(i)
                assert s is not None                      # no bounding box is given
                w.record(*recs[i])
                w.shape(s)
                shapes.setdefault(_key(recs[i], ix), []).append(s)
            w.close()
            for ext in (".prj", ".cpg"):
                m = stem + ext
                if m in z.namelist():
                    open(base + ext, "wb").write(z.read(m))
            sel_zip = os.path.join(tmp, "sel.zip")
            with zipfile.ZipFile(sel_zip, "w") as zo:
                for ext in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                    if os.path.exists(base + ext):
                        zo.write(base + ext, "sel" + ext)
            conv = os.path.join(tmp, f"{county}.json")
            import contextlib
            with contextlib.redirect_stdout(io.StringIO()):
                convert(county, sel_zip, dest=conv)
            data = json.load(open(conv))
        # step 3: fold split pieces back into one tract per key
        groups: dict = {}
        for apn, rec in data.items():
            if not isinstance(rec, dict) or rec.get("_quarantine"):
                continue
            key = str(rec.get("parcel.source_apn") or apn.split("~")[0])
            groups.setdefault(key, []).append((apn, rec))
        out, inv = {}, []
        for key, members in groups.items():
            members.sort(key=lambda m: -(m[1].get("parcel.gross_acres") or 0))
            apn, rec = members[0]
            apn = apn.split("~")[0]
            rec = dict(rec)
            polys, seen = [], set()
            for s in shapes.get(key, []):
                for p in _polygons(s):
                    h = hash(tuple(map(tuple, p[0])))
                    if h not in seen:
                        seen.add(h)
                        polys.append(p)
            polys.sort(key=lambda p: -_poly_acres(p))
            if polys:
                rec["rings"] = polys[0]
                if len(polys) > 1:
                    rec["parcel.part_rings"] = polys[1:]
                rec["parcel.pieces"] = len(polys)
            # the polygon acreage is MEASURED on the boundary, never read from GIS_AREA
            measured = sum(_poly_acres(p) for p in polys)
            if measured > 0:
                rec["parcel.gross_acres"] = round(measured, 3)
                rec["parcel.gross_acres_method"] = "measured on the StratMap boundary (all pieces)"
            lg = legal.get(key)
            if lg is not None and measured > 0 and not (1 / LEGAL_RATIO_LIMIT < lg / measured < LEGAL_RATIO_LIMIT):
                rec["parcel.legal_acres_rejected"] = (f"{lg:,.1f} legal acres against {measured:,.1f} measured: "
                                                      f"a unit or placeholder error, not used")
                lg = None
            rec.update(acreage_fields(lg, rec.get("parcel.gross_acres")))
            if rec.get("parcel.legal_acres") is not None:
                rec["parcel.acquisition_acres_basis"] = (f"district legal acreage (StratMap LEGAL_AREA, {tax_year} roll)"
                                                         if tax_year else "district legal acreage (StratMap LEGAL_AREA)")
            measures = [rec.get("parcel.legal_acres") or 0, rec.get("parcel.gross_acres") or 0]
            if max(measures) < min_acres:
                continue
            rec["parcel.large_tract_source"] = "StratMap Land Parcels 2026 (TxGIO), large-tract pull"
            out[apn] = rec
            inv.append({"county": county, "apn": apn, "acquisition_acres": rec.get("parcel.acquisition_acres"),
                        "acquisition_basis": "legal" if rec.get("parcel.legal_acres") is not None else "polygon",
                        "legal_acres": rec.get("parcel.legal_acres"), "polygon_acres": rec.get("parcel.gross_acres"),
                        "discrepancy_pct": rec.get("parcel.acres_discrepancy_pct"), "pieces": rec.get("parcel.pieces") or 1,
                        "lat": rec.get("location.lat"), "lon": rec.get("location.lon"), "tax_year": tax_year})
        import cadio
        cadio.write(dest, out)                  # a new file: atomic, never a half-written county
        n_acq = sum(1 for x in inv if (x["acquisition_acres"] or 0) >= min_acres)
        return {"county": county, "rows": rows_total, "tracts": len(out), "acquisition_500": n_acq,
                "seconds": round(time.time() - t0, 1), "inventory": inv, "tax_year": tax_year}
    except Exception as e:                                          # one county never stops the state
        return {"county": county, "error": f"{type(e).__name__}: {e}"}
    finally:
        try:
            os.unlink(zp)
        except OSError:
            pass


ATTR_FIELDS = {"STAT_LAND_": "parcel.state_land_use", "IMP_VALUE": "parcel.improvement_value", "MKT_VALUE": "parcel.market_value"}
ATTRS_LEDGER = os.path.join(CAD, ".large_tracts_attrs.json")


def attrs_county(res: dict) -> dict:
    """Second read of a county's archive for what the converter does not keep: the
    appraisal district's state land-use code (PTAD category: D1 open-space land, E rural,
    F2 industrial, J5 railroad, X exempt ...) and the improvement and market values.
    Attributes only, for the keys already in the county's large-tract file."""
    import shapefile
    sys.path.insert(0, BULK)
    import cadio
    county = county_of(res)
    path = os.path.join(CAD, f"{county}.json")
    if not os.path.exists(path):
        return {"county": county, "skipped": "no county file"}
    zp = os.path.join(SRC, "attrs_" + os.path.basename(res["resource"]))
    os.makedirs(SRC, exist_ok=True)
    try:
        data, stamp = cadio.read_lite(path, ("parcel.source_apn",))
        keys = {str(r.get("parcel.source_apn") or k): k for k, r in data.items() if isinstance(r, dict)}
        # the catalogue's size first (a truncated zip still starts with PK); a stale
        # catalogue size (Hunt) falls back to whatever arrived, if it opens as a zip
        if not fetch(res["resource"], zp, expect=int(res.get("filesize") or 0) or None):
            if not fetch(res["resource"], zp, expect=None):
                return {"county": county, "error": "download failed"}
        z = zipfile.ZipFile(zp)
        shp = next(n for n in z.namelist() if n.endswith(".shp"))
        r = shapefile.Reader(dbf=io.BytesIO(z.read(shp[:-4] + ".dbf")))
        ix = {f[0].upper(): i for i, f in enumerate(r.fields[1:])}
        got: dict = {}
        for rec in r.iterRecords():
            assert rec is not None                        # None only with deleted_as_None
            k = keys.get(_key(rec, ix))
            if k is None:
                continue
            g = got.setdefault(k, {"codes": set(), "imp": 0.0, "mkt": 0.0})
            code = str(rec[ix["STAT_LAND_"]] or "").strip().upper() if "STAT_LAND_" in ix else ""
            if code:
                g["codes"].add(code)
            for f, kk in (("IMP_VALUE", "imp"), ("MKT_VALUE", "mkt")):
                try:
                    # A value that is no number raises TypeError or ValueError, and is passed over.
                    g[kk] += float(rec[ix[f]] or 0) if f in ix else 0.0  # pyright: ignore[reportArgumentType]
                except (TypeError, ValueError):
                    pass
        upd = {k: {"parcel.state_land_use": ",".join(sorted(g["codes"])) or None,
                   "parcel.improvement_value": round(g["imp"]) if g["imp"] else None,
                   "parcel.market_value": round(g["mkt"]) if g["mkt"] else None} for k, g in got.items()}
        cadio.stamp(path, upd, stamp)
        return {"county": county, "tracts": len(data), "with_code": sum(1 for u in upd.values() if u["parcel.state_land_use"])}
    except Exception as e:
        return {"county": county, "error": f"{type(e).__name__}: {e}"}
    finally:
        try:
            os.unlink(zp)
        except OSError:
            pass


def dedupe_county(county: str) -> dict:
    """One tract, one record. Districts open an account per undivided interest, and some
    repeat a tract under several account numbers (Johnson carries one 542.9-acre boundary on
    five). Records whose boundaries are identical are one piece of ground: the first account
    (by number) is kept and lists the others in `parcel.shared_ground_accounts`; the rest are
    dropped from the large-tract file, so a search cannot return the same land five times."""
    sys.path.insert(0, BULK)
    import cadio
    path = os.path.join(CAD, f"{county}.json")
    data, stamp = cadio.read(path)
    groups: dict = {}
    for apn, r in data.items():
        if isinstance(r, dict) and r.get("rings"):
            h = hash(json.dumps(r["rings"]) + json.dumps(r.get("parcel.part_rings") or []))
            groups.setdefault(h, []).append(apn)
    dropped = 0
    for apns in groups.values():
        if len(apns) < 2:
            continue
        apns.sort()
        keep, rest = apns[0], apns[1:]
        data[keep]["parcel.shared_ground_accounts"] = rest
        for a in rest:
            data.pop(a, None)
            dropped += 1
    if dropped:
        cadio.write(path, data, stamp)
    return {"county": county, "dropped": dropped}


def _ledger_load() -> dict:
    try:
        return json.load(open(LEDGER))
    except (OSError, ValueError):
        return {}


def _record(res: dict) -> None:
    with _lock:
        led = _ledger_load()
        inv = res.pop("inventory", None)
        res["at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        led[res["county"]] = res
        json.dump(led, open(LEDGER, "w"), indent=1, sort_keys=True)
        if inv is not None:
            rows = []
            if os.path.exists(INVENTORY):
                with gzip.open(INVENTORY, "rt", newline="") as fh:
                    rows = [x for x in csv.DictReader(fh) if x["county"] != res["county"]]
            rows += inv
            rows.sort(key=lambda x: (x["county"], str(x["apn"])))
            os.makedirs(os.path.dirname(INVENTORY), exist_ok=True)
            with gzip.open(INVENTORY, "wt", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=INV_COLS)
                w.writeheader()
                for x in rows:
                    w.writerow({k: x.get(k) for k in INV_COLS})
    tag = res.get("error") or res.get("skipped") or f"{res.get('tracts', 0)} tracts ({res.get('acquisition_500', 0)} at 500+ acquisition acres) of {res.get('rows', 0):,} rows"
    print(f"  {res['county']}: {tag} [{res.get('seconds', '-')}s]", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pull")
    p.add_argument("--all", action="store_true")
    p.add_argument("--counties")
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--min-acres", type=float, default=MIN_ACRES)
    p.add_argument("--redo-errors", action="store_true")
    sub.add_parser("status")
    sub.add_parser("dedupe")
    sub.add_parser("inventory")
    p = sub.add_parser("landbasis"); p.add_argument("--cad-dir")
    p = sub.add_parser("acreage"); p.add_argument("--cad-dir")
    p = sub.add_parser("attrs")
    p.add_argument("--all", action="store_true")
    p.add_argument("--counties")
    p.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    if a.cmd == "inventory":
        # rebuilt from the county files as they stand (after dedupe), one row per tract
        sys.path.insert(0, BULK)
        import cadio
        led = _ledger_load()
        rows = []
        for c in sorted(k for k, v in led.items() if (v.get("tracts") or 0) > 0):
            ty = led[c].get("tax_year") or ""
            for apn, r in cadio.iter_records(os.path.join(CAD, f"{c}.json")):
                if not isinstance(r, dict):
                    continue
                rows.append({"county": c, "apn": apn, "acquisition_acres": r.get("parcel.acquisition_acres"),
                             "acquisition_basis": "legal" if r.get("parcel.legal_acres") is not None else "polygon",
                             "legal_acres": r.get("parcel.legal_acres"), "polygon_acres": r.get("parcel.gross_acres"),
                             "discrepancy_pct": r.get("parcel.acres_discrepancy_pct"), "pieces": r.get("parcel.pieces") or 1,
                             "lat": r.get("location.lat"), "lon": r.get("location.lon"), "tax_year": ty})
        with gzip.open(INVENTORY, "wt", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=INV_COLS)
            w.writeheader(); w.writerows(rows)
        print(f"{len(rows):,} tracts -> {INVENTORY}")
        return
    if a.cmd == "landbasis":
        # Several districts publish MKT_VALUE but no LAND_VALUE (Travis, Bexar, Williamson ...).
        # Without a land basis the lot test cannot run and the financial line falls to the
        # density heuristic (60), five points above the imputed placeholder every other tract
        # carries: a ranking bias that comes from a missing column, not from the land. Market
        # value less improvements is the district's own land figure; it is labelled as such.
        sys.path.insert(0, BULK)
        import cadio, glob
        dirs = [CAD] + ([a.cad_dir] if a.cad_dir else [])
        tot = 0
        for d in dirs:
            for path in sorted(glob.glob(os.path.join(d, "*.json"))):
                c = os.path.splitext(os.path.basename(path))[0]
                if "tracts" not in _ledger_load().get(c, {}):   # only the files this pull made (a county's own enriched file is never touched)
                    continue
                data, st = cadio.read_lite(path, ("parcel.land_value", "parcel.market_value", "parcel.improvement_value"))
                upd = {}
                for apn, r in data.items():
                    if not isinstance(r, dict) or r.get("parcel.land_value") or not r.get("parcel.market_value"):
                        continue
                    lv = float(r["parcel.market_value"]) - float(r.get("parcel.improvement_value") or 0)
                    if lv > 0:
                        upd[apn] = {"parcel.land_value": round(lv), "parcel.land_value_source":
                                    "market value less improvements (the district published no LAND_VALUE)"}
                if upd:
                    cadio.stamp(path, upd, st)
                    tot += len(upd)
        print(f"{tot} land bases filled")
        return
    if a.cmd == "acreage":
        # A PARENT TRACT'S ACREAGE IS NOT THE ACCOUNT'S. Johnson records 542.9 legal acres on
        # each sub-account of one subdivided tract (mapped pieces of 57 to 106 acres) and
        # 6,995.1 on the pieces of another; taken as each account's acquisition acreage, 21 of
        # the state's 77 strongest "500-acre tracts" were pieces of two parents. Where the same
        # legal figure sits on two or more accounts in the county AND is at least twice the
        # account's measured boundary, it describes the parent: the boundary is the acreage,
        # and the record says why. A unique legal figure is the account's own and stands
        # (a disagreement is flagged material, as in Burnet).
        sys.path.insert(0, BULK)
        import cadio, glob
        from county_inventory import acreage_fields
        # a working copy first: its counts are read from the county file, which must still
        # hold the figures as recorded (the county file's own pass clears them)
        dirs = ([a.cad_dir] if a.cad_dir else []) + [CAD]
        tot = 0
        for d in dirs:
            for path in sorted(glob.glob(os.path.join(d, "*.json"))):
                c = os.path.splitext(os.path.basename(path))[0]
                if "tracts" not in _ledger_load().get(c, {}):   # only the files this pull made (a county's own enriched file is never touched)
                    continue
                data, st = cadio.read_lite(path, ("parcel.legal_acres", "parcel.gross_acres", "parcel.acquisition_acres_basis"))
                # count the figure over the COUNTY file (the shortlist holds only part of it)
                full = data if d == CAD else cadio.read_lite(os.path.join(CAD, f"{c}.json"), ("parcel.legal_acres",))[0]
                seen: dict = {}
                for r in full.values():
                    if isinstance(r, dict) and r.get("parcel.legal_acres"):
                        seen[round(float(r["parcel.legal_acres"]), 1)] = seen.get(round(float(r["parcel.legal_acres"]), 1), 0) + 1
                upd = {}
                for apn, r in data.items():
                    if not isinstance(r, dict):
                        continue
                    lg, poly = r.get("parcel.legal_acres"), r.get("parcel.gross_acres")
                    if not lg or not poly:
                        continue
                    n = seen.get(round(float(lg), 1), 0)
                    if n >= 2 and float(lg) >= 2 * float(poly):
                        u = acreage_fields(None, poly)
                        u["parcel.legal_acres_rejected"] = (f"{float(lg):,.1f} legal acres recorded on {n} accounts: the parent "
                                                            f"tract's figure, not this account's {float(poly):,.1f}-acre boundary")
                        u["parcel.legal_acres"] = None
                        u["parcel.acres_discrepancy_pct"] = None
                        upd[apn] = u
                if upd:
                    cadio.stamp(path, upd, st)
                    tot += len(upd)
                    if d == CAD:
                        print(f"  {c}: {len(upd)} account(s) carried a parent tract's legal acreage", flush=True)
        print(f"{tot} acreage stamps corrected")
        return
    if a.cmd == "dedupe":
        tot = 0
        for c in sorted(k for k, v in _ledger_load().items() if (v.get("tracts") or 0) > 0):
            r_ = dedupe_county(c)
            tot += r_["dropped"]
            if r_["dropped"]:
                print(f"  {c}: {r_['dropped']} duplicate account(s) folded into the tract they repeat", flush=True)
        print(f"{tot} duplicate accounts folded")
        return
    if a.cmd == "attrs":
        try:
            done = json.load(open(ATTRS_LEDGER))
        except (OSError, ValueError):
            done = {}
        want = None if a.all else {c.strip() for c in (a.counties or "").split(",") if c.strip()}
        todo = [x for x in sorted(catalogue(), key=lambda x: -int(x.get("filesize") or 0))
                if county_of(x) != "Texas" and "tracts" in _ledger_load().get(county_of(x), {}) and (want is None or county_of(x) in want)
                and "with_code" not in done.get(county_of(x), {})]
        print(f"{len(todo)} counties", flush=True)
        with ProcessPoolExecutor(max_workers=a.workers) as ex:
            for res in ex.map(attrs_county, todo):
                done[res["county"]] = res
                json.dump(done, open(ATTRS_LEDGER, "w"), indent=1, sort_keys=True)
                print(f"  {res['county']}: {res.get('error') or res.get('skipped') or str(res.get('with_code')) + ' of ' + str(res.get('tracts')) + ' coded'}", flush=True)
        return
    led = _ledger_load()
    if a.cmd == "status":
        done = [v for v in led.values() if "tracts" in v]
        print(f"{len(done)} counties pulled, {sum(v['tracts'] for v in done):,} tracts; "
              f"errors: {[k for k, v in led.items() if 'error' in v]}")
        return
    cat = catalogue()
    want = None if a.all else {c.strip() for c in (a.counties or "").split(",") if c.strip()}
    todo = []
    for res in sorted(cat, key=lambda x: -int(x.get("filesize") or 0)):     # largest first, so they are not the tail
        c = county_of(res)
        if c == "Texas":                       # the whole-state archive; every county is pulled on its own
            continue
        if want is not None and c not in want:
            continue
        prev = led.get(c)
        if prev and ("tracts" in prev or "skipped" in prev) and not (a.redo_errors and "error" in prev):
            continue
        todo.append(res)
    print(f"{len(todo)} counties to pull, {sum(int(x.get('filesize') or 0) for x in todo) / 1e9:.1f} GB", flush=True)
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for res in ex.map(pull_county, todo, [a.min_acres] * len(todo)):
            _record(res)
    print("done", flush=True)


if __name__ == "__main__":
    main()
