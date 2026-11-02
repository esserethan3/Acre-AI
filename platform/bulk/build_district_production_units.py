#!/usr/bin/env python3
"""A district's own ALLOCATION UNITS and DRILLING-PERMIT register, published as
public layers on the map service its public dashboard loads
→ data/water/district_production_units.json and data/water/district_drilling_permits.json

    python3 platform/bulk/build_district_production_units.py [--only npgcd]

North Plains GCD's public map page (npgcd.halff.com/Map/Public, linked from
the District's website) loads the NorthPlainsGCD_PROD service on the Halff
GMS server — the same service its well register was read from — and that
service carries two more layers that are not wells:

  GPU (5,707 polygons)        the District's Groundwater Production Units:
                              the tract a production allowance attaches to.
                              North Plains regulates production PER UNIT ACRE
                              — Rule 8.3 sets the Allowable Annual Production
                              at 1.5 acre-feet per acre per year per GPU, a
                              GPU being up to 1,600 acres (district_rules.yaml,
                              VERIFIED) — so a unit's acreage is the base of
                              its allocation. The layer carries the unit's
                              acreage, its type (Single Unit, Joined, City
                              Unit Property, Dormant, Non-Reporting, Rig
                              Supply) and a CBE flag whose meaning the
                              service does not state. Its Number, Name (a
                              holder-like name) and CBENote (which carries a
                              person's telephone number and e-mail) are
                              dropped at the row and never read into a store.

  Permits by Status (20,006)  the District's drilling-permit register, 1950
                              to date: status (Complete, Cancelled,
                              Administrative, Board, Permit, Pre-/Post-Drill
                              Inspection), application, approval and
                              expiration dates, and the position EXPECTED at
                              application. It carries no volume. Its Number,
                              Applicant, Driller and GPUNumber are dropped.

WHAT THESE ARE NOT. A production unit's acreage times the rule's ceiling is
the UNIT's allowable annual production under the rule as adopted, before
any management-zone reduction (Rule 8.4) and before the District's own
reading of the unit; it is not a permit, not a metered volume, not the
unit's reported production and never water available to a new project on
or near the unit. A drilling permit says a well was applied for at an
expected position and what became of the application; it says nothing
about how much the well may pump, and the register carries no volume. A
1900-01-01 date is the service's placeholder and is read as no date.

RETENTION. No unit number, name or note; no permit number, applicant,
driller or unit number; the service Ids are not carried. Rows are checked
against each layer's own count and refused on a mismatch; the write is
atomic; a refresh of one district keeps the others.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from positions import keep as keep_place  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)
from build_district_well_registers import _county_of, _edit, _num, _rows  # noqa: E402

OUT_UNITS = os.path.join(ROOT, "data", "water", "district_production_units.json")
OUT_PERMITS = os.path.join(ROOT, "data", "water", "district_drilling_permits.json")
RULES = os.path.join(ROOT, "data", "water", "district_rules.yaml")
NPGCD = "https://gisservices.halff.com/ags/rest/services/NorthPlainsGCD/NorthPlainsGCD_PROD/MapServer"
PLACEHOLDER_MS = -2208988800000  # 1900-01-01, the service's empty date

SOURCES = {
    "npgcd": {
        "district": "North Plains Groundwater Conservation District", "rules_key": "North Plains GCD",
        "units_layer": f"{NPGCD}/3", "permits_layer": f"{NPGCD}/6",
        "evidence": "loaded by the District's public map page npgcd.halff.com/Map/Public, which the District's website links (the same service the register was read from)",
        "units_meaning": "the District's Groundwater Production Units — the tracts its per-acre production allowance attaches to (Rule 8.3)",
        "permits_meaning": "the District's drilling-permit register (the service's vw_PermitListing view): what was applied for, where it was expected, and what became of it",
        "units_drop": ["Id", "Number", "Name", "CBENote", "Shape"], "permits_drop": ["Id", "Number", "Applicant", "Driller", "GPUNumber", "Position"],
    },
}


def _rule(key: str) -> dict:
    """The District's per-acre production rule as encoded and verified in district_rules.yaml, carried with the units so the reader cites it."""
    try:
        import yaml  # noqa: E402
        with open(RULES, encoding="utf-8") as fh:
            r = ((yaml.safe_load(fh) or {}).get("districts") or {}).get(key) or {}
    except Exception:  # noqa: BLE001
        r = {}
    return {k: r.get(k) for k in ("production_limit_afy_per_acre", "basis", "applies_to", "source_title", "source_url", "as_of", "status") if r.get(k) is not None}


def _year(v):
    """The year of an ArcGIS epoch-millisecond date, negative (pre-1970) included; the 1900 placeholder is handled by the caller."""
    if v in (None, "", 0) or not isinstance(v, (int, float)):
        return None
    y = (_dt.datetime(1970, 1, 1, tzinfo=_dt.timezone.utc) + _dt.timedelta(milliseconds=v)).year
    return y if 1900 < y <= 2100 else None


def _ring(ring: list) -> list:
    return [[round(x, 5), round(y, 5)] for x, y in ring]


