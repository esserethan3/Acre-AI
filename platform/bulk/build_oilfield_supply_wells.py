"""TWDB's drillers' reports filed for oilfield use — Rig Supply and Fracking Supply — statewide, with what each report
states and nothing about who owns the well → data/water/oilfield_supply_wells.json.gz.

    python3 platform/bulk/build_oilfield_supply_wells.py

WHY A STORE OF ITS OWN. Every well a Texas driller reports carries a ProposedUse. Two of the values are oilfield
water: "Rig Supply" (water for a drilling rig) and "Fracking Supply" (water for hydraulic fracturing). Both sit inside
TwdbWellConnector.SUPPLY_USES with domestic, irrigation, stock and the rest, so the wells pass counts them as supply
wells and no line ever says "oilfield supply". SUPPLY_USES stays as it is — changing it changes the stamped value in
every county already run — and this store answers the oilfield question beside it, read at render time
(platform/etl/oilfieldsupply.py).

WHAT IS KEPT, per report: the tracking number (the key the SDR technical store, data/water/sdr_tech, uses for depth to
water while drilling, yield tests and strata), the use, the county the report names, the coordinates TWDB maps, the
completion date, the borehole depth, and whether a plugging report exists. WellOwner, WellStreet, WellCity and
WellZipCode are never requested (build_wells.py's rule). Beside the reports, the districts' own registers
(data/water/district_well_registers.json.gz, already held) are rolled up: the wells each district lists under an
oilfield use, by county and by the district's own word for the use, as counts only, with the rows a district flags
Confidential under an oilfield use counted apart (Middle Pecos: its roll-up's confidential_by_use).

WHAT A RECORD IS NOT. A driller's report says someone drilled for that use on that date. It is not a well producing
today, a sale, a contract, or water available to any parcel; a report that names Rig Supply is evidence of where
oilfield water was sought, not of where it can be had. The digitised record effectively begins in 2000, so the absence
of a report is not the absence of a well.

Source: TWDB Submitted Driller's Reports, Public/WellReports (public domain).
"""
from __future__ import annotations

import gzip
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from positions import keep  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)
import restpull                                                            # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "oilfield_supply_wells.json.gz")
REGISTERS = os.path.join(ROOT, "data", "water", "district_well_registers.json.gz")
LAYER = "https://services.twdb.texas.gov/arcgis/rest/services/Public/WellReports/MapServer/0"
USES = {"Rig Supply": "rig", "Fracking Supply": "frac"}
FIELDS = ["ObjectId", "WellReportTrackingNumber", "ProposedUse", "County", "LatitudeDD", "LongitudeDD",
          "DateOfWellCompletion", "BoreholeDepthFt", "PluggingReportTrackingNumber"]
WITHHELD = ["WellOwner", "WellStreet", "WellCity", "WellZipCode"]
# A district register's own word for an oilfield use. Word boundaries matter: "Environmental Soil Boring" holds "oil".
_RIG = re.compile(r"\brig\b", re.I)
_FRAC = re.compile(r"frac", re.I)
_OILGAS = re.compile(r"\b(oil|gas)\b", re.I)
# Water for a waterflood, the secondary recovery of oil: Sandy Land's "Water Flooding" (nine Yoakum County wells). A bare
# "Injection" or "Mining" is not read as oilfield: an injection well or a mine can be many things, and the label does not say.
_FLOOD = re.compile(r"\bwater\s*-?\s*flood", re.I)


def county_key(name) -> str:
    """Letters only, lower case: the registers spell one county two ways ("De Witt", "DeWitt") and the reports a third
    could; the key folds spacing and punctuation and nothing else."""
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def register_kind(label: str) -> str | None:
    """'rig', 'frac' or 'oil and gas' for a register's use label; None for anything else."""
    s = str(label or "")
    if _RIG.search(s):
        return "rig"
    if _FRAC.search(s):
        return "frac"
    if _OILGAS.search(s) or _FLOOD.search(s):
        return "oil and gas"
    return None


