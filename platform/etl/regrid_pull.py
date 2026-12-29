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
  * REAL TENURE. The free StratMap pull has none. Its DATE_ACQ is the day the
    State received a county's roll, and until 2026-12-28 it was read as the
    deed's: 1.6 years for all 48,837 Burnet parcels, one value per county across
    all 14, fed to the acquisition sub-score. last_ownership_transfer_date is
    something real.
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
import os, re, sys, json, csv, argparse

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
    # ASSESSED land value, not sale price. An earlier version mapped `saleprice`
    # here, which was wrong twice over: it is a different quantity, and in Burnet
    # 36,611 of its 37,997 non-null entries are $0 or $1 -- administrative
    # transfers Regrid's own docs warn against using as value proxies. That would
    # have written a confident $0 into the financial sub-score for 73% of the
    # county. `landval` is the real field and it is 98% populated.
    "landval":    "parcel.land_value",
}

# Parcel numbers a county uses as a placeholder rather than an identifier.
# Burnet ships 619 parcels numbered '0'; keyed on that, they collapse into one
# another and 618 parcels vanish silently. Fall through to ll_uuid instead.
PLACEHOLDER_APNS = {"", "0", "00", "000", "0000", "none", "null", "n/a", "na", "unknown"}

ENTITY_TOKENS = ("LLC", "L L C", "INC", "CORP", "LP", "L P", "LTD", "TRUST", "TR",
                 "COMPANY", "CO ", "PARTNERS", "HOLDINGS", "PROPERTIES", "ESTATE",
                 "CHURCH", "MINISTRIES", "FOUNDATION", "ASSOCIATION", "ASSN",
                 "PARTNERSHIP", "LIMITED PARTNER", "TRUSTEE", "TRUSTEES", "TRS", "MINISTRY")


def is_entity(owner: str | None) -> bool | None:
    """Entity ownership from the owner name. None (not False) when there is no
    name to read — an absent name is unknown, not evidence of a natural person."""
    if not owner:
        return None
    # Punctuation out first: "BAR 9.9, L.P." carries its entity as "L.P.", which
    # neither "LP" nor "L P" matched, so a ranch partnership read as a person.
    # Whole words, not substrings: "TR" matched inside PATRICIA and TRAVIS and
    # "INC" inside VINCE, which made 3,128 Burnet owners -- people -- entities.
    u = " ".join(str(owner).upper().replace(".", " ").replace(",", " ").split())
    return any(re.search(r"(?<![A-Z0-9])" + re.escape(t.strip()) + r"(?![A-Z0-9])", u)
               for t in ENTITY_TOKENS)


def out_of_state(mail_state: str | None, home: str = "TX") -> bool | None:
    """Absentee from the owner's MAILING state. Unknown when unstated — the free
    pull had to infer this; here it is read directly, which is the point."""
    if not mail_state:
        return None
    return str(mail_state).strip().upper() != home


_ADDR_WORDS = {"COUNTY ROAD": "CR", "COUNTY RD": "CR", "HIGHWAY": "HWY", "RANCH ROAD": "RR",
               "FARM TO MARKET": "FM", "STREET": "ST", "ROAD": "RD", "DRIVE": "DR", "LANE": "LN",
               "COVE": "CV", "TRAIL": "TRL", "AVENUE": "AVE", "BOULEVARD": "BLVD", "CIRCLE": "CIR"}


def _addr_key(addr: str | None) -> str | None:
    """A street address reduced to what two spellings of it share: upper case,
    no punctuation, the common suffixes and road types abbreviated."""
    if not addr:
        return None
    a = " " + " ".join(str(addr).upper().replace(".", " ").replace(",", " ").split()) + " "
    for long, short in _ADDR_WORDS.items():
        a = a.replace(f" {long} ", f" {short} ")
    return a.strip() or None


