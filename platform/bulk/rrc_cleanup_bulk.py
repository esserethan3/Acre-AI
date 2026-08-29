#!/usr/bin/env python3
"""
rrc_cleanup_bulk — contaminated sites near each parcel, from the RRC.

    python3 platform/bulk/rrc_cleanup_bulk.py --county Reeves
    python3 platform/bulk/rrc_cleanup_bulk.py --all

energyscore's liability sub-score knew about exactly one thing: orphan wells.
That is a plugging obligation, and it is not the only obligation that comes with
oil-country land. The RRC publishes three registers of sites it has had to clean
up or oversee, and they are small enough to hold in memory for the whole state.

    33  Operator Cleanup Program      3,432   RRC-directed, often no solvent operator
    34  Voluntary Cleanup Program       186   owner-initiated, for a clean closure
    35  Brownfield Response              42   redevelopment-driven

ONE STATEWIDE PULL, NOT 109 COUNTY QUERIES. 3,660 features fit in four pages, so
this asks the service once, caches the answer, and every county after that costs
nothing. The wells pass has to go county by county because there are 11,937
orphan wells and hundreds of thousands of wellbores; this does not, and asking
109 times for data that fits in one response would be rude for no gain.

ACTIVE AND CLOSED ARE DIFFERENT FACTS and are kept apart. An ACTIVE site is a
live obligation with someone still working it. A CLOSED one is not the same as
clean ground and not the same as never-contaminated either — it is a site where
contamination was found, addressed and signed off, which a buyer's counsel will
want to see and which is a far weaker signal than an open case. Collapsing them
into "a cleanup site nearby" would make the strong signal and the weak one
indistinguishable.

RADIUS 1,000 m, and chosen for this phenomenon rather than borrowed. A pooled
drilling unit is 1,600 m across because that is how Texas leases are pooled; a
contaminated site is a point where something spilled, and its reach is the reach
of soil and shallow groundwater, which is far shorter. Using the pooling radius
here for consistency's sake would be tidy and wrong.

WHAT IT IS NOT: a site register is not a site assessment. The absence of a
listed cleanup means nobody has reported one, not that the ground is clean —
this can add doubt to a parcel and can never clear one, the same asymmetry as
road frontage, well proximity and grid distance.
"""

from __future__ import annotations
import argparse, json, math, os, ssl, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cadio                                                       # noqa: E402

BASE = ("https://gis.rrc.texas.gov/server/rest/services/rrc_public/"
        "RRC_Public_Viewer_Srvs/MapServer")
LAYERS = {33: "operator cleanup", 34: "voluntary cleanup", 35: "brownfield"}
_CA = "/root/.ccr/ca-bundle.crt"
PAGE = 1000
NEAR_M = 1000.0          # soil and shallow groundwater, not a drilling unit
CELL = 0.02
MEMO_CELL = 0.003
CACHE = os.path.join(ROOT, "cad_local", ".cleanup_tx.json")

# Everything that is not finished. The registers use "Active" (33) and
# "Accepted" (34, 35) for open cases and "Closed" for signed-off ones; anything
# unrecognised is treated as OPEN, because guessing a site is finished is the
# error that costs someone money.
_CLOSED = ("CLOSED", "COMPLETE", "REMEDIATED")


def is_open(status: str | None) -> bool:
    s = (status or "").strip().upper()
    if not s:
        return True
    return not any(k in s for k in _CLOSED)


def _get(url: str, params: dict, tries: int = 4) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-cleanup)"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=180, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if attempt == tries - 1:
                return None
            time.sleep(3.0 * (attempt + 1))
    return None


def pull_statewide() -> list[dict]:
    """Every cleanup site in Texas, once. Cached; delete the cache to refresh."""
    if os.path.exists(CACHE):
        with open(CACHE, encoding="utf-8") as fh:
            sites = json.load(fh)
        print(f"cleanup sites from cache: {len(sites):,}")
        return sites
    sites = []
    for layer, label in LAYERS.items():
        offset, got = 0, 0
        while True:
            d = _get(f"{BASE}/{layer}/query",
                     {"where": "1=1", "outFields": "*", "returnGeometry": "true",
                      "outSR": "4326", "geometryPrecision": "6",
                      "orderByFields": "OBJECTID", "resultOffset": offset,
                      "resultRecordCount": PAGE, "f": "json"})
            feats = (d or {}).get("features")
            if feats is None:
                raise SystemExit(f"RRC layer {layer} stopped answering at offset "
                                 f"{offset} — aborting rather than measuring "
                                 f"against half a register")
            for f in feats:
                g = f.get("geometry") or {}
                a = f.get("attributes") or {}
                if g.get("x") is None:
                    continue
                sites.append({"x": g["x"], "y": g["y"], "kind": label,
                              "status": a.get("STATUS"),
                              "name": a.get("SITE_NAME") or a.get("SITENAME")})
            got += len(feats)
            if len(feats) < PAGE:
                break
            offset += PAGE
            time.sleep(0.5)
        print(f"  layer {layer} ({label}): {got:,}")
        time.sleep(1.0)
    with open(CACHE, "w", encoding="utf-8") as fh:
        json.dump(sites, fh)
    print(f"pulled {len(sites):,} cleanup sites statewide")
    return sites


