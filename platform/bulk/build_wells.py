#!/usr/bin/env python3
"""
build_wells — every well Texas has a driller's report for, and which of them
have been plugged.

    python3 platform/bulk/build_wells.py              # statewide, both tables
    python3 platform/bulk/build_wells.py --county Brazos

    data/wells/wells.json          one record per well report — gitignored
    data/wells/wells.meta.json     counts, date range and the caveats — committed

WHY BOTH TABLES. The Texas Water Development Board publishes drillers' reports
in two services. A well report says a well was drilled; a plugging report says
a well was sealed. A well report carries the tracking number of its plugging
report when one exists, so most of the join is already done — but plugging
reports outnumber the wells that point at them, because a well plugged long
before its own report was digitised still generates a plugging record. Both are
pulled, and the plugging reports that match no well report are counted rather
than dropped.

WHAT A RECORD MEANS, AND WHAT IT DOES NOT. A driller's report is evidence that
somebody drilled, at a stated depth, for a stated use, on a stated date. It is
NOT proof that a well exists on the ground today, that it still produces, or
that it is usable: a well can fail, silt up, be abandoned without a plugging
report, or be replaced. Conversely, absence of a report is not absence of a
well, and this is the limit that matters most: the digitised record effectively
begins in 2000. Statewide, 229 of 680,431 dated reports predate it — three
hundredths of one per cent — so a tract drilled in 1978, which is most of rural
Texas, is simply not here. Read a hit as evidence and a blank as silence. The
meta file writes the decade histogram so that claim can be checked rather than
taken on trust. The status this builder writes is a status OF THE PAPER:

    plugged      a plugging report exists for this well
    reported     a well report exists and no plugging report does
    plugged_only a plugging report with no matching well report

WHAT IS DELIBERATELY NOT PULLED. Both services carry WellOwner, WellStreet,
WellCity and WellZipCode. None of them is requested, stored or written. A well
is located by its coordinate, its depth and its use; who owns it is not this
platform's business and never enters the index.

Source: TWDB Submitted Driller's Reports, Public/WellReports and
Public/PluggingReports. Public domain.
"""
from __future__ import annotations
import argparse, json, os, sys, time
from datetime import date, datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _get                                  # noqa: E402
from counties import ROSTER                                        # noqa: E402

OUT = os.path.join(ROOT, "data", "wells")
BASE = "https://services.twdb.texas.gov/arcgis/rest/services/Public"
PAGE = 2000
# every field EXCEPT WellOwner, WellStreet, WellCity, WellZipCode — see the docstring
WELL_FIELDS = ("WellReportTrackingNumber,WellType,ProposedUse,County,DateOfWellCompletion,"
               "BoreholeDepthFt,InjuriousWaterQuality,PluggingReportTrackingNumber,LocationError")
PLUG_FIELDS = ("PluggingReportTrackingNumber,WellType,County,DateOfWellPlugging,BoreholeDepthFt,"
               "WellReportTrackingNumber,LocationError")


