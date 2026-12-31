#!/usr/bin/env python3
"""
landscore — the 0-100 layer.

Sits on top of landspec.py. Gates decide whether a parcel is scoreable at all;
this decides how good it is, and under WHICH STRATEGY.

Three principles carried from the spec:

  1. A single number is what you SHOW. Six sub-scores are what you REASON with.
  2. The same parcel scores differently under different exit strategies. A score
     without a strategy attached is meaningless.
  3. Incomplete data produces a BAND, not a point. The width of the band is the
     honest expression of what we don't know. Never collapse it silently.
"""

from __future__ import annotations
import json
import os
import re
from dataclasses import dataclass, field

from landlocation import (JOB_CENTERS, SCHOOL_POINTS, base_score, drive_minutes, gravity_accessibility,
                          score_location_full)
from landspec import (Parcel, Ownership, load, run_gates, yield_bound, walk_provenance,
                      is_stale, attenuate, age_days, read_on, DEFAULT_TTL, _same_district)


# ------------------------------------------------------------- strategies ----
# Weights sum to 1.0 within each profile. These are EXPERT PRIORS, not fitted
# values. Do not tune them by intuition once real deal outcomes exist — refit
# them against realized IRR.

STRATEGIES: dict[str, dict[str, float]] = {
    "develop_and_sell_lots": {
        "location": 0.22, "physical": 0.18, "water": 0.20,
        "entitlement": 0.20, "financial": 0.15, "acquisition": 0.05,
    },
    "hold_and_entitle": {
        "location": 0.28, "physical": 0.12, "water": 0.22,
        "entitlement": 0.13, "financial": 0.10, "acquisition": 0.15,
    },
    "recreational_hold": {
        "location": 0.12, "physical": 0.30, "water": 0.25,
        "entitlement": 0.03, "financial": 0.20, "acquisition": 0.10,
    },
    "ag_exempt_split": {
        "location": 0.18, "physical": 0.20, "water": 0.15,
        "entitlement": 0.27, "financial": 0.15, "acquisition": 0.05,
    },
}


# The develop-and-sell-lots model's version, stamped on every result so a
# score can always be traced to the rules that produced it. dsl-1 is the
# baseline every Burnet audit before 2026-10-08 measured; dsl-2 is the
# correction documented in platform/docs/develop-score-dsl2.md: zonal slope
# over the polygon, a financial test on net developable acres in the lot
# product the price evidence is about, CCN share of the polygon, flood-unmapped
# kept unknown, owner-occupancy as a proxy, LODES job centers. dsl-2.1 is the
# location part alone: every place of 5,000 jobs counts for every parcel, and the
# school district's letter and the census tract's homes, long on file, are handed
# over and counted by what homes sell for. Weights unchanged.
MODEL_VERSION = "dsl-2.1 (2026-12-31)"
BASELINE_VERSION = "dsl-1 (2026-07 to 2026-10-07)"


@dataclass
class SubScore:
    name: str
    value: float | None          # 0-100, or None when undeterminable
    drivers: list[str] = field(default_factory=list)
    penalties: list[str] = field(default_factory=list)
    confidence: float = 1.0      # 0-1
    # Every input the sub-score read, each with its standing: "measured" (a
    # source observed it), "estimated" (computed from measured inputs by a
    # stated method), "assumed" (a model constant or default), or "unknown"
    # (not observed) — and for an unknown, what the score did about it.
    evidence: list = field(default_factory=list)
    detail: dict = field(default_factory=dict)


def ev(item: str, value, status: str, source: str = "", treatment: str = "") -> dict:
    """One evidence row: what, its value, measured/estimated/assumed/unknown, where from, and for an
    unknown how the score treated it."""
    return {"item": item, "value": value, "status": status, "source": source, "treatment": treatment}


def _ccn_ev(kind: str, stamp, source: str, treatment: str) -> dict:
    """The evidence row of a certificate, its holders said; where two overlap, how many there are."""
    n = len(holders(stamp))
    return {**ev(f"{kind} service area (CCN)", holders_said(stamp) or stamp, "measured", source, treatment),
            **({"holders": n} if n > 1 else {})}


def clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


# ---- one ladder for every engine that prints a quantity ----------------------
# The same defect reached five surfaces because each carried its own format
# string: "0 acres on the roll" in the readiness engine, "gas pipeline 0 m" on
# the industrial card, "0 acres — a small interest whatever is under it" on the
# energy card, "about 0 by 0 miles" on the map and "Elevation 0 m" in the memo.
# Every engine already imports this module, so this is where the ladder lives.

def num(v) -> float | None:
    """A float, or None for anything that is not one — never a zero."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def metres(v) -> str:
    """Metres, where rounding to a whole number would round the fact away.

    A gas pipeline 0.2 m from the centroid printed "0 m", which reads as
    missing data rather than as a line crossing the tract — and it is the
    closest thing on the row, so it is the one that most needed saying."""
    n = num(v)
    return "an unrecorded distance" if n is None else "under a metre" if n < 1 else f"{n:,.0f} m"


def holders(v) -> list[str]:
    """The utilities whose certificate (CCN) covers a tract: one, or each of those whose areas overlap there, which the
    overlay joins by " | " (platform/bulk/ccn_bulk.py). ccnprovider.parts reads the same stamp for the site lines."""
    out: dict[str, str] = {}                              # a holder spelled two ways under one number is one
    for x in [] if str(v or "NONE").strip().upper() in ("NONE", "NULL", "N/A", "NA") else str(v).split("|"):
        if x.strip():
            out.setdefault(re.sub(r"[^A-Z0-9]+", " ", x.upper()).strip() or x.strip(), x.strip())
    return list(out.values())


def holders_said(v, conj: str = "and") -> str:
    """Those utilities as a sentence lists them: "A", or "A and B"."""
    xs = holders(v)
    return f"{', '.join(xs[:-1])} {conj} {xs[-1]}" if len(xs) > 1 else "".join(xs)


def acres_phrase(v) -> str:
    """A tract's acreage at the precision the roll recorded, with its noun.

    "%,.0f acres" reads fine for a ranch and lies about everything smaller: a
    parcel the roll records as 0.014 acres rendered "0 acres", and every value
    from 0.5 to 1.49 rendered "1 acres" — wrong number and wrong plural at
    once."""
    a = num(v)
    if a is None:
        return "no acreage on the roll"
    if a == 1:
        return "1 acre"
    if a < 1:
        return f"{a:,.2f} acres"
    if a < 10:
        return f"{a:,.1f} acres"
    return f"{a:,.0f} acres"


def figure(v) -> str:
    """A quantity with no unit, for a sentence that supplies its own — two
    decimals below one, one below ten, whole above."""
    n = num(v)
    if n is None:
        return "an unrecorded number"
    if abs(n) < 1:
        return f"{n:,.2f}"
    if abs(n) < 10:
        return f"{n:,.1f}"
    return f"{n:,.0f}"


def volts(v) -> float | None:
    """A line voltage in kV, or None when the source did not know one.

    HIFLD's transmission layer writes -999999 where the voltage is unrecorded,
    and grid_bulk stamped that straight through: 23,033 parcels across 41
    counties — Bexar and Dallas among them — carried it, and the popup read
    "distribution only — -999,999 kV 4,012 m" because every reader tested the
    value for truthiness and -999999 is true. A voltage at or below zero is
    not a voltage; it is the absence of one, and it must read that way.
    """
    n = num(v)
    return n if n is not None and n > 0 else None


def searched(cap_m: float) -> str:
    """A pass's search radius as whole miles, ALWAYS ROUNDED DOWN.

    A sentence that reports an absence makes a claim about everything inside a
    circle, so the circle it names must never be wider than the one the pass
    actually swept. facilities_bulk stops at 40,000 m; "no rail within 25 mi"
    overstated that by 0.15 mi, and a line sitting at 24.9 mi fell in the gap —
    found by nobody, denied by the popup. Flooring gives away a little reach
    and keeps the sentence true. Callers pass the pass's own constant so the
    two can never drift apart.
    """
    return f"{int(float(cap_m) / 1609.344)} mi"


# ------------------------------------------------------------- sub-scores ----

def _apply_well_evidence(parcel: Parcel, s: float, conf: float,
                         drivers: list, pens: list, no_district: bool) -> tuple[float, float]:
    """Fold drillers'-report evidence into the water sub-score.

    This is physical evidence — wells people actually drilled and completed —
    so it is the right thing to move a score that otherwise rests on regulatory
    posture. Deliberately modest: neighbours' wells tell you groundwater is
    reachable, not that YOUR well will produce, and never that a permit will
    issue. A moratorium still gates regardless of how many wells surround you.
    """
    n = parcel.area_supply_well_count
    depth = parcel.area_well_median_depth_ft

    if parcel.existing_well:
        s += 12
        drivers.append("a supply well of record inside the parcel (TWDB) — groundwater reached here once; "
                       "not a yield test or a permit")
    if n is None:
        # No evidence either way. In a no-GCD county that ignorance is the whole
        # problem, so leave the low confidence exactly where it is.
        return s, conf

    if n == 0:
        s -= 6
        pens.append("no completed supply wells on record within ~1 mile "
                    "(reports begin 2001, so this is weak evidence, not proof)")
    elif n >= 25:
        s += 8
        drivers.append(f"{n} completed supply wells within ~1 mile — groundwater "
                       "demonstrably reachable here")
    elif n >= 5:
        s += 4
        drivers.append(f"{n} completed supply wells within ~1 mile")

    if depth is not None:
        if depth >= 600:
            s -= 10
            pens.append(f"neighbouring wells median ~{depth:.0f} ft — deep, expensive, "
                        "and typical of a stressed formation")
        elif depth >= 350:
            s -= 5
            pens.append(f"neighbouring wells median ~{depth:.0f} ft")
        elif depth <= 150:
            s += 5
            drivers.append(f"neighbouring wells median only ~{depth:.0f} ft — shallow "
                           "and cheap to drill")
        # Evidence raises confidence, but a county with no district still cannot
        # tell you whether that water is MANAGED — cap accordingly.
        conf = min(0.75, conf + 0.20) if no_district else min(1.0, conf + 0.10)
    return s, conf


LIVE_READINGS = ("current_stage", "new_permit_moratorium", "curtailment_pct")
LAYER_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "water", "gcd_counties.json")
_LAYER: dict[str, list[str]] | None = None


def _layer_districts(county_name: str) -> list[str] | None:
    """The districts TCEQ's district layer puts in a county, as the crosswalk (data/water/gcd_counties.json) reads
    the layer with slivers set aside, in the layer's own spelling; [] where it puts none, None where the crosswalk is
    not held."""
    global _LAYER
    if _LAYER is None:
        try:
            with open(LAYER_PATH, encoding="utf-8") as fh:
                districts = json.load(fh).get("districts") or {}
        except (OSError, ValueError):
            return None
        _LAYER = {}
        for name, d in districts.items():
            for c in d.get("counties") or []:
                _LAYER.setdefault(str(c), []).append(name)
    return sorted(_LAYER.get(county_name, []))


_AREA: dict[str, list[tuple[str, float]]] | None = None


def _area_weights(county_name: str, gcds: list) -> dict[str, float] | None:
    """Each district the county record names, by its area in the county in km² as the crosswalk
    (data/water/gcd_counties.json) measures TCEQ's district layer there, slivers set aside, matched by the name
    matcher the moratorium gate uses; None where any of them has no one area there or the crosswalk is not held."""
    global _AREA
    if _AREA is None:
        try:
            with open(LAYER_PATH, encoding="utf-8") as fh:
                districts = json.load(fh).get("districts") or {}
        except (OSError, ValueError):
            return None
        _AREA = {}
        for d in districts.values():
            for o in d.get("overlap") or []:
                km = o.get("km2")
                if isinstance(km, (int, float)) and km > 0:
                    _AREA.setdefault(str(o.get("county")), []).append((str(d.get("name") or ""), float(km)))
    there = _AREA.get(county_name, [])
    out: dict[str, float] = {}
    for g in gcds:
        if g.get("district_type") in (None, "none"):
            continue
        name = str(g.get("district_name") or "")
        hits = [km for layer_name, km in there if _same_district(name, layer_name)]
        if len(hits) != 1:
            return None
        out[name] = hits[0]
    return out or None


def _held(value) -> bool:
    """Does a live reading's value say anything? None, an empty map and an empty string say nothing."""
    return value is not None and value != {} and value != ""


