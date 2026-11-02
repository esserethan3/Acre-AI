#!/usr/bin/env python3
"""
build_bridges — every Texas bridge that constrains a truck, from the FHWA
National Bridge Inventory, pulled once:

    python3 platform/bulk/build_bridges.py            # latest year FHWA posts
    python3 platform/bulk/build_bridges.py --year 2024

    data/facilities/bridges.geojson   the RESTRICTING bridges only: posted for
                                      load, closed, or carrying a vertical
                                      clearance a truck would hit

WHY ONLY THE RESTRICTING ONES. Texas has ~57,000 bridges in the inventory and
almost all of them are open with no restriction; a layer of all of them would
be 20 MB of "a bridge exists here", which tells a buyer nothing. What matters
for an industrial tract is the opposite fact: a bridge on the way out that a
loaded truck may not cross. About 2,300 Texas bridges are posted or closed and
about 1,100 more carry a clearance under 30 m — those are the ones worth the
disk and the pass.

WHAT A POSTED BRIDGE MEANS. Item 41 'P' is posted for load: the county has
signed a weight limit lower than the legal load, and a truck over it is
committing an offence and, on the worse ones, risking the structure. 'K' is
closed outright. The operating rating (item 64) is the load the bridge can
carry under the rating engineer's method — a 3.6 metric tonne rating is a
bridge a single loaded gravel truck cannot legally cross. Ownership matters
for who can fix it: 1,491 of Texas's posted bridges are the COUNTY's, which is
a different conversation (and a different timescale) from a TxDOT structure.

WHAT THIS IS NOT. It is not a route. NBI gives a point, not a network, so this
layer supports "there is a posted bridge 1.2 km from this tract, on a road of
this name" and never "your trucks must cross it". Proving that needs a routed
network and the actual site access point, neither of which exists at screening
time. The pass says so in those words.

FHWA's inventory, public domain (www.fhwa.dot.gov/bridge/nbi/ascii.cfm).
"""
from __future__ import annotations
import argparse, csv, io, os, ssl, sys, urllib.error, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, FACILITIES                     # noqa: E402
from build_tx_map import FIPS_NAME                                  # noqa: E402

NBI = "https://www.fhwa.dot.gov/bridge/nbi/{year}/delimited/TX{yy}.txt"
_CA = "/root/.ccr/ca-bundle.crt"

# Item 41, structure open/posted/closed. Everything but 'A' is a restriction a
# truck driver would meet at the bridge; 'A' is open with no restriction.
STATUS = {"A": None, "B": "posting recommended", "D": "would be posted",
          "E": "open, temporary structure", "G": "not yet open",
          "K": "closed", "P": "posted for load", "R": "posted for other limits"}

# Item 10 / 53 code 99.99 m means "no clearance restriction"; a literal 0 is a
# missing code, not a bridge with no headroom. Anything at or above this is
# treated as unrestricted.
NO_CLEARANCE_LIMIT_M = 30.0
LOW_CLEARANCE_M = 4.9              # ~16 ft: below this a standard trailer is at risk

# Item 22, owner. Who would have to fund a replacement.
OWNER = {"01": "State highway agency", "02": "County highway agency",
         "03": "Town or township highway agency", "04": "City or municipal highway agency",
         "11": "State park or forest agency", "12": "Local park or forest agency",
         "21": "Other state agency", "25": "Other local agency", "26": "Private (other than railroad)",
         "27": "Railroad", "31": "State toll authority", "32": "Local toll authority",
         "62": "Bureau of Indian Affairs", "63": "Bureau of Fish and Wildlife",
         "64": "U.S. Forest Service", "66": "National Park Service", "67": "U.S. Army",
         "68": "U.S. Air Force", "69": "U.S. Navy", "70": "U.S. Army Corps of Engineers",
         "72": "Bureau of Reclamation", "73": "Metropolitan Washington Airports Service",
         "74": "Bureau of Land Management", "75": "Bureau of Indian Affairs (other)",
         "76": "Unknown", "80": "Unknown"}

MT_TO_US_TONS = 1.10231            # metric tonne -> US short ton
M_TO_FT = 3.28084


def _num(v):
    try:
        s = str(v).strip()
        return float(s) if s else None
    except ValueError:
        return None


def dms(v: str, wide: bool) -> float | None:
    """NBI items 16/17: DDMMSSss (latitude) and DDDMMSSss (longitude), as a
    fixed-width integer string. All-zero is 'not coded', not the Gulf of
    Guinea, and must come back None rather than as a point off West Africa."""
    v = (v or "").strip()
    if not v or set(v) <= {"0"}:
        return None
    v = v.zfill(9 if wide else 8)
    n = 3 if wide else 2
    try:
        d, m = int(v[:n]), int(v[n:n + 2])
        s = float(v[n + 2:n + 4]) + float(v[n + 4:n + 6]) / 100.0
    except ValueError:
        return None
    if m >= 60 or s >= 60:
        return None
    return d + m / 60.0 + s / 3600.0


