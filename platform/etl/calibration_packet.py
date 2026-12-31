#!/usr/bin/env python3
"""
Build a BLIND calibration packet — real parcels, facts only, no engine score.

    cd platform
    python3 etl/calibration_packet.py --county Burnet --n 10 \
        --raw /home/user/burnet_regrid/tx_burnet.json

Writes two files:
    contacts/<County>_calibration_packet.md   -> give this to the broker
    contacts/<County>_calibration_key.json    -> keep this; the engine's answers

WHY THIS EXISTS

landbacktest.py runs 21 self-consistency checks and they all pass. That proves
the engine is COHERENT — steeper ground scores worse, a moratorium beats well
evidence, an unknown widens the band. It cannot prove the engine is RIGHT. An
engine that is confidently wrong in a consistent direction passes all 21.

The calibration half answers the only question that matters for underwriting:
when the engine says 62 with a band of 50-77, does reality land inside 50-77?
Band coverage, not mean error, is the metric. High error with high coverage is
an honest engine saying it is unsure. LOW COVERAGE IS A LYING BAND, and that is
what gets someone to bid on a number tighter than the evidence supports.

THREE DESIGN RULES, each of which the obvious approach gets wrong:

  BLIND. No score, band, or sub-score appears in the broker's document. Show a
  human your answer and you will get your answer back. The key is written to a
  separate file.

  BUCKETS, NOT 0-100. The scaffold's Reference.human_score wants a number no
  broker actually thinks in. Ask one to score a tract 0-100 and you get an
  invention, and then you have calibrated against noise. Brokers sort reliably:
  chase / look / pass / not touch. Sorting is also the better test, because
  what matters is whether the engine ORDERS parcels the way someone who knows
  the ground would.

  SHUFFLED. Parcels are emitted in seeded-random order, so packet position
  carries no signal about rank. Present them best-first and you have taught the
  broker the answer.

Only parcels large enough to be a real land deal are included: a quarter-acre
lot is not something a broker forms a view on, and 7,683 of Burnet's parcels
are under an acre.
"""

from __future__ import annotations
import os, sys, json, random, argparse


def _cad_load(path):
    """County files may be gzipped at rest (platform/bulk/cadio); sniff, never assume."""
    import importlib.util as _ilu, os as _os
    _spec = _ilu.spec_from_file_location(
        "cadio", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "bulk", "cadio.py"))
    assert _spec is not None and _spec.loader is not None
    _m = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_m)
    return _m.load(path)

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

BUCKETS = ["CHASE  — I'd go after this",
           "LOOK   — worth a drive",
           "PASS   — not for me",
           "NO     — wouldn't touch it"]


def water_sentence(strategy: str | None, county: dict, stage: str | None) -> str:
    if strategy == "public_water_ccn":
        return "On a public water utility (no well needed)."
    gcds = [g["district_name"] for g in (county.get("groundwater_districts") or [])
            if g.get("district_type") not in (None, "none")]
    base = "Would need a well."
    if gcds:
        base += f" Groundwater district: {gcds[0]}."
        if stage:
            base += f" Currently {stage}."
    else:
        base += " No groundwater district covering it."
    return base


def parcel_block(i: int, p: dict) -> str:
    """One parcel, facts only. Deliberately reads like a broker's own notes."""
    L = [f"### Parcel {i}", ""]
    L.append(f"- **Size:** {p['acres']:,.0f} acres")
    L.append(f"- **Where:** {p['situs'] or 'rural ' + p['county'] + ' County'}"
             + (f" · about {p['drive']:.0f} min to {p['drive_to']}" if p.get("drive") else ""))
    L.append(f"- **Water:** {p['water']}")
    L.append(f"- **Terrain:** {p['slope_txt']}")
    L.append(f"- **Flood:** {p['flood_txt']}")
    if p.get("frontage_txt"):
        L.append(f"- **Frontage:** {p['frontage_txt']}")
    L.append(f"- **Ownership:** {p['owner_txt']}")
    if p.get("value_txt"):
        L.append(f"- **Assessed land value:** {p['value_txt']}")
    L += ["", "Your call (circle one):", ""]
    L += [f"    [ ] {b}" for b in BUCKETS]
    L += ["", "One line on why: ______________________________________________",
          "", "If you'd buy it, roughly what per acre? $__________", "", "---", ""]
    return "\n".join(L)