def _last_read(prov: dict) -> str:
    """'last read DATE, N days ago, past its T-day TTL'."""
    return (f"last read {prov.get('as_of')}, {age_days(prov)} days ago, past its "
            f"{prov.get('ttl_days', DEFAULT_TTL)}-day TTL")


def _readings_past_ttl(gcds: list) -> dict[str, dict]:
    """{district name: the provenance of its oldest live reading past its TTL}, over the readings that hold a value."""
    out: dict[str, dict] = {}
    for g in gcds:
        if g.get("district_type") in (None, "none"):
            continue
        for key in LIVE_READINGS:
            node = (g.get("live_feed") or {}).get(key) or {}
            prov = node.get("provenance") or {}
            if _held(node.get("value")) and is_stale(prov):
                name = g.get("district_name") or "groundwater district"
                if name not in out or (age_days(prov) or 0) > (age_days(out[name]) or 0):
                    out[name] = prov
    return out


def _reading(feed: dict, key: str, as_unread: bool) -> dict:
    """A live reading's node, or none where as_unread is set and the reading is past its TTL."""
    node = feed.get(key) or {}
    if as_unread and _held(node.get("value")) and is_stale(node.get("provenance") or {}):
        return {}
    return node


def _note(node: dict) -> str:
    """' (last read ...)' after a line drawn from a reading past its TTL, and nothing after any other."""
    prov = node.get("provenance") or {}
    return f" ({_last_read(prov)})" if _held(node.get("value")) and is_stale(prov) else ""


def _district_readings(gcds: list, s: float, conf: float, as_unread: bool,
                       weights: dict[str, float] | None = None) -> tuple[float, float, list, list, list]:
    """The districts' live readings on the water score, as (s, conf, drivers, penalties, evidence). With as_unread
    a reading past its TTL counts as none, and its district is scored as one not read. With weights (each named
    district's km² in the county) the share of districts not read is a share of their area, not of their count."""
    drivers: list = []
    pens: list = []
    evid: list = []
    # BUGFIX 2026-07-21. Previously only feeds explicitly flagged
    # `runtime_required` cut confidence when unpolled. Every other district with a
    # null stage fell through to the neutral default at FULL confidence — the
    # exact silent-default failure this sub-score exists to prevent. Comal was
    # scoring 60.0/conf 1.00 on two unpolled districts. Now: ANY district whose
    # stage cannot be resolved reduces confidence, flag or no flag.
    unpolled: list[str] = []
    masked: dict[str, dict] = {}

    for g in gcds:
        if g.get("district_type") in (None, "none"):
            continue
        feed = g.get("live_feed") or {}
        if as_unread:
            masked.update(_readings_past_ttl([g]))
        st_n = _reading(feed, "current_stage", as_unread)
        mo_n = _reading(feed, "new_permit_moratorium", as_unread)
        cu_n = _reading(feed, "curtailment_pct", as_unread)
        stage = st_n.get("value")
        # How well the source was READ is part of what the reading says. A stage
        # lifted from an undated district announcement (Central Texas GCD, 0.7)
        # must not produce the same confidence as the EAA's live widget (0.9),
        # and neither should reach 1.00 — before this, both did. Attenuate
        # rather than floor, so two shaky feeds compound instead of the second
        # one being free.
        fc = (st_n.get("provenance") or {}).get("feed_confidence")
        if stage is not None and isinstance(fc, (int, float)) and 0 < fc < 1:
            conf = attenuate(conf, float(fc))
        moratorium = mo_n.get("value")
        curtail = cu_n.get("value")
        resolved = False

        if moratorium:
            s = 5.0; resolved = True
            pens.append(f"{g['district_name']}: NEW PERMIT MORATORIUM{_note(mo_n)}")
        elif isinstance(stage, str):
            resolved = True
            st = stage.upper()
            if "EMERGENCY" in st:
                s = min(s, 15.0); pens.append(f"{g['district_name']}: emergency stage{_note(st_n)}")
            elif "STAGE 5" in st or "STAGE 4" in st:
                s = min(s, 30.0); pens.append(f"{g['district_name']}: {stage}{_note(st_n)}")
            elif "STAGE 3" in st:
                s = min(s, 45.0); pens.append(f"{g['district_name']}: {stage}{_note(st_n)}")
            else:
                drivers.append(f"{g['district_name']}: {stage}{_note(st_n)}")

        if isinstance(curtail, dict) and curtail:
            # A district that ORDERS a 20% cut and one that RECOMMENDS a 20% cut
            # have not done the same thing to a future permit holder, and this
            # priced them identically. Hill Country UWCD "recommends a 20%
            # reduction... encourages all permit holders to comply" — real, worth
            # scoring, but not enforceable against a permit the way the EAA's
            # critical-period reduction is. Parsers key a recommendation under
            # `voluntary_*`; here it carries half the weight and says which it is,
            # because a popup line reading "curtailment up to 20%" on a voluntary
            # measure is the map asserting a restriction nobody imposed.
            vol = {k: v for k, v in curtail.items() if str(k).startswith("voluntary")}
            req = {k: v for k, v in curtail.items() if not str(k).startswith("voluntary")}
            if req:
                worst = max(req.values())
                s -= worst * 0.25
                pens.append(f"curtailment up to {worst}%{_note(cu_n)}")
            if vol:
                worst_v = max(vol.values())
                s -= worst_v * 0.125
                pens.append(f"{worst_v}% reduction requested (voluntary){_note(cu_n)}")
            resolved = True

        if not resolved:
            unpolled.append(g["district_name"])

    if unpolled:
        # Confidence falls with the SHARE of governing districts we cannot see,
        # and the neutral default is pulled downward — an unseen Hill Country
        # district in 2026 is more likely to be restricted than unrestricted.
        named = [g for g in gcds if g.get("district_type") not in (None, "none")]
        if weights:
            share = (sum(weights[n] for n in unpolled)
                     / sum(weights[str(g.get("district_name") or "")] for g in named))
        else:
            share = len(unpolled) / max(1, len(named))
        conf = min(conf, 1.0 - 0.55 * share)
        s -= 10.0 * share
        for name in unpolled:
            if name in masked:
                pens.append(f"{name}: reading past its TTL — missing-data prior −{10.0 * share:.0f} applied")
                evid.append(ev(f"{name} drought stage", None, "unknown", "district announcements (past its TTL)",
                               f"{_last_read(masked[name])}: missing-data prior −{10.0 * share:.0f} points and "
                               f"confidence ≤ {1.0 - 0.55 * share:.2f}"))
                continue
            pens.append(f"{name}: drought stage not polled — missing-data prior −{10.0 * share:.0f} applied")
            evid.append(ev(f"{name} drought stage", None, "unknown", "district announcements (not polled)",
                           f"missing-data prior: −{10.0 * share:.0f} points and confidence ≤ {1.0 - 0.55 * share:.2f} — "
                           "an unseen Hill Country district is likelier restricted than not"))
        if weights:
            evid.append(ev("districts not read, share of the record's districts by area", round(share, 3), "measured",
                           "TCEQ's district layer (gcd_counties.json): km² in the county",
                           f"{', '.join(unpolled)}: {sum(weights[n] for n in unpolled):,.1f} of "
                           f"{sum(weights.values()):,.1f} km² — the parcel's own districts are not known"))
    return s, conf, drivers, pens, evid


