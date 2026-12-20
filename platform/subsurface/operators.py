"""Operators by their Commission number (P-5), statewide: what each number has reported and reports now, the bores on
the leases and gas wells it is, or was last, the operator of record for, and what those bores' own records say. A
number is not a name: no operator, lease, field or well name is read, kept or returned here (DATA_RIGHTS.md), and
nothing here says who is behind a number. RRC's organization lookup gives the name to a person who asks.

    python3 platform/subsurface/operators.py --build      # data/subsurface/operators/, from the stores held here

READ (all held in this repository; nothing is fetched):
    data/oil/operators.json.gz       each number's P-5 status code and last P-5 filed, and what it reported in the
                                     twelve months to the latest month (platform/bulk/build_oil_operators.py)
    data/oil/production/             every oil lease's and gas well's months: filed or not, the four volumes, the
                                     number that reported each month, and the well bores on file for each
    data/oil/wells/<county>.json.gz  each bore's own records: completion date, horizontal, perforated length,
                                     FracFocus disclosure, plugging, filed formation tops and play
    data/water/fracfocus_tx.json.gz  each FracFocus job's base water and, from FracFocus 4.0, its water-source table
                                     (each category in FracFocus's own words with its percent of the job's water)

CREDITED, AND HOW:
  - Production: every month filed, to the number of record that month, so a lease that changed hands gives each number
    its own months and the numbers' totals are the state's. Oil and condensate are liquids; gas well gas and casinghead
    gas are gas. Texas reports carry no water: produced water is not here, never nought.
  - Standing: current where the number is the operator of record, in the twelve months to the latest month, of at
    least one lease or gas well on RRC's cycle (the operator store's own reading); historical otherwise. RRC's P-5
    status code is given beside it as RRC holds it, with a meaning only where an RRC document gives one.
  - Bores: a bore on file for several leases or gas wells goes with the one whose latest month is newest. Active: on a
    lease or gas well the number is the operator of record for now, and not marked plugged. Historical: marked plugged,
    or on a lease or gas well whose last month on file, before the twelve months, was under the number. A bore on a
    lease with no month on file yet (a new lease's first completion, a permit) has no number here.
  - The bores' figures (completions by year, perforated length, FracFocus water and proppant a foot, first twelve
    months a 1,000 ft for a bore on a lease of its own, plays, landing by filed tops) are each bore's own records. A
    number may not have drilled a bore it operates now; this does not say who did.
  - Landing by filed tops: the deepest top the bore's own filing gives at or above its FracFocus true vertical depth,
    where the same filing gives a top below it too, read by the formation crosswalk in its basin. An inference,
    counted where it can be made; a depth no deeper top brackets, and a name the crosswalk does not read, are counted
    apart, never guessed; a play with no crosswalk (outside the Permian) is not read.
  - Water sources, as filed: the FracFocus jobs on its bores with base water, how many file a water-source table,
    and each category's share of the water those tables cover, each table weighed by its job's water. A job with no
    table is unknown, never taken as fresh; a number may not have completed a bore it operates now.
  - Expansion: the counties where the number's first filed month falls in the 36 months to the latest month.
  - Concentration: the share of its active bores in its largest county, and how many counties hold nine in ten.
  - Transfers: each change of the number of record on a lease or gas well, with its month and the other number.

NOT HERE: the operator's name; corporate relationships (no record held links one number to another); permits by
operator (the held permit record carries no operator number); produced water.

Table (created when the module is bound; additive; ROLLBACK drops it):
    subsurface_operator_watch  an operator number a workspace follows: from when, when last marked seen, a note, who
                               added it (user id), when
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import io
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from functools import lru_cache
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT_DIR = os.path.join(ROOT, "data", "subsurface", "operators")
WELLS = os.path.join(ROOT, "data", "oil", "wells")
WELLS_META = os.path.join(ROOT, "data", "oil", "wells.meta.json")
PRODUCTION = os.path.join(ROOT, "data", "oil", "production")
OPERATORS = os.path.join(ROOT, "data", "oil", "operators.json.gz")
OPERATORS_META = os.path.join(ROOT, "data", "oil", "operators.meta.json")
FRACFOCUS = os.path.join(ROOT, "data", "water", "fracfocus_tx.json.gz")
VERSION = "subsurface-operators-2"
NOT_STATED = "not stated in the table"
YEARS_FROM = 2005  # production by year is kept from here; earlier years are summed as one figure
TREND_FROM = 2015  # the by-year medians of the bores' figures
RECENT_MONTHS = 24  # transfers and completions listed for the watchlist
EXPANSION_MONTHS = 36
RECENT_LIST_MAX = 200
MIN_LATERAL_FT = 1000
BASIN_OF_PLAY = {"Permian (Midland)": "midland", "Permian (shelf and platform)": "midland",
                 "Permian (Delaware)": "delaware"}
STREAMS = ("oil", "gas", "cnd", "csg")
LOOKUP = "https://webapps2.rrc.texas.gov/EWA/organizationQueryAction.do"

if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))


# ------------------------------------------------------------------------------------------------ small helpers --
def _mi(ym: str) -> int:
    """A month as a count: "2026-08" (or "202608") to year * 12 + month - 1."""
    s = ym.replace("-", "")
    return int(s[:4]) * 12 + int(s[4:6]) - 1


def _ym(m: int) -> str:
    return f"{m // 12:04d}-{m % 12 + 1:02d}"


def _read_gz(p: str) -> Any:
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _read(p: str) -> Any:
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def _write_gz(p: str, obj: Any) -> int:
    """Written the same way every time (sorted keys, no timestamp in the gzip header), so a rebuild from the same
    stores is the same bytes."""
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as g:
        g.write(raw)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as fh:
        fh.write(buf.getvalue())
    return len(buf.getvalue())


def _pct(xs: list[float], q: float) -> float:
    s = sorted(xs)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def summary(xs: list[float], digits: int = 0) -> dict:
    """n, the 10th percentile, median, mean and 90th percentile; n 0 and nothing else where there is nothing."""
    if not xs:
        return {"n": 0}
    r = (lambda v: round(v, digits) if digits else round(v))
    return {"n": len(xs), "p10": r(_pct(xs, 0.1)), "median": r(statistics.median(xs)), "mean": r(statistics.fmean(xs)),
            "p90": r(_pct(xs, 0.9))}


def valid(no: Any) -> str:
    """A six-digit operator number, or ValueError."""
    s = str(no or "").strip()
    if not (len(s) == 6 and s.isdigit()):
        raise ValueError("an operator number is the six digits RRC assigns (P-5)")
    return s


# ----------------------------------------------------------------------------------------------------- building --
def _walk(rec: dict):
    """(month, state, number of record, position) for each month of a lease's or gas well's record."""
    m0 = _mi(rec["s"])
    changes = [(_mi(m), o) for m, o in rec.get("op") or []]
    j, op = 0, None
    for i, fl in enumerate(rec["f"]):
        m = m0 + i
        while j < len(changes) and changes[j][0] <= m:
            op = changes[j][1]
            j += 1
        yield m, fl, op, i


class _Acc:
    """Everything one number is credited with while the stores are read."""

    __slots__ = ("years", "first", "last", "months", "cc_first", "cc_last", "entities", "t_in", "t_out", "recent_t",
                 "bores", "cc_bores", "compl_years", "hz", "hz_years", "lat", "lat_years", "fluid", "prop", "fluids",
                 "acid", "disclosures", "water_years", "per1000", "plays", "landing", "unread", "recent_c",
                 "ws_jobs", "ws_tab", "ws_gal", "ws")

    def __init__(self) -> None:
        self.years: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])
        self.first: int | None = None
        self.last: int | None = None
        self.months = 0
        self.cc_first: dict[str, int] = {}
        self.cc_last: dict[str, int] = {}
        self.entities: set = set()
        self.t_in = self.t_out = 0
        self.recent_t: list = []
        self.bores = Counter()
        self.cc_bores = Counter()
        self.compl_years = Counter()
        self.hz = 0
        self.hz_years = Counter()
        self.lat: list[float] = []
        self.lat_years: dict[int, list[float]] = defaultdict(list)
        self.fluid: list[float] = []
        self.prop: list[float] = []
        self.fluids = Counter()
        self.acid = 0
        self.disclosures = 0
        self.water_years: dict[int, float] = defaultdict(float)
        self.per1000: list[float] = []
        self.plays = Counter()
        self.landing = Counter()
        self.unread = Counter()
        self.recent_c: list = []
        self.ws_jobs = self.ws_tab = 0
        self.ws_gal = 0.0
        self.ws: dict[str, float] = {}


def _ff_by_bore(path: str | None) -> tuple[dict, dict]:
    """The FracFocus jobs with base water by the wells store's 8-digit bore number: [(gallons, table or None)], and
    the store's dates. Nothing where the store is not held."""
    if not path or not os.path.exists(path):
        return {}, {}
    d = _read_gz(path)
    ix = {f: i for i, f in enumerate(d["meta"]["fields"])}
    out: dict[str, list] = defaultdict(list)
    for j in d["jobs"]:
        api10, gal = str(j[ix["api10"]] or ""), j[ix["water_gal"]]
        if len(api10) == 10 and api10.startswith("42") and gal and gal > 0:
            out[api10[2:]].append((float(gal), j[ix["sources"]] or None))
    m = d.get("meta") or {}
    return dict(out), {"retrieved": m.get("retrieved"), "as_of": m.get("as_of")}


