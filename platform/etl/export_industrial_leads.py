#!/usr/bin/env python3
"""
export_industrial_leads — put product #4's ranked sites on the map.

    python3 platform/etl/export_industrial_leads.py --county Wise
    python3 platform/etl/export_industrial_leads.py --all

Reads cad_local, scores with industrialscore, and writes:

    app/leads_industrial_<county>.geojson
    app/leads.json                          the manifest index.html already reads

RANKED ON THE LOWER BOUND, as the energy and solar exports are: the band is
widest exactly where least was measured, so ranking on the midpoint floats
unexamined parcels to the top on the strength of what nobody checked.

STATEWIDE, because the freight pass is. The solar export borrows the 109 play
counties because its dominant input (grid_bulk) only ran there. This product's
dominant input is highway_bulk, which runs everywhere, so every county with a
parcel file is a candidate; where grid_bulk has not run, `power` is missing
weight and the band says so.

THE CARD FIELDS ride on every feature: water, power, highway access, flood
risk, an acquisition figure (the appraisal roll's, and labelled so) and an
entitled-value figure (an ASSUMPTION, labelled so on every row).

LICENSE LINE, same as the other exports: derived from StratMap attribute rows,
gitignored, never committed. Owner names do not enter the export.
"""

from __future__ import annotations
import argparse, json, os, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "platform", "app")

import industrialscore as isc                                          # noqa: E402
from landingest import outline_geometry                                 # noqa: E402
from export_leads import write_manifest, slug                          # noqa: E402
from sitelines import LINES                                            # noqa: E402
import leadfile                                                        # noqa: E402
from pricecard import price_card, price_line, load_market              # noqa: E402
from personas import fits, fit_line                                     # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
import cadio                                                           # noqa: E402
from enrich_legal import subdivision_of                                # noqa: E402

TOP_N = 300


def _money(v) -> str:
    return f"${v / 1e6:,.1f}M" if v >= 1e6 else f"${v:,.0f}"


def feature(apn: str, rec: dict, sc: dict, rank: int, market: dict | None = None,
            band: dict | None = None) -> dict | None:
    lon, lat = rec.get("location.lon"), rec.get("location.lat")
    if lon is None or lat is None or sc.get("score") is None:
        return None
    subs = sc["subscores"]
    measured = [k for k, v in subs.items() if v.value is not None]
    ac = rec.get("parcel.gross_acres") or 0.0
    cls = isc.site_class(ac)
    cd = isc.card(rec, sc)
    acq, ent = cd.get("estimated_acquisition"), cd.get("potential_entitled_value")
    props = {
        "rank": rank,
        "angle": cls,
        "why": isc.CLASS_NOTE[cls],
        "score": sc["score"],
        "band_lo": sc["band"][0], "band_hi": sc["band"][1],
        "apn": apn,
        "acres": round(ac, 2),
        "flood": cd["flood_risk"],
        "acq_est": (f"{_money(acq['value'])} — {acq['basis']}" if acq else None),
        "entitled_est": (f"{_money(ent['value'])} — {ent['basis']}" if ent else None),
        # The price card, with the development score as its merit term: the
        # ACQUISITION SCORE is capped by the evidence — 70 on the roll alone.
        "price": price_line(_pc := price_card({"acres": ac, "land_value": rec.get("parcel.land_value") or rec.get("_mkt_value"),
                                              **(band or {})}, market, dev_score=sc["score"])),
        "acq_score": _pc.get("acquisition_score"),
        "spread_pct": _pc.get("spread_pct"),
        # The three buyers, scored over the stamped fields with their
        # must-haves and their unmeasured criteria named.
        "buyers": " · ".join(x for x in (fit_line(f) for f in fits(rec).values()) if x) or None,
        **{f"fit_{k}": v["fit"] for k, v in fits(rec).items() if v.get("fit") is not None},
        "land_val": rec.get("parcel.land_value"),
        # The PLAT NAME, never the description. This read rec["_legal"] and
        # put the appraisal district's whole legal description into a public
        # map product — the popup names a lead by its subdivision, and it was
        # rendering forty characters of a legal description instead.
        "legal": subdivision_of(rec.get("_legal")),
        "confidence": (f"{sc['confidence']:.0%} — scored on {len(measured)} "
                       f"of {len(subs)}: " + ", ".join(measured)),
        "flags": ("NOT measured: " + ", ".join(cd["not_measured"]) + ". "
                  + ("Rail is a distance to a line, not a spur. "
                     if rec.get("parcel.rail_m") is not None else "")
                  + "Entitled value is an ASSUMPTION table, not a comp."),
    }
    # The shared intake lines — the same sentences the value-lead popup shows.
    for key, fn in LINES.items():
        props[key] = fn(rec)
    for k, v in subs.items():
        if v.value is not None:
            props[f"i_{k}"] = round(v.value, 1)
    geom = outline_geometry(rec) or {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]}
    return {"type": "Feature", "geometry": geom,
            "properties": {k: v for k, v in props.items() if v is not None}}