def score_water(county: dict, parcel: Parcel) -> SubScore:
    """
    The one that must not be naive.

    A county with NO groundwater district scores on PHYSICAL evidence only.
    Absence of regulation is absence of management, never a passing grade.
    """
    s, drivers, pens, conf = 60.0, [], [], 1.0
    evid: list = []
    gcds = county.get("groundwater_districts", []) or []
    # Where the parcel's own districts are known (parcel.gcds, every district boundary at it), only the record's
    # districts that reach it count, as in the moratorium gate, and a district at the parcel that the record does
    # not name is scored as one not read. Unknown, every district the record names counts, county-wide.
    here = parcel.gcds
    unnamed: list[str] = []
    if here is not None:
        named = [g for g in gcds if g.get("district_type") not in (None, "none")]
        unnamed = [x for x in here if not any(_same_district(g.get("district_name") or "", x) for g in named)]
        gcds = ([g for g in named if any(_same_district(g.get("district_name") or "", x) for x in here)]
                + [{"district_name": x, "district_type": "at_the_parcel"} for x in unnamed])
    # A record that names no district is not a reading that none covers the county: Williamson's says so in its
    # own words. Where TCEQ's district layer puts districts in a county whose record names none, they are scored as
    # districts not read, not as the absence of one.
    layer = None if (gcds or here is not None) else _layer_districts(str(county.get("name") or ""))
    if layer:
        gcds = [{"district_name": n, "district_type": "on_tceq_layer"} for n in layer]
    has_district = any(g.get("district_type") not in (None, "none") for g in gcds)

    # Four evidence levels, and only the first is ever in hand from public data:
    #   1. service-area OVERLAP — the PUC CCN map (who holds the certificate)
    #   2. CONFIRMED SERVICE — a will-serve letter or service agreement
    #   3. DEMONSTRATED CAPACITY — the utility's production and storage against
    #      the new connections (TCEQ capacity, not a public bulk dataset)
    #   4. LINE EXTENSION COST — how far the nearest main is and who pays
    # dsl-1 scored level 1 at 85 with full confidence, as though 2-4 were known.
    # dsl-2 keeps the value (a certificate holder must serve on request, Water
    # Code 13.250, and the supply is outside the GCD drought regime — the
    # reason for 85) but lowers confidence to what an overlap establishes, and
    # requires the overlap to cover at least half the polygon where the share
    # is measured.
    if parcel.water_strategy == "public_water_ccn":
        s = 85.0
        share = parcel.water_ccn_share
        where = (f"{share:.0%} of the parcel's polygon" if share is not None else "the parcel's centroid")
        two = len(holders(parcel.water_ccn_name)) > 1
        if two and share is not None:                     # the share is of every certificate's ground together
            where = f"certificated areas cover {share:.0%} of the parcel's polygon"
        drivers.append((f"inside the {holders_said(parcel.water_ccn_name)} water CCNs, whose areas overlap here "
                        f"({where}) — each with a duty to serve on request, " if two else
                        f"inside {holders_said(parcel.water_ccn_name) or 'a'} water CCN ({where}) — duty to serve on "
                        "request, ") + "outside the GCD drought regime")
        pens.append("service-area overlap only: no will-serve letter, capacity or line-extension cost on record")
        conf = 0.6
        evid += [_ccn_ev("water", parcel.water_ccn_name, "PUC CCN service-area map",
                         where if two and share is not None else f"{where} inside"),
                 ev("confirmed service (will-serve letter)", None, "unknown", "", "no deduction; confidence 0.6"),
                 ev("utility capacity for new connections", None, "unknown", "", "no deduction; confidence 0.6"),
                 ev("line-extension distance and cost", None, "unknown", "", "not in the score")]
        return SubScore("water", s, drivers, pens, conf, evid)
    if parcel.water_ccn_name and parcel.water_ccn_share is not None:
        two = len(holders(parcel.water_ccn_name)) > 1
        evid.append(_ccn_ev("water", parcel.water_ccn_name, "PUC CCN service-area map",
                            f"{'certificated areas cover' if two else 'covers'} {parcel.water_ccn_share:.0%} of the "
                            "polygon — under half, so the tract is scored on wells"))
        pens.append(f"{holders_said(parcel.water_ccn_name)} CCN{'s, which overlap here, cover' if two else ' covers'} "
                    f"only {parcel.water_ccn_share:.0%} of the parcel{' together' if two else ''} — scored as well "
                    "water")

    if unnamed:
        pens.append(f"{', '.join(unnamed)}: at the parcel on TCEQ's district layer, not named in the county record — "
                    "rules and drought stage not read")
    if layer:
        pens.append(f"{', '.join(layer)}: on TCEQ's district layer, not named in the county record — "
                    "rules and drought stage not read")
        evid.append(ev("groundwater district", ", ".join(layer), "measured",
                       "TCEQ's district layer (gcd_counties.json)",
                       "the county record names none; scored as districts not read"))
    if not has_district:
        # Williamson case. Do NOT reward the absence of a drought stage.
        s = 45.0
        pens.append("NO GCD — unmanaged and unmeasured, not abundant")
        conf = 0.45
        stress = county.get("aquifer_stress_indicators")
        if stress:
            s -= 15.0
            pens.append("documented aquifer stress indicators present")
        if county.get("engine_warning", {}).get("id") == "NO_GCD_IS_NOT_WATER_AVAILABILITY":
            pens.append("explicit engine warning: do not score regulatory silence as availability")
        s -= _management_area(county, parcel, pens)
        # Physical evidence is the ONLY thing that should move this case, and it is
        # exactly what drillers' reports provide. Regulatory silence still earns
        # nothing; actual completed supply wells nearby earn a little.
        s, conf = _apply_well_evidence(parcel, s, conf, drivers, pens, no_district=True)
        evid += _well_evidence(parcel)
        evid.append(ev("groundwater district", None, "measured",
                       "TCEQ's district layer at the parcel's centre: none" if here is not None
                       else "county spec" if layer is None else "TCEQ's district layer (gcd_counties.json): none",
                       "none — scored at 45, not rewarded"))
        return SubScore("water", clamp(s), drivers, pens, conf, evid)

    # A reading past its TTL is not a reading (the moratorium gate's words), but losing sight of a district must
    # never raise its score: one last seen refusing permits is not the same unknown as one never read. Such a
    # reading is scored both ways, as last read and as never read, and the parcel takes the lower score at the
    # lower confidence. Its lines say when it was read.
    # Where the parcel's own districts are not known, each district the record names weighs in the missing-data
    # share by its area in the county, not one vote each: the EAA's 17 km² of Atascosa is not half of what a parcel
    # there may lie under. A district at a known parcel covers it, so there each keeps one vote, as do the layer's
    # districts of a county whose record names none.
    weights = _area_weights(str(county.get("name") or ""), gcds) if (here is None and not layer) else None
    s_read, conf_read, d_read, p_read, e_read = _district_readings(gcds, s, conf, as_unread=False, weights=weights)
    past = _readings_past_ttl(gcds)
    if past:
        s_un, conf_un, d_un, p_un, e_un = _district_readings(gcds, s, conf, as_unread=True, weights=weights)
        names = ", ".join(past)
        if s_un <= s_read:
            d_read, p_read, e_read = d_un, p_un, e_un
            p_read.append(f"{names}: reading past its TTL — scored as never read, no higher than as last read")
        else:
            p_read.append(f"{names}: reading past its TTL — scored as last read, lower than as never read, its "
                          "confidence capped as for a district never read")
            for name, prov in past.items():
                e_read.append(ev(f"{name} live reading", None, "unknown", "district announcements (past its TTL)",
                                 f"{_last_read(prov)}: scored as last read, lower than as never read, at "
                                 f"confidence ≤ {min(conf_read, conf_un):.2f}"))
        s_read, conf_read = min(s_read, s_un), min(conf_read, conf_un)
    s, conf = s_read, conf_read
    drivers += d_read
    pens += p_read
    evid += e_read

    s -= _management_area(county, parcel, pens)

    # Drillers'-report evidence applies here too, but a moratorium has already
    # driven s to 5.0 and must stay dominant: no number of neighbouring wells
    # makes a permit issue. Skip the uplift when a district is refusing permits.
    if s > 10.0:
        s, conf = _apply_well_evidence(parcel, s, conf, drivers, pens, no_district=False)
    evid += _well_evidence(parcel)

    return SubScore("water", clamp(s), drivers, pens, conf, evid)