def _water_sources(a: "_Acc") -> dict | None:
    """The filed water-source mix of the jobs on a number's bores; None where no job with base water is on file."""
    if not a.ws_jobs:
        return None
    shares = [[k, round(100.0 * v / a.ws_gal, 1)] for k, v in sorted(a.ws.items(), key=lambda kv: (-kv[1], kv[0]))
              ] if a.ws_gal else []
    return {"jobs": a.ws_jobs, "with_table": a.ws_tab, "shares": shares}


def _landing(r: dict, basin: str | None) -> tuple[str | None, str | None]:
    """(the unit of the deepest filed top at or above the FracFocus TVD, or None; why not, or None). Read only where
    the same filing gives a top below the TVD too, so the depth lies between two of the filing's own tops; a filing
    whose deeper tops carry no depth does not say which unit the bore is in."""
    from subsurface import formations as F

    tvd = (r.get("frac") or {}).get("tvd")
    if not tvd or not basin:
        return None, None
    above = below = None
    for name, depth in r.get("forms") or []:
        if depth is None:
            continue
        if depth <= tvd and (above is None or depth > above[1]):
            above = (name, depth)
        elif depth > tvd and (below is None or depth < below[1]):
            below = (name, depth)
    if above is None:
        return None, None
    if below is None:
        return None, "unbracketed"
    unit = F.read_name(above[0], basin)
    return unit, None if unit else "unread"


