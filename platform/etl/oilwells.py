"""The oil and gas wells around a parcel, well by well — read at render time from data/oil/wells/ (build_oil_wells.py) and
said on the `oil_wells` site line.

    wells   data/oil/wells/<county code>.json.gz: every well bore of RRC's Full Wellbore file with a position — its
            depth, completion dates, perforations, casing, formation tops and field; its production since 1993 from
            the Production Data Query dump (the well's own where its lease holds it alone, or every other bore on
            its lease was plugged before the lease's first month on file with production; else the lease's, said so);
            whether it is horizontal, its lateral, its FracFocus design (proppant pounds and type, mesh, base water,
            fluid system, per foot of lateral) and its parent or child class; and its latest W-10/G-10 test's water,
            oil (a gas well's condensate) and gas, each a day, and its water to its oil (an oil well) or gas (a gas well)
    meta    data/oil/wells.meta.json: the sources and their dates, and each county code's box, so only the counties a
            ring can reach are read

The line reports the well bores within 2 mi of the centroid: how many, how many horizontal, producing in the last
twelve months reported, and plugged; of those not plugged, how many carry RRC's H-15 reports and the status each one's
most current report gives, in the guide's words, with the nearest delinquent (h15_phrase, 2026-11-13); the formations
their filings top most often, at the median depth; the parent and child classes of the horizontals; then the nearest
well bore and the nearest horizontal (with the formation it landed in, oildesign.landing_of), each with its API number,
distance, total depth, play, completion, production, casing, frac design and latest test.

WHAT IT IS NOT. A title, lease or royalty record, a reserve estimate or a forecast: what each well's filings and
disclosures say, as filed. A lease's production is the lease's, never split among its wells. Water to date is a rough
figure (the latest test's water/oil ratio times the oil to date), never a measurement: Texas does not report produced
water monthly. No operator or lease name or number is held.
"""
from __future__ import annotations

import functools
import json
import math
import os
import statistics as st
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DIR = os.path.join(ROOT, "data", "oil", "wells")
META = os.path.join(ROOT, "data", "oil", "wells.meta.json")
MILE_M = 1609.344
RADIUS_MI = 2.0
TOP_FORMATIONS = 3
# WB-H15-STATUS: "This is a flag used to indicate the status of the 25+ year old inactive wellbore relative to H-15 test
# requirements." in RRC's guide to the Full Wellbore file (wba091), each value in the guide's own words and order; the
# oil dossier says them too, and kept them itself until 2026-11-13.
H15_STATUS = {"A": "H15 filed was APPROVED", "C": "Wellbore status has changed and bore is now COMPLIANT",
              "D": "H15 is DELINQUENT", "N": "H15 was filed but not APPROVED", "P": "H15 APPROVAL is PENDING",
              "W": "A W3A plugging extension was filed for the wellbore", "U": "UIC H5 Violation",
              "E": "H15 no test proj ext", "X": "Denied W1X application due to invalid H5 Test."}
H15_TEST = {"F": "fluid level test", "M": "mechanical integrity test"}
DELINQUENT = "D"


@functools.lru_cache(maxsize=1)
def meta() -> dict:
    if not os.path.exists(META):
        return {}
    with open(META, encoding="utf-8") as fh:
        return json.load(fh) or {}


@functools.lru_cache(maxsize=8)
def county(cc: str) -> packedrows.Rows:
    """The well bores of one API county code, in the order of their numbers, none where its store is absent. Eight are
    held at once, packed: a big oil county's file (Andrews, 26,097 well bores) holds 25 MB so, and about 100 MB as
    objects. A parcel's 3 mi rarely touches more than three. The wells round a place lie all over the file, so the
    blocks are small and not compressed."""
    p = os.path.join(DIR, f"{cc}.json.gz")
    d = packedrows.load(p, "wells", at=("lat", "lon"), plain=True) if os.path.exists(p) else {}
    return d.get("wells") or packedrows.Rows()


def reload() -> None:
    meta.cache_clear()
    county.cache_clear()