def _management_area(county: dict, parcel: Parcel, pens: list) -> float:
    """The points a Priority Groundwater Management Area takes, told in `pens`: the county-wide flag or the parcel's
    own answer, once, whichever says so. It is TCEQ's finding that the area has or will have critical groundwater
    problems, so it counts beside a district's readings and where no district is (until 2026-12-30 not there)."""
    if not (county.get("pgma_status") or parcel.in_pgma):
        return 0.0
    pens.append("inside a designated Priority Groundwater Management Area")
    return 12.0


def _well_evidence(parcel: Parcel) -> list:
    """What the drillers' reports say, at the level they say it: a well of record
    shows groundwater was reached there once; nearby counts and depths are
    context. None of it is a yield test, a permit or capacity for a subdivision."""
    out = []
    if parcel.existing_well:
        out.append(ev("supply well of record inside the parcel", True, "measured", "TWDB drillers' reports (2001 on)",
                      "+12: groundwater was reached here once — not a yield test or a permit for many lots"))
    else:
        out.append(ev("supply well of record inside the parcel", None, "unknown", "TWDB drillers' reports (2001 on)",
                      "no change: reports begin 2001, so none on record is not none drilled"))
    out.append(ev("completed supply wells within ~1 mile", parcel.area_supply_well_count,
                  "measured" if parcel.area_supply_well_count is not None else "unknown", "TWDB drillers' reports",
                  "" if parcel.area_supply_well_count is not None else "no change"))
    out.append(ev("median depth of those wells, ft", parcel.area_well_median_depth_ft,
                  "measured" if parcel.area_well_median_depth_ft is not None else "unknown", "TWDB drillers' reports",
                  "" if parcel.area_well_median_depth_ft is not None else "no change"))
    return out


def score_physical(county: dict, parcel: Parcel) -> SubScore:
    s, conf, drivers, pens = 70.0, 1.0, [], []
    evid: list = []
    usable = parcel.gross_acres * (1.0 - parcel.sfha_fraction)
    if not parcel.flood_measured:
        # Outside FEMA's mapped panels: 0.0 is the default, not a measurement.
        conf = attenuate(conf, 0.85)
        pens.append("floodplain not mapped by FEMA here — unknown; no deduction")
        evid.append(ev("1% floodplain share", None, "unknown", "FEMA NFHL (no panel)", "no deduction; confidence ×0.85"))
    elif parcel.sfha_fraction > 0.30:
        s -= 25; pens.append(f"{parcel.sfha_fraction:.0%} floodplain")
    elif parcel.sfha_fraction > 0.10:
        s -= 10; pens.append(f"{parcel.sfha_fraction:.0%} floodplain")
    else:
        drivers.append(f"{parcel.sfha_fraction:.0%} in the 1% floodplain (FEMA)")
    if parcel.flood_measured:
        evid.append(ev("1% floodplain share", round(parcel.sfha_fraction, 3), "measured", "FEMA NFHL clipped to the polygon"))
    if parcel.floodway_fraction is not None:
        evid.append(ev("regulatory floodway share", round(parcel.floodway_fraction, 3), "measured", "FEMA NFHL"))

    # UNMEASURED IS NOT ZERO. road_frontage_ft defaulted to 0.0, so every parcel
    # the frontage pass had not reached took this 20-point penalty as though it
    # had been measured and found landlocked — on a field frontage_bulk
    # deliberately leaves ABSENT because it cannot tell a landlocked tract from
    # a street TxDOT does not carry.
    if parcel.road_frontage_ft is None:
        conf = attenuate(conf, 0.85)
        pens.append("road frontage not measured — no platting-trigger deduction "
                    "applied either way")
        evid.append(ev("road frontage, ft", None, "unknown", "", "no deduction either way; confidence ×0.85"))
    else:
        evid.append(ev("road frontage, ft", round(parcel.road_frontage_ft), "measured",
                       "parcel boundary beside a mapped public road"))
    if parcel.road_frontage_ft is None:
        pass
    elif parcel.road_frontage_ft >= 500:
        s += 8; drivers.append(f"{parcel.road_frontage_ft:.0f} ft road frontage")
    elif parcel.road_frontage_ft < 50:
        # The trigger is a county rule, so name the county rather than the one
        # this line was first written for.
        s -= 20
        pens.append(f"measured under 50 ft frontage — platting trigger in "
                    f"{county.get('name', 'this county')}")

    # Terrain. In the Hill Country this is the deduction that separates a buildable
    # tract from a scenic one you cannot cost-effectively develop.
    sl = parcel.avg_slope_pct
    how = parcel.slope_method or "3DEP"
    if sl is None:
        conf = attenuate(conf, 0.80)
        pens.append("slope not measured — terrain deduction not applied")
        evid.append(ev("mean slope inside the parcel, %", None, "unknown", "", "no deduction; confidence ×0.80"))
    else:
        evid.append(ev("mean slope inside the parcel, %", sl, "measured", how))
        if parcel.slope_over15_share is not None:
            evid.append(ev("share of the parcel steeper than 15%", parcel.slope_over15_share, "measured", how))
    if sl is None:
        pass
    elif sl > 25:
        s -= 22; usable *= 0.55
        pens.append(f"severe slope ~{sl:.0f}% ({how}) — heavy cut/fill, low net-developable")
    elif sl > 15:
        s -= 12; usable *= 0.72
        pens.append(f"steep slope ~{sl:.0f}% ({how})")
    elif sl > 8:
        s -= 5; usable *= 0.88
        pens.append(f"rolling terrain ~{sl:.0f}% ({how})")
    else:
        s += 3; drivers.append(f"gentle terrain ~{sl:.0f}% ({how})")

    # Water frontage. On the Highland Lakes this is the dominant value driver, and
    # the spec flags it (Burnet, Blanco) — model it as an explicit premium.
    wf = parcel.water_frontage_ft
    if wf is not None and wf > 0:
        if wf >= 200:
            s += 16; drivers.append(f"~{wf:.0f} ft water frontage — prime lakefront")
        elif wf >= 75:
            s += 10; drivers.append(f"~{wf:.0f} ft water frontage")
        else:
            s += 5; drivers.append(f"~{wf:.0f} ft water frontage (limited)")

    if usable >= 50:
        s += 5; drivers.append(f"{usable:.0f} usable acres")

    # Severed minerals. In Texas the mineral estate is dominant: an active lease
    # lets the lessee occupy the surface as reasonably necessary to produce, and
    # the surface owner cannot say no. That is a live constraint on a subdivision
    # plan, not a title footnote. Unknown lowers confidence rather than scoring.
    ml = parcel.mineral_lease_active
    if ml is None:
        conf = attenuate(conf, 0.85)
        pens.append("mineral lease status not known to this score")
        evid.append(ev("active mineral lease", None, "unknown", "", "no deduction; confidence ×0.85"))
    elif ml:
        s -= 14
        pens.append("active mineral lease — dominant estate may occupy the surface")
    else:
        drivers.append("no active mineral lease of record")

    # Wastewater. The septic rating is measured but carries no points here:
    # the cost model already prices every lot on an aerobic (engineered) OSSF,
    # which is what a "Very limited" rating requires, so deducting again would
    # count it twice. It is shown so a buyer sees it, with its scope.
    if parcel.septic_suitability:
        sp = parcel.septic_suitability
        (pens if sp.lower().startswith("very") else drivers).append(
            f"septic absorption '{sp}' (SSURGO, dominant soil at the centroid) — measured, not scored; "
            "lots are costed on an aerobic system")
        evid.append(ev("septic absorption-field rating", sp, "measured",
                       "USDA SSURGO dominant component of the map unit at the parcel's centroid — not the whole tract",
                       "not scored: the cost model already assumes an aerobic (engineered) OSSF on every lot"))
    else:
        evid.append(ev("septic absorption-field rating", None, "unknown", "", "not scored"))
    if parcel.sewer_ccn_name:
        evid.append(_ccn_ev("sewer", parcel.sewer_ccn_name, "PUC CCN map",
                            "not scored: no capacity or connection on record"))

    return SubScore("physical", clamp(s), drivers, pens, conf, evid)


