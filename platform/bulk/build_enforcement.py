#!/usr/bin/env python3
"""
build_enforcement — the Texas facilities a regulator has actually ACTED on,
from EPA's ECHO exporter, pulled once:

    python3 platform/bulk/build_enforcement.py

    data/facilities/enforcement.geojson   the ~7,200 Texas facilities carrying a
                                          formal enforcement action, a penalty,
                                          or a year or more in non-compliance

WHY THIS IS NOT build_tceq. That layer answers "is there a listed site near
here" — a registry entry, which is a fact about paperwork. This one answers a
different and sharper question: has an agency taken ACTION here. A landfill on
a list is background; a facility 400 m away that has paid four penalties and
spent eleven of the last twelve quarters in non-compliance is a neighbour, and
for an industrial buyer it is also a signal about how closely the region is
regulated. Texas's 7,167 such facilities carry $598 million in penalties
between them.

WHY THE BULK FILE AND NOT THE API. ECHO's REST search accepts p_fea, p_qiv,
p_pen and friends and SILENTLY IGNORES them: every one of those returns the
same 345,594 unfiltered Texas rows, which a caller who trusted the parameter
name would have shipped as "facilities with formal enforcement actions". The
exporter file has no such trap — it is the same data with the columns exposed,
and the filtering happens here where it can be read.

WHAT IS DELIBERATELY ABSENT. FAC_SNC_FLG, EPA's significant-non-compliance
flag, is 'N' on all 170,713 Texas rows; carrying it would add a field that is
always false. The SNC signal that does exist in Texas is FAC_PROGRAMS_WITH_SNC,
which names the programme, and that is what this layer keeps.

WHAT THIS IS NOT. An enforcement history is not contamination and not a
finding about the LAND. It says a regulated facility near this tract has a
compliance record, at a coordinate EPA derived from the facility's own
reporting — often its address. A Phase I is still the answer.

EPA ECHO, public domain (echo.epa.gov/tools/data-downloads).
"""
from __future__ import annotations
import argparse, csv, io, json, os, ssl, sys, urllib.request, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, FACILITIES                     # noqa: E402

ECHO = "https://echo.epa.gov/files/echodownloads/echo_exporter.zip"
MEMBER = "ECHO_EXPORTER.csv"
_CA = "/root/.ccr/ca-bundle.crt"

# The cut. A facility qualifies on ANY of these, and each is a thing a regulator
# DID rather than a thing a form says. Four quarters is a deliberate floor: 8,177
# Texas facilities have spent at least one quarter out of compliance, which is
# ordinary, while 5,032 have spent a year or more, which is a pattern.
MIN_QTRS_NC = 4

# Texas, generously boxed. ECHO's own Texas rows include facilities whose
# coordinates land in St. Tammany Parish, Kent County Delaware and St. Landry
# Parish. Each one kept would become the nearest enforcement record to whatever
# tract happens to sit near the bad point.
TX_BOX = (-107.0, 25.0, -93.0, 37.0)


def _num(v) -> float:
    try:
        return float(str(v).replace(",", "").replace("$", "").strip() or 0)
    except (TypeError, ValueError):
        return 0.0


def _int(v) -> int | None:
    n = _num(v)
    return int(n) if n else None


def qualifies(r: dict) -> bool:
    return (_num(r.get("FAC_FORMAL_ACTION_COUNT")) > 0
            or _num(r.get("FAC_PENALTY_COUNT")) > 0
            or _num(r.get("FAC_QTRS_WITH_NC")) >= MIN_QTRS_NC)


def download(dest: str) -> str:
    if os.path.exists(dest):
        print(f"  using cached {os.path.basename(dest)} "
              f"({os.path.getsize(dest) / 1e6:.0f} MB)")
        return dest
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(ECHO, headers={"User-Agent": "Mozilla/5.0"})
    print("  downloading the ECHO exporter (~430 MB) …")
    with urllib.request.urlopen(req, timeout=1800, context=ctx) as fh, open(dest, "wb") as out:
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    return dest


def texas_rows(zip_path: str):
    """Stream the member. It unpacks to 2.1 GB and 3.2 million rows; extracting
    it would spend the session's whole disk allowance on data we throw away."""
    with zipfile.ZipFile(zip_path) as z, z.open(MEMBER) as fh:
        for r in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace")):
            if r.get("FAC_STATE") == "TX":
                yield r


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default=os.path.join(FACILITIES, ".echo_exporter.zip"),
                    help="where to cache the 430 MB download")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    print("EPA ECHO exporter (Texas) → data/facilities/enforcement.geojson")
    os.makedirs(os.path.dirname(a.zip), exist_ok=True)
    download(a.zip)

    feats, seen, drop = [], 0, {"no action taken": 0, "no coordinate": 0, "off Texas": 0}
    for r in texas_rows(a.zip):
        seen += 1
        if not qualifies(r):
            drop["no action taken"] += 1
            continue
        try:
            lat, lon = float(r["FAC_LAT"]), float(r["FAC_LONG"])
        except (TypeError, ValueError, KeyError):
            drop["no coordinate"] += 1
            continue
        if not (TX_BOX[0] <= lon <= TX_BOX[2] and TX_BOX[1] <= lat <= TX_BOX[3]):
            drop["off Texas"] += 1
            continue
        feats.append({"type": "Feature",
                      "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                      "properties": {
                          "KIND": "enforcement",
                          "NAME": (r.get("FAC_NAME") or "").strip() or "unnamed facility",
                          "REGISTRY_ID": (r.get("REGISTRY_ID") or "").strip() or None,
                          "COUNTY": (r.get("FAC_COUNTY") or "").strip().title() or None,
                          "ACTIVE": r.get("FAC_ACTIVE_FLAG") == "Y",
                          "FORMAL_ACTIONS": _int(r.get("FAC_FORMAL_ACTION_COUNT")),
                          "LAST_FORMAL_ACTION": (r.get("FAC_DATE_LAST_FORMAL_ACTION") or "").strip() or None,
                          "PENALTY_COUNT": _int(r.get("FAC_PENALTY_COUNT")),
                          "PENALTIES_USD": int(_num(r.get("FAC_TOTAL_PENALTIES"))) or None,
                          "LAST_PENALTY": (r.get("FAC_DATE_LAST_PENALTY") or "").strip() or None,
                          "QTRS_IN_NC": _int(r.get("FAC_QTRS_WITH_NC")),
                          "SNC_PROGRAMS": (r.get("FAC_PROGRAMS_WITH_SNC") or "").strip() or None,
                          "LAST_INSPECTION": (r.get("FAC_DATE_LAST_INSPECTION") or "").strip() or None,
                      }})

    print(f"  {seen:,} Texas facilities in the exporter")
    for k, v in drop.items():
        if v:
            print(f"  dropped {v:>7,}  {k}")
    pen = sum(f["properties"]["PENALTIES_USD"] or 0 for f in feats)
    print(f"  kept {len(feats):,} with an action on the record — "
          f"{sum(1 for f in feats if f['properties']['PENALTY_COUNT']):,} have paid a penalty, "
          f"${pen:,} in total")
    if a.dry_run:
        return
    _write(os.path.join(FACILITIES, "enforcement.geojson"), feats,
           {"source": "EPA ECHO exporter (ECHO_EXPORTER.csv)", "url": ECHO,
            "license": "public domain (US EPA)",
            "kept": f"formal action, or a penalty, or {MIN_QTRS_NC}+ quarters in non-compliance",
            "note": "an enforcement record is about a FACILITY's compliance, not about "
                    "the land near it; EPA's coordinate is often the facility's address"})


if __name__ == "__main__":
    main()
