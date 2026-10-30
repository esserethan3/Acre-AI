"""The disposal-site screen — the `swd_screen` site line: what review a new saltwater disposal well at this place would
meet under the Railroad Commission's 2025 Permian guidelines, read at render time.

    rules       data/water/rrc_swd_rules.yaml, hand-encoded from the Commission's notice of May 15, 2025 and its
                Permian Basin Disposal Well Review page, each value with the words it rests on
    district    the county's RRC district, from the Commission's own UIC records (uic_wells.json.gz's meta, built from
                each well's district code and its API county code); the guidelines reach Districts 7C, 8 and 8A only
    seismic     inside a Seismic Response Area and which ring (data/overlays/sra.geojson), what that area's response plan
                does (rrc_swd_rules.yaml's seismic_response_area_plans, quoted from each plan), and the earthquakes within
                25 km (data/water/seismicity.json.gz) — the guidelines send an application within 9.08 to 25 km of
                historical seismic events to seismic review
    disposal    what the disposal wells within 5 mi reported injecting (uic.py) — how heavily the formations around are
                already used, as reported, never spare capacity
    wellbores   the Commission's mapped bottom spots within the review's half mile and two miles, with whether each has a
                W-3 plugging record or casing on file (wellbores.py over rrc_wellbores.json.gz) — the documents the review
                reads, counted; whether a well penetrates the injection interval, or its cement is competent, is not
                answered

WHAT IT IS NOT. A screen says what an application would face, never whether a permit would be granted, what volume or
pressure it would carry, or that a site is suitable. Silent outside Districts 7C, 8 and 8A. Nothing is stamped.
"""
from __future__ import annotations

import functools
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import seismicity                                                          # noqa: E402
import uic                                                                 # noqa: E402
import wellbores                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RULES = os.path.join(ROOT, "data", "water", "rrc_swd_rules.yaml")


@functools.lru_cache(maxsize=1)
def rules() -> dict:
    if not os.path.exists(RULES):
        return {}
    import yaml
    with open(RULES, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def reload() -> None:
    rules.cache_clear()


def _rule(key: str) -> dict:
    return ((rules().get("rules") or {}).get(key)) or {}


def district_of(county) -> str | None:
    """The county's RRC district as the Commission's UIC records give it ('8', '7C', '8A' ...), or None."""
    c = re.sub(r"(?i)\s+county$", "", str(county or "").strip())
    if not c or c.upper() == "NONE":
        return None
    table = uic.meta().get("rrc_district_by_county") or {}
    k = re.sub(r"[^a-z]", "", c.lower())
    return next((d for n, d in table.items() if re.sub(r"[^a-z]", "", n.lower()) == k), None)


def split_of(county) -> dict:
    """{district: wells} where the county's UIC wells are filed under more than one district — the Commission files a
    well under its field's district, and fields cross county lines — or {}."""
    c = re.sub(r"(?i)\s+county$", "", str(county or "").strip())
    k = re.sub(r"[^a-z]", "", c.lower())
    table = uic.meta().get("rrc_district_split") or {}
    return next((v for n, v in table.items() if re.sub(r"[^a-z]", "", n.lower()) == k), {}) if k else {}


def _km(lat, lon, la, lo) -> float:
    import math
    p1, p2 = math.radians(lat), math.radians(la)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo - lon) / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def plan_text(area: str, lat, lon) -> str:
    """What the area's response plan does, in the plan's terms; '' for an area with no plan encoded."""
    plans = rules().get("seismic_response_area_plans") or {}
    pl = plans.get(area) or {}
    doc = (rules().get("documents") or {}).get(pl.get("document")) or {}
    when = doc.get("date") or "undated"
    if area == "Northern Culberson-Reeves" and pl:
        ev = ((pl.get("actionable_catalog") or {}).get("events")) or []
        near = min((_km(lat, lon, e[3], e[4]) for e in ev), default=None)
        sched = (pl.get("existing_shallow_schedule") or {}).get("value") or [[4.5, 10000], [9.08, 20000]]
        return (f"its response plan ({when}) has RRC staff approve no new deep disposal well administratively and weigh a "
                f"new shallow one within {sched[0][0]:g} km of the plan's {len(ev)} listed M3.5+ earthquakes under current "
                f"guidelines; existing shallow wells are held to {sched[0][1]:,} bbl/day within {sched[0][0]:g} km of one and "
                f"{sched[1][1]:,} within {sched[1][0]:g} km"
                + (f" — the centroid is {near:.1f} km from the nearest listed event" if near is not None else "")
                + "; a future M4.5 or more inside the area's 9 km boundary shuts the deep wells there in for 24 months")
    if area == "Stanton" and pl:
        return (f"its response plan ({when}) ended deep disposal within 2 km of the seismogenic fault it maps and capped deep "
                "wells at 10,000 and 20,000 bbl/day out to 4.54 and 9.08 km, and holds shallow wells inside it to 30,000 "
                "bbl/day or their permit, whichever is less — the fault is drawn only in the plan's figure, so which of its "
                "rings this place falls in is not placed here")
    if area == "Gardendale" and pl:
        return (f"its response plan (revised {when}) shut in all deep disposal in the area, and RRC lifted the shallow "
                "curtailment on August 4, 2023, so shallow wells may inject at their permitted rates")
    return ""