def score_entitlement(county: dict, parcel: Parcel) -> SubScore:
    """Friction. High score = LOW friction.

    Only what sets one county or tract apart from another counts. The divisions that need no plat, the rules a filed
    project keeps, and the bar on asking for a preliminary plat are State law and the same everywhere
    (county_rules.yaml state_rules: county_platting_exemptions, vesting, development_plan_review). A county whose
    record happens to print them is no easier to build in than its neighbour, so they earn no points here."""
    s, drivers, pens = 65.0, [], []
    plat = county.get("platting", {}) or {}

    if (plat.get("amendment_in_progress") or {}).get("value"):
        s -= 18; pens.append("rules actively being rewritten")

    pp = county.get("public_process") or {}
    if pp.get("applicant_sponsored_public_meeting_required_if"):
        s -= 10; pens.append("mandatory applicant public meeting over threshold")
    if pp.get("precinct_commissioner_contact"):
        s -= 5; pens.append("pre-filing commissioner contact required")

    if parcel.over_edwards_recharge:
        s -= 12; pens.append("Edwards recharge zone — WPAP gate")

    from landcost import building_months
    term = building_months(county.get("fiscal_surety") or {})
    if term and term <= 12:
        s -= 8; pens.append(f"{term}-month construction clock on surety")

    return SubScore("entitlement", clamp(s), drivers, pens)


def _terrain_class(slope_pct: float | None) -> str:
    """landcost prices earthwork per terrain band; the DEM gives a percentage."""
    if slope_pct is None:
        return "rolling"                 # landcost's own default
    if slope_pct < 3.0:
        return "flat"
    if slope_pct < 8.0:
        return "rolling"
    if slope_pct < 15.0:
        return "hilly"
    return "steep"


def _pro_forma(county: dict, parcel: Parcel, lots: int) -> dict | None:
    """Run the real cost stack and lot-price test. None when it cannot answer.

    landcost and landfinance have modelled roads, wells, OSSF, soft costs, carry
    and a required-price-vs-evidence test all along — 629 lines of it — and
    nothing imported them. score_financial graded on lot density plus two county
    flags, which in Burnet is identical for every parcel, so `financial` was 75
    across the whole county: a third constant beside water and entitlement.
    """
    try:
        from landcost import SiteConditions
        from landfinance import analyse, DealTerms
    except ImportError:
        return None

    acres = parcel.gross_acres or 0.0
    if acres <= 0 or lots <= 0:
        return None

    # A REAL land basis is required. Land is the single largest line in the
    # stack, so substituting landfinance's flat corridor default is not a
    # widened band, it is a wrong number: at $7,911/ac the model priced Travis
    # land at roughly a fifth of reality and flipped its verdict from DOES NOT
    # PENCIL to PENCILS, lifting the county's exported scores 61.3-64.1 ->
    # 66.1-67.7. A pro forma whose biggest input is invented is not a pro forma.
    # Only Burnet carries assessed land values today; everywhere else this
    # correctly declines and score_financial falls back to the heuristic.
    if not parcel.land_value or acres <= 0:
        return None
    per_acre = parcel.land_value / acres
    if not (500.0 <= per_acre <= 250_000.0):    # obvious junk in either direction
        return None
    terms = DealTerms(land_price_per_acre=per_acre)

    site = SiteConditions(
        gross_acres=acres,
        lot_count=lots,
        terrain=_terrain_class(parcel.avg_slope_pct),
        aquifer=(county.get("primary_aquifers") or ["Trinity"])[0].split()[0],
        water_source=parcel.water_strategy,
        over_edwards_recharge=parcel.over_edwards_recharge,
    )
    try:
        return analyse(county, site, terms)
    except Exception:
        return None                              # never let the pro forma break scoring


# Where the financial sub-score starts when the pro forma CANNOT run for want of
# an assessed land value, replacing the 60.0 the normal path opens at.
#
# Anchored on the measured distribution rather than picked: across 2,257 Burnet
# parcels where the pro forma did produce a verdict, financial ran a median of
# 37.6 and a mean of 31.0 -- only 363 of 1,491 PENCIL, 599 need top of market and
# 529 do not pencil at all. The heuristic on those same parcels sat at 75.0.
#
# 25.0 plus the heuristic's own density credit lands a typical parcel near 40,
# just above the measured median, which is the right side of the line to err on:
# close enough to rank sensibly, low enough that "we could not test the
# economics" never outscores "we tested them and they work". Deliberately round
# rather than back-solved to Burnet's exact median, because this constant has to
# survive counties whose land is not priced like Burnet's.
FINANCIAL_NO_BASIS_BASE = 25.0


