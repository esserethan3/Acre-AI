#!/usr/bin/env python3
"""
build_oil_wells — every oil and gas well bore in RRC's Full Wellbore file that has a position, with what the public
record says about it: how deep, in what formations, cased how, perforated where, how much it has produced, how it was
fractured, whether it is a parent or a child, and what its latest well test made in water:

    python3 platform/bulk/build_oil_wells.py --fetch     # the Production Data Query dump and the horizontal permits
    python3 platform/bulk/build_oil_wells.py             # build from the downloads held

    data/oil/wells/<county code>.json.gz   the well bores whose API number carries that county code, each a record
    data/oil/wells.meta.json               the sources, their dates, the counts, the layout and every rule below

WHAT IS READ. Five downloads, none of them committed (data/water/raw/, git-ignored), each read whole:
  - RRC's Full Wellbore file (dbf900.txt.gz, layout wba091; fetched by build_protection_depths.py --fetch): the well
    bore's surface location (WBNEWLOC, WGS84), total depth, completion dates, the current completion's perforations
    and liners, every casing string and formation top its filings record, its elevation, whether a directional
    survey or an inclination report is on file, its plugging records, its drilling permit numbers, its Rule 14(b)(2)
    extension, its H-15 reports, and its production keys;
  - RRC's Production Data Query dump (PDQ_DSV.zip): monthly production since January 1993 by oil lease and gas well,
    and the wells on each lease;
  - RRC's horizontal drilling permits (DAF318);
  - the FracFocus registry download (FracFocusCSV.zip, held for build_fracfocus.py), for each job's design;
  - and, from stores already built, each completion's latest W-10 or G-10 test (data/water/well_tests.json.gz) and
    RRC's bottom-hole spots (data/water/rrc_wellbores.json.gz).

PRODUCTION BASIS. Texas reports oil by lease and gas by gas well. A lease with one well on it, which is every gas well
and most allocation and production-sharing horizontals (each gets its own lease number), is that well's production:
basis "well". A lease with more wells on it is reported as the lease's, with its well count ("lease of N wells"), and is
never split among them. The dump starts in January 1993, so a well producing before then has its volumes since 1993.
Only a month RRC flags as filed is summed: a month not filed is not a zero, and a figure the dump holds for one is
left out (oil_sources.leases). A record with a first twelve months ("m12") says beside it how many of those months are
filed and how many produced ("y12"), so a reader can say a first year as the months it is.
A lease's wells are counted from two records together: the dump's completion table, which puts a well on the lease it
is on now, and the Full Wellbore file's filings, which name every lease a well bore has reported on. A lease another
bore reported on before is not one well's own, whatever the completion table says today. A lease of several whose
other bores were all plugged before its first month on file with production, by their own records (each marked
plugged, its latest date plugged before that month, and no filing of its after that date, which a re-entry would
make), is the one remaining bore's own: basis "well", with how many others there are under
"others_plugged_before_first". It is the production index's sole_producer rule, by the same function
(build_oil_production.sole_producer), so the two stores say the same of a bore. A bore left alone on a lease of several
from a later month, every other bore on file plugged by then by the same records, keeps its own months from then beside
the lease's figures, which stay the lease's: "own_from", {"from", "cum", "months" [filed, with production], "last12",
"others"}, by the index's sole_from rule and function (build_oil_production.sole_window), read in the same pass over
the dump. Neither names a bore itself plugged before its lease's last month on file with production: the lease filed
production after its one bore left was gone, so its file does not hold every bore that produced for it.

A well bore whose filings name more than one lease has their total, and its record says how many it sums under
"leases": on a "well" basis they are entities of its own, and on a lease basis they are leases of several wells, N
then being the largest lease's count. A reader must say a total of several leases as one, never as "its lease's".

A WELL BORE'S OWN RECORDS, each kept as the file gives it and in RRC's guide's words under the store's meta:
  - "filings": where it has more than one completion filing, each filing's [form received, completed, drilling
    completed], oldest first; the record's own three dates are the current filing's (the latest with perforations);
  - "dir_survey" and "w12": a directional survey, an inclination report, on file with any filing;
  - "elev": [feet above mean sea level, the point it was measured from] from the latest filing that gives one;
  - "plugs": each plugging record's [date plugged as the W-3 reports it, date the W-3 reached RRC's district office,
    type of well at the time of plugging], oldest first;
  - "permits": the drilling permit numbers the file lists for it, of any year;
  - "ext": the Rule 14(b)(2) extension on file for it: its status, the dates it was approved, is scheduled to expire
    and was denied, the flags the guide says would cause an extension to be denied, and the HB 2259 options marked;
  - "h15": its H-15 reports: how many, the most current, and the latest with a test date where that is another.

WATER. Texas does not report produced water monthly. Kept: the latest test day's water, oil (a gas well's condensate)
and gas (W-10/G-10); an oil well's water/oil ratio and a gas well's water/gas ratio on that day (none from a G-10 that
reports its gas and neither condensate nor water: it says nothing of its liquids); and only as a labelled
rough figure, on a well-basis well, that ratio times the oil and condensate to date (an oil well) or the gas to date
(a gas well). The forms give the water in whole barrels a day, the oil and condensate in tenths of a barrel, as the
tests store keeps them (the oil is kept here in barrels), and the gas in MCF a day.

HORIZONTAL. A well bore on a horizontal drilling permit, else one whose bottom spot lies 1,500 ft or more from its
surface hole, else one perforated 1,000 ft or more below its total depth (a measured depth past a vertical one). Its
lateral is the gross perforated interval. Proppant and fluid per foot divide the FracFocus job's pounds and base water by
it.

PARENT AND CHILD. Among the horizontals with a lateral, a bottom spot and a first producing month (else a completion
date): two are offsets when their laterals run within 25 degrees of parallel, overlap along at least half the shorter
one, lie a quarter mile (1,320 ft) or less apart, and sit in the same zone (true vertical depths within 250 ft where both
are known, else the same field). A well whose offset started producing six months or more before it is a child; one
with no earlier offset but a later one is a parent; one whose offsets all started within six months of it was
co-developed; one with no offset is standalone. Laterals are drawn in Texas Centric Albers (EPSG:3083), in feet.

NEVER KEPT. Operator names and numbers, lease names and numbers, gas well ids, well names and numbers, the survey's name
on the location record (a grantee's name), the cementing company on a plugging record, the application, surety and
bond numbers on a 14(b)(2) record, FracFocus trade names, suppliers and ingredient lists. A lease or gas well
number joins a well bore to its production in memory and is never written. RRC's field names are kept as RRC publishes
them; a field is often named for a place, a ranch or a family, as a road is.

STOPS THE BUILD. A download missing or not the file its note names; a Full Wellbore file with no well bore for one of
Texas's counties (build_protection_depths.whole) or fewer in all than MIN_WELLS; a store written short of the wells
counted for it; a 403 or 407 on a fetch, never retried.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import math
import os
import sys
from collections import Counter, defaultdict
from typing import Any, cast

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "etl"))
from build_oil_production import sole_producer, sole_window, wellbore_links  # noqa: E402 — the index's own rules
from build_protection_depths import whole                               # noqa: E402 — the file's own reader
import oil_sources as src                                           # noqa: E402
from oildesign import play_of                                       # noqa: E402 — the reader's own play rule
from positions import keep                                          # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(ROOT, "data", "oil", "wells")
META = os.path.join(ROOT, "data", "oil", "wells.meta.json")
RAW = os.path.join(ROOT, "data", "water", "raw")
WELLBORE = os.path.join(RAW, "rrc_wellbore", "dbf900.txt.gz")
PDQ = os.path.join(RAW, "rrc_pdq", "PDQ_DSV.zip")
DAF318 = os.path.join(RAW, "rrc_horizontal", "daf318")
FRACFOCUS = os.path.join(RAW, "fracfocus", "FracFocusCSV.zip")
TESTS = os.path.join(ROOT, "data", "water", "well_tests.json.gz")
BOTTOMS = os.path.join(ROOT, "data", "water", "rrc_wellbores.json.gz")
LINKS = {"pdq": ("https://mft.rrc.texas.gov/link/1f5ddb8d-329a-4459-b7f8-177b4f5ee60d", "PDQ_DSV.zip", os.path.dirname(PDQ)),
         "daf318": ("https://mft.rrc.texas.gov/link/c725637f-6748-47b9-ad74-e0396879d88b", "daf318", os.path.dirname(DAF318))}
VERSION = "oil-wells-12"                       # 2: the test day's oil in barrels; 3: its gas, and a gas well's water
                                              #    by it;
                                              # 4: a lease a well's filings name twice counted once, not once a mention;
                                              # 5: a lease's wells from the completion table and the filings together;
                                              #    every filing's dates, plugging records, permit numbers, the 14(b)(2)
                                              #    extension, H-15 reports, elevation, survey and inclination flags
                                              # 6: only months flagged filed are summed; y12, the first twelve months'
                                              #    [filed, with production], beside m12
                                              # 7: a lease of several whose other bores were all plugged before its
                                              #    first month on file with production is the one remaining bore's own
                                              # 8: a bore left alone on a lease of several from a later month keeps
                                              #    its own months from then (own_from); neither rule names a bore
                                              #    plugged before its lease's last month with production
                                              # 9: a formation's [name, depth] kept where its latest filing gives
                                              #    it, so a formation's last is its newest filing's depth
                                              # 10: a bore in the Permian box is a Permian play's by place, a field
                                              #    name read for the play only outside it (oildesign.play_of)
                                              # 11: a field's name gives the Eagle Ford play only where it states
                                              #    the Eagle Ford (EAGLE FORD, EAGLEFORD, EAGLEBINE)
                                              # 12: in the Permian box the Delaware's or the Midland's play only
                                              #    inside that basin's USGS shale units, the shelf and
                                              #    platform's inside the Province's other units, else other
                                              #    (oildesign.play_of)
MIN_WELLS = 1_000_000
HZ_DISPLACEMENT_FT = 1500
HZ_PERF_PAST_TD_FT = 1000
FT_PER_M = 3.28084
# parent and child
MAX_SPACING_FT, MAX_ANGLE, MIN_OVERLAP, TVD_BAND_FT, LEAD_MONTHS, CELL_FT = 1320, 25.0, 0.5, 250, 6, 5280


def write_gz(path: str, obj) -> None:
    """A store through a .part file, gzipped with no name or time in its header, so the same content writes the same bytes."""
    tmp = path + ".part"
    with open(tmp, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        gz.write(json.dumps(obj, separators=(",", ":")).encode("utf-8"))
    os.replace(tmp, path)


def _dist_ft(la1, lo1, la2, lo2) -> float:
    p1, p2 = math.radians(la1), math.radians(la2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lo2 - lo1) / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(a)) * FT_PER_M


def _note(path: str) -> dict:
    """The download's own note (its sidecar), which names the file and its length; the build stops without both."""
    side = path + ".json"
    if not (os.path.exists(path) and os.path.exists(side)):
        raise SystemExit(f"{path}: the download or the note beside it, naming the file and its length, is missing "
                         "(fetch it with --fetch)")
    n = json.load(open(side, encoding="utf-8"))
    if not n.get("bytes") or os.path.getsize(path) != n["bytes"]:
        raise SystemExit(f"{path}: {os.path.getsize(path):,} bytes where its note says {n.get('bytes')}")
    return n


