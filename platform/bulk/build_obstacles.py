#!/usr/bin/env python3
"""
build_obstacles — the tall structures near a Texas tract, from the FAA Digital
Obstacle File, pulled once:

    python3 platform/bulk/build_obstacles.py

    data/facilities/obstacles.geojson   the 12,003 Texas obstacles standing 200
                                        feet or more above ground, minus the two
                                        kinds ACRE already carries

WHY 200 FEET IS THE CUT. It is not a round number chosen for tidiness: 200 ft
above ground level is the threshold in 14 CFR 77.9(a) at which construction
anywhere in the United States requires notice to the FAA. Below it the DOF is
recording utility poles and fences; at and above it, every entry is a thing a
developer would have had to file about.

WHY WINDMILLS AND TRANSMISSION TOWERS ARE EXCLUDED. They are 36,860 of Texas's
68,477 obstacles and ACRE already stamps both from better sources — turbines
from the U.S. Wind Turbine Database with their project and megawatts, and
transmission from HIFLD with its voltage. Carrying them again would triple the
layer to say the same thing worse.

WHAT IS LEFT IS WHAT IS NEW: 10,165 communication and broadcast towers, 717
tall buildings, 519 industrial stacks, 245 meteorological towers (which are
where somebody is measuring wind before building a farm), refineries, plants,
cranes and grain elevators.

THE EXTREME HEIGHTS ARE REAL. A 14,675 ft entry at El Sauz and a 9,300 ft one
at Marfa are tethered aerostats on the border, and the five 2,000 ft towers are
broadcast masts. Unlike the bridge, crossing and enforcement sources, nothing
here needed a plausibility filter — which is worth saying, because the habit of
adding one anyway would have deleted four true facts.

WHAT THIS IS NOT. An obstacle is a structure the FAA has a record of, at the
accuracy code the record carries; several are located to the nearest second of
arc, which is about 30 m. It is not a lease, not an easement, and its presence
says nothing about whether the tower's guy wires cross the tract next door.

FAA, public domain (aeronav.faa.gov/Obst_Data).
"""
from __future__ import annotations
import argparse, io, os, ssl, sys, urllib.request, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, FACILITIES                     # noqa: E402

DOF = "https://aeronav.faa.gov/Obst_Data/DAILY_DOF_DAT.ZIP"
MEMBER = "DOF.DAT"
_CA = "/root/.ccr/ca-bundle.crt"

# 14 CFR 77.9(a): notice to the FAA is required for construction more than 200
# feet above ground level, anywhere. The DOF below that line is poles and
# fences; at and above it, every entry is a thing somebody had to file about.
MIN_AGL_FT = 200

# Already stamped from better sources — turbines by build_wind (USWTDB, with the
# project and its megawatts), transmission by build_electric (HIFLD, with kV).
COVERED_ELSEWHERE = ("WINDMILL", "T-L TWR")

# Fixed-width columns, derived by slicing real records rather than from a
# remembered spec, and checked against three Texas rows in the suite.
COLS = {"oas": (0, 9), "verify": (10, 11), "state": (15, 17), "city": (18, 34),
        "lat": (35, 47), "lon": (48, 61), "kind": (62, 80),
        "agl": (83, 88), "amsl": (89, 94), "light": (95, 96), "acc_h": (97, 98)}

# Item 10 of the DOF: how the obstacle is lit at night. A buyer reading "red
# strobe 1.2 km north" is reading a thing they will see from the site.
LIGHTING = {"R": "red", "D": "medium-intensity white strobe",
            "H": "high-intensity white strobe", "M": "medium-intensity strobe",
            "S": "flashing", "F": "flood", "C": "dual red and white strobe",
            "W": "synchronised red/strobe", "N": "unlit", "U": "unknown"}