def owner_occupied(oos: bool | None, mail_addr: str | None, situs: str | None) -> bool | None:
    """Owner-occupied means the owner's MAILING address is the parcel's own
    address. An out-of-state owner is not; an in-state owner is when the two
    addresses match and is not when both are known and differ; otherwise unknown.

    The first version set this True for every in-state owner with any mailing
    address, which flagged Austin-mailed ranch LLCs as homesteads and cost
    them the acquisition score's owner-occupied deduction."""
    if oos:
        return False
    m, s = _addr_key(mail_addr), _addr_key(situs)
    if not m or not s:
        return None
    return m == s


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
    occ = owner_occupied(oos, rec.get("_mail_addr"), rec.get("_situs"))
    if occ is not None:
        rec["ownership.owner_occupied"] = occ
    ten = tenure_years(props.get("last_ownership_transfer_date") or props.get("saledate"))
    if ten is not None:
        rec["ownership.tenure_years"] = ten

    if rings:
        rec["rings"] = rings                 # the deep pass clips flood/slope to these
    return rec or None


def apn_of(props: dict) -> str | None:
    """County parcel number first — it is what a CAD, a plat and a human all use.
    ll_uuid only as a fallback, since it is Regrid's id, not the county's.

    Placeholders are skipped rather than accepted. A county that writes '0' for
    'we have no number for this' is not giving 619 parcels the same identity,
    but a dict keyed on it would."""
    for k in ("parcelnumb", "parcelnumb_no_formatting", "account_number", "ll_uuid"):
        v = props.get(k)
        if v in (None, ""):
            continue
        s = str(v).strip()
        if s.lower() in PLACEHOLDER_APNS or set(s) == {"0"}:
            continue
        return s
    return None


def polygons_of(geom: dict | None) -> list:
    """Every polygon of a GeoJSON Polygon/MultiPolygon, each as its ring list."""
    if not geom:
        return []
    t, c = geom.get("type"), geom.get("coordinates")
    if not c:
        return []
    if t == "Polygon":
        return [c]
    if t == "MultiPolygon":
        return [p for p in c if p and p[0]]
    return []


def _ring_acres(ring: list) -> float:
    """Planar area of a lon/lat ring in acres (equirectangular at the ring's
    latitude): good to well under a percent at county scale, and only used to
    weight pieces against one another."""
    import math
    if not ring or len(ring) < 3:
        return 0.0
    lat0 = math.radians(sum(p[1] for p in ring) / len(ring))
    kx, ky = 111_320.0 * math.cos(lat0), 110_574.0
    s = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        s += (x1 * kx) * (y2 * ky) - (x2 * kx) * (y1 * ky)
    return abs(s) / 2.0 / 4046.856


def rings_of(geom: dict | None) -> list | None:
    """GeoJSON Polygon/MultiPolygon -> the ring list landingest expects: the
    LARGEST piece by area (the passes clip to one ring list). Every piece is
    kept separately in `parts_of` so a pass that can read them all does."""
    polys = polygons_of(geom)
    if not polys:
        return None
    return max(polys, key=lambda poly: _ring_acres(poly[0]))


def parts_of(geom: dict | None) -> list | None:
    """All pieces beyond the one in `rings`, or None when there is only one."""
    polys = polygons_of(geom)
    if len(polys) < 2:
        return None
    big = rings_of(geom)
    return [p for p in polys if p is not big]


def merge_parts(a: dict, b: dict) -> dict:
    """Two features carrying one property id -> one parcel: acres summed, the
    centroid weighted by acres, the larger piece's rings kept as `rings` and
    every other piece in `parcel.part_rings`, and any field the pieces disagree
    on recorded rather than silently picked."""
    out = dict(a)
    wa, wb = a.get("parcel.gross_acres") or 0.0, b.get("parcel.gross_acres") or 0.0
    out["parcel.gross_acres"] = round(wa + wb, 5) if (wa or wb) else None
    if a.get("location.lat") is not None and b.get("location.lat") is not None and (wa + wb) > 0:
        out["location.lat"] = (a["location.lat"] * wa + b["location.lat"] * wb) / (wa + wb)
        out["location.lon"] = (a["location.lon"] * wa + b["location.lon"] * wb) / (wa + wb)
    big, small = (a, b) if wa >= wb else (b, a)
    if big.get("rings"):
        out["rings"] = big["rings"]
    parts = list(a.get("parcel.part_rings") or []) + list(b.get("parcel.part_rings") or [])
    if small.get("rings"):
        parts.append(small["rings"])
    if parts:
        out["parcel.part_rings"] = parts
    out["parcel.pieces"] = (a.get("parcel.pieces") or 1) + (b.get("parcel.pieces") or 1)
    # The assessed value is the ACCOUNT's, repeated on every piece (identical on
    # all 43 of Burnet's multi-piece parcels), so it is never added up.
    conflicts = [k for k in ("_owner", "_mail_addr", "ownership.owner_out_of_state", "parcel.land_value")
                 if a.get(k) is not None and b.get(k) is not None and a.get(k) != b.get(k)]
    if conflicts:
        out["parcel.piece_conflicts"] = sorted(set((a.get("parcel.piece_conflicts") or []) + conflicts))
    return out


