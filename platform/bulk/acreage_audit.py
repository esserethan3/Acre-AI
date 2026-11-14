#!/usr/bin/env python3
"""
acreage_audit — does a county's parcel acreage add up to a county?

    python3 platform/bulk/acreage_audit.py

WHY THIS EXISTS. StratMap's Travis area field was wrong by a constant — 10.7639,
which is square feet per acre over square METRES per acre — across all 380,870
parcels. It survived a long time because the value screen compares a parcel to
its own county's median, computed the same wrong way, so the discount ratio was
almost unaffected. It only surfaced when independent geometry was pulled.

That was one county checked out of fourteen. This is the check that scales.

THE TEST. Parcels tile a county. So the sum of a county's parcel acreage should
be roughly the county's own area — and the county's area is bounded above by the
area of the box its parcels sit in. A county whose parcels claim SEVERAL TIMES
their own bounding box is not a county with big parcels; it is a county whose
acreage field is in the wrong unit.

The bounding box overstates a real county's area (counties are not rectangles),
so a healthy ratio sits below 1. The Travis defect puts it near 8. There is a
wide, empty gap between those, which is what makes this usable as an alarm
rather than a judgement call.

It cannot prove a county is RIGHT — a subtler error, or one that scales
everything by 1.4, will pass.

AND IT DOES NOT DIAGNOSE. It says a county claims more land than it physically
holds; it does not say why, and the first run proved that matters. Four of the
first 87 counties tripped it and NONE was the Travis units bug: Motley claims a
1,228-acre median parcel against a county average near 144 with 31% of its legal
descriptions repeated, and Hansford is bimodal (median 10.6 ac, p90 6,817). A
uniform 10.76x scaling inflates every parcel equally and leaves the median in
proportion — these do not. The likelier cause in that group, all of them
Panhandle and West Texas oil counties, is overlapping records: one tract carried
once for the surface and again for each mineral or royalty interest, every copy
holding the full acreage.

So this is an ALARM, not a verdict. A flagged county needs its own acreage
checked against the district's own records before anything is concluded, which
is the line the report prints.

SECOND SECTION: THE GAP THIS TOOL NAMED AND THEN FELL INTO. The paragraph above
says "a subtler error, or one that scales everything by 1.4, will pass". One
did, in 48 counties.

StratMap's GIS_AREA is a PLANAR area, and for 51 counties the plane is Web
Mercator, whose area scale factor is exactly 1/cos²(latitude) — 1.30 at the Rio
Grande, 1.53 in the Panhandle. Measured on Karnes: GIS_AREA matches the Mercator
planar shoelace to 0.02% and exceeds LEGAL_AREA by 1.3047, against a predicted
1.2990. It slipped through here for two reasons, both fixable and both fixed:
the bounding box is a loose reference (it overstates a real county, so a 1.3x
inflation still lands under 2.0), and a threshold cannot recognise a signature.

So the second section compares against the county's ACTUAL polygon and tests for
that specific ratio. A scale error with a known cause has a known size, and
checking for the number you predict is far stronger than checking for a number
that seems too big.
"""

from __future__ import annotations
import argparse, glob, json, math, os, sys
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SQM_PER_ACRE = 4046.8564224
FT2_PER_M2 = 43560.0 / SQM_PER_ACRE        # 10.7639 — the Travis constant
SUSPECT = 2.0                              # ratio above this wants explaining


def bbox_acres(lats: list[float], lons: list[float]) -> float:
    if len(lats) < 2:
        return 0.0
    mlat = (min(lats) + max(lats)) / 2
    h = (max(lats) - min(lats)) * 110540.0
    w = (max(lons) - min(lons)) * 111320.0 * math.cos(math.radians(mlat))
    return (h * w) / SQM_PER_ACRE


def county_acres() -> dict[str, tuple[float, float]]:
    """True area and a representative latitude per county, from the built map.

    Real polygons rather than bounding boxes. A box overstates every county —
    that is what makes it safe as a loose alarm and useless as a measurement.
    """
    p = os.path.join(ROOT, "platform", "app", "tx", "counties.geojson")
    if not os.path.exists(p):
        return {}
    sys.path.insert(0, ROOT)
    from landingest import _ring_area_m2                          # noqa: E402
    out = {}
    with open(p, encoding="utf-8") as fh:
        for f in json.load(fh)["features"]:
            g = f["geometry"]
            polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            lat, m2 = None, 0.0
            for rings in polys:
                if lat is None:
                    lat = rings[0][0][1]
                m2 += _ring_area_m2([[list(pt) for pt in r] for r in rings], lat)
            if lat is not None:
                out[f["properties"]["name"]] = (m2 / SQM_PER_ACRE, lat)
    return out