def build(out_dir: str = OUT_DIR, wells_dir: str = WELLS, production: str = PRODUCTION,
          operators_store: str = OPERATORS, operators_meta: str = OPERATORS_META, wells_meta: str = WELLS_META,
          fracfocus: str | None = FRACFOCUS, log=print) -> dict:
    """Read the held stores and write profiles.json.gz, bores/<county>.json.gz and meta.json under out_dir."""
    t0 = time.time()
    pm = _read(os.path.join(production, "meta.json"))
    latest = _mi(pm["latest_month"])
    lo12, lo_recent, lo_exp = latest - 11, latest - RECENT_MONTHS + 1, latest - EXPANSION_MONTHS + 1
    om = _read(operators_meta)
    ostore = _read_gz(operators_store)["operators"]
    wm = _read(wells_meta) if os.path.exists(wells_meta) else {}
    ff, ff_meta = _ff_by_bore(fracfocus)
    index = _read_gz(os.path.join(production, "index.json.gz"))["entities"]
    counts: Counter = Counter()
    acc: dict[str, _Acc] = defaultdict(_Acc)
    state_years: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])
    last12: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    runs: dict[str, list] = defaultdict(list)  # entity: [[month, number], ...] across the closed and recent parts
    of_record: dict[str, str] = {}  # entity: its number of record in the twelve months (latest month on the cycle)

    def credit(k: str, rec: dict, cc: str, recent: bool) -> None:
        latest_op = None
        vols = [rec.get(s) for s in STREAMS]
        for m, fl, op, i in _walk(rec):
            if m > latest:
                break
            if recent and fl != "-" and m >= lo12 and op:
                latest_op = op
            if fl != "Y":
                continue
            if not op:
                counts["filed_months_under_no_number"] += 1
                continue
            v = [(x[i] or 0) if x else 0 for x in vols]
            liq, gas = v[0] + v[2], v[1] + v[3]
            a = acc[op]
            y = m // 12
            a.years[y][0] += liq
            a.years[y][1] += gas
            state_years[y][0] += liq
            state_years[y][1] += gas
            a.months += 1
            a.first = m if a.first is None else min(a.first, m)
            a.last = m if a.last is None else max(a.last, m)
            a.cc_first[cc] = min(a.cc_first.get(cc, m), m)
            a.cc_last[cc] = max(a.cc_last.get(cc, m), m)
            a.entities.add(k)
            if recent and m >= lo12:
                t = last12[op]
                for n in range(4):
                    t[n] += v[n]
        for m, o in rec.get("op") or []:
            if o and (not runs[k] or runs[k][-1][1] != o):
                runs[k].append([_mi(m), o])
        if latest_op:
            of_record[k] = latest_op

    closed_dir = os.path.join(production, "closed")
    for fn in sorted(os.listdir(closed_dir)):
        if not fn.endswith(".json.gz"):
            continue
        d = _read_gz(os.path.join(closed_dir, fn))
        for k, rec in d["entities"].items():
            credit(k, rec, (index.get(k) or {}).get("cc") or d.get("county_code") or "000", False)
            counts["closed_entities"] += 1
    rd = _read_gz(os.path.join(production, "recent.json.gz"))
    for k, rec in rd["entities"].items():
        credit(k, rec, (index.get(k) or {}).get("cc") or "000", True)
        counts["recent_entities"] += 1
    del rd
    log(f"months credited in {time.time() - t0:.0f}s: {counts['closed_entities']} closed-part and "
        f"{counts['recent_entities']} recent-part records")

    # transfers: each change of the number of record
    for k, rs in runs.items():
        for (m1, a), (m2, b) in zip(rs, rs[1:]):
            acc[a].t_out += 1
            acc[b].t_in += 1
            counts["transfers"] += 1
            if m2 >= lo_recent:
                acc[a].recent_t.append([k, _ym(m2), "out", b])
                acc[b].recent_t.append([k, _ym(m2), "in", a])

    # bores: each to the lease or gas well whose latest month is newest
    bore_entity: dict[str, tuple[int, str]] = {}
    for k, e in index.items():
        lm = _mi(e["last"]) if e.get("last") else -1
        for api in e.get("wells") or []:
            if api not in bore_entity or lm > bore_entity[api][0]:
                bore_entity[api] = (lm, k)
    bore_op: dict[str, tuple[str, str]] = {}  # api8: (number, "now" or "last")
    for api, (_lm, k) in bore_entity.items():
        if k in of_record:
            bore_op[api] = (of_record[k], "now")
        elif runs.get(k):
            bore_op[api] = (runs[k][-1][1], "last")
    counts["bores_linked"] = len(bore_entity)
    counts["bores_with_a_number_now"] = sum(1 for v in bore_op.values() if v[1] == "now")
    counts["bores_with_a_last_number"] = sum(1 for v in bore_op.values() if v[1] == "last")
    entities_now: dict[str, Counter] = defaultdict(Counter)
    cc_entities_now: dict[str, Counter] = defaultdict(Counter)
    for k, o in of_record.items():
        entities_now[o][k[0]] += 1
        cc_entities_now[o][(index.get(k) or {}).get("cc") or "000"] += 1

    # the bores' own records, a county at a time
    built = (wm.get("built") or "")[:10]
    cutoff = (dt.date.fromisoformat(built) - dt.timedelta(days=730)).isoformat() if built else None
    by_county: dict[str, dict] = {}
    for fn in sorted(os.listdir(wells_dir)):
        if not fn.endswith(".json.gz"):
            continue
        cc = fn.split(".")[0]
        maps: dict[str, dict] = {"now": {}, "last": {}}
        for r in _read_gz(os.path.join(wells_dir, fn)).get("wells") or []:
            api = r.get("api")
            hit = bore_op.get(api)
            if not hit:
                continue
            no, how = hit
            maps[how][api] = no
            a = acc[no]
            plugged = bool(r.get("plugged"))
            a.bores["active" if how == "now" and not plugged else ("plugged_on_current" if how == "now"
                                                                   else "historical")] += 1
            if how == "now" and not plugged:
                a.cc_bores[cc] += 1
            compl = r.get("compl") or r.get("orig_compl")
            yr = int(compl[:4]) if compl and compl[:4].isdigit() else None
            if yr:
                a.compl_years[yr] += 1
            hz = bool(r.get("horizontal"))
            if hz:
                a.hz += 1
                if yr:
                    a.hz_years[yr] += 1
            if how == "now" and cutoff and compl and compl >= cutoff:
                a.recent_c.append([api, compl[:10], hz])
            lat = r.get("lateral_ft")
            if hz and lat and lat >= MIN_LATERAL_FT:
                a.lat.append(lat)
                if yr and yr >= TREND_FROM:
                    a.lat_years[yr].append(lat)
            f = r.get("frac") or {}
            if f:
                a.disclosures += 1
                if f.get("fluid"):
                    a.fluids[f["fluid"]] += 1
                if f.get("acid"):
                    a.acid += 1
                if f.get("water_gal") and yr and yr >= TREND_FROM:
                    a.water_years[yr] += f["water_gal"]
            for gal, table in ff.get(api, ()):
                a.ws_jobs += 1
                if table:
                    a.ws_tab += 1
                    a.ws_gal += gal
                    total = 0.0
                    for cat, pct in table:
                        if pct is not None:
                            total += float(pct)
                            a.ws[str(cat)] = a.ws.get(str(cat), 0.0) + gal * float(pct) / 100.0
                    if total < 99.5:
                        a.ws[NOT_STATED] = a.ws.get(NOT_STATED, 0.0) + gal * (100.0 - total) / 100.0
            if r.get("fluid_bbl_per_ft"):
                a.fluid.append(r["fluid_bbl_per_ft"])
            if r.get("proppant_lb_per_ft"):
                a.prop.append(r["proppant_lb_per_ft"])
            p = r.get("production") or {}
            if hz and p.get("basis") == "well" and (p.get("months") or 0) >= 12 and lat and lat >= MIN_LATERAL_FT:
                m12 = p.get("m12") or []
                if len(m12) >= 3 and m12[0] is not None:
                    a.per1000.append(((m12[0] or 0) + (m12[2] or 0)) / lat * 1000)
            play = r.get("play")
            if play:
                a.plays[play] += 1
            unit, why = _landing(r, BASIN_OF_PLAY.get(play or ""))
            if unit:
                a.landing[unit] += 1
            elif why:
                a.unread[why] += 1
        if maps["now"] or maps["last"]:
            by_county[cc] = maps
    log(f"bores read in {time.time() - t0:.0f}s")

    profiles: dict[str, dict] = {}
    for no, a in acc.items():
        if not (a.months or a.bores):
            continue
        p5 = (ostore.get(no) or {}).get("p5")
        rep = (ostore.get(no) or {}).get("reported")
        now = entities_now.get(no) or Counter()
        cur = bool(now)
        early = [0.0, 0.0]
        years = {}
        for y, (liq, gas) in sorted(a.years.items()):
            if y < YEARS_FROM:
                early[0] += liq
                early[1] += gas
            else:
                years[str(y)] = [round(liq), round(gas)]
        active = a.cc_bores
        tot = sum(active.values())
        conc = None
        if tot:
            ranked = active.most_common()
            run, need = 0, 0
            for _cc, n in ranked:
                run += n
                need += 1
                if run >= 0.9 * tot:
                    break
            conc = {"largest_county": ranked[0][0], "share": round(ranked[0][1] / tot, 3), "counties_for_90pct": need}
        counties = {}
        for cc in set(a.cc_first) | set(active) | set(cc_entities_now.get(no) or {}):
            counties[cc] = {"first": _ym(a.cc_first[cc]) if cc in a.cc_first else None,
                            "last": _ym(a.cc_last[cc]) if cc in a.cc_last else None,
                            "entities_now": (cc_entities_now.get(no) or {}).get(cc, 0),
                            "bores_active": active.get(cc, 0)}
        profiles[no] = {
            "no": no,
            "p5": p5,
            "current": cur,
            "reported_12": rep,
            "months": {"first": _ym(a.first) if a.first is not None else None,
                       "last": _ym(a.last) if a.last is not None else None, "filed": a.months},
            "production_by_year": years,
            "production_before": [round(early[0]), round(early[1])] if early != [0.0, 0.0] else None,
            "entities": {"ever_filed": len(a.entities), "now_oil_leases": now.get("O", 0),
                         "now_gas_wells": now.get("G", 0), "transferred_in": a.t_in, "transferred_out": a.t_out},
            "counties": counties,
            "bores": {"active": a.bores.get("active", 0), "plugged_on_current": a.bores.get("plugged_on_current", 0),
                      "historical": a.bores.get("historical", 0), "horizontal": a.hz},
            "completions_by_year": {str(y): n for y, n in sorted(a.compl_years.items())},
            "horizontals_by_year": {str(y): n for y, n in sorted(a.hz_years.items())},
            "lateral_ft": {**summary(a.lat), "by_year": {str(y): round(statistics.median(v))
                                                         for y, v in sorted(a.lat_years.items())}},
            "completion": {"disclosures": a.disclosures, "fluid": dict(a.fluids.most_common()), "acid": a.acid,
                           "fluid_bbl_per_ft": summary(a.fluid, 1), "proppant_lb_per_ft": summary(a.prop),
                           "water_gal_by_year": {str(y): round(v) for y, v in sorted(a.water_years.items())},
                           **({"water_sources": ws} if (ws := _water_sources(a)) else {})},
            "first12_liquids_per_1000_ft": summary(a.per1000),
            "plays": dict(a.plays.most_common()),
            "landing_by_tops": dict(a.landing.most_common()),
            "landing_not_read": dict(sorted(a.unread.items())),
            "concentration": conc,
            "expansion": sorted(cc for cc, m in a.cc_first.items() if m >= lo_exp),
            "recent": {"transfers": sorted(a.recent_t, key=lambda t: (t[1], t[0]))[-RECENT_LIST_MAX:],
                       "completions": sorted(a.recent_c, key=lambda c: (c[1], c[0]))[-RECENT_LIST_MAX:]},
        }
    counts["profiles"] = len(profiles)
    counts["current"] = sum(1 for p in profiles.values() if p["current"])

    # held to the operator store: the same months, the same numbers
    equal = differ = 0
    differing = []
    for no, o in ostore.items():
        r = o.get("reported")
        if not r:
            continue
        mine = [round(v) for v in last12.get(no, [0, 0, 0, 0])]
        if mine == [round(v) for v in r["last12"]]:
            equal += 1
        else:
            differ += 1
            differing.append(no)
    sums = {str(y): [round(v[0]), round(v[1])] for y, v in sorted(state_years.items())}
    by_ops: dict[int, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for a in acc.values():
        for y, (liq, gas) in a.years.items():
            by_ops[y][0] += liq
            by_ops[y][1] += gas
    years_equal = all(abs(by_ops[int(y)][0] - v[0]) < 1 and abs(by_ops[int(y)][1] - v[1]) < 1 for y, v in sums.items())

    os.makedirs(os.path.join(out_dir, "bores"), exist_ok=True)
    size = _write_gz(os.path.join(out_dir, "profiles.json.gz"), {"operators": profiles})
    bsize = 0
    for cc, maps in by_county.items():
        bsize += _write_gz(os.path.join(out_dir, "bores", f"{cc}.json.gz"), maps)
    meta = {
        "version": VERSION,
        "built_from": {"production": {"version": pm.get("version"), "built": pm.get("built"),
                                      "latest_month": pm.get("latest_month"),
                                      "closed_through": pm.get("closed_through")},
                       "operators": {"version": om.get("version"), "built": om.get("built")},
                       "wells": {"version": wm.get("version"), "built": wm.get("built")},
                       "fracfocus": ff_meta},
        "latest_month": pm.get("latest_month"),
        "twelve_months": [_ym(lo12), _ym(latest)],
        "recent_from": _ym(lo_recent),
        "completions_from": cutoff,
        "expansion_from": _ym(lo_exp),
        "years_from": YEARS_FROM,
        "counts": dict(sorted(counts.items())),
        "held_to": {"operator_store_last12": {"equal": equal, "differing": differ, "differing_numbers": differing[:50]},
                    "state_by_year_equals_the_numbers_sum": years_equal},
        "state_by_year": {y: v for y, v in sums.items() if int(y) >= YEARS_FROM},
        "bytes": {"profiles": size, "bores": bsize},
        "p5_codes": om.get("codes", {}).get("p5_status"),
        "kept": "operator (P-5) numbers, lease and gas well numbers, API numbers, months, volumes and the bores' own "
                "figures; numbers only",
        "not_kept": "operator, lease, field and well names; filed formation names (read through the crosswalk into a "
                    "unit, never kept as filed)",
        "is_not": "a finding about any operator, its finances, its conduct or who is behind it; not reserves, a "
                  "valuation or a forecast",
    }
    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1, sort_keys=True)
        fh.write("\n")
    log(f"{len(profiles)} profiles, {size} bytes; bores {bsize} bytes in {len(by_county)} counties; "
        f"held to the operator store: {equal} equal, {differ} differing; {time.time() - t0:.0f}s")
    return meta


