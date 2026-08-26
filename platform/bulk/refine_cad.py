#!/usr/bin/env python3
"""
refine_cad — check improvement-blind leads against the county's own CAD, live.

    python3 platform/bulk/refine_cad.py --county Travis --top 200
    python3 platform/bulk/refine_cad.py --county Williamson --top 200

A StratMap export that publishes only total market value — no land value, no
improvement value, no year built — forces the value screen into its weakest,
improvement-blind mode, where a parcel with a house on it can read as a 95%
land discount. Two counties are in that state, Travis and Williamson, and both
publish the split on their own parcel service. This pass point-queries the TOP leads only,
politely (one request at a time, spaced), and rewrites each checked lead:

  * confirmed vacant + still cheap on a LAND basis  -> upgraded, real basis
  * improved after all                              -> demoted, says so
  * land basis kills the discount                   -> demoted, says so

The comparison stays conservative by construction: the neighborhood median
in the screen is a MARKET median, and land value never exceeds market — so
a lead whose land-basis $/acre still clears the ratio bar is cheap a
fortiori. Results land in cad_local/<County>.tcad_refine.json, are resumable
(re-running skips checked APNs), and export_leads folds them onto the map.

RECORDS OUTLIVE THEIR LEAD. A refined APN stays in this file even after a
later screen run drops it from the target list — the screen's filters and the
flood-driven yield rule both move parcels in and out. Nothing here is stale in
a harmful way (export_leads joins on the CURRENT targets, so a dropped parcel
simply never appears), but any analysis of "how many confirmed leads do we
have" MUST intersect with today's targets or it will overcount. It overcounted
by three the first time.

MEASURED, and the reason to run this at all: on 2,400 Travis leads only 1.4%
came back confirmed vacant AND still cheap, while 37% carry real structures —
and the house rate climbs with rank, from 15% in the deepest-discount 400 to
66% by rank 2,400. Twenty-eight of the 34 confirmations were in the top 400.
So refine the TOP of a list, read the result as a verdict on the list, and do
not sweep linearly: past the first several hundred you are paying someone
else's server to re-prove a settled point.

Sources: Travis County GIS / TCAD and Williamson County GIS / WCAD public
MapServers. Rate limit is deliberate — this is someone else's server, and 200
careful queries beat 9,000 rude ones.
"""

from __future__ import annotations
import argparse, json, os, ssl, sys, time, urllib.parse, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Per-county endpoint and field mapping. Land and improvement values are
# LISTS because Travis splits homestead from non-homestead and Williamson
# does not; summing a one-item list costs nothing and keeps one code path.
COUNTIES = {
    "Travis": {
        "url": ("https://gis.traviscountytx.gov/server1/rest/services/"
                "Boundaries_and_Jurisdictions/TCAD/MapServer/0/query"),
        "land": ["land_homesite_val", "land_non_homesite_val"],
        "imp": ["imprv_homesite_val", "imprv_non_homesite_val"],
        "year": "F1year_imprv",
        "extra": ["market_value", "tcad_acres"],
        "source": "Travis County GIS / TCAD public MapServer",
    },
    "Williamson": {
        "url": ("https://gis.wilco.org/arcgis/rest/services/public/"
                "county_wcad_parcels/MapServer/0/query"),
        "land": ["TotalLandMktValue"],
        "imp": ["TotalImpMktValue"],
        "year": None,          # WCAD publishes no year-built on this layer
        "extra": ["TotalPropMktValue", "Acres"],
        "source": "Williamson County GIS / WCAD public parcel MapServer",
    },
}
_CA = "/root/.ccr/ca-bundle.crt"
DELAY_S = 0.8          # politeness floor between requests
IMP_MIN = 10_000       # below this, an "improvement" is a shed, not a house


def _num(v) -> float:
    """TCAD serves numbers as strings ('12,345' included); coerce or 0."""
    if v is None:
        return 0.0
    try:
        return float(str(v).replace(",", "").replace("$", "").strip() or 0)
    except ValueError:
        return 0.0


def _query(cfg: dict, lat: float, lon: float) -> dict | None:
    params = urllib.parse.urlencode({
        "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint",
        "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
        "outFields": ",".join(cfg["land"] + cfg["imp"] + cfg["extra"]
                              + ([cfg["year"]] if cfg["year"] else [])),
        "returnGeometry": "false", "f": "json"})
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{cfg['url']}?{params}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-refine)"})
    # These services reset connections under sustained polling. A single
    # attempt turned 188 Williamson leads into permanent "no_answer" records
    # that the resumable path then skipped forever — a transient network
    # blip became a data gap. Retry with backoff before giving up.
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25, context=ctx) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            feats = d.get("features") or []
            return feats[0].get("attributes") if feats else None
        except Exception:
            if attempt == 2:
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def vet_is_stale(vet_path: str, screen_path: str) -> bool:
    """Was the vet written before the screen it is supposed to describe?

    A vet older than its screen cannot know about leads the screen has since
    added, or about gates that have since started blocking. Missing files
    count as stale: absence of a vet is not a clean bill.
    """
    if not (os.path.exists(vet_path) and os.path.exists(screen_path)):
        return True
    return os.path.getmtime(vet_path) < os.path.getmtime(screen_path)


