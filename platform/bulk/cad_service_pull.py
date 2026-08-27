#!/usr/bin/env python3
"""
cad_service_pull — a county appraisal district's OWN published parcel service.

    python3 platform/bulk/cad_service_pull.py --county Gillespie

WHY THIS EXISTS. StratMap is the backbone of this pipeline: one free statewide
dataset, every county, appraisal roll joined to geometry. But it is an annual
snapshot and it is lossy — some counties reach it without the land/improvement
split (Travis and Williamson publish only a total, which forces the value screen
into its weakest mode), and its per-county extracts do not always carry every
parcel the district has.

Several districts publish their own ArcGIS FeatureServer, and where they do it
is strictly better: current, complete, and carrying the fields StratMap dropped.
Gillespie CAD publishes 32,429 records against the 11,954 in our StratMap copy,
with land_val and imprv_val separate.

This is NOT scraping. It is the district's own public API, paginated the way it
documents, and it is the reason a public-information request is unnecessary for
data the district already publishes. Portal scraping would be slower, more
fragile, ruder, and would return less.

WRITTEN SIDE BY SIDE, NOT MERGED. Output goes to <County>.cad_service.json and
never touches <County>.json. Two sources disagreeing about a parcel is a fact to
examine, not a conflict to resolve by overwriting — Travis's acreage was wrong
by 10.76x and it took a second source to prove which one was lying.
"""

from __future__ import annotations
import argparse, json, os, ssl, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_CA = "/root/.ccr/ca-bundle.crt"
PAGE = 2000                       # the layer's own maxRecordCount
PAUSE = 0.4

COUNTIES = {
    "Gillespie": {
        "url": ("https://services.arcgis.com/Jt5Ms9iSpiRKiydw/arcgis/rest/"
                "services/GillespieCADWebService/FeatureServer/0/query"),
        "key": "prop_id",
        "fields": ["prop_id", "geo_id", "file_as_name", "legal_acreage",
                   "legal_desc", "land_val", "imprv_val", "market",
                   "situs_num", "situs_street", "situs_city",
                   "addr_city", "addr_state", "Deed_Date", "owner_tax_yr",
                   "school", "abs_subdv_cd"],
        "source": "Gillespie CAD public ArcGIS FeatureServer (bis_GillespieCAD)",
    },
}


def _get(url: str, params: dict, timeout: int = 60) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-cad)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if attempt == 2:
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def pull(cfg: dict, with_geometry: bool = False) -> list[dict]:
    """Every record, paged. orderByFields is mandatory, not tidiness: paging by
    resultOffset with no sort lets the service reorder rows between requests, so
    pages overlap and skip. The well puller lost 6 of 11,006 records that way
    and reported nothing wrong."""
    out, offset = [], 0
    while True:
        d = _get(cfg["url"], {
            "where": "1=1", "outFields": ",".join(cfg["fields"]),
            "orderByFields": cfg["key"], "returnGeometry": str(with_geometry).lower(),
            "outSR": "4326", "geometryPrecision": "6",
            "resultOffset": offset, "resultRecordCount": PAGE, "f": "json"})
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"service stopped answering at offset {offset} — "
                             f"aborting rather than reporting a partial roll as "
                             f"a complete one")
        for f in feats:
            rec = dict(f.get("attributes") or {})
            if with_geometry and (f.get("geometry") or {}).get("rings"):
                rec["rings"] = f["geometry"]["rings"]
            out.append(rec)
        print(f"  {len(out):>7,} records", flush=True)
        if len(feats) < PAGE:
            return out
        offset += PAGE
        time.sleep(PAUSE)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--geometry", action="store_true",
                    help="also pull parcel rings (much larger)")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    cfg = COUNTIES.get(args.county)
    if not cfg:
        raise SystemExit(f"no CAD service registered for {args.county} "
                         f"(have: {', '.join(sorted(COUNTIES))})")
    print(f"{args.county}: {cfg['source']}")
    recs = pull(cfg, args.geometry)
    key = cfg["key"]
    by_id = {str(r[key]): r for r in recs if r.get(key) is not None}

    dest = os.path.join(args.cad_dir, f"{args.county}.cad_service.json")
    with open(dest, "w") as fh:
        json.dump({"_source": cfg["source"], "_pulled": time.strftime("%Y-%m-%d"),
                   "_count": len(by_id), "parcels": by_id}, fh)

    acres = [r["legal_acreage"] for r in recs if (r.get("legal_acreage") or 0) > 0]
    split = sum(1 for r in recs if r.get("land_val") and r.get("imprv_val") is not None)
    print(f"\n{len(recs):,} records, {len(by_id):,} keyed on {key}")
    print(f"  with acreage > 0            {len(acres):,}")
    print(f"  with a land/improvement split {split:,}")
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()
