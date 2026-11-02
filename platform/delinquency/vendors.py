#!/usr/bin/env python3
"""
vendors — the scaling bet: 254 counties are probably 15 or 20 pieces of
software.

Cameron's value was never one county. Its file is "EZ-TAX 3.6", a vendor
product, and the twenty repeating taxing-unit blocks that forced a real
adapter change are a property of the PRODUCT, not of Cameron. If eight other
Texas collectors run the same software, eight counties come nearly free —
and the research cost per county falls instead of staying flat.

THE DISCIPLINE THAT MAKES THIS SAFE. A vendor family is a hypothesis about
where to look, never a licence to parse. Concretely:

  - `verified_on` lists counties whose ACTUAL BYTES were parsed and passed QA.
    Nothing else may appear there, ever.
  - `document_confirmed_for` lists counties whose OWN LAYOUT DOCUMENT was read
    and matches the family. Strong, and still not the same as having parsed
    the file — Tarrant, Collin and Denton ship byte-identical layouts and
    Collin is the only one whose bytes have been through the pipeline.
  - `assumed_for` lists counties where only the fingerprint matched and no
    file or document has been read. A county in `assumed_for` gets no
    ingestion config and no status promotion. It is a research lead with a
    head start.
  - `adapter_template` is a SKELETON — the options this family needs — and not
    a config. Offsets, record lengths and code maps still come from the
    county's own layout document, because two counties on one product can and
    do run different versions and different local fields.
  - `confidence` is about the FINGERPRINT, not about the data. A CONFIRMED
    vendor whose county publishes an unusable file is still an unusable file.

The failure this is written to prevent: pointing Cameron's offsets at another
EZ-TAX county, watching the parse "succeed", and publishing somebody's
neighbour's debt against their tract.
"""
from __future__ import annotations
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
REGISTRY = os.path.join(ROOT, "data", "tax_delinquency", "vendors.yaml")

CONFIDENCES = ("CONFIRMED", "PROBABLE", "SUSPECTED", "UNKNOWN")

# The fingerprints. Each is a regex tried against a page's HTML, a link, or a
# file name. A hit is a HINT — `discover.py` records it, a person confirms it.
# Keep these tight: 'tax' would match every county in Texas.
FINGERPRINTS = {
    "act":              r"acttax\.com|actweb|act_webdev",
    "ez_tax":           r"ez-?tax\b|txtrwt|wkldel",
    # NOT bare tylerapp.com: Tyler hosts jury management, court and permit
    # products on it too, and Parker County's JUROR portal fingerprinted as a
    # tax vendor until this was narrowed.
    "tyler":            r"tylertech\.com|tylerhost\.net|\bitax\b|tyler.{0,12}(tax|assessor|appraisal)",
    "harris_govern":    r"harrisgovern|truenorth|\bpacs\b",
    "true_automation":  r"trueautomation|propaccess|taxstatements?\.net",
    "truth_in_taxation": r"truthintaxes?\.com|truth-in-tax",
    "certified_payments": r"certifiedpayments\.net",
    "govtech":          r"govtechtaxpro|govos\.com",
    "southwest_data":   r"\bswdata\b|southwestdata",
    # NOT bisconsultants.com. BIS Consultants is a WEB DESIGN firm — "The Best
    # Technology Solutions for Government" — and every Texas appraisal district
    # it builds a site for carries a footer reading "© Copyright <X> CAD -
    # Official Site - Web Design By: BIS Consultants". That footer link made
    # BIS the most common vendor fingerprint in the entire sweep, on 106 of 222
    # counties, and it says nothing whatever about who runs the county's tax
    # system. Zero counties matched the bistax half. This was the same error as
    # Parker's jury portal reading as Tyler, one hundred and six counties wide.
    "bis":              r"bistax",
    "govease":          r"govease\.com",
    "propertytaxpayments": r"propertytaxpayments\.net|/truth-in-taxation-summary-en-us|/landing-page-en-us",
    "go2gov":           r"go2gov\.net",
    "custom_arcgis":    r"/(rest|arcgis)/services/|/FeatureServer\b|/MapServer\b",
}


def fingerprint(blob: str) -> list:
    """Vendor keys whose fingerprint appears in this text. Order is stable so
    two runs over the same page produce the same answer."""
    return [k for k in sorted(FINGERPRINTS) if re.search(FINGERPRINTS[k], blob or "", re.I)]


def load(path: str = REGISTRY) -> dict:
    import yaml
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return (yaml.safe_load(fh) or {}).get("vendors") or {}