def score_financial(county: dict, parcel: Parcel, yb: dict) -> SubScore:
    """dsl-2. The development test on NET developable acres, in the lot product
    the county's price evidence is about, costed over its sell-out — or, where
    the sell-out rests on the model's unsourced absorption rate, not scored
    (None: the composite imputes FINANCIAL_NO_BASIS_BASE and widens the band)
    with every figure still shown. See landfinance.analyse_development."""
    s, drivers, pens, conf = 60.0, [], [], 1.0
    evid: list = []
    ul = yb.get("underwritable_lots")
    if ul == 0:                       # (until 2026-12-29 it took a rule of thumb's 48, over a one-lot tract's 25)
        pens.append("no new lot by right: the usable acres are under what the rule asks of one")
    old = county.get("_lapsed")       # (score_to_db.county_for sets the county's own lot rules aside then)
    if old:
        pens.append(("no lot count" if ul is None
                     else "the lots are counted by the groundwater district's minimum alone")
                    + f": the county's own rules were last read on {read_on(old)}, and lots are not counted by a "
                    f"reading older than {old.get('ttl_days', DEFAULT_TTL)} days")
    gross = parcel.gross_acres or 0.0
    if ul is not None and parcel.land_value and gross > 0:
        from landfinance import analyse_development
        from landspec import most_lots
        sf = min(max(parcel.sfha_fraction, 0.0), 1.0) if parcel.flood_measured else 0.0
        st = parcel.slope_over15_share
        st = min(max(st, 0.0), 1.0) if st is not None else None
        net = gross * (1.0 - sf) * (1.0 - (st or 0.0))
        evid.append(ev("gross acres", round(gross, 1), "measured", "parcel polygon / appraisal roll"))
        evid.append(ev("less 1% floodplain", round(gross * sf, 1) if parcel.flood_measured else None,
                       "measured" if parcel.flood_measured else "unknown", "FEMA NFHL",
                       "" if parcel.flood_measured else "not subtracted (unmapped)"))
        evid.append(ev("less ground over 15% slope", round(gross * (1 - sf) * st, 1) if st is not None else None,
                       "measured" if st is not None else "unknown", parcel.slope_method or "3DEP",
                       "" if st is not None else "not subtracted (unmeasured)"))
        evid.append(ev("net developable acres", round(net, 1), "estimated",
                       "gross × (1 − floodplain share) × (1 − share over 15%); wetlands, easements and corridors not subtracted"))
        a = analyse_development(county, gross_acres=gross, land_value=parcel.land_value, net_acres=net,
                                min_lot_ac=float(yb.get("min_buildable_lot_ac") or yb.get("state_floor_ac") or 1.0),
                                max_lots=lambda acres: most_lots(yb, acres),
                                terrain=_terrain_class(parcel.avg_slope_pct),
                                aquifer=(county.get("primary_aquifers") or ["Trinity"])[0].split()[0],
                                water_source=parcel.water_strategy, over_edwards_recharge=parcel.over_edwards_recharge)
        # The floor the count is worked with, which is not always the smallest lot: 40 acres on wells in Kendall make
        # four lots at one to ten acres, though each may be three, and this line said they were 40 ÷ 3.
        floor, least = yb.get("county_floor_ac") or 0.0, yb.get("min_buildable_lot_ac") or 0.0
        few = yb.get("small_plat")
        whose = (f"minimum tract of the {yb['floor_district']} for a new lot's well" if yb.get("floor_district")
                 else "county minimum" if least >= floor or few else "a lot that the county's rule counts by")
        evid.append(ev("legal lot ceiling (minimum lot size)", ul, "estimated",
                       f"usable acres ÷ the {floor:g} ac {whose}"
                       + (f" {yb['floor_place']}" if yb.get("floor_place") else "") + " — a ceiling, not a product"
                       + (f"; a plat of up to {few['most']} lots is held to {few['acres']:g} ac a lot" if few else
                          f"; a single lot may be {least:g} ac" if least < floor else "")
                       + (f"; the district asks {yb['floor_undrawn']}" if yb.get("floor_undrawn") else "")))
        for pr in a.get("products", []):
            if "lots" not in pr:
                evid.append(ev(f"{pr['product']} lot product", None, "assumed", "", pr.get("skipped", "")))
                continue
            evid.append(ev(f"{pr['lot_acres']:g}-acre lots after streets", pr["lots"], "estimated",
                           f"net acres less {pr['street_row_acres']:,} ac of {pr['row_width_ft']:.0f} ft right-of-way "
                           f"(cost model's centreline estimate), ÷ {pr['lot_acres']:g} ac"
                           + (f"; no more than the {pr['lots']:,} the rule lets a plat have"
                              if pr.get("capped") else "")))
            evid.append(ev(f"{pr['lot_acres']:g}-acre sell-out, months", pr["sellout_months"], "assumed",
                           a["absorption_source"] + f" × {pr['lots']:,} lot{'' if pr['lots'] == 1 else 's'}; "
                           f"{pr['phases_of_18_months']} phase{'' if pr['phases_of_18_months'] == 1 else 's'} of 18 "
                           "months"))
            evid.append(ev(f"{pr['lot_acres']:g}-acre required price vs asking-price band",
                           f"${pr['required_price']:,} vs ${pr['evidence_low']:,.0f}–${pr['evidence_high']:,.0f}",
                           "estimated", f"cost model (planning-level −20%/+35%), carry over the sell-out; band: {pr['evidence_note']}",
                           pr["verdict"].lower()))
        if a.get("score") is not None:
            ch = a["chosen"]
            drivers.append(f"{ch['verdict'].lower()}: {ch['lots']:,} {ch['lot_acres']:g}-acre lots need "
                           f"${ch['required_price']:,}/lot vs asking ${ch['evidence_low']:,.0f}-${ch['evidence_high']:,.0f}")
            return SubScore("financial", clamp(a["score"]), drivers, pens,
                            attenuate(conf, max(a.get("confidence") or 0.15, 0.15)), evid, a)
        why = a.get("why") or a.get("verdict")
        pens.append(f"not scored — {why}")
        evid.append(ev("financial verdict", a.get("verdict"), "unknown", "",
                       f"insufficiently supported: imputed at the no-evidence prior {FINANCIAL_NO_BASIS_BASE:.0f} "
                       "and the band widened"))
        return SubScore("financial", None, drivers, pens, 0.0, evid, a)

    if ul is not None and not parcel.land_value:
        # No land basis -> no economic verdict, only a yield heuristic. See
        # FINANCIAL_NO_BASIS_BASE for why it is anchored low and unconfident.
        s = FINANCIAL_NO_BASIS_BASE
        conf = attenuate(conf, 0.25)
        pens.append("no assessed land value — the pro forma cannot run without a "
                    "land basis, so this is a yield heuristic, not an economic verdict")
        evid.append(ev("assessed land value", None, "unknown", "", f"heuristic anchored at {FINANCIAL_NO_BASIS_BASE:.0f}"))

    if ul is None:
        # The same anchor as a missing land basis, for the same reason: with no
        # county minimum on file for this water source no lot count exists and the
        # pro forma cannot run, and the 60.0 the normal path opens at let "we
        # could not test the economics" outscore "we tested them" by five points.
        # Found on the statewide screen (2026-10-08): Travis's rules cover well
        # and groundwater-system lots only, so every Travis tract on a public
        # water CCN took 60 and led the state. No Burnet result moves (Burnet has
        # a minimum for every water source).
        s = FINANCIAL_NO_BASIS_BASE
        conf = 0.3
        if not old:
            pens.append("no underwritable lot count — county minimum unknown")
    else:
        density = ul / parcel.gross_acres if parcel.gross_acres else 0
        if density >= 0.5:
            s += 15; drivers.append(f"{density:.2f} lots/acre achievable")
        elif density >= 0.2:
            s += 5; drivers.append(f"{density:.2f} lots/acre")
        else:
            s -= 12; pens.append(f"only {density:.2f} lots/acre — large-lot economics")

    fees = county.get("fee_incentive_structure") or {}
    if fees.get("reduced_fees_if_covenants_qualify"):
        s += 8; drivers.append("fee reduction available for covenant package")

    if ((county.get("platting") or {}).get("water_availability_testing_requirement")
            and parcel.water_strategy != "public_water_ccn"):
        s -= 15; pens.append("test/monitor well program required pre-plat")

    return SubScore("financial", clamp(s), drivers, pens, conf, evid)


def score_location(county: dict, parcel: Parcel) -> SubScore:
    """Gravity accessibility over real job centers. See landlocation.py."""
    loc = getattr(parcel, "location", None)
    if loc is None:
        etj = county.get("etj_cities") or []
        s = 55.0 + (12 if len(etj) >= 8 else (-12 if len(etj) <= 2 else 0))
        return SubScore("location", clamp(s), [],
                        ["no coordinates supplied — falling back to municipality proxy"],
                        confidence=0.25)
    v, d, p, c = score_location_full(county, loc)
    minutes, routed = drive_minutes(county["name"], loc)
    letter = (loc.school_rating or "").strip().upper()
    evid = [ev("access to jobs, 0 to 100", round(base_score(gravity_accessibility(minutes)), 1) if minutes else None,
               "unknown" if not minutes else "measured" if len(routed) == len(minutes) else "estimated",
               f"workplace jobs of {len(JOB_CENTERS)} Texas places (LEHD LODES 2022) over the square of the drive")]
    evid.append(ev("the State's letter for the school district", letter, "measured", "TEA A-F ratings")
                if letter in SCHOOL_POINTS else
                ev("the State's letter for the school district", None, "unknown", "", "not counted; confidence ×0.78"))
    evid.append(ev("median value of the census tract's homes", loc.median_home_value, "measured", "Census ACS 5-year")
                if loc.median_home_value is not None else
                ev("median value of the census tract's homes", None, "unknown", "", "not counted; confidence ×0.92"))
    evid.append(ev("100/20 Mbps broadband at the parcel", loc.broadband_100_20_available, "measured", "FCC")
                if loc.broadband_100_20_available is not None else
                ev("100/20 Mbps broadband at the parcel", None, "unknown", "", "not counted; confidence ×0.88"))
    return SubScore("location", v, d, p, c, evid)