def within(lat, lon, radius_m: float = RADIUS_MI * MILE_M):
    """[(metres, well), ...] nearest first, for the well bores inside the radius; None without the store or a point."""
    m = meta()
    if not m:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    dlat = radius_m / pointgrid.M_PER_DEG_LAT_MIN
    dlon = radius_m / (111_320.0 * max(0.2, math.cos(math.radians(la))))
    out = []
    for cc, (s, w, n, e, _count) in (m.get("county_boxes") or {}).items():
        if la + dlat < s or la - dlat > n or lo + dlon < w or lo - dlon > e:
            continue
        ws = county(cc)
        ix = packedrows.close(ws, la, lo, dlat, dlon)
        if not ix:
            continue
        d = pointgrid.distances_m(la, lo, ws.at["lat"][ix], ws.at["lon"][ix]).tolist()
        out.extend((di, ws[i]) for di, i in zip(d, ix) if di < radius_m)
    out.sort(key=lambda t: (t[0], t[1]["api"]))
    return out


def _api(a: str) -> str:
    return f"42-{a[:3]}-{a[3:]}"


def _n(v) -> str:
    return f"{v:,.0f}"


def _mi(m: float) -> str:
    return f"{m / MILE_M:.1f} mi"


def _big(v: float, unit: str) -> str:
    if v >= 1e6:
        return f"{v / 1e6:.1f} million {unit}"
    return f"{v:,.0f} {unit}"


def producing(w: dict, since: str | None) -> bool:
    """On a lease or gas well that reported production in the last twelve months: its own, or the lease of several
    wells it reports on now (production.later_lease)."""
    p = w.get("production") or {}
    if not since:
        return False
    return any(x and x.get("last") and x["last"] >= since and sum(x.get("last12") or [0])
               for x in (p, p.get("later_lease")))


def _months_to(first: str, latest: str) -> int:
    return (int(latest[:4]) - int(first[:4])) * 12 + int(latest[5:7]) - int(first[5:7]) + 1


def first_year_months_phrase(p: dict) -> str:
    """What a first twelve months' figure must say of its months: nothing where all twelve are filed and produced (or
    the store is older than the count); else how many are filed, and how many of those produced. A month not filed is
    not a zero, and a year with months shut in is not twelve months of output."""
    y = p.get("y12")
    if not y or (y[0] >= 12 and y[1] >= 12):
        return ""
    if y[0] < 12:
        return f", {y[0]} of them filed" + (f" and production in {y[1]}" if y[1] < y[0] else "")
    return f", production in {y[1]} of them"


def production_phrase(w: dict) -> str | None:
    p = w.get("production")
    if not p:
        return None
    latest = (meta().get("production") or {}).get("latest_month")
    o, g, c, h = p.get("cum") or [0, 0, 0, 0]
    # A record that sums more than one lease of several wells (production.leases) is those leases' total and is said
    # as that: N in its "lease of N wells" is the largest lease's count, not the count behind the whole figure.
    gone = p.get("others_plugged_before_first") if p["basis"] == "well" else None
    if gone:                    # its own by the plugging of its lease's other bores (others_plugged_before_first)
        many = (p.get("leases") or 1) > 1
        basis = ("the well's own: " + (f"the {gone} other well bores" if gone != 1 else "the other well bore")
                 + (" on file for its leases were each plugged before their lease's" if many and gone != 1 else
                    " on file for its leases was plugged before its lease's" if many else
                    f" on file for its lease {'were' if gone != 1 else 'was'} plugged before the lease's")
                 + " first month on file with production")
    elif p["basis"] == "well":
        basis = "the well's own"
    elif (p.get("leases") or 1) > 1:
        basis = (f"the total of the {p['leases']} leases its filings name (the largest a {p['basis']}), not split "
                 "among their wells")
    else:
        basis = f"its lease's ({p['basis']}), not split among them"
    start = (meta().get("production") or {}).get("first_month") or "1993-01"
    since = f"{p['first']} (where RRC's production data begins)" if p["first"] <= start else p["first"]
    parts = [f"{_n(o + c)} bbl of oil and condensate and {_n(g + h)} mcf of gas from {since} to {p['last']}, {basis}"]
    # a well's first twelve months are its own only where its production began after RRC's data did: one producing in
    # the data's first month began before it, and its first twelve months on file are not its first twelve months
    if p.get("m12") and p["basis"] == "well" and latest and _months_to(p["first"], latest) >= 12 and p["first"] > start:
        mo, mg, mc, mh = p["m12"]
        parts.append(f"its first 12 months {_n(mo + mc)} bbl and {_n(mg + mh)} mcf{first_year_months_phrase(p)}")
    l12 = p.get("last12") or [0, 0]
    if sum(l12):
        parts.append(f"the last 12 months reported {_n(l12[0])} bbl and {_n(l12[1])} mcf")
    ll = p.get("later_lease")
    if ll:
        if (ll.get("leases") or 1) > 1:
            s = (f"since then it reports on {ll['leases']} leases of several wells (the largest of {ll['wells']}), "
                 f"through {ll['last']}, the leases' not split among their wells")
            whose = "the leases' last 12 months together"
        else:
            s = f"since then it reports on a lease of {ll['wells']} wells, through {ll['last']}, the lease's not split among them"
            whose = "the lease's last 12 months"
        if sum(ll.get("last12") or [0, 0]):
            s += f": {whose} {_n(ll['last12'][0])} bbl and {_n(ll['last12'][1])} mcf"
        parts.append(s)
    of = p.get("own_from")
    if of:                      # a lease of several it is the one bore left on from a month (build_oil_wells' own_from)
        oo, og, oc, oh = of.get("cum") or [0, 0, 0, 0]
        n, many = of.get("others") or 0, (of.get("leases") or 1) > 1
        if p["basis"] == "well":
            whose = ("the months of the " + (f"{of['leases']} leases of several" if many else "lease of several")
                     + " it also reports on")
        elif (p.get("leases") or 1) > (of.get("leases") or 1):     # the record sums more leases than these
            whose = (f"the months of {of['leases']} of those leases" if many else "the months of one of those leases")
        else:
            whose = "the leases' months" if many else "the lease's months"
        s = (f"from {of['from']} {whose} are the "
             "well's own, " + (f"the {n} other well bores on file for {'them' if many else 'it'}" if n != 1
                               else f"the other well bore on file for {'them' if many else 'it'}")
             + f" plugged by then: {_n(oo + oc)} bbl of oil and condensate and {_n(og + oh)} mcf of gas")
        if sum(of.get("last12") or [0, 0]):
            s += f", the last 12 months reported {_n(of['last12'][0])} bbl and {_n(of['last12'][1])} mcf"
        parts.append(s)
    return "; ".join(parts)


