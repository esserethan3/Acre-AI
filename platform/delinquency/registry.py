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


# ---------------------------------------------------------------------------
# THE SEVEN COUNTS, KEPT APART.
#
# "254 researched" was quoted as if it meant 254 ingested; a green test suite
# was quoted as if it meant statewide data. Each stage below is measured from
# a DIFFERENT artifact — the registry, the retained bytes, the QA report, the
# reconciler, the match gate, the index a customer's search reads — and a
# county may sit in several stages at once (Williamson is in all of the first
# six) or in the last one as well as the first (a CONFIRMED_AUTOMATED county
# whose file is older than its max_age_days is both "ingested" and "needing
# refresh"). The count for a stage is the number of counties for which THAT
# stage's artifact says yes, and nothing is inferred from an earlier stage.
STAGES = ("researched", "acquisition_verified", "acquired", "ingested", "reconciled",
          "linkage_verified", "available_in_acre", "waiting")
STAGE_MEANS = {
    "researched": "research_status is not NOT_RESEARCHED: a person here fetched the county's official pages and wrote down what they saw",
    "acquisition_verified": "a route to the data was seen to work — a bulk file, an API or a per-account portal (CONFIRMED_* in the registry); a portal counts here and nowhere below",
    "acquired": "bytes are on hand: a fetch succeeded in cad_local/.delinquency.json or a file is retained under cad_local/raw/tax_delinquency/<fips>/",
    "ingested": "a QA report exists in reports/tax_delinquency/ with parsed records — the parser has run on the real file",
    "reconciled": "the QA report's reconciliation block says ok: our totals equal a figure the county itself states, to the cent",
    "linkage_verified": "the QA report is publishable — the match gate passed (reject rate and match rate) and records attached to parcels by a verified identifier",
    "available_in_acre": "the index a customer's search reads carries the collector's stamps and is at least as new as the county file, which is at least as new as the artifact",
    "waiting": "awaiting records (RECORDS_REQUEST_REQUIRED), BLOCKED, the last fetch failed, or the source date is older than the county's max_age_days — overlaps with every other stage",
}
DELINQUENCY_INDEX_COLUMN = "parcel.tax_delinquency_checked"
# THE SALE-LIST SIGNAL, KEPT APART FROM THE SEVEN. The tax-sale list
# (salelist.py) names the parcels in the foreclosure process for the taxing
# units its publisher represents — the tail of delinquency, never the roll —
# so a county it reaches is counted here and NOWHERE in the seven: it is not
# "ingested", its parcels are not "checked", and nothing about the rest of the
# county follows. Measured from reports/tax_delinquency/<fips>_sales_qa.json
# and, for the ACRE half, from the index carrying parcel.tax_sale_stage.
SALE_STAGE = "sale_list_signal"
SALE_IN_ACRE = "sale_list_in_acre"
SALE_INDEX_COLUMN = "parcel.tax_sale_stage"
# The sale-list publishers, by artifact kind: <County>.delinquency.<kind>.json,
# <fips>_<kind>_qa.json, and the statewide read's ledger key. A county named
# by both is one county in the signal; its parcels are the union.
SALE_KINDS = {"sales": {"provider": "Linebarger", "ledger": "Linebarger:TX", "command": "cli.py sales"},
              "mvba": {"provider": "MVBA", "ledger": "MVBA:TX", "command": "cli.py sales --provider mvba"},
              "pbfcm": {"provider": "PBFCM", "ledger": "PBFCM:TX", "command": "cli.py sales --provider pbfcm"}}
SALE_MEANS = {
    SALE_STAGE: "the delinquent-tax counsel's tax-sale list names parcels here and the run's gate passed "
                "(reports/tax_delinquency/<fips>_sales_qa.json publishable, at least one listing attached to a parcel) — "
                "a partial signal about the parcels it names, not coverage of the county, and not one of the seven",
    SALE_IN_ACRE: "the index a customer's search reads carries parcel.tax_sale_stage on at least one parcel, and sales "
                  "artifact → county file → index are in that order of age",
}