# ---------------------------------------------------------------------------
# ACQUISITION — the column that turns a filter into a pipeline.
#
# This scores LIKELIHOOD THE PARCEL BECOMES AVAILABLE, which is what separates
# this from a listing site with a filter. Most valuable land is not for sale;
# the question is which owners are closest to a transaction.
#
# CONDUCT NOTE, and it is load-bearing rather than decorative:
# several of the strongest signals here — probate, fractional heir ownership,
# tax delinquency — are markers of bereavement, family dislocation, or
# financial distress. They are real and they are public record, and ignoring
# them would be pretending. But a high score on those signals is NOT a green
# light to move fast. Texas heir property under Prop. Code ch. 23A is often
# held by families who do not know what they own or that they own it, and the
# industry's worst behaviour lives exactly here.
#
# So the sub-score returns a `conduct` band alongside the number. Parcels in
# the SENSITIVE band are routed to a separate queue that requires a named human
# owner, written approach standards, and a bar against unsolicited pressure
# tactics. The engine will not silently blend them into a ranked buy list.
# ---------------------------------------------------------------------------

SENSITIVE_SIGNALS = {"probate_filed", "heir_property_fractional",
                     "deceased_owner_of_record", "tax_delinquent_years"}


# What score_acquisition starts from before any evidence moves it: most land is
# not for sale. Named because two places need the same number -- the scorer, and
# the composite's prior for a parcel with no ownership data at all.
ACQUISITION_BASE = 25.0

# What acquisition is worth when the CAD has no owner of record at all.
#
# NOT the same as ACQUISITION_BASE, and the gap is the whole point. The base is
# where a parcel starts before evidence moves it; the typical parcel then loses
# ground from there (owner-occupied -8, ag exemption -6, recent purchase -12),
# so measured acquisition across Burnet runs a median of 17.0 and a mean of
# 20.3. Impute the base of 25 and a parcel we know nothing about still outscores
# the typical parcel we do know -- ignorance beats measurement, just by less.
#
# 15.0 sits below the measured distribution, and it is defensible on the merits
# rather than as curve-fitting: acquisition asks how GETTABLE a parcel is, and
# you cannot approach an owner whose name is not on record. Unclear title is
# already treated as friction here (heir_property_fractional,
# fractional_owner_count); no owner at all is the limiting case of that, not a
# neutral one.
ACQUISITION_NO_OWNER = 15.0

# A sub-score that cannot be computed is imputed at its no-evidence prior rather
# than having its weight redistributed across the sub-scores that DID compute.
#
# Redistribution silently rewards missing data. In Burnet, parcels with no owner
# name are 1.8% of the parcels that pass gates but were 33% of the top 400:
# dropping acquisition and re-weighting the remaining five over a mean in the
# 60s lifted exactly the parcels we know least about to the top of the list a
# buyer would be shown.
#
# The band still widens for a missing sub-score; imputing is not the same as
# knowing. What changes is that ignorance no longer outranks a measured
# disadvantage.
#
# Only acquisition can currently return None, so it is the only entry. A
# sub-score with no prior here still redistributes, which is correct for a
# dimension that is genuinely INAPPLICABLE rather than merely unmeasured -- but
# add the prior deliberately, do not let a new None fall through by accident.
UNSCORED_PRIOR = {"acquisition": ACQUISITION_NO_OWNER,
                  # dsl-2: a development test that cannot be supported (no price
                  # evidence for the product, or a sell-out resting on the
                  # unsourced absorption rate) is imputed where "we could not
                  # test the economics" already sits, never redistributed —
                  # redistribution would hand its 15% to the sub-scores we did
                  # measure and lift exactly the tracts we know least about.
                  "financial": FINANCIAL_NO_BASIS_BASE}


def score_acquisition(county: dict, parcel: Parcel) -> SubScore:
    o = parcel.ownership
    drivers: list[str] = []
    pens: list[str] = []
    sensitive: list[str] = []

    fields = ["tenure_years", "owner_occupied", "owner_out_of_state",
              "owner_is_entity", "tax_delinquent_years", "lien_count",
              "probate_filed", "heir_property_fractional", "ag_exempt",
              "listed_last_24mo", "listing_expired_unsold",
              "deceased_owner_of_record"]
    known = [f for f in fields if getattr(o, f) is not None]
    coverage = len(known) / len(fields)

    if coverage == 0:
        return SubScore("acquisition", None, [],
                        ["no ownership data wired for this parcel"], confidence=0.0)

    # Base: most land is not for sale. Start pessimistic and earn upward.
    s = ACQUISITION_BASE

    if o.tenure_years is not None:
        if o.tenure_years >= 30:
            s += 14; drivers.append(f"held {o.tenure_years:.0f}y — generational transition likely")
        elif o.tenure_years >= 15:
            s += 8;  drivers.append(f"held {o.tenure_years:.0f}y")
        elif o.tenure_years < 3:
            # Under half a year read "acquired 0y ago" (2026-12-15).
            ago = f"{o.tenure_years:.0f}y" if f"{o.tenure_years:.0f}" not in ("0", "-0") else "under a year"
            s -= 12; pens.append(f"acquired {ago} ago — unlikely to re-trade")

    # What the deduction is for: an owner who LIVES on the land and is attached
    # to it. The evidence held is an address match — the owner's mailing
    # address is the parcel's own — which is a proxy for occupancy, not a
    # homestead exemption (no exemption field is in the roll extract). An
    # entity cannot hold a residence homestead, so a ranch LLC mailed at its
    # own gate is an office address, not attachment, and takes no deduction.
    evid: list = []
    if o.owner_occupied is False:
        s += 10; drivers.append("absentee owner (mailing address is elsewhere)")
        evid.append(ev("owner mailed at the parcel address", False, "measured", "roll mailing vs situs address"))
    elif o.owner_occupied is True and o.owner_is_entity:
        drivers.append("entity owner mailed at the parcel — an office address, not a homestead; no deduction")
        evid.append(ev("owner mailed at the parcel address", True, "measured", "roll mailing vs situs address",
                       "entity owner: no occupancy deduction"))
    elif o.owner_occupied is True:
        s -= 8;  pens.append("owner mailed at the parcel address — likely occupied (an address match, "
                             "not a verified homestead exemption)")
        evid.append(ev("owner mailed at the parcel address", True, "measured", "roll mailing vs situs address",
                       "−8: a proxy for occupancy; homestead exemption not verified"))
    else:
        evid.append(ev("owner mailed at the parcel address", None, "unknown", "", "no change"))
    evid.append(ev("homestead exemption", None, "unknown", "not in the roll extract", "not used"))

    if o.owner_out_of_state:
        s += 9; drivers.append("out-of-state owner")

    if o.owner_is_entity:
        s += 5; drivers.append("entity owner — transacts on economics, not sentiment")

    if o.listing_expired_unsold:
        s += 16; drivers.append("expired unsold listing — proven intent to sell, no buyer")
    elif o.listed_last_24mo:
        s += 12; drivers.append("listed within 24 months")

    if o.lien_count:
        if o.lien_count >= 3:
            s += 6; pens.append(f"{o.lien_count} liens — check payoff clears at target price")
        else:
            drivers.append(f"{o.lien_count} lien(s)")

    if o.ag_exempt:
        s -= 6
        yrs = o.rollback_years_exposure
        pens.append("1-d-1 ag exemption — rollback tax deters conversion"
                    + (f" ({yrs}y exposure)" if yrs else ""))

    # --- sensitive signals ---------------------------------------------------
    if o.probate_filed:
        s += 15; sensitive.append("probate_filed")
        drivers.append("estate in administration")
    if o.deceased_owner_of_record:
        s += 10; sensitive.append("deceased_owner_of_record")
        drivers.append("deceased owner still of record")
    if o.heir_property_fractional:
        s += 12; sensitive.append("heir_property_fractional")
        n = o.fractional_owner_count
        drivers.append("fractional heir property"
                       + (f" — {n} co-owners" if n else ""))
        if n and n >= 5:
            pens.append(f"{n} co-owners — assembly risk, UPHPA ch. 23A applies")
    if o.tax_delinquent_years:
        s += min(14, 5 * o.tax_delinquent_years)
        sensitive.append("tax_delinquent_years")
        drivers.append(f"tax delinquent {o.tax_delinquent_years}y")

    conf = 0.25 + 0.75 * coverage
    if coverage < 0.5:
        pens.append(f"only {coverage:.0%} of ownership fields known — provisional")

    if o.tenure_years is not None:
        evid.append(ev("years since last transfer", round(o.tenure_years, 1), "measured", "roll / Regrid transfer date"))
    if o.owner_is_entity is not None:
        evid.append(ev("owner is an entity", o.owner_is_entity, "estimated", "owner-name keywords"))
    sub = SubScore("acquisition", clamp(s), drivers, pens, conf, evid)
    sub.conduct = "SENSITIVE" if sensitive else "STANDARD"      # type: ignore[attr-defined]
    sub.sensitive_signals = sensitive                            # type: ignore[attr-defined]
    return sub