def fetch() -> None:
    """The PDQ dump and the horizontal permits from RRC's GoAnywhere links, under the network rule (oil_fetch.py)."""
    import oil_fetch                                                     # noqa: PLC0415
    for what, (link, name, dest) in LINKS.items():
        print(f"{what}: {oil_fetch.fetch(link, name, dest)}", flush=True)


def _tests() -> dict:
    if not os.path.exists(TESTS):
        return {}
    t = json.load(gzip.open(TESTS, "rt", encoding="utf-8"))
    out = {}
    for i, api in enumerate(t["api"]):
        gas = t.get("gas")                     # a store from before 2026-11-10 holds no gas
        rec = (t["test"][i], t["state"][i], t["water"][i], t["liquid"][i], t["kind"][i], gas[i] if gas else None)
        k = f"{int(api):08d}"
        if k not in out or rec[0] > out[k][0]:
            out[k] = rec
    return out


def _bottoms() -> dict:
    b = json.load(gzip.open(BOTTOMS, "rt", encoding="utf-8"))
    sc = float(b["meta"]["position_scale"])
    return {f"{a:08d}": (b["lat"][i] / sc, b["lon"][i] / sc) for i, a in enumerate(b["api"])
            if a and a > 0 and b["lat"][i] and b["lon"][i]}


