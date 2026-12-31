#!/usr/bin/env python3
"""
Score parcels straight from PostGIS and write results back — the engine↔DB bridge.

This is the BULK/baseline pass: it scores every parcel in a county from what's
already in the `parcels` table (owner signals, acreage, centroid) plus the county
ordinance spec — no per-parcel network calls, so it runs over 100k parcels fast.
Unknowns (flood, slope, real drive time) stay unknown and simply widen the band;
the deep, live-connector scoring (score_parcel.py) remains the per-parcel path for
shortlisted deals.

    cd platform
    python3 etl/score_to_db.py --county Comal --strategy develop_and_sell_lots

Reads `parcels`, writes `parcel_scores`. Needs: pip install psycopg2-binary.
The scoring transform is pure (no DB) and unit-tested against cad_local.
"""

from __future__ import annotations
import os, sys, copy, argparse

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from landspec import (Parcel, Ownership,                      # noqa: E402
                      lapsed, recompute_readiness, walk_provenance)
from landscore import score, STRATEGIES               # noqa: E402
from landlocation import LocationInputs               # noqa: E402
from landfeeds import load_live                       # noqa: E402
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import gcdnames, market, schoolratings                # noqa: E402


def provisional_county(name: str) -> dict:
    """Minimal county for scoring where the ordinance spec isn't verified yet
    (statutory floors only). Bands come out wide — honestly."""
    return {"name": name, "fips": None, "groundwater_districts": [], "platting": {},
            "fiscal_surety": {}, "fee_incentive_structure": {}, "public_process": {},
            "lot_size_rules": [], "etj_cities": [],
            # Says "the caller already knows this county is unresearched and
            # has chosen statutory floors". Without it SPEC_INCOMPLETE fires on
            # the very county the degrade path exists to keep scorable, which
            # is the inversion this module's docstring warns about.
            "_provisional": True}


def degrade_county(entry: dict) -> dict:
    """A stub county spec -> a triage-safe copy: statutory floors only, but every
    VERIFIED real-world constraint preserved.

    Critically this keeps `groundwater_districts`, so a live permit moratorium
    still gates parcels out. A blank provisional county would silently discard
    that — turning a verified 'you cannot get a well permit here' into a clean
    score. What gets dropped is only the unverified material: lot-size rules we
    can't stand behind, and the BLOCKING severity that (correctly) stops the
    underwriting path but would otherwise zero out the whole county in triage."""
    d = copy.deepcopy(entry)
    d["lot_size_rules"] = []                 # unverified -> fall back to the state floor
    d["_provisional"] = True                 # see provisional_county
    d["_lapsed"] = lapsed(entry)             # rules on file, read too long ago: the score says so
    for _path, prov in walk_provenance(d):
        if prov.get("severity") == "BLOCKING" and prov.get("status") == "UNVERIFIED":
            prov["severity"] = "ADVISORY"    # triage-only; the real spec is untouched
    return d


def county_for(spec: dict, name: str, _cache: dict = {}) -> tuple[dict, bool]:
    """Returns (county, provisional). A county scores on its verified spec, or on
    statutory floors only.

    Three cases, two outcomes:
      - no spec entry at all          -> provisional (bare statutory floors)
      - spec entry that is a STUB     -> provisional (degraded copy: statutory
        floors, but verified constraints like GCD moratoria still apply)
        SPEC_INCOMPLETE would otherwise gate out every parcel in the county, so a
        half-written spec would yield NOTHING while a county with no spec at all
        yields results — an inversion that hides inventory. In this bulk TRIAGE
        pass a stub degrades and is flagged `provisional` so it is never mistaken
        for bid-grade.
      - spec entry that is READY      -> scored on the real ordinance spec

    SPEC_INCOMPLETE is NOT weakened for underwriting: the deep per-parcel path
    (score_parcel.py) still runs the full county spec and still blocks."""
    if name not in _cache:
        entry = next((c for c in spec["counties"] if c["name"] == name), None)
        if entry is None:
            _cache[name] = (provisional_county(name), True)
        else:
            ready, _ = recompute_readiness(entry)
            _cache[name] = (entry, False) if ready else (degrade_county(entry), True)
    return _cache[name]


