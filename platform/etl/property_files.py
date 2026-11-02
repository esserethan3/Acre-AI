#!/usr/bin/env python3
"""
property_files — build every tract's property file ahead of time, so a tract's page opens on all the
county's records that run with it at once instead of matching the county's whole index on the click.
    python3 platform/etl/property_files.py --county Martin                 # every tract in cad_local/Martin.json
    python3 platform/etl/property_files.py --county Martin --apn 00351-00004-00100-000000
A property file (cad_local/property_files/<County>/<apn>.json) holds what instruments.for_tract_live
finds: the recorded instruments with their match label (EXACT, ABSTRACT, NAME ONLY) and why, the
index-book rows before 1993, the probate causes and land suits tied by a name in the tract's chain,
the surveys the tract lies in, and the roll owner. It carries the stamp of the files it was built
from; once the instrument, probate or court file changes, the portal matches live until it is rebuilt.
A summary of every tract's counts goes to cad_local/property_files/<County>/_index.json.
"""
from __future__ import annotations
import argparse, collections, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "portal"))
import instruments  # noqa: E402


def tracts(county: str) -> list[str]:
    import cadio
    return [str(k) for k, r in cadio.iter_records(os.path.join(ROOT, "cad_local", f"{county}.json")) if isinstance(r, dict) and not str(k).startswith("_")]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--apn", action="append")
    ap.add_argument("--workers", type=int, default=6, help="tracts whose surveys are fetched at once (the matching itself is one at a time)")
    a = ap.parse_args()
    apns = a.apn or tracts(a.county)
    t0 = time.time(); instruments.clerk_rows(a.county); instruments.court_index(a.county)
    print(f"{a.county}: {len(apns)} tracts; county files read in {time.time() - t0:.0f}s", flush=True)
    with ThreadPoolExecutor(max_workers=max(1, a.workers)) as ex:      # the survey layer is a web service: fetch ahead
        list(ex.map(lambda p: _safe(lambda: instruments.surveys_cached(a.county, p)), apns))
    idx_path = os.path.join(instruments.PROPERTY_FILES, a.county, "_index.json")
    index = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
    for i, apn in enumerate(apns, 1):
        t1 = time.time()
        try:
            t = instruments.for_tract_live(a.county, apn)
        except Exception as e:                                          # noqa: BLE001 - one tract failing leaves it to the live match
            print(f"{apn}: {type(e).__name__}: {str(e)[:200]}", flush=True); continue
        instruments.write_property_file(a.county, apn, t)
        by = collections.Counter(r["match"] for r in t["instruments"])
        index[apn] = {"instruments": len(t["instruments"]), "exact": by.get("EXACT", 0), "abstract": by.get("ABSTRACT", 0), "name_only": by.get("NAME ONLY", 0),
                      "index_book_rows": sum(1 for r in t["instruments"] if str(r["id"]).startswith("CIB-")), "probate": len(t["probate"]), "court": len(t["court"]),
                      "surveys": len(t["surveys"]), "built": time.strftime("%Y-%m-%d %H:%M")}
        if i % 25 == 0 or i == len(apns):
            json.dump(index, open(idx_path, "w"), indent=0)
            print(f"{i}/{len(apns)} tracts written ({time.time() - t1:.1f}s for the last)", flush=True)
    tot = collections.Counter()
    for v in index.values():
        tot.update({k: v[k] for k in ("instruments", "exact", "abstract", "name_only", "index_book_rows", "probate", "court")})
    none = sum(1 for v in index.values() if not v["instruments"])
    print(f"{a.county}: {len(index)} property files; {dict(tot)}; {none} tracts with no instrument", flush=True)


def _safe(f):
    try:
        return f()
    except Exception:                                                   # noqa: BLE001
        return None


if __name__ == "__main__":
    main()