# ------------------------------------------------------------------------------------------------------ reading --
@lru_cache(maxsize=2)
def _profiles_at(path: str) -> dict:
    try:
        return _read_gz(os.path.join(path, "profiles.json.gz")).get("operators") or {}
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=2)
def _meta_at(path: str) -> dict:
    try:
        return _read(os.path.join(path, "meta.json"))
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=48)
def _bores_at(path: str, cc: str) -> dict:
    try:
        return _read_gz(os.path.join(path, "bores", f"{cc}.json.gz"))
    except (OSError, ValueError):
        return {"now": {}, "last": {}}


def _profiles() -> dict:
    return _profiles_at(OUT_DIR)


def meta() -> dict:
    """The build's meta.json: what it was built from, its counts and its checks; empty where none is held."""
    return _meta_at(OUT_DIR)


def bores(cc: str) -> dict:
    """{"now": {api8: number}, "last": {api8: number}} for a county code; empty where none is held."""
    return _bores_at(OUT_DIR, cc)


def of_bore(api: str) -> tuple[str | None, str | None]:
    """(the number, "now" or "last") for a bore by its API number (8 or more digits, with or without 42)."""
    s = "".join(ch for ch in str(api) if ch.isdigit())
    if len(s) >= 10 and s.startswith("42"):
        s = s[2:]
    s = s[:8]
    b = bores(s[:3])
    if s in b.get("now", {}):
        return b["now"][s], "now"
    if s in b.get("last", {}):
        return b["last"][s], "last"
    return None, None