def mercator_factor(lat: float) -> float:
    """Web Mercator's area scale factor at a latitude. Exactly 1/cos²."""
    return 1.0 / (math.cos(math.radians(lat)) ** 2)


def projection_check(path: str, ref: dict) -> dict | None:
    """Does this county's acreage carry the Web Mercator area inflation?

    Parcels that individually exceed their whole county are dropped first —
    22 such records exist statewide, and a single one claiming 10.2 million
    acres swamps a county sum and hides the systematic error underneath it.
    """
    name = os.path.basename(path)[:-5]
    if name not in ref:
        return None
    area, lat = ref[name]
    try:
        d = cadio.load(path)                   # plain or gzipped at rest
    except Exception:
        return None
    tot, dropped = 0.0, 0
    for r in d.values():
        if not isinstance(r, dict):
            continue
        a = r.get("parcel.gross_acres")
        if not isinstance(a, (int, float)):
            continue
        if a > area:                    # a parcel cannot exceed its county
            dropped += 1
            continue
        tot += a
    if not tot:
        return None
    k = mercator_factor(lat)
    ratio = tot / area
    # A ONE-SIDED TEST, and the first cut got this wrong in an instructive way.
    #
    # Matching the predicted factor within a tolerance sounds tighter and is
    # strictly worse: Karnes, the county PROVEN Mercator against its own
    # shapefile, measures 1.647 against a predicted 1.301 and a two-sided
    # window rejected it. Mercator inflation is a FLOOR on the excess, not an
    # equality — other defects stack on top of it, and the counties carrying
    # two defects are the ones most worth looking at.
    #
    # So this reports "excess at least as large as the projection would
    # explain" and refuses to name the cause. The ratio genuinely cannot
    # separate a planar area field from overlapping mineral records; the .prj
    # can, in a few KB, and stratmap_convert now reads it. This is a pointer to
    # which counties to re-convert, never a diagnosis.
    return {"county": name, "ratio": ratio, "predicted": k, "lat": lat,
            "dropped": dropped, "flagged": ratio >= k * 0.9}


def audit_county(path: str) -> dict | None:
    try:
        d = cadio.load(path)                   # plain or gzipped at rest
    except Exception:
        return None
    acres, lats, lons = 0.0, [], []
    n = 0
    for r in d.values():
        if not isinstance(r, dict):
            continue
        a = r.get("parcel.gross_acres")
        if a:
            acres += a
            n += 1
        if r.get("location.lat") is not None:
            lats.append(r["location.lat"])
            lons.append(r["location.lon"])
    box = bbox_acres(lats, lons)
    if not box or not n:
        return None
    return {"county": os.path.basename(path)[:-5], "parcels": n,
            "sum_acres": acres, "box_acres": box, "ratio": acres / box,
            "corrected": os.path.basename(path)[:-5] and bool(d.get("_area_unit_corrected"))}