def manifest_entry(county: str, count: int, scored: int, lo: float, hi: float,
                   mix: dict, geometry: str, measured: dict) -> dict:
    cov = ", ".join(f"{k} {v:.0%}" for k, v in sorted(measured.items()))
    return {
        "key": f"leads_industrial_{slug(county)}",
        "county": county,
        "strategy": "industrial_leads",
        "kind": "leads",
        "label": f"{county} — Industrial (score = freight + power + utilities)",
        "count": count,
        "score_min": round(lo, 1), "score_max": round(hi, 1),
        "geometry": geometry,
        "provisional": True,
        "note": ("Product #4: can a truck get in, can a plant get power and water, "
                 "is the pad buildable, and is anyone else coming. Six sub-scores — "
                 "freight (state highway and interstate distance), power "
                 "(transmission voltage and distance, substation), utilities "
                 "(water and sewer CCN service areas, gas), buildable (floodplain, "
                 "slope, SSURGO drainage), momentum (county growth, tract jobs, a "
                 "funded TxDOT project, city/ETJ), cost (assessed basis). Ranked on "
                 f"the LOW end of the band across {scored:,} scored parcels of "
                 f"{isc.MIN_ACRES:g}+ acres. Sub-score coverage here: {cov}. "
                 "The acquisition figure is the appraisal roll's land value, not "
                 "an asking price. The entitled-value figure is an ASSUMPTION "
                 "($/ac by size class × a location factor) that exists to be "
                 "replaced by comparable transactions, never quoted. NOT measured: "
                 "rail, hosting capacity, utility capacity at the fence, zoning."),
        "angles": [{"angle": k, "count": v} for k, v in sorted(mix.items())],
        "excluded": [],
        "attribution": [
            "Parcels: TxGIO StratMap attributes — local use only, not redistributed",
            "Highways and projects: TxDOT Roadway Inventory and UTP",
            "CCNs: PUC of Texas · Cities: TxDOT · Soils: USDA SSURGO",
            "Growth: Census PEP and LEHD LODES · Transmission: HIFLD",
        ],
        "redacted": False,
    }


def screen_bands(county: str) -> dict:
    """{apn: the value screen's roll comparison fields} where the county has
    been screened — the local band median $/acre and the neighbour count the
    price card compares against; {} otherwise (acquisition only, no spread)."""
    p = os.path.join(ROOT, "cad_local", f"{county}.value_screen.json")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as fh:
        ts = json.load(fh).get("targets", [])
    keys = ("local_band_median_vpa", "value_ratio", "area_value_pct", "local_comps")
    return {t["apn"]: {k: t.get(k) for k in keys if t.get(k) is not None} for t in ts if t.get("apn")}