def county_name(cc: str) -> str | None:
    from subsurface import alerts as AL  # the portal imports this package as subsurface (platform/ on its path)

    return AL.county_names().get(cc)


def p5_meaning(code: str | None) -> str | None:
    vals = ((meta().get("p5_codes") or {}).get("values")) or {}
    return vals.get(code or "")


def profile(no: str) -> dict:
    """One number's profile as built, with county names and the P-5 code's meaning added; LookupError if none."""
    no = valid(no)
    p = _profiles().get(no)
    if not p:
        raise LookupError(f"no operator number {no} in the held stores' months or bores")
    out = json.loads(json.dumps(p))
    p5 = out.get("p5") or [None, None, None, None, None]
    out["p5"] = {"status": p5[0], "means": p5_meaning(p5[0]) or ("not defined by an RRC document read here"
                                                                  if p5[0] else None),
                 "last_filed": p5[1]}
    for cc, c in out["counties"].items():
        c["name"] = county_name(cc)
    out["standing"] = ("current: the operator of record of a lease or gas well in the twelve months to "
                       f"{meta().get('latest_month')}") if out["current"] else (
        "historical: the operator of record of no lease or gas well in the twelve months to "
        f"{meta().get('latest_month')}")
    out["as_of"] = {k: meta().get(k) for k in ("latest_month", "built_from", "recent_from", "completions_from",
                                                "years_from")}
    out["lookup"] = LOOKUP
    out["said_as"] = ("Numbers only: RRC's organization lookup gives the name to a person who asks. Production is "
                      "credited month by month to the number that filed it. The bores' figures are their own "
                      "records; a number may not have drilled a bore it operates now.")
    out["is_not"] = meta().get("is_not")
    return out