def save(vendors: dict, path: str = REGISTRY, about: str | None = None) -> None:
    import yaml
    doc = {
        "_about": about or (
            "Texas property-tax collection software families. A vendor entry says WHERE TO LOOK "
            "and WHAT SHAPE TO EXPECT. It never authorises parsing another county's file with a "
            "sibling county's offsets: `verified_on` means real bytes were parsed and passed QA, "
            "`assumed_for` means only the fingerprint matched and no file has been read."),
        "_confidences": {
            "CONFIRMED": "a county's own document or file names the product",
            "PROBABLE": "the product's own URLs or file signatures appear, but it is not named",
            "SUSPECTED": "the page pattern matches and nothing more",
            "UNKNOWN": "not established",
        },
        "vendors": vendors,
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(doc, fh, sort_keys=False, width=100, allow_unicode=True)


def blank(key: str, name: str) -> dict:
    return {"key": key, "name": name, "product": None, "versions": [],
            "confidence": "UNKNOWN", "what_it_is": None, "is_a_delinquency_source": None,
            "verified_on": [], "document_confirmed_for": [], "assumed_for": [], "ruled_out_for": [],
            "url_patterns": [], "download_patterns": [], "file_signatures": [], "file_formats": [],
            "schema": {}, "adapter_template": {}, "bulk_route_known": None,
            "evidence": [], "notes": None}


def for_county(county: str, vendors: dict | None = None) -> dict | None:
    """The vendor a county is VERIFIED on — never the assumed one. A caller
    asking "what parses this county" must not be handed a guess."""
    for v in (vendors if vendors is not None else load()).values():
        if county in (v.get("verified_on") or []):
            return v
    return None


def suspected_for(county: str, vendors: dict | None = None) -> list:
    return [v["key"] for v in (vendors if vendors is not None else load()).values()
            if county in (v.get("assumed_for") or [])]


def validate(vendors: dict) -> list:
    """What the registry is not allowed to say."""
    problems = []
    for key, v in vendors.items():
        if v.get("key") != key:
            problems.append(f"{key}: key field disagrees with its own name")
        if v.get("confidence") not in CONFIDENCES:
            problems.append(f"{key}: confidence {v.get('confidence')!r} unknown")
        # A family has to be RECOGNISABLE by something, or it can never be
        # matched to a new county and is just a note. Three routes count: a
        # URL fingerprint, a URL pattern, or a file signature — the AM/AR
        # family is identified by its member names and record length, because
        # no county publishes a vendor name for it.
        if key not in FINGERPRINTS and not (v.get("url_patterns") or v.get("file_signatures")):
            problems.append(f"{key}: no fingerprint, no url_patterns and no file_signatures — "
                            f"nothing could ever match it to a new county")
        if v.get("confidence") == "CONFIRMED" and not v.get("evidence"):
            problems.append(f"{key}: CONFIRMED with no evidence — naming a product is a claim")
        tiers = {"verified_on": set(v.get("verified_on") or []),
                 "document_confirmed_for": set(v.get("document_confirmed_for") or []),
                 "assumed_for": set(v.get("assumed_for") or [])}
        names = sorted(tiers)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                dup = tiers[a] & tiers[b]
                if dup:
                    problems.append(f"{key}: {sorted(dup)} listed in both {a} and {b} — "
                                    f"a county sits at exactly one level of proof")
        # The rule the whole module exists for.
        if v.get("adapter_template") and not v.get("verified_on"):
            problems.append(f"{key}: carries an adapter_template but no county's bytes have been "
                            f"parsed with it — a template nothing has verified is a guess")
        for e in v.get("evidence") or []:
            if not (e.get("url") and e.get("checked") and e.get("saw")):
                problems.append(f"{key}: an evidence entry is missing url/checked/saw")
    return problems


def counts(vendors: dict) -> dict:
    return {"families": len(vendors),
            "verified_counties": len({c for v in vendors.values() for c in v.get("verified_on") or []}),
            "document_confirmed_counties": len({c for v in vendors.values()
                                                for c in v.get("document_confirmed_for") or []}),
            "assumed_counties": len({c for v in vendors.values() for c in v.get("assumed_for") or []}),
            "delinquency_sources": sum(1 for v in vendors.values() if v.get("is_a_delinquency_source")),
            "with_adapter": sum(1 for v in vendors.values() if v.get("adapter_template"))}


if __name__ == "__main__":
    vs = load()
    print(counts(vs))
    for p in validate(vs):
        print("  PROBLEM:", p)
    for k, v in sorted(vs.items()):
        print(f"\n{k:<18} {v['confidence']:<10} {v['name']}")
        print(f"  verified : {v.get('verified_on') or '—'}")
        print(f"  doc-conf : {v.get('document_confirmed_for') or '—'}")
        print(f"  assumed  : {v.get('assumed_for') or '—'}")
