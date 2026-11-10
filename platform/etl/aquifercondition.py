"""What the TWDB observation wells in a county — and in the aquifer under this
parcel — have actually measured the water level doing.

This is a DIFFERENT SCALE from the groundwater evidence line, and that is why it
is a separate line. That one reports the nearest well within two miles: a single
well's depth, trend and chemistry, close enough to be about this tract. This one
reports every fitted well in the county, which is available where no well is
within two miles at all, and which no single well can tell you: whether the
aquifer under this county is going down, and whether its wells agree.

THE SIGN CONVENTION IS THE THING TO GET RIGHT. The measured quantity is DEPTH
BELOW LAND SURFACE. A positive change means the depth is GROWING, which means
the water level is FALLING. The line says "falling" and "rising" in words for
exactly that reason, because a reader who sees "+1.97 ft/yr" and thinks the
water is coming up has been misled by an honest number.

DEPTH, NOT WATER-LEVEL ELEVATION. The store carries elevation too and this line
never quotes it. Elevation is depth subtracted from a land-surface elevation
that is itself derived — over a million of the level rows carry land elevation
interpolated from a topographic map — so an elevation trend carries that
surface's error. Depth is what the tape measured. build_gw_levels_county.py
records the reasoning; this module only has to not undo it.

A MEDIAN WITHOUT AGREEMENT IS NOT A TREND. Where a county's wells disagree
about direction, the median describes the middle of a disagreement and nothing
more. The line says so instead of quoting the figure as a finding.

WHAT THIS IS NOT, and the line says it every time: measured observation-well
behaviour. Not a permitted amount, not a desired future condition, not a
modelled available yield, not recharge, and not a statement of what a new well
on this tract would produce or for how long.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATH = os.path.join(ROOT, "data", "water", "gw_levels_county.json")

# Buckets that are not aquifers and must never be matched to a parcel's mapped
# aquifer, however well their key happens to normalise.
NOT_AN_AQUIFER = {"other", "unassigned"}

# The county's wells must agree this well on direction before the median is
# quoted as a finding rather than as the middle of a disagreement.
AGREE_MIN = 0.6


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return (_load().get("meta") or {})


def _county(name):
    cs = _load().get("counties") or {}
    n = str(name or "").strip()
    if not n:
        return None
    if n in cs:
        return cs[n]
    n = n.replace(" County", "").strip()
    return cs.get(n)


def _aq_pick(rec: dict, aquifers) -> tuple[str, dict] | None:
    """The store's aquifer bucket matching the parcel's mapped aquifer, by the
    canonical keys mag.keys derives, never by name similarity."""
    if not aquifers:
        return None
    try:
        import mag
    except ImportError:
        return None
    want = {k for k in mag.keys(aquifers) if k not in NOT_AN_AQUIFER}
    if not want:
        return None
    best = None
    for name, a in (rec.get("aquifers") or {}).items():
        ks = {k for k in mag.keys(name) if k not in NOT_AN_AQUIFER}
        if not (ks & want):
            continue
        t = a.get("trend") or {}
        if best is None or (t.get("wells") or 0) > ((best[1].get("trend") or {}).get("wells") or 0):
            best = (name, a)
    return best


def _direction(v: float) -> str:
    return "falling" if v > 0 else ("rising" if v < 0 else "flat")


def _straddles_zero(t: dict) -> bool:
    """True where the MIDDLE HALF of the wells disagree about direction. This is
    the honest test, and a stricter one than the count of signs: a median of
    +0.15 ft/yr whose interquartile range runs -0.28 to +0.69 is not a county
    going down, it is a county whose wells do different things."""
    lo, hi = t.get("p25_ft_yr"), t.get("p75_ft_yr")
    return lo is not None and hi is not None and lo < 0 < hi


def _phrase(t: dict, where: str) -> str:
    """One fitted population in words: the median, the direction said out loud,
    the spread, and whether the wells agree enough for the median to mean
    anything."""
    v = t["median_depth_change_ft_yr"]
    n, fal, ris = t["wells"], t["wells_falling"], t["wells_rising"]
    agree = t.get("agree_with_median")
    # DIRECTION FIRST, because "+1.49 ft/yr" reads as more water to anyone who
    # has not been told the quantity is depth. Growing depth is a falling level.
    if v > 0:
        moved = f"the depth to water has GROWN by a median {v:.2f} ft/yr — the level is falling"
    elif v < 0:
        moved = f"the depth to water has SHRUNK by a median {abs(v):.2f} ft/yr — the level is rising"
    else:
        moved = "the median change in depth to water is zero — the level is flat"
    s = (f"{where}, {n} well{'s' if n != 1 else ''} with a fitted record show that {moved}, "
         f"with {fal} falling and {ris} rising")
    if t.get("p25_ft_yr") is not None and t.get("p75_ft_yr") is not None:
        s += f" (middle half {t['p25_ft_yr']:+.2f} to {t['p75_ft_yr']:+.2f} ft/yr)"
    weak = (agree is not None and agree < AGREE_MIN) or _straddles_zero(t)
    if weak:
        s += ("; the middle half of those wells straddle zero" if _straddles_zero(t)
              else f"; only {(agree or 0) * 100:.0f}% of them share the median's direction")
        s += ", so this is the middle of a disagreement rather than a trend"
    return s


def summary(county, aquifers=None) -> dict | None:
    rec = _county(county)
    if rec is None:
        return None
    pick = _aq_pick(rec, aquifers)
    out = {"county": str(county).replace(" County", "").strip(),
           "wells_inventoried": rec.get("wells_inventoried") or 0,
           "wells_with_level": rec.get("wells_with_level") or 0,
           "measurements": rec.get("measurements") or 0,
           "first_year": rec.get("first_year"), "last_year": rec.get("last_year"),
           "wells_measured_recently": rec.get("wells_measured_recently") or 0,
           "county_trend": rec.get("trend"),
           "aquifer_name": pick[0] if pick else None,
           "aquifer": pick[1] if pick else None}
    return out


def line(county, aquifers=None) -> str | None:
    s = summary(county, aquifers)
    if s is None:
        return None
    m = meta()
    w0, w1 = (m.get("window") or [None, None])
    src = (f"TWDB Groundwater Database water levels, {w0}–{w1}" if w0 else
           "TWDB Groundwater Database water levels")

    # NO MEASUREMENT IS NOT A FINDING: a county can hold inventoried wells and
    # not one publishable level, and that is an absence of public observation
    # rather than anything about the aquifer. This guard was written against
    # Parmer, which is no longer an example and never honestly was -- its levels
    # were being eaten by the GWDB reader's quotechar, not withheld by TWDB. No
    # Texas county reaches this branch today; it stays because the next refresh
    # can produce one, and because the alternative is quoting a trend from
    # nothing.
    if not s["wells_with_level"]:
        if not s["wells_inventoried"]:
            return None
        return (f"**Aquifer condition across {s['county']} County**: TWDB has {s['wells_inventoried']:,} "
                f"wells inventoried here and not one publishable water-level measurement among them, so "
                f"there is no measured record of what the level in this county has done. That is an "
                f"absence of public observation, not a finding about the aquifer ({src}).")

    parts = []
    aq, aqt = s["aquifer_name"], (s["aquifer"] or {}).get("trend")
    ct = s["county_trend"]
    lead = None
    if aqt and aqt.get("enough_wells"):
        lead = _phrase(aqt, f"in the {aq} mapped under this parcel")
    elif ct and ct.get("enough_wells"):
        lead = _phrase(ct, "across the county, in every aquifer together")
    if lead:
        parts.append(f"**Aquifer condition across {s['county']} County**: {lead}.")
        # Where the aquifer figure led, the county figure is the context for it.
        if aqt and aqt.get("enough_wells") and ct and ct.get("enough_wells") \
                and (ct.get("wells") or 0) > (aqt.get("wells") or 0):
            parts.append(f"Across every aquifer in the county together, {ct['wells']} wells give a median "
                         f"{abs(ct['median_depth_change_ft_yr']):.2f} ft/yr "
                         f"({_direction(ct['median_depth_change_ft_yr'])}).")
    else:
        n = (aqt or ct or {}).get("wells") or 0
        parts.append(
            f"**Aquifer condition across {s['county']} County**: {s['wells_with_level']:,} wells have a "
            f"publishable water level here and {s['measurements']:,} measurements run "
            f"{s['first_year']}–{s['last_year']}, but only {n} well{'s' if n != 1 else ''} hold enough "
            f"comparable history to fit a trend "
            f"(the rule is {m.get('min_years_for_a_well')} yearly readings spanning "
            f"{m.get('min_span_for_a_well')} years inside {w0}–{w1}), below the "
            f"{m.get('min_wells_for_a_published_median')} this quotes a median from. The record exists; "
            f"the trend does not.")

    parts.append(f"{s['wells_measured_recently']:,} of the county's wells were measured in the last "
                 f"{m.get('recent_means_within_years', 10)} years.")

    parts.append(
        "Each well is reduced to one annual median first, so a recorder logging hourly cannot outvote a "
        "well read once with a steel tape, and the county figure is the median of WELL slopes rather than "
        "a line through pooled readings. The quantity is DEPTH BELOW LAND SURFACE, not water-level "
        "elevation — elevation is derived from a land surface that is itself interpolated, and trending it "
        "would trend that error too.")
    parts.append(
        f"This is what TWDB's observation wells measured and nothing else: not a permitted amount, not a "
        f"desired future condition, not a modelled available yield, not recharge, and not what a new well "
        f"on this tract would produce or for how long ({src}).")
    return " ".join(parts)