def clause(lat, lon, county=None) -> str | None:
    if lat is None or lon is None or not rules():
        return None
    dist = district_of(county)
    permian = [str(x).upper().lstrip("0") for x in (_rule("permian_districts").get("value") or [])]
    if not dist or dist.upper().lstrip("0") not in permian:
        return None
    eff = _rule("effective").get("value")
    bits = [f"the centroid lies in {str(county).strip()} County, RRC District {dist}, where every new or amended disposal-well "
            f"application has gone through the Permian Basin Disposal Well Review since {eff}"]
    # A county whose wells are filed partly outside the Permian districts: the review follows the well's district,
    # which is its field's, so a site near the line may fall under the other district.
    split = split_of(county)
    total = sum(split.values())
    outside = {d: n for d, n in split.items() if d.upper().lstrip("0") not in permian}
    if total and outside and sum(outside.values()) / total >= 0.05:
        bits.append("the Commission files " + ", ".join(f"{n:,} of the county's {total:,} UIC wells under District {d}"
                                                        for d, n in sorted(outside.items()))
                    + " — a well's district is its field's, so whether a site here falls under the Permian guidelines "
                    "depends on the field")
    areas = seismicity.areas_at(lat, lon)
    for a, rs in sorted((areas or {}).items()):
        pt = plan_text(a, lat, lon)
        bits.append(f"inside the {a} Seismic Response Area's {rs[0]['ring_km']:g} km ring, where the area's response plan "
                    "applies on top of the review" + (f": {pt}" if pt else " (its plan is not encoded here)"))
    s = seismicity.nearby(lat, lon)
    km = _rule("seismic_review_km").get("value") or [9.08, 25]
    if s and s["n"]:
        e = s["largest"][0] if s.get("largest") else None
        bits.append(f"{s['n']:,} earthquake{'s' if s['n'] != 1 else ''} located within 25 km"
                    + (f", the largest M{e['mag']:.1f} on {e['time'][:10]}" if e and e.get('mag') is not None else "")
                    + f" — the guidelines send \"applications within {km[0]:g} km to {km[1]:g} km of historical seismic events\" "
                    "to seismic review, which may limit permitted volumes")
    elif s is not None:
        bits.append("no earthquake located within 25 km in the catalogue held")
    d = uic.nearby(lat, lon)
    tt = uic.tests_near(lat, lon) if d and d["n"] else None
    if tt and tt["bhp_wells"]:
        g = [x[0] for x in tt["bhp"]]
        one = tt["bhp_wells"] == 1
        bits.append(f"the review scores a new well's daily volume from the reservoir pressure where it is: {tt['bhp_wells']:,} of the "
                    f"disposal wells within 5 mi {'has measured it' if one else 'have measured theirs'}, the latest at {uic._span(g)} — "
                    f"at {'that well' if one else 'those wells'}, not here")
    if d and d["n"]:
        rep = (f"{d['reporting']:,} reporting {d['bbl']:,.0f} bbl on Form H-10 for {uic.window_text()}" if d["reporting"]
               else f"none reporting on Form H-10 for {uic.window_text()}")
        bits.append(f"{d['n']:,} disposal well{'s' if d['n'] != 1 else ''} within 5 mi, {rep} — how heavily the formations around "
                    "are already used, as reported, not spare capacity")
    elif d is not None:
        bits.append("no disposal well within 5 mi in the Commission's UIC records")
    mi = _rule("area_of_review_half_mile").get("value_mi", 0.5)
    two = _rule("area_of_review_two_miles").get("value_mi", 2)
    r = wellbores.rings(lat, lon, mi, two)
    ring = "half" if mi == 0.5 else format(mi, "g")
    if r is None:
        bits.append(f"the {ring}-mile review of old wellbores (casing, cement and plugs for every penetration; an "
                    "undocumented well is not compliant) cannot be answered from what is held — the Commission's wellbore "
                    "records are not on this machine")
    else:
        i, o = r["inner"], r["outer"]
        bits.append(f"the {ring}-mile review reads casing, cement and plugs for every penetration and treats an undocumented "
                    f"well as not compliant: {i['n'] or 'no'} mapped bottom spot{'s' if i['n'] != 1 else ''} lie within it"
                    + (f" — {wellbores.records_text(i)}" if i["n"] else "")
                    + f"; the {two:g}-mile ring, which looks for unknown and orphaned wells, holds {o['n']:,}, of which "
                    f"{o['neither']:,} have no plugging or casing record in the digital files"
                    + (f" ({o['no_api']:,} mapped with no API number)" if o["no_api"] else "")
                    + " — whether any penetrates the injection interval, or its cement is competent, is not answered here")
    ceiling = _rule("msip_administrative_ceiling_psi_per_ft").get("value")
    return ("disposal-site screen: " + "; ".join(bits)
            + (f"; no surface-pressure gradient above {ceiling:.2f} psi/ft is granted administratively" if ceiling else "")
            + " (RRC notice to operators of May 15, 2025 and its Permian Basin Disposal Well Review page, encoded in "
            "rrc_swd_rules.yaml) — what an application here would face, never whether a permit would be granted, at what "
            "volume or pressure, or that the site is suitable")
