#!/usr/bin/env python3
"""
build_remediation_sites — the sites of three TCEQ Remediation Division programs, from TCEQ's own map layers: the
Voluntary Cleanup Program (VCP), Industrial and Hazardous Waste Corrective Action (IHWCA) and the Innocent
Owner/Operator Program (IOP):

    python3 platform/bulk/build_remediation_sites.py

    data/water/remediation_sites.json   one record per site per program, keyed by the program and TCEQ's site id

WHAT EACH PROGRAM IS, in the layers' own descriptions (gisweb.tceq.texas.gov, Public/VCP, Public/IHWCA and
Public/IOP, layer 0 of each):
- VCP, "established by the Texas Legislature in 1995 ... to encourage the cleanup of contaminated sites in Texas ...
  all non-responsible parties, including future lenders and landowners, receive protection from liability to the
  state of Texas for cleanup of sites under the VCP ... once a VCP certificate of completion is issued".
- IOP, which "provides a certificate to an innocent owner or operator if their property is contaminated as a result of
  a release or migration of contaminants from a source or sources not located on the property"; "unlike the VCP
  release of liability, IOCs are not transferable to future owners/operators".
- IHWCA, remediation at industrial and hazardous waste facilities "which have released hazardous contaminants to the
  environmental media", under a permit's compliance plan, a post-closure care order or an enforcement order.

WHAT IS READ. From each layer, held to its own count: OBJECTID, the program's site id, the regulated entity's number
(RN), the county, TCEQ's point (LAT_DD, LONG_DD), TCEQ's code for how the point was obtained (HORZ_METH) and the date it
was collected (HORZ_DATE). Never the site's name, address, address description, city or ZIP, or the free-text
description of the point: a site can be a person's property.

WHAT IS NOT HELD. No layer carries a site's status, or whether TCEQ issued a certificate: a site on the VCP map may have
finished its cleanup, withdrawn or still be in the program. A reader names a site as one in the program, never as clean
and never as contaminated now.

WHERE. TCEQ's point, with the decimals the layer publishes (positions.keep). A point outside Texas is no position. A
point more than a mile outside the county the layer gives the site (countyplace) is kept and never measured from.
HORZ_DATE 19010101 is a placeholder and counts as undated. A site id listed twice in one layer, a layer read short of
its count, or fewer sites than the floor stops the build; a 403 or 407 stops it at once and is never retried.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import countyplace                                                 # noqa: E402
import storeio                                                     # noqa: E402
from arcgis_pull import query                                      # noqa: E402  the network rule for map services
from positions import Tally, keep                                  # noqa: E402  the layers' published precision

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "remediation_sites.json")
BASE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/{}/MapServer/0"
# The program, its layer, its id field and the fewest sites a read may hold (about nine tenths of 2026-11-07's count).
PROGRAMS = {
    "vcp": {"layer": "VCP", "id": "VCP_ID", "min": 2900,
            "name": "Voluntary Cleanup Program"},
    "ihwca": {"layer": "IHWCA", "id": "IHWCA_ID", "min": 5100,
              "name": "Industrial and Hazardous Waste Corrective Action"},
    "iop": {"layer": "IOP", "id": "IOP_ID", "min": 1200,
            "name": "Innocent Owner/Operator Program"},
}
PAGE = 1000
SHARED = 3
_RN = re.compile(r"^RN\d{9}$")
_SID = re.compile(r"^[A-Z]?\d{1,6}$")
PLACEHOLDER_DAY = "19010101"


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def _in_texas(y: float, x: float) -> bool:
    return 25.0 < y < 37.0 and -107.0 < x < -93.0


def fields(prog: str) -> tuple:
    return ("OBJECTID", PROGRAMS[prog]["id"], "RN", "COUNTY", "LAT_DD", "LONG_DD", "HORZ_METH", "HORZ_DATE")


def rows(prog: str) -> list[dict]:
    """Every site on one program's layer, fields() only, held to the layer's own count."""
    url = BASE.format(PROGRAMS[prog]["layer"])
    n = int(query(url, {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < n:
        d = query(url, {"where": "1=1", "outFields": ",".join(fields(prog)), "returnGeometry": "false",
                        "orderByFields": "OBJECTID", "resultOffset": len(out), "resultRecordCount": PAGE, "f": "json"})
        got = [f.get("attributes") or {} for f in d.get("features") or []]
        if not got:
            raise RuntimeError(f"TCEQ's {PROGRAMS[prog]['layer']} layer stopped at {len(out):,} of the {n:,} sites it "
                               "counts; nothing is written")
        out.extend(got)
    if n < 0 or len(out) != n or len({r.get("OBJECTID") for r in out}) != n:
        raise RuntimeError(f"{len(out):,} sites read against the {n:,} TCEQ's {PROGRAMS[prog]['layer']} layer counts; "
                           "nothing is written")
    return out


def records(prog: str, raw: list[dict]) -> tuple[list[dict], dict]:
    """The store's records for one program and what the read found: a site id that is not one, or one listed twice,
    stops the build; a point outside Texas is kept without a position."""
    idf = PROGRAMS[prog]["id"]
    recs: list[dict] = []
    seen: set[str] = set()
    tally = Tally()
    years: list[int] = []
    undated = outside = 0
    for a in raw:
        sid = _s(a.get(idf)).upper()
        if sid.endswith(".0"):
            sid = sid[:-2]
        if not _SID.match(sid):
            raise RuntimeError(f"TCEQ's {PROGRAMS[prog]['layer']} layer lists a site id {sid!r}; nothing is written")
        if sid in seen:
            raise RuntimeError(f"TCEQ's {PROGRAMS[prog]['layer']} layer lists site {sid} twice; nothing is written")
        seen.add(sid)
        rn = _s(a.get("RN")).upper()
        try:
            y, x = keep(a.get("LAT_DD")), keep(a.get("LONG_DD"))
        except (TypeError, ValueError):
            y = x = None
        if y is None or x is None or not _in_texas(y, x):
            outside += 1
            y = x = None
        else:
            tally.add(a.get("LAT_DD"), a.get("LONG_DD"))
        day = _s(a.get("HORZ_DATE"))
        if re.match(r"^(19|20)\d{6}$", day) and day != PLACEHOLDER_DAY:
            years.append(int(day[:4]))
        else:
            undated += 1
        recs.append({"program": prog, "id": sid, "rn": rn if _RN.match(rn) else None,
                     "county": _s(a.get("COUNTY")).title() or None, "lat": y, "lon": x,
                     "method": _s(a.get("HORZ_METH")) or None, "shared_by": None, "off_county_mi": None})
    return recs, {"sites": len(recs), "outside_texas": outside, "decimals_published": tally.meta(),
                  "collected": {"before_2000": sum(1 for y in years if y < 2000),
                                "from_2000": sum(1 for y in years if y >= 2000), "undated": undated,
                                "first_year": min(years) if years else None,
                                "last_year": max(years) if years else None}}


def place(recs: list[dict], off) -> None:
    """The county test and the shared point, in place: off_county_mi from countyplace, and shared_by where the layers
    put SHARED or more regulated entities on one point (to five decimals), which may mark a town or a street."""
    at: dict[tuple, set] = {}
    for r in recs:
        if r["lat"] is None:
            continue
        r["off_county_mi"] = off(r["county"], r["lat"], r["lon"]) if r["county"] else None
        at.setdefault((round(r["lat"], 5), round(r["lon"], 5)), set()).add(r["rn"] or f"{r['program']} {r['id']}")
    for r in recs:
        if r["lat"] is not None:
            k = len(at[(round(r["lat"], 5), round(r["lon"], 5))])
            r["shared_by"] = k if k >= SHARED else None


def placed(r: dict) -> bool:
    """A point the reader measures from: inside the county the layer gives the site, to a mile."""
    return r["off_county_mi"] is not None and r["off_county_mi"] <= countyplace.CONFLICT_MI


def build() -> dict:
    today = _dt.date.today().isoformat()
    recs: list[dict] = []
    reads: dict[str, dict] = {}
    for prog, p in PROGRAMS.items():
        got, info = records(prog, rows(prog))
        if len(got) < p["min"]:
            raise RuntimeError(f"TCEQ's {p['layer']} layer holds {len(got)} sites, fewer than {p['min']}; nothing is "
                               "written")
        recs.extend(got)
        reads[prog] = info
    place(recs, countyplace.miles_outside())
    by = {}
    for prog in PROGRAMS:
        rs = [r for r in recs if r["program"] == prog]
        meth: dict[str, int] = {}
        for r in rs:
            meth[r["method"] or "none"] = meth.get(r["method"] or "none", 0) + 1
        by[prog] = dict(reads[prog], placed=sum(1 for r in rs if placed(r)),
                        outside_own_county_over_1mi=sum(1 for r in rs if r["off_county_mi"] is not None
                                                        and r["off_county_mi"] > countyplace.CONFLICT_MI),
                        county_not_held=sum(1 for r in rs if r["lat"] is not None and r["off_county_mi"] is None),
                        on_a_shared_point=sum(1 for r in rs if r["shared_by"]),
                        methods=dict(sorted(meth.items(), key=lambda kv: -kv[1])))
    rn_programs: dict[str, set] = {}
    for r in recs:
        if r["rn"]:
            rn_programs.setdefault(r["rn"], set()).add(r["program"])
    return {
        "meta": {
            "source": "Texas Commission on Environmental Quality, Remediation Division program layers on TCEQ's public "
                      "map service (gisweb.tceq.texas.gov): Voluntary Cleanup Program, Industrial and Hazardous Waste "
                      "Corrective Action, Innocent Owner/Operator Program",
            "layers": {k: BASE.format(v["layer"]) for k, v in PROGRAMS.items()},
            "programs": {k: v["name"] for k, v in PROGRAMS.items()},
            "retrieved": today,
            "sites": len(recs),
            "by_program": by,
            "rn_in_more_than_one_program": sum(1 for v in rn_programs.values() if len(v) > 1),
            "not_read": "the site's name, address, address description, city and ZIP, and the free-text description "
                        "of its point",
            "not_held": "a site's status or whether TCEQ issued a certificate: a site on a program's layer may have "
                        "finished, withdrawn or still be in the program",
            "position": "TCEQ's point with its code for how the point was obtained (HORZ_METH); one more than a mile "
                        "outside the county the layer gives the site is kept and never measured from",
            "acknowledgment": "Acknowledgment of the Texas Commission on Environmental Quality in products derived from "
                              "this dataset would be appreciated (the layers' copyright text)",
        },
        "sites": sorted(recs, key=lambda r: (r["program"], r["id"])),
    }


def main() -> int:
    store = build()
    storeio.write_json(OUT_PATH, store)
    m = store["meta"]
    print(f"→ {OUT_PATH}: {m['sites']:,} sites; " + "; ".join(
        f"{k} {v['sites']:,} ({v['placed']:,} placed, {v['outside_own_county_over_1mi']} over a mile outside their "
        f"county, {v['on_a_shared_point']} on a shared point)" for k, v in m["by_program"].items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
