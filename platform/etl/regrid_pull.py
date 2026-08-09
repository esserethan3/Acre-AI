#!/usr/bin/env python3
"""
Convert a Regrid county export into cad_local/<County>.json — the same shape
txgio_pull.py produces, so a purchased county drops into the existing pipeline
with no other change.

    cd platform
    python3 etl/regrid_pull.py ~/tx_burnet.geojson --county Burnet
    python3 etl/regrid_pull.py ~/tx_burnet.csv --county Burnet --no-geometry

Reads GeoJSON (keeps parcel polygons) or CSV (centroids only). Field names come
from the published Regrid standard schema at support.regrid.com/parcel-data/schema.

WHAT THIS UNLOCKS, stated honestly:

  * PARCEL POLYGONS. The bulk pass does not compute flood or slope at all --
    they stay unknown and widen the band -- so polygons do not "fix" a wrong
    bulk number. What they do is let the DEEP pass clip flood and slope to the
    real boundary across a proper candidate set instead of a hand-built
    shortlist, and let the map draw parcels instead of dots.
  * REAL TENURE. `ownership.tenure_years` in the free StratMap pull is a
    constant -- 1.6 for all 48,837 Burnet parcels, one value per county across
    all 14. It carries zero signal and it feeds the acquisition sub-score.
    last_ownership_transfer_date replaces it with something real.
  * REAL ABSENTEE. Owner mailing address vs. situs, rather than a derived proxy.

WHAT IT DOES NOT FIX: the revenue gap. `saleprice` comes from assessor data and
Texas is a non-disclosure state, so assessors never receive sale prices. Expect
it near-empty; the loader reports the fill rate so you can see for yourself
rather than take anyone's word. See ENGINE.md section A.

LICENSE: output is stamped `_license: "proprietary:regrid"`, which makes the
whole chain gate automatically -- LocalCadConnector tags each field, the DB
loader stamps parcels.license, every export path redacts the raw attribute
values while keeping the derived score, and etl/purge_licensed.py can execute a
termination clause. See docs/data-licensing.md.
"""

from __future__ import annotations
import os, sys, json, csv, argparse

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

REGRID_LICENSE = "proprietary:regrid"

# Regrid standard-schema field -> our dotted target. Only fields the engine
# actually reads are mapped; the other ~100 are left alone rather than carried
# as dead weight we would then have to purge.
FIELD_MAP = {
    "ll_gisacre": "parcel.gross_acres",     # Regrid-calculated, preferred over county `gisacre`
    "lat":        "location.lat",
    "lon":        "location.lon",
    "owner":      "_owner",
    "mailadd":    "_mail_addr",
    "mail_state2": "_mail_state",
    "address":    "_situs",
    "saleprice":  "parcel.land_value",      # see the non-disclosure caveat above
}

ENTITY_TOKENS = ("LLC", "L L C", "INC", "CORP", "LP", "L P", "LTD", "TRUST", "TR",
                 "COMPANY", "CO ", "PARTNERS", "HOLDINGS", "PROPERTIES", "ESTATE",
                 "CHURCH", "MINISTRIES", "FOUNDATION", "ASSOCIATION", "ASSN")


def is_entity(owner: str | None) -> bool | None:
    """Entity ownership from the owner name. None (not False) when there is no
    name to read — an absent name is unknown, not evidence of a natural person."""
    if not owner:
        return None
    u = f" {str(owner).upper()} "
    return any(t in u for t in ENTITY_TOKENS)


def out_of_state(mail_state: str | None, home: str = "TX") -> bool | None:
    """Absentee from the owner's MAILING state. Unknown when unstated — the free
    pull had to infer this; here it is read directly, which is the point."""
    if not mail_state:
        return None
    return str(mail_state).strip().upper() != home


def tenure_years(transfer_date: str | None, today: str | None = None) -> float | None:
    """Years since the last ownership transfer of any kind. Replaces the
    per-county constant the StratMap pull emits."""
    from datetime import date
    if not transfer_date:
        return None
    s = str(transfer_date)[:10]
    try:
        y, m, d = (int(x) for x in s.split("-"))
        then = date(y, m, d)
    except (ValueError, TypeError):
        return None
    now = date.fromisoformat(today) if today else date.today()
    if then > now:
        return None                          # a future transfer date is bad data, not tenure
    return round((now - then).days / 365.25, 1)


