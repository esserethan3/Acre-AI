"""A district's own well register, or its monitoring network, around a point —
from data/water/district_well_registers.json.gz (build_district_well_registers.py),
read at render time from a centroid on the USGS groundwater line.

Three publications, each named for what it is: Middle Pecos GCD's register
(every well the District has on file, served by its own dashboard vendor); a
consultant-published SUBSET of Prairielands GCD's register (105 points, the
selection unstated — not the District's register and not a count of its
wells); and Kinney County GCD's monitoring network (static-level wells and
rain gauges in a view titled DRAFT — where readings are taken, not the
readings). Where a parcel sits within a mile of one, the line says how many
the publication places within that mile, what they are for, and the nearest
one's construction as filed.

WHAT IT IS NOT. A register says which wells and what for. It carries no
permitted volume and no pumping; a static level on a register row is a
figure filed at completion, not a measurement dated here; a count of wells
is not a capacity, a yield or an allocation; a monitoring point carries no
reading; and nothing here is water under this parcel.
"""
from __future__ import annotations

import functools
import os
import re
from collections import Counter
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_well_registers.json.gz")
MILE_KM = 1.609344
def short(district: str) -> str:
    return (district.replace("Drainage and Groundwater Conservation District", "DGCD").replace("Edwards Aquifer Conservation District", "EACD")
            .replace("Groundwater Conservation District", "GCD").replace("Underground Water Conservation District", "UWCD").replace(" No. 1", "").strip())


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    return packedrows.load(PATH, "wells", at=("lat", "lon")) or {}   # a row has a key only where a value was filed


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def within(lat, lon, radius_km: float = MILE_KM) -> list[tuple[float, dict]]:
    """(km, row) for every register row or monitoring point within the radius, nearest first."""
    d = _load()
    if not d or lat is None or lon is None:
        return []
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    wells = d.get("wells") or packedrows.Rows()
    if not wells:
        return []
    import numpy as np
    box, la, lo = radius_km / 100.0, wells.at["lat"], wells.at["lon"]
    ix = np.nonzero((abs(la - lat) <= box) & (abs(lo - lon) <= box))[0]    # a row without a place is nan: never within
    kms = pointgrid.distances_m(lat, lon, la[ix], lo[ix]) / 1000.0        # along the GRS80 ellipsoid (round 7, step 62)
    out = [(km, wells[i]) for km, i in zip(kms.tolist(), ix.tolist()) if km <= radius_km]
    out.sort(key=lambda t: t[0])
    return out


def _source_of(district: str, kind: str | None = None) -> dict:
    """The source record for a district (its monitoring-network source where kind is 'monitoring', else its register source)."""
    for src in (meta().get("sources") or {}).values():
        if src.get("district") != district:
            continue
        is_mon = "monitoring" in str(src.get("meaning") or "").lower() and "not a well register" in str(src.get("meaning") or "").lower() or "DRAFT" in str(src.get("publisher") or "")
        if (kind == "monitoring") == is_mon:
            return src
    return {}


def _own_publication(district: str) -> str | None:
    """Where the district publishes its register itself, the phrase for it (its own server, or its own ArcGIS Online account); None through a vendor host."""
    pub = str(_source_of(district).get("publisher") or "")
    if not pub.startswith("the District itself"):
        return None
    return "the well layers its own public map draws from its own server" if "server" in pub else "the PUBLIC-named well layer of its own web map, on its own ArcGIS Online account"


USE_CODES = {"d&s": "domestic and stock (the District's code D&S)", "public water supply (pws)": "public water supply"}


def _use_word(u) -> str:
    w = _low(u)
    return USE_CODES.get(w, w)


def rollup(district: str, scope: str, name: str, kind: str = "register") -> dict | None:
    """A district's roll-up for a county or aquifer — its register's by default; kind='monitoring' for its monitoring network's."""
    for r in _load().get("rollups") or []:
        if r["district"] == district and r["scope"] == scope and r["name"] == name and r.get("kind", "register") == kind:
            return r
    return None