def _day(ms) -> str | None:
    """TWDB dates arrive as epoch milliseconds."""
    try:
        return datetime.fromtimestamp(float(ms) / 1000.0, tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def _pull(service: str, fields: str, county: str | None) -> list:
    where = f"County='{county}'" if county else "1=1"
    out, offset = [], 0
    while True:
        d = _get(f"{BASE}/{service}/MapServer/0/query",
                 {"where": where, "outFields": fields, "outSR": "4326", "f": "json",
                  "returnGeometry": "true", "orderByFields": "ObjectId",
                  "resultRecordCount": PAGE, "resultOffset": offset}, timeout=180)
        got = d.get("features")
        if got is None:
            raise SystemExit(f"{service}: no features at offset {offset} — {str(d)[:140]}")
        out.extend(got)
        print(f"    {service} {len(out):,}", end="\r", flush=True)
        if len(got) < PAGE or not d.get("exceededTransferLimit"):
            break
        offset += len(got)
    return out


def build(county: str | None = None) -> dict:
    os.makedirs(OUT, exist_ok=True)
    counties = [county] if county else sorted(ROSTER)
    wells: dict = {}
    plugs: dict = {}
    for i, c in enumerate(counties, 1):
        print(f"  [{i}/{len(counties)}] {c}")
        for f in _pull("WellReports", WELL_FIELDS, c):
            a, g = f.get("attributes") or {}, f.get("geometry") or {}
            tn = (a.get("WellReportTrackingNumber") or "").strip()
            if not tn or g.get("x") is None:
                continue
            wells[tn] = {"lon": round(g["x"], 6), "lat": round(g["y"], 6), "county": c,
                         "kind": (a.get("WellType") or "").strip() or None,
                         "use": (a.get("ProposedUse") or "").strip() or None,
                         "depth_ft": a.get("BoreholeDepthFt"),
                         "completed": _day(a.get("DateOfWellCompletion")),
                         "injurious": (a.get("InjuriousWaterQuality") or "").strip() or None,
                         "plug_tn": (a.get("PluggingReportTrackingNumber") or "").strip() or None,
                         "loc_error": a.get("LocationError")}
        for f in _pull("PluggingReports", PLUG_FIELDS, c):
            a, g = f.get("attributes") or {}, f.get("geometry") or {}
            tn = (a.get("PluggingReportTrackingNumber") or "").strip()
            if not tn or g.get("x") is None:
                continue
            plugs[tn] = {"lon": round(g["x"], 6), "lat": round(g["y"], 6), "county": c,
                         "kind": (a.get("WellType") or "").strip() or None,
                         "depth_ft": a.get("BoreholeDepthFt"),
                         "plugged": _day(a.get("DateOfWellPlugging")),
                         "well_tn": (a.get("WellReportTrackingNumber") or "").strip() or None,
                         "loc_error": a.get("LocationError")}
    # status: the well report's own plug pointer first, then the plugging report's back-pointer
    plugged_by_well = {p["well_tn"] for p in plugs.values() if p.get("well_tn")}
    recs, counts = [], {"reported": 0, "plugged": 0, "plugged_only": 0}
    for tn, w in wells.items():
        st = "plugged" if (w["plug_tn"] or tn in plugged_by_well) else "reported"
        counts[st] += 1
        pl = plugs.get(w["plug_tn"] or "")
        recs.append({"tn": tn, "status": st, "plugged_on": (pl or {}).get("plugged"),
                     **{k: v for k, v in w.items() if k != "plug_tn"}})
    seen = {w["plug_tn"] for w in wells.values() if w["plug_tn"]} | set()
    for tn, p in plugs.items():
        if tn in seen or (p.get("well_tn") and p["well_tn"] in wells):
            continue
        counts["plugged_only"] += 1
        recs.append({"tn": tn, "status": "plugged_only", "plugged_on": p["plugged"], "lon": p["lon"],
                     "lat": p["lat"], "county": p["county"], "kind": p["kind"], "use": None,
                     "depth_ft": p["depth_ft"], "completed": None, "injurious": None,
                     "loc_error": p["loc_error"]})
    days = [r["completed"] for r in recs if r.get("completed")]
    # the decade histogram is written so the coverage claim below evidences
    # itself rather than asking to be believed
    decades: dict = {}
    for c in days:
        decades[c[:3] + "0s"] = decades.get(c[:3] + "0s", 0) + 1
    pre2000 = sum(v for k, v in decades.items() if k < "2000s")
    meta = {"wells": len(recs), "counts": counts,
            "completion_range": [min(days), max(days)] if days else None,
            "completions_by_decade": dict(sorted(decades.items())),
            "dated": len(days), "undated": len(recs) - len(days),
            "before_2000": pre2000,
            "before_2000_pct": round(100.0 * pre2000 / max(len(days), 1), 3),
            "built": date.today().isoformat(),
            "source": "TWDB Submitted Driller's Reports — Public/WellReports and Public/PluggingReports. Public domain.",
            "source_url": BASE + "/WellReports/MapServer/0",
            "status_values": {"reported": "a well report exists and no plugging report does",
                              "plugged": "a plugging report exists for this well",
                              "plugged_only": "a plugging report with no matching well report"},
            "withheld": ["WellOwner", "WellStreet", "WellCity", "WellZipCode"],
            "note": "A driller's report is evidence that somebody drilled at a stated depth for a stated use on a "
                    "stated date. It is NOT proof that a well exists on the ground today, still produces, or is "
                    "usable. The status is a status of the paper, not of the pump. "
                    "THE COVERAGE FLOOR IS THE THING TO READ FIRST: see completions_by_decade. The digitised record "
                    "effectively begins in 2000 — the handful of earlier reports are a rounding error against the "
                    "whole — so the absence of a report is emphatically NOT the absence of a well. Most of rural "
                    "Texas was drilled before this record starts. Read a hit as evidence and a blank as silence. "
                    "Undated records are the plugging reports that match no well report; they carry a plugging date "
                    "instead. Owner names and addresses are carried by both services and are deliberately never "
                    "requested or stored."}
    with open(os.path.join(OUT, "wells.json"), "w", encoding="utf-8") as fh:
        json.dump(recs, fh)
    with open(os.path.join(OUT, "wells.meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1, sort_keys=True)
    print(f"\n  wells.json  {len(recs):,} records  "
          f"({counts['reported']:,} reported, {counts['plugged']:,} plugged, {counts['plugged_only']:,} plugged only)")
    return meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    a = ap.parse_args()
    t0 = time.time()
    m = build(a.county)
    print(f"  completion dates {m['completion_range']}  ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    main()