def convert_record(props: dict, rings: list | None = None) -> dict | None:
    """One Regrid feature -> one cad_local record. None when it has no usable id."""
    rec: dict = {}
    for src, dst in FIELD_MAP.items():
        v = props.get(src)
        if v not in (None, ""):
            rec[dst] = v

    for k in ("parcel.gross_acres", "location.lat", "location.lon", "parcel.land_value"):
        if k in rec:
            try:
                rec[k] = float(rec[k])
            except (TypeError, ValueError):
                rec.pop(k)

    owner = rec.get("_owner")
    ent = is_entity(owner)
    if ent is not None:
        rec["ownership.owner_is_entity"] = ent
    oos = out_of_state(rec.pop("_mail_state", None))
    if oos is not None:
        rec["ownership.owner_out_of_state"] = oos
        rec["ownership.owner_occupied"] = not oos and bool(rec.get("_mail_addr"))
    ten = tenure_years(props.get("last_ownership_transfer_date") or props.get("saledate"))
    if ten is not None:
        rec["ownership.tenure_years"] = ten

    if rings:
        rec["rings"] = rings                 # the deep pass clips flood/slope to these
    return rec or None


def apn_of(props: dict) -> str | None:
    """County parcel number first — it is what a CAD, a plat and a human all use.
    ll_uuid only as a fallback, since it is Regrid's id, not the county's."""
    for k in ("parcelnumb", "parcelnumb_no_formatting", "account_number", "ll_uuid"):
        v = props.get(k)
        if v not in (None, ""):
            return str(v)
    return None


def rings_of(geom: dict | None) -> list | None:
    """GeoJSON Polygon/MultiPolygon -> the ring list landingest expects."""
    if not geom:
        return None
    t, c = geom.get("type"), geom.get("coordinates")
    if not c:
        return None
    if t == "Polygon":
        return c
    if t == "MultiPolygon":
        return max(c, key=lambda poly: len(poly[0]) if poly and poly[0] else 0)
    return None


def from_geojson(path: str, keep_geometry: bool = True):
    with open(path) as fh:
        gj = json.load(fh)
    for f in gj.get("features", []):
        props = f.get("properties") or {}
        apn = apn_of(props)
        if not apn:
            continue
        rec = convert_record(props, rings_of(f.get("geometry")) if keep_geometry else None)
        if rec:
            yield apn, rec


def from_csv(path: str):
    with open(path, newline="") as fh:
        for props in csv.DictReader(fh):
            apn = apn_of(props)
            if not apn:
                continue
            rec = convert_record(props)
            if rec:
                yield apn, rec


def coverage(records: dict) -> dict:
    """Fill rate per field — the diligence you can only really do after buying,
    since the vendor's own coverage report is a summary."""
    n = len(records) or 1
    keys = ("_owner", "parcel.gross_acres", "location.lat", "rings",
            "ownership.owner_out_of_state", "ownership.owner_is_entity",
            "ownership.tenure_years", "parcel.land_value")
    return {k: round(100.0 * sum(1 for r in records.values() if r.get(k) is not None) / n, 1)
            for k in keys}


def main():
    ap = argparse.ArgumentParser(description="Regrid county export -> cad_local/<County>.json")
    ap.add_argument("source", help="tx_<county>.geojson or tx_<county>.csv")
    ap.add_argument("--county", required=True)
    ap.add_argument("--no-geometry", action="store_true",
                    help="drop parcel polygons (smaller file; loses the deep pass's clip)")
    ap.add_argument("--out-dir", default=os.path.join(
        os.path.dirname(__file__), "..", "..", "cad_local"))
    args = ap.parse_args()

    rows = (from_csv(args.source) if args.source.lower().endswith(".csv")
            else from_geojson(args.source, not args.no_geometry))
    records = {apn: rec for apn, rec in rows}
    if not records:
        sys.exit("no parcels converted — check the file is a Regrid standard export")

    records["_license"] = REGRID_LICENSE      # non-dict: every reader skips it as a parcel
    out = os.path.abspath(os.path.join(args.out_dir, f"{args.county}.json"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as fh:
        json.dump(records, fh)

    n = len(records) - 1
    print(f"wrote {n:,} parcels -> {out}")
    print(f"license: {REGRID_LICENSE}  (exports will redact attribute values, scores unaffected)")
    print("\nfield coverage (%):")
    for k, v in coverage({k: r for k, r in records.items() if isinstance(r, dict)}).items():
        flag = ""
        if k == "parcel.land_value" and v < 20:
            flag = "  <- expected: TX is non-disclosure, assessors have no sale price"
        if k == "ownership.tenure_years" and v > 50:
            flag = "  <- real tenure, replacing the per-county constant"
        print(f"  {k:<32} {v:>6}%{flag}")


if __name__ == "__main__":
    main()