def casing_phrase(w: dict) -> str | None:
    cs = [c for c in (w.get("casing") or []) if c[0] and c[2]]
    if not cs:
        return None
    cs.sort(key=lambda c: c[2])
    return ", ".join(f"{c[0]:g} in to {_n(c[2])} ft" for c in cs[:5])


def frac_phrase(w: dict) -> str | None:
    f = w.get("frac")
    if not f:
        return None
    bits = []
    if f.get("proppant_lb"):
        b = f"{_big(f['proppant_lb'], 'lb')} of proppant" + (" (estimated from its share of the job)" if f.get("proppant_method") == "estimated" else "")
        if w.get("proppant_lb_per_ft"):
            b += f", {_n(w['proppant_lb_per_ft'])} lb/ft"
        types = [t for t in (f.get("proppant_types") or []) if t != "unknown"]
        if types:
            b += f" ({', '.join(types)}" + (f"; {' and '.join(f.get('mesh'))} mesh" if f.get("mesh") else "") + ")"
        bits.append(b)
    if f.get("water_gal"):
        b = f"{_big(f['water_gal'], 'gal')} of base water"
        if w.get("fluid_bbl_per_ft"):
            b += f", {w['fluid_bbl_per_ft']:.0f} bbl/ft"
        bits.append(b)
    if f.get("fluid") and f["fluid"] != "unknown":
        bits.append(f["fluid"])
    when = f.get("end") or f.get("start")
    return (f"frac ({'FracFocus, ' + when if when else 'FracFocus'}): " + ", ".join(bits)) if bits else None


def pc_phrase(w: dict) -> str | None:
    pc = w.get("parent_child")
    if not pc:
        return None
    if pc["class"] == "child":
        return (f"a child well: an offset {_n(pc['nearest_earlier_ft'])} ft away began producing "
                f"{pc['months_after_earlier']} months before it ({pc['offsets']} offsets in all)")
    if pc["class"] == "parent":
        return f"a parent well: {pc['later']} offset{'s' if pc['later'] != 1 else ''} came on six months or more after it"
    if pc["class"] == "co-developed":
        return f"co-developed with {pc['offsets']} offset{'s' if pc['offsets'] != 1 else ''} begun within six months of it"
    return "no offset lateral within a quarter mile in its zone"