def _day(ms) -> str | None:
    if ms in (None, ""):
        return None
    try:
        return datetime.fromtimestamp(float(ms) / 1000, tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def record(a: dict) -> list | None:
    """[tracking, use, lat, lon, county, completed, depth_ft, plugged] from one feature's attributes, or None."""
    use = USES.get(a.get("ProposedUse") or "")
    tn = str(a.get("WellReportTrackingNumber") or "").strip()
    try:
        lat, lon = float(a["LatitudeDD"]), float(a["LongitudeDD"])
    except (KeyError, TypeError, ValueError):
        lat = lon = None
    if not use or not tn:
        return None
    if lat is not None and lon is not None and not (25.0 < lat < 37.0 and -107.0 < lon < -93.0):   # off the state
        lat = lon = None
    depth = a.get("BoreholeDepthFt")
    depth = float(depth) if isinstance(depth, (int, float)) and depth > 0 else None
    return [tn, use, keep(lat), keep(lon),
            str(a.get("County") or "").strip() or None, _day(a.get("DateOfWellCompletion")),
            round(depth, 1) if depth is not None else None, 1 if str(a.get("PluggingReportTrackingNumber") or "").strip() else 0]


def registers(path: str = REGISTERS) -> dict:
    """{county: {district: {kind: n, "labels": {label: n}}}} from the held registers' county roll-ups (counts only)."""
    out: dict = defaultdict(dict)
    if not os.path.exists(path):
        return {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    for r in d.get("rollups") or []:
        if r.get("scope") != "county" or r.get("kind") != "register":
            continue
        row = {}
        for label, n in (r.get("by_use") or {}).items():
            k = register_kind(label)
            if k and n:
                row[k] = row.get(k, 0) + int(n)
                row.setdefault("labels", {})[label] = int(n)
        # Rows a district flags Confidential are counted by use in the roll-up and never carried; the oilfield ones are
        # kept apart here, by the district's own word, so the line can say they exist without adding them to the rows.
        for label, n in (r.get("confidential_by_use") or {}).items():
            if register_kind(label) and n:
                row.setdefault("confidential", {})[label] = int(n)
        if row:
            out[str(r.get("name"))][r["district"]] = {**row, "register_wells": int(r.get("wells") or 0)}
    return dict(out)


def build(out_path: str = OUT) -> dict:
    where = "ProposedUse IN ('Rig Supply','Fracking Supply')"
    feats, sha, n = restpull.complete(LAYER, {"where": where, "outFields": ",".join(FIELDS), "returnGeometry": "false"},
                                      page=2000, order="ObjectId")
    rows = [x for x in (record(f.get("attributes") or {}) for f in feats) if x]
    rows.sort(key=lambda x: (x[4] or "", x[5] or "", x[0]))
    by_use = Counter(x[1] for x in rows)
    by_county: dict = defaultdict(Counter)
    by_year: dict = defaultdict(Counter)
    for x in rows:
        by_county[x[4] or "(not stated)"][x[1]] += 1
        if x[5]:
            by_year[x[5][:4]][x[1]] += 1
    depths = {u: [x[6] for x in rows if x[1] == u and x[6]] for u in ("rig", "frac")}
    # one county, one key: a register's spelling is folded onto the reports' spelling where the reports name the county
    spelled = {county_key(c): c for c in by_county}
    regs: dict = {}
    for c, by in registers().items():
        regs.setdefault(spelled.get(county_key(c), c), {}).update(by)
    meta = {
        "version": "oilfield-supply-wells-1",
        "source": "TWDB Submitted Driller's Reports — Public/WellReports, ProposedUse 'Rig Supply' and 'Fracking Supply'",
        "source_url": LAYER,
        "where": where,
        "retrieved": date.today().isoformat(),
        "pull_sha256": sha,
        "layer_count": n,
        "reports": len(rows),
        "uses": {"rig": "Rig Supply", "frac": "Fracking Supply"},
        "counts": {"rig": by_use.get("rig", 0), "frac": by_use.get("frac", 0),
                   "plugged": sum(x[7] for x in rows), "located": sum(1 for x in rows if x[2] is not None),
                   "dated": sum(1 for x in rows if x[5]), "with_depth": sum(1 for x in rows if x[6])},
        "median_depth_ft": {u: round(statistics.median(v), 1) if v else None for u, v in depths.items()},
        "by_county": {c: dict(v) for c, v in sorted(by_county.items())},
        "by_year": {y: dict(v) for y, v in sorted(by_year.items())},
        "layout": "wells: [tracking number, use ('rig' | 'frac'), lat, lon, county, completed (YYYY-MM-DD), "
                  "borehole depth ft, plugging report on file (1 | 0)]",
        "withheld": WITHHELD,
        "registers": dict(sorted(regs.items())),
        "registers_note": ("the districts' own registers (district_well_registers.json.gz, county roll-ups), the wells "
                           "each lists under an oilfield use in the district's own word, counted by county; no row, "
                           "id or owner is carried"),
        "is_not": ("a driller's report says someone drilled for that use on that date: not a well producing today, a "
                   "sale, a contract, or water available to any parcel"),
        "coverage_floor": ("the digitised record effectively begins in 2000 (wells.meta.json's decade histogram), so the "
                           "absence of a report is not the absence of a well"),
    }
    store = {"meta": meta, "wells": rows}
    mb = restpull.write(out_path, store)
    print(f"{len(rows):,} reports ({by_use.get('rig', 0):,} rig supply, {by_use.get('frac', 0):,} fracking supply) in "
          f"{len(by_county)} counties; {meta['counts']['plugged']:,} with a plugging report; "
          f"{len(meta['registers'])} counties in the districts' registers → {os.path.relpath(out_path, ROOT)} ({mb:.1f} MB)")
    return store


if __name__ == "__main__":
    build()