def probe_source(county: str, sample: int = 400) -> dict | None:
    """Measure a county's published GIS_AREA against true ground area.

    THE ONLY THING THAT SETTLES IT. The ratio sections above raise an alarm and
    deliberately refuse to name a cause, because a planar area field, a wrong
    unit and duplicated records all inflate a county sum the same way. This
    downloads the county's own shapefile and compares the published figure to
    the area its own geometry encloses, parcel by parcel.

    A CONSTANT ratio across hundreds of parcels of every size is never appraisal
    variance — it is a unit or projection error, and the constant names it:

        10.7639   square feet per acre over square metres per acre
        1/cos²(lat)  Web Mercator's area scale factor
        ~1.0      the field is fine and the excess is duplication

    Downloads and deletes one archive; nothing is written to cad_local.
    """
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import io, zipfile
    import shapefile                                               # noqa: E402
    from statewide_pull import catalogue, county_of, fetch          # noqa: E402
    from landingest import normalise_lonlat, _ring_area_m2         # noqa: E402

    cat = {county_of(r): r for r in catalogue()}
    res = cat.get(county)
    if not res:
        return None
    src = os.path.join(ROOT, "cad_local", "src")
    os.makedirs(src, exist_ok=True)
    zp = os.path.join(src, os.path.basename(res["resource"]))
    try:
        if not fetch(res["resource"], zp, expect=res.get("filesize")):
            return {"county": county, "error": "download failed"}
        z = zipfile.ZipFile(zp)
        prj = next((n for n in z.namelist() if n.endswith(".prj")), None)
        merc = bool(prj) and "Mercator" in z.read(prj).decode("utf-8", "replace")
        shp = next(n for n in z.namelist() if n.endswith(".shp"))
        stem = shp[:-4]
        r = shapefile.Reader(shp=io.BytesIO(z.read(shp)),
                             dbf=io.BytesIO(z.read(stem + ".dbf")),
                             shx=io.BytesIO(z.read(stem + ".shx")))
        names = [f[0] for f in r.fields[1:]]
        ix = {n: i for i, n in enumerate(names)}
        if "GIS_AREA" not in ix:
            return {"county": county, "error": "no GIS_AREA field"}
        ratios, lats = [], []
        for i, rec in enumerate(r.iterRecords()):
            assert rec is not None
            ga = rec[ix["GIS_AREA"]]
            if not (isinstance(ga, (int, float)) and ga > 0.5):
                continue
            sh = r.shape(i)
            assert sh is not None
            if not sh.points:
                continue
            parts = list(sh.parts) or [0]
            ring = sh.points[0:(parts[1] if len(parts) > 1 else len(sh.points))]
            pts = []
            for x, y in ring:  # pyright: ignore[reportAssignmentType]  (a 2-D file's points are pairs)
                lon, lat = normalise_lonlat(x, y)
                if lon is None:
                    pts = []
                    break
                pts.append([lon, lat])
            if len(pts) < 4:
                continue
            truth = _ring_area_m2([pts], pts[0][1]) / SQM_PER_ACRE
            if truth > 0.01:
                ratios.append(ga / truth)
                lats.append(pts[0][1])
            if len(ratios) >= sample:
                break
        if not ratios:
            return {"county": county, "error": "no measurable parcel"}
        ratios.sort()
        med = ratios[len(ratios) // 2]
        lat = sorted(lats)[len(lats) // 2]
        spread = (ratios[3 * len(ratios) // 4] - ratios[len(ratios) // 4]) / max(med, 1e-9)
        # A constant is the signature. A wide spread means the field disagrees
        # with the geometry parcel by parcel, which is a different problem.
        if spread > 0.08:
            cause = "varies parcel to parcel — not a single constant"
        elif abs(med - FT2_PER_M2) / FT2_PER_M2 < 0.02:
            cause = f"FT2/M2 — the field is in square feet ({FT2_PER_M2:.4f})"
        elif merc and abs(med - mercator_factor(lat)) / mercator_factor(lat) < 0.06:
            cause = f"WEB MERCATOR planar area (1/cos^2({lat:.1f}) = {mercator_factor(lat):.3f})"
        elif abs(med - 1.0) < 0.06:
            cause = "field agrees with geometry — the excess is DUPLICATION, not units"
        else:
            cause = "unexplained constant"
        return {"county": county, "n": len(ratios), "median": med,
                "spread": spread, "mercator": merc, "lat": lat, "cause": cause}
    except Exception as e:
        return {"county": county, "error": f"{type(e).__name__}: {e}"}
    finally:
        try:
            os.unlink(zp)
        except OSError:
            pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    ap.add_argument("--fail-on-suspect", action="store_true",
                    help="exit non-zero if any county looks unit-broken")
    ap.add_argument("--probe", nargs="+", metavar="COUNTY",
                    help="download these counties and measure GIS_AREA against "
                         "their own geometry, which is what actually settles the cause")
    args = ap.parse_args()

    if args.probe:
        print(f"{'county':<14}{'n':>5}{'GIS_AREA/truth':>16}{'spread':>9}  cause")
        for c in args.probe:
            r = probe_source(c)
            if not r:
                print(f"{c:<14}  no StratMap resource")
            elif r.get("error"):
                print(f"{c:<14}  {r['error']}")
            else:
                print(f"{r['county']:<14}{r['n']:>5}{r['median']:>16.4f}"
                      f"{r['spread']:>9.1%}  {r['cause']}")
        return

    rows = []
    for p in sorted(glob.glob(os.path.join(args.cad_dir, "*.json"))):
        if os.path.basename(p).count(".") != 1:
            continue                       # derived files, not county pulls
        r = audit_county(p)
        if r:
            rows.append(r)

    rows.sort(key=lambda r: -r["ratio"])
    bad = [r for r in rows if r["ratio"] > SUSPECT]
    print(f"{len(rows)} counties audited\n")
    print(f"{'county':<16}{'parcels':>10}{'sum acres':>14}{'bbox acres':>14}{'ratio':>8}")
    for r in rows[:12]:
        flag = "  <== SUSPECT" if r["ratio"] > SUSPECT else ""
        print(f"{r['county']:<16}{r['parcels']:>10,}{r['sum_acres']:>14,.0f}"
              f"{r['box_acres']:>14,.0f}{r['ratio']:>8.2f}{flag}")
    med = sorted(r["ratio"] for r in rows)[len(rows) // 2]
    print(f"\nmedian ratio across all counties: {med:.2f}")
    print(f"the unit bug would show as ~{FT2_PER_M2:.2f}x a healthy county")
    if bad:
        # A county whose excess is CO-TENANCY is not a broken county. The same
        # tract entered once per undivided interest inflates the sum exactly
        # like a unit error, and saying "suspect" about it sends someone
        # chasing a defect that is not there.
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        try:
            import cotenancy_bulk as _ct                            # noqa: E402
        except Exception:
            _ct = None
        rows2 = []
        for r in bad:
            note = ""
            if _ct:
                try:
                    d = cadio.load(os.path.join(args.cad_dir, f"{r['county']}.json"))
                    tot = ded = 0.0
                    seen = set()
                    for rec in d.values():
                        if not isinstance(rec, dict):
                            continue
                        a = rec.get("parcel.gross_acres")
                        if not isinstance(a, (int, float)):
                            continue
                        tot += a
                        k = _ct.group_key(rec)
                        if k is None or k not in seen:
                            if k is not None:
                                seen.add(k)
                            ded += a
                    if tot > 0 and r["box_acres"]:
                        note = f"  ({ded / tot * r['ratio']:.1f}x once co-tenancy is deduped)"
                except Exception:
                    pass
            rows2.append(f"{r['county']} ({r['ratio']:.1f}x){note}")
        print(f"\n{len(bad)} SUSPECT:\n  " + "\n  ".join(rows2))
        print("\ncheck one against the county's own CAD acreage before trusting it.")
        print("A ratio that collapses once co-tenancy is deduped is not a broken "
              "county:\nthe same tract entered once per undivided interest inflates "
              "a sum exactly\nlike a unit error does. Run bulk/acreage_audit.py "
              "--probe <county> to settle it.")
    else:
        print("\nno county claims more acreage than it could physically hold")

    # ---- second section: the projection signature -------------------------
    ref = county_acres()
    if not ref:
        print("\ncounty polygons not built — run bulk/build_tx_map.py to enable "
              "the projection check")
    else:
        pcs = [x for x in (projection_check(p, ref) for p in
                           sorted(glob.glob(os.path.join(args.cad_dir, "*.json")))
                           if os.path.basename(p).count(".") == 1) if x]
        merc = [x for x in pcs if x["flagged"]]
        drop = sum(x["dropped"] for x in pcs)
        print(f"\n--- projection check ({len(pcs)} counties against real polygons) ---")
        if drop:
            print(f"{drop} parcel(s) claim more acreage than their entire county "
                  f"and were excluded from the sums; they are their own defect")
        if merc:
            merc.sort(key=lambda x: -x["ratio"])
            print(f"\n{len(merc)} county(ies) claim at least as much excess acreage "
                  f"as a Web Mercator area field would explain.\nGIS_AREA is planar "
                  f"and Mercator's area scale is 1/cos^2(lat) — but overlapping\n"
                  f"records inflate the same way, so this says WHICH COUNTIES TO "
                  f"CHECK, not why:\n")
            print(f"{'county':<16}{'lat':>7}{'measured':>10}{'mercator alone':>16}")
            for x in merc[:12]:
                print(f"{x['county']:<16}{x['lat']:>7.2f}{x['ratio']:>10.3f}"
                      f"{x['predicted']:>16.3f}")
            if len(merc) > 12:
                print(f"  ... and {len(merc)-12} more")
            print("\nThe .prj settles the projection question in a few KB and the "
                  "ratio never will.\nstratmap_convert now reads it and takes "
                  "LEGAL_AREA where the plane is Mercator,\nso re-converting a "
                  "flagged county is what actually resolves this.")
        else:
            print("no county claims more excess than a projection error would explain")

    if bad and args.fail_on_suspect:
        sys.exit(1)


if __name__ == "__main__":
    main()