ROWS = [  # (label, how to read it from a profile, unit)
    ("standing", lambda p: "current" if p["current"] else "historical", ""),
    ("P-5 status code", lambda p: (p.get("p5") or {}).get("status"), ""),
    ("months filed, first to last", lambda p: f"{p['months']['first']} to {p['months']['last']}"
     if p["months"]["first"] else None, ""),
    ("oil leases and gas wells now", lambda p: p["entities"]["now_oil_leases"] + p["entities"]["now_gas_wells"], ""),
    ("counties with a lease or gas well now", lambda p: sum(1 for c in p["counties"].values() if c["entities_now"]),
     ""),
    ("active bores", lambda p: p["bores"]["active"], ""),
    ("historical bores", lambda p: p["bores"]["historical"] + p["bores"]["plugged_on_current"], ""),
    ("horizontal bores", lambda p: p["bores"]["horizontal"], ""),
    ("liquids, latest full year", lambda p: _latest_year(p, 0), "bbl"),
    ("gas, latest full year", lambda p: _latest_year(p, 1), "mcf"),
    ("perforated length, median", lambda p: p["lateral_ft"].get("median"), "ft"),
    ("perforated length, mean", lambda p: p["lateral_ft"].get("mean"), "ft"),
    ("FracFocus water a foot, median", lambda p: p["completion"]["fluid_bbl_per_ft"].get("median"), "bbl/ft"),
    ("jobs filing a water-source table", lambda p: (p["completion"].get("water_sources") or {}).get("with_table"),
     ""),
    ("produced water, share of the tabled water", lambda p: _share(p, "Produced Water"), "%"),
    ("proppant a foot, median", lambda p: p["completion"]["proppant_lb_per_ft"].get("median"), "lb/ft"),
    ("first 12 months' liquids a 1,000 ft, median", lambda p: p["first12_liquids_per_1000_ft"].get("median"), "bbl"),
    ("completions in the last three years", lambda p: _last_years(p["completions_by_year"], 3), ""),
    ("largest county's share of active bores", lambda p: (p.get("concentration") or {}).get("share"), ""),
    ("counties first filed in the last 36 months", lambda p: len(p.get("expansion") or []), ""),
]


