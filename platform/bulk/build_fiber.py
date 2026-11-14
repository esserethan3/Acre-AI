#!/usr/bin/env python3
"""
build_fiber — fiber-to-the-premises availability by census block, the layer
fiber_bulk.py reads locally, from the FCC's Form 477 deployment data (June
2021, the last block-level filing) laid over the 2010 TIGER blocks it was
reported on:

    python3 platform/bulk/build_fiber.py            # from the two files below
    python3 platform/bulk/build_fiber.py --fetch    # pull them first

    data/broadband/form477_tx_fiber_2021-06.json   every Texas Form 477 row with
                                                   technology code 50 (fiber to
                                                   the premises): block, provider,
                                                   consumer/business flags, the
                                                   advertised speeds — pulled from
                                                   opendata.fcc.gov (Socrata jdr4-3q4p)
    data/census/tl_2010_48_tabblock10.zip           TIGER 2010 census blocks, Texas
                                                   (914,231 polygons), from census.gov
    data/broadband/blocks/<fips>.geojson            per county, only the blocks where
                                                   a provider reports fiber, each
                                                   with the block's summary
    data/broadband/fiber_blocks.meta.json           provenance, counts, the caveats

Why this and not the National Broadband Map: the Broadband Data Collection
that replaced Form 477 in 2022 is location-level and better, but its host
refuses this network (403 from the map, 502 from its API); the Form 477 data
is the FCC's own open-data portal and answers. Its unit is the 2010 census
block, and a block is "served" when a provider reports at least one location
in it — in town a block is a few houses, in the country it can be square
miles — so the number the pass stamps is "a fiber provider reports service in
this block" and never "there is a drop at this parcel". Advertised speeds are
what the filer said, not a measurement. It is mass-market and business
broadband: a long-haul route or dark fiber past the fence is not in it.
"""
from __future__ import annotations
import argparse, collections, json, os, time, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BROADBAND = os.path.join(ROOT, "data", "broadband")
ROWS = os.path.join(BROADBAND, "form477_tx_fiber_2021-06.json")
BLOCKS_ZIP = os.path.join(ROOT, "data", "census", "tl_2010_48_tabblock10.zip")
OUT_DIR = os.path.join(BROADBAND, "blocks")
META = os.path.join(BROADBAND, "fiber_blocks.meta.json")

SOCRATA = "https://opendata.fcc.gov/resource/jdr4-3q4p.json"      # Fixed Broadband Deployment Data: June 2021 Status V1
TIGER = "https://www2.census.gov/geo/tiger/TIGER2010/TABBLOCK/2010/tl_2010_48_tabblock10.zip"
FIBER_TECH = "50"                                                  # Form 477 technology code: fiber to the end user
PAGE = 50000
TOP_PROVIDERS = 3
ND = 6                                                             # coordinate decimals kept (~0.1 m)
UA = {"User-Agent": "Mozilla/5.0 (acre-fiber)"}


def _num(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def fetch_rows(dest: str = ROWS) -> int:
    """Every Texas fiber row from the Socrata dataset, paged, to `dest`."""
    rows, off = [], 0
    while True:
        q = {"$select": "blockcode,techcode,consumer,business,maxaddown,maxadup,providername,dbaname,hocofinal,provider_id",
             "$where": f"stateabbr='TX' AND techcode='{FIBER_TECH}'", "$order": "logrecno",
             "$limit": str(PAGE), "$offset": str(off)}
        for attempt in range(6):
            try:
                with urllib.request.urlopen(urllib.request.Request(SOCRATA + "?" + urllib.parse.urlencode(q), headers=UA), timeout=300) as r:
                    page = json.loads(r.read())
                break
            except Exception as e:                                  # the portal answers 5xx in bursts; wait them out
                print(f"  retry {off} ({attempt + 1}): {e}", flush=True); time.sleep(10 * (attempt + 1))
        else:
            raise SystemExit(f"opendata.fcc.gov stopped answering at offset {off}")
        rows.extend(page); print(f"  {off:>7,} +{len(page):,}", flush=True)
        if len(page) < PAGE:
            break
        off += PAGE
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(rows, fh)
    return len(rows)


def fetch_blocks(dest: str = BLOCKS_ZIP) -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(TIGER, headers=UA), timeout=900) as r, open(dest, "wb") as fh:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)