class SiteIndex:
    def __init__(self, sites, cell=CELL):
        self.cell, self.grid = cell, {}
        for s in sites:
            self.grid.setdefault((int(s["x"] / cell), int(s["y"] / cell)), []).append(s)

    def near(self, lon: float, lat: float, d_m: float) -> tuple:
        """(nearest open, nearest closed) within d_m, each (metres, site) or None."""
        kx = 111320.0 * max(math.cos(math.radians(lat)), 0.1)
        dx, dy = d_m / kx, d_m / 110540.0
        best_open = best_closed = None
        for i in range(int((lon - dx) / self.cell), int((lon + dx) / self.cell) + 1):
            for j in range(int((lat - dy) / self.cell), int((lat + dy) / self.cell) + 1):
                for s in self.grid.get((i, j), ()):
                    d = math.hypot((s["x"] - lon) * kx, (s["y"] - lat) * 110540.0)
                    if d > d_m:
                        continue
                    if is_open(s["status"]):
                        if best_open is None or d < best_open[0]:
                            best_open = (d, s)
                    elif best_closed is None or d < best_closed[0]:
                        best_closed = (d, s)
        return best_open, best_closed


def enrich(path: str, idx: SiteIndex) -> tuple[int, int, int]:
    data, stamp = cadio.read(path)
    memo: dict = {}
    n = op = cl = 0
    for rec in data.values():
        if not isinstance(rec, dict) or rec.get("location.lat") is None:
            continue
        n += 1
        lon, lat = rec["location.lon"], rec["location.lat"]
        key = (round(lat / MEMO_CELL), round(lon / MEMO_CELL))
        if key not in memo:
            memo[key] = idx.near(lon, lat, NEAR_M)
        bo, bc = memo[key]
        # A MEASURED absence: searched this far and found nothing.
        rec["parcel.cleanup_checked_m"] = NEAR_M
        if bo:
            rec["parcel.cleanup_open_m"] = round(bo[0], 1)
            rec["parcel.cleanup_open_kind"] = bo[1]["kind"]
            op += 1
        else:
            rec.pop("parcel.cleanup_open_m", None)
            rec.pop("parcel.cleanup_open_kind", None)
        if bc:
            rec["parcel.cleanup_closed_m"] = round(bc[0], 1)
            cl += 1
        else:
            rec.pop("parcel.cleanup_closed_m", None)
    cadio.write(path, data, stamp)
    return n, op, cl


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true",
                    help="every county the energy enrichment has completed")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    if args.all:
        with open(os.path.join(args.cad_dir, ".energy_enrich.json"), encoding="utf-8") as fh:
            counties = sorted(json.load(fh))
    elif args.county:
        counties = [args.county]
    else:
        sys.exit("--county <name> or --all")

    sites = pull_statewide()
    idx = SiteIndex(sites)
    n_open = sum(1 for s in sites if is_open(s["status"]))
    print(f"{n_open:,} open, {len(sites) - n_open:,} closed\n")

    t0, tn, to, tc, bad = time.time(), 0, 0, 0, []
    for i, c in enumerate(counties, 1):
        path = os.path.join(args.cad_dir, f"{c}.json")
        if not os.path.exists(path):
            continue
        try:
            n, op, cl = enrich(path, idx)
        except cadio.Clobbered as e:
            bad.append(c)
            print(f"  {c}: {e}")
            continue
        tn += n
        to += op
        tc += cl
        if op or cl:
            print(f"[{i:>3}/{len(counties)}] {c:<16}{op:>7,} near an OPEN cleanup, "
                  f"{cl:>7,} near a closed one   (of {n:,})", flush=True)
    print(f"\n{tn:,} parcels checked within {NEAR_M:.0f} m: "
          f"{to:,} near an open cleanup, {tc:,} near a closed one, "
          f"in {(time.time()-t0)/60:.0f} min")
    if bad:
        print(f"{len(bad)} county(ies) were being written and were skipped: "
              f"{', '.join(bad)}")


if __name__ == "__main__":
    main()