def _share(p: dict, category: str):
    """A category's share of the tabled water; None where no table is filed, nought only where tables are and none
    names it."""
    ws = p["completion"].get("water_sources") or {}
    if not ws.get("with_table"):
        return None
    return next((v for k, v in ws["shares"] if k == category), 0.0)


def _latest_year(p: dict, i: int):
    full = str(int((meta().get("latest_month") or "0000")[:4]) - 1)
    v = (p.get("production_by_year") or {}).get(full)
    return v[i] if v else None


def _last_years(by_year: dict, n: int):
    end = int((meta().get("latest_month") or "0000")[:4])
    return sum(v for y, v in by_year.items() if end - n < int(y) <= end)


def compare(a: str, b: str) -> dict:
    """Two numbers side by side: the rows above, each with its unit, and both profiles."""
    pa, pb = profile(a), profile(b)
    if pa["no"] == pb["no"]:
        raise ValueError("two different operator numbers are compared")
    rows = []
    for label, get, unit in ROWS:
        try:
            va, vb = get(pa), get(pb)
        except (KeyError, TypeError, ValueError):
            va = vb = None
        rows.append({"what": label, "a": va, "b": vb, "unit": unit})
    full = str(int((meta().get("latest_month") or "0000")[:4]) - 1)
    return {"a": pa, "b": pb, "rows": rows, "full_year": full,
            "said_as": "each figure is worked out the same way for both numbers from the same stores; an empty "
            "figure is one the records do not give, never nought"}


