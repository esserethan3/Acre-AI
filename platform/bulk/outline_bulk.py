#!/usr/bin/env python3
"""
outline_bulk — measure a list of parcels on their own outlines (the portal's
geometry module) and stamp what the county-wide passes could not see.

    python3 platform/bulk/outline_bulk.py --county Burnet --apns data/inventory/burnet_candidate_apns.txt \
        [--cache-dir cad_local/outline_measure] [--measure] [--dry-run]

--measure runs platform/portal/geometry.measure on every polygon piece of each
listed parcel (10 m 3DEP, FEMA NFHL, RRC pipelines and the mapped road
centrelines, fetched for the outline) and caches one JSON summary per parcel in
--cache-dir; without it the cached summaries are stamped as they are. It is
slow — minutes a parcel on a large ranch — so it is for a shortlist (the
county's 500-acre candidates), not a county.

STAMPED, and why each is safe to stamp:

    parcel.outline_gross_acres             the outline's own area, all pieces
    parcel.outline_net_developable_acres   gross less floodway, 1% floodplain,
                                           ground over 15% (10 m), pipeline
                                           easements and wetlands where mapped
    parcel.outline_slope_mean_pct          10 m mean slope: a cross-check on the
                                           30 m zonal slope the engine reads;
                                           not an engine input
    parcel.outline_frontage_m              metres of boundary within 20 m of a
                                           mapped centreline
    parcel.outline_unmeasured              the layers the host did not have
    parcel.outline_measured                the date
    parcel.road_frontage_ft                ONLY when the outline frontage is > 0.
                                           A zero is not written: frontage_bulk
                                           measured that a zero is mostly a road
                                           layer that lacks the street, not a
                                           landlocked tract, so it stays unknown
    parcel.sfha_fraction / parcel.floodway_fraction / parcel.flood_zones_checked / parcel.sfha_source
                                           ONLY where the record has no FEMA
                                           reading and the outline found NFHL
                                           panels: the county pass left these
                                           parcels "unmapped" while FEMA maps
                                           them. Where both exist the county
                                           pass's value stands (one method
                                           county-wide) and the outline's is
                                           kept as the cross-check.

Not stamped: wetlands and transmission where the host lacks the layer (the
summary's `unmeasured` list says so and the stamp keeps it).
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "platform", "portal"), os.path.dirname(os.path.abspath(__file__))):
    sys.path.insert(0, _p)
import cadio                                                       # noqa: E402
from landingest import outline_pieces                              # noqa: E402

M_TO_FT = 3.28084


def measure(county: str, apns: list, cache_dir: str, path: str) -> int:
    import geometry as G
    os.makedirs(cache_dir, exist_ok=True)
    data = cadio.load(path)
    done = 0
    for apn in apns:
        dest = os.path.join(cache_dir, f"{apn}.json")
        if os.path.exists(dest):
            continue
        r = data.get(apn)
        if not isinstance(r, dict) or not r.get("rings"):
            json.dump({"apn": apn, "why_none": "no polygon"}, open(dest, "w")); continue
        res = []
        for k, rings in enumerate(outline_pieces(r)):
            try:
                g = G.measure(county, f"{apn}#{k}", rec={"parcel.gross_acres": None}, o={"rings": rings},
                              root=os.path.join(cache_dir, ".cache"))
                res.append(G.summary(g) if g and not g.get("why_none") else {"why_none": (g or {}).get("why_none", "no answer")})
            except Exception as e:                                  # noqa: BLE001 — recorded per piece
                res.append({"why_none": f"{type(e).__name__}: {e}"})
        json.dump({"apn": apn, "pieces": res, "measured": time.strftime("%Y-%m-%d")}, open(dest, "w"), default=str)
        done += 1
        print(done, apn, [p.get("net_developable_acres") for p in res], flush=True)
    return done


def fields_from(summary: dict, rec: dict) -> dict:
    """The stamp for one parcel from its cached summary (pure; tested)."""
    ok = [p for p in summary.get("pieces") or [] if not p.get("why_none")]
    if not ok:
        return {}
    gross = sum(p.get("gross_acres") or 0 for p in ok)
    def cons(key):
        return sum(next((c.get("acres") or 0 for c in p.get("constraints") or [] if c.get("key") == key), 0) for p in ok)
    cells = sum((p.get("slope") or {}).get("cells") or 0 for p in ok)
    slope = (sum(((p.get("slope") or {}).get("mean_pct") or 0) * ((p.get("slope") or {}).get("cells") or 0) for p in ok) / cells) if cells else None
    front = sum(p.get("frontage_m") or 0 for p in ok)
    panels = sum(p.get("flood_panels") or 0 for p in ok)
    out = {"parcel.outline_gross_acres": round(gross, 2),
           "parcel.outline_net_developable_acres": round(sum(p.get("net_developable_acres") or 0 for p in ok), 2),
           "parcel.outline_slope_mean_pct": None if slope is None else round(slope, 2),
           "parcel.outline_frontage_m": round(front),
           "parcel.outline_unmeasured": sorted({u for p in ok for u in p.get("unmeasured") or []}) or None,
           "parcel.outline_measured": summary.get("measured")}
    if front > 0 and not rec.get("parcel.road_frontage_ft"):
        out["parcel.road_frontage_ft"] = round(front * M_TO_FT)
    if rec.get("parcel.sfha_fraction") is None and panels > 0 and gross > 0:
        out["parcel.sfha_fraction"] = round(cons("sfha") / gross, 4)
        out["parcel.floodway_fraction"] = round(cons("floodway") / gross, 4)
        out["parcel.flood_zones_checked"] = True
        out["parcel.sfha_source"] = f"FEMA NFHL on the parcel outline ({panels} panel(s), outline_bulk {summary.get('measured')})"
    return {k: v for k, v in out.items() if v is not None}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--county", required=True); ap.add_argument("--apns", required=True)
    ap.add_argument("--cache-dir", default=os.path.join(ROOT, "cad_local", "outline_measure"))
    ap.add_argument("--cad", help="county file (default cad_local/<County>.json)")
    ap.add_argument("--measure", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    path = a.cad or os.path.join(ROOT, "cad_local", f"{a.county}.json")
    apns = open(a.apns).read().split()
    if a.measure:
        print(f"measured {measure(a.county, apns, a.cache_dir, path)} new parcel(s)")
    st = cadio.stamp_of(path)
    data = cadio.load(path)
    updates, front, flood, missing = {}, 0, 0, []
    for apn in apns:
        f = os.path.join(a.cache_dir, f"{apn}.json")
        if not os.path.exists(f) or not isinstance(data.get(apn), dict):
            missing.append(apn); continue
        u = fields_from(json.load(open(f)), data[apn])
        if u:
            updates[apn] = u
            front += "parcel.road_frontage_ft" in u
            flood += "parcel.sfha_source" in u
    print(f"{len(updates)} of {len(apns)} stamped; frontage written on {front} (zeros left unknown); "
          f"FEMA floodplain written on {flood} the county pass had left unmapped; not measured: {len(missing)} {missing[:10]}")
    if not a.dry_run and updates:
        cadio.stamp(path, updates, st)


if __name__ == "__main__":
    main()