def summarise(rows: list) -> dict:
    """blockcode -> the block's fiber summary: how many distinct providers (by
    holding company), whether any reports consumer and business service, the
    highest advertised speeds, and the top providers' trade names by speed."""
    by: dict = collections.defaultdict(list)
    for r in rows:
        if str(r.get("techcode")) != FIBER_TECH or not r.get("blockcode"):
            continue
        by[r["blockcode"]].append(r)
    out = {}
    for code, rs in by.items():
        holds: collections.defaultdict = collections.defaultdict(lambda: {"name": "", "down": 0.0, "up": 0.0})
        for r in rs:
            h = holds[(r.get("hocofinal") or r.get("providername") or "?").strip()]
            d, u = _num(r.get("maxaddown")), _num(r.get("maxadup"))
            name = (r.get("dbaname") or r.get("providername") or "").strip()
            if d >= h["down"] or not h["name"]:
                h["name"] = name or h["name"]
            h["down"], h["up"] = max(h["down"], d), max(h["up"], u)
        ranked = sorted(holds.values(), key=lambda h: (-h["down"], h["name"]))
        out[code] = {"GEOID": code,
                     "N": len(holds),
                     "CONS": any(str(r.get("consumer")) == "1" for r in rs),
                     "BUS": any(str(r.get("business")) == "1" for r in rs),
                     "DOWN": round(max(h["down"] for h in holds.values())),
                     "UP": round(max(h["up"] for h in holds.values())),
                     "PROV": "; ".join(dict.fromkeys(h["name"] for h in ranked[:TOP_PROVIDERS] if h["name"]))}
    return out


def _round(coords):
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], ND), round(coords[1], ND)]
    return [_round(c) for c in coords]


def build(rows_path: str = ROWS, blocks_zip: str = BLOCKS_ZIP, out_dir: str = OUT_DIR, meta_path: str = META) -> dict:
    import pyogrio, shapely
    import pyogrio.raw
    with open(rows_path, encoding="utf-8") as fh:
        rows = json.load(fh)
    summ = summarise(rows)
    print(f"  {len(rows):,} fiber rows -> {len(summ):,} served blocks", flush=True)
    src = f"zip://{blocks_zip}/{os.path.basename(blocks_zip)[:-4]}.shp"
    t0 = time.time()
    meta_, _, geoms, fields = pyogrio.raw.read(src, columns=["GEOID10", "COUNTYFP10", "INTPTLAT10", "INTPTLON10"])
    col = {name: fields[i] for i, name in enumerate(meta_["fields"])}    # returned in the file's order, not the request's
    geoid, cfp, ilat, ilon = col["GEOID10"], col["COUNTYFP10"], col["INTPTLAT10"], col["INTPTLON10"]
    print(f"  {len(geoms):,} blocks read in {time.time() - t0:.0f}s", flush=True)
    per: dict = collections.defaultdict(list)
    kept = 0
    for i in range(len(geoms)):
        s = summ.get(str(geoid[i]))
        if s is None:
            continue
        g = shapely.from_wkb(geoms[i])
        if g is None or g.is_empty:
            continue
        gj = json.loads(shapely.to_geojson(g))
        gj["coordinates"] = _round(gj["coordinates"])
        b = g.bounds
        props = dict(s, LAT=round(_num(ilat[i]), 6), LON=round(_num(ilon[i]), 6))
        per["48" + str(cfp[i])].append({"type": "Feature", "properties": props, "geometry": gj,
                                        "bbox": [round(v, ND) for v in b]})
        kept += 1
    os.makedirs(out_dir, exist_ok=True)
    for old in os.listdir(out_dir):
        if old.endswith(".geojson"):
            os.remove(os.path.join(out_dir, old))
    for fips, feats in per.items():
        with open(os.path.join(out_dir, f"{fips}.geojson"), "w", encoding="utf-8") as fh:
            json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    meta = {"source": "FCC Form 477 Fixed Broadband Deployment Data, June 2021 Status V1 (opendata.fcc.gov jdr4-3q4p), "
                      "technology code 50 (fiber to the premises), Texas; TIGER/Line 2010 census blocks (census.gov)",
            "licence": "public domain (U.S. federal government works)",
            "as_of": "2021-06-30", "retrieved": time.strftime("%Y-%m-%d"),
            "rows": len(rows), "served_blocks": len(summ), "blocks_written": kept, "counties": len(per),
            "unit": "a 2010 census block is served when at least one provider reports fiber-to-the-premises at one or "
                    "more locations in it; speeds are advertised maxima as filed; business/consumer flags as filed",
            "not_in_it": "long-haul routes, dark fiber, middle-mile; anything filed after June 2021 (the BDC "
                         "replaced Form 477 and its host refuses this network)"}
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    print(f"  wrote {kept:,} served blocks across {len(per)} counties to {os.path.relpath(out_dir, ROOT)}/", flush=True)
    return meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="download the Form 477 rows and the TIGER blocks first")
    a = ap.parse_args()
    if a.fetch or not os.path.exists(ROWS):
        print("fetching Form 477 fiber rows for Texas", flush=True); print(f"  {fetch_rows():,} rows")
    if a.fetch or not os.path.exists(BLOCKS_ZIP):
        print("fetching TIGER 2010 blocks for Texas", flush=True); fetch_blocks()
    build()


if __name__ == "__main__":
    main()