def _files_under(d: str) -> bool:
    for _root, _dirs, files in os.walk(d):
        if files:
            return True
    return False


def _mtime(path: str) -> float | None:
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def _stamped_in_index(ix: str, column: str = DELINQUENCY_INDEX_COLUMN) -> tuple[bool, str]:
    """Does this county's index carry the delinquency pass's column with at
    least one stamped parcel? Read from the parquet, not the county file: the
    index is what a search answers from, and it is cheap to ask."""
    try:
        import duckdb
    except ImportError:
        return False, "duckdb is not installed, so the index cannot be read here"
    try:
        con = duckdb.connect()
        cols = {r[0] for r in con.execute("select name from parquet_schema(?)", [ix]).fetchall()}
        if column not in cols:
            return False, "the index was built before the delinquency pass stamped this county"
        n = con.execute(f'select count(*) from read_parquet(?) where "{column}" is not null', [ix]).fetchone()[0]
        what = "the collector's stamp" if column == DELINQUENCY_INDEX_COLUMN else "the sale list's stage"
        return (n > 0), (f"{n:,} parcels carry {what}" if n else "the column is present and every parcel is null")
    except Exception as e:                                          # noqa: BLE001 — an unreadable index is a measured "no", with the reason
        return False, f"{type(e).__name__} reading the index"


def available_in_acre(county: str, cad_dir: str, index_dir: str, *, kind: str | None = None) -> tuple[bool, str]:
    """Can a customer see this county's delinquency results? Three files must
    exist and be in the right order of age — artifact, then county file, then
    index — and the index must actually carry the stamp. Any break in that
    chain is a measured "no" with the step that is behind named, so the
    remedy is the next command and not a guess. `kind="sales"` asks the same
    of the sale list's artifact and its own index column."""
    art = os.path.join(cad_dir, f"{county}.delinquency{'.' + kind if kind else ''}.json")
    column = SALE_INDEX_COLUMN if kind in SALE_KINDS else DELINQUENCY_INDEX_COLUMN
    cf = os.path.join(cad_dir, f"{county}.json")
    cf = cf if os.path.exists(cf) else cf + ".gz"
    ix = os.path.join(index_dir, f"{county}.parquet")
    t_art, t_cf, t_ix = _mtime(art), _mtime(cf), _mtime(ix)
    if t_art is None:
        return False, (f"no {kind} artifact (platform/delinquency/{SALE_KINDS[kind]['command']})" if kind in SALE_KINDS
                       else "no delinquency artifact (platform/delinquency/cli.py update)")
    if t_cf is None:
        return False, "no county file to stamp"
    if t_ix is None:
        return False, "no index for this county"
    if t_cf < t_art:
        return False, "county file predates the artifact: the pass has not stamped it (platform/bulk/delinquency_bulk.py)"
    if t_ix < t_cf:
        return False, "index predates the county file: a search answers from before the stamp (build_index.py --stale)"
    return _stamped_in_index(ix, column)


