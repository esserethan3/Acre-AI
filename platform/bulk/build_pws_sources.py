#!/usr/bin/env python3
"""TCEQ's mapped public water system sources — the wells and surface intakes
its Source Water Assessment and Protection program keeps — → data/water/pws_sources.json.

What. TCEQ publishes, on its public GIS server, the point locations of every
public water system source it maps: 18,595 groundwater wells (system id and
name, the state well number, the aquifer TCEQ assigns, the well depth and
who reported it, the drill date, the operational status) and 529 surface
water intakes (system id and name, the water body, status). The layer was
"developed to support the TCEQ's Source Water Assessment and Protection
Program (SWAP)" — the agency's own words in the service description.

What it is not. A mapped source is where a system draws water, as TCEQ
recorded it; it says nothing about how much the source yields, whether the
system has capacity to serve anyone else, or about water under a nearby
parcel. A well's aquifer and depth are the system's, not a neighbour's. The
site line (pwssources.py) says so.

Sources (read 2026-09-16):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/PWS/MapServer/2  (Wells)
  https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/PWS/MapServer/1  (Surface Intakes)

Usage:
  python3 platform/bulk/build_pws_sources.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP  # noqa: E402

VERSION = "pws-sources-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "pws_sources.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "tceq_pws_sources")
BASE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/PWS/MapServer"
WELLS, INTAKES = BASE + "/2", BASE + "/1"


def _s(v) -> str:
    return str(v).strip() if v not in (None, "") else ""


def _date(v) -> str | None:
    """Esri epoch milliseconds or a text date → ISO date, else None."""
    if v in (None, ""):
        return None
    try:
        return _dt.datetime.fromtimestamp(int(v) / 1000, _dt.timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return _s(v)[:10] or None


GWDB_WELLS = os.path.join(ROOT, "data", "gwdb", "wells.parquet")


def aquifer_names_from_gwdb(path: str = GWDB_WELLS, min_share: float = 0.6) -> dict:
    """{aquifer code: TWDB aquifer name} read from TWDB's own groundwater
    database (build_gwdb.py): the name TWDB assigns most often to the wells
    carrying that code, kept only where that name covers at least
    min_share of them (121EVGL → Gulf Coast on 2026-09-16). USGS's code
    table stopped answering as RDB, and TCEQ's codes are the same USGS
    style, so TWDB's usage is the reference. A code TWDB never assigns
    stays a code."""
    if not os.path.exists(path):
        return {}
    try:
        import pyarrow.parquet as pq
    except ImportError:
        return {}
    from collections import Counter, defaultdict
    t = pq.read_table(path, columns=["aquifer_code", "aquifer"])
    by: dict = defaultdict(Counter)
    for code, name in zip(t.column("aquifer_code").to_pylist(), t.column("aquifer").to_pylist()):
        c, n = str(code or "").strip(), str(name or "").strip()
        if c and n and n.lower() not in ("unassigned", "other", "none"):
            by[c][n] += 1
    out = {}
    for c, cnt in by.items():
        name, k = cnt.most_common(1)[0]
        if k / sum(cnt.values()) >= min_share:
            out[c] = name
    return out


def normalize_wells(feats: list[dict], names: dict | None = None) -> list[dict]:
    """names: {aquifer code: name} (aquifer_names_from_gwdb); a code the
    table does not name is kept as the code alone."""
    names = names or {}
    out, seen = [], set()
    for f in feats:
        a = f.get("attributes") or {}
        pt = AP.point(f)
        if pt is None:
            continue
        pws = _s(a.get("PWS_ID"))
        if not pws:
            continue
        depth = a.get("WELL_DEPTH")
        try:
            depth = float(depth) if depth not in (None, "", 0, "0") else None
        except (TypeError, ValueError):
            depth = None
        key = (pws, _s(a.get("ST_WELL_NO")) or _s(a.get("OBJECTID")), pt)
        if key in seen:
            continue
        seen.add(key)
        code = _s(a.get("AQUIFER"))
        out.append({"pws_id": pws, "system": _s(a.get("SYS_NAME")), "kind": "well", "aquifer": code, "aquifer_name": names.get(code, ""),
                    "depth_ft": depth, "depth_source": _s(a.get("DEPTH_AGEN")), "drilled": _date(a.get("DRILL_DATE")),
                    "status": _s(a.get("OPSTAT")), "state_well_no": _s(a.get("ST_WELL_NO")), "lat": pt[0], "lon": pt[1]})
    out.sort(key=lambda w: (w["pws_id"], w["state_well_no"], w["lat"], w["lon"]))
    return out


def normalize_intakes(feats: list[dict]) -> list[dict]:
    out, seen = [], set()
    for f in feats:
        a = f.get("attributes") or {}
        pt = AP.point(f)
        if pt is None:
            continue
        pws = _s(a.get("PWS_ID"))
        if not pws:
            continue
        key = (pws, _s(a.get("WATERBODY")), pt)
        if key in seen:
            continue
        seen.add(key)
        out.append({"pws_id": pws, "system": _s(a.get("SYS_NAME")), "kind": "intake", "waterbody": _s(a.get("WATERBODY")),
                    "status": _s(a.get("OPSTAT")), "lat": pt[0], "lon": pt[1]})
    out.sort(key=lambda w: (w["pws_id"], w["waterbody"], w["lat"], w["lon"]))
    return out


# TCEQ's status codes as the readers take them (platform/etl/pwswells.py counts "O" as operational, and
# build_pws_source_wells.py glosses "A" as abandoned). When the round-9 rebuild (step 80, 2026-11-02) read the layer
# again it had changed: 26,134 wells under 10,169 systems coded A 14,286, I 11,331, P 452 and 64 blank, with no "O" left,
# and the layer publishes no domain saying what the codes mean. Read with the old meanings every active well would count
# as abandoned and no well as operational, so a build stops on a code outside these until the new meanings are confirmed
# and the readers take them; the store on disk is kept.
STATUS_CODES = {"O", "P", "A", "E", "C", "T", "D", None, ""}


def check_status_codes(wells: list[dict]) -> None:
    from collections import Counter
    new = Counter(w["status"] for w in wells if w["status"] not in STATUS_CODES)
    if new or (wells and not any(w["status"] == "O" for w in wells)):
        raise SystemExit(f"TCEQ's well status codes have changed ({dict(Counter(w['status'] for w in wells).most_common(8))}; "
                         f"not read before: {dict(new)}): the readers' meanings (O operational, A abandoned) no longer hold. "
                         f"Confirm the codes' meanings and teach pwswells.py and build_pws_source_wells.py them before "
                         f"rebuilding; the store on disk is kept")


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    names = aquifer_names_from_gwdb()
    wells = normalize_wells(AP.pull(WELLS, os.path.join(raw_dir, "wells"), do_download, page=2000, precision=8), names)
    intakes = normalize_intakes(AP.pull(INTAKES, os.path.join(raw_dir, "intakes"), do_download, page=2000, precision=8))
    check_status_codes(wells)
    from collections import Counter
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "sources": {"wells": WELLS, "intakes": INTAKES},
            "wells": len(wells), "intakes": len(intakes), "systems": len({w["pws_id"] for w in wells} | {i["pws_id"] for i in intakes}),
            "wells_with_depth": sum(1 for w in wells if w["depth_ft"]), "wells_with_aquifer": sum(1 for w in wells if w["aquifer"]),
            "aquifer_codes_named": sum(1 for w in wells if w["aquifer_name"]),
            "aquifer_name_method": "the aquifer TWDB assigns most often (at least 60%) to wells carrying the code in its own groundwater database (data/gwdb/wells.parquet); a code TWDB never assigns stays a code",
            "status_codes": dict(Counter(w["status"] for w in wells).most_common(8)),
            "note": "TCEQ's mapped public water system sources (SWAP program): where each system draws water, with the well's aquifer, depth and status as TCEQ recorded them. Not a yield, not spare capacity, not a statement about water under a nearby parcel. Read at render time by pwssources.py."}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "wells": wells, "intakes": intakes}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['wells']:,} PWS wells ({m['wells_with_depth']:,} with a depth, {m['wells_with_aquifer']:,} with an aquifer), "
          f"{m['intakes']:,} surface intakes, {m['systems']:,} systems → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
