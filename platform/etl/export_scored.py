#!/usr/bin/env python3
"""
Export scored parcels to GeoJSON for the map — parcels ⨝ parcel_scores.

Two paths, one output shape (app/scored_<key>.geojson):

  # from the live database (the real stack; needs psycopg2 + a loaded/scored DB)
  python3 etl/export_scored.py --county Comal --strategy develop_and_sell_lots

  # DB-free: score cad_local directly and export — no Docker/PostGIS needed,
  # so the map has real engine output the moment txgio_pull.py has run.
  python3 etl/export_scored.py --county Llano --from-cad
  python3 etl/export_scored.py --all --from-cad          # every county pulled

Both emit the best parcels first (gates passed, STANDARD conduct only — SENSITIVE
distress signals stay OUT of the ranked map), capped by --limit so the map stays
snappy.

Each export also upserts a row into app/datasets.json, the manifest the map's
dropdown reads — so a new county appears on the map with no code edit. The
manifest records why parcels were excluded, letting a county that returns
nothing say so (a gate that excluded everything is a finding, not a failure).

The feature builder and manifest logic are pure and unit-tested without a
database (etl/test_etl.py).
"""

from __future__ import annotations
import os, sys, json, glob, argparse


def _cad_load(path):
    """County files may be gzipped at rest (platform/bulk/cadio); sniff, never assume."""
    import importlib.util as _ilu, os as _os
    _spec = _ilu.spec_from_file_location(
        "cadio", _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "bulk", "cadio.py"))
    assert _spec is not None and _spec.loader is not None
    _m = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_m)
    return _m.load(path)

sys.path.insert(0, os.path.dirname(__file__))                       # load_cad_local, score_to_db
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))


# ---- pure GeoJSON builder (no DB, unit-tested) ------------------------------

def feature_from(row: dict, rank: int) -> dict:
    """A joined parcels⨝parcel_scores row -> a GeoJSON Feature.

    `row["geometry"]` is a parsed GeoJSON geometry dict (Point today from a
    centroid, Polygon later from full parcel boundaries). Properties match what
    app/index.html reads."""
    return {
        "type": "Feature",
        "geometry": row["geometry"],
        "properties": {
            "rank": rank,
            "apn": row.get("apn"),
            # Rounded rather than passed through: NUMERIC columns arrive from
            # PostgreSQL as decimal.Decimal, which json.dump refuses. The
            # cad_local path hands over plain floats, so this only ever bit the
            # database path — and only once anyone actually ran it.
            "score": _round(row.get("score"), 1),
            "band_lo": _round(row.get("band_lo"), 1),
            "band_hi": _round(row.get("band_hi"), 1),
            "owner": row.get("owner_name"),
            "acres": _round(row.get("gross_acres"), 2),
            "land_val": _num(row.get("land_value")),
            "conduct": row.get("conduct"),
            "water": _round(row.get("water"), 0),
            "physical": _round(row.get("physical"), 0),
            "entitlement": _round(row.get("entitlement"), 0),
            "financial": _round(row.get("financial"), 0),
            "location": _round(row.get("location"), 0),
            "acquisition": _round(row.get("acquisition"), 0),
            # The intake rows the popup shows under the bars — utilities,
            # highway, city / ETJ, zoning, schools, soil, TxDOT project,
            # growth, power, rail, airport, environment — one sentence each,
            # from the parcel's `site` document (both paths carry one).
            **site_lines(row),
        },
    }


def site_lines(row: dict) -> dict:
    """sitelines.LINES over the row's site document: {name: sentence} for every
    pass that has something to say, nothing for the rest — so a county the
    passes have not reached exports exactly what it did before.

    The tract's position is not handed over, so the lines that look a place up
    in a store (levees, dams, flood maps, LCRA's watershed permit) are not on
    this map: it is plain GeoJSON kept in git, and they would make it three
    times as large. The leads maps and the site page tell them (2026-12-30)."""
    from load_cad_local import site_of
    from sitelines import LINES
    site = site_of(row)
    if not site:
        return {}
    rec = {f"parcel.{k}": v for k, v in site.items()}
    rec.setdefault("parcel.county", row.get("county"))
    out = {}
    for name, fn in LINES.items():
        line = fn(rec)
        if line:
            out[name] = line
    return out