def add_filed_wells(leases: dict, links: dict) -> int:
    """Each lease's wells as the dump's completion table and the Full Wellbore file's filings give them together
    (`links`: {lease key: API numbers}, build_oil_production.wellbore_links). The completion table puts a well on the
    lease it is on now; a bore that reported on the lease before is on it by its own filings alone, and a lease it
    reported on is not another well's own. How many leases gained a well bore."""
    more = 0
    for k, apis in links.items():
        L = leases.get(k)
        if L is None:
            continue
        both = sorted(set(L.get("wells") or ()) | set(apis))
        if len(both) > len(L.get("wells") or ()):
            more += 1
            L["wells"] = both
    return more


def _production(keys: list, api: str, leases: dict, plugs: dict | None = None) -> tuple[dict | None, str | None]:
    """The bore's production record and field from the leases its filings name. `plugs` ({API: plugging facts},
    build_oil_production.wellbore_links) lets a lease of several whose other bores were all plugged before its first
    month with production count as this bore's own; without it a lease of several is the lease's."""
    prod, field = [], None
    for k in dict.fromkeys(src.norm(k) for k in keys):  # a lease its filings name twice is one lease, its months once
        L = leases.get(k)
        if not L:
            continue
        field = field or L.get("field")
        if L.get("cum"):
            n = len(L.get("wells") or [])
            span = (L.get("first"), L.get("last"))
            own = n <= 1 or (plugs is not None and sole_producer(L["wells"], span, plugs) == api)
            prod.append((L, n, own))
    if not prod:
        return None, field
    single = [p for p in prod if p[2]]
    use = single or prod
    out = {"basis": "well" if single else f"lease of {max(n for _L, n, _o in prod)} wells",
           "first": min(L["first"] for L, _n, _o in use), "last": max(L["last"] for L, _n, _o in use)}
    gone = {a for L, n, _o in single if n > 1 for a in L["wells"] if a != api}
    if gone:                              # its own by its lease's other bores' plugging: how many they are
        out["others_plugged_before_first"] = len(gone)
    for k in ("cum", "m6", "m12", "m24"):
        out[k] = [sum(v) for v in zip(*[(L.get(k) or [0, 0, 0, 0]) for L, _n, _o in use])]
    out["last12"] = [sum(v) for v in zip(*[(L.get("last12") or [0, 0]) for L, _n, _o in use])]
    out["months"] = max(L.get("months") or 0 for L, _n, _o in use)
    pk = max(use, key=lambda p: (p[0].get("peak") or [0])[0])[0].get("peak")
    if pk:
        out["peak"] = pk
    if len(use) > 1:                      # each lease's windows start from its own first month: exact for one lease only
        out["leases"] = len(use)          # the record is that many leases' total, and a reader must say so
        for k in ("m6", "m12", "m24"):
            out.pop(k)
    elif use[0][0].get("y12"):
        out["y12"] = list(use[0][0]["y12"])           # of the first twelve months: [filed, with production]
    # A well bore whose own lease stopped reporting and that reports since on a lease of several wells (a unitised or
    # consolidated lease, a recompletion): its own record stops where that lease's begins to carry it, and the lease it
    # reports on now is kept beside it, the lease's whole and never split, so the well reads as producing where it is.
    later = [(L, n) for L, n, o in prod if not o and L["last"] > out["last"]] if single else []
    if later:
        out["later_lease"] = {"wells": max(n for _L, n in later), "last": max(L["last"] for L, _n in later),
                              "last12": [sum(v) for v in zip(*[(L.get("last12") or [0, 0]) for L, _n in later])]}
        if len(later) > 1:
            out["later_lease"]["leases"] = len(later)
    # A lease of several that this bore is left alone on from a later month: its own months from then, beside the
    # lease's figures, which stay the lease's (oil_sources.leases' own_from, by build_oil_production.sole_window).
    mine = [L["own_from"] for L, _n, o in prod if not o and (L.get("own_from") or {}).get("bore") == api]
    if len(mine) == 1:
        out["own_from"] = {k: mine[0][k] for k in ("from", "cum", "months", "last12")}
    elif mine:
        out["own_from"] = {"from": min(w["from"] for w in mine), "leases": len(mine),
                           **{k: [sum(v) for v in zip(*[w[k] for w in mine])] for k in ("cum", "months", "last12")}}
    if mine:
        out["own_from"]["others"] = sum(len(L.get("wells") or []) - 1 for L, _n, o in prod
                                        if not o and (L.get("own_from") or {}).get("bore") == api)
    return out, field


