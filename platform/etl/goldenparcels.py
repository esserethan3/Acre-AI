"""Golden parcels for the oilfield rows: eight parcel records whose thirty-seven oilfield rows were read by hand against
their source records, kept in platform/etl/golden/oilfield_parcels.json and checked by the ETL suite.

    python3 platform/etl/goldenparcels.py --check      # every row against the text that was checked by hand
    python3 platform/etl/goldenparcels.py --write      # after a re-check by hand: the rows and their stores' hashes

WHAT. Each parcel record is a point with the county and groundwater district a parcel there carries (no owner, account
or address): five in the places the oilfield-water next-steps plan named for its spot check (step 8), and three
controls its second round named (step 19) — the Hill Country, where the rows should say absences; a district whose
rules require a permit for a frac-supply well; and the Midland Basin outside Martin County. For each of the thirty-seven
rows the file keeps the text as rendered, the data files the row read while rendering (sha256, first 16 hex), the
facts that were checked against a source by hand — API, UIC and permit numbers, distances and dates, each with the
source record it was checked against, and a `differs` note where a store's rounding of a position leaves the row one
off its source at a ring's edge (round 7, step 62) — the facts that hold whatever a refresh brings (a ring the parcel
lies in, its RRC district), and the rows that must stay silent there (at a control, with what each silence was checked
against).

HOW A CHECK READS. While a row's stores are byte for byte the ones it was checked against, the row must be the checked text
exactly. Once a store is refreshed the row is reported stale — re-read it against its sources, then --write — and only its
lasting facts and silences are still held. A row's stores are traced, not declared: --write renders each row in a process
of its own with file opens recorded, so a store a row starts reading is caught.

WHAT IT IS NOT. A check of the rows against their sources happens by hand; this file only holds the result still. A golden
parcel is not a parcel anyone owns or a site anyone proposed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FIXTURE = os.path.join(HERE, "golden", "oilfield_parcels.json")
KEYS = ("oilfield_supply_wells", "oilfield_demand", "oilfield_water_quality", "brackish_band", "disposal_wells", "seismicity",
        "oil_gas_wellbores", "usable_water_bound", "produced_water_chemistry", "produced_water_permits",
        "seismic_response_area", "swd_screen", "daily_injection", "enhanced_recovery", "frac_activity", "orphan_wells",
        "commercial_waste_sites", "desal_plant", "drilling_permits", "frac_water_ahead", "produced_water_tests",
        "oilfield_violations", "oil_wells", "offset_design", "h8_spills", "salinity_trend", "unit_water",
        "ul_water", "ul_surface", "state_lease_bids", "state_minerals", "state_lease_terms", "pooled_units",
        "state_easement_rates", "shaking", "carbon_storage", "storage_brine")          # round 6, step 55


def sha16(rel: str) -> str | None:
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return None
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def load(path: str = FIXTURE) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def render(records: dict) -> dict:
    """{parcel: {row: text or None}} rendered in this process."""
    sys.path.insert(0, HERE)
    import sitelines                                                       # noqa: E402
    return {name: {k: sitelines.LINES[k](dict(rec)) for k in KEYS} for name, rec in records.items()}


def check(path: str = FIXTURE, rendered: dict | None = None) -> dict:
    """{'match': [...], 'differs': [...], 'stale': [...], 'lasting_missing': [...], 'not_silent': [...]}, each a list of
    'parcel/row' (with the missing fact for lasting_missing)."""
    g = load(path)
    got = rendered if rendered is not None else render({n: p["record"] for n, p in g["parcels"].items()})
    out = {"match": [], "differs": [], "stale": [], "lasting_missing": [], "not_silent": []}
    for name, p in g["parcels"].items():
        for k in KEYS:
            row = got[name][k]
            where = f"{name}/{k}"
            if all(sha16(f) == h for f, h in (p["stores"].get(k) or {}).items()):
                out["match" if row == p["lines"].get(k) else "differs"].append(where)
            else:
                out["stale"].append(where)
            for fact in (p.get("always") or {}).get(k, []):
                if fact not in (row or ""):
                    out["lasting_missing"].append(f"{where}: {fact}")
            if k in (p.get("silent") or []) and row:
                out["not_silent"].append(where)
    return out


def _trace(key: str, record: dict) -> dict:
    """Render one row in a process of its own with file opens recorded: {'files': [...], 'line': text or None}."""
    code = (
        "import builtins, gzip, io, json, os, sys\n"
        f"ROOT = {ROOT!r}\n"
        "seen = set()\n"
        "def note(f):\n"
        "    try:\n"
        "        rel = os.path.relpath(os.path.abspath(os.fspath(f)), ROOT)\n"
        "    except TypeError:\n"
        "        return\n"
        "    if rel.startswith('data' + os.sep):\n"
        "        seen.add(rel)\n"
        "_o, _g = builtins.open, gzip.open\n"
        "def o(f, *a, **k):\n"
        "    note(f)\n"
        "    return _o(f, *a, **k)\n"
        "def g(f, *a, **k):\n"
        "    note(f)\n"
        "    return _g(f, *a, **k)\n"
        f"sys.path.insert(0, {HERE!r})\n"
        "import sitelines\n"
        "builtins.open = io.open = o\n"            # a module's import-time reads are not a row's stores
        "gzip.open = g\n"
        f"line = sitelines.LINES[{key!r}](json.loads(sys.argv[1]))\n"
        "print(json.dumps({'files': sorted(seen), 'line': line}))\n")
    r = subprocess.run([sys.executable, "-c", code, json.dumps(record)], capture_output=True, text=True, cwd=ROOT,
                       timeout=900)
    if r.returncode:
        raise RuntimeError(f"{key}: {r.stderr[-1500:]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def write(path: str = FIXTURE) -> dict:
    """Re-render every row with its stores traced and keep the hand-checked facts; refuses when a checked or lasting fact
    is no longer in its row, or a silent row speaks — those are the rows to re-read against their sources first."""
    g = load(path)
    for name, p in g["parcels"].items():
        for k in KEYS:
            t = _trace(k, p["record"])
            line = t["line"]
            for fact in [c["text"] for c in (p.get("checked") or {}).get(k, [])] + list((p.get("always") or {}).get(k, [])):
                if fact not in (line or ""):
                    raise SystemExit(f"{name}/{k}: a fact checked by hand is no longer in the row — re-read it: {fact}")
            if k in (p.get("silent") or []) and line:
                raise SystemExit(f"{name}/{k}: the row was silent when checked and now speaks — re-read it")
            p["lines"][k] = line
            p["stores"][k] = {f: sha16(f) for f in t["files"]}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(g, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    return g


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", action="store_true", help="with --check: print the result as JSON")
    a = ap.parse_args(argv)
    if a.write:
        write()
        print(f"wrote {os.path.relpath(FIXTURE, ROOT)}")
        return 0
    r = check()
    if a.json:
        print(json.dumps(r))
    else:
        print(f"{len(r['match'])} rows as checked by hand, {len(r['stale'])} with a store refreshed since (re-read them), "
              f"{len(r['differs'])} different with their stores unchanged")
        for kind in ("differs", "lasting_missing", "not_silent", "stale"):
            for x in r[kind]:
                print(f"  {kind}: {x}")
    return 1 if (r["differs"] or r["lasting_missing"] or r["not_silent"]) else 0


if __name__ == "__main__":
    sys.exit(main())