def read_units(spec: dict) -> tuple[list[dict], dict]:
    feats, info, expected = _rows(spec["units_layer"])
    names = [f["name"] for f in info.get("fields") or []]
    rows, zero_acres, no_shape = [], 0, 0
    for f in feats:
        a, g = f["attributes"], f.get("geometry") or {}
        rings = [_ring(r) for r in (g.get("rings") or []) if len(r) >= 4]
        if not rings:
            no_shape += 1
            continue
        xs = [p[0] for p in rings[0]]
        ys = [p[1] for p in rings[0]]
        lon, lat = round(sum(xs) / len(xs), 6), round(sum(ys) / len(ys), 6)
        acres = _num(a.get("Acreage"))
        if not acres:
            zero_acres += 1
        r = {"district": spec["district"], "type": (a.get("Type") or "").strip() or "not set", "acres": acres,
             "cbe_as_printed": a.get("CBEText"), "lat": lat, "lon": lon, "county": _county_of(lon, lat),
             "bbox": [round(min(xs), 5), round(min(ys), 5), round(max(xs), 5), round(max(ys), 5)], "rings": rings}
        rows.append(r)
    rows.sort(key=lambda r: (r.get("county") or "~", r["lat"], r["lon"]))
    meta = {"layer": spec["units_layer"], "meaning": spec["units_meaning"], "public_evidence": spec["evidence"],
            "publisher": "the District's dashboard vendor (Halff) on the District's behalf",
            "service_count": expected, "rows_read": len(feats), "units_carried": len(rows), "units_without_a_shape": no_shape,
            "units_with_zero_acres": zero_acres, "acres_total": round(sum(r["acres"] or 0 for r in rows), 1),
            "acres_max": max((r["acres"] or 0) for r in rows) if rows else None,
            "by_type": dict(Counter(r["type"] for r in rows).most_common()), "cbe_flagged_yes": sum(1 for r in rows if r.get("cbe_as_printed") == "Yes"),
            "cbe": "a Yes/No flag the service prints as CBEText; the service does not say what CBE stands for and it is kept as printed, not interpreted",
            "data_last_edited": _edit(info), "dropped_fields": [n for n in names if n in spec["units_drop"]],
            "fields_not_mapped": sorted(n for n in names if n not in spec["units_drop"] and n not in ("Type", "CBE", "CBEText", "Acreage")),
            "geometry": "polygon rings in WGS84 as served, rounded to 5 decimals (about a metre); the centroid is the mean of the outer ring's vertices; county by that centroid",
            "rule": _rule(spec["rules_key"]), "retrieved": _dt.date.today().isoformat()}
    return rows, meta


def read_permits(spec: dict) -> tuple[list[dict], dict]:
    feats, info, expected = _rows(spec["permits_layer"], geometry=False)
    names = [f["name"] for f in info.get("fields") or []]
    rows, undated, placeholder, unplaced = [], 0, Counter(), 0
    for f in feats:
        a = f["attributes"]
        lat, lon = _num(a.get("LatitudeExpected")), _num(a.get("LongitudeExpected"))
        if not lat or not lon:  # a 0,0 position is the service's empty position, not a place
            lat = lon = None
            unplaced += 1
        r = {"district": spec["district"], "status": (a.get("Status") or "").strip() or "not set"}
        for src, dst in (("ApplicationDate", "application_year"), ("ApprovalDate", "approval_year"), ("Expiration", "expiration_year")):
            v = a.get(src)
            if v is not None and v <= PLACEHOLDER_MS:
                placeholder[dst] += 1
                v = None
            r[dst] = _year(v)
        if r["application_year"] is None:
            undated += 1
        if lat is not None and lon is not None:
            r["lat"], r["lon"] = keep_place(lat), keep_place(lon)
            r["county"] = _county_of(lon, lat)
        rows.append(r)
    rows.sort(key=lambda r: (r.get("county") or "~", r.get("application_year") or 0, r.get("lat") or 0, r.get("lon") or 0))
    years = [r["application_year"] for r in rows if r.get("application_year")]
    meta = {"layer": spec["permits_layer"], "meaning": spec["permits_meaning"], "public_evidence": spec["evidence"],
            "publisher": "the District's dashboard vendor (Halff) on the District's behalf",
            "service_count": expected, "rows_read": len(feats), "permits_carried": len(rows), "permits_without_an_application_year": undated, "permits_without_a_position": unplaced,
            "placeholder_1900_dates_read_as_none": dict(placeholder), "with_an_approval_year": sum(1 for r in rows if r.get("approval_year")),
            "application_years": [min(years), max(years)] if years else None, "by_status": dict(Counter(r["status"] for r in rows).most_common()),
            "position": "the position EXPECTED at application (LatitudeExpected/LongitudeExpected), not a surveyed well; county by that position; a 0,0 position is read as none and counted",
            "carries_no_volume": "no permitted-volume, pumped-volume or rate field on the layer; nothing is inferred",
            "data_last_edited": _edit(info), "dropped_fields": [n for n in names if n in spec["permits_drop"]],
            "fields_not_mapped": sorted(n for n in names if n not in spec["permits_drop"] and n not in ("Status", "Expiration", "ApplicationDate", "ApprovalDate", "LatitudeExpected", "LongitudeExpected")),
            "retrieved": _dt.date.today().isoformat()}
    return rows, meta