_CASED = {"dewitt": "DeWitt", "mcculloch": "McCulloch", "mclennan": "McLennan", "mcmullen": "McMullen"}


def _county_name(name) -> str:
    """A register's county as the county boundaries name it: its own "De Witt" and "Mcculloch" are DeWitt and
    McCulloch, the four names title case does not give (2026-11-16)."""
    s = " ".join(str(name or "").split())
    return _CASED.get(re.sub(r"[^a-z]", "", s.lower())) or (s.title() if s in (s.upper(), s.lower()) else s)


def _low(s) -> str:
    s = str(s or "")
    return s if s.startswith("code ") else s.lower()


def _well_words(w: dict) -> str:
    bits = []
    if w.get("use"):
        bits.append(_use_word(w["use"]))
    elif w.get("monitoring_type"):
        bits.append(f"a{'n' if w['monitoring_type'][:1].lower() in 'aeiou' else ''} {w['monitoring_type'].lower()} monitoring point")
    if w.get("aquifer"):
        bits.append(w["aquifer"] if not str(w["aquifer"]).startswith("code ") else "aquifer " + w["aquifer"])
    if w.get("depth_ft"):
        bits.append(f"{w['depth_ft']:,.0f} ft deep")
    if w.get("static_level_ft"):
        bits.append(f"static level {w['static_level_ft']:,.0f} ft as filed")
    if w.get("casing_size_in"):
        bits.append(f"{w['casing_size_in']:g}-in casing")
    if w.get("exempt") in ("Yes", "No", "Exempt", "Nonexempt"):
        bits.append("exempt" if w["exempt"] in ("Yes", "Exempt") else "non-exempt")
    if w.get("permit_class"):
        pc = str(w["permit_class"])
        bits.append({"IPP Well": "an Individual Production Permit", "LPP Well": "a Limited Production Permit"}.get(pc, f"the District's class '{pc}'"))
    if w.get("permitting_district") and not str(w["permitting_district"]).startswith(("BSEACD", "Barton")):
        bits.append(f"permitted by {w['permitting_district']}")
    if w.get("permit_type"):
        pt = _low(w["permit_type"])
        bits.append(pt if "permit" in pt or pt in ("registered",) else f"{pt} permit")
    if w.get("status") and _low(w["status"]) not in ("unknown",):
        bits.append(f"filed {_low(w['status'])}")
    if w.get("state_well_number"):
        bits.append(f"state well {w['state_well_number']}")
    if w.get("completion_year") or w.get("application_year"):
        bits.append(f"{'completed' if w.get('completion_year') else 'applied for in'} {w.get('completion_year') or w.get('application_year')}")
    elif w.get("drilled_year"):
        bits.append(f"drilled {w['drilled_year']}")
    return ", ".join(bits) or "no use, aquifer or construction filed"


