#!/usr/bin/env python3
"""
txgio_pull — download a county's parcels from the TxGIO DataHub, straight into
the engine's bring-your-own CAD path.

This is the automation behind the free ownership layer. TxGIO (formerly TNRIS)
publishes StratMap "Land Parcels" as free per-county File Geodatabases — owner,
mailing state, acreage, deed date, in the common CAD schema. The live service is
query-disabled, but the bulk download is wide open (it's what the official Go
downloader pulls). This replicates that: two API calls, then a convert.

    python3 txgio_pull.py Comal            # -> cad_local/Comal.json
    python3 txgio_pull.py Llano --year 2025

Needs: pip install fiona   (bundles GDAL, which reads the .gdb). Result is keyed
by APN in the dotted cad_local format, so LocalCadConnector uses it immediately —
no license, for any Texas county.
"""

from __future__ import annotations
import json, os, argparse, zipfile, tempfile, glob, urllib.request, ssl
from datetime import date

from landingest import _looks_entity, stratmap_acres  # entity heuristic + acreage unit fix

API = "https://api.tnris.org/api/v1"
_CA = "/root/.ccr/ca-bundle.crt"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

# corridor counties + Llano (Kingsland). Extend freely — any TX county has a FIPS.
FIPS = {"Travis": "48453", "Hays": "48209", "Comal": "48091", "Kendall": "48259",
        "Blanco": "48031", "Burnet": "48053", "Gillespie": "48171", "Bandera": "48019",
        "Real": "48385", "Medina": "48325", "Atascosa": "48013", "Williamson": "48491",
        "Guadalupe": "48187", "Llano": "48299"}


def _ctx():
    try:
        return ssl.create_default_context(cafile=_CA)
    except Exception:
        return ssl.create_default_context()


def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    return json.loads(urllib.request.urlopen(req, context=_ctx(), timeout=60).read())


def find_resource(fips: str, year: int | None) -> str:
    """Two API calls: newest 'Land Parcels' collection, then this county's file."""
    cols = _get_json(f"{API}/collections/?search=parcel")["results"]
    cols = [c for c in cols if "land parcel" in (c.get("name", "").lower())]
    if year:
        cols = [c for c in cols if str(year) in str(c.get("acquisition_date", ""))] or cols
    col = max(cols, key=lambda c: c.get("acquisition_date", ""))
    cid = col["collection_id"]
    print(f"collection: {col['name']} ({col.get('acquisition_date')})  {cid}")
    url = f"{API}/resources/?collection_id={cid}"
    while url:
        d = _get_json(url)
        for r in d["results"]:
            if f"_{fips}_lp.zip" in r["resource"]:
                return r["resource"]
        url = d.get("next")
    raise SystemExit(f"no parcel file for FIPS {fips} in this collection")


def download(url: str, dest: str):
    print(f"downloading {url.split('/')[-1]} ...")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, context=_ctx(), timeout=1200) as r, open(dest, "wb") as fh:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)


def centroid(geom):
    """lon/lat centroid from a (Multi)Polygon's first exterior ring, or None."""
    if not geom:
        return None
    c = geom.get("coordinates")
    try:
        if geom.get("type") == "MultiPolygon":
            ring = c[0][0]
        elif geom.get("type") == "Polygon":
            ring = c[0]
        else:
            return None
        if not ring:
            return None
        xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
        return round(sum(xs) / len(xs), 6), round(sum(ys) / len(ys), 6)
    except (IndexError, TypeError, KeyError):
        return None


def tenure_years(date_acq):
    """DATE_ACQ is YYYYMMDD (or YYYYMM)."""
    s = str(date_acq or "").strip()
    if len(s) not in (6, 8) or not s.isdigit():
        return None
    y, m = int(s[:4]), int(s[4:6])
    try:
        yrs = (date.today() - date(y, m if 1 <= m <= 12 else 1, 1)).days / 365.25
        return round(yrs, 1) if 0 <= yrs < 200 else None
    except ValueError:
        return None


