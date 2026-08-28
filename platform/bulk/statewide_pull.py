#!/usr/bin/env python3
"""
statewide_pull — every Texas county's parcels from TxGIO StratMap.

    python3 platform/bulk/statewide_pull.py --all
    python3 platform/bulk/statewide_pull.py --all --skip-larger-than 800

254 counties, ~9.4 GB of source ZIPs. Downloads one county, converts it, DELETES
the ZIP, moves on — peak disk is the JSON plus one ZIP, not the whole state.

NEVER OVERWRITES AN ENRICHED COUNTY. The fourteen counties already loaded carry
work that is not in StratMap and cannot be recovered by re-converting: corrected
Travis acreage, parcel boundaries, flood shares, slope, road distance, frontage,
jurisdiction, wells. Re-running the converter over them would silently destroy
all of it. Existing files are skipped unless --force names them explicitly.

A NOTE ON WHAT THIS BUYS. Coverage, not depth. county_rules.yaml carries
verified subdivision ordinances for 14 counties; the other 240 score on
statutory floors only and are flagged provisional. That distinction is the
product's whole argument — the same 40-acre tract yields 4 lots or 40 depending
on a county rule no vendor sells — so breadth is a reason to show the depth, not
a substitute for it.
"""

from __future__ import annotations
import argparse, json, os, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))

from txgio_pull import _get_json, API, _ctx, UA                   # noqa: E402
from stratmap_convert import convert                              # noqa: E402

SRC = os.path.join(ROOT, "cad_local", "src")


def catalogue() -> list[dict]:
    """Every per-county parcel file in the newest Land Parcels collection."""
    cols = [c for c in _get_json(f"{API}/collections/?search=parcel")["results"]
            if "land parcel" in (c.get("name", "").lower())]
    col = max(cols, key=lambda c: c.get("acquisition_date", ""))
    print(f"collection: {col['name']} ({col.get('acquisition_date')})")
    out, url = [], f"{API}/resources/?collection_id={col['collection_id']}"
    while url:
        d = _get_json(url)
        out += [r for r in d["results"] if "_lp.zip" in r["resource"]]
        url = d.get("next")
    return out


def county_of(res: dict) -> str:
    """StratMap names the file by FIPS; the human county name rides in
    area_type_name. Falls back to the FIPS so a record is never dropped for
    want of a label."""
    n = (res.get("area_type_name") or "").strip()
    return n.replace(" County", "").strip() or res["resource"].split("_")[-2]


def fetch(url: str, dest: str) -> bool:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, context=_ctx(), timeout=900) as r, \
                open(dest, "wb") as fh:
            while chunk := r.read(1 << 20):
                fh.write(chunk)
        return True
    except Exception as e:
        print(f"    download failed: {type(e).__name__} {e}")
        return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--skip-larger-than", type=float, default=None,
                    help="skip counties whose ZIP exceeds this many MB")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()
    if not args.all:
        sys.exit("--all")

    os.makedirs(SRC, exist_ok=True)
    res = catalogue()
    res.sort(key=lambda r: r.get("filesize") or 0)     # small counties first
    print(f"{len(res)} counties, "
          f"{sum(x.get('filesize') or 0 for x in res)/1e9:.1f} GB total\n")

    done = skipped = failed = 0
    for i, r in enumerate(res, 1):
        if args.limit and done >= args.limit:
            break
        county = county_of(r)
        mb = (r.get("filesize") or 0) / 1e6
        dest_json = os.path.join(args.cad_dir, f"{county}.json")
        if os.path.exists(dest_json):
            skipped += 1
            continue                       # enriched county — never clobber
        if args.skip_larger_than and mb > args.skip_larger_than:
            print(f"[{i:>3}/{len(res)}] {county:<18} {mb:>7.0f} MB  SKIPPED (too large)")
            skipped += 1
            continue
        zp = os.path.join(SRC, f"{county}.zip")
        t0 = time.time()
        if not fetch(r["resource"], zp):
            failed += 1
            continue
        try:
            convert(county, zp)
            done += 1
            print(f"[{i:>3}/{len(res)}] {county:<18} {mb:>7.0f} MB  "
                  f"{time.time()-t0:>5.0f}s  ok", flush=True)
        except Exception as e:
            failed += 1
            print(f"[{i:>3}/{len(res)}] {county:<18} convert failed: "
                  f"{type(e).__name__} {e}", flush=True)
        finally:
            # the ZIP is the bulk of the disk cost and is re-downloadable
            try:
                os.remove(zp)
            except OSError:
                pass

    print(f"\nconverted {done}, skipped {skipped} (already present or too large), "
          f"failed {failed}")


if __name__ == "__main__":
    main()
