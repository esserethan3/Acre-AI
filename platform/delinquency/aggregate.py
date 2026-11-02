#!/usr/bin/env python3
"""
aggregate — records into the per-parcel file the stamping pass reads, and the
QA report for the run.

Two outputs, and they live in different trees on purpose:

    cad_local/<County>.delinquency.json    gitignored, beside the county's
                                           parcels. Parcel-level ONLY — built
                                           through schema.summarise(), so it
                                           cannot carry owner identity.
    reports/tax_delinquency/<fips>_qa.json committed. Counts, sums, findings,
                                           provenance. No account numbers, no
                                           identity — a QA file is something a
                                           person pastes into a bug report.

The detailed per-taxing-unit records stay in
cad_local/<County>.delinquency.records.json, restricted, and are what a site
page loads ON DEMAND. They are deliberately not folded into the parcel file:
a map tile request must not carry a parcel's twenty-row tax history.

A SECOND KIND OF ARTIFACT, KEPT IN ITS OWN FILES. A source that is not the
collector's roll — the tax-sale list (salelist.py) — writes the same two
shapes under a `kind` suffix: cad_local/<County>.delinquency.sales.json and
reports/tax_delinquency/<fips>_sales_qa.json. It never overwrites the roll's
files, so a county with both keeps both, and the stamping pass merges them
knowing which is which. Everything that globs *.delinquency.json sees only
the roll's.
"""
from __future__ import annotations
import json, os
from dataclasses import asdict
from datetime import date
from decimal import Decimal

import match as M
import schema as S

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAD = os.path.join(ROOT, "cad_local")
REPORTS = os.path.join(ROOT, "reports", "tax_delinquency")


def _plain(v):
    return str(v) if isinstance(v, Decimal) else v


def _suffix(kind: str | None) -> str:
    return f".{kind}" if kind else ""


def parcel_file(county: str, cad_dir: str = CAD, kind: str | None = None) -> str:
    return os.path.join(cad_dir, f"{county}.delinquency{_suffix(kind)}.json")


def records_file(county: str, cad_dir: str = CAD, kind: str | None = None) -> str:
    return os.path.join(cad_dir, f"{county}.delinquency{_suffix(kind)}.records.json")


def qa_file(county_fips: str, reports_dir: str = REPORTS, kind: str | None = None) -> str:
    return os.path.join(reports_dir, f"{county_fips}_{kind + '_' if kind else ''}qa.json")


def build(county: str, county_fips: str, records: list, *, meta: dict | None = None) -> dict:
    """Parcel-level summaries for every parcel any attached record names."""
    grouped = M.group_by_parcel(records)
    out = {}
    for apn, rs in grouped.items():
        out[apn] = {k: _plain(v) for k, v in asdict(S.summarise(apn, county, county_fips, rs)).items()}
    return {"_meta": dict(meta or {}, county=county, county_fips=county_fips,
                          parcels=len(out), records=len(records),
                          built=date.today().isoformat()),
            "parcels": out}


# Keys of an artifact's _meta that change on every run without the evidence
# changing: the day it was built and the moment a snapshot was replayed. An
# artifact that differs only in these is the SAME artifact.
VOLATILE_META = ("built", "replayed_at")


def unchanged(existing_path: str, payload: dict) -> bool:
    """Is the artifact on disk the same evidence as `payload`, ignoring the
    volatile meta keys? A replay of the same snapshot, or a re-run over a file
    the county has not changed, produces one; rewriting it would move the
    artifact's mtime past the county file's and tell the launch gate the
    pass is behind when nothing new exists to stamp."""
    if not os.path.exists(existing_path):
        return False
    try:
        with open(existing_path, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        return False
    strip = lambda d: {k: v for k, v in (d.get("_meta") or {}).items() if k not in VOLATILE_META}   # noqa: E731
    return strip(old) == strip(payload) and (old.get("parcels") or {}) == json.loads(json.dumps(payload.get("parcels") or {}))


def write(county: str, payload: dict, records: list, *, cad_dir: str = CAD, kind: str | None = None) -> tuple:
    """Write both files atomically. Asserts the wall before writing the parcel
    file — a summary that somehow carried an owner field never reaches disk.
    An artifact identical to the one on disk (but for the volatile meta keys)
    is left untouched, mtime and all: nothing new exists for the stamping
    pass, and the freshness chain must not be told otherwise."""
    for apn, row in payload.get("parcels", {}).items():
        bad = S.carries_pii(row)
        if bad:
            raise ValueError(f"{county}/{apn}: parcel summary carries owner identity {sorted(bad)} — refusing to write")
    os.makedirs(cad_dir, exist_ok=True)
    p = parcel_file(county, cad_dir, kind)
    if unchanged(p, payload):
        return p, records_file(county, cad_dir, kind)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=1, sort_keys=True)
    os.replace(tmp, p)

    r = records_file(county, cad_dir, kind)
    tmp = r + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"_meta": payload.get("_meta", {}),
                   "records": [{k: _plain(v) for k, v in asdict(x).items()} for x in records if x.parcel_id]},
                  fh, indent=1, sort_keys=True)
    os.replace(tmp, r)
    return p, r


def write_qa(county_fips: str, qa: dict, *, reports_dir: str = REPORTS, kind: str | None = None) -> str:
    """The QA record. Committed, so it must carry no identity and no accounts."""
    os.makedirs(reports_dir, exist_ok=True)
    p = qa_file(county_fips, reports_dir, kind)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(qa, fh, indent=1, sort_keys=True)
    os.replace(tmp, p)
    return p


def previous_qa(county_fips: str, reports_dir: str = REPORTS, kind: str | None = None) -> dict | None:
    p = qa_file(county_fips, reports_dir, kind)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def load_parcels(county: str, cad_dir: str = CAD, kind: str | None = None) -> dict:
    p = parcel_file(county, cad_dir, kind)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as fh:
        return json.load(fh).get("parcels", {})
