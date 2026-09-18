#!/usr/bin/env python3
"""SSURGO's map-unit water-table and drainage attributes → data/water/soil_water.json.

WHAT THIS ANSWERS, AND WHAT IT EMPHATICALLY DOES NOT. Whether the soil mapped
under a tract holds a SEASONAL HIGH WATER TABLE near the surface, how the survey
classes its drainage, and whether it floods or ponds. Those are drainage,
foundation and septic facts. THEY ARE NOT A GROUNDWATER SUPPLY. A perched
seasonal water table at 30 cm in a poorly drained clay is a reason a slab needs
engineering and a septic field may not percolate; it is not evidence that a well
would produce, and the rendered clause says so every time. The aquifer under the
same tract is a different body of water, reached by a different depth, and it is
the groundwater lines that speak to it.

THE SOURCE IS NRCS'S OWN AGGREGATED TABLE, not an aggregation invented here.
`muaggatt` carries one row per map unit, already reduced from its components by
documented rules, and this builder records which rule produced each column:

  wtdepannmin    Water Table Depth - Annual - Minimum, in CENTIMETRES. The
                 shallowest depth to a seasonal high water table at any time of
                 year, taken as the MINIMUM across the map unit's components.
  wtdepaprjunmin Water Table Depth - April to June - Minimum, centimetres. The
                 same for the spring window, which is the wet season over much
                 of the country and is frequently NULL where the annual figure
                 is not.
  drclassdcd     Drainage Class - DOMINANT CONDITION: the class held by the
                 largest share of the map unit's components.
  drclasswettest Drainage Class - WETTEST: the wettest class present in ANY
                 component, however small its share. Kept beside the dominant
                 one because a 15% very poorly drained inclusion is exactly what
                 a buyer's engineer needs to know about and a dominant-condition
                 figure hides.
  flodfreqdcd    Flooding Frequency - Dominant Condition.
  pondfreqprs    Ponding Frequency - PRESENCE: the percent of the map unit where
                 ponding is recorded at all.

A NULL WATER-TABLE DEPTH IS NOT ZERO AND IT IS NOT UNKNOWN. SSURGO leaves it
empty where no water table occurs within the depth the survey describes — for
most Texas map units about 200 cm. The store keeps None and the meta says what
None means, because writing 0 would invert the fact and writing 999 would invent
a measurement. Bandera's Hill Country limestone returns None for every one of
its map units, which is the survey saying "no seasonal water table in the
profile", not "not surveyed".

HOW A PARCEL REACHES A MAP UNIT. The soil pass locates each parcel by its
CENTROID, so a parcel sits in exactly one map unit here however many its
boundary crosses. That is a real limitation of a point sample on a tract, and
the clause states it; a parcel straddling a drainage will have soils the
centroid never sees.

THE JOIN. Rendering keys on (county, map-unit NAME), and that is safe because it
was measured rather than assumed: across the 253 counties with a soils cache,
14,548 map units carry 14,548 distinct names and not one county repeats a name.
A test asserts that uniqueness so the join fails loudly if SSURGO ever breaks it.
The authoritative mukey is carried beside every row regardless, and soil_bulk now
retains parcel.soil_mukey so future runs join on the key itself.

Source: USDA-NRCS Soil Data Access (SDAquery), tables legend / mapunit /
muaggatt / component.

Usage:
  python3 platform/bulk/build_soil_water.py [--out PATH] [--limit N]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
OUT = os.path.join(ROOT, "data", "water", "soil_water.json")
CACHES = os.path.join(ROOT, "cad_local", ".soils_*.json")
VERSION = "soil-water-1"
BATCH = 12          # survey areas per SDA call; the service answers 400 on very long IN lists

# What each column means and how NRCS aggregated it, carried into the store so a
# reader never has to guess which reduction produced a number.
AGGREGATION = {
    "wt_min_cm": "muaggatt.wtdepannmin — Water Table Depth, Annual, MINIMUM across components, centimetres",
    "wt_aprjun_cm": "muaggatt.wtdepaprjunmin — Water Table Depth, April-June, MINIMUM across components, centimetres",
    "drainage": "muaggatt.drclassdcd — Drainage Class, DOMINANT CONDITION (the class of the largest component share)",
    "drainage_wettest": "muaggatt.drclasswettest — Drainage Class, WETTEST component present at any share",
    "flooding": "muaggatt.flodfreqdcd — Flooding Frequency, dominant condition",
    "ponding_pct": "muaggatt.pondfreqprs — Ponding Frequency, PRESENCE: percent of the map unit with ponding recorded",
    "hydrologic_group": "muaggatt.hydgrpdcd — Hydrologic Soil Group, dominant condition",
    "bedrock_min_cm": "muaggatt.brockdepmin — depth to bedrock, minimum across components, centimetres",
    "dominant_component_pct": "component.comppct_r — the largest major component's share of the map unit, percent",
}


def _f(v):
    """A number or None. Empty strings and blanks are None, never zero."""
    if v in (None, "", " "):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _s(v):
    v = (str(v).strip() if v is not None else "")
    return v or None


def pull(symbols: list[str], sda) -> dict:
    """mukey -> attributes, for every map unit in these survey areas."""
    out: dict[str, dict] = {}
    for i in range(0, len(symbols), BATCH):
        chunk = symbols[i:i + BATCH]
        syms = ",".join("'" + s.replace("'", "''") + "'" for s in chunk)
        rows = sda(
            "SELECT m.mukey, m.muname, g.wtdepannmin, g.wtdepaprjunmin, g.drclassdcd, "
            "g.drclasswettest, g.flodfreqdcd, g.pondfreqprs, g.hydgrpdcd, g.brockdepmin, "
            "(SELECT MAX(c.comppct_r) FROM component c WHERE c.mukey=m.mukey AND c.majcompflag='Yes') AS domopct "
            "FROM legend l INNER JOIN mapunit m ON m.lkey=l.lkey "
            "INNER JOIN muaggatt g ON g.mukey=m.mukey "
            f"WHERE l.areasymbol IN ({syms})")
        for r in rows:
            (mukey, muname, wtann, wtapr, drcd, drwet, flod, pond, hyd, brock, domo) = (tuple(r) + (None,) * 11)[:11]
            out[str(mukey)] = {
                "muname": _s(muname),
                "wt_min_cm": _f(wtann), "wt_aprjun_cm": _f(wtapr),
                "drainage": _s(drcd), "drainage_wettest": _s(drwet),
                "flooding": _s(flod), "ponding_pct": _f(pond),
                "hydrologic_group": _s(hyd), "bedrock_min_cm": _f(brock),
                "dominant_component_pct": _f(domo),
            }
        print(f"  areas {chunk[0]}..{chunk[-1]}: {len(rows)} map units", flush=True)
    return out


def build(out_path: str = OUT, limit: int | None = None) -> dict:
    import soil_bulk as sb
    caches = sorted(glob.glob(CACHES))
    if limit:
        caches = caches[:limit]
    by_county: dict[str, dict] = {}
    symbols_of: dict[str, list] = {}
    allsyms: list[str] = []
    for p in caches:
        county = os.path.basename(p)[len(".soils_"):-len(".json")]
        try:
            with open(p, encoding="utf-8") as fh:
                c = json.load(fh)
        except Exception:
            continue
        syms = [str(s) for s in (c.get("symbols") or [])]
        if not syms:
            continue
        symbols_of[county] = syms
        for s in syms:
            if s not in allsyms:
                allsyms.append(s)
    print(f"{len(symbols_of)} counties, {len(allsyms)} distinct survey areas", flush=True)
    attrs = pull(allsyms, sb.sda)

    # A county's map units are the ones its own cache named, so the store never
    # claims a map unit for a county whose soil pass did not see it.
    dup_names: dict[str, list] = {}
    for county, syms in symbols_of.items():
        with open(os.path.join(ROOT, "cad_local", f".soils_{county}.json"), encoding="utf-8") as fh:
            keys = list((json.load(fh).get("ratings") or {}).keys())
        units, seen = {}, {}
        for mukey in keys:
            a = attrs.get(str(mukey))
            if not a or not a.get("muname"):
                continue
            name = a["muname"]
            if name in seen:
                dup_names.setdefault(county, []).append(name)
                continue
            seen[name] = mukey
            units[name] = {"mukey": str(mukey), **{k: v for k, v in a.items() if k != "muname"}}
        if units:
            by_county[county] = {"survey_areas": syms, "map_units": units}

    tot = sum(len(c["map_units"]) for c in by_county.values())
    withwt = sum(1 for c in by_county.values() for u in c["map_units"].values()
                 if u["wt_min_cm"] is not None)
    shallow = sum(1 for c in by_county.values() for u in c["map_units"].values()
                  if u["wt_min_cm"] is not None and u["wt_min_cm"] <= 60)
    doc = {
        "meta": {
            "version": VERSION,
            "built": _dt.date.today().isoformat(),
            "source": "USDA-NRCS Soil Data Access — legend / mapunit / muaggatt / component",
            "counties": len(by_county),
            "survey_areas": len(allsyms),
            "map_units": tot,
            "map_units_with_a_water_table_depth": withwt,
            "map_units_with_a_water_table_within_60_cm": shallow,
            "units": "centimetres for every depth; percent for ponding presence and component share",
            "aggregation": AGGREGATION,
            "A_NULL_WATER_TABLE_IS_NOT_ZERO": (
                "A null depth is NOT ZERO and it is also not 'unknown'. SSURGO leaves the depth empty "
                "where no water table occurs within the depth the survey describes, about 200 cm for most "
                "Texas map units, so an empty cell is the survey stating that no seasonal water table was "
                "described in the profile — a finding. None is kept as None: writing 0 would invert the "
                "fact and writing a sentinel would invent a measurement."),
            "THIS_IS_NOT_A_GROUNDWATER_SUPPLY": (
                "A seasonal high water table is a drainage, foundation and septic fact about the mapped "
                "soil. It is not an aquifer, not a yield, and not evidence that a well here would produce. "
                "The aquifer under the same tract is a different body of water at a different depth, and "
                "the groundwater lines are what speak to it."),
            "the_parcel_is_located_by_its_CENTROID": (
                "the soil pass samples one point per parcel, so a parcel sits in exactly one map unit here "
                "however many its boundary crosses. A tract straddling a drainage will have soils the "
                "centroid never sees."),
            "the_render_join": (
                "(county, map-unit name). Measured, not assumed: across the counties here the map units "
                "carry as many distinct names as there are units and no county repeats a name. The mukey "
                "is carried on every row as the authoritative identifier, and soil_bulk now retains "
                "parcel.soil_mukey so future runs join on the key itself."),
            "counties_with_a_repeated_map_unit_name": {k: sorted(set(v)) for k, v in dup_names.items()},
        },
        "counties": {k: by_county[k] for k in sorted(by_county)},
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    os.replace(out_path + ".tmp", out_path)
    m = doc["meta"]
    print(f"{os.path.relpath(out_path, ROOT)}: {m['counties']} counties, {m['map_units']:,} map units, "
          f"{m['map_units_with_a_water_table_depth']:,} with a water-table depth "
          f"({m['map_units_with_a_water_table_within_60_cm']:,} within 60 cm)")
    if dup_names:
        print(f"  repeated map-unit names in {len(dup_names)} counties — the join refused them", file=sys.stderr)
    return m


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    build(a.out, a.limit)


if __name__ == "__main__":
    main()