# A DB row (or cad_local-derived row) -> Parcel. Bulk assumptions: platted access
# (most appraisal parcels have road access), well water. Flood/slope unknown.
def _f(v):
    """Numbers out of PostgreSQL NUMERIC columns arrive as decimal.Decimal, which
    will not mix with the float arithmetic the engine does — `Decimal / float`
    raises TypeError. The cad_local path feeds plain floats and never hit this,
    which is why it went unnoticed: it means the DB scoring path had not actually
    been run against a live database. Coerce at the boundary, once, rather than
    scattering float() through the engine."""
    return None if v is None else float(v)


def _gcds(site: dict) -> list[str] | None:
    """Every groundwater district at the parcel's centre, by its legal name: overlay_bulk's list (parcel.gcds) where
    that pass has run, else the ones designations_bulk's stamp names (parcel.gcd, in TCEQ's short names, which gcdnames
    pairs with the legal ones the county records use). [] is a pass's answer that the parcel lies outside them all;
    None, where neither has stamped it, leaves every district the record names in force county-wide."""
    v = site.get("gcds")
    return [str(x) for x in v] if isinstance(v, list) else gcdnames.stamped(site.get("gcd"))


def location_of(county: str, lat, lon, stamps: dict, minutes: dict[str, float] | None = None) -> LocationInputs | None:
    """What the location part is told of a parcel, from its position and its stamps (without "parcel."): its school
    district with the State's letter, by the table on file, and what the homes of its census tract are worth. No file
    says whether broadband reaches the parcel itself, what road it fronts on, or where a growth corridor runs. The
    drives are worked out from the miles unless a routing engine's `minutes` are at hand."""
    if lat is None or lon is None:
        return None
    district = stamps.get("school_district")
    district = district if district and district != "NONE" else None
    school = schoolratings.row(district, county) if district else None
    return LocationInputs(lat=_f(lat), lon=_f(lon), isochrone_minutes=minutes, school_district=district,
                          school_rating=(school or {}).get("rating"),
                          median_home_value=market.home_value(stamps.get("tract_geoid")))


