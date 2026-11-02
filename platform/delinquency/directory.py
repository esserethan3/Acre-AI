#!/usr/bin/env python3
"""
directory — the statewide seed, from the one authority that publishes it.

Researching 254 counties one browser tab at a time is the expensive way to do
this, and most of that cost is spent finding out WHO COLLECTS and WHERE THEY
LIVE. The Texas Comptroller already publishes that for every county, in one
stable shape:

    https://comptroller.texas.gov/taxes/property-tax/county-directory/<slug>.php

Each page carries the tax assessor-collector's name, phone, email and website,
the appraisal district's name and website, and — the part nothing else gives
cheaply — the COLLECTING UNIT and the full list of CONSOLIDATED TAXING UNITS
SERVED. That last list is the honest answer to "which units does this office
collect for", which otherwise has to be inferred from whatever a county
happens to publish.

What this module is NOT: a source of delinquency. It is a directory. It tells
the discovery probe where to knock, and it fills the registry's
`primary_collector`, `appraisal_district` and `taxing_units_collected` from an
official statewide source instead of from a search result.

ON THE NAMES IN collectors.csv. This file carries the tax assessor-collector's
name and official office email, and those are committed. That is a deliberate
line and not an oversight: ACRE's identity rule protects PROPERTY OWNERS —
owner names, mailing addresses, situs and legal descriptions, which never leave
cad_local. A county tax assessor-collector is an elected officer whose name,
office phone and office email the State of Texas publishes in this very
directory, and whose office is the addressee of every records request this
project prepares. No private individual's details are collected here.
"""
from __future__ import annotations
import csv, html, json, os, re, ssl, sys, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "data", "tax_delinquency", "collectors.csv")
BASE = "https://comptroller.texas.gov/taxes/property-tax/county-directory/{slug}.php"
CA = "/root/.ccr/ca-bundle.crt"
UA = "acre-ai-tax-delinquency/1.0 (Texas parcel research; contact via repository)"
MIN_INTERVAL_S = 1.5           # one state server, 254 pages: polite, not fast
_last = [0.0]


# The Comptroller's own spelling where it differs from the county's.
SLUG_OVERRIDES = {"Dimmit": "dimmitt"}          # the state's page doubles the T


def slug(county: str) -> str:
    """The Comptroller's own URL form: lowercase with EVERY separator removed.
    Two-word counties are run together — "elpaso", "fortbend", "deafsmith" —
    and the hyphenated guess 404s on all eighteen of them."""
    if county in SLUG_OVERRIDES:
        return SLUG_OVERRIDES[county]
    return re.sub(r"[^a-z0-9]+", "", county.lower())


def _text(blob: str) -> str:
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", blob)
    return re.sub(r"[ \t\xa0]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))


def fetch(county: str, timeout: int = 60) -> str | None:
    wait = MIN_INTERVAL_S - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    ctx = ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)
    req = urllib.request.Request(BASE.format(slug=slug(county)), headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:                                        # noqa: BLE001
        return None


# The page is one flat run of labelled values, so each field is read as
# "label up to the next label" rather than by position — the Comptroller
# reorders and omits fields (no Taxpayer Liaison in a small county, no Toll
# Free anywhere) and a positional parse silently shifts when they do.
_LABELS = ("Chief Appraiser", "Taxpayer Liaison", "Phone", "Toll Free", "Fax", "Email",
           "Website", "Mailing Address", "Street Address", "Active Taxing Units",
           "Tax Assessor-Collector", "Collecting Unit", "Consolidated Taxing Units Served",
           "Last Updated")
# Longest first, so "Consolidated Taxing Units Served" is not eaten by a
# shorter alternative, and the COLON IS OPTIONAL — the Comptroller writes
# "Email:" with one and "Mailing Address" without, and a pattern that insists
# on the colon runs every field to the end of the page.
_STOP = "|".join(re.escape(x) for x in sorted(_LABELS, key=len, reverse=True))


def _field(seg: str, label: str) -> str:
    m = re.search(rf"(?<![\w-]){re.escape(label)}\s*:?\s*(.*?)(?=\s(?:{_STOP})\b|\Z)", seg, re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip().strip(":").strip() if m else ""


def _units(seg: str) -> list:
    """Unit codes look like 178-901-02; the name runs to the next code."""
    parts = re.split(r"(\d{3}-\d{3}-\d{2})", seg)
    out = []
    for i in range(1, len(parts) - 1, 2):
        name = re.sub(r"\s+", " ", parts[i + 1]).strip()
        name = re.split(r"\s(?:Tax Assessor-Collector|Collecting Unit|Last Updated|Required Applications)\b",
                        name)[0].strip()
        if name:
            out.append({"code": parts[i], "name": name})
    return out


def parse(blob: str) -> dict:
    t = _text(blob)
    cad_seg, _, rest = t.partition("Tax Assessor/Collector")
    cad_seg = cad_seg.split("Appraisal District", 1)[-1]
    served = rest.split("Consolidated Taxing Units Served", 1)
    return {
        "cad_chief": _field(cad_seg, "Chief Appraiser"),
        "cad_website": _field(cad_seg, "Website"),
        "cad_email": _field(cad_seg, "Email"),
        "collector_name": _field(rest, "Tax Assessor-Collector"),
        "collector_phone": _field(rest, "Phone"),
        "collector_email": _field(rest, "Email"),
        "collector_website": _field(rest, "Website"),
        "collecting_unit": _field(rest, "Collecting Unit"),
        "units_served": _units(served[1]) if len(served) > 1 else [],
    }


def url(site: str) -> str:
    """The Comptroller writes bare hosts ('www.nuecesco.com'). A bare host is
    not a URL and a probe handed one will fetch nothing."""
    s = (site or "").strip().strip(".")
    if not s or "." not in s:
        return ""
    return s if s.startswith(("http://", "https://")) else "https://" + s


FIELDS = ("county", "collector_name", "collector_website", "collector_phone", "collector_email",
          "collecting_unit", "cad_chief", "cad_website", "cad_email", "units_served_count",
          "units_served_json", "fetched")


def harvest(counties, out: str = OUT, resume: bool = True) -> dict:
    have = {}
    if resume and os.path.exists(out):
        with open(out, encoding="utf-8", newline="") as fh:
            have = {r["county"]: r for r in csv.DictReader(fh)}
    from datetime import date
    for i, c in enumerate(counties, 1):
        if c in have and have[c].get("collector_name"):
            continue
        blob = fetch(c)
        row = {"county": c, "fetched": date.today().isoformat()}
        if blob:
            d = parse(blob)
            row.update({k: v for k, v in d.items() if k != "units_served"})
            row["collector_website"] = url(d["collector_website"])
            row["cad_website"] = url(d["cad_website"])
            row["units_served_count"] = len(d["units_served"])
            row["units_served_json"] = json.dumps(d["units_served"], separators=(",", ":"))
        have[c] = row
        print(f"  [{i}/{len(counties)}] {c}: {row.get('collector_name') or 'NOT FOUND'} "
              f"{row.get('collector_website') or ''}", flush=True)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for c in sorted(have):
            w.writerow(have[c])
    return have


def load(path: str = OUT) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8", newline="") as fh:
        return {r["county"]: r for r in csv.DictReader(fh)}


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    import registry as R
    names = sys.argv[1:] or sorted(R.load())
    got = harvest(names)
    ok = sum(1 for c in names if got.get(c, {}).get("collector_name"))
    print(f"{ok}/{len(names)} counties have a collector on file -> {os.path.relpath(OUT, ROOT)}")
