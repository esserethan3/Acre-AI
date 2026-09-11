#!/usr/bin/env python3
"""
registry — which office collects each Texas county's taxes, where its
delinquency data lives, and how far the research on it has actually got.

THE REGISTRY IS THE SOURCE OF TRUTH AND THE CHECKPOINT. Research across 254
counties is not one sitting; a run picks up at whatever is still
NOT_RESEARCHED and never restarts at Anderson. Nothing else in this package
decides what to work on next.

The 254 counties and their FIPS are not typed in here. They are read from
county_rules.yaml, which the engine already keeps for every county in the
state — a second hand-maintained list of Texas counties would drift from the
first, and the drift would be silent.

A STATUS IS A CLAIM ABOUT EVIDENCE, NOT ABOUT EFFORT. Finding a county tax
office's website is not CONFIRMED anything: the question is whether a source
exposes DELINQUENT tax information at useful scale, and a county moves past
NOT_RESEARCHED only with a URL that was actually fetched and a note saying
what was seen in it. `evidence` is required for every status except
NOT_RESEARCHED, and validate() fails the registry without it.
"""
from __future__ import annotations
import json, os, re
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RULES = os.path.join(ROOT, "county_rules.yaml")
REGISTRY = os.path.join(ROOT, "data", "tax_delinquency", "sources.yaml")
INDEX_DIR = os.path.join(ROOT, "cad_local", "index")

# Every status a county can hold, and what each one CLAIMS.
STATUSES = {
    "CONFIRMED_AUTOMATED": "a verified delinquency source AND ingestion running against it here",
    "CONFIRMED_DOWNLOAD":  "a verified bulk file of delinquent accounts; ingestion not yet built",
    "CONFIRMED_API":       "a verified API that returns delinquent tax information",
    "CONFIRMED_PORTAL":    "the official portal shows delinquency per account; no bulk route confirmed",
    "PARTIAL":             "some delinquency information exists; countywide completeness unverified",
    "RECORDS_REQUEST_REQUIRED": "no usable public electronic bulk source found; PIA request prepared",
    "BLOCKED":             "a technical or access barrier prevents responsible collection",
    "NOT_RESEARCHED":      "not yet examined",
}
# Statuses that assert something was actually seen. Each needs evidence.
NEEDS_EVIDENCE = set(STATUSES) - {"NOT_RESEARCHED"}
CONFIRMED = {"CONFIRMED_AUTOMATED", "CONFIRMED_DOWNLOAD", "CONFIRMED_API", "CONFIRMED_PORTAL"}
CONFIDENCES = {"HIGH", "MEDIUM", "LOW", "UNKNOWN"}
FEASIBILITY = {"EASY", "MODERATE", "DIFFICULT", "MANUAL", "RECORDS_REQUEST", "UNKNOWN"}
FREQUENCIES = {"DAILY", "WEEKLY", "MONTHLY", "QUARTERLY", "ANNUALLY", "UNKNOWN"}

# AVAILABILITY IS NOT USEFULNESS, AND ONE WORD CANNOT CARRY BOTH.
#
# `research_status` answers "can we get at this county's data". It says nothing
# about whether the data, once got, means what a reader will assume. Cameron and
# Dallas are both CONFIRMED_AUTOMATED and they are not equally certain: Cameron's
# totals reconcile to the county's own published figure on 99.0% of accounts and
# match 99.4% of ACRE's parcels, while Dallas has no published aggregate to
# reconcile against and matches 71.53%. Collapsing that into one word is how a
# "confirmed" county comes to imply that every field inside it is equally sound.
#
# So each county carries a second block, and every dimension in it is allowed to
# be UNKNOWN independently of the others.
ACCESS_STATUS = {"BULK_DOWNLOAD", "API", "PORTAL", "RECORDS_REQUEST", "BLOCKED",
                 "NONE_FOUND", "UNKNOWN"}
AUTOMATION_STATUS = {"AUTOMATED",        # ingesting here, on a schedule a person can re-run
                     "BUILDABLE",        # a usable file exists; the config is not written
                     "NOT_BUILT",        # nothing to build against yet
                     "NOT_POSSIBLE",     # no route that does not involve walking a portal
                     "UNKNOWN"}