def build_parcel(row: dict) -> Parcel:
    from load_cad_local import site_of, water_strategy_for
    site = site_of(row)
    sfha = row.get("sfha_fraction")
    own = Ownership(
        # Feeds the PUBLICLY_OWNED gate. The row has carried this since the
        # first loader; Ownership had nowhere to put it, so the engine scored
        # parks and city halls as acquisition targets.
        owner_name=row.get("owner_name"),
        owner_public=row.get("owner_public"),
        owner_on_record=row.get("owner_on_record"),
        owner_out_of_state=row.get("owner_out_of_state"),
        owner_is_entity=row.get("owner_is_entity"),
        owner_occupied=row.get("owner_occupied"),
        tenure_years=_f(row.get("tenure_years")))
    loc = location_of(row["county"], row.get("lat"), row.get("lon"), site)
    return Parcel(county=row["county"], gross_acres=_f(row.get("gross_acres")) or 0.0,
                  # A public supply inside a PUC water CCN, a well everywhere
                  # else — the same call value_screen and vet_leads make from
                  # parcel.water_ccn. Before the `site` column every DB-scored
                  # parcel was a well parcel, so a tract in the Aqua Texas CCN
                  # lost lots to a well floor it will never be held to.
                  water_strategy=water_strategy_for(site), recorded_access_easement=True,
                  # Feeds the financial pro forma's land basis. It reached the
                  # `parcels` table and the map but never the engine, because
                  # Parcel had no such field and the dotted key was silently
                  # dropped by the connector's _check().
                  land_value=_f(row.get("land_value")),
                  # The only per-parcel water evidence the engine has.
                  existing_well=row.get("existing_well"),
                  area_supply_well_count=row.get("area_supply_well_count"),
                  area_well_median_depth_ft=_f(row.get("area_well_median_depth_ft")),
                  # 60% terminal gate plus two penalty tiers. `or 0.0` keeps the
                  # engine's existing default for parcels the bulk pass has not
                  # covered — but that default is optimistic, not neutral: it
                  # scores an unmeasured parcel as flood-free. Filling this
                  # column is what turns that assumption into a measurement.
                  sfha_fraction=_f(sfha) or 0.0,
                  # dsl-2: a parcel FEMA has not mapped keeps sfha 0.0 for the
                  # arithmetic but is marked unmeasured, so nothing reads the
                  # default as "no floodplain" (5,405 Burnet parcels).
                  flood_measured=sfha is not None,
                  # From the site document (floodzones_bulk); None where the
                  # pass has not run, and None passes the gate honestly.
                  floodway_fraction=(_f(site.get("floodway_fraction")) if site.get("flood_zones_checked") else None),
                  # No `or 0.0` here, and the asymmetry with the line above is
                  # deliberate. None means "not measured", which score_physical
                  # already handles honestly — it skips the terrain deduction
                  # and attenuates confidence. Defaulting slope to 0 would
                  # silently assert flat ground on unsampled parcels, which in
                  # the Hill Country is the least safe assumption available.
                  # dsl-2: the zonal slope over the polygon (zonal_slope_bulk),
                  # carried in the avg_slope_pct column by record_to_row. The
                  # relief / sqrt(area) proxy is no longer read anywhere here.
                  avg_slope_pct=_f(row.get("avg_slope_pct")),
                  slope_over15_share=_f(site.get("slope_over15_share")),
                  slope_method=site.get("slope_method"),
                  water_ccn_name=(site.get("water_ccn") if site.get("water_ccn") not in (None, "NONE") else None),
                  water_ccn_share=_f(site.get("water_ccn_share")),
                  sewer_ccn_name=(site.get("sewer_ccn") if site.get("sewer_ccn") not in (None, "NONE") else None),
                  septic_suitability=site.get("septic_suitability"),
                  road_frontage_ft=_f(site.get("road_frontage_ft")),
                  # WHERE the parcel sits, from the jurisdiction polygons. Both
                  # default False in Parcel, and defaulting them here is not
                  # neutral: Travis's 5-acre well floor keys on
                  # over_trinity_or_edwards, so a defaulted False switched that
                  # gate OFF for every parcel the bulk path ever scored. It
                  # published 500 quarter-acre Austin lots as "develop and sell
                  # lots" — invisible until the acreage was corrected and they
                  # stopped looking like 2-acre tracts.
                  #
                  # An earlier attempt to enforce the Edwards qualifier was
                  # reverted precisely because nothing supplied a real value.
                  # The caller supplies one now, from the same overlays
                  # vet_leads uses; absent, this is exactly the old behaviour
                  # and the caller says so out loud. (None, not False: a
                  # district's rule for Trinity wells holds till a tract is
                  # known to lie off that aquifer.)
                  over_trinity_or_edwards=(None if row.get("over_trinity_or_edwards") is None
                                           else bool(row["over_trinity_or_edwards"])),
                  over_edwards_recharge=bool(row.get("over_edwards_recharge")),
                  # Reservoir OSSF band id, where the caller stamped one from
                  # the lake_bands overlay; absent, no band-qualified rule fires.
                  lake_band=(str(row.get("lake_band")) if row.get("lake_band") else None),
                  # The parts of its county the tract lies in, for the lot rules that hold in a part only
                  # (landspec.places_at); absent, not looked up, and the two flags above speak alone.
                  places=row.get("places"),
                  # Every district at the parcel. Where it is known the water score, the moratorium gate and the
                  # districts' lot minimums read only the record's districts that reach the parcel. Until 2026-12-30
                  # it came from overlay_bulk alone, a pass outside the intake chain, so one district's
                  # moratorium held every tract of its county.
                  gcds=_gcds(site),
                  # The State's finding that its groundwater is under stress: 12 points of the water score, which no
                  # scored tract had lost before 2026-12-30, since only the vetting pass, which scores nothing, set it.
                  in_pgma=bool(site.get("pgma")),
                  ownership=own, location=loc)


