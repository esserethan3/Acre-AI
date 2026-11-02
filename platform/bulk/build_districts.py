#!/usr/bin/env python3
"""
build_districts — every Texas water and utility district as one overlay:

    python3 platform/bulk/build_districts.py

    data/overlays/districts.geojson   2,800-odd polygons across fourteen kinds —
                                      gitignored; the .meta.json is committed

A special-purpose district is a taxing body a parcel can sit inside without any
of it showing on the roll's face, and for land it is rarely neutral. A MUD is
usually how a subdivision paid for its own water, sewer and drainage: the
district issued bonds, the developer was reimbursed, and every lot inside now
carries a district tax on top of the county's, often for thirty years. That is
a cost to a buyer and a signal to a prospector — a district drawn around land
that is still pasture is a subdivision somebody has already financed but not
yet built.

The kinds, and what each one means for a tract inside it:

    Municipal Utility District (MUD)      water, sewer and drainage financed by
                                          district bonds; the classic rooftop
                                          district and the one that most often
                                          precedes a subdivision
    Water Control & Improvement (WCID)    the older general-purpose water body;
                                          irrigation, drainage or retail water
    Fresh Water Supply District (FWSD)    retail water, sometimes sewer
    Special Utility District (SUD)        a non-taxing retail utility, usually
                                          holding a CCN of its own
    Municipal Management District (MMD)   commercial districts inside a city,
                                          funded by assessments
    Drainage / Levee Improvement          flood works; a levee district says
                                          something about the ground it rings
    Irrigation / Water Improvement        agricultural delivery, mostly the
                                          Valley and the Trans-Pecos
    Navigation District                   ports and channels
    River Authority / Regional District   basin-wide bodies (LCRA, Brazos)
    Soil & Water Conservation             advisory, no tax
    Other                                 what TCEQ could not class

Source: TCEQ Water Districts Viewer (iwud/WaterDistricts_PRD), the agency's own
registry of districts it supervises. Public domain.

Two honest limits, both recorded in the sidecar so nobody reads a blank as a no:

    A Public Improvement District (PID) is created by a city or county under
    Local Government Code 372, not by TCEQ, and there is no statewide PID layer.
    A parcel with no district here may still sit in a PID.

    The layer carries identity, kind, acreage and creation date. It does not
    carry the district's tax rate or its outstanding debt: those are filed with
    the Comptroller and the Bond Review Board per district per year, and belong
    to a separate read rather than to a boundary.
"""
from __future__ import annotations
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _get, _write, _feature, OVERLAYS     # noqa: E402
from build_geology import more                                    # noqa: E402

BASE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/iwud/WaterDistricts_PRD/MapServer"
PAGE = 1000
# layer id -> (the words a person reads, a short kind key the pass stamps)
LAYERS = {
    1: ("Drainage District", "drainage"),
    2: ("Fresh Water Supply District", "fwsd"),
    3: ("Irrigation District", "irrigation"),
    4: ("Levee Improvement District", "levee"),
    5: ("Municipal Management District", "mmd"),
    6: ("Municipal Utility District", "mud"),
    7: ("Navigation District", "navigation"),
    8: ("Regional District", "regional"),
    9: ("River Authority", "river_authority"),
    10: ("Soil & Water Conservation District", "soil_water"),
    11: ("Special Utility District", "sud"),
    12: ("Storm Water Control District", "storm_water"),
    13: ("Water Control & Improvement District", "wcid"),
    14: ("Water Improvement District", "wid"),
    15: ("Other", "other"),
}
# the districts that levy on the rooftops inside them and so change what a lot costs
TAXING = {"mud", "wcid", "fwsd", "mmd", "wid", "levee", "drainage", "irrigation", "navigation"}
FIELDS = "NAME,DISTRICT_ID,TYPE,COUNTY,COGO_ACRES,PLAT_ACRES,STATUS,CREATION_DATE"


def _year(v) -> int | None:
    """CREATION_DATE arrives as epoch milliseconds; only the year is worth keeping."""
    try:
        from datetime import datetime, timezone
        return datetime.fromtimestamp(float(v) / 1000.0, tz=timezone.utc).year
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def build() -> None:
    feats, counts, dropped = [], {}, {}
    for lid, (label, kind) in sorted(LAYERS.items()):
        offset, got_here, lost = 0, 0, 0
        while True:
            d = _get(f"{BASE}/{lid}/query", {"where": "1=1", "outFields": FIELDS, "outSR": "4326", "f": "geojson",
                                             "maxAllowableOffset": "0.0002", "orderByFields": "OBJECTID",
                                             "resultRecordCount": PAGE, "resultOffset": offset}, timeout=300)
            got = d.get("features")
            if got is None:
                raise SystemExit(f"districts: layer {lid} gave no features at offset {offset} — {str(d)[:120]}")
            for f in got:
                p = f.get("properties") or {}
                acres = p.get("COGO_ACRES") or p.get("PLAT_ACRES")
                ff = _feature(f.get("geometry"), {
                    "KIND": kind, "LABEL": label, "NAME": (p.get("NAME") or "").strip() or None,
                    "DISTRICT_ID": (p.get("DISTRICT_ID") or "").strip() or None,
                    "COUNTY": (p.get("COUNTY") or "").strip() or None,
                    "STATUS": (p.get("STATUS") or "").strip() or None,
                    "ACRES": round(float(acres), 1) if acres not in (None, "") else None,
                    "CREATED": _year(p.get("CREATION_DATE")),
                    "TAXING": kind in TAXING}, 25.0)
                if ff:
                    feats.append(ff)
                    got_here += 1
                else:
                    lost += 1          # a ring the service returned that will not close as a polygon
            print(f"  {label:<38} {got_here:>5,}", end="\r", flush=True)
            if not more(d, got):
                break
            offset += len(got)
        counts[label] = got_here
        if lost:
            dropped[label] = lost
        print(f"  {label:<38} {got_here:>5,}" + (f"   ({lost} unusable)" if lost else ""))
    _write(os.path.join(OVERLAYS, "districts.geojson"), feats, {
        "source": "TCEQ Water Districts Viewer (iwud/WaterDistricts_PRD) — the agency's registry of the districts it "
                  "supervises, fourteen kinds. Public domain.",
        "layer": BASE, "simplified_m": 25, "counts": counts, "districts": len(feats),
        "dropped": dropped, "dropped_total": sum(dropped.values()),
        "fields": {"KIND": "mud / wcid / fwsd / sud / mmd / drainage / levee / irrigation / navigation / river_authority / "
                           "regional / soil_water / storm_water / wid / other",
                   "LABEL": "the kind in words", "NAME": "district name", "DISTRICT_ID": "TCEQ district number",
                   "COUNTY": "county of record (a district may cross a line)", "STATUS": "active / inactive as TCEQ has it",
                   "ACRES": "district acreage as surveyed or platted", "CREATED": "year the district was created",
                   "TAXING": "true where the kind levies on the property inside it"},
        "note": "A Public Improvement District is created by a city or county under Local Government Code 372, not by "
                "TCEQ, and has no statewide layer: a parcel with no district here may still sit in a PID. The layer "
                "carries identity, kind, acreage and creation year only — a district's tax rate and outstanding debt "
                "are filed per district per year with the Comptroller and the Bond Review Board, and are a separate "
                "read rather than a property of a boundary."
                + (f" {sum(dropped.values())} of the service's polygons would not close as geometry and were left out; "
                   "they are counted in `dropped` by kind rather than dropped quietly." if dropped else "")})


if __name__ == "__main__":
    print("TCEQ water districts → Texas overlay")
    build()