SEMANTIC_CONFIDENCE = {"HIGH", "MEDIUM", "LOW", "UNKNOWN"}
RECONCILIATION = {"PASSED",              # our total matches an aggregate the county itself publishes
                  "PARTIAL",             # matches most of it, with the residual explained
                  "FAILED",
                  "NO_AGGREGATE_PUBLISHED",   # nothing to check against — NOT the same as passing
                  "NOT_ATTEMPTED"}
CURRENT_YEAR_POLICY = {"SOURCE_IS_DELINQUENT_ONLY",   # the file contains nothing but delinquency
                       "SOURCE_IS_LEVY_ONLY",        # the file is the roll AS BILLED and carries no
                                                     # collections position at all: Callahan's and
                                                     # Montague's printed rolls show PAID 0.00 and
                                                     # BALANCE = TAX, and Morris' CSV has 96% of the
                                                     # levy outstanding with the delinquency date
                                                     # unset on every row. Nothing in such a file may
                                                     # be read as delinquency, and saying so is not
                                                     # the same as saying we do not know.
                       "INCLUDED_COUNTY_ASSERTS",     # current year counted, because the county says so
                       "EXCLUDED_NOT_ASSERTED",       # current year present and held out (Cameron)
                       "UNKNOWN"}
TAX_SUIT_CONFIDENCE = {"CONFIRMED",      # the source states litigation
                       "POSSIBLE",       # a cause number and nothing else
                       "NONE_IN_SOURCE", # the source carries no litigation signal at all
                       "UNKNOWN"}


def blank_quality() -> dict:
    return {"access_status": "UNKNOWN", "automation_status": "UNKNOWN",
            "semantic_confidence": "UNKNOWN", "parcel_match_rate": None,
            "financial_reconciliation": "NOT_ATTEMPTED",
            "current_year_policy": "UNKNOWN", "tax_suit_confidence": "UNKNOWN"}

# The order counties are worked in. ACRE's own coverage first — a delinquency
# layer is worth nothing on a county holding no parcels — then the rest.
PRIORITY_RESEARCH_ORDER = ("NOT_RESEARCHED", "PARTIAL", "RECORDS_REQUEST_REQUIRED", "BLOCKED")


def _counties_from_rules() -> list:
    """(name, 5-digit FIPS) for all 254, from the engine's own county file."""
    import yaml
    with open(RULES, encoding="utf-8") as fh:
        rules = yaml.safe_load(fh)
    rows = rules if isinstance(rules, list) else rules.get("counties", [])
    out = []
    for r in rows:
        name, fips = r.get("name"), str(r.get("fips") or "").strip()
        if name and re.fullmatch(r"48\d{3}", fips):
            out.append((name, fips))
    return sorted(set(out))


def acre_counties() -> set:
    """The counties ACRE actually holds parcels for, read off the statewide
    index. Research is prioritised by this — a source for a county with no
    parcels in the product cannot be shown to anyone."""
    if not os.path.isdir(INDEX_DIR):
        return set()
    return {f[:-8] for f in os.listdir(INDEX_DIR) if f.endswith(".parquet")}


_PARCELS: dict | None = None


def parcel_counts() -> dict:
    """How many parcels ACRE holds per county, from the index's parquet footers.

    253 of the 254 counties hold parcels, so "does ACRE cover it" cannot order
    the queue on its own — it ties almost everything. The count does order it:
    a delinquency source is worth most where the product has most to attach it
    to. Read from the footer, so 253 counties cost about two seconds and no
    memory."""
    global _PARCELS
    if _PARCELS is not None:
        return _PARCELS
    out = {}
    try:
        import duckdb
        con = duckdb.connect()
        for f in os.listdir(INDEX_DIR) if os.path.isdir(INDEX_DIR) else []:
            if not f.endswith(".parquet"):
                continue
            try:
                out[f[:-8]] = con.execute(
                    "select num_rows from parquet_file_metadata(?)", [os.path.join(INDEX_DIR, f)]).fetchone()[0]
            except Exception:                       # noqa: BLE001 — an unreadable index file is not a reason to fail the queue
                out[f[:-8]] = 0
    except ImportError:
        pass
    _PARCELS = out
    return out