def rollup_units(rows: list[dict]) -> list[dict]:
    out = []
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        if r.get("county"):
            groups.setdefault((r["district"], r["county"]), []).append(r)
    for (d, c), us in sorted(groups.items()):
        out.append({"district": d, "scope": "county", "name": c, "units": len(us), "acres": round(sum(u["acres"] or 0 for u in us), 1),
                    "by_type": dict(Counter(u["type"] for u in us).most_common())})
    return out


def rollup_permits(rows: list[dict]) -> list[dict]:
    out = []
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        if r.get("county"):
            groups.setdefault((r["district"], r["county"]), []).append(r)
    for (d, c), ps in sorted(groups.items()):
        years = [p["application_year"] for p in ps if p.get("application_year")]
        out.append({"district": d, "scope": "county", "name": c, "permits": len(ps), "by_status": dict(Counter(p["status"] for p in ps).most_common()),
                    "by_decade": dict(sorted(Counter(f"{(y // 10) * 10}s" for y in years).items())), "first_year": min(years) if years else None,
                    "last_year": max(years) if years else None, "since_2020": sum(1 for y in years if y >= 2020)})
    return out


def _load(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh) or {}


def _write(doc: dict, out: str) -> None:
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, out)


def build(only: str | None = None) -> tuple[dict, dict]:
    keep = [k for k in SOURCES if only and k != only]
    prev_u, prev_p = (_load(OUT_UNITS), _load(OUT_PERMITS)) if keep else ({}, {})
    units = [r for r in prev_u.get("units") or [] if r["district"] in {SOURCES[k]["district"] for k in keep}]
    permits = [r for r in prev_p.get("permits") or [] if r["district"] in {SOURCES[k]["district"] for k in keep}]
    src_u = {k: v for k, v in (prev_u.get("meta") or {}).get("sources", {}).items() if k in keep}
    src_p = {k: v for k, v in (prev_p.get("meta") or {}).get("sources", {}).items() if k in keep}
    for key, spec in SOURCES.items():
        if only and key != only:
            continue
        u, mu = read_units(spec)
        p, mp = read_permits(spec)
        units.extend(u)
        permits.extend(p)
        src_u[key], src_p[key] = mu, mp
        print(f"{spec['district']}: {len(u):,} units of {mu['service_count']:,} served ({mu['acres_total']:,.0f} acres); "
              f"{len(p):,} permits of {mp['service_count']:,} served, {mp['application_years']}", flush=True)
    today = _dt.date.today().isoformat()
    ru, rp = rollup_units(units), rollup_permits(permits)
    doc_u = {"meta": {"version": "district-production-units-1", "built": today, "retrieved": today, "districts": sorted({r["district"] for r in units}),
                      "units": len(units), "acres_total": round(sum(r["acres"] or 0 for r in units), 1), "rollups": len(ru), "sources": src_u,
                      "is_not": "a unit's acreage times the rule's per-acre ceiling is the UNIT's allowable annual production under the rule as adopted, before any "
                                "management-zone reduction and before the District's own reading of the unit — not a permit, not a metered or reported volume, and "
                                "never water available to a new project on or near the unit",
                      "retention": "the unit's number, name and note are dropped at the row (the note carries a person's telephone and e-mail); the service Id is not carried",
                      "access": "public layers on the service the District's own public map page loads, read without login; rows checked against each layer's own count; a refresh of one district keeps the others"},
             "units": units, "rollups": ru}
    doc_p = {"meta": {"version": "district-drilling-permits-1", "built": today, "retrieved": today, "districts": sorted({r["district"] for r in permits}),
                      "permits": len(permits), "rollups": len(rp), "sources": src_p,
                      "is_not": "a drilling permit says a well was applied for at an expected position and what became of the application; it carries no volume, "
                                "and a count of permits is not a count of producing wells, a capacity or an allocation",
                      "retention": "permit number, applicant, driller and unit number are dropped at the row; the service Id is not carried",
                      "access": "public layers on the service the District's own public map page loads, read without login; rows checked against each layer's own count; a refresh of one district keeps the others"},
             "permits": permits, "rollups": rp}
    return doc_u, doc_p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=sorted(SOURCES))
    a = ap.parse_args(argv)
    doc_u, doc_p = build(a.only)
    _write(doc_u, OUT_UNITS)
    _write(doc_p, OUT_PERMITS)
    print(f"wrote {OUT_UNITS}: {doc_u['meta']['units']:,} units, {doc_u['meta']['acres_total']:,.0f} acres, {doc_u['meta']['rollups']} roll-ups")
    print(f"wrote {OUT_PERMITS}: {doc_p['meta']['permits']:,} permits, {doc_p['meta']['rollups']} roll-ups")
    return 0


if __name__ == "__main__":
    sys.exit(main())