def dms(v: str) -> float | None:
    """'30 10 45.00N' and '088 04 39.00W' to decimal degrees, signed."""
    v = (v or "").strip()
    if len(v) < 4:
        return None
    hemi, body = v[-1].upper(), v[:-1].strip()
    parts = body.split()
    if len(parts) != 3 or hemi not in "NSEW":
        return None
    try:
        d, m, s = float(parts[0]), float(parts[1]), float(parts[2])
    except ValueError:
        return None
    if m >= 60 or s >= 60:
        return None
    deg = d + m / 60.0 + s / 3600.0
    return -deg if hemi in "SW" else deg


def _int(v) -> int | None:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def download(dest: str) -> str:
    if os.path.exists(dest):
        print(f"  using cached {os.path.basename(dest)} "
              f"({os.path.getsize(dest) / 1e6:.0f} MB)")
        return dest
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(DOF, headers={"User-Agent": "Mozilla/5.0"})
    print("  downloading the daily DOF (~15 MB) …")
    with urllib.request.urlopen(req, timeout=900, context=ctx) as fh, open(dest, "wb") as out:
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    return dest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default=os.path.join(FACILITIES, ".dof.zip"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    print("FAA Digital Obstacle File (Texas) → data/facilities/obstacles.geojson")
    os.makedirs(os.path.dirname(a.zip), exist_ok=True)
    download(a.zip)

    def col(line, name):
        lo, hi = COLS[name]
        return line[lo:hi].strip()

    feats, seen, currency = [], 0, None
    drop = {"covered elsewhere": 0, "under 200 ft": 0, "no coordinate": 0}
    with zipfile.ZipFile(a.zip) as z, z.open(MEMBER) as fh:
        for i, line in enumerate(io.TextIOWrapper(fh, encoding="latin-1")):
            if i == 0 and "CURRENCY DATE" in line:
                currency = line.split("=", 1)[1].strip()
            if i < 4 or col(line, "state") != "TX":
                continue
            seen += 1
            kind = col(line, "kind")
            if kind in COVERED_ELSEWHERE:
                drop["covered elsewhere"] += 1
                continue
            agl = _int(col(line, "agl"))
            if agl is None or agl < MIN_AGL_FT:
                drop["under 200 ft"] += 1
                continue
            lat, lon = dms(col(line, "lat")), dms(col(line, "lon"))
            if lat is None or lon is None:
                drop["no coordinate"] += 1
                continue
            feats.append({"type": "Feature",
                          "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                          "properties": {
                              "KIND": "obstacle",
                              "NAME": f"{kind.title()} {agl:,} ft"
                                      + (f", {col(line, 'city').title()}" if col(line, "city") else ""),
                              "OAS": col(line, "oas") or None,
                              "TYPE": kind or None,
                              "CITY": col(line, "city").title() or None,
                              "AGL_FT": agl,
                              "AMSL_FT": _int(col(line, "amsl")),
                              "LIGHTING": LIGHTING.get(col(line, "light")),
                              "VERIFIED": col(line, "verify") == "O",
                          }})

    print(f"  currency date {currency}; {seen:,} Texas obstacles in the file")
    for k, v in drop.items():
        if v:
            print(f"  dropped {v:>7,}  {k}")
    tallest = max(feats, key=lambda f: f["properties"]["AGL_FT"]) if feats else None
    print(f"  kept {len(feats):,} standing {MIN_AGL_FT} ft or more"
          + (f"; tallest {tallest['properties']['NAME']}" if tallest else ""))
    if a.dry_run:
        return
    _write(os.path.join(FACILITIES, "obstacles.geojson"), feats,
           {"source": "FAA Digital Obstacle File (DAILY_DOF_DAT)", "url": DOF,
            "currency_date": currency, "license": "public domain (FAA)",
            "kept": f"{MIN_AGL_FT} ft AGL and above — the 14 CFR 77.9(a) notice "
                    f"threshold — excluding wind turbines and transmission towers, "
                    f"which ACRE stamps from USWTDB and HIFLD",
            "note": "an FAA record of a structure at the accuracy its record carries; "
                    "not a lease, not an easement, and silent about guy wires"})


if __name__ == "__main__":
    main()