CONDUCT_RULES = """\
SENSITIVE-band parcels are routed OUT of the ranked buy list and into a
separate queue. Requirements before any contact:
  - a named human owns the approach; no automated or templated outreach
  - written confirmation the owner understands what they hold and its value
  - no unsolicited pressure, no deadline manufacturing, no doorstep offers
  - heir property: confirm UPHPA ch. 23A rights are explained before any
    purchase of a fractional interest
  - tax delinquency: disclose redemption rights rather than relying on the
    owner's ignorance of them
This is not legal advice and does not substitute for counsel review."""


# ---------------------------------------------------------------- compose ----

def spec_confidence(county: dict) -> float:
    """Fraction of this county's provenance that is VERIFIED and fresh."""
    tot = ok = 0
    for _, prov in walk_provenance(county):
        tot += 1
        if prov.get("status") == "VERIFIED" and not is_stale(prov):
            ok += 1
    return (ok / tot) if tot else 0.0


def score(spec: dict, county: dict, parcel: Parcel, strategy: str) -> dict:
    weights = STRATEGIES[strategy]
    yb = yield_bound(spec, county, parcel)

    subs = {
        "water":       score_water(county, parcel),
        "physical":    score_physical(county, parcel),
        "entitlement": score_entitlement(county, parcel),
        "financial":   score_financial(county, parcel, yb),
        "location":    score_location(county, parcel),
        "acquisition": score_acquisition(county, parcel),
    }

    # Weighted mean. A sub-score that could not be computed is imputed at its
    # no-evidence prior (see UNSCORED_PRIOR) and keeps its weight; only a
    # sub-score with no prior redistributes. Either way it stays in `missing`,
    # so the band widens and the record still says what was not known.
    num = den = 0.0
    missing = []
    imputed = []
    for k, sub in subs.items():
        v = sub.value
        if v is None:
            missing.append(k)
            v = UNSCORED_PRIOR.get(k)
            if v is None:
                continue                      # inapplicable -> redistribute
            imputed.append(k)
        num += v * weights[k]
        den += weights[k]
    point = (num / den) if den else None

    # Band width reflects both missing sub-scores and weak spec confidence.
    sc = spec_confidence(county)
    conf_pen = sum(weights[k] * (1 - s.confidence) for k, s in subs.items() if s.value is not None)
    missing_w = sum(weights[k] for k in missing)
    half_band = 0.0
    if point is not None:
        half_band = 100 * (0.5 * missing_w + 0.4 * conf_pen + 0.25 * (1 - sc))

    gates = run_gates(spec, county, parcel)
    blocked = [g for g in gates if not g.passed]

    unknowns = [dict(e, subscore=k) for k, sub in subs.items() for e in (sub.evidence or []) if e.get("status") == "unknown"]
    for k in imputed:
        unknowns.append(ev(f"{k} sub-score", None, "unknown", "", f"imputed at its no-evidence prior {UNSCORED_PRIOR[k]:.0f}; band widened"))
    return {
        "model_version": MODEL_VERSION,
        "county": county["name"],
        "strategy": strategy,
        "weights": dict(weights),
        "missing_data": unknowns,
        "band_formula": "score ± 100 × (0.5 × weight of imputed sub-scores + 0.4 × Σ weight × (1 − confidence) "
                        "+ 0.25 × (1 − county spec confidence)) — a heuristic uncertainty range: not a statistically calibrated confidence interval, and not a best/worst-case bound",
        "gates_passed": not blocked,
        "blocking_gates": [(g.gate_id, g.reason, g.curable) for g in blocked],
        "score": None if point is None else round(point, 1),
        "band": None if point is None else (round(clamp(point - half_band), 1),
                                            round(clamp(point + half_band), 1)),
        "spec_confidence": round(sc, 2),
        "missing_subscores": missing,
        # Which of those were scored at a prior rather than dropped. A reader
        # comparing two parcels deserves to know that one of these numbers was
        # assumed, not measured.
        "imputed_subscores": imputed,
        "subscores": subs,
        "yield": yb,
    }


def render(r: dict) -> None:
    head = f"{r['county']}  /  {r['strategy']}"
    print("\n" + head)
    print("-" * len(head))
    if not r["gates_passed"]:
        print("  GATED — not scoreable")
        for gid, reason, curable in r["blocking_gates"]:
            tag = "curable" if curable else "terminal"
            print(f"    XX {gid} ({tag}){' — ' + reason if reason else ''}")
        if r["score"] is None:
            return
        print("  provisional score shown for triage only:")
    band = r["band"]
    print(f"  SCORE {r['score']}   band [{band[0]} – {band[1]}]   "
          f"spec confidence {r['spec_confidence']}")
    for k, s in r["subscores"].items():
        v = "  n/a" if s.value is None else f"{s.value:5.1f}"
        print(f"    {k:<12}{v}   conf {s.confidence:.2f}")
        for d in s.drivers:
            print(f"        + {d}")
        for p in s.penalties:
            print(f"        - {p}")
    acq = r["subscores"]["acquisition"]
    conduct = getattr(acq, "conduct", None)
    if conduct == "SENSITIVE":
        sig = ", ".join(getattr(acq, "sensitive_signals", []))
        print(f"  ** CONDUCT: SENSITIVE ({sig}) — routed out of ranked buy list")
    y = r["yield"]
    print(f"  yield: ceiling {y['ceiling_lots']}  underwritable {y['underwritable_lots']}"
          f"  ({y['note']})")


def main(path="county_rules.yaml"):
    spec = load(path)
    parcel = Parcel(county="", gross_acres=40.0, water_strategy="individual_well",
                    over_trinity_or_edwards=True, road_frontage_ft=600.0,
                    sfha_fraction=0.08)

    print("=" * 70)
    print("SAME PARCEL, FOUR COUNTIES — 40 ac, individual well, over Trinity")
    print("=" * 70)
    for name in ("Comal", "Travis", "Hays", "Williamson"):
        c = next(x for x in spec["counties"] if x["name"] == name)
        p = Parcel(**{**parcel.__dict__, "county": name,
                      "over_edwards_recharge": name == "Comal"})
        render(score(spec, c, p, "develop_and_sell_lots"))

    print("\n" + "=" * 70)
    print("ACQUISITION SIGNAL — four owner profiles, same Comal parcel")
    print("=" * 70)
    c = next(x for x in spec["counties"] if x["name"] == "Comal")
    profiles = {
        "no data": Ownership(),
        "recent buyer, occupied": Ownership(tenure_years=2, owner_occupied=True,
            owner_out_of_state=False, owner_is_entity=False, tax_delinquent_years=0,
            lien_count=1, probate_filed=False, heir_property_fractional=False,
            ag_exempt=True, listed_last_24mo=False, listing_expired_unsold=False,
            deceased_owner_of_record=False),
        "absentee, expired listing": Ownership(tenure_years=22, owner_occupied=False,
            owner_out_of_state=True, owner_is_entity=False, tax_delinquent_years=0,
            lien_count=0, probate_filed=False, heir_property_fractional=False,
            ag_exempt=False, listed_last_24mo=True, listing_expired_unsold=True,
            deceased_owner_of_record=False),
        "heir property, delinquent": Ownership(tenure_years=41, owner_occupied=False,
            owner_out_of_state=True, owner_is_entity=False, tax_delinquent_years=3,
            lien_count=2, probate_filed=True, heir_property_fractional=True,
            fractional_owner_count=7, ag_exempt=False, listed_last_24mo=False,
            listing_expired_unsold=False, deceased_owner_of_record=True),
    }
    for label, own in profiles.items():
        p2 = Parcel(**{**parcel.__dict__, "county": "Comal",
                       "over_edwards_recharge": True, "ownership": own})
        r = score(spec, c, p2, "develop_and_sell_lots")
        a = r["subscores"]["acquisition"]
        av = "n/a" if a.value is None else f"{a.value:5.1f}"
        cond = getattr(a, "conduct", "-")
        b = r["band"]
        print(f"  {label:<28} acq {av}  conf {a.confidence:.2f}  "
              f"[{cond}]   overall {r['score']} [{b[0]}-{b[1]}]")

    print()
    print(CONDUCT_RULES)

    print("\n" + "=" * 70)
    print("SAME PARCEL, SAME COUNTY, FOUR STRATEGIES — Comal")
    print("=" * 70)
    c = next(x for x in spec["counties"] if x["name"] == "Comal")
    p = Parcel(**{**parcel.__dict__, "county": "Comal", "over_edwards_recharge": True})
    for strat in STRATEGIES:
        r = score(spec, c, p, strat)
        b = r["band"]
        print(f"  {strat:<24} {r['score']:>5}   band [{b[0]} – {b[1]}]")


if __name__ == "__main__":
    main()