def refine(county: str, top: int) -> None:
    cfg = COUNTIES[county]
    with open(os.path.join(ROOT, "cad_local", f"{county}.value_screen.json"),
              encoding="utf-8") as fh:
        screen = json.load(fh)
    # the bar is the screen's, not a constant: refining against 0.55 while the
    # screen ran at some other ratio_max would confirm or demote leads by a
    # rule the list was never built on
    bar = screen.get("_params", {}).get("ratio_max", 0.55)
    vet_path = os.path.join(ROOT, "cad_local", f"{county}.vet.json")
    scr_path = os.path.join(ROOT, "cad_local", f"{county}.value_screen.json")
    vets = {}
    if os.path.exists(vet_path):
        with open(vet_path, encoding="utf-8") as fh:
            vets = json.load(fh).get("parcels", {})
        # Every query aimed at a parcel the engine would block is someone
        # else's server capacity spent for nothing. 511 Travis queries went
        # that way because the aquifer and flood gates landed AFTER the
        # refinement ran. A stale vet cannot see today's blocks, so say so
        # loudly rather than quietly wasting the run.
        if vet_is_stale(vet_path, scr_path):
            print("WARNING: the vet is OLDER than the screen. Blocked leads "
                  "will not be skipped and queries will be wasted.\n"
                  f"         run: python3 platform/bulk/vet_leads.py "
                  f"--county {county}")
    else:
        print("WARNING: no vet on disk — every lead will be queried, including "
              "ones the engine would block.\n"
              f"         run: python3 platform/bulk/vet_leads.py --county {county}")
    out_path = os.path.join(ROOT, "cad_local", f"{county}.tcad_refine.json")
    done = {}
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as fh:
            done = json.load(fh).get("parcels", {})

    # top leads by discount, CLEAR-vetted first, skipping already-checked
    targets = [t for t in screen["targets"]
               if vets.get(t["apn"], {}).get("verdict") != "BLOCKED"]
    targets.sort(key=lambda t: t["value_ratio"])
    # A recorded no_answer is a FAILURE, not a finding: re-running must retry
    # it rather than treat it as settled. Real verdicts stay skipped.
    retryable = {a for a, r in done.items() if r.get("status") == "no_answer"}
    todo = [t for t in targets
            if t["apn"] not in done or t["apn"] in retryable][:top]
    print(f"{len(done)} already checked; querying {len(todo)} of {len(targets)} clear leads")

    checked = upgraded = demoted_improved = demoted_basis = misses = 0
    t0 = time.time()
    for t in todo:
        a = _query(cfg, t["lat"], t["lon"])
        time.sleep(DELAY_S)
        checked += 1
        if a is None:
            misses += 1
            done[t["apn"]] = {"status": "no_answer"}
            continue
        land = sum(_num(a.get(f)) for f in cfg["land"])
        imp = sum(_num(a.get(f)) for f in cfg["imp"])
        rec = {"tcad_land_val": round(land), "tcad_imp_val": round(imp),
               "tcad_year_imprv": (int(_num(a.get(cfg["year"]))) or None
                                   if cfg["year"] else None),
               "checked": date.today().isoformat()}
        if imp >= IMP_MIN:
            rec["status"] = "demoted_improved"
            demoted_improved += 1
        elif land <= 0:
            rec["status"] = "no_land_value"
            misses += 1
        else:
            land_vpa = land / t["acres"]
            # conservative: land-basis $/ac vs the screen's MARKET hood median
            ratio = land_vpa / t["local_band_median_vpa"]
            rec["land_vpa"] = round(land_vpa)
            rec["land_basis_ratio"] = round(ratio, 3)
            rec["bar"] = bar
            if ratio <= bar:
                rec["status"] = "confirmed_vacant_cheap"
                upgraded += 1
            else:
                rec["status"] = "demoted_land_basis"
                demoted_basis += 1
        done[t["apn"]] = rec
        if checked % 25 == 0:
            print(f"  {checked}/{len(todo)}  +{upgraded} confirmed  "
                  f"-{demoted_improved} improved  -{demoted_basis} basis  "
                  f"({time.time()-t0:.0f}s)")

    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"_generated": date.today().isoformat(),
                   "_source": cfg["source"] + " (live point queries)",
                   "_note": (f"Land/improvement split for top {county} leads. "
                             "confirmed_vacant_cheap = no improvement >= $10k AND the "
                             "LAND value alone still clears the discount bar against the "
                             "market-basis neighborhood median — cheap a fortiori."),
                   "_bar": bar,
                   "parcels": done}, fh)
    print(f"done: {checked} queried, {upgraded} confirmed vacant+cheap, "
          f"{demoted_improved} improved, {demoted_basis} lost on land basis, "
          f"{misses} no answer -> {out_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", default="Travis", choices=sorted(COUNTIES))
    ap.add_argument("--top", type=int, default=200)
    args = ap.parse_args()
    refine(args.county, args.top)