def export(county: str, top_n: int = TOP_N) -> dict | None:
    src = os.path.join(ROOT, "cad_local", f"{county}.json")
    if not os.path.exists(src):
        return None
    # The county streams past (cadio.iter_records) and only the top sites are
    # kept, so Bexar's export costs a few hundred records of memory, not eight
    # gigabytes: every parcel is scored, a bounded heap keeps the best.
    import heapq
    heap: list = []                            # (band_lo, seq, apn, rec, sc)
    seq = 0
    n_meas, n_scored = {}, 0
    for apn, rec in cadio.iter_records(src):
        if not isinstance(rec, dict) or rec.get("location.lon") is None:
            continue
        ac = rec.get("parcel.gross_acres")
        if not isinstance(ac, (int, float)) or ac < isc.MIN_ACRES:
            continue
        # Federal land and airport property are not sites. A parcel inside a
        # military boundary or an airport polygon is dropped, not ranked.
        if rec.get("parcel.in_military") not in (None, "NONE") or rec.get("parcel.in_airport"):
            continue
        if rec.get("parcel.protected_area_kind") == "fee" and not rec.get("parcel.protected_area_m"):
            continue                                     # PAD-US fee land: a park or refuge, not a site
        rec["parcel.county"] = county            # the tax line keys on it; nothing here writes the file back
        sc = isc.score(rec)
        if sc["score"] is None:
            continue
        n_scored += 1
        for k, v in sc["subscores"].items():
            if v.value is not None:
                n_meas[k] = n_meas.get(k, 0) + 1
        seq += 1
        item = (sc["band"][0], -seq, apn, rec, sc)      # ties keep the earlier record first, as the sort did
        if len(heap) < top_n:
            heapq.heappush(heap, item)
        elif item[:2] > heap[0][:2]:
            heapq.heapreplace(heap, item)
    if not heap:
        print(f"  {county}: nothing scored — run bulk/highway_bulk.py first")
        return None
    ranked = sorted(heap, key=lambda t: (-t[0], -t[1]))
    market = load_market(county)
    bands = screen_bands(county)
    feats = []
    for i, (_, _s, apn, rec, sc) in enumerate(ranked[:top_n], start=1):
        f = feature(apn, rec, sc, i, market.get(apn), bands.get(apn))
        if f:
            feats.append(f)
    if not feats:
        return None
    # compact, atomic, and proven equal to these features before it replaces anything
    w = leadfile.write(APP, f"leads_industrial_{slug(county)}", {"type": "FeatureCollection", "features": feats})
    dest = w["path"]
    lo = min(f["properties"]["score"] for f in feats)
    hi = max(f["properties"]["score"] for f in feats)
    mix: dict = {}
    for f in feats:
        a = f["properties"]["angle"]
        mix[a] = mix.get(a, 0) + 1
    npoly = sum(1 for f in feats if f["geometry"]["type"] != "Point")
    geom = "Polygon" if npoly == len(feats) else "Point" if npoly == 0 else "Mixed"
    measured = {k: v / n_scored for k, v in n_meas.items()}
    print(f"  {county}: {len(feats):,} of {len(ranked):,} scored -> "
          f"{os.path.basename(dest)} ({w['bytes'] / 1e6:.2f} MB)  (score {lo:.0f}–{hi:.0f}, {npoly:,} with "
          f"boundaries)  " + " ".join(f"{k}:{v}" for k, v in sorted(mix.items())))
    entry = manifest_entry(county, len(feats), len(ranked), lo, hi, mix, geom, measured)
    entry.update(file=os.path.basename(dest), format=leadfile.FORMAT,
                 **leadfile.freshness({"parcel_file": src,
                                       "value_screen": os.path.join(ROOT, "cad_local", f"{county}.value_screen.json")}))
    return entry


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true",
                    help="every county with a parcel file (unscored ones are skipped)")
    ap.add_argument("--top", type=int, default=TOP_N)
    args = ap.parse_args()
    if args.all:
        sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
        import counties as _cty
        counties = _cty.report(os.path.join(ROOT, "cad_local"), ".json", "parcel file")
    elif args.county:
        counties = [args.county]
    else:
        sys.exit("--county <name> or --all")

    entries = [e for c in counties if (e := export(c, args.top))]
    man = os.path.join(APP, "leads.json")
    out = write_manifest(man, entries)
    ind = [e for e in out if e.get("strategy") == "industrial_leads"]
    print(f"wrote {man}: {len(out)} dataset(s), {len(ind)} industrial "
          f"({sum(e['count'] for e in ind):,} ranked sites), {date.today().isoformat()}")


if __name__ == "__main__":
    main()
