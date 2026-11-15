#!/usr/bin/env python3
"""
overlay_bulk — write WHERE each parcel sits into cad_local, once.

    python3 platform/bulk/overlay_bulk.py --county Travis

The jurisdiction overlays answer questions the county gates key on: is this
parcel over the Trinity or Edwards aquifer (Travis's 5-acre well floor), inside
the Edwards recharge zone (the Hays and Medina lot rules), inside a PGMA. Those
answers were being recomputed from the polygons on every pass that wanted them.

That is expensive in a way that matters. Measured: 3.9 ms per aquifer lookup —
134 polygons carrying 1.9 MB of rings, so the bbox pre-filter passes and the
full point-in-polygon runs against very large geometry. Across Travis's 380,870
parcels and two layers that is roughly fifty minutes, paid again every single
time the scored map is rebuilt.

Every other measurement in this pipeline is taken once and stored — flood share,
slope, road distance, frontage, boundaries. Jurisdiction was the odd one out, and
only because it started life as a per-parcel connector call. So: same shape as
the rest. Measure once into cad_local, and the consumers read a field.

MEMOISED BY CELL, and the cell size is the accuracy claim. Aquifer and recharge
boundaries are regional features whose edges are drawn at map scales far coarser
than a parcel; two points 30 m apart are on the same side of one except in the
vanishingly rare case of a boundary threading between them. The grid is 0.0003
degrees — about 33 m — which is finer than the smallest parcel in the set and
collapses a dense county's lookups by orders of magnitude. Parcels are stored
with the answer for their own cell, never interpolated.
"""

from __future__ import annotations
import argparse, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

from landoverlay import Overlays                                  # noqa: E402

CELL = 0.0003            # ~33 m; finer than the smallest parcel in the set

# The stored fields, and the layer + predicate each is derived from. Kept here
# rather than in each consumer so that "what does over_trinity_or_edwards mean"
# has exactly one answer. The aquifer question is the AQUIFER polygon, not the
# Edwards recharge zone standing in for it — using the zone as a stand-in once
# published 2,551 Travis leads as gate-clear on land the county blocks.
FIELDS = {
    "parcel.over_trinity_or_edwards": (
        "aquifers",
        lambda hs: any("TRINITY" in str(h.get("AQ_NAME") or "").upper()
                       or "EDWARDS" in str(h.get("AQ_NAME") or "").upper() for h in hs)),
    "parcel.over_edwards_recharge": (
        "edwards_zones",
        lambda hs: any("Recharge" in str(h.get("TYPE") or "") for h in hs)),
    "parcel.in_pgma": (
        "pgma",
        lambda hs: bool(hs)),
    # ENERGY fields. over_trinity_or_edwards answers a landscore question —
    # Travis's 5-acre well floor — and is deliberately narrow. Product #2 asks
    # a different one: is there frac supply here, and who regulates pumping it.
    # Ogallala, Pecos Valley, Carrizo and Gulf Coast are all major aquifers and
    # all read FALSE on the narrow predicate, which covers most of the Permian,
    # the Eagle Ford and the Haynesville. Naming them instead of collapsing to
    # a boolean also keeps the two questions from borrowing each other's answer.
    "parcel.aquifers": (
        "aquifers",
        lambda hs: sorted({str(h.get("AQ_NAME")).replace("_", " ").title()
                           for h in hs if h.get("AQ_NAME")}) or None),
    # "NONE" is a MEASURED absence — outside every district boundary, pumping
    # is unregulated — and must not read the same as the field never being
    # written. score_water pays out for one and declines to score the other.
    "parcel.gcd": (
        "gcd",
        lambda hs: next((str(h["DISTNAME"]).title() for h in hs if h.get("DISTNAME")),
                        "NONE")),
    # every district at the point, where parcel.gcd keeps the first: [] outside them all
    "parcel.gcds": (
        "gcd",
        lambda hs: sorted({str(h["DISTNAME"]).title() for h in hs if h.get("DISTNAME")})),
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--refresh", action="store_true",
                    help="recompute parcels that already carry the fields")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    ov = Overlays()
    have = set(ov.layer_names())
    fields = {k: v for k, v in FIELDS.items() if v[0] in have}
    missing = sorted({v[0] for v in FIELDS.values()} - have)
    if missing:
        # Loud, because a gate that keys on a missing layer does not fail — it
        # silently stops firing, which is how Travis's aquifer floor was off
        # for every parcel the bulk scorer had ever seen.
        print(f"  !! overlay layer(s) unavailable: {', '.join(missing)} — "
              f"the gates keying on them CANNOT FIRE")
    if not fields:
        raise SystemExit("no usable overlay layers")

    path = os.path.join(args.cad_dir, f"{args.county}.json")
    data, _stamp = cadio.read(path)

    memo: dict[tuple, dict] = {}
    n = hits = 0
    for rec in data.values():
        if not isinstance(rec, dict):
            continue
        lat, lon = rec.get("location.lat"), rec.get("location.lon")
        if lat is None or lon is None:
            continue
        if not args.refresh and all(f in rec for f in fields):
            continue
        key = (round(lat / CELL), round(lon / CELL))
        ans = memo.get(key)
        if ans is None:
            ans = {f: pred(ov.hits(lat, lon, layer))
                   for f, (layer, pred) in fields.items()}
            memo[key] = ans
        else:
            hits += 1
        rec.update(ans)
        n += 1

    cadio.write(path, data, _stamp)
    print(f"{args.county}: {n:,} parcels located "
          f"({len(memo):,} distinct cells, {hits:,} memo hits — "
          f"{hits / max(n, 1):.0%} of lookups avoided)")
    for f in fields:
        vals = [r.get(f) for r in data.values() if isinstance(r, dict) and f in r]
        if f == "parcel.gcd":
            inside = sum(1 for v in vals if v and v != "NONE")
            print(f"  {f:38s} in a district {inside:,} / {len(vals):,}")
        elif f == "parcel.gcds":
            inside = sum(1 for v in vals if v)
            print(f"  {f:38s} in a district {inside:,} / {len(vals):,}")
        elif f == "parcel.aquifers":
            named = sum(1 for v in vals if v)
            print(f"  {f:38s} over an aquifer {named:,} / {len(vals):,}")
        else:
            print(f"  {f:38s} true on {sum(1 for v in vals if v):,}")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
