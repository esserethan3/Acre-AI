#!/usr/bin/env python3
"""
digest_leads — the morning call sheet: top leads per county, one file.

    python3 platform/etl/digest_leads.py            # top 15 per county
    python3 platform/etl/digest_leads.py --top 25

Buyers work from spreadsheets, not map popups. This reads the exported
leads_*.geojson (so it shows EXACTLY what the map shows — one source of
truth) and writes two gitignored files next to the rest of the derived data:

    cad_local/digest.csv    every column, machine-sortable
    cad_local/digest.md     top slice per county, readable over coffee

Only CLEAR-vetted leads make the digest — a call sheet with blocked parcels on
it wastes the morning. Leads the live CAD check found to be IMPROVED are
dropped for the same reason: the appraisal district's own record says a house
stands there, so the "discount" is measuring the neighbours' land against this
parcel's buildings.

That is not a rare edge. In the two improvement-blind counties, measured
against their own CAD records: 56% of Williamson's checked leads carry real
structures, and Travis climbs from 15% among its deepest discounts to 66% by
rank 2,400.

Every honesty artifact rides along — vet unknowns, live CAD verdicts,
assemblage lines, terrain, flood and road access, the improvement-blind
caveat. Owner names
are not in the geojson, so they cannot be here either.
"""

from __future__ import annotations
import argparse, csv, json, os
from datetime import date

import leadfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
APP = os.path.join(ROOT, "platform", "app")

COLS = ["county", "rank", "apn", "acres", "vpa", "score", "play", "lots",
        "basis_per_lot", "vet", "vet_pending", "tcad", "terrain", "flood",
        "access", "stale", "notes", "price", "buyers",
        "cluster", "held", "recent_buyer", "flags", "legal", "district", "pgma",
        # the intake rows, as the map shows them — one sentence each
        "if_public_water", "utilities", "road", "highway", "streams", "rail", "airport", "city", "zoning",
        "schools", "services", "soil", "landcover", "wildfire", "severe_weather", "hazard_index", "levees", "sea_level", "radon", "geology", "floodzones", "wetlands", "incentives", "incentive_geography", "housing_market", "agriculture", "cropland", "air", "protected", "historic", "mineral_sites", "aggregate_sites", "habitat", "evacuation", "groundwater", "traffic", "tax", "project", "growth", "environment", "power", "fiber",
        "lat", "lon"]


def short_access(s: str | None) -> str | None:
    """The map's access line, shortened to fit a table cell.

    Derived from the exported string rather than recomputed from the metres,
    so the sheet cannot disagree with the popup about which leads are flagged
    or how far they are. Pure; unit-tested.
    """
    if not s:
        return None
    return "nearest road " + s.split(" to ")[0]


def point_of(geom: dict | None) -> tuple[float | None, float | None]:
    """A lead's (lon, lat): the point itself, or a polygon's bounding-box
    centre. The value-lead exports are points; the energy and solar products
    export the parcel outline and the digest must not die on them. Pure;
    unit-tested."""
    if not geom or "coordinates" not in geom:
        return None, None
    if geom.get("type") == "Point":
        lon, lat = geom["coordinates"][:2]
        return lon, lat
    xs, ys = [], []
    stack = [geom["coordinates"]]
    while stack:
        c = stack.pop()
        if isinstance(c, (list, tuple)) and c and isinstance(c[0], (int, float)):
            xs.append(c[0]); ys.append(c[1])
        elif isinstance(c, (list, tuple)):
            stack.extend(c)
    if not xs:
        return None, None
    return round((min(xs) + max(xs)) / 2, 6), round((min(ys) + max(ys)) / 2, 6)