def blank(name: str, fips: str) -> dict:
    """A county's row before anyone has looked at it. Every field the schema
    knows is present and empty, so a half-filled row is visibly half-filled
    rather than missing keys."""
    return {
        "county_name": name,
        "county_fips": fips,
        "research_status": "NOT_RESEARCHED",
        "primary_collector": {"name": None, "type": None, "official_url": None},
        "appraisal_district": {"name": None, "official_url": None},
        "taxing_units_collected": [],
        "delinquency_source": {
            "source_type": None, "official": None, "source_url": None, "landing_page_url": None,
            "file_format": None, "requires_login": None, "requires_captcha": None,
            "bulk_download_available": None, "account_lookup_available": None,
        },
        "data_fields_available": {},
        "account_identifier": None,
        "automation_feasibility": "UNKNOWN",
        "update_frequency": "UNKNOWN",
        "confidence": "UNKNOWN",
        "public_access": None,
        "usage_terms_url": None,
        "redistribution_notes": None,
        "automation_notes": None,
        "records_request_required": False,
        "quality": blank_quality(),
        # What software is behind this county, if known. `key` points into
        # data/tax_delinquency/vendors.yaml; `proof` says how well we know it.
        "vendor": {"key": None, "name": None, "version": None, "proof": "UNKNOWN"},
        # What the discovery probe last saw, so a person starts from a lead
        # rather than from a blank browser.
        "discovery": {"classification": None, "checked": None, "note": None},
        "evidence": [],
        "last_verified": None,
        "notes": None,
    }


def seed() -> dict:
    """A registry with all 254 counties at NOT_RESEARCHED."""
    return {name: blank(name, fips) for name, fips in _counties_from_rules()}


def load(path: str = REGISTRY) -> dict:
    import yaml
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        doc = yaml.safe_load(fh) or {}
    return doc.get("counties", {})


def save(counties: dict, path: str = REGISTRY, about: str | None = None) -> None:
    """Write the registry, merging in any county missing from it. A county
    that county_rules.yaml knows and the registry does not is added at
    NOT_RESEARCHED rather than silently omitted — the coverage count must
    always be out of 254."""
    import yaml
    merged = dict(seed())
    merged.update(counties)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    doc = {"_about": about or (
        "Where each Texas county's DELINQUENT property-tax information lives, and how far the research "
        "on it has got. Seeded from county_rules.yaml so the county list and FIPS cannot drift. A status "
        "above NOT_RESEARCHED requires evidence: a URL actually fetched and what was seen in it. "
        "See platform/docs/TAX_DELINQUENCY_ARCHITECTURE.md."),
        "_statuses": STATUSES,
        "counties": {k: merged[k] for k in sorted(merged)}}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        yaml.safe_dump(doc, fh, sort_keys=False, width=100, allow_unicode=True)
    os.replace(tmp, path)