def test_phrase(w: dict) -> str | None:
    t = w.get("test")
    if not t or t.get("water_bpd") is None or not any(t.get(k) for k in ("water_bpd", "oil_bpd", "gas_mcfd")):
        return None
    gas = f"{_n(t['gas_mcfd'])} mcf/d of gas" if t.get("gas_mcfd") is not None else None
    if t.get("form") == "G-10" and t.get("gas_mcfd") and not t.get("water_bpd") and not t.get("oil_bpd"):
        return f"latest test (G-10, {t['date']}): {gas}, no condensate or water reported"
    oil = t.get("oil_bpd")      # a figure the test did not report is left out, where it printed 0.0
    if t.get("form") == "G-10":                 # the form's own columns: a gas well reports its gas and condensate
        made = [x for x in (gas, None if oil is None else f"{oil:,.1f} bbl/d of condensate") if x]
        ratio = (f" ({t['water_gas_ratio']:,.0f} bbl of water a million cubic feet)"
                 if t.get("water_gas_ratio") is not None else "")
        basis = "its water/gas ratio"
    else:
        made = [x for x in (None if oil is None else f"{oil:,.1f} bbl/d of oil", gas) if x]
        ratio = (f" ({t['water_oil_ratio']:,.1f} bbl of water a barrel of oil)"
                 if t.get("water_oil_ratio") is not None else "")
        basis = "its water/oil ratio"
    s = (f"latest test ({t['form']}, {t['date']}): {_n(t['water_bpd'])} bbl/d of water"
         + (" with " + " and ".join(made) if made else "") + ratio)
    if w.get("water_estimate_bbl"):
        s += f"; roughly {_big(w['water_estimate_bbl'], 'bbl')} of water to date at {basis} (an estimate, not a measurement)"
    of = (w.get("production") or {}).get("own_from") or {}
    if of.get("water_estimate_bbl"):
        s += (f"; roughly {_big(of['water_estimate_bbl'], 'bbl')} of water from {of['from']}, its own months, at "
              f"{basis} (an estimate, not a measurement)")
    return s


def landing(w: dict) -> str | None:
    """The formation a horizontal landed in (oildesign.landing_of), read from the well bores within its radius of the
    well."""
    import oildesign                                   # here, not above: oildesign reads this module's store
    if not w.get("horizontal"):
        return None
    near = within(w["lat"], w["lon"], oildesign.LANDING_RADIUS_M) or []
    play = w.get("play") or oildesign.play_of(None, w["lat"], w["lon"])
    return oildesign.landing_of(w, play, [(d, x) for d, x in near if x.get("forms") and x["api"] != w["api"]])


def describe_well(d: float, w: dict, landed: str | None = None) -> str:
    kind = "horizontal" if w.get("horizontal") else "vertical or directional"
    head = [f"API {_api(w['api'])} at {_mi(d)}, {kind}"]
    if w.get("td"):
        head.append(f"total depth {_n(w['td'])} ft" + (" (true vertical)" if w.get("horizontal") else ""))
    if w.get("lateral_ft"):
        head.append(f"lateral {_n(w['lateral_ft'])} ft")
    if landed:
        where = landed if landed.startswith(("below ", "above ")) else "in the " + landed
        head.append(f"landed {where} by the formation tops filed for it and around it")
    if w.get("play") and w["play"] != "other":
        head.append(f"in the {w['play']} play")
    when = w.get("compl") or w.get("w2g1") or w.get("orig_compl")
    if when:
        head.append(f"completed {when[:7]}")
    if w.get("plugged"):
        head.append("plugged")
    parts = [", ".join(head)]
    for ph in (production_phrase(w), casing_phrase(w) and f"casing {casing_phrase(w)}", frac_phrase(w), pc_phrase(w),
               test_phrase(w)):
        if ph:
            parts.append(ph)
    return "; ".join(parts)


def _filed(w: dict) -> bool:
    """A well bore whose filings say something: a depth, a completion, or production."""
    return bool(w.get("td") or w.get("compl") or w.get("w2g1") or w.get("production"))


