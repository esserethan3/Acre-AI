"""A county's TWDB water use estimates and adopted demand projections,
looked up at render time from data/water/water_use.json
(build_water_use.py): the latest year's total and category split, the
change since the first year, and the adopted regional-plan projections.

An estimate is TWDB's figure for what a category used in the county that
year; a projection is planning demand. Never a permit, a supply, or this
parcel's use. The site line says so.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "water_use.json")
ORDER = ("Municipal", "Manufacturing", "Mining", "Steam-Electric", "Irrigation", "Livestock")


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    if not os.path.exists(PATH):
        return {"meta": {}, "counties": {}}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    return d, {re.sub(r"[^a-z0-9]", "", k.lower()): k for k in d.get("counties") or {}}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def county(name) -> dict | None:
    """{"history", "projections", "regions"} for a county name in any spelling, or None."""
    d, keys = _load()
    k = re.sub(r"[^a-z0-9]", "", str(name or "").lower().replace("county", ""))
    n = keys.get(k)
    return (d.get("counties") or {}).get(n) if n else None


def af(v) -> str:
    return f"{v:,.0f} acre-ft"


def line(name) -> str | None:
    """The county's water use line, or None without a store or county."""
    c = county(name)
    if not c or not c.get("history"):
        return None
    m = meta()
    hist = c["history"]
    years = sorted(hist)
    y1, y0 = years[-1], years[0]
    latest, first = hist[y1], hist[y0]
    total = latest.get("total") or 0
    parts = []
    if total:
        split = [(cat, latest.get(cat, 0)) for cat in ORDER if latest.get(cat)]
        split.sort(key=lambda kv: -kv[1])
        parts.append(f"{y1} use {af(total)} — " + ", ".join(f"{cat.lower()} {af(v)} ({v / total * 100:.0f}%)" for cat, v in split[:4])
                     + (f", the rest {af(sum(v for _, v in split[4:]))}" if len(split) > 4 else ""))
    else:
        parts.append(f"{y1} use recorded as 0 acre-ft")
    if first.get("total") and total:
        ch = (total - first["total"]) / first["total"] * 100
        parts.append(f"{y0} use {af(first['total'])} ({'up' if ch >= 0 else 'down'} {abs(ch):.0f}% to {y1})")
    proj = c.get("projections") or {}
    if proj:
        py = sorted(proj)
        picks = [y for y in py if y in ("2030", "2050", "2070")] or py[:1]
        parts.append("adopted 2026 regional plan demand " + ", ".join(f"{y}: {af(proj[y].get('total') or 0)}" for y in picks)
                     + (f" (municipal {af(proj[picks[-1]].get('Municipal') or 0)} in {picks[-1]})" if proj[picks[-1]].get("Municipal") else ""))
    upd = m.get("twdb_updated") or "undated"
    return (f"county water use: {'; '.join(parts)} (TWDB water use survey estimates and adopted regional plan projections, TWDB data of {upd}, "
            f"read {m.get('retrieved') or 'undated'}) — county totals of what TWDB estimates each category used, survey responses and TWDB's estimates for "
            "non-respondents together, and planning demand for the decades ahead; never a permit, a supply, or this parcel's use") + source_clause(name)


# ---- where that water came from (build_water_use_sources.py) ---------------
SOURCES_PATH = os.path.join(ROOT, "data", "water", "water_use_sources.json")
SRC_ORDER = ("municipal", "manufacturing", "mining", "steam-electric", "irrigation", "livestock")


