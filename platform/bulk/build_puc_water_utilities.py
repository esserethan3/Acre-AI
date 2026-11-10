#!/usr/bin/env python3
"""The water and sewer utilities the PUC rate-regulates — who has a filed
tariff and who sets it → data/water/puc_water_utilities.json.

What. The Public Utility Commission of Texas publishes its register of water
and sewer INVESTOR-OWNED UTILITIES: 462 utilities on 2026-09-17, each under
the Certificate of Convenience and Necessity number it holds, with its legal
name, any DBA name, the responsible organization, its primary county and every
county it serves. PUC's own definition: "A water and sewer Investor-Owned
Utility (IOU) is a retail public utility owned by an individual, partnership,
corporation or homeowners association."

WHY IT MATTERS, AND WHAT IT IS NOT. An IOU's rates are set by the PUC, so an
IOU has a filed tariff and a regulator to ask. A city, district or water supply
corporation holding a CCN sets its own rates and has no PUC tariff. This store
answers WHICH OF THOSE A CCN HOLDER IS. It does NOT carry any rate, any tariff
sheet, any connection or impact fee, and no capacity figure of any kind. "There
is a tariff" is not "the tariff says X", and neither is a statement that the
utility will serve a project or has the capacity to.

THE CCN NUMBER IS THE JOIN, AND THE JOIN WAS MEASURED. Every record is keyed by
PUC's own CCN number, which is the same identifier the CCN service-area
overlays already held here carry: 437 of the 462 match a water or sewer CCN
polygon (324 water, 113 sewer), 25 do not. The 25 are reported, not dropped and
not matched by name — a CCN can be revoked, transferred or newly granted
between the register's vintage and the boundary layer's.

NO CONTACT DETAILS ARE CARRIED. PUC publishes a responsible individual's name,
an email address, a phone number and a street address for many of these
utilities. None of that is stored: it identifies people and answers nothing
about water. The utility's own legal name IS kept, including where that name is
a person's — a sole proprietor can hold a CCN, and dropping the name would
destroy the identifier's meaning.

The companion submetering register (12,787 registrations) is deliberately not
ingested: those are apartment and manufactured-home billing arrangements, not
water supply, and the file is mostly residential street addresses.

Sources (read 2026-09-17):
  https://data.texas.gov/resource/auk8-env9.json   (PUC water and sewer IOUs)
  not ingested: https://data.texas.gov/resource/iuez-sv34.json  (submetering/allocation)

Usage:
  python3 platform/bulk/build_puc_water_utilities.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import urllib.request

VERSION = "puc-water-utilities-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "puc_water_utilities.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "puc_water")
COUNTY_FILE = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
CCN_WATER = os.path.join(ROOT, "data", "overlays", "ccn_water.geojson")
CCN_SEWER = os.path.join(ROOT, "data", "overlays", "ccn_sewer.geojson")
SOURCE = "https://data.texas.gov/resource/auk8-env9.json"
NOT_INGESTED = "https://data.texas.gov/resource/iuez-sv34.json"
UA = "Mozilla/5.0 (ACRE AI; PUC water utility register)"

# Fields PUC publishes that identify a person rather than a utility. Named here
# so the exclusion is a stated rule rather than an accident of which keys were
# copied, and so a new field appearing in the feed is noticed.
CONTACT_FIELDS = ("rp_individual", "email", "business_phone", "offical_address_1", "official_address_1")
KEPT_FIELDS = ("ccn_no", "utility_name", "dba_name", "rp_organization", "city", "state", "zip_code",
               "primary_county", "all_counties")


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def fetch(raw_dir: str = RAW_DIR, do_download: bool = True) -> list:
    os.makedirs(raw_dir, exist_ok=True)
    path = os.path.join(raw_dir, "iou.json")
    if not (os.path.exists(path) and os.path.getsize(path) > 1000) and do_download:
        req = urllib.request.Request(SOURCE + "?$limit=50000", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = resp.read()
        rows = json.loads(body.decode("utf-8", "replace"))
        if not isinstance(rows, list) or not rows:
            raise RuntimeError(f"{SOURCE}: {len(body)} bytes did not parse as a non-empty list")
        with open(path + ".part", "wb") as fh:
            fh.write(body)
        os.replace(path + ".part", path)
    if not os.path.exists(path):
        raise RuntimeError("the register is not on disk and was not downloaded")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def canonical_counties(path: str = COUNTY_FILE) -> dict:
    with open(path, encoding="utf-8") as fh:
        fc = json.load(fh)
    return {" ".join(f["properties"]["name"].split()).lower(): f["properties"]["name"] for f in fc["features"]}


def ccn_sets() -> tuple[set, set]:
    """The CCN numbers the held service-area overlays carry, water and sewer."""
    out = []
    for p in (CCN_WATER, CCN_SEWER):
        s = set()
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                for f in json.load(fh)["features"]:
                    v = _s(f["properties"].get("CCN_NO"))
                    if v:
                        s.add(v)
        out.append(s)
    return out[0], out[1]


def _counties(raw: str, canon: dict, unmatched: dict) -> list:
    """PUC writes all_counties as a delimited list. Each name is resolved to the
    roster's spelling; anything the roster does not know is reported, never
    guessed at and never dropped silently."""
    got = []
    for part in str(raw or "").replace(";", ",").replace("|", ",").split(","):
        t = " ".join(part.split())
        if not t:
            continue
        c = canon.get(t.lower())
        if c is None:
            unmatched[t] = unmatched.get(t, 0) + 1
            continue
        if c not in got:
            got.append(c)
    return got


def collect(rows: list) -> tuple[dict, dict]:
    canon = canonical_counties()
    water, sewer = ccn_sets()
    utilities: dict = {}
    unmatched: dict = {}
    multi, extra_fields = [], set()
    for r in rows:
        extra_fields |= set(r) - set(KEPT_FIELDS) - set(CONTACT_FIELDS)
        ccn = _s(r.get("ccn_no"))
        if not ccn:
            continue
        rec = {
            "ccn_no": ccn,
            "utility_name": _s(r.get("utility_name")) or None,
            "dba_names": [_s(r.get("dba_name"))] if _s(r.get("dba_name")) else [],
            "responsible_organization": _s(r.get("rp_organization")) or None,
            "city": _s(r.get("city")) or None,
            "zip_code": _s(r.get("zip_code")) or None,
            "primary_county": canon.get(_s(r.get("primary_county")).lower()),
            "primary_county_as_published": _s(r.get("primary_county")) or None,
            "counties": _counties(r.get("all_counties"), canon, unmatched),
            "rate_regulated_by": "the Public Utility Commission of Texas",
            "what_this_means": ("an investor-owned utility's rates are set by the PUC, so a tariff is on file with the "
                                "commission. No rate, tariff sheet, connection fee or capacity figure is carried here, "
                                "and a filed tariff is not a commitment to serve"),
            "ccn_in_water_service_area_layer": ccn in water,
            "ccn_in_sewer_service_area_layer": ccn in sewer,
        }
        if _s(r.get("primary_county")) and rec["primary_county"] is None:
            unmatched[_s(r.get("primary_county"))] = unmatched.get(_s(r.get("primary_county")), 0) + 1
        if ccn in utilities:
            # The register carries ONE ROW PER DBA NAME, so a second row under
            # the same CCN is usually the same utility trading under another
            # name. Keeping the first row and discarding the second would throw
            # away a real trading name, so the names are merged and anything
            # else that disagrees is reported instead of being chosen between.
            held = utilities[ccn]
            extra = [n for n in rec["dba_names"] if n not in held["dba_names"]]
            held["dba_names"].extend(extra)
            differs = sorted(k for k in rec
                             if k != "dba_names" and rec[k] != held[k])
            multi.append({"ccn_no": ccn, "utility": held["utility_name"],
                          "dba_names_merged": list(held["dba_names"]),
                          "other_fields_that_disagree": differs or None})
            if differs:
                held.setdefault("rows_disagree_on", []).extend(differs)
            continue
        utilities[ccn] = rec
    return utilities, {"county_unmatched": unmatched, "ccns_with_more_than_one_row": multi,
                       "fields_in_the_feed_that_are_neither_kept_nor_a_known_contact_field": sorted(extra_fields)}


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    rows = fetch(raw_dir, do_download)
    utilities, notes = collect(rows)
    today = _dt.date.today().isoformat()
    joins_w = sum(1 for u in utilities.values() if u["ccn_in_water_service_area_layer"])
    joins_s = sum(1 for u in utilities.values() if u["ccn_in_sewer_service_area_layer"])
    joins_any = sum(1 for u in utilities.values()
                    if u["ccn_in_water_service_area_layer"] or u["ccn_in_sewer_service_area_layer"])
    covered = sorted({c for u in utilities.values() for c in u["counties"]}
                     | {u["primary_county"] for u in utilities.values() if u["primary_county"]})
    meta = {
        "version": VERSION, "retrieved": today, "source_url": SOURCE,
        "source": "Public Utility Commission of Texas — Water and Sewer Investor-Owned Utilities (IOUs), via the Texas open data portal",
        "puc_definition": ("A water and sewer Investor-Owned Utility (IOU) is a retail public utility owned by an "
                           "individual, partnership, corporation or homeowners association."),
        "rows_in_feed": len(rows), "utilities": len(utilities),
        "counties_named": len(covered), "counties_total": 254,
        "ccn_join": {
            "method": ("PUC's own CCN number against the CCN_NO the held service-area overlays carry — an identifier "
                       "match, never a name match"),
            "water_service_area_layer": joins_w, "sewer_service_area_layer": joins_s,
            "either_layer": joins_any, "neither_layer": len(utilities) - joins_any,
            "what_a_miss_means": ("a CCN in the register with no polygon in the held layers. It is reported rather than "
                                  "resolved: a certificate can be revoked, transferred, amended or newly granted "
                                  "between the register's vintage and the boundary layer's, and nothing here matches "
                                  "such a utility to a polygon by name to close the gap"),
            "unjoined_ccns": sorted(u["ccn_no"] for u in utilities.values()
                                    if not (u["ccn_in_water_service_area_layer"] or u["ccn_in_sewer_service_area_layer"])),
        },
        "contact_fields_excluded": list(CONTACT_FIELDS),
        "not_ingested": {
            "dataset": NOT_INGESTED,
            "what": "PUC's water and sewer submetering or allocation register, 12,787 registrations",
            "why_not": ("submetering and allocation are apartment and manufactured-home billing arrangements, not "
                        "water supply, and the register is largely residential street addresses. Its key field is "
                        "named ccn_no but PUC labels it a Registration Number, so it is not the same identifier as a "
                        "certificate either"),
        },
        "limitations": [
            "This store says WHO the PUC rate-regulates. It carries no rate, no tariff sheet, no connection or impact "
            "fee and no capacity figure of any kind. That a tariff is on file is not what the tariff says.",
            "Being an investor-owned utility with a certificate is not a commitment to serve any project, and it is "
            "not a statement that the utility has capacity.",
            "A CCN held by a city, district or water supply corporation is NOT in this register — those set their own "
            "rates and have no PUC tariff. Absence from this file is therefore an answer about the kind of holder, not "
            "missing data.",
            "PUC publishes a responsible individual's name, email, phone and street address for many of these "
            "utilities. None of it is carried: it identifies people and answers nothing about water.",
            "Some utility legal names ARE personal names, because a sole proprietor can hold a certificate. The legal "
            "name is kept because it is the identity of the regulated entity; no contact details accompany it.",
            "The register carries one row per trading name, so a CCN can appear more than once. Those rows are merged "
            "and every DBA name is kept in dba_names — discarding the later row would throw away a real trading name. "
            "Where two rows disagree on anything other than the DBA, the fields are named in the record and in "
            "ccns_with_more_than_one_row rather than one row being chosen over the other.",
            "Counties are PUC's own primary-county and all-counties fields resolved to the roster's spelling. A county "
            "in the register is where PUC records the utility, not a measured service-area boundary — the overlays "
            "hold the boundaries.",
        ],
        **notes,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "utilities": utilities}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    j = m["ccn_join"]
    print(f"{m['utilities']} PUC-rate-regulated water and sewer utilities from {m['rows_in_feed']} rows, "
          f"{m['counties_named']} of {m['counties_total']} counties; {j['either_layer']} of {m['utilities']} join a "
          f"held CCN service-area layer by number ({j['water_service_area_layer']} water, "
          f"{j['sewer_service_area_layer']} sewer), {j['neither_layer']} do not → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