def validate(counties: dict) -> list:
    """Every way a registry row can be wrong. Returns problems, [] when clean."""
    problems = []
    expected = dict(_counties_from_rules())
    missing = set(expected) - set(counties)
    if missing:
        problems.append(f"{len(missing)} counties absent from the registry: {', '.join(sorted(missing)[:6])}"
                        + ("..." if len(missing) > 6 else ""))
    for name, c in sorted(counties.items()):
        st = c.get("research_status")
        if st not in STATUSES:
            problems.append(f"{name}: research_status {st!r} is not one of the eight")
        if name in expected and str(c.get("county_fips")) != expected[name]:
            problems.append(f"{name}: county_fips {c.get('county_fips')!r} disagrees with county_rules.yaml ({expected[name]})")
        if c.get("confidence") not in CONFIDENCES:
            problems.append(f"{name}: confidence {c.get('confidence')!r} is not one of {sorted(CONFIDENCES)}")
        if c.get("automation_feasibility") not in FEASIBILITY:
            problems.append(f"{name}: automation_feasibility {c.get('automation_feasibility')!r} unknown")
        if c.get("update_frequency") not in FREQUENCIES:
            problems.append(f"{name}: update_frequency {c.get('update_frequency')!r} unknown — use UNKNOWN, do not invent a cadence")
        # THE RULE THAT KEEPS A STATUS HONEST.
        if st in NEEDS_EVIDENCE and not c.get("evidence"):
            problems.append(f"{name}: status {st} claims something was seen but carries no evidence")
        if st in NEEDS_EVIDENCE and not c.get("last_verified"):
            problems.append(f"{name}: status {st} carries no last_verified date")
        # A CONFIRMED_* status is a claim that DELINQUENCY is exposed, not that
        # a tax website exists. The evidence has to say which.
        if st in CONFIRMED:
            ev = " ".join(str(e.get("saw") or "") for e in c.get("evidence") or [])
            if not ev.strip():
                problems.append(f"{name}: {st} needs evidence recording what was seen in the source")
            if not (c.get("delinquency_source") or {}).get("source_url") and not (c.get("delinquency_source") or {}).get("landing_page_url"):
                problems.append(f"{name}: {st} carries no source_url or landing_page_url")
        # A records request is redundant only where a BULK route already exists.
        # CONFIRMED_PORTAL means delinquency is visible per account and bulk is
        # NOT available — which is precisely when a request is the way to bulk,
        # so the two belong together rather than conflicting.
        HAS_BULK = ("CONFIRMED_AUTOMATED", "CONFIRMED_DOWNLOAD", "CONFIRMED_API")
        if c.get("records_request_required") and st in HAS_BULK:
            problems.append(f"{name}: records_request_required but {st} already has a bulk route")
        if st == "RECORDS_REQUEST_REQUIRED" and not c.get("records_request_required"):
            problems.append(f"{name}: status RECORDS_REQUEST_REQUIRED but records_request_required is not set")

        # ---- the quality block: availability separated from usefulness ----
        q = c.get("quality") or {}
        for field, allowed in (("access_status", ACCESS_STATUS),
                               ("automation_status", AUTOMATION_STATUS),
                               ("semantic_confidence", SEMANTIC_CONFIDENCE),
                               ("financial_reconciliation", RECONCILIATION),
                               ("current_year_policy", CURRENT_YEAR_POLICY),
                               ("tax_suit_confidence", TAX_SUIT_CONFIDENCE)):
            if q.get(field) is not None and q[field] not in allowed:
                problems.append(f"{name}: quality.{field} {q[field]!r} is not one of {sorted(allowed)}")
        rate = q.get("parcel_match_rate")
        if rate is not None and not (0.0 <= float(rate) <= 1.0):
            problems.append(f"{name}: quality.parcel_match_rate {rate!r} is not a fraction")
        # A match rate is a MEASUREMENT. It exists only where a run produced it.
        if rate is not None and q.get("automation_status") != "AUTOMATED":
            problems.append(f"{name}: carries a parcel_match_rate without an AUTOMATED pipeline — "
                            f"a match rate is measured by a run, not estimated")
        if q.get("automation_status") == "AUTOMATED":
            if st != "CONFIRMED_AUTOMATED":
                problems.append(f"{name}: quality says AUTOMATED but research_status is {st}")
            if rate is None:
                problems.append(f"{name}: AUTOMATED with no parcel_match_rate — the run measured one")
        # THE CAMERON RULE. Not knowing how a source treats the current tax
        # year is a semantic hole big enough to swallow a whole year of debt in
        # either direction, so it caps confidence no matter how clean the parse.
        if q.get("semantic_confidence") == "HIGH" and q.get("current_year_policy") == "UNKNOWN":
            problems.append(f"{name}: semantic_confidence HIGH while current_year_policy is UNKNOWN — "
                            f"how the source treats the current year is part of what the data means")

        # ---- vendor ----
        v = c.get("vendor") or {}
        if v.get("proof") not in (None, "UNKNOWN", "CONFIRMED", "PROBABLE", "SUSPECTED"):
            problems.append(f"{name}: vendor.proof {v.get('proof')!r} unknown")
        if v.get("key") and not v.get("proof"):
            problems.append(f"{name}: names a vendor with no proof level")
    return problems