def score_row(spec: dict, row: dict, strategy: str) -> dict:
    """Parcel row -> a parcel_scores record. Pure; no DB."""
    county, provisional = county_for(spec, row["county"])
    r = score(spec, county, build_parcel(row), strategy)
    subs = r["subscores"]
    lo, hi = (r["band"] or (None, None))
    acq = subs["acquisition"]
    return {
        "model_version": r.get("model_version"),
        "apn": row["apn"], "strategy": strategy, "score": r["score"],
        "band_lo": lo, "band_hi": hi, "gates_passed": r["gates_passed"],
        "conduct": getattr(acq, "conduct", "STANDARD"), "provisional": provisional,
        # diagnostics only (not DB columns) — lets the exporter explain drops
        "blocking": [g[0] for g in r["blocking_gates"]],
        "water": subs["water"].value, "physical": subs["physical"].value,
        "entitlement": subs["entitlement"].value, "financial": subs["financial"].value,
        "location": subs["location"].value, "acquisition": acq.value,
    }


# ---- DB I/O (psycopg2 lazy) --------------------------------------------------

_SELECT = """SELECT apn, county, ST_X(geom) AS lon, ST_Y(geom) AS lat, gross_acres, land_value,
             owner_name, owner_out_of_state, owner_is_entity, owner_occupied, tenure_years,
             existing_well, area_supply_well_count, area_well_median_depth_ft,
             sfha_fraction, avg_slope_pct, site
             FROM parcels {where}"""

_UPSERT = """
-- scored_at is deliberately NOT listed: the column carries DEFAULT NOW(), and
-- naming it here without a matching entry in _COLS is what made this INSERT
-- claim 14 targets for 13 values.
INSERT INTO parcel_scores
 (apn,strategy,score,band_lo,band_hi,gates_passed,conduct,
  water,physical,entitlement,financial,location,acquisition)
VALUES %s
ON CONFLICT (apn,strategy) DO UPDATE SET
 score=EXCLUDED.score, band_lo=EXCLUDED.band_lo, band_hi=EXCLUDED.band_hi,
 gates_passed=EXCLUDED.gates_passed, conduct=EXCLUDED.conduct,
 water=EXCLUDED.water, physical=EXCLUDED.physical, entitlement=EXCLUDED.entitlement,
 financial=EXCLUDED.financial, location=EXCLUDED.location, acquisition=EXCLUDED.acquisition,
 scored_at=NOW();
"""
_COLS = ("apn", "strategy", "score", "band_lo", "band_hi", "gates_passed", "conduct",
         "water", "physical", "entitlement", "financial", "location", "acquisition")


def run(county: str | None, strategy: str, batch: int = 5000) -> int:
    from psycopg2.extras import RealDictCursor, execute_values
    from load_cad_local import connect                      # reuse the env-based connection
    spec = load_live(os.path.join(os.path.dirname(__file__), "..", "..", "county_rules.yaml"))
    conn = connect(); rcur = conn.cursor(cursor_factory=RealDictCursor)
    where = "WHERE county=%s" if county else ""
    rcur.execute(_SELECT.format(where=where), (county,) if county else None)
    wcur = conn.cursor(); n = 0; buf = []
    for row in rcur:
        rec = score_row(spec, dict(row), strategy)
        buf.append(tuple(rec[c] for c in _COLS))
        if len(buf) >= batch:
            execute_values(wcur, _UPSERT, buf); conn.commit(); n += len(buf); buf = []
            print(f"  scored {n:,}", end="\r")
    if buf:
        execute_values(wcur, _UPSERT, buf); conn.commit(); n += len(buf)
    conn.close(); return n


def main():
    ap = argparse.ArgumentParser(description="Bulk-score parcels from PostGIS.")
    ap.add_argument("--county")
    ap.add_argument("--strategy", default="develop_and_sell_lots", choices=list(STRATEGIES))
    args = ap.parse_args()
    print(f"\nscored {run(args.county, args.strategy):,} parcels into `parcel_scores`.")


if __name__ == "__main__":
    main()