def h15_phrase(near: list) -> str | None:
    """Of the well bores in `near` ((distance m, well), nearest first) not marked plugged, those that carry H-15
    reports: how many, the status each one's most current report gives, most often first, in the guide's words (a
    report with no status counted apart), and the nearest whose most current report is delinquent, with the date that
    status was assigned. None where none carries one."""
    held = [(d, w) for d, w in near if not w.get("plugged") and (w.get("h15") or {}).get("reports")]
    if not held:
        return None
    cur = [(d, w, (w["h15"].get("current") or {})) for d, w in held]
    c = Counter(str(h["status"]) for _d, _w, h in cur if h.get("status") in H15_STATUS)
    order = list(H15_STATUS)
    said = [f"{c[k]:,} \"{H15_STATUS[k]}\"" for k in sorted(c, key=lambda k: (-c[k], order.index(k)))]
    blank = len(cur) - sum(c.values())
    if blank:
        said.append(f"{blank:,} with no status on it")
    n = len(held)
    out = (f"{n:,} of the well bores not plugged carr{'ies' if n == 1 else 'y'} H-15 reports, whose status RRC's guide "
           "gives as that of \"the 25+ year old inactive wellbore relative to H-15 test requirements\"; by each one's "
           "most current report: " + ", ".join(said))
    dl = next(((d, w, h) for d, w, h in cur if h.get("status") == DELINQUENT), None)
    if dl:
        d, w, h = dl
        out += (f"; the nearest delinquent is API {_api(w['api'])} at {_mi(d)}"
                + (f", the status assigned {h['status_date']}" if h.get("status_date") else ""))
    return out


def clause(lat, lon) -> str | None:
    """The oil_wells line, or None without the store, a point or a well bore within 2 mi."""
    near = within(lat, lon)
    if not near:
        return None
    m = meta()
    since = (m.get("production") or {}).get("last12_from")
    wells = [w for _d, w in near]
    hz = [w for w in wells if w.get("horizontal")]
    prod = sum(1 for w in wells if producing(w, since))
    plugged = sum(1 for w in wells if w.get("plugged"))
    tops: dict = {}
    for w in wells:
        for nm, dp in w.get("forms") or []:
            if dp:
                tops.setdefault(nm, {})[w["api"]] = dp        # a formation counted once per well, at the top its newest filing gives
    common = sorted(tops.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:TOP_FORMATIONS]
    pcs = Counter((w.get("parent_child") or {}).get("class") for w in hz)
    src = m.get("sources") or {}
    head = (f"oil and gas wells within {RADIUS_MI:g} mi (RRC's Full Wellbore file of "
            f"{((src.get('wellbore') or {}).get('listed_modified') or '')[:10] or 'undated'}, production through "
            f"{(m.get('production') or {}).get('latest_month') or 'undated'}, FracFocus): {len(wells):,} well bores, "
            f"{len(hz):,} horizontal, {prod:,} on a lease or gas well reporting production in the last 12 months, "
            f"{plugged:,} plugged")
    parts = [head]
    h15 = h15_phrase(near)
    if h15:
        parts.append(h15)
    if common:
        parts.append("formations their filings top most often: " + ", ".join(
            f"{nm} (median {_n(st.median(v.values()))} ft, {len(v)} well{'' if len(v) == 1 else 's'})"
            for nm, v in common))
    if hz and any(pcs.get(k) for k in ("parent", "child", "co-developed", "standalone")):
        unc = len(hz) - sum(pcs.get(k, 0) for k in ("parent", "child", "co-developed", "standalone"))
        parts.append("the horizontals: " + ", ".join(f"{pcs[k]} {k}" for k in ("parent", "child", "co-developed", "standalone")
                                                     if pcs.get(k))
                     + (f", and {unc} not classed for want of a bottom location or a start on file" if unc else ""))
    filed = [(d, w) for d, w in near if _filed(w)] or near
    d0, w0 = filed[0]
    parts.append(("nearest with a completion on file: " if filed is not near else "nearest: ")
                 + describe_well(d0, w0, landing(w0)))
    if hz and not w0.get("horizontal"):
        dh, wh = next(((d, w) for d, w in filed if w.get("horizontal")), None) or next((d, w) for d, w in near if w.get("horizontal"))
        parts.append("nearest horizontal: " + describe_well(dh, wh, landing(wh)))
    return (" — ".join(parts) + " — what each well's RRC filings and FracFocus disclosures say, as filed: not a title, "
            "lease or royalty record, a reserve estimate or a forecast; a lease's production is the lease's, never split "
            "among its wells, and Texas reports no produced water monthly")