def record(w: dict, leases: dict, hperm: dict, frac: dict, tests: dict, bottoms: dict, counts: Counter,
           plugs: dict | None = None) -> dict | None:
    """The store's record for one well bore, or None for one with no position on either RRC record. `plugs`: the
    bores' plugging facts, for a lease whose other bores were plugged before its first month (see _production)."""
    api = w["api"]
    rec: dict = {"api": api}
    loc, bot = w.get("loc"), bottoms.get(api)
    if loc:
        rec["lat"], rec["lon"] = keep(loc[0]), keep(loc[1])
    elif bot:
        rec["lat"], rec["lon"], rec["placed"] = keep(bot[0]), keep(bot[1]), "bottom spot"
    else:
        counts["no_position"] += 1
        return None
    if bot:
        rec["blat"], rec["blon"] = keep(bot[0]), keep(bot[1])
    for k in ("td", "orig_compl", "compl", "w2g1", "drl_compl", "plugged", "shut_in", "allocation", "psa", "plugback",
              "perf_top", "perf_bottom", "perf_intervals", "casing", "liners", "forms", "filings", "dir_survey", "w12",
              "elev", "plugs", "permits", "ext", "h15"):
        if w.get(k) not in (None, [], ""):
            rec[k] = w[k]
    disp = _dist_ft(loc[0], loc[1], bot[0], bot[1]) if (loc and bot) else None
    hp = hperm.get(api)
    past = (w["perf_bottom"] - w["td"]) if (w.get("perf_bottom") and w.get("td")) else None
    by = ("horizontal permit" if hp else
          f"bottom spot {HZ_DISPLACEMENT_FT:,} ft or more from the surface hole" if (disp and disp >= HZ_DISPLACEMENT_FT) else
          f"perforated {HZ_PERF_PAST_TD_FT:,} ft or more below its total depth" if (past and past >= HZ_PERF_PAST_TD_FT) else None)
    rec["horizontal"] = by is not None
    if by:
        rec["horizontal_by"] = by
        counts["horizontal"] += 1
    if hp:
        rec["hz_permit"] = {"issued": hp[0], "permitted_td": hp[1], "field": hp[2]}
    if disp:
        rec["displacement_ft"] = round(disp)
    if by and w.get("perf_top") and w.get("perf_bottom"):
        rec["lateral_ft"] = w["perf_bottom"] - w["perf_top"]
    prod, field = _production(w.get("keys") or [], api, leases, plugs)
    if prod:
        rec["production"] = prod
        counts["production_" + ("well" if prod["basis"] == "well" else "lease")] += 1
        if prod.get("others_plugged_before_first"):
            counts["production_well_by_its_lease_s_other_bores_plugged_before_its_first_month"] += 1
        if prod.get("own_from"):
            counts["production_with_its_own_months_from_a_month"] += 1
        if prod.get("leases"):
            counts["production_" + ("well" if prod["basis"] == "well" else "lease") + "_of_more_than_one_lease"] += 1
    if field or (hp and hp[2]):
        rec["field"] = field or cast(Any, hp)[2]      # without a field, the condition holds only on a permit's
    js = frac.get(api) or []
    if js:
        pick = next((j for j in js if j.get("proppant_lb") or j.get("water_gal")), js[0])
        f = {k: pick[k] for k in ("end", "start", "tvd", "water_gal", "proppant_lb", "proppant_method", "proppant_types",
                                  "mesh", "fluid", "acid") if pick.get(k) not in (None, "")}
        f["disclosures"] = len(js)
        later = [j for j in js if (j.get("end") or "") > (pick.get("end") or "9999")]
        if later:
            f["later_jobs"] = len(later)
        rec["frac"] = f
        counts["with_frac"] += 1
        if rec.get("lateral_ft"):
            if f.get("proppant_lb"):
                rec["proppant_lb_per_ft"] = round(f["proppant_lb"] / rec["lateral_ft"], 1)
            if f.get("water_gal"):
                rec["fluid_bbl_per_ft"] = round(f["water_gal"] / 42 / rec["lateral_ft"], 2)
    tt = tests.get(api)
    if tt:
        date, state, water, tenths, kind, gas = tt
        d = str(date)
        oil = None if tenths is None else round(tenths / 10, 1)     # the forms give oil and condensate in tenths
        rec["test"] = {"date": f"{d[:4]}-{d[4:6]}-{d[6:8]}", "form": "G-10" if kind else "W-10", "state": state,
                       "water_bpd": water, "oil_bpd": oil}
        if gas is not None:
            rec["test"]["gas_mcfd"] = gas
        cum = (prod or {}).get("cum") or [0, 0, 0, 0]
        own = bool(prod and prod["basis"] == "well")
        mine = (prod or {}).get("own_from")
        oc = (mine or {}).get("cum") or [0, 0, 0, 0]
        if kind and water is not None and gas and (water or oil):
            # A gas well's water goes with its gas: barrels a million cubic feet, and its water to date by its gas. A G-10
            # that reports its gas and no liquid at all, neither condensate nor water, says nothing of its water: no ratio.
            wgr = water / gas
            rec["test"]["water_gas_ratio"] = round(wgr * 1000, 1)
            if own and cum[1] + cum[3] > 0:
                rec["water_estimate_bbl"] = round(wgr * (cum[1] + cum[3]), -2)
            if mine and oc[1] + oc[3] > 0:
                mine["water_estimate_bbl"] = round(wgr * (oc[1] + oc[3]), -2)
        elif not kind and water is not None and oil:
            wor = water / oil
            rec["test"]["water_oil_ratio"] = round(wor, 2)
            if own and cum[0] + cum[2] > 0:
                rec["water_estimate_bbl"] = round(wor * (cum[0] + cum[2]), -2)
            if mine and oc[0] + oc[2] > 0:
                mine["water_estimate_bbl"] = round(wor * (oc[0] + oc[2]), -2)
        counts["with_test"] += 1
    return rec


