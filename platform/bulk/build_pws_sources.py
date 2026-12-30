#!/usr/bin/env python3
"""TCEQ's mapped public water system sources — the wells and surface intakes
its Source Water Assessment and Protection program keeps — → data/water/pws_sources.json.

What. TCEQ publishes, on its public GIS server, the point locations of every
public water system source it maps: 18,595 groundwater wells (system id and
name, the state well number, the aquifer TCEQ assigns, the well depth and
who reported it, the drill date, the operational status) and 529 surface
water intakes (system id and name, the water body, status). TWDB's record of
the same well, by the state well number TCEQ files, names the aquifer and
gives the day it has the well drilled (drilled_twdb). The layer was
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

THE DRILL DATE IS TEXT, YYYYMMDD ("19720215"). The first version of this file
read it as milliseconds since 1970: 16,159 of the 18,595 wells said 1970-01-01
and 2,288 said 1970-01-02 (which is what 99999999, a date nobody knows, comes
to), and the site line told nearly every well as "drilled 1970". Those days are
gone from the store; TCEQ's own come back with the next reading of the layer.

Usage:
  python3 platform/bulk/build_pws_sources.py [--no-download]
  python3 platform/bulk/build_pws_sources.py --kept     # TCEQ's rows as the store on file has them, with TWDB's tables
                                                        # joined anew: while the server may not be read, or its status
                                                        # codes have changed
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP  # noqa: E402
from build_pws_source_wells import separation_m  # noqa: E402

VERSION = "pws-sources-2"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "pws_sources.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "tceq_pws_sources")
BASE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/PWS/MapServer"
WELLS, INTAKES = BASE + "/2", BASE + "/1"


def _s(v) -> str:
    return str(v).strip() if v not in (None, "") else ""


def _day(v) -> str | None:
    """A drill date as TCEQ writes it, YYYYMMDD, as far as it is known: "19720215" → 1972-02-15, "19720200" →
    1972-02, "19720000" → 1972. "99999999", a year with a "?" in it and any other text → None. An Esri date
    (milliseconds since 1970, nine digits and more) is read too, should the layer ever carry one."""
    s = _s(v)
    if re.fullmatch(r"-?\d{9,}", s):
        try:
            return _dt.datetime.fromtimestamp(int(s) / 1000, _dt.timezone.utc).date().isoformat()
        except (ValueError, OverflowError, OSError):
            return None
    m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)", s)
    if not m or not 1800 <= int(m[1]) <= _dt.date.today().year:
        return None
    try:
        return _dt.date(int(m[1]), int(m[2]), int(m[3])).isoformat()
    except ValueError:
        return f"{m[1]}-{m[2]}" if 1 <= int(m[2]) <= 12 else m[1]


GWDB_WELLS = os.path.join(ROOT, "data", "gwdb", "wells.parquet")
SAME_WELL_M = 1000.0      # TWDB's day is taken where the two agencies' own coordinates lie this near each other


def days_from_gwdb(path: str = GWDB_WELLS) -> dict:
    """{state well number: (the day TWDB has the well drilled, lat, lon)}, of the wells that TWDB dates."""
    if not os.path.exists(path):
        return {}
    try:
        import pyarrow.parquet as pq
    except ImportError:
        return {}
    t = pq.read_table(path, columns=["well", "drilled", "lat", "lon"]).to_pydict()
    return {str(w): (d, lat, lon) for w, d, lat, lon in zip(t["well"], t["drilled"], t["lat"], t["lon"]) if d}


def join_twdb(wells: list[dict], names: dict, days: dict) -> list[dict]:
    """TWDB's part of each well: the name of the aquifer whose code TCEQ files, and the day TWDB has the well of the
    same number drilled."""
    for w in wells:
        w["aquifer_name"] = names.get(w["aquifer"], "")
        day, lat, lon = days.get(w["state_well_no"] or None) or (None, None, None)
        apart = separation_m(w["lat"], w["lon"], lat, lon)
        w["drilled_twdb"] = day if apart is not None and apart <= SAME_WELL_M else None
    return wells


def kept_rows(path: str) -> dict:
    """TCEQ's rows as the store on file has them. The first version's drill dates were no dates and are left out."""
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    if d["meta"]["version"] == "pws-sources-1":
        for w in d["wells"]:
            w["drilled"] = None
    return d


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


def normalize_wells(feats: list[dict], names: dict | None = None, days: dict | None = None) -> list[dict]:
    """names: {aquifer code: name} (aquifer_names_from_gwdb); a code the
    table does not name is kept as the code alone. days: days_from_gwdb."""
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
        out.append({"pws_id": pws, "system": _s(a.get("SYS_NAME")), "kind": "well",
                    "aquifer": _s(a.get("AQUIFER")), "aquifer_name": "",
                    "depth_ft": depth, "depth_source": _s(a.get("DEPTH_AGEN")), "drilled": _day(a.get("DRILL_DATE")),
                    "status": _s(a.get("OPSTAT")), "state_well_no": _s(a.get("ST_WELL_NO")), "lat": pt[0], "lon": pt[1]})
    out.sort(key=lambda w: (w["pws_id"], w["state_well_no"], w["lat"], w["lon"]))
    return join_twdb(out, names or {}, days or {})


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


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True, kept: bool = False,
          gwdb: str = GWDB_WELLS) -> dict:
    names, days = aquifer_names_from_gwdb(gwdb), days_from_gwdb(gwdb)
    retrieved = _dt.date.today().isoformat()
    if kept:
        if not names or not days:
            raise SystemExit(f"{gwdb} is missing or cannot be read here: --kept joins TWDB's tables anew")
        d = kept_rows(out_path)
        wells, intakes, retrieved = join_twdb(d["wells"], names, days), d["intakes"], d["meta"]["retrieved"]
    else:
        wells = normalize_wells(AP.pull(WELLS, os.path.join(raw_dir, "wells"), do_download, page=2000, precision=8),
                                names, days)
        intakes = normalize_intakes(AP.pull(INTAKES, os.path.join(raw_dir, "intakes"), do_download,
                                            page=2000, precision=8))
    check_status_codes(wells)
    from collections import Counter
    meta = {"version": VERSION, "retrieved": retrieved, "sources": {"wells": WELLS, "intakes": INTAKES},
            "wells": len(wells), "intakes": len(intakes), "systems": len({w["pws_id"] for w in wells} | {i["pws_id"] for i in intakes}),
            "wells_with_depth": sum(1 for w in wells if w["depth_ft"]), "wells_with_aquifer": sum(1 for w in wells if w["aquifer"]),
            "aquifer_codes_named": sum(1 for w in wells if w["aquifer_name"]),
            "wells_dated_by_tceq": sum(1 for w in wells if w["drilled"]),
            "wells_dated_by_twdb": sum(1 for w in wells if w["drilled_twdb"]),
            "drill_dates": ("drilled is TCEQ's own date; drilled_twdb the day TWDB's groundwater database has the "
                            "well of the same state well number drilled, where the two agencies' coordinates lie "
                            f"within {SAME_WELL_M:,.0f} m of each other "
                            "(data/gwdb/wells.parquet)" + ("" if any(w["drilled"] for w in wells) else
                            f". TCEQ's own dates as read on {retrieved} were misread as clock counts and are left out "
                            "until its layer is read again")),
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
    ap.add_argument("--kept", action="store_true", help="TCEQ's rows from the store on file, TWDB's tables joined anew")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download, kept=a.kept)
    print(f"{m['wells']:,} PWS wells ({m['wells_with_depth']:,} with a depth, "
          f"{m['wells_with_aquifer']:,} with an aquifer, "
          f"{m['wells_dated_by_tceq']:,} dated by TCEQ, {m['wells_dated_by_twdb']:,} by TWDB), "
          f"{m['intakes']:,} surface intakes, {m['systems']:,} systems → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