# ---- license gating ---------------------------------------------------------
# An export is something we hand to a client, so it is where a data agreement
# actually bites. The split below is the whole idea: the six sub-scores, the
# composite, the band and the conduct flag are ENGINE OUTPUT — our own work
# product, ours to deliver. Everything in ATTRIBUTE_PROPERTIES is a raw value
# copied from a source, and a restricted source's values must not ride along.
#
# Redacting the attributes still leaves a usable map: a parcel keeps its rank,
# its score, its band, and its six sub-scores. What it loses is the owner name
# and the assessor figures — which is exactly the trade a vendor agreement asks
# for, and the reason a restricted source doesn't have to mean no export.

ATTRIBUTE_PROPERTIES = ("apn", "owner", "acres", "land_val")


class _NOLIC:
    """Stand-in for a license code we don't recognise: no credit to render.
    Redaction is decided separately and already fails closed on the same code."""
    attribution = None


def redact(feature: dict, restricted: bool) -> dict:
    """Null the raw attribute values on a feature, keeping engine output.

    A no-op when `restricted` is False, so the common case (every county today)
    passes through untouched. Records what it removed under `redacted`, because
    a silently thinner export is indistinguishable from missing data."""
    if not restricted:
        return feature
    props = feature["properties"]
    removed = [k for k in ATTRIBUTE_PROPERTIES if props.get(k) is not None]
    for k in removed:
        props[k] = None
    if removed:
        props["redacted"] = removed
    return feature


def _round(v, n):
    return None if v is None else round(float(v), n) if n else int(round(float(v)))


def _num(v):
    return None if v is None else float(v)


def collection(features: list[dict]) -> dict:
    return {"type": "FeatureCollection", "features": features}


# ---- dataset manifest -------------------------------------------------------
# The map reads app/datasets.json instead of a hand-edited list, so exporting a
# new county makes it appear in the dropdown automatically.

def manifest_entry(county: str, strategy: str, fc: dict, provisional: bool,
                   kind: str = "bulk", key: str | None = None,
                   label: str | None = None, note: str | None = None,
                   drops: dict | None = None,
                   attributions: list[str] | None = None) -> dict:
    """One dataset's manifest row.

    `kind` distinguishes the two scoring passes, which carry different fields:
      bulk — every parcel, scored from stored attributes; has the six sub-scores.
      deep — a shortlist scored with live connectors; has flood/slope/frontage.
    """
    scores = [f["properties"]["score"] for f in fc["features"]
              if f["properties"].get("score") is not None]
    geom = {f["geometry"]["type"] for f in fc["features"]}
    default_note = ("Bulk baseline: scored from stored attributes against statutory "
                    "floors only — spec unverified, so bands are wide."
                    if provisional else
                    "Bulk baseline: scored against the verified county ordinance spec.")
    return {
        "key": key or dataset_key(county, strategy),
        "county": county,
        "strategy": strategy,
        "kind": kind,
        "label": label or f"{county} County — {strategy_label(strategy)}",
        "count": len(fc["features"]),
        "score_min": round(min(scores), 1) if scores else None,
        "score_max": round(max(scores), 1) if scores else None,
        "geometry": "Polygon" if "Polygon" in geom else "Point",
        "provisional": provisional,
        "note": note or default_note,
        # why parcels didn't make it — so an empty county explains itself on the map
        "excluded": [{"reason": k, "count": v} for k, v in
                     sorted((drops or {}).items(), key=lambda kv: -kv[1])[:3]],
        # credits this dataset's sources require, and whether raw attribute
        # values were withheld — both travel WITH the data, not in a side note
        "attribution": attributions or [],
        "redacted": bool(fc["features"]) and
                    all(f["properties"].get("redacted") for f in fc["features"]),
    }


# Friendly UI names for the engine's strategy profiles. The engine key stays the
# identifier everywhere (files, DB rows, CLI); these are display labels only, so
# the map reads like the platform's original "lenses" without a second vocabulary
# competing with the engine's.
STRATEGY_LABELS = {
    "develop_and_sell_lots": "Subdivide",
    "hold_and_entitle":      "Land bank",
    "recreational_hold":     "Recreational",
    "ag_exempt_split":       "Ag split",
}


def strategy_label(strategy: str) -> str:
    return STRATEGY_LABELS.get(strategy, strategy.replace("_", " "))