# THE MILESTONE. Two numbers, and they are not the same number.
#
#   RESEARCH COMPLETENESS   254/254 counties in a defensible state, zero
#                           NOT_RESEARCHED. Harris being portal-only does not
#                           stop Texas from being fully researched; it means
#                           Harris still needs a better acquisition path.
#   MACHINE-READABLE        automated + downloadable + API, as a share of
#                           counties AND of ACRE's parcels. This is what the
#                           product can actually screen on.
#
# Reporting one as the other is the failure this split exists to prevent.
MACHINE_READABLE = ("CONFIRMED_AUTOMATED", "CONFIRMED_DOWNLOAD", "CONFIRMED_API")
INGESTING = ("CONFIRMED_AUTOMATED",)


def milestone(counties: dict) -> dict:
    """Research completeness and machine-readable coverage, county-weighted
    and parcel-weighted. Parcel weighting is the one that matters
    commercially: a county with 700,000 parcels is not one county's worth."""
    c = counts(counties)
    total = len(counties)
    researched = total - c.get("NOT_RESEARCHED", 0)
    parcels = parcel_counts()
    # The `or 1` keeps the ratios from dividing by zero, and it also hides the
    # difference between "ACRE holds no parcels" and "the parquet index is not
    # here". The index is licensed parcel data and is deliberately absent from
    # the repository, so in CI and in any fresh clone every parcel figure is
    # zero — and a test asserting on those figures FAILED there while passing
    # locally. Say plainly whether anything was measured.
    measured = sum(parcels.values())
    all_parcels = measured or 1

    def _parcels(statuses):
        return sum(parcels.get(n, 0) for n, v in counties.items()
                   if v.get("research_status") in statuses)

    mr = sum(c.get(k, 0) for k in MACHINE_READABLE)
    return {
        "counties": total,
        "researched": researched,
        "not_researched": c.get("NOT_RESEARCHED", 0),
        "research_complete_pct": researched / total,
        "machine_readable_counties": mr,
        "machine_readable_pct": mr / total,
        "ingesting_counties": sum(c.get(k, 0) for k in INGESTING),
        "acre_parcels": all_parcels,
        "parcels_measured": bool(measured),
        "parcels_researched": _parcels(set(STATUSES) - {"NOT_RESEARCHED"}),
        "parcels_researched_pct": _parcels(set(STATUSES) - {"NOT_RESEARCHED"}) / all_parcels,
        "parcels_machine_readable": _parcels(MACHINE_READABLE),
        "parcels_machine_readable_pct": _parcels(MACHINE_READABLE) / all_parcels,
        "parcels_ingesting": _parcels(INGESTING),
        "parcels_ingesting_pct": _parcels(INGESTING) / all_parcels,
        "status_counts": c,
    }


def counts(counties: dict) -> dict:
    out = {s: 0 for s in STATUSES}
    for c in counties.values():
        out[c.get("research_status", "NOT_RESEARCHED")] = out.get(c.get("research_status", "NOT_RESEARCHED"), 0) + 1
    return out


def next_counties(counties: dict, n: int = 10, acre_first: bool = True) -> list:
    """What to research next. ACRE's own counties before the rest, then by the
    priority order, then alphabetically so a run is reproducible."""
    counts = parcel_counts() if acre_first else {}
    def key(item):
        name, c = item
        st = c.get("research_status", "NOT_RESEARCHED")
        try:
            rank = PRIORITY_RESEARCH_ORDER.index(st)
        except ValueError:
            return (9, 9, 0, name)
        # status first, then the most parcels, then alphabetically so a run is
        # reproducible when two counties are the same size.
        return (0 if name in counts else 1, rank, -counts.get(name, 0), name)
    todo = [(n_, c) for n_, c in counties.items() if c.get("research_status") in PRIORITY_RESEARCH_ORDER]
    return [n_ for n_, _ in sorted(todo, key=key)[:n]]


def as_json(counties: dict) -> str:
    """The registry as JSON, for anything that wants it in the shape the
    brief named. YAML is the source of truth because that is what the rest of
    this repository's per-county registries use."""
    return json.dumps({"counties": [counties[k] for k in sorted(counties)]}, indent=2)
