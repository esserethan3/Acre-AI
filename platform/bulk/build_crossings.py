#!/usr/bin/env python3
"""
build_crossings — Texas's open at-grade highway-rail crossings, from the FRA
Crossing Inventory (Form 71), pulled once:

    python3 platform/bulk/build_crossings.py

    data/facilities/rail_crossings.geojson   the 14,000-odd crossings where a
                                             road meets a track at grade and the
                                             crossing is still open

WHY THIS LAYER. A rail crossing on the access road is a cost nothing else in
the stack can see. Three separate facts sit in it:

  * A PRIVATE crossing is not a public right. It exists by agreement with the
    railroad, that agreement can carry maintenance and insurance obligations,
    and a tract whose only way out is a private crossing has an access problem
    a title company will find and a buyer should find first. 4,801 of Texas's
    open at-grade crossings are private.
  * A PASSIVE crossing — crossbucks and nothing else, no gates, no flashing
    lights — is the one a development can be made to upgrade. 7,610 of them,
    more than half. Adding truck traffic to a passive crossing is how a
    developer discovers who pays for signals.
  * Trains per day is the delay. The median crossing sees 6; the busiest sees
    400, which is a road closed for a meaningful part of every shift.

WHAT IS EXCLUDED AND WHY. Grade-separated crossings (2,151 of them: the road
bridges over or tunnels under) constrain nothing a truck cares about and are
left out. So are the 11,399 records the inventory marks CLOSED — a crossing
that no longer exists is not a constraint on getting to a tract, though the
route it used to shorten may be worth its own question one day.

CODES ARE DERIVED, NOT ASSUMED. Form 71 stores position and type as integers,
and this file's mapping was established by joining the coded feed against
FRA's own decoded one on crossing id across all 27,591 Texas records — not
from memory. That check earned its keep immediately: crossing TYPE is 2 for
Private and 3 for PUBLIC, with no code 1 at all, so the natural guess of
"1 = public" would have mislabelled every one of the 18,029 public crossings
in the state.

FRA's inventory, public domain (datahub.transportation.gov).
"""
from __future__ import annotations
import argparse, json, os, ssl, sys, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, FACILITIES                     # noqa: E402

API = "https://datahub.transportation.gov/resource/xp92-5xme.json"
COLS = ("crossingid,posxing,typexing,crossingclosed,latitude,longitude,street,"
        "gates,flashpai,xbuck,daythru,nghtthru,totalswt,maxttspd,railroad,countyname")
PAGE = 50000
_CA = "/root/.ccr/ca-bundle.crt"

# Established by joining xp92-5xme against m2f8-22s6 on crossingid over all
# 27,591 Texas records. Each mapping below was unanimous — no code mapped to
# two different words — so these are readings, not guesses.
AT_GRADE, NOT_CLOSED = "1", "2"
TYPE = {"2": "Private", "3": "Public"}            # there is no code 1

# Texas, generously boxed. FRA's inventory carries a handful of Texas records
# whose coordinates are data-entry errors — a longitude of -963.55, a latitude
# in North Dakota, two crossings filed under Harris County that plot in Kansas
# and California. A layer that keeps them puts a phantom crossing next to
# whatever tract is nearest the bad point.
TX_BOX = (-107.0, 25.0, -93.0, 37.0)


def _num(v) -> float:
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return 0.0


def devices(r: dict) -> str:
    """What a driver actually meets at the crossing."""
    if _num(r.get("gates")) > 0:
        return "gates"
    if _num(r.get("flashpai")) > 0:
        return "flashing lights"
    if _num(r.get("xbuck")) > 0:
        return "passive — crossbucks only"
    return "passive — no device reported"


def pull() -> list:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    out, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"$limit": PAGE, "$offset": offset,
                                    "$select": COLS, "$where": "statename='TX'"})
        req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": "Mozilla/5.0"})
        page = json.loads(urllib.request.urlopen(req, timeout=300, context=ctx).read())
        out.extend(page)
        if len(page) < PAGE:
            return out
        offset += PAGE


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    print("FRA Crossing Inventory (Texas) → data/facilities/rail_crossings.geojson")
    rows = pull()
    print(f"  {len(rows):,} Texas crossings in the inventory")

    feats, drop = [], {"closed": 0, "grade separated": 0, "no coordinate": 0, "off Texas": 0}
    for r in rows:
        if r.get("crossingclosed") != NOT_CLOSED:
            drop["closed"] += 1
            continue
        if r.get("posxing") != AT_GRADE:
            drop["grade separated"] += 1
            continue
        if not r.get("latitude") or not r.get("longitude"):
            drop["no coordinate"] += 1
            continue
        lat, lon = _num(r["latitude"]), _num(r["longitude"])
        if not (TX_BOX[0] <= lon <= TX_BOX[2] and TX_BOX[1] <= lat <= TX_BOX[3]):
            drop["off Texas"] += 1
            continue
        street = (r.get("street") or "").strip() or None
        rr = (r.get("railroad") or "").strip() or None
        dev = devices(r)
        feats.append({"type": "Feature",
                      "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                      "properties": {
                          "KIND": "rail_crossing",
                          "NAME": " × ".join(x for x in (street, rr) if x) or "unnamed crossing",
                          "XING_ID": r.get("crossingid"),
                          "STREET": street,
                          "RAILROAD": rr,
                          "COUNTY": (r.get("countyname") or "").strip().title() or None,
                          "ACCESS": TYPE.get(r.get("typexing")),
                          "PUBLIC": TYPE.get(r.get("typexing")) == "Public",
                          "DEVICES": dev,
                          "PASSIVE": dev.startswith("passive"),
                          "TRAINS_PER_DAY": round(_num(r.get("daythru")) + _num(r.get("nghtthru"))
                                                  + _num(r.get("totalswt")), 1),
                          "MAX_SPEED_MPH": int(_num(r.get("maxttspd"))) or None,
                      }})

    for k, v in drop.items():
        if v:
            print(f"  dropped {v:>6,}  {k}")
    print(f"  kept {len(feats):,} open at-grade crossings "
          f"({sum(1 for f in feats if f['properties']['PASSIVE']):,} passive, "
          f"{sum(1 for f in feats if not f['properties']['PUBLIC']):,} private)")
    if args.dry_run:
        return
    _write(os.path.join(FACILITIES, "rail_crossings.geojson"), feats,
           {"source": "FRA Crossing Inventory (Form 71), current",
            "url": API, "license": "public domain (US DOT)",
            "kept": "open at-grade crossings only; closed and grade-separated records excluded",
            "codes": "position and type codes derived by joining the coded feed to FRA's "
                     "decoded feed on crossing id over all 27,591 Texas records"})


if __name__ == "__main__":
    main()