def build_markdown(county: str, parcels: list[dict]) -> str:
    head = [
        f"# {county} County — parcel read",
        "",
        f"{len(parcels)} tracts. Two or three minutes each is plenty — first impressions "
        "are what we're after, not a full workup.",
        "",
        "For each one: would you chase it, look at it, pass, or not touch it — "
        "**as raw ground for a residential subdivide**, not as a ranch or a homesite.",
        "",
        "Assume it's available and fairly priced. We're asking about the dirt, not the deal.",
        "",
        "There are no right answers here and nothing is being tested against you — "
        "we're testing our own model against you.",
        "", "---", "",
    ]
    return "\n".join(head) + "\n".join(parcel_block(i + 1, p) for i, p in enumerate(parcels))


def main():
    ap = argparse.ArgumentParser(description="Blind broker calibration packet.")
    ap.add_argument("--county", required=True)
    ap.add_argument("--n", type=int, default=10, help="parcels in the packet")
    ap.add_argument("--min-acres", type=float, default=20.0,
                    help="below this it is not a land deal a broker forms a view on")
    ap.add_argument("--raw", help="source Regrid export, for situs addresses")
    ap.add_argument("--strategy", default="develop_and_sell_lots")
    ap.add_argument("--seed", type=int, default=11, help="shuffle seed, for reproducibility")
    ap.add_argument("--cad-dir", default=os.path.join(
        os.path.dirname(__file__), "..", "..", "cad_local"))
    args = ap.parse_args()

    from load_cad_local import record_to_row, COLUMNS
    from landfeeds import load_live
    from landspec import Parcel, Ownership
    from landscore import score
    from landingest import (ParcelRef, FemaNfhlConnector, UsgsSlopeConnector, outline_rings,
                            TceqCcnConnector, OsrmDriveTimeConnector)
    import score_to_db as s2d
    from contact_sheet import PUBLIC_OWNER

    cad_dir = os.path.abspath(args.cad_dir)
    spec = load_live(os.path.join(cad_dir, "..", "county_rules.yaml"))
    county, _prov = s2d.county_for(spec, args.county)
    data = _cad_load(os.path.join(cad_dir, f"{args.county}.json"))   # plain or gzipped at rest

    raw = {}
    if args.raw:
        with open(args.raw) as fh:
            for f in json.load(fh).get("features", []):
                pr = f.get("properties") or {}
                for k in (pr.get("parcelnumb"), pr.get("ll_uuid")):
                    if k and str(k) not in raw:
                        raw[str(k)] = pr

    # Bulk-rank the eligible set, then take a STRATIFIED sample across the whole
    # range. Ten parcels off the top would only ask the broker to confirm that
    # good ground is good; the middle is where a ranking is actually tested.
    ranked = []
    for apn, rec in data.items():
        if not isinstance(rec, dict):
            continue
        if (rec.get("parcel.gross_acres") or 0) < args.min_acres:
            continue
        if rec.get("_owner") and PUBLIC_OWNER.search(str(rec["_owner"])):
            continue
        row = dict(zip(COLUMNS, record_to_row(args.county, apn, rec)))
        if row["lon"] is None:
            continue
        sc = s2d.score_row(spec, row, args.strategy)
        if not sc.get("gates_passed") or sc.get("score") is None:
            continue
        if sc.get("conduct") == "SENSITIVE":
            continue
        ranked.append((sc["score"], apn, rec, row))
    if len(ranked) < args.n:
        sys.exit(f"only {len(ranked)} eligible parcels — lower --min-acres")
    ranked.sort(key=lambda t: -t[0])
    step = len(ranked) / args.n
    picked = [ranked[min(int(i * step), len(ranked) - 1)] for i in range(args.n)]

    conns = (FemaNfhlConnector(), UsgsSlopeConnector(),
             TceqCcnConnector(), OsrmDriveTimeConnector())
    stage = None
    for g in county.get("groundwater_districts") or []:
        st = ((g.get("live_feed") or {}).get("current_stage") or {}).get("value")
        if st:
            stage = st
            break

    out, key = [], []
    print(f"deep-scoring {len(picked)} parcels (live flood/slope/water/drive)...")
    for n, (bulk, apn, rec, row) in enumerate(picked, 1):
        ref = ParcelRef(county=args.county, apn=apn, lat=row["lat"], lon=row["lon"],
                        acres=rec.get("parcel.gross_acres"), rings=outline_rings(rec) or None)
        e = {}
        for c in conns:
            try:
                for k, fv in c.fetch(ref).items():
                    e[k] = fv.value
            except Exception:
                pass
        own = Ownership(owner_out_of_state=rec.get("ownership.owner_out_of_state"),
                        owner_is_entity=rec.get("ownership.owner_is_entity"),
                        owner_occupied=rec.get("ownership.owner_occupied"),
                        tenure_years=rec.get("ownership.tenure_years"))
        loc = s2d.location_of(args.county, row["lat"], row["lon"],
                              {k.partition(".")[2]: v for k, v in rec.items() if k.startswith("parcel.")},
                              e.get("location.isochrone_minutes"))
        par = Parcel(county=args.county, gross_acres=rec["parcel.gross_acres"],
                     water_strategy=e.get("parcel.water_strategy", "individual_well"),
                     recorded_access_easement=True, road_frontage_ft=60.0,
                     sfha_fraction=e.get("parcel.sfha_fraction") or 0.0,
                     avg_slope_pct=e.get("parcel.avg_slope_pct"),
                     land_value=rec.get("parcel.land_value"),
                     ownership=own, location=loc)
        res = score(spec, county, par, args.strategy)

        iso = e.get("location.isochrone_minutes")
        drive = drive_to = None
        if isinstance(iso, dict) and iso:
            drive_to, drive = min(iso.items(), key=lambda kv: kv[1])
        sf = e.get("parcel.sfha_fraction")
        sl = e.get("parcel.avg_slope_pct")
        pr = raw.get(str(apn)) or raw.get(str(apn).split("#")[0]) or {}
        ten = rec.get("ownership.tenure_years")
        lv = rec.get("parcel.land_value")
        acres = rec["parcel.gross_acres"]

        out.append({
            "county": args.county, "acres": acres,
            "situs": (pr.get("address") or "").title() or None,
            "drive": drive, "drive_to": drive_to,
            "water": water_sentence(par.water_strategy, county, stage),
            "slope_txt": ("not measured" if sl is None else
                          f"{'flat' if sl < 3 else 'gently rolling' if sl < 8 else 'hilly' if sl < 15 else 'steep'}"
                          f" (~{sl:.0f}% average grade)"),
            "flood_txt": ("not measured" if sf is None else
                          "essentially none in the FEMA flood zone" if sf < 0.05 else
                          f"about {sf*100:.0f}% of it sits in the FEMA flood zone"),
            "owner_txt": (("held " + f"{ten:.0f} years" if ten else "tenure unknown")
                          + (", owner is out of state" if own.owner_out_of_state else "")
                          + (", owned by a company" if own.owner_is_entity else "")),
            "value_txt": (f"${lv/acres:,.0f} per acre" if lv and acres else None),
        })
        key.append({"packet_index": None, "apn": apn, "acres": acres,
                    "engine_score": res["score"],
                    "band_lo": res["band"][0] if res["band"] else None,
                    "band_hi": res["band"][1] if res["band"] else None,
                    "bulk_score": bulk,
                    "subscores": {k: v.value for k, v in res["subscores"].items()}})
        print(f"  [{n}/{len(picked)}] {acres:>7,.0f} ac  engine {res['score']}")

    order = list(range(len(out)))
    random.Random(args.seed).shuffle(order)
    out = [out[i] for i in order]
    key = [key[i] for i in order]
    for i, k in enumerate(key, 1):
        k["packet_index"] = i

    outdir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "contacts"))
    os.makedirs(outdir, exist_ok=True)
    md = os.path.join(outdir, f"{args.county}_calibration_packet.md")
    kp = os.path.join(outdir, f"{args.county}_calibration_key.json")
    with open(md, "w") as fh:
        fh.write(build_markdown(args.county, out))
    with open(kp, "w") as fh:
        json.dump({"county": args.county, "strategy": args.strategy,
                   "seed": args.seed, "parcels": key}, fh, indent=1)

    scores = [k["engine_score"] for k in key if k["engine_score"] is not None]
    print(f"\npacket -> {md}   (give this one to the broker — no scores in it)")
    print(f"key    -> {kp}   (keep this one)")
    print(f"engine spread across the packet: {min(scores):.1f} to {max(scores):.1f}")
    print(f"packet order is shuffled (seed {args.seed}), so position reveals nothing")


if __name__ == "__main__":
    main()
