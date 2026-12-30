#!/usr/bin/env python3
"""
export_solar_leads — put product #3's ranked parcels on the map.

    python3 platform/etl/export_solar_leads.py --county Pecos
    python3 platform/etl/export_solar_leads.py --all

Reads cad_local, scores with solarscore, and writes:

    app/leads_solar_<county>.geojson
    app/leads.json                     the manifest index.html already reads

RANKED ON THE LOWER BOUND, as the energy export is: the band is widest exactly
where least was measured, so ranking on the midpoint floats unexamined parcels
to the top on the strength of what nobody checked.

A SITE CLASS, NOT AN ACQUISITION ANGLE. The energy product carries an angle
because within one county its score barely moves — every parcel sits over the
same rock — so the thesis is what differs. Solar is the opposite: interconnection
distance and acreage both vary enormously parcel to parcel, so the score itself
discriminates and the class is a plain size band a developer already thinks in.

THE COUNTY LIST IS BORROWED AND THAT IS A LIMITATION, said here rather than
left for someone to notice. These are the 109 counties that intersect an EIA
oil or gas play, which is an oil-and-gas construct with no bearing whatever on
where solar belongs. They happen to include most of West Texas, which is where
the good sites are, but the Panhandle and the lower Rio Grande are
under-represented for no reason connected to solar. Extending grid_bulk past
this list is what widens it.

LICENSE LINE, same as the other two exports: derived from StratMap attribute
rows, gitignored, never committed. Owner names do not enter the export.
"""

from __future__ import annotations
import argparse, json, os, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
APP = os.path.join(ROOT, "platform", "app")

import solarscore as ss                                            # noqa: E402
from landingest import outline_geometry                                   # noqa: E402
from export_leads import write_manifest, slug                            # noqa: E402
from enrich_legal import subdivision_of                                 # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
import cadio                                                             # noqa: E402

TOP_N = 300
MIN_ACRES = 50.0        # below this it is not a project, whatever the grid says


def site_class(ac: float) -> str:
    if ac >= ss.UTILITY_AC:
        return "UTILITY"
    if ac >= 200:
        return "MID"
    return "COMMUNITY"


CLASS_NOTE = {
    "UTILITY": "large enough for a utility-scale array on this parcel alone — "
               "roughly 100 MW or more at 7.5 acres per MW",
    "MID": "a project in its own right, or the anchor of a small assembly",
    "COMMUNITY": "community scale — too small for utility-scale on its own",
}


def feature(apn: str, rec: dict, sc: dict, rank: int) -> dict | None:
    lon, lat = rec.get("location.lon"), rec.get("location.lat")
    if lon is None or lat is None or sc.get("score") is None:
        return None
    subs = sc["subscores"]
    measured = [k for k, v in subs.items() if v.value is not None]
    ac = rec.get("parcel.gross_acres") or 0.0
    kv = rec.get("parcel.grid_hv_kv") or rec.get("parcel.grid_line_kv")
    hv = rec.get("parcel.grid_hv_m")
    co = rec.get("parcel.cotenant_accounts")
    props = {
        "rank": rank,
        "angle": site_class(ac),
        "why": CLASS_NOTE[site_class(ac)],
        "score": sc["score"],
        "band_lo": sc["band"][0], "band_hi": sc["band"][1],
        "apn": apn,
        "acres": round(ac, 2),
        "mw": f"~{ac / ss.MW_ACRES:,.0f} MW at {ss.MW_ACRES:g} acres/MW",
        "grid": ((f"{float(kv):,.0f} kV line {hv:,.0f} m away" if kv else
                  f"transmission line {hv:,.0f} m away")
                 + " — proximity, not a queue position"
                 if hv is not None else
                 (f"nearest line {rec['parcel.grid_line_m']:,.0f} m but below "
                  f"{ss.USABLE_KV:,.0f} kV — a distribution tap will not take a "
                  f"utility-scale array")
                 if rec.get("parcel.grid_line_m") is not None else None),
        "substation": (f"{rec['parcel.substation_m']/1000:,.1f} km to "
                       f"{rec.get('parcel.substation_name') or 'a substation'}"
                       if rec.get("parcel.substation_m") is not None else None),
        # The inversion, stated where a reader of the energy map will see it.
        "cotenancy": (f"{co} accounts share this tract — every undivided interest "
                      f"is another signature. (The mineral product reads this the "
                      f"other way round.)" if (co or 0) > 1 else None),
        "land_val": rec.get("parcel.land_value"),
        # The PLAT NAME, never the description. This read rec["_legal"] and
        # put the appraisal district's whole legal description into a public
        # map product — the popup names a lead by its subdivision, and it was
        # rendering forty characters of a legal description instead.
        "legal": subdivision_of(rec.get("_legal")),
        "confidence": (f"{sc['confidence']:.0%} — scored on {len(measured)} "
                       f"of {len(subs)}: " + ", ".join(measured)),
        "flags": "ERCOT queue, hosting capacity and spare bay are NOT measured — "
                 "proximity is necessary, never sufficient",
    }
    for k, v in subs.items():
        if v.value is not None:
            # One decimal. The continuous distance terms produce values like
            # 65.3264479018664, which is precision the inputs do not have and
            # bytes the map does not need.
            props[f"s_{k}"] = round(v.value, 1)
    geom = outline_geometry(rec) or {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]}
    return {"type": "Feature", "geometry": geom,
            "properties": {k: v for k, v in props.items() if v is not None}}