def from_geojson(path: str, keep_geometry: bool = True):
    with open(path) as fh:
        gj = json.load(fh)
    for f in gj.get("features", []):
        props = f.get("properties") or {}
        apn = apn_of(props)
        if not apn:
            continue
        geom = f.get("geometry")
        rec = convert_record(props, rings_of(geom) if keep_geometry else None)
        if rec:
            parts = parts_of(geom) if keep_geometry else None
            if parts:
                rec["parcel.part_rings"] = parts
                rec["parcel.pieces"] = 1 + len(parts)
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
    since the vendor's own coverage report is a summary.

    A numeric zero counts as ABSENT here. That is not pedantry: reading
    `saleprice` as populated whenever it was non-null reported 76% coverage on a
    field that is 2.7% real, because 36,611 of its values were $0 or $1. A
    coverage number that flatters the data is worse than none."""
    n = len(records) or 1
    keys = ("_owner", "parcel.gross_acres", "location.lat", "rings",
            "ownership.owner_out_of_state", "ownership.owner_is_entity",
            "ownership.tenure_years", "parcel.land_value")

    def filled(r, k):
        v = r.get(k)
        if v is None:
            return False
        # bool is a subclass of int in Python, so a plain numeric test counts
        # False as absent — which would report a 5% fill rate on a field that is
        # 99% populated and merely mostly False. Answering "is the owner
        # out of state?" with "no" IS data.
        if isinstance(v, bool):
            return True
        return not (isinstance(v, (int, float)) and v <= 0)

    return {k: round(100.0 * sum(1 for r in records.values() if filled(r, k)) / n, 1)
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
    # Count collisions rather than letting a dict swallow them. Two parcels
    # sharing an id is a data-quality finding; a shrinking record count with no
    # explanation is how it goes unnoticed.
    records: dict = {}
    collisions = 0
    for apn, rec in rows:
        if apn in records:
            # One district property id on several features is one parcel drawn
            # in pieces, not two parcels. Kept apart under '~n' keys, Burnet's
            # 57338 scored as 1,683 acres when the district records 2,416.6,
            # and a 600-acre ranch in two halves would never reach a 500-acre
            # screen at all. Merged here, every piece kept.
            collisions += 1
            records[apn] = merge_parts(records[apn], rec)
            continue
        records[apn] = rec
    if not records:
        sys.exit("no parcels converted — check the file is a Regrid standard export")
    if collisions:
        print(f"merged {collisions:,} additional piece(s) into parcels drawn as several features")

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
        if k == "ownership.tenure_years" and v > 50:
            flag = "  <- real tenure, replacing the per-county constant"
        if k == "parcel.land_value":
            flag = "  <- ASSESSED land value (landval), not sale price"
        print(f"  {k:<32} {v:>6}%{flag}")

    # The revenue gap is the engine's biggest hole, so report honestly on the one
    # field that touches it instead of letting a high null-coverage number imply
    # it is closed. See ENGINE.md section A.
    print("\nsale price (the revenue gap): reported separately because it is mostly not real")
    print("  Texas is a non-disclosure state and saleprice comes from assessor data,")
    print("  so most non-null entries are $0/$1 administrative transfers, which")
    print("  Regrid's own documentation warns against using as value proxies.")


if __name__ == "__main__":
    main()