@functools.lru_cache(maxsize=1)
def _sources() -> tuple[dict, dict]:
    if not os.path.exists(SOURCES_PATH):
        return {"meta": {}, "counties": {}}, {}
    with open(SOURCES_PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    return d, {re.sub(r"[^a-z0-9]", "", k.lower()): k for k in d.get("counties") or {}}


def reload_sources() -> None:
    _sources.cache_clear()


def sources_meta() -> dict:
    return _sources()[0].get("meta") or {}


def sources(name) -> dict | None:
    """{year: {"population": n, category: [total, groundwater, surface water, reuse]}} for a county, or None."""
    d, keys = _sources()
    k = re.sub(r"[^a-z0-9]", "", str(name or "").lower().replace("county", ""))
    n = keys.get(k)
    return (d.get("counties") or {}).get(n) if n else None


# WHERE MINING'S WATER CAME FROM IS NOT MEASURED COUNTY BY COUNTY. TWDB totals the volumes FracFocus gives by county,
# adds 10% for drilling, and splits the sum by source in one ratio for each play. So the counties of a play read alike
# to the percent: in 2024 fifteen over the Eagle Ford at 62, 0 and 38, nine in the Midland Basin at 21, 0 and 79. The
# mining the survey does ask about (coal, aggregates) is added after, and moves a county off the ratio by a little.
SPLIT_BY_PLAY = {
    "source": "TWDB, Summary: Non-surveyed Oil and Gas Water Use Estimates, Including Fracking (January 2021)",
    "source_url": "https://www.twdb.texas.gov/waterplanning/data/dashboard/Sources/MiningSummary_Final.PDF",
    "read": "2026-12-24",
}
ALIKE = 3      # as many other counties with the very same split, and it is said to be a play's ratio rather than chance


def split(rec) -> tuple[str, ...] | None:
    """[total, groundwater, surface water, reuse] as the shares a line prints, or None where all but one print as 0%:
    water from one source says nothing of a ratio."""
    s = tuple(f"{v / rec[0]:.0%}" for v in rec[1:4]) if rec and rec[0] else ()
    return s if sum(x != "0%" for x in s) > 1 else None


def alike(name) -> int:
    """How many other counties' mining water carries this county's very split in its latest survey year."""
    c = sources(name)
    if not c:
        return 0
    year = max(c)
    mine = split(c[year].get("mining"))
    if not mine:
        return 0
    return sum(split((o.get(year) or {}).get("mining")) == mine for o in _sources()[0]["counties"].values()) - 1


def source_clause(name) -> str:
    """'; in 2024 that water came 62% from groundwater, 38% from surface water …' or ''."""
    c = sources(name)
    if not c:
        return ""
    year = max(c)
    rec = c[year]
    gw = sum(v[1] for k, v in rec.items() if k != "population")
    sw = sum(v[2] for k, v in rec.items() if k != "population")
    ru = sum(v[3] for k, v in rec.items() if k != "population")
    tot = gw + sw + ru
    if tot <= 0:
        return ""
    bits = [f"{gw / tot:.0%} groundwater", f"{sw / tot:.0%} surface water"]
    if ru:
        bits.append(f"{ru / tot:.0%} reuse ({af(ru)})")
    lead = [f"{k} {'mostly groundwater' if v[1] > v[2] and v[1] > v[3] else 'mostly surface water' if v[2] > v[1] and v[2] > v[3] else 'mostly reuse' if v[3] > v[1] and v[3] > v[2] else 'split evenly'}"
            for k, v in sorted(((k, v) for k, v in rec.items() if k != "population" and sum(v[1:]) > 0), key=lambda kv: -kv[1][0])[:2]]
    pop = rec.get("population")
    same = alike(name) if any(x.startswith("mining ") for x in lead) else 0
    return (f"; in {year} that water came {', '.join(bits)}" + (f" — {'; '.join(lead)}" if lead else "")
            + (f"; mining's split is TWDB's one ratio for a play, the same in {same} other counties, "
               "not a measurement here" if same >= ALIKE else "")
            + (f"; the survey counted {pop:,} people in the county" if pop else "")
            + " (TWDB water use survey county report with reuse) — where the water came from, not a permit, and reuse is water used again after treatment, not a new supply")


RECLAIMED_RULES = {
    "source": "TCEQ, Requirements for Reclaimed Water (30 TAC Chapter 210)",
    "source_url": "https://www.tceq.texas.gov/assistance/water/reclaimed_water.html",
    "read": "2026-09-18",
    "municipal": ("TCEQ must give written approval before a provider supplies Type I or Type II municipal "
                  "reclaimed water to another party; the application is Form TCEQ-20427 and it requires a water "
                  "reuse CONTRACT and an operation and maintenance plan as attachments (30 TAC 210 subch. A-D)"),
    "industrial_onsite": ("a producer of LEVEL I industrial reclaimed water may use it ON-SITE with no "
                          "notification to or approval by TCEQ at all"),
    "industrial_offsite": ("written approval is required before Level I water is reused off-site, and before any "
                           "Level II reuse; the application is Form TCEQ-20094 (30 TAC 210 subch. A, B, E)"),
    "water_rights": ("reclaimed water that never enters a state watercourse does not become state water, so it is "
                     "not subject to water-right restrictions or water-right calls"),
    "edwards": "special requirements apply where reclaimed water is used in the Edwards Aquifer area",
    "no_register_located": ("TCEQ describes how to APPLY and publishes no register of granted Chapter 210 "
                            "authorisations"),
    # THE SENTENCE ABOVE IS A SEARCH, NOT AN IMPRESSION, and this is the search.
    # It is kept out of the rendered clause because a site line should carry the
    # finding rather than the method, but a claim that a public body publishes
    # nothing has to say where it looked or it is just a failure to find.
    "how_that_was_searched": (
        "three TCEQ sources read 2026-09-18, each answering HTTP 200: the Requirements for Reclaimed "
        "Water page, which describes the application and lists no authorisations; Look Up Data and "
        "Records Online (/agency/data/lookup-data); and Download Raw Datasets "
        "(/agency/data/lookup-data/download-data.html). Neither index carries a single link whose text or "
        "address mentions reuse, reclaimed water, Chapter 210 or effluent, and the second is the index "
        "that DOES list the Water Rights Database, Groundwater Conservation Districts and the Surface "
        "Water Quality Monitoring system — fourteen water-related datasets, none of them a reuse "
        "register. A records request (platform/docs/reclaimed-water-request.md) went to TCEQ on 2026-10-31, PIR "
        "122177; where it stands is kept in records_requests/water/tceq_reclaimed_request_log.csv, and what TCEQ "
        "sends goes into reclaimed_auth.json"),
}


def reclaimed_clause(name) -> str:
    """What a nearby permitted discharge does and does not say about reclaimed water.

    A site beside a treatment plant with a stated design flow invites an obvious
    inference -- that the effluent could be a supply -- and the inference does
    not hold on its own. Reclaimed water in Texas is governed by 30 TAC Chapter
    210, and the route depends on whose water it is:

      * MUNICIPAL reclaimed water: TCEQ must approve before a provider supplies
        it to another party, and the application needs a reuse CONTRACT. So the
        plant next door cannot simply be treated as a supply -- somebody has to
        agree to sell it and the agency has to approve the arrangement.
      * INDUSTRIAL Level I used ON-SITE: no notification and no approval. This
        is the case a first draft of this clause got wrong by saying reclaimed
        water always needs an authorisation held by the provider. A site that
        produces its own process wastewater and reuses it on its own ground is
        outside that requirement entirely, which for an industrial or cooling
        load is often the case that actually matters.
      * INDUSTRIAL off-site, or any Level II: written approval, Form TCEQ-20094.

    And one fact about RELIABILITY rather than permission, which is the reason
    reclaimed water appears in drought contingency plans at all: reclaimed water
    that never enters a state watercourse does not become state water, so it is
    not subject to water-right calls. A senior call that curtails a surface
    diversion does not reach it.

    What is NOT held is a register of granted authorisations. TCEQ's page sets
    out how to apply; it does not publish who has been approved, so this clause
    never says whether a particular plant's effluent is available.

    The county's own reported reuse, from the TWDB survey already read for the
    water-use line, is the part that IS known -- and it is somebody else's
    arrangement, already counted, not water available to this parcel.
    """
    c = sources(name)
    if not c:
        return ""
    year = max(c)
    ru = sum(v[3] for k, v in c[year].items() if k != "population")
    ever = sorted({y for y, rec in c.items()
                   if any(v[3] for k, v in rec.items() if k != "population")})
    if ru:
        seen = (f"{name} County reported {af(ru)} of reuse in {year}"
                + (f", and has reported some in {len(ever)} of the survey's years" if len(ever) > 1 else ""))
    elif ever:
        seen = (f"{name} County reported no reuse in {year}, though it did in "
                f"{', '.join(str(y) for y in ever[-3:])}")
    else:
        seen = f"{name} County has reported no reuse in any year of the survey"
    r = RECLAIMED_RULES
    return (f" — on reclaimed water: {seen}, which is water somebody already used again and not water available "
            f"to this parcel. A discharge permit is not a reclaimed-water supply. Under 30 TAC Chapter 210 the "
            f"route depends on whose water it is: for MUNICIPAL reclaimed water {r['municipal']}, so a plant "
            f"nearby is a counterparty to negotiate with rather than a source to assume; for INDUSTRIAL water "
            f"{r['industrial_onsite']}, and {r['industrial_offsite']}. On reliability rather than permission, "
            f"{r['water_rights']}, which is why it appears in drought contingency plans — and "
            f"{r['edwards']}. {_register_sentence(r)} (TCEQ, read {r['read']})")


def _register_sentence(r: dict) -> str:
    """Whether a register of GRANTED authorisations is held. It is not, until
    the records request in docs/reclaimed-water-request.md is answered and
    imported; when it is, reclaimedauth appends the documented authorisations
    that reach the point, and this sentence must stop saying none is held."""
    try:
        import reclaimedauth                                             # local, no cycle
        if reclaimedauth.held():
            m = reclaimedauth.meta()
            return (f"TCEQ's list of granted Chapter 210 authorisations, as answered to a records request "
                    f"(received {m.get('received') or 'undated'}), IS held, and the documented authorisations "
                    f"that reach this point by the provider's permit or PWS id follow")
    except Exception:                                                   # a broken store must not take the line down
        pass
    return f"{r['no_register_located']}, so nothing here says whether any particular plant's effluent could be contracted"