def manifest_entry(county: str, count: int, scored: int, lo: float, hi: float,
                   mix: dict, geometry: str) -> dict:
    return {
        "key": f"leads_solar_{slug(county)}",
        "county": county,
        "strategy": "solar_leads",
        "kind": "leads",
        "label": f"{county} — Solar (score = interconnect + assembly)",
        "count": count,
        "score_min": round(lo, 1), "score_max": round(hi, 1),
        "geometry": geometry,
        "provisional": True,
        "note": ("Product #3: can a developer put a utility-scale array here and "
                 "physically connect it. Four sub-scores — interconnect (distance "
                 "to a line worth landing on, and its VOLTAGE, since a 69 kV tap "
                 "will not take a utility-scale project however close), assembly "
                 "(contiguous acreage under ONE owner), cost (land basis), "
                 f"buildable (slope, floodplain). Ranked on the LOW end of the "
                 f"band across {scored:,} scored parcels. "
                 "PROXIMITY IS NOT A QUEUE POSITION: spare bay, hosting capacity, "
                 "queue length and curtailment history decide real projects and "
                 "are in no layer here. Slope is unmeasured on most parcels — it "
                 "needs a per-parcel elevation call and has run on 4 of 109 "
                 "counties. Undivided interests COUNT AGAINST a parcel here and "
                 "for it on the mineral map: same field, opposite reading, "
                 "because a developer on a deadline needs every holder to sign."),
        "angles": [{"angle": k, "count": v} for k, v in sorted(mix.items())],
        "excluded": [],
        "attribution": [
            "Parcels: TxGIO StratMap attributes — local use only, not redistributed",
            "Transmission lines and substations: HIFLD",
        ],
        "redacted": False,
    }


def export(county: str, top_n: int = TOP_N) -> dict | None:
    src = os.path.join(ROOT, "cad_local", f"{county}.json")
    if not os.path.exists(src):
        return None
    data = cadio.load(src)                     # plain or gzipped at rest
    ranked = []
    for apn, rec in data.items():
        if not isinstance(rec, dict) or rec.get("location.lon") is None:
            continue
        ac = rec.get("parcel.gross_acres")
        if not isinstance(ac, (int, float)) or ac < MIN_ACRES:
            continue
        sc = ss.score(rec)
        if sc["score"] is None:
            continue
        ranked.append((sc["band"][0], apn, rec, sc))
    if not ranked:
        print(f"  {county}: nothing scored — run bulk/grid_bulk.py first")
        return None
    ranked.sort(key=lambda t: -t[0])
    feats = []
    for i, (_, apn, rec, sc) in enumerate(ranked[:top_n], start=1):
        f = feature(apn, rec, sc, i)
        if f:
            feats.append(f)
    if not feats:
        return None
    dest = os.path.join(APP, f"leads_solar_{slug(county)}.geojson")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh)
    lo = min(f["properties"]["score"] for f in feats)
    hi = max(f["properties"]["score"] for f in feats)
    mix: dict = {}
    for f in feats:
        a = f["properties"]["angle"]
        mix[a] = mix.get(a, 0) + 1
    npoly = sum(1 for f in feats if f["geometry"]["type"] != "Point")
    geom = "Polygon" if npoly == len(feats) else "Point" if npoly == 0 else "Mixed"
    print(f"  {county}: {len(feats):,} of {len(ranked):,} scored -> "
          f"{os.path.basename(dest)}  (score {lo:.0f}–{hi:.0f}, {npoly:,} with "
          f"boundaries)  " + " ".join(f"{k}:{v}" for k, v in sorted(mix.items())))
    return manifest_entry(county, len(feats), len(ranked), lo, hi, mix, geom)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true",
                    help="every county the grid pass has completed")
    ap.add_argument("--top", type=int, default=TOP_N)
    args = ap.parse_args()
    if args.all:
        led = os.path.join(ROOT, "cad_local", ".grid_play.json")
        with open(led, encoding="utf-8") as fh:
            counties = sorted(c for c, v in json.load(fh).items() if v == "ok")
    elif args.county:
        counties = [args.county]
    else:
        sys.exit("--county <name> or --all")

    entries = [e for c in counties if (e := export(c, args.top))]
    man = os.path.join(APP, "leads.json")
    out = write_manifest(man, entries)
    sol = [e for e in out if e.get("strategy") == "solar_leads"]
    print(f"wrote {man}: {len(out)} dataset(s), {len(sol)} solar "
          f"({sum(e['count'] for e in sol):,} ranked parcels), {date.today().isoformat()}")


if __name__ == "__main__":
    main()