def _sale_list_status(county: str, fips: str, cad_dir: str, reports_dir: str) -> dict | None:
    """Every publisher's QA report for the county, and the union of the parcels
    their artifacts name (read from the artifacts where they are on hand; a
    fresh clone has only the QA counts and says so). None where no publisher
    has a report."""
    providers, parcels, from_artifacts = {}, set(), True
    for kind, v in SALE_KINDS.items():
        try:
            with open(os.path.join(reports_dir, f"{fips}_{kind}_qa.json"), encoding="utf-8") as fh:
                q = json.load(fh)
        except (OSError, ValueError):
            continue
        signal = q.get("publishable") is True and (q.get("attached") or 0) > 0
        providers[kind] = {"provider": v["provider"], "signal": signal, "listings": q.get("listings"), "attached": q.get("attached"),
                           "parcels": q.get("parcels_named"), "publishable": q.get("publishable"), "source_date": q.get("source_date"),
                           "checked_at": q.get("checked_at"), "geo_agreement": (q.get("geo") or {}).get("agreement"),
                           "basis": q.get("identifier_basis"), "withdrawn": bool(q.get("withdrawn_because"))}
        if signal:
            art = os.path.join(cad_dir, f"{county}.delinquency.{kind}.json")
            try:
                with open(art, encoding="utf-8") as fh:
                    parcels |= set((json.load(fh).get("parcels") or {}).keys())
            except (OSError, ValueError):
                from_artifacts = False
    if not providers:
        return None
    live = [p for p in providers.values() if p["signal"]]
    n_parcels = len(parcels) if (from_artifacts and parcels) else sum(p.get("parcels") or 0 for p in live)
    dates = [p["source_date"] for p in live if p.get("source_date")]
    checked = [p["checked_at"] for p in providers.values() if p.get("checked_at")]
    geo = [p["geo_agreement"] for p in live if p.get("geo_agreement") is not None]
    return {"signal": bool(live), "providers": providers,
            "listings": sum(p.get("listings") or 0 for p in providers.values()),
            "attached": sum(p.get("attached") or 0 for p in providers.values()),
            "parcels": n_parcels, "parcels_from_artifacts": from_artifacts and bool(parcels),
            "publishable": any(p.get("publishable") for p in providers.values()),
            "source_date": max(dates) if dates else None, "checked_at": max(checked) if checked else None,
            "geo_agreement": geo[0] if len(geo) == 1 else (min(geo) if geo else None),
            "basis": "; ".join(sorted({str(p.get("basis")) for p in live if p.get("basis")})) or None,
            "sources": ", ".join(p["provider"] for p in live)}