def clearance_m(r: dict) -> float | None:
    """The lowest coded vertical clearance on or over the bridge, in metres, or
    None where the inventory says there is no restriction."""
    vals = [_num(r.get("MIN_VERT_CLR_010")), _num(r.get("VERT_CLR_OVER_MT_053"))]
    vals = [v for v in vals if v is not None and 0 < v < NO_CLEARANCE_LIMIT_M]
    return min(vals) if vals else None


def pull(year: int) -> list:
    url = NBI.format(year=year, yy=f"{year % 100:02d}")
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    b = urllib.request.urlopen(req, timeout=600, context=ctx).read()
    return list(csv.DictReader(io.StringIO(b.decode("utf-8", "replace"))))


def latest_year(start: int) -> tuple[int, list]:
    """FHWA posts a year some months into it; walk back until one answers."""
    last = None
    for year in range(start, start - 4, -1):
        try:
            return year, pull(year)
        except urllib.error.HTTPError as e:                 # 404 until posted
            last = e
            print(f"  {year}: not posted ({e.code})")
    raise SystemExit(f"no NBI year available back to {start - 3}: {last}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=None)
    args = ap.parse_args()

    print("FHWA National Bridge Inventory (Texas) → data/facilities/bridges.geojson")
    if args.year:
        year, rows = args.year, pull(args.year)
    else:
        from datetime import date
        year, rows = latest_year(date.today().year)
    print(f"  {year}: {len(rows):,} Texas structures in the inventory")

    feats, dropped, kinds = [], 0, {}
    for r in rows:
        status = STATUS.get(r.get("OPEN_CLOSED_POSTED_041", "").strip())
        clr = clearance_m(r)
        if status is None and clr is None:
            continue                                        # open, unrestricted: not our problem
        lat, lon = dms(r.get("LAT_016"), False), dms(r.get("LONG_017"), True)
        if lat is None or lon is None:
            dropped += 1
            continue
        lon = -abs(lon)                                     # Texas is west of Greenwich
        opr = _num(r.get("OPERATING_RATING_064"))
        fips = "48" + (r.get("COUNTY_CODE_003") or "").strip().zfill(3)
        carries = (r.get("FACILITY_CARRIED_007") or "").strip().strip("'").strip() or None
        crosses = (r.get("FEATURES_DESC_006A") or "").strip().strip("'").strip() or None
        # A bridge has no name of its own in NBI; what identifies it to a human
        # is the road it carries and the thing it crosses, which is also how a
        # county road crew would refer to it.
        name = (f"{carries} over {crosses}" if carries and crosses
                else carries or crosses or "unnamed bridge")
        kinds[status or "low clearance"] = kinds.get(status or "low clearance", 0) + 1
        feats.append({"type": "Feature",
                      "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                      "properties": {
                          # Two kinds, mutually exclusive, because they answer
                          # two different questions: can the truck carry its
                          # load over it, and will the truck fit under it. Only
                          # 36 of the 3,594 are both, and those go under the
                          # weight fact with their clearance carried beside it,
                          # because a closed bridge's headroom is moot.
                          "KIND": "bridge_posted" if status else "bridge_lowclear",
                          "NBI_ID": (r.get("STRUCTURE_NUMBER_008") or "").strip() or None,
                          "COUNTY": FIPS_NAME.get(fips),
                          "NAME": name,
                          "CARRIES": carries,
                          "CROSSES": crosses,
                          "STATUS": status,
                          # RESTRICTED is the layer's contract — this structure
                          # carries SOME coded restriction. POSTED and CLOSED are
                          # narrower CLAIMS and must not be widened to cover it:
                          # Texas has a handful of structures coded 'open,
                          # temporary structure' or 'not yet open', which
                          # genuinely constrain a truck and just as genuinely
                          # carry no weight limit. Marking those POSTED would
                          # invent a posting; dropping them would lose the fact.
                          # The STATUS string is what the sentence prints.
                          "RESTRICTED": True,
                          "POSTED": status in ("posted for load", "posted for other limits",
                                               "would be posted", "posting recommended"),
                          "CLOSED": status == "closed",
                          "RATING_TONS_US": round(opr * MT_TO_US_TONS, 1) if opr else None,
                          "CLEARANCE_FT": round(clr * M_TO_FT, 1) if clr is not None else None,
                          "OWNER": OWNER.get((r.get("OWNER_022") or "").strip()),
                          "YEAR_BUILT": int(_num(r.get("YEAR_BUILT_027")) or 0) or None,
                          "ADT": int(_num(r.get("ADT_029")) or 0) or None,
                      }})

    for k in sorted(kinds):
        print(f"  {k:<24} {kinds[k]:>6,}")
    if dropped:
        print(f"  {dropped:,} restricting structures dropped for an uncoded location")
    _write(os.path.join(FACILITIES, "bridges.geojson"), feats,
           {"source": "FHWA National Bridge Inventory",
            "url": NBI.format(year=year, yy=f"{year % 100:02d}"),
            "inventory_year": year, "license": "public domain (US DOT)",
            "kept": "posted, closed or vertically restricted structures only",
            "note": "a point, not a route: nothing here says a given tract's trucks "
                    "must cross a given bridge"})


if __name__ == "__main__":
    main()