def dataset_key(county: str, strategy: str) -> str:
    return f"{county.lower().replace(' ', '_')}_{strategy}"


def update_manifest(path: str, entry: dict) -> list[dict]:
    """Upsert one dataset into app/datasets.json, keeping the rest.

    Locked and atomic: the post-chain runs three exporters at once, and a
    plain read-modify-write loses whichever county wrote second — or leaves
    the map reading half a file. One advisory lock on a sidecar, held across
    the read and the replace."""
    import fcntl
    lock = path + ".lock"
    with open(lock, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            with open(path) as fh:
                items = json.load(fh)
        except (FileNotFoundError, ValueError):
            items = []
        items = [i for i in items if i.get("key") != entry["key"]] + [entry]
        items.sort(key=lambda i: (i.get("county", ""), i.get("strategy", "")))
        tmp = path + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(items, fh, indent=1)
        os.replace(tmp, path)
        fcntl.flock(lk, fcntl.LOCK_UN)
    return items


def _passes(rec: dict) -> bool:
    """Ranked-map eligibility: gate-clean, not SENSITIVE, has a real score."""
    return bool(rec.get("gates_passed")) and rec.get("conduct") != "SENSITIVE" \
        and rec.get("score") is not None


# ---- DB path (psycopg2, lazy) -----------------------------------------------

_SELECT = """
SELECT p.apn, p.county, ST_AsGeoJSON(p.geom) AS geom_json, p.gross_acres,
       p.owner_name, p.land_value, p.license, p.site,
       s.score, s.band_lo, s.band_hi, s.gates_passed, s.conduct,
       s.water, s.physical, s.entitlement, s.financial, s.location, s.acquisition
FROM parcels p JOIN parcel_scores s USING (apn)
WHERE p.county = %s AND s.strategy = %s AND p.geom IS NOT NULL
ORDER BY s.score DESC NULLS LAST
LIMIT %s
"""


def export_from_db(county: str, strategy: str, limit: int) -> dict:
    """License-gated, like the CAD path: `parcels.license` carries each row's
    terms, so a restricted row loses its attribute VALUES and keeps its score.
    Gated per ROW rather than per dataset, because the database can hold
    counties from different sources side by side."""
    from landingest import LICENSE_CODES, UNKNOWN_LICENSE
    from psycopg2.extras import RealDictCursor
    from load_cad_local import connect
    conn = connect(); cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(_SELECT, (county, strategy, limit))
    feats, rank = [], 0
    for row in cur:
        row = dict(row)
        if not _passes(row):
            continue
        lic = LICENSE_CODES.get(row.get("license") or "", UNKNOWN_LICENSE)
        row["geometry"] = json.loads(row.pop("geom_json"))
        rank += 1
        feats.append(redact(feature_from(row, rank), not lic.redistributable))
    conn.close()
    return collection(feats)


def db_licenses(county: str) -> list[str]:
    """Distinct license codes among a county's loaded parcels. Answers 'what
    terms is this dataset actually under' from the data itself rather than from
    the loader's intent, and feeds the manifest's attribution."""
    from load_cad_local import connect
    conn = connect(); cur = conn.cursor()
    cur.execute("SELECT DISTINCT license FROM parcels WHERE county = %s", (county,))
    out = sorted(r[0] for r in cur.fetchall() if r[0])
    cur.close(); conn.close()
    return out


# ---- DB-free path: score cad_local directly ---------------------------------

def county_license(cad_dir: str, county: str):
    """The terms on a county's local CAD export, from its optional `"_license"`
    key. Same rule LocalCadConnector applies, so the map and the engine can
    never disagree about what a county's data allows."""
    from landingest import LICENSE_CODES, PUBLIC_RECORD, UNKNOWN_LICENSE
    try:
        declared = _cad_load(os.path.join(cad_dir, f"{county}.json")).get("_license")
    except (FileNotFoundError, ValueError, OSError):
        return PUBLIC_RECORD
    if declared is None:
        return PUBLIC_RECORD
    return LICENSE_CODES.get(declared, UNKNOWN_LICENSE)


def export_from_cad(county: str, strategy: str, limit: int, cad_dir: str,
                    drops: dict | None = None) -> dict:
    """Score a county's cad_local parcels in memory and export the top N. Same
    output as the DB path; lets the map show real engine output with no database.

    `drops` (optional) is filled with a tally of why parcels were excluded, so a
    zero-parcel county reports a reason instead of looking like a broken export."""
    from load_cad_local import record_to_row, COLUMNS
    # One overlay set for the whole county pass. A missing layer is announced
    # rather than silently degrading: the gates that key on it simply stop
    # firing, which is how Travis's aquifer floor was off for every parcel the
    # bulk path had ever scored.
    ov = None
    try:
        from landoverlay import Overlays
        _o = Overlays()
        if {"aquifers", "edwards_zones"} <= set(_o.layer_names()):
            ov = _o
    except Exception:
        ov = None
    if ov is None:
        print("  !! aquifer/Edwards overlays unavailable — county gates that key "
              "on them CANNOT FIRE for this export")
    from landfeeds import load_live
    import score_to_db as s2d
    from landspec import places_for, yield_bound
    spec = load_live(os.path.join(cad_dir, "..", "county_rules.yaml"))
    path = os.path.join(cad_dir, f"{county}.json")
    data = _cad_load(path)                     # plain or gzipped at rest
    lic = county_license(cad_dir, county)

    d = drops if drops is not None else {}
    scored = []
    for apn, rec in data.items():
        if not isinstance(rec, dict):
            continue
        row: dict = dict(zip(COLUMNS, record_to_row(county, apn, rec)))
        # The aquifer answer the county gates key on, per parcel, from the
        # polygons — not a default. Without it Travis's 5-acre well floor
        # cannot fire at all.
        #
        # Prefer the STORED answer: bulk/overlay_bulk.py writes it once, and
        # recomputing it here costs 3.9 ms per parcel against 1.9 MB of aquifer
        # rings — about fifty minutes for Travis, paid again on every rebuild.
        # The live path stays as the fallback so an un-located county still
        # scores correctly, just slowly.
        if "parcel.over_trinity_or_edwards" in rec:
            row["over_trinity_or_edwards"] = rec["parcel.over_trinity_or_edwards"]
            row["over_edwards_recharge"] = rec.get("parcel.over_edwards_recharge", False)
        elif ov is not None and row.get("lat") is not None:
            aq = {str(h.get("AQ_NAME") or "").upper()
                  for h in ov.hits(row["lat"], row["lon"], "aquifers")}
            row["over_trinity_or_edwards"] = any(
                "TRINITY" in n or "EDWARDS" in n for n in aq)
            row["over_edwards_recharge"] = any(
                "Recharge" in str(h.get("TYPE") or "")
                for h in ov.hits(row["lat"], row["lon"], "edwards_zones"))
        if row["lon"] is None or row["lat"] is None:
            d["no centroid"] = d.get("no centroid", 0) + 1
            continue                                   # nothing to map
        # The reservoir bands, Edwards zones and management area that six counties' lot rules turn on.
        row["places"] = places_for(s2d.county_for(spec, county)[0], row["lat"], row["lon"], ov and ov.hits)
        sc = s2d.score_row(spec, row, strategy)
        if not _passes(sc):
            if sc.get("conduct") == "SENSITIVE":
                d["conduct quarantine"] = d.get("conduct quarantine", 0) + 1
            elif sc.get("score") is None:
                d["no determinable score"] = d.get("no determinable score", 0) + 1
            else:
                for g in sc.get("blocking") or ["gate"]:
                    d[f"gate:{g}"] = d.get(f"gate:{g}", 0) + 1
            continue
        # A "develop and sell lots" map must not carry parcels that cannot
        # produce a single conforming lot. 97% of the published Travis dataset
        # did: 486 of 500 parcels yielded ZERO, median 0.19 acres, against a
        # 1.0-acre state floor and a 5.0-acre county floor. The strategy's whole
        # premise is subdividing, and this had never been checked.
        #
        # A measured zero excludes. UNKNOWN does not: yield_bound returns None
        # for underwritable_lots wherever the county floor is unverified, and
        # dropping those would silently empty a provisional county — absence of
        # a floor is not a finding of no yield.
        if strategy == "develop_and_sell_lots":
            _cty, _ = s2d.county_for(spec, county)
            if yield_bound(spec, _cty, s2d.build_parcel(row))["underwritable_lots"] == 0:
                d["yields no conforming lot"] = d.get("yields no conforming lot", 0) + 1
                continue
        merged = {**row, **sc, "owner_name": row.get("owner_name"),
                  "geometry": {"type": "Point", "coordinates": [row["lon"], row["lat"]]}}
        scored.append(merged)

    scored.sort(key=lambda r: r["score"], reverse=True)
    feats = [redact(feature_from(r, i + 1), not lic.redistributable)
             for i, r in enumerate(scored[:limit])]
    return collection(feats)


# ---- CLI --------------------------------------------------------------------

def counties_in(cad_dir: str) -> list[str]:
    """Every county with a cad_local pull (excludes the checked-in example)."""
    return sorted(os.path.splitext(os.path.basename(p))[0]
                  for p in glob.glob(os.path.join(cad_dir, "*.json"))
                  if not p.endswith(".example.json"))


def is_provisional(county: str) -> bool:
    """True when the county scores on statutory floors only — either it has no
    spec entry, or its entry is still a stub. Same rule score_to_db applies."""
    from landfeeds import load_live
    import score_to_db as s2d
    spec = load_live(os.path.join(os.path.dirname(__file__), "..", "..", "county_rules.yaml"))
    return s2d.county_for(spec, county)[1]


def main():
    ap = argparse.ArgumentParser(description="Export scored parcels to GeoJSON for the map.")
    ap.add_argument("--county", help="one county (or --all for every cad_local pull)")
    ap.add_argument("--all", action="store_true", help="export every county in cad_local")
    ap.add_argument("--strategy", default="develop_and_sell_lots")
    ap.add_argument("--limit", type=int, default=500, help="max parcels (best first)")
    ap.add_argument("--from-cad", action="store_true",
                    help="score cad_local directly instead of reading the database")
    ap.add_argument("--cad-dir", default=os.path.join(
        os.path.dirname(__file__), "..", "..", "cad_local"))
    ap.add_argument("--out", help="output path (single county only)")
    args = ap.parse_args()

    cad_dir = os.path.abspath(args.cad_dir)
    app_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app"))
    if args.all:
        counties = counties_in(cad_dir)
    elif args.county:
        counties = [args.county]
    else:
        ap.error("need --county <name> or --all")

    for county in counties:
        drops: dict = {}
        try:
            fc = (export_from_cad(county, args.strategy, args.limit, cad_dir, drops)
                  if args.from_cad else
                  export_from_db(county, args.strategy, args.limit))
        except (FileNotFoundError, ValueError) as e:
            print(f"  skip {county}: {e}", file=sys.stderr)
            continue

        key = dataset_key(county, args.strategy)
        out = os.path.abspath(args.out) if (args.out and len(counties) == 1) \
            else os.path.join(app_dir, f"scored_{key}.geojson")
        with open(out, "w") as fh:
            json.dump(fc, fh)
        # Attribution comes from wherever the data actually came from: the county
        # file on the CAD path, the loaded rows on the DB path.
        if args.from_cad:
            lic = county_license(cad_dir, county)
            credits = [lic.attribution] if lic.attribution else []
        else:
            from landingest import LICENSE_CODES
            lic = None
            credits = sorted({a for code in db_licenses(county)
                              if (a := (LICENSE_CODES.get(code) or _NOLIC).attribution)})
        entry = manifest_entry(county, args.strategy, fc, is_provisional(county),
                               drops=drops, attributions=credits)
        update_manifest(os.path.join(app_dir, "datasets.json"), entry)
        rng = (f"{entry['score_min']}–{entry['score_max']}"
               if entry["score_min"] is not None else "no scores")
        print(f"  {county:12} {len(fc['features']):>5} parcels  score {rng}"
              f"{'  (provisional)' if entry['provisional'] else ''}"
              f"{'  [attributes redacted]' if entry['redacted'] else ''}")
        # explain a thin/empty result rather than leaving it a mystery
        if drops and len(fc["features"]) < args.limit:
            top = sorted(drops.items(), key=lambda kv: -kv[1])[:3]
            print("               excluded: " +
                  ", ".join(f"{k} × {v:,}" for k, v in top))

    print(f"\nmanifest -> {os.path.join(app_dir, 'datasets.json')}")


if __name__ == "__main__":
    main()