def _tvd(r: dict):
    f = (r.get("frac") or {}).get("tvd")
    if f and 1000 < f < 20000:
        return f
    td, pt = r.get("td"), r.get("perf_top")
    return td if (td and pt and td < pt) else None


def parent_child(hz: list) -> tuple[dict, Counter]:
    """{api: {class, offsets, earlier, later, nearest_offset_ft[, nearest_earlier_ft, months_after_earlier]}}."""
    import numpy as np
    from pyproj import Transformer
    to = Transformer.from_crs("EPSG:4326", "EPSG:3083", always_xy=True)
    wells = []
    for r in hz:
        start = (r.get("production") or {}).get("first") or (r.get("compl") or r.get("orig_compl") or "")[:7]
        if not (r.get("blat") and len(start) >= 7):
            continue
        sx, sy = to.transform(r["lon"], r["lat"])
        tx, ty = to.transform(r["blon"], r["blat"])
        sx, sy, tx, ty = (v * FT_PER_M for v in (sx, sy, tx, ty))
        d = math.hypot(tx - sx, ty - sy)
        if d < 1000:
            continue
        ux, uy = (tx - sx) / d, (ty - sy) / d
        L = r.get("lateral_ft") or 0.9 * d
        L = min(L, d) if L > d * 1.5 else L
        wells.append((r["api"], tx - ux * L, ty - uy * L, tx, ty, ux, uy, L, int(start[:4]) * 12 + int(start[5:7]) - 1,
                      _tvd(r), r.get("field")))
    n = len(wells)
    HX, HY, TX, TY, UX, UY, LL = (np.array([w[i] for w in wells]) for i in range(1, 8))
    TV = np.array([w[9] or np.nan for w in wells])
    MX, MY = (HX + TX) / 2, (HY + TY) / 2
    grid: dict = defaultdict(list)
    for i in range(n):
        grid[(int(MX[i] // CELL_FT), int(MY[i] // CELL_FT))].append(i)
    garr = {k: np.array(v) for k, v in grid.items()}
    cos_max = math.cos(math.radians(MAX_ANGLE))
    offsets: dict = defaultdict(list)
    for i in range(n):
        cx, cy = int(MX[i] // CELL_FT), int(MY[i] // CELL_FT)
        cand = [garr[(gx, gy)] for gx in range(cx - 2, cx + 3) for gy in range(cy - 2, cy + 3) if (gx, gy) in garr]
        if not cand:
            continue
        j = np.concatenate(cand)
        j = j[j > i]
        j = j[np.abs(UX[i] * UX[j] + UY[i] * UY[j]) >= cos_max]
        if not j.size:
            continue
        def frame(px, py):                                               # noqa: E306
            dx, dy = px - HX[i], py - HY[i]
            return dx * UX[i] + dy * UY[i], -dx * UY[i] + dy * UX[i]
        s1, n1 = frame(HX[j], HY[j])
        s2, n2 = frame(TX[j], TY[j])
        overlap = np.minimum(LL[i], np.maximum(s1, s2)) - np.maximum(0.0, np.minimum(s1, s2))
        spacing = np.abs((n1 + n2) / 2)
        ok = (overlap >= MIN_OVERLAP * np.minimum(LL[i], LL[j])) & (spacing <= MAX_SPACING_FT)
        both = ~np.isnan(TV[j]) & (not math.isnan(TV[i]))
        same_field = np.array([bool(wells[i][10]) and wells[k][10] == wells[i][10] for k in j])
        ok &= np.where(both, np.abs(TV[j] - TV[i]) <= TVD_BAND_FT, same_field)
        for k, sp in zip(j[ok].tolist(), spacing[ok].tolist()):
            offsets[i].append((k, sp))
            offsets[k].append((i, sp))
    out, counts = {}, Counter()
    for i, w in enumerate(wells):
        offs = offsets.get(i, [])
        earlier = [(j, sp) for j, sp in offs if wells[j][8] <= w[8] - LEAD_MONTHS]
        later = [(j, sp) for j, sp in offs if wells[j][8] >= w[8] + LEAD_MONTHS]
        cls = "child" if earlier else "parent" if later else "co-developed" if offs else "standalone"
        rec = {"class": cls, "offsets": len(offs), "earlier": len(earlier), "later": len(later)}
        if offs:
            rec["nearest_offset_ft"] = round(min(sp for _j, sp in offs))
        if earlier:
            j, sp = min(earlier, key=lambda x: x[1])
            rec["nearest_earlier_ft"], rec["months_after_earlier"] = round(sp), w[8] - wells[j][8]
        out[w[0]] = rec
        counts[cls] += 1
    return out, counts


def public(r: dict) -> dict:
    """A well bore as the store keeps it. Its RRC field name, read in memory for the parent/child zones and the play,
    gives way to the play: a field takes the name of its discovery lease, and so often of a landowner, and is kept no
    more than a lease name is."""
    r["play"] = play_of(r.pop("field", None), r["lat"], r["lon"])
    if r.get("hz_permit"):
        r["hz_permit"].pop("field", None)
    return r


def store_dates(sources: dict) -> dict:
    """The dates the freshness page reads: the OLDEST of the RRC files' downloads and listed dates, since the store is
    only as current as its stalest input. Each file's own dates stay under sources."""
    got = sorted(str(n["downloaded"])[:10] for n in sources.values() if n.get("downloaded"))
    pub = sorted(str(n["listed_modified"])[:10] for n in sources.values() if n.get("listed_modified"))
    return {"retrieved": got[0] if got else None, "published": pub[0] if pub else None,
            "dates_note": "retrieved and published are the oldest of the RRC files' download and listed dates; each "
                          "file's own are under sources"}


def build(log=print) -> dict:
    counts: Counter = Counter()
    notes = {k: _note(p) for k, p in (("wellbore", WELLBORE), ("pdq", PDQ), ("daf318", DAF318))}
    if not os.path.exists(FRACFOCUS):
        raise SystemExit(f"{FRACFOCUS}: the FracFocus download is not held")
    whole(WELLBORE)
    log("reading the Full Wellbore file's links and plugging facts")
    plugs: dict = {}                      # {API: plugging facts}, from the same pass as the links
    filed = wellbore_links(WELLBORE, log=log, plugs=plugs)

    def windows_of(ct: dict) -> dict:
        """{lease key: (API, from, gone)}: each lease of several bores, the completion table's and the filings'
        together as add_filed_wells joins them, that one bore is left alone on from a month
        (build_oil_production.sole_window)."""
        out = {}
        for k in set(ct) | set(filed):
            ws = set(ct.get(k, ())) | set(filed.get(k, ()))
            if len(ws) > 1:
                w = sole_window(sorted(ws), plugs)
                if w:
                    out[k] = w
        return out

    log("reading the production dump (two passes over its monthly rows)")
    leases, pmeta = src.leases(PDQ, log=log, windows_of=windows_of)
    counts["leases_with_a_bore_by_its_filings_alone"] = add_filed_wells(leases, filed)
    del filed
    log("reading the horizontal permits, FracFocus, the well tests and the bottom spots")
    hperm = src.horizontal_permits(DAF318)
    frac = src.frac_jobs(FRACFOCUS, counts)
    tests, bottoms = _tests(), _bottoms()
    log(f"  {len(hperm):,} wells on horizontal permits; {len(frac):,} wells with FracFocus jobs; {len(tests):,} tests; "
        f"{len(bottoms):,} bottom spots")
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = OUT_DIR + ".part"
    os.makedirs(tmp, exist_ok=True)
    writers, per, hz = {}, Counter(), []
    log("joining the Full Wellbore file")
    for w in src.wellbores(WELLBORE, counts):
        counts["well_bores"] += 1
        r = record(w, leases, hperm, frac, tests, bottoms, counts, plugs)
        if r is None:
            continue
        cc = r["api"][:3]
        if cc not in writers:
            writers[cc] = gzip.open(os.path.join(tmp, f"{cc}.jsonl.gz"), "wt", encoding="utf-8")
        writers[cc].write(json.dumps(r, separators=(",", ":")) + "\n")
        per[cc] += 1
        if r["horizontal"]:
            hz.append({k: r.get(k) for k in ("api", "lat", "lon", "blat", "blon", "lateral_ft", "td", "perf_top", "compl",
                                             "orig_compl", "field", "production", "frac")})
    for f in writers.values():
        f.close()
    del leases, frac, plugs
    if counts["well_bores"] < MIN_WELLS:
        raise SystemExit(f"{counts['well_bores']:,} well bores read, fewer than {MIN_WELLS:,}: not the whole file")
    log(f"  {counts['well_bores']:,} well bores, {sum(per.values()):,} placed; classifying {len(hz):,} horizontals")
    pc, pcc = parent_child(hz)
    counts.update({"parent_child_" + k: v for k, v in pcc.items()})
    bbox = {}
    for cc in sorted(per):
        wells = []
        with gzip.open(os.path.join(tmp, f"{cc}.jsonl.gz"), "rt", encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                if r["api"] in pc:
                    r["parent_child"] = pc[r["api"]]
                wells.append(public(r))
        if len(wells) != per[cc]:
            raise SystemExit(f"county code {cc}: {len(wells):,} wells read back of {per[cc]:,} written")
        lats, lons = [w["lat"] for w in wells], [w["lon"] for w in wells]
        bbox[cc] = [min(lats), min(lons), max(lats), max(lons), len(wells)]
        write_gz(os.path.join(OUT_DIR, f"{cc}.json.gz"), {"county_code": cc, "wells": wells})
        os.remove(os.path.join(tmp, f"{cc}.jsonl.gz"))
    os.rmdir(tmp)
    srcs = {k: {x: n.get(x) for x in ("link", "name", "listed_modified", "bytes", "sha256", "downloaded")}
            for k, n in notes.items()}
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), **store_dates(srcs), "sources": srcs,
            "fracfocus": {"file": os.path.relpath(FRACFOCUS, ROOT), "bytes": os.path.getsize(FRACFOCUS)},
            "production": pmeta, "counts": dict(sorted(counts.items())), "county_boxes": bbox,
            "rules": {"production_basis": "a lease with one well on it is that well's production ('well'); a lease with "
                                          "more is the lease's ('lease of N wells'), never split; a lease's wells are "
                                          "the dump's completion table's and the Full Wellbore file's filings' together, "
                                          "so a lease another bore reported on before is not one well's own; a "
                                          "lease of several whose other bores were all plugged before its first month "
                                          "on file with production is the one remaining bore's own ('well', see "
                                          "others_plugged_before_first); a "
                                          "record that sums more than one lease says how many under 'leases', and N "
                                          "is then the largest lease's count",
                      "own_from": "a bore left alone on a lease of several from a later month, every other bore on "
                                  "file for it plugged by then by its own records (the production index's sole_from "
                                  "rule, which names no bore plugged before the lease's last month with "
                                  "production): its own months from then, the lease's figures staying the lease's. "
                                  "from, cum, months "
                                  "[filed, with production], last12 (of those, in the dump's last twelve months), "
                                  "others "
                                  "(how many other bores are on file for the lease), water_estimate_bbl (its test's "
                                  "ratio x its own from then, a rough figure and not a measurement); leases where it "
                                  "sums two or more such leases",
                      "others_plugged_before_first": "on a 'well' basis, how many other well bores are on file for "
                                                     "the leases it sums, each plugged before the lease's first month "
                                                     "on file with production by its own records: marked plugged, its "
                                                     "latest "
                                                     "date plugged before that month, and no filing of its after that "
                                                     "date, the bore itself not plugged before the lease's last "
                                                     "month on file with production; the production index's "
                                                     "sole_producer rule (build_oil_production.sole_producer)",
                      "water": "the latest W-10/G-10 test day's water (water_bpd, whole barrels a day), oil or a gas "
                               "well's condensate (oil_bpd, barrels a day, from the tenths the forms give) and gas "
                               "(gas_mcfd, MCF a day); an oil well's water_oil_ratio (bbl/bbl) and a gas well's "
                               "water_gas_ratio (bbl/MMcf) on that day, none from a G-10 that reports no condensate and no "
                               "water; water_estimate_bbl = an oil well's ratio x oil "
                               "and condensate to date, or a gas well's x gas and casinghead gas to date, on a "
                               "well-basis well, a rough figure and not a measurement",
                      "horizontal": f"a horizontal permit, else a bottom spot {HZ_DISPLACEMENT_FT} ft or more from the surface "
                                    f"hole, else perforations {HZ_PERF_PAST_TD_FT} ft or more below total depth",
                      "parent_child": {"max_spacing_ft": MAX_SPACING_FT, "max_angle_deg": MAX_ANGLE,
                                       "min_overlap": MIN_OVERLAP, "tvd_band_ft": TVD_BAND_FT, "lead_months": LEAD_MONTHS},
                      "volumes": "[oil bbl, gas mcf, condensate bbl, casinghead gas mcf]; last12 = [oil+condensate bbl, "
                                 "gas+casinghead mcf]; peak = [oil+condensate bbl in the best month, the month]",
                      "months": "only a month RRC flags as filed is summed; a figure the dump holds for a month not "
                                "filed is left out (production.months_not_filed_with_a_figure counts them); y12 = "
                                "[months filed, months with production] among the first twelve from the first month "
                                "with production, counted to the dump's latest month, on a record with an m12",
                      "casing": "[size in, weight lb/ft, depth set ft, multistage tool ft, cement sacks, hole size in, "
                                "top of cement]", "liners": "[size in, sacks, top ft, bottom ft]",
                      "forms": "[formation, top ft] as the completion filings record them, each pair once where its "
                               "latest filing gives it, oldest first: a formation's last pair is its newest filing's",
                      "filings": "[form received, completed, drilling completed] of each completion filing, oldest first, "
                                 "where a bore has more than one; compl, w2g1 and drl_compl are the current filing's, "
                                 "the latest with perforations, else the latest",
                      "elev": "[feet above mean sea level, the point measured from: GL ground level, DF derrick floor, "
                              "KB kelly bushing, RT rotary table, GR ground] from the latest filing that gives one",
                      "plugs": "[date plugged as the W-3 reports it, date the W-3 reached RRC's district office, type of "
                               "well at time of plugging: O oil, G gas, D dry hole, S service] of each plugging record",
                      "permits": "the drilling permit numbers the Full Wellbore file lists for the bore",
                      "ext": "the Rule 14(b)(2) extension on file: status (A approved, C cancelled, D denied, E expired), "
                             "approved, expires, denied, flags (the guide's names of the violations that would cause an "
                             "extension to be denied) and options (the guide's names of the HB 2259 options, each with "
                             "the byte the file gives)",
                      "h15": "reports: how many H-15 records; current: the most current; last_test: the latest with a "
                             "test date where that is another. status: A approved, C compliant, D delinquent, N filed "
                             "but not approved, P approval pending, W a W3A plugging extension filed, U UIC H5 "
                             "violation, E no test project extension, X W1X denied; type: F fluid level test, M "
                             "mechanical integrity test"},
            "positions": "WGS84 from the Full Wellbore file's WBNEWLOC (seven decimals); a well with none sits at its "
                         "bottom spot (placed: 'bottom spot'), NAD83 from rrc_wellbores.json.gz",
            "not_kept": "operator names and numbers, lease names and numbers, gas well ids, well names and numbers, field "
                        "names (each well keeps its play), the survey name, the cementing company on a plugging record, "
                        "the application, surety and bond numbers on a 14(b)(2) record, FracFocus trade names, suppliers "
                        "and ingredients",
            "is_not": "a title, a lease or a royalty record: what RRC's filings and FracFocus disclosures say of each well "
                      "bore, as filed"}
    with open(META + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1, sort_keys=False)
    os.replace(META + ".tmp", META)
    log(json.dumps(meta["counts"]))
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true", help="download the PDQ dump and the horizontal permits first")
    a = ap.parse_args(argv)
    if a.fetch:
        fetch()
    build()
    return 0


if __name__ == "__main__":
    sys.exit(main())