def rows_of(county: str, feats: list, top: int) -> list[dict]:
    """Top CLEAR leads as flat dicts. Pure; unit-tested."""
    out = []
    for f in feats:
        p = f["properties"]
        if p.get("vet") == "BLOCKED":
            continue
        # TCAD says a house stands on it; that is not a land discount
        if (p.get("tcad") or "").startswith("⛔"):
            continue
        lon, lat = point_of(f.get("geometry"))
        out.append({**{c: p.get(c) for c in COLS if c not in ("county", "lat", "lon")},
                    "county": county, "lat": lat, "lon": lon})
        if len(out) >= top:
            break
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top", type=int, default=15)
    args = ap.parse_args()

    man_path = os.path.join(APP, "leads.json")
    if not os.path.exists(man_path):
        raise SystemExit("no app/leads.json — run refresh_leads.sh first")
    with open(man_path, encoding="utf-8") as fh:
        manifest = {e["key"]: e for e in json.load(fh)}

    all_rows, confirmed = [], []
    for src in leadfile.paths(APP):                 # either export format, one file per dataset
        key = leadfile.key_of(src)
        entry = manifest.get(key)
        # The energy, solar and industrial products have their own sheets and
        # columns; this digest is the value-lead sheet only.
        if entry and entry.get("strategy") not in (None, "value_leads"):
            continue
        if not entry and key.split("_")[1] in ("energy", "solar", "industrial"):
            continue
        county = entry["county"] if entry else key.split("_", 1)[1].title()
        feats = leadfile.load(src)["features"]    # already rank-ordered
        all_rows.append((county, entry, rows_of(county, feats, args.top)))
        # The confirmed set is NOT capped per county: it is the whole point of
        # having spent the live queries, and there are only a few hundred of
        # them statewide. rows_of already drops BLOCKED and improved leads.
        confirmed += [r for r in rows_of(county, feats, 10 ** 6)
                      if (r.get("tcad") or "").startswith("✓")]

    csv_path = os.path.join(ROOT, "cad_local", "digest.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS)
        w.writeheader()
        for _, _, rows in all_rows:
            w.writerows(rows)

    md_path = os.path.join(ROOT, "cad_local", "digest.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(f"# Acre-AI lead digest — {date.today().isoformat()}\n\n"
                 f"Top {args.top} gate-clear leads per county, deepest discount "
                 f"first. Assessed is not asking: every row is a lead to pull "
                 f"comps on, not a price. Derived data — do not redistribute.\n")

        # The strongest evidence this pipeline can produce, and until now it
        # was scattered across county sections where nobody could see it as a
        # set: the county's OWN records say vacant, the land value alone still
        # clears the discount bar, and every gate that could run passed.
        if confirmed:
            confirmed.sort(key=lambda r: -(r.get("score") or 0))
            fh.write(f"\n## Live-CAD confirmed — {len(confirmed)} leads\n\n"
                     "The appraisal district's own record says no meaningful "
                     "improvement, the LAND value alone still clears the "
                     "discount bar, and the engine's gates passed. Everything "
                     "else on this sheet is a lead; these are the ones already "
                     "checked against the county.\n\n"
                     "| county | APN | ac | $/ac | disc | play | notes |\n"
                     "|--------|-----|---:|-----:|-----:|------|-------|\n")
            for r in confirmed:
                notes = " · ".join(x for x in (r.get("flood"), r.get("stale"), r.get("notes"),
                                               short_access(r.get("access")),
                                               r.get("cluster"),
                                               r.get("flags")) if x)
                fh.write(f"| {r['county']} | {r['apn']} | {r['acres']:g} "
                         f"| {r['vpa'] or ''} | {r['score']:g}% "
                         f"| {(r['play'] or '').split(' (')[0]} | {notes[:80]} |\n")

        # What a buyer opens first: the best of everything, county-blind.
        # Ranked on discount alone, which is the only figure comparable across
        # counties — $/acre is not, and the play depends on local rules.
        # Drawing from the per-county pools is exact, not an approximation: a
        # lead outside its county's top N has N better leads already in the
        # pool, so it cannot belong in a global top N.
        best = sorted((r for _, _, rows in all_rows for r in rows),
                      key=lambda r: -(r.get("score") or 0))[:args.top]
        fh.write(f"\n## Best {len(best)} statewide\n\n"
                 "Ranked on discount only — the one figure comparable across "
                 "county lines.\n\n"
                 "| county | APN | ac | $/ac | disc | play | notes |\n"
                 "|--------|-----|---:|-----:|-----:|------|-------|\n")
        for r in best:
            notes = " · ".join(x for x in (r.get("tcad"), r.get("cluster"),
                                           r.get("flags"), r.get("pgma")) if x)
            fh.write(f"| {r['county']} | {r['apn']} | {r['acres']:g} "
                     f"| {r['vpa'] or ''} | {r['score']:g}% "
                     f"| {(r['play'] or '').split(' (')[0]} | {notes[:90]} |\n")
        for county, entry, rows in all_rows:
            fh.write(f"\n## {county} ({len(rows)} shown)\n\n")
            if entry and "improvement" in entry.get("note", ""):
                fh.write("> improvement-blind market basis — discounts partly "
                         "reflect the neighbors' houses; lean on the live-CAD column\n\n")
            fh.write("| # | APN | ac | $/ac | disc | play | vet | TCAD / notes |\n"
                     "|--:|-----|---:|-----:|-----:|------|-----|--------------|\n")
            for r in rows:
                # terrain only when it costs something — every row is
                # "flat/rolling" otherwise and the column becomes noise. Flood
                # always, because any share of it is a constraint to weigh.
                terr = r.get("terrain") or ""
                notes = " · ".join(x for x in (
                    r.get("tcad"), r.get("flood"), r.get("stale"), r.get("notes"),
                    short_access(r.get("access")),
                    terr if ("hilly" in terr or "steep" in terr) else None,
                    r.get("cluster"), r.get("flags")) if x)
                fh.write(f"| {r['rank']} | {r['apn']} | {r['acres']:g} "
                         f"| {r['vpa'] or ''} | {r['score']:g}% "
                         f"| {(r['play'] or '').split(' (')[0]} "
                         f"| {r['vet'] or '—'} | {notes[:110]} |\n")
    n = sum(len(r) for _, _, r in all_rows)
    print(f"digest: {n} leads across {len(all_rows)} counties -> "
          f"{os.path.basename(csv_path)} + {os.path.basename(md_path)}")


if __name__ == "__main__":
    main()