def clause(lat, lon) -> str:
    """'' where no register row or monitoring point lies within a mile."""
    near = within(lat, lon)
    if not near:
        return ""
    m = meta()
    read = m.get("retrieved") or "an undated read"
    # One sentence per publication present (a district's own register, a consultant's subset and a monitoring network are
    # three publications even where two name the same district), nearest publication first.
    order, groups = [], {}
    for km, w in near:
        key = (w["district"], "monitoring" if w.get("kind") in ("monitoring point", "rain gauge") else w.get("kind") or "registered well")
        if key not in groups:
            order.append(key)
            groups[key] = []
        groups[key].append((km, w))
    parts = []
    for key in order:
        d, kind = key
        rows = groups[key]
        sh = short(d)
        km, w = rows[0]
        mi = km * 0.621371
        wells = [x for _, x in rows if x.get("kind") != "rain gauge"]
        gauges = [x for _, x in rows if x.get("kind") == "rain gauge"]
        if kind == "monitoring":
            kinds = Counter(x.get("monitoring_type") or "untyped" for x in wells)
            kind_words = ", ".join(f"{n} {k.lower()}" for k, n in kinds.most_common(3))
            pub = str(_source_of(d, "monitoring").get("publisher") or "")
            where = ("the District's own monitor-site layer, drawn by the map its website embeds" if pub.startswith("the District itself")
                     else "a DRAFT view published by an ArcGIS Online account that is not the District's")
            s = (f"; {sh}'s monitoring network ({where}, read {read}) "
                 f"places {len(wells)} static-level {'point' if len(wells) == 1 else 'points'}"
                 + (f" ({kind_words})" if wells else "") + (f" and {len(gauges)} rain gauge{'s' if len(gauges) != 1 else ''}" if gauges else "")
                 + f" within 1 mi — nearest {mi:.2f} mi away ({_well_words(w)}); the network says where the District reads, and carries no reading here")
        else:
            uses = Counter(x.get("use") or "use not stated" for x in wells)
            use_words = ", ".join(f"{n} {_use_word(u)}" for u, n in uses.most_common(3))
            statuses = Counter(_low(x.get("status")) for x in wells if x.get("status") and _low(x.get("status")) not in ("unknown", "not set"))
            status_words = ("filed " + ", ".join(f"{n} {st}" for st, n in statuses.most_common(3))) if statuses else "no status filed"
            subset = kind == "registered well (consultant-published subset)"
            permitted = kind == "permitted well (active)"
            if subset:
                head = (f"; a consultant-published subset of {sh}'s register (105 points on ArcGIS Online whose selection the item does not state, "
                        f"read {read}) places {len(wells)} {'well' if len(wells) == 1 else 'wells'} within 1 mi")
            elif permitted:
                classes = Counter(str(x.get("permit_class") or "class not stated") for x in wells)
                class_words = ", ".join(f"{n} {'Individual Production Permit' if c == 'IPP Well' else 'Limited Production Permit' if c == 'LPP Well' else c.lower()}{'s' if n != 1 and c in ('IPP Well', 'LPP Well') else ''}"
                                        for c, n in classes.most_common(3))
                head = (f"; {sh}'s own file of ACTIVE PERMITTED wells (the daily export its well-data application publishes, read {read}) "
                        f"places {len(wells)} {'well' if len(wells) == 1 else 'wells'} holding a current permit within 1 mi ({class_words})")
            else:
                where = _own_publication(d) or "the public well layer it publishes through its dashboard vendor"
                head = f"; {sh}'s own well register ({where}, read {read}) places {len(wells)} {'well' if len(wells) == 1 else 'wells'} within 1 mi"
            s = head + f" — {use_words}; {status_words if not permitted else 'no status field on the file'} — nearest {mi:.2f} mi away ({_well_words(w)})"
            r = rollup(d, "county", w.get("county")) if w.get("county") and not subset else None
            if r and r["wells"] >= 10:
                top = list(r["by_use"].items())[:2]
                s += (f"; the {'file holds' if permitted else 'register holds'} {r['wells']:,} {'permitted ' if permitted else ''}wells across the whole of {_county_name(r['name'])} County, "
                      + " and ".join(f"{n:,} {'use not stated' if u in ('(not stated)', 'not stated') else _use_word(u)}" for u, n in top) + " among them"
                      + (f", median filed depth {r['median_depth_ft']:,.0f} ft over the {r['wells_with_depth']:,} with one" if r.get("median_depth_ft") else ""))
            if subset:
                s += " — not the District's register and not a count of its wells"
        parts.append(s)
    out = "".join(parts)
    if any(kind != "monitoring" for _, kind in order):
        out += (". A register says which wells and what for, never how much: it carries no permitted volume and no pumping, a filed static level is "
                "not a dated measurement, and a count of wells is not a capacity, a yield or an allocation")
        if any(kind == "permitted well (active)" for _, kind in order):
            out += "; a permit's class says under which of the District's rules the well was permitted, never its volume"
    return out