def pipeline_counts(counties: dict, *, cad_dir: str | None = None, reports_dir: str | None = None,
                    index_dir: str | None = None, ledger: dict | None = None, today: date | None = None) -> dict:
    """The seven statewide counts and, per county, which stages it has
    reached, with freshness kept beside status rather than folded into it.

    Two of the stages read licensed, gitignored artifacts (the retained bytes
    and the index) that a fresh clone does not have. Those come back as zero
    there, and `measured` says so, so that a zero is never read as "nothing
    has been acquired"."""
    cad_dir = cad_dir or os.path.join(ROOT, "cad_local")
    reports_dir = reports_dir or os.path.join(ROOT, "reports", "tax_delinquency")
    index_dir = index_dir or INDEX_DIR
    today = today or date.today()
    if ledger is None:
        try:
            with open(os.path.join(cad_dir, ".delinquency.json"), encoding="utf-8") as fh:
                ledger = json.load(fh) or {}
        except (OSError, ValueError):
            ledger = {}
    raw_root = os.path.join(cad_dir, "raw", "tax_delinquency")
    measured = {"acquired": bool(ledger) or os.path.isdir(raw_root),
                "available_in_acre": os.path.isdir(index_dir)}
    parcels = parcel_counts()
    by = {}
    for name, c in counties.items():
        st = c.get("research_status", "NOT_RESEARCHED")
        fips = str(c.get("county_fips") or "")
        ing = c.get("ingestion") or {}
        qa = None
        try:
            with open(os.path.join(reports_dir, f"{fips}_qa.json"), encoding="utf-8") as fh:
                qa = json.load(fh)
        except (OSError, ValueError):
            qa = None
        led = ledger.get(name) or {}
        rec = (qa or {}).get("reconciliation") or {}
        s = {"researched": st != "NOT_RESEARCHED",
             "acquisition_verified": st in CONFIRMED,
             "acquired": bool(led.get("latest_successful_at")) or (bool(fips) and _files_under(os.path.join(raw_root, fips))),
             "ingested": bool(qa) and (qa.get("parsed_record_count") or 0) > 0,
             "reconciled": bool(rec) and rec.get("ok") is True,
             "linkage_verified": bool(qa) and qa.get("publishable") is True and (qa.get("attached") or 0) > 0}
        s["available_in_acre"], s["available_why"] = available_in_acre(name, cad_dir, index_dir)
        # The sale-list signal, measured from each publisher's own QA report
        # and the one index column they share; nothing here feeds the seven.
        s["sale_list"] = _sale_list_status(name, fips, cad_dir, reports_dir)
        s[SALE_STAGE] = bool(s["sale_list"]) and s["sale_list"]["signal"]
        if s[SALE_STAGE]:
            hits = [available_in_acre(name, cad_dir, index_dir, kind=k) for k in s["sale_list"]["providers"]
                    if s["sale_list"]["providers"][k]["signal"]]
            ok = [h for h in hits if h[0]]
            s[SALE_IN_ACRE], s["sale_list_why"] = (True, ok[0][1]) if ok else (False, "; ".join(h[1] for h in hits))
        else:
            s[SALE_IN_ACRE], s["sale_list_why"] = False, "no sale-list signal"
        src = (qa or {}).get("source_date") or ing.get("source_date")
        age = None
        if src:
            try:
                age = (today - date.fromisoformat(str(src))).days
            except ValueError:
                age = None
        max_age = ing.get("max_age_days")
        stale = (age > max_age) if (age is not None and max_age) else None
        failed = led.get("latest_attempt_status") == "failed"
        why = []
        if st == "RECORDS_REQUEST_REQUIRED":
            why.append("awaiting a records request (prepared, unsent)")
        if st == "BLOCKED":
            why.append("blocked at the source")
        if failed:
            why.append(f"the last fetch failed: {str(led.get('latest_attempt_error') or '')[:80]}")
        if stale:
            why.append(f"source is {age} days old against a {max_age}-day limit")
        s["waiting"] = bool(why)
        s["waiting_why"] = "; ".join(why)
        s["freshness"] = {"source_date": src, "days_old": age, "max_age_days": max_age, "stale": stale,
                          "last_fetch": led.get("latest_successful_at"), "last_attempt": led.get("latest_attempt_status"),
                          "qa_checked_at": (qa or {}).get("checked_at")}
        s["parcels"] = parcels.get(name, 0)
        by[name] = s
    counts = {k: sum(1 for s in by.values() if s[k]) for k in STAGES}
    parcel_sums = {k: sum(s["parcels"] for s in by.values() if s[k]) for k in STAGES}
    # The sale-list line: counties reached, parcels the list NAMED there (not
    # the county's parcels — the list covers a few hundred, not the county).
    # The statewide read itself: when it last succeeded, and whether the last
    # attempt failed — a failed or incomplete read leaves every county's
    # signal standing on its previous date, and this is where that shows.
    def _fetch(key):
        lf = ledger.get(key) or {}
        return {"succeeded_at": lf.get("latest_successful_at"), "source_date": lf.get("latest_successful_source_date"),
                "last_attempt_at": lf.get("latest_attempt_at"), "last_attempt": lf.get("latest_attempt_status"),
                "error": lf.get("latest_attempt_error")} if lf else None
    by_provider = {k: {"provider": v["provider"], "last_fetch": _fetch(v["ledger"]),
                       "counties": sum(1 for s in by.values() if s[SALE_STAGE] and s["sale_list"]["providers"].get(k, {}).get("signal")),
                       "parcels_named": sum((s["sale_list"]["providers"].get(k) or {}).get("parcels") or 0
                                            for s in by.values() if s[SALE_STAGE] and s["sale_list"]["providers"].get(k, {}).get("signal"))}
                   for k, v in SALE_KINDS.items()}
    sale = {"counties": sum(1 for s in by.values() if s[SALE_STAGE]),
            "parcels_named": sum((s["sale_list"] or {}).get("parcels") or 0 for s in by.values() if s[SALE_STAGE]),
            "in_acre": sum(1 for s in by.values() if s[SALE_IN_ACRE]),
            "measured_in_acre": measured["available_in_acre"], "means": SALE_MEANS,
            "last_fetch": _fetch("Linebarger:TX"), "providers": by_provider}
    return {"counties": len(counties), "counts": counts, "parcels": parcel_sums, "measured": measured,
            "parcels_measured": bool(sum(parcels.values())), "by_county": by, "means": STAGE_MEANS,
            "sale_list": sale}