def convert(gdb: str, county: str) -> dict:
    """THIS PATH DOES NOT KEEP DUPLICATE KEYS, AND SAYS SO RATHER THAN LOSING
    THEM QUIETLY.

    `out[str(apn)] = rec` is the same line that cost Comanche 3,025 source rows
    and 15% of its land through etl/stratmap_convert — 2,844 of them distinct
    ground under a shared plat-style key. That converter now groups by (source
    key, published geometry) and keeps every piece of ground; this one, the
    legacy fiona path, cannot reach a shape's raw points through fiona's
    mapping the same way and has no equivalent.

    So it counts what it would drop and refuses the conversion rather than
    returning a county quietly short of parcels. A county whose rows share keys
    must go through etl/stratmap_convert, which reads the same shapefile with
    pyshp and needs no GDAL. Rows without an id are counted too, where they
    used to be skipped in silence.
    """
    import fiona
    layer = fiona.listlayers(gdb)[0]
    out, n, unkeyed, collided = {}, 0, 0, 0
    with fiona.open(gdb, layer=layer) as src:
        for f in src:
            p = f["properties"]
            apn = ((p.get("GEO_ID") or "").strip()          # some counties store ' ' here
                   or str(p.get("Prop_ID") or "").strip()
                   or str(p.get("PROP_ID") or "").strip())
            if not apn:
                unkeyed += 1
                continue
            # _legal rides along for platform/etl/enrich_legal.py — the legal
            # description is the only column that says which PLAT a lot came
            # from, and 86.8% of parcels statewide carry one.
            rec = {"_owner": p.get("OWNER_NAME"), "_situs": p.get("SITUS_ADDR"),
                   "_legal": p.get("LEGAL_DESC")}
            acres = p.get("GIS_AREA") or p.get("LEGAL_AREA")
            if isinstance(acres, (int, float)) and acres > 0:
                # per-county unit correction; see landingest.STRATMAP_ACRE_FIX
                rec["parcel.gross_acres"] = stratmap_acres(county, round(float(acres), 3))
            if p.get("OWNER_NAME"):
                rec["ownership.owner_is_entity"] = _looks_entity(str(p["OWNER_NAME"]))
            st = (p.get("MAIL_STAT") or "").strip().upper()
            if len(st) == 2:
                rec["ownership.owner_out_of_state"] = st != "TX"
                if st != "TX":
                    rec["ownership.owner_occupied"] = False
            ty = tenure_years(p.get("DATE_ACQ"))
            if ty is not None:
                rec["ownership.tenure_years"] = ty
            cen = centroid(f.get("geometry"))
            if cen:
                rec["location.lon"], rec["location.lat"] = cen
            if str(apn) in out:
                collided += 1
            out[str(apn)] = rec
            n += 1
    if collided:
        raise SystemExit(
            f"{county}: {collided:,} of {n:,} rows share a key with an earlier row, and "
            f"this path would keep only the last of each. Convert with "
            f"platform/etl/stratmap_convert.py instead — it groups by (source key, "
            f"published geometry), keeps every piece of ground, and needs no GDAL.")
    # n is the ROW count and len(out) the PARCEL count; they are equal here only
    # because the refusal above guarantees it. Reporting rows as parcels is how
    # this line read for its whole life.
    print(f"converted {len(out):,} parcels from {n:,} rows"
          + (f"; {unkeyed:,} row(s) had no GEO_ID or Prop_ID and were dropped" if unkeyed else ""))
    return out


def main():
    ap = argparse.ArgumentParser(description="Pull a county's TxGIO StratMap parcels into cad_local/.")
    ap.add_argument("county")
    ap.add_argument("--year", type=int, default=None, help="StratMap vintage (default: newest)")
    args = ap.parse_args()
    county = args.county.title()
    fips = FIPS.get(county)
    if not fips:
        raise SystemExit(f"add {county} to the FIPS map first")

    url = find_resource(fips, args.year)
    with tempfile.TemporaryDirectory() as tmp:
        zpath = os.path.join(tmp, "parcels.zip")
        download(url, zpath)
        with zipfile.ZipFile(zpath) as z:
            z.extractall(tmp)
        gdb = glob.glob(os.path.join(tmp, "**", "*.gdb"), recursive=True)
        if not gdb:
            raise SystemExit("no .gdb found in download")
        data = convert(gdb[0], county)

    os.makedirs("cad_local", exist_ok=True)
    path = f"cad_local/{county}.json"
    with open(path, "w") as fh:
        json.dump(data, fh)
    oos = sum(1 for r in data.values() if r.get("ownership.owner_out_of_state"))
    print(f"wrote {path}  ({len(data)} parcels, {oos} out-of-state owners)")
    print("LocalCadConnector will now score any of these by APN.")


if __name__ == "__main__":
    main()