def _key(item: list, kind: str) -> str:
    return "c:" + item[0] if kind == "c" else "t:" + ":".join(str(v) for v in item)


def activity(p: dict, since: str, seen: list | tuple = ()) -> dict:
    """What the held stores list for a number since a date: its completions on file and the leases and gas wells it
    took or gave up, each marked new unless it was marked seen. Nothing is sent."""
    s = since[:10]
    sm = since[:7]
    ss = set(seen)
    comp = [{"api": c[0], "date": c[1], "horizontal": c[2], "new": _key(c, "c") not in ss, "key": _key(c, "c")}
            for c in p["recent"]["completions"] if c[1] >= s]
    tr = [{"entity": t[0], "month": t[1], "direction": t[2], "other_no": t[3], "new": _key(t, "t") not in ss,
           "key": _key(t, "t")} for t in p["recent"]["transfers"] if t[1] >= sm]
    m = meta()
    floor = max(m.get("completions_from") or "", (m.get("recent_from") or "") + "-01")
    return {"since": s, "completions": comp, "transfers_in": [x for x in tr if x["direction"] == "in"],
            "transfers_out": [x for x in tr if x["direction"] == "out"], "latest_month_filed": p["months"]["last"],
            "new": sum(1 for x in comp + tr if x["new"]), "listed": len(comp) + len(tr),
            "listed_from": floor if s < floor else None,
            "not_here": "permits by operator: the held permit record carries no operator number",
            "as_of": "the stores as held: production to " + str(m.get("latest_month")) + "; completions as the "
            "wells store was built (" + str(((m.get("built_from") or {}).get("wells") or {}).get("built")) + ")"}


def item_keys(act: dict) -> list[str]:
    return [x["key"] for x in act["completions"] + act["transfers_in"] + act["transfers_out"]]


def default_since() -> str:
    """The first day of the twelve months to the latest month held."""
    tm = meta().get("twelve_months") or []
    return (tm[0] + "-01") if tm else dt.date.today().replace(day=1).isoformat()


def check_since(v) -> str:
    if v in (None, ""):
        return default_since()
    try:
        d = dt.date.fromisoformat(str(v)[:10])
    except ValueError:
        raise ValueError("since is a date, YYYY-MM-DD")
    if not dt.date(2000, 1, 1) <= d <= dt.date.today() + dt.timedelta(days=1):
        raise ValueError("since is a date from 2000 to today")
    return d.isoformat()


# ------------------------------------------------------------------------------------------------- watchlist --
SCHEMA = """
create table if not exists subsurface_operator_watch (id integer primary key, workspace_id integer not null,
    operator_no text not null, since text not null, seen_json text not null default '[]', seen_at real, note text,
    created_by integer, created_at real not null, unique (workspace_id, operator_no));
"""
ROLLBACK = "drop table if exists subsurface_operator_watch;"


def ensure(con) -> None:
    con.executescript(SCHEMA)
    con.commit()


def row_to_watch(row) -> dict:
    d = dict(row)
    try:
        seen = json.loads(d.get("seen_json") or "[]")
    except ValueError:
        seen = []
    return {"id": d["id"], "operator_no": d["operator_no"], "since": d["since"], "seen": seen,
            "seen_at": d.get("seen_at"), "note": d.get("note"), "created_by": d.get("created_by"),
            "created_at": d.get("created_at")}


def watch_view(w: dict) -> dict:
    """A followed number with what the stores list for it since its start, the items marked seen kept apart."""
    out = {k: v for k, v in w.items() if k != "seen"}
    out["seen_count"] = len(w.get("seen") or [])
    try:
        p = profile(w["operator_no"])
    except LookupError:
        return {**out, "profile": None, "activity": None}
    head = {k: p[k] for k in ("no", "current", "standing", "months", "entities", "bores")}
    return {**out, "profile": head, "activity": activity(p, w["since"], w.get("seen") or [])}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--build", action="store_true", help="read the held stores and write data/subsurface/operators")
    ap.add_argument("--out", default=OUT_DIR)
    a = ap.parse_args(argv)
    if not a.build:
        ap.print_help()
        return 2
    build(out_dir=a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
