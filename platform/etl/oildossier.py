"""A reporting entity's dossier: what the stores hold about one RRC oil lease or gas well, in the order of the
oil-and-gas roadmap's ten questions (its section 7), every statement with the kind of fact it is and the stores it
opens to, and what no store holds said in its place.

    import oildossier
    d = oildossier.dossier("O-10-012345")        # None for a key the production store does not hold
    print("\n".join(oildossier.text(d)))

A STATEMENT is {"says", "basis", "stores": {path: the date its source was read}} with, on some, a "detail" the
sentence summarises. `basis` is one of BASES:

    reported     as an operator or an agency filed or published it, and its source holds it
    estimate     the source's own estimate, or a rough figure a store derives and labels as one
    calculated   arithmetic here on reported figures, the arithmetic stated in the sentence
    context      a published benchmark, or what the stores hold around the wells: not a fact about this entity

A sentence labelled reported carries a figure a store derives only where the sentence itself says how (a landing
formation "by the formation tops filed", a water figure "an estimate, not a measurement").

Each section ends with `unknown`: what its question asks that no store read here holds. Nothing is guessed, and an
unknown is never filled in from a neighbour.

THE ENTITY IS THE UNIT. Texas reports oil by lease and gas by gas well. A dossier is of one reporting entity: its
production is never split among its wells, and a well that has also reported on another entity is named with that
entity, whose production stays its own and is never added in.

SIMILAR WELLS, BY RULE. A comparison is made only for an entity that is one horizontal well's own: the only well bore
on file for it, or the one left when every other bore on file was plugged before its first month on file with
production (its index's sole_producer), on no other entity. Its like are the horizontals within the design read's
radius that are each their own entity's alone in the same way (so each has a first year that is the well's and nobody
else's), whose first year is on file as a year, that landed in the same formation, and that first produced within
VINTAGE_MONTHS of it; MIN_SIMILAR of them are needed. A first year is on file as a year where its twelve months are
all filed with production in at least oildesign.FIRST_YEAR_MIN_PRODUCING of them, read month by month from the
production store (oildesign.own_first_year): the design read's own test, asked of the well and of each of its like,
because a month not filed is not a zero and a year mostly shut in is not what a well makes. Texas reports oil by
lease, so most horizontals have no first year of their own, and the sentence counts them out loud at each step.

FROM A TRACT. `wells_on(tract)` gives the well bores whose surface location or bottom spot, as RRC holds them, lies
in a polygon, and the horizontals whose two points straddle it, by the straight line between them: reported for the
first two, an estimate for the third, each with its distance to the tract's boundary. `for_tract` then gives one
dossier per entity, and names the bores that report on none. A well bore on a tract's surface is not a well on its
minerals, and the result says so.

NOTHING ON RECORD. A row around the wells that searched its stores and found nothing is a statement: it says nothing
is on record, and what was searched. Its section then lists what such a row leaves open (ABSENCE): a store holds what
its source had published when it was read. A row whose store is not built yet is not known, and is listed as that.

THREE QUESTIONS, BY RULE. Title is always the first. The other two are the first two that apply, in a fixed order
(`_open`), which differs for an entity that made nothing in its last twelve months.

A MONTH HAS A STATE. Filed with a volume, filed with none, and not filed are three things, and a later dump's
correction of a closed month is a fourth; each is counted apart (oilproduction.series).

WHAT IT IS NOT. Not a title opinion, an appraisal, a reserve estimate, a forecast or a statement of anyone's revenue.
RRC's records do not say who owns what. A price beside a volume is context: the price is a statewide average, and the
interest's size, the price realized, deductions, taxes and costs are unknown here. RRC's names for a lease, an
operator or a field are not kept (Ethan, 2026-11-10); the numbers find them in RRC's own records.
"""
from __future__ import annotations

import functools
import json
import os
import statistics as st
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drillingpermits                                                     # noqa: E402
import oilcounties                                                         # noqa: E402
import oildispositions                                                     # noqa: E402
import oiloperators                                                        # noqa: E402
import oilprices                                                           # noqa: E402
import oilproduction                                                       # noqa: E402
import oilwells                                                            # noqa: E402
import pointgrid                                                           # noqa: E402
import protectiondepths                                                    # noqa: E402

BASES = ("reported", "estimate", "calculated", "context")
STREAMS = ("oil", "gas", "cnd", "csg")
UNITS = {"oil": "bbl of oil", "gas": "mcf of gas", "cnd": "bbl of condensate", "csg": "mcf of casinghead gas"}
QUESTIONS = (
    ("asset", "What exactly is the asset or interest being evaluated?"),
    ("wells", "Which wells, underground paths and documented units relate to it?"),
    ("production", "What production is actually reported, for which entity, through which month?"),
    ("similar", "How does it compare with genuinely similar wells?"),
    ("geology", "What do geology and completion evidence support, and what is missing?"),
    ("rights", "Which rights and fractions are documented, and what title questions remain?"),
    ("water", "What water, disposal, power and transport options have evidence behind them?"),
    ("permits", "Which permits, operating issues or closure obligations need investigation?"),
    ("cash", "What cash-flow range follows from the disclosed ownership, price and cost assumptions?"),
    ("open", "Which three unanswered questions could most change the decision?"),
)
P_STORE, W_STORE, C_STORE = "data/oil/production/", "data/oil/wells/", "data/oil/counties/"
D_STORE, O_STORE, X_STORE = "data/oil/dispositions/", "data/oil/operators.json.gz", "data/oil/benchmark_prices.json"
DP_STORE = "data/water/drilling_permits.json.gz"
PD_STORE = "data/water/protection_depths.json.gz"
# the lens's rows that are about an operating issue or an obligation; its other rows are the water around the wells
ISSUE_ROWS = ("drilling_permits", "oilfield_violations", "h8_spills", "orphan_wells", "seismic_response_area",
              "seismicity", "shaking", "oil_gas_wellbores")
AROUND = ("power", "rail", "traffic", "highway", "bridges")   # site lines beside the lens, read at the wells' point
# Each of those lines reads fields a bulk pass stamps on a parcel. pointsite.py gives the fields that can be measured at
# a point from layers held here: the utility's territory, the rail line, the nearest count station, the nearest state
# highway and freeway exit, and the posted or low bridges within five miles. What no held layer can measure at a point
# is listed as not known, with the reason, instead of being left out.
AT_THE_POINT = {"power": "Who serves the meter at that point", "rail": "Rail at that point",
                "traffic": "The counted road nearest that point",
                "highway": "Highway at that point, by TxDOT's roadway inventory",
                "bridges": "Posted or low bridges near that point"}
NOT_AT_A_POINT = {
    "power": "the distance to a transmission line or a substation, the nearest power plant and the county's "
             "interconnection queue: no statewide layer of them is held here to measure a point against",
    "highway": "the roads a truck would take between that point and the highway, the time the drive takes and any load "
               "limit posted on a road: the highway layer holds the interstate, US and state systems and no "
               "farm-to-market, ranch or county road, and nothing here routes a truck",
}
WELLS_LISTED = 12
PERMITS_LISTED = 4                                    # of an entity's own permits, how many the sentence spells out
HISTORY_LISTED = 4                                    # of an entity's well bores, how many have their dates spelled out
# The wells store's dates of a well bore and how a dossier says each: the first four are the Full Wellbore file's, in
# the words of RRC's Well Bore System user's guide (WB-ORIG-COMPL-DATE, WB-DRL-COMPL-DATE, WB-COMPL-DATE and
# WB-W2-G1-DATE); the "current" filing is the wells store's, the latest with perforations, else the latest.
BORE_DATES = (("orig_compl", "originally completed (the date its W-2 or G-1 reported)"),
              ("drl_compl", "drilling completed (its current completion filing)"),
              ("compl", "completed (its current completion filing)"),
              ("w2g1", "its current completion filing's form received by RRC's district office"))
# Another completion filing's three dates, in the order the wells store keeps them under "filings"; {} is which filing.
FILING_DATES = ("form received by RRC's district office ({})", "completed ({})", "drilling completed ({})")
# The codes on a plugging record, a Rule 14(b)(2) extension and an H-15, in the words of RRC's guide to the Full
# Wellbore file (oil-dossier.md quotes each as the guide prints it; an H-15 status is kept here as printed).
PLUG_TYPE = {"O": "oil", "G": "gas", "D": "dry hole", "S": "service"}
EXT_STATUS = {"A": "approved", "C": "cancelled", "D": "denied", "E": "expired"}
H15_STATUS = {"A": "H15 filed was APPROVED", "C": "Wellbore status has changed and bore is now COMPLIANT",
              "D": "H15 is DELINQUENT", "N": "H15 was filed but not APPROVED", "P": "H15 APPROVAL is PENDING",
              "W": "A W3A plugging extension was filed for the wellbore", "U": "UIC H5 Violation",
              "E": "H15 no test proj ext", "X": "Denied W1X application due to invalid H5 Test."}
H15_TEST = {"F": "fluid level test", "M": "mechanical integrity test"}
# The point a well bore's elevation was measured from (WB-ELEVATION-CODE), by the guide's names for its values
# (WB-GROUND-LEVEL, WB-DERRICK-FLOOR, WB-KELLY-BUSHING, WB-ROTARY-TABLE, WB-GROUND).
ELEV_FROM = {"GL": "ground level", "DF": "the derrick floor", "KB": "the kelly bushing", "RT": "the rotary table",
             "GR": "the ground"}
LISTED = 4                                            # of an entity's bores with a record of a kind, how many a sentence spells out
VINTAGE_MONTHS = 24                                   # a similar well first produced within this many months
MIN_SIMILAR = 5                                       # and a comparison is said from this many of them
P5_ACTIVE = "A"                                       # the P-5 status the operators store's code table gives as active
TRACT_REACH_MI = 5.0                                  # how far past a tract a bore's surface location is looked for
FT_PER_M = 1 / 0.3048
ABSENCE = ("whether there is something the sources behind the rows with nothing on record never recorded: an absence "
           "in a store is what its source had published by the date it was read, not a finding that nothing is there")


def _st(says: str, basis: str, stores: dict[str, str | None], detail: Any = None) -> dict[str, Any]:
    out: dict[str, Any] = {"says": says, "basis": basis, "stores": stores}
    if detail is not None:
        out["detail"] = detail
    return out


def _n(x: int | float) -> str:
    return f"{x:,.0f}"


def _api(a: str) -> str:
    """An eight-digit API number as RRC prints a Texas one: 42, the county code, the well's number."""
    return f"42-{a[:3]}-{a[3:]}"


def _s(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def _months_apart(a: str, b: str) -> int:
    return abs((int(a[:4]) - int(b[:4])) * 12 + int(a[5:7]) - int(b[5:7]))


def _dates() -> dict[str, str | None]:
    """{store path: the date its source was read}, each from the store's own record."""
    wm = oilwells.meta() or {}
    return {P_STORE: oilproduction.meta().get("retrieved"), C_STORE: oilcounties.meta().get("retrieved"),
            D_STORE: oildispositions.meta().get("retrieved"), O_STORE: oiloperators.meta().get("retrieved"),
            X_STORE: oilprices.meta().get("retrieved"), W_STORE: wm.get("retrieved") or wm.get("built"),
            DP_STORE: drillingpermits.meta().get("retrieved"), PD_STORE: protectiondepths.meta().get("retrieved")}


def _d(*paths: str) -> dict[str, str | None]:
    ds = _dates()
    return {p: ds.get(p) for p in paths}


@functools.lru_cache(maxsize=16)
def _county_wells(cc: str) -> dict[str, dict]:
    return {w["api"]: w for w in (oilwells.county(cc) or [])}


def _well(api: str) -> dict | None:
    return _county_wells(api[:3]).get(api)


def reload() -> None:
    for f in (_county_wells, _county_features, _county_names, _county_shapes):
        f.cache_clear()


def _sole(api: str) -> bool:
    """Whether the one entity the well bore reports on is that bore's alone, by the production store's index, which
    joins the dump's completion table to the Full Wellbore file's filings: the only bore on file for it, or the one the
    index names as its sole_producer, every other bore on file plugged before its first month on file with
    production."""
    ents = oilproduction.entities_of([api])
    return len(ents) == 1 and oilproduction.alone_on(api) == list(ents)


def _place(county: str) -> str:
    """A county number in words: the county's name from the boundary file where RRC's list gives the number a FIPS
    code, RRC's own label (an offshore area's) where it gives none."""
    rec = (oilcounties.meta().get("counties") or {}).get(county) or {}
    if not rec.get("name"):
        return f"RRC county number {county}"
    name = _county_names().get(str(rec.get("fips") or ""))
    if name:
        return f"{name} County (RRC county number {county})"
    return (f"{rec['name']}, as RRC's list prints it (RRC county number {county}"
            + (", an offshore area" if rec.get("onshore") == "N" else "") + ")")


def _asset(key: str, ix: dict, rows: list[dict]) -> dict:
    oil = key[0] == "O"
    dd, num = key[2:4], key[5:]
    pm = oilproduction.meta()
    district = (pm.get("districts") or {}).get(dd)
    out = [_st((f"An oil lease, RRC lease number {num}" if oil else f"A gas well, RRC gas identification number {num}")
               + (f", in RRC's district {district}" if district else "")
               + f" (the production dump's district number {dd}). Its key in the stores is {key}.",
               "reported", _d(P_STORE))]
    ctys = oilcounties.counties_of(key)
    main = "oil" if oil else "gas"
    if len(ctys) == 1:
        out.append(_st(f"RRC's county table puts its wells in {_place(ctys[0])}.", "reported", _d(C_STORE)))
    elif ctys:
        sh = oilcounties.shares(key, main)
        parts = (", ".join(f"{_place(c)} with {100 * f:.0f}%" for c, f in sh["counties"].items()) if sh
                 else ", ".join(_place(c) for c in ctys))
        out.append(_st(f"RRC's county table puts its wells in {len(ctys)} counties: {parts}"
                       + (f" of its {UNITS[main].split(' of ')[1]} since 1993. The lease is reported whole; the split "
                          "between counties is RRC's estimate from allowables and potentials, not a report." if sh else "."),
                       "estimate" if sh else "reported", _d(C_STORE), {"shares": sh}))
    elif ix.get("cc") and ix["cc"] != "000":
        out.append(_st(f"RRC's county table does not list it; most of its wells' API numbers carry county code {ix['cc']}.",
                       "reported", _d(P_STORE)))
    ops = oiloperators.of_entity(key)
    if ops:
        cur = ops[-1]
        o = cur["operator"]
        p5 = o.get("p5") or {}
        s = f"Operator number {o['number']} has been the operator on its reports since {cur['from']}"
        if p5.get("status"):
            s += (f". RRC's P-5 status for that number is {p5['status']}"
                  + (f", {p5['status_means']}" if p5.get("status_means") else ", a status no RRC document read here defines")
                  + (f", its last P-5 filed {p5['last_filed']}" if p5.get("last_filed") else ""))
        elif "p5" in o:
            s += ". RRC's operator table in the dump does not hold that number"
        s += f" (the dump listed {oiloperators.meta().get('published')})."
        out.append(_st(s, "reported", _d(P_STORE, O_STORE), {"operator": o}))
        rp = o.get("reported")
        if rp:
            out.append(_st(f"In the twelve months {rp['from']} to {rp['to']} that operator number reported on "
                           f"{_s(rp['oil_leases'], 'oil lease', 'oil leases')} and "
                           f"{_s(rp['gas_wells'], 'gas well', 'gas wells')} in {_s(rp['counties'], 'county', 'counties')}.",
                           "calculated", _d(O_STORE)))
        if len(ops) > 1:
            out.append(_st(f"{len(ops)} operator numbers have reported it since {rows[0]['month'] if rows else ops[0]['from']}: "
                           + ", ".join(f"{x['operator']['number']} from {x['from']}" for x in ops)
                           + ". A change of operator is a change on the same entity; its months are counted once.",
                           "reported", _d(P_STORE), {"operators": [[x["from"], x["operator"]["number"]] for x in ops]}))
    unknown = ["the interest being evaluated (working, royalty, overriding royalty or mineral) and its size: whoever asks "
               "supplies it, and title proves it; RRC's records do not",
               "the lease's acreage, tracts and legal description: in the county's records and RRC's own lease files, "
               "none read here",
               "RRC's names for the lease and its operator: not kept; the numbers above find them in RRC's records"]
    return {"statements": out, "unknown": unknown}


def _events(w: dict | None, permits: list[dict]) -> list[dict]:
    """A well bore's dated events as its records give them, in date order: [{"date", "what", "store"}]. `w` is its
    record in the wells store (None where that holds none) and `permits` its permits in the permits store. Each date
    is the event's, as an operator reported it or RRC filed it; the day a filing was first read here is not an event
    and is not kept. Dates on one day keep the order they are read in: the permit, the spud date, then the file's.
    A date the record gives only to the month (the shut-in date) follows the days of its month."""
    ev: list[dict] = []
    for p in permits:
        if p.get("issued"):
            ev.append({"date": p["issued"], "what": f"drilling permit {p['permit']} issued", "store": DP_STORE})
        if p.get("spud"):
            ev.append({"date": p["spud"], "what": f"spud date (permit {p['permit']})", "store": DP_STORE})
    w = w or {}
    for k, what in BORE_DATES:
        if w.get(k):
            ev.append({"date": w[k], "what": what, "store": W_STORE})
    current = [w.get("w2g1"), w.get("compl"), w.get("drl_compl")]
    filings = [list(f) for f in w.get("filings") or []]
    said = {(j, d) for j, d in enumerate(current) if d}       # a date two filings share is said once, the current's first
    for i, f in enumerate(filings):
        if f != current:
            which = f"completion filing {i + 1} of {len(filings)}"
            for j, d in enumerate(f):
                if d and (j, d) not in said:
                    said.add((j, d))
                    ev.append({"date": d, "what": FILING_DATES[j].format(which), "store": W_STORE})
    for on, w3, ty in w.get("plugs") or []:
        if on:
            ev.append({"date": on, "what": "plugged, the date its W-3 reports"
                       + (f" (type of well at the time: {PLUG_TYPE[ty]})" if ty in PLUG_TYPE else ""), "store": W_STORE})
        if w3:
            ev.append({"date": w3, "what": "its W-3 plugging report received in RRC's district office", "store": W_STORE})
    fr = w.get("frac") or {}
    if fr.get("end"):
        ev.append({"date": fr["end"], "what": "frac job ended, as disclosed to FracFocus", "store": W_STORE})
    elif fr.get("start"):
        ev.append({"date": fr["start"], "what": "frac job began, as disclosed to FracFocus", "store": W_STORE})
    t = w.get("test") or {}
    if t.get("date"):
        ev.append({"date": t["date"], "what": f"latest test on file ({t.get('form') or 'W-10 or G-10'})", "store": W_STORE})
    if w.get("shut_in"):
        ev.append({"date": w["shut_in"], "what": "shut-in date (in RRC's guide to the file, the date that all wells in "
                   "the well bore have been inactive)", "store": W_STORE})
    ev.sort(key=lambda e: e["date"] if len(e["date"]) > 7 else e["date"] + "-99")
    return ev


def _drilled_after(w: dict | None) -> list[str]:
    """What a bore's drilling-completed date is later than, of the dates a hole's drilling comes before: its frac
    job's end and the completion date on the same filing. The wells store keeps the current filing's dates, the latest
    filing's with perforations, so the date can be a later operation's; it is said where found and not smoothed away."""
    w = w or {}
    dc = w.get("drl_compl")
    return [what for what, d in (("its frac job's end", (w.get("frac") or {}).get("end")),
                                 ("the completion date on the same filing", w.get("compl"))) if dc and d and dc > d]


def _history(apis: list[str], records: dict[str, dict | None], permits: dict[str, list[dict]]) -> tuple[list[dict], list[str]]:
    """(statements, what is not known) on the dates of an entity's well bores: for each of the first HISTORY_LISTED
    with a date on record, its events in date order (`_events`); the rest in the last statement's detail; and, for
    an entity of more bores than that, the span of their spud and completion dates first. A bore with a spud date and
    no completion date is never said to be uncompleted: the file not holding a date is all that is known."""
    hist = {a: ev for a in apis if (ev := _events(records.get(a), permits.get(a) or []))}
    if not hist:
        return [], (["a date for any of its well bores: neither the wells store nor the permits store holds one"]
                    if apis else [])

    def opened(evs: list[dict]) -> dict[str, str | None]:
        return _d(*sorted({e["store"] for e in evs}))

    out: list[dict] = []
    order = sorted(hist)
    if len(order) > HISTORY_LISTED:
        spans = []
        for what, said in (("spud date", "spud dates"),
                           ("completed (its current", "completion dates on their current filings")):
            ds = sorted(e["date"] for ev in hist.values() for e in ev if e["what"].startswith(what))
            if ds:
                n = sum(1 for ev in hist.values() if any(e["what"].startswith(what) for e in ev))
                spans.append(f"{said} from {ds[0]} to {ds[-1]} ({_s(n, 'bore', 'bores')})")
        if spans:
            out.append(_st(f"Of its {len(apis):,} well bores, {len(order):,} have a date on record: " + "; ".join(spans)
                           + ".", "calculated", opened([e for ev in hist.values() for e in ev]), {"bores": len(order)}))
    for a in order[:HISTORY_LISTED]:
        ev = hist[a]
        w = records.get(a) or {}
        says = (f"API {_api(a)}, its dates as each record gives them, in date order: "
                + "; ".join(f"{e['date']} {e['what']}" for e in ev) + ".")
        if any(e["what"].startswith("spud date") for e in ev) and not (w.get("orig_compl") or w.get("compl")):
            says += (" No completion date is on file for it in the Full Wellbore file; that is not a finding that it "
                     "is uncompleted.")
        later = _drilled_after(w)
        if later:
            says += (" Its current filing's drilling-completed date is later than " + " and ".join(later) + "; the "
                     "dates are each record's own and are not reconciled here.")
        out.append(_st(says, "reported", opened(ev), {"api": a, "events": ev, **({"drilled_after": later} if later else {})}))
    rest = order[HISTORY_LISTED:]
    if rest:
        odd = {a: later for a in rest if (later := _drilled_after(records.get(a)))}
        out.append(_st(f"The dates of its other {_s(len(rest), 'well bore', 'well bores')} are in this dossier's detail, "
                       "read the same way."
                       + (f" {_s(len(odd), 'has', 'have')} a current filing whose drilling-completed date is later "
                          "than the frac job's end or the completion date on the same filing; the dates are each "
                          "record's own and are not reconciled here." if odd else ""), "reported",
                       opened([e for a in rest for e in hist[a]]),
                       {"history": {a: hist[a] for a in rest}, **({"drilled_after": odd} if odd else {})}))
    unknown = []
    if len(hist) < len(apis):
        unknown.append(f"a date for {_s(len(apis) - len(hist), 'well bore', 'well bores')} of its {len(apis):,}: neither "
                       "the wells store nor the permits store holds one")
    npl = sum(1 for a in apis if (records.get(a) or {}).get("plugged")
              and not any(p[0] for p in (records.get(a) or {}).get("plugs") or []))
    if npl:
        unknown.append(f"when its {_s(npl, 'well bore', 'well bores')} marked plugged with no date plugged on file "
                       f"{'was' if npl == 1 else 'were'} plugged: the Full Wellbore file gives the mark and no date")
    unknown.append("what work each completion filing reports, a recompletion among them: the wells store keeps a "
                   "filing's dates and not its kind")
    unknown.append("the day each filing was first read here: a date above is the event's as reported or, for the form "
                   "received, the day it reached RRC's district office, and no first-seen date is kept")
    return out, unknown


def _wells(key: str, ix: dict) -> dict:
    apis = list(ix.get("wells") or [])
    found = [(a, _well(a)) for a in apis]
    held = [w for _a, w in found if w]
    out: list[dict] = []
    unknown = ["the path of each bore between its surface and bottom-hole points: no directional survey is read",
               "the pooled unit, production sharing agreement or allocation behind a horizontal, and the tracts it "
               "crosses: RRC's plats and the county's records hold them, none read here"]
    if not apis:
        unknown.insert(0, "its wells: no well bore is on file for it in the dump's completion table or RRC's Full "
                          "Wellbore file")
        return {"statements": out, "unknown": unknown, "wells": []}
    nh = sum(1 for w in held if w.get("horizontal"))
    npl = sum(1 for w in held if w.get("plugged"))
    nsi = sum(1 for w in held if w.get("shut_in"))
    s = (f"{len(apis)} well bore{'s are' if len(apis) != 1 else ' is'} on file for it (API "
         + ", ".join(_api(a) for a in apis[:WELLS_LISTED])
         + (f" and {len(apis) - WELLS_LISTED} more" if len(apis) > WELLS_LISTED else "") + ")")
    bits = [f"{nh} horizontal" if nh else "", f"{npl} marked plugged" if npl else "",
            f"{nsi} with a shut-in date" if nsi else ""]
    bits = [b for b in bits if b]
    out.append(_st(s + (": " + ", ".join(bits) if bits else "")
                   + (f"; {len(apis) - len(held)} of them have no position in the wells store" if len(held) < len(apis) else "")
                   + ".", "reported", _d(P_STORE, W_STORE)))
    late = ix.get("sole_from")
    if late:
        out.append(_st(f"From {late['from']}, its months on file are API {_api(late['api'])}'s alone: every other "
                       "well bore on file for it was plugged by then, by its own records (marked plugged, its latest "
                       "date plugged before that month, and no filing of its after that date).",
                       "calculated", _d(P_STORE, W_STORE), {"sole_from": late}))
    one = ix.get("sole_producer")
    if one:
        first = ix.get("first_produced")
        out.append(_st(f"Its months on file are API {_api(one)}'s alone: every other well bore on file for it was "
                       f"plugged before its first month on file with production, {first}, by its own records (marked "
                       "plugged, its latest date plugged before that month, and no filing of its after that date).",
                       "calculated", _d(P_STORE, W_STORE), {"sole_producer": one, "first_produced": first}))
    wells = []
    for a, w in found:
        also = sorted(k for k in oilproduction.entities_of([a]) if k != key)
        rec: dict[str, Any] = {"api": a, "also_on": also}
        if w:
            for k in ("horizontal", "lateral_ft", "td", "orig_compl", "compl", "plugged", "shut_in", "allocation", "psa",
                      "lat", "lon", "plugs", "ext", "h15", "dir_survey", "permits", "elev"):
                if w.get(k) is not None:
                    rec[k] = w[k]
        wells.append(rec)
    shared = [r for r in wells if r["also_on"]]
    if shared:
        ex = "; ".join(f"API {_api(r['api'])} also on {', '.join(r['also_on'][:3])}" for r in shared[:3])
        out.append(_st(f"{len(shared)} of them {'have' if len(shared) != 1 else 'has'} also reported on another entity "
                       f"({ex}{'; and others' if len(shared) > 3 else ''}). Each entity's production is its own; none "
                       "of another entity's is in this dossier.", "reported", _d(P_STORE)))
    flags = [(sum(1 for r in wells if r.get("allocation")), "allocation"),
             (sum(1 for r in wells if r.get("psa")), "production sharing agreement")]
    for n, what in flags:
        if n:
            out.append(_st(f"{n} of its well bores carr{'y' if n != 1 else 'ies'} RRC's {what} flag on a completion "
                           "filing in the Full Wellbore file.", "reported", _d(W_STORE)))
    if held:
        surveyed = [r["api"] for r in wells if r.get("dir_survey")]
        hz = [r for r in wells if r.get("horizontal")]
        if not surveyed:
            marks = "marks no directional survey as filed for " + ("its well bore" if len(apis) == 1 else
                                                                   f"any of its {len(apis)} well bores")
        elif len(apis) == 1:
            marks = "marks a directional survey as filed for its well bore"
        else:
            marks = (f"marks a directional survey as filed for {len(surveyed)} of its {len(apis)} well bores"
                     + (f", {sum(1 for r in hz if r.get('dir_survey'))} of its {len(hz)} horizontal" if hz else ""))
        out.append(_st(f"RRC's Full Wellbore file {marks}. The mark says whether a survey is on file at RRC; no survey "
                       "is read here.", "reported", _d(W_STORE), {"apis": surveyed}))
        elev = _elevations(wells)
        if elev:
            out.append(elev)
    dated, undated = _history(apis, dict(found), drillingpermits.of(apis))
    return {"statements": out + dated, "unknown": unknown + undated, "wells": wells}


def _elevations(wells: list[dict]) -> dict | None:
    """The elevation the wells store keeps for each of an entity's bores, the latest filing's that gives one: feet above
    mean sea level (WB-ELEVATION) and the point it was measured from (ELEV_FROM). None where no bore has one."""
    el = {r["api"]: r["elev"] for r in wells if r.get("elev")}
    if not el:
        return None
    ft = sorted(e[0] for e in el.values())
    if len(wells) == 1:
        f0, ref = next(iter(el.values()))
        point = f"measured from {ELEV_FROM[ref]}" if ref in ELEV_FROM else "without the point it was measured from"
        says = (f"RRC's Full Wellbore file gives its well bore's elevation as {_n(f0)} ft above mean sea level, "
                f"from the latest filing that gives one, {point}.")
    else:
        by: dict[str, int] = {}
        for e in el.values():
            k = ELEV_FROM.get(e[1] or "", "")
            by[k] = by.get(k, 0) + 1
        parts = [f"{c} from {k}" for k, c in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])) if k]
        parts = ([f"{parts[0].split(' ', 1)[0]} measured {parts[0].split(' ', 1)[1]}"] + parts[1:] if parts else [])
        parts += [f"{by['']} with no point given"] if by.get("") else []
        n = len(wells)
        whose = ((("both" if n == 2 else f"all {n}") + " of its well bores") if len(el) == n
                 else f"{len(el)} of its {n} well bores")
        span = f"{_n(ft[0])} ft" if ft[0] == ft[-1] else f"from {_n(ft[0])} to {_n(ft[-1])} ft"
        if len(by) == 1:                  # one point for all, or none for any
            tail = (f"each measured from {next(iter(by))}" if "" not in by
                    else "the point each was measured from not given")
        else:
            tail = ", ".join(parts[:-1]) + " and " + parts[-1]
        says = (f"RRC's Full Wellbore file gives an elevation for {whose}, each from the latest filing that gives one: "
                f"{span} above mean sea level, {tail}.")
    return _st(says, "reported", _d(W_STORE), {"elevations": el})


def _year_table(rows: list[dict]) -> dict[int, dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    for r in rows:
        y = out.setdefault(int(r["month"][:4]), {"filed": 0, "not_filed": 0, **{s: 0 for s in STREAMS}})
        if r["state"] == "filed":
            y["filed"] += 1
            for s in STREAMS:
                y[s] += r[s] or 0
        else:
            y["not_filed"] += 1
    return out


def _change(rows: list[dict], mine: tuple[str, str], lease: bool = False) -> dict | str:
    """The twelve months to an entity's last filed month against the twelve before: a statement where all twenty-four
    are filed, else the reason no comparison is made, for the section's list of what is not known. The months of
    cycle after the last filed one are set aside and counted in the sentence: reports reach RRC after the month they
    are of. It is arithmetic on two years of reports and says so: a decline curve is a model, and an outage, a
    workover or a late report moves a year's sum, as does a well put on an oil lease or taken off it (`lease`)."""
    since = 0
    while since < len(rows) and rows[-1 - since]["state"] != "filed":
        since += 1
    core = rows[:len(rows) - since]
    if not core:
        return "the change from one year to the next: no month of its reporting cycle is filed"
    if len(core) < 24:
        return (f"the change from one year to the next: its reporting cycle runs {_s(len(core), 'month', 'months')} to "
                "its last filed month, fewer than twenty-four")
    last, prev = core[-12:], core[-24:-12]
    nf = [r["month"] for r in prev + last if r["state"] != "filed"]
    if nf:
        return (f"the change from one year to the next: of the twenty-four months to {last[-1]['month']}, its last "
                f"filed month, {_s(len(nf), 'is', 'are')} not filed ({', '.join(nf[:4])}{' and others' if len(nf) > 4 else ''}), "
                "and a year with a month missing is not compared")
    a = {s: sum(r[s] or 0 for r in last) for s in STREAMS}
    b = {s: sum(r[s] or 0 for r in prev) for s in STREAMS}
    late = (f", its last filed month ({_s(since, 'month', 'months')} of cycle since {'is' if since == 1 else 'are'} "
            "not filed)" if since else "")
    span = (f"The twelve months to {last[-1]['month']}{late}{',' if since else ''} against the twelve before "
            f"({prev[0]['month']} to {prev[-1]['month']}), all twenty-four filed")
    detail = {"to": last[-1]["month"], "these12": a, "previous12": b, "not_filed_since": since}
    parts, pct = [], {}
    for s in mine:
        if not (a[s] or b[s]):
            continue
        if not b[s]:
            parts.append(f"{_n(a[s])} {UNITS[s]} against none")
            continue
        p = (a[s] - b[s]) / b[s] * 100
        pct[s] = round(p, 1)
        how = ("the same to the nearest percent" if round(p) == 0 else
               f"{a[s] / b[s]:.1f} times as much" if p > 100 else f"{'up' if p > 0 else 'down'} {abs(p):.0f}%")
        parts.append(f"{_n(a[s])} {UNITS[s]} against {_n(b[s])}, {how}")
    if not parts:
        return _st(f"{span}: nothing was produced in either.", "calculated", _d(P_STORE), detail)
    return _st(f"{span}: " + "; ".join(parts) + ". That is arithmetic on two years of reports, not a decline curve: "
               + ("a well put on the lease or taken off it, " if lease else "") + "an outage, a workover or a late "
               "report moves it.", "calculated", _d(P_STORE), {**detail, "change_pct": pct})


def _production(key: str, rows: list[dict]) -> dict:
    pm = oilproduction.meta()
    mine = ("oil", "csg") if key[0] == "O" else ("gas", "cnd")
    out: list[dict] = []
    unknown = ["production before January 1993: the dump begins there",
               "produced water by month: Texas does not report it; a test day's water is in the completion section"]
    filed = [r for r in rows if r["state"] == "filed"]
    notf = [r for r in rows if r["state"] != "filed"]
    empty = [r for r in filed if not any(r[s] for s in STREAMS)]
    revised = [r for r in rows if r.get("revised")]
    if not rows:
        return {"statements": out, "unknown": ["any month: the production store holds none for it"] + unknown, "years": {}}
    out.append(_st(f"Its reporting cycle in the store runs {rows[0]['month']} to {rows[-1]['month']}: {len(rows)} months, "
                   f"{len(filed)} filed ({len(empty)} of them filed with nothing produced) and {len(notf)} not filed. A "
                   f"month not filed is not a zero. The store holds reports through {pm.get('latest_month')}, from the dump "
                   f"listed {pm.get('published')}.", "reported", _d(P_STORE),
                   {"months": len(rows), "filed": len(filed), "filed_with_nothing": len(empty), "not_filed": len(notf)}))
    tot = {s: sum(r[s] or 0 for r in filed) for s in STREAMS}
    if any(tot.values()):
        out.append(_st("Summed over its filed months since " + rows[0]["month"] + ": "
                       + " and ".join(f"{_n(tot[s])} {UNITS[s]}" for s in mine)
                       + "".join(f", with {_n(tot[s])} {UNITS[s]}" for s in STREAMS if s not in mine and tot[s]) + ".",
                       "calculated", _d(P_STORE), {"totals": tot}))
    last = rows[-12:]
    lf = [r for r in last if r["state"] == "filed"]
    l12 = {s: sum(r[s] or 0 for r in lf) for s in STREAMS}
    out.append(_st(f"In its last twelve months of cycle ({last[0]['month']} to {last[-1]['month']}): "
                   + " and ".join(f"{_n(l12[s])} {UNITS[s]}" for s in mine)
                   + f" over {len(lf)} filed month{'s' if len(lf) != 1 else ''}"
                   + (f"; {len(last) - len(lf)} not filed" if len(lf) < len(last) else "") + ".",
                   "calculated", _d(P_STORE), {"last12": l12, "filed": len(lf), "not_filed": len(last) - len(lf)}))
    change = _change(rows, mine, key[0] == "O")
    if isinstance(change, dict):
        out.append(change)
    else:
        unknown.append(change)
    odd = [r for r in notf if any(r[s] for s in STREAMS)]
    if odd:
        out.append(_st(f"{len(odd)} month{'s' if len(odd) != 1 else ''} RRC flags not filed carr{'y' if len(odd) != 1 else 'ies'} "
                       f"a figure all the same ({', '.join(r['month'] for r in odd[:4])}); kept as found and not added "
                       "to the sums above.", "reported", _d(P_STORE)))
    if revised:
        out.append(_st(f"{len(revised)} closed month{'s' if len(revised) != 1 else ''} a later dump changed "
                       f"({', '.join(r['month'] for r in revised[:4])}{' and others' if len(revised) > 4 else ''}): the "
                       "figure that is now RRC's is used, and the one before is kept in the store's log.",
                       "reported", _d(P_STORE)))
    dy = oildispositions.by_year(key)
    full = [y for y in sorted(dy) if str(y) < str(pm.get("latest_month") or "")[:4]]
    if full:
        y = full[-1]
        top = sorted(((v, c) for c, v in dy[y].items() if v), reverse=True)[:4]
        if top:
            out.append(_st(f"Where it went in {y}, the latest full calendar year with a disposition on file for it, by "
                           "RRC's disposition codes: "
                           + "; ".join(f"{_n(v)} {(oildispositions.meta()['codes'].get(c) or {}).get('unit', '')} "
                                       f"{oildispositions.what(c) or 'under code ' + c}" for v, c in top) + ".",
                           "reported", _d(D_STORE), {"year": y, "codes": dy[y]}))
    return {"statements": out, "unknown": unknown, "years": _year_table(rows)}


def _similar(key: str, wells: list[dict]) -> dict:
    """Only where the entity is one horizontal well's own (see SIMILAR WELLS, BY RULE): its first twelve months in BOE
    per 1,000 ft of lateral beside those of its like, with the count of wells each test left."""
    import oildesign                                                       # here: it reads the wells store's reader
    unknown = ["how the comparison would change with each well's completion design and spacing: the design read speaks "
               "to those at a parcel, and nothing is said of them here"]
    one = (oilproduction.entity(key) or {}).get("sole_producer")
    mine = [r for r in wells if r["api"] == one] if one else wells
    if len(mine) != 1:
        return {"statements": [], "unknown": [
            ("a like-for-like comparison: it is a lease of several wells, reported as one, and Texas does not report "
             "which well made what" if len(wells) > 1 else "a comparison: no well is on file for it")] + unknown}
    r = mine[0]
    w = _well(r["api"])
    if not w or not w.get("horizontal") or r["also_on"]:
        return {"statements": [], "unknown": [
            "a like-for-like comparison: " + ("its well has also reported on another entity" if r["also_on"] else
                                              "its well is not a horizontal, and only horizontals are compared here")]
            + unknown}
    own = oildesign.first_year_boe_per_kft(w)
    first = str((w.get("production") or {}).get("first") or "")
    year = oildesign.own_first_year(w["api"], first) if own and first else None
    whole = oildesign.first_year_on_file(year)
    need = oildesign.FIRST_YEAR_MIN_PRODUCING
    mine = oilwells.landing(w["lat"], w["lon"], w)
    near = oilwells.within(w["lat"], w["lon"], oildesign.RADIUS_MI * oilwells.MILE_M) or []
    hz = [(d, x) for d, x in near if x.get("horizontal") and x["api"] != w["api"]]
    alone = [(d, x, b) for d, x in hz for b in [oildesign.first_year_boe_per_kft(x)] if b and _sole(x["api"])]
    left = sum(1 for _d, x, _b in alone if any(len(ws) > 1 for ws in oilproduction.entities_of([x["api"]]).values()))
    cand = [(d, x, b) for d, x, b in alone if oildesign.first_year_on_file(
        oildesign.own_first_year(x["api"], str((x.get("production") or {}).get("first") or "")))]
    lands = oildesign.offset_landings(w["lat"], w["lon"], cand) if cand else []
    in_form = [(x, b) for (_d0, x, b), land in zip(cand, lands) if mine and land == mine]
    same = [b for x, b in in_form
            if first and _months_apart(str((x.get("production") or {}).get("first") or first), first) <= VINTAGE_MONTHS]
    counts = {"other_horizontals_within_the_radius": len(hz), "with_a_first_year_of_their_own": len(alone),
              "with_that_year_on_file_as_a_year": len(cand),
              "landed_in_the_same_formation": len(in_form), "first_produced_within_the_window": len(same)}
    where = (mine if mine.startswith(("below ", "above ")) else "in the " + mine) if mine else None
    funnel = (f"Of the {_s(len(hz), 'other horizontal', 'other horizontals')} within {oildesign.RADIUS_MI:g} mi of it, "
              f"{len(alone):,} {'is' if len(alone) == 1 else 'are'} the only well bore of "
              f"{'its' if len(alone) == 1 else 'their'} own entity"
              + (f" ({left:,} of them the one left on it when every other was plugged before its first month on "
                 "file with production)" if left else "")
              + " with a first year and a lateral length on file "
              "(Texas reports oil by lease, so a well that shares its lease has no first year of its own), "
              f"{len(cand):,} of those with all twelve months of that year filed and production in at least {need} of "
              "them"
              + (f", {len(in_form):,} of those landed {where} as it did, by the formation tops filed for each well "
                 f"and around it, and {len(same):,} of those first produced within {VINTAGE_MONTHS} months of it."
                 if where else "."))
    out: list[dict] = []
    if own and whole and year and where and len(same) >= MIN_SIMILAR:
        q = st.quantiles(same, n=4)
        out.append(_st(f"Its first twelve months made {_n(own)} BOE per 1,000 ft of lateral (gas at 6 mcf to the "
                       f"barrel), all twelve filed and {year[1]} of them with production. "
                       f"The {len(same)} wells like it made a median {_n(st.median(same))}, the middle half {_n(q[0])} "
                       f"to {_n(q[2])}. {funnel}", "calculated", _d(P_STORE, W_STORE),
                       {"own": own, "own_months_filed": year[0], "own_months_with_production": year[1],
                        "median": st.median(same), "q1": q[0], "q3": q[2], "landing": mine, **counts}))
    else:
        why = ("its own first twelve months are not on file for the well alone with a lateral length" if not own else
               "its own first twelve months could not be read month by month from the entity it reports on, whose "
               "first month filed with production is another" if year is None else
               f"its own first twelve months are not on file as a year: {year[0]} of the twelve filed and {year[1]} "
               f"with production, where a first year is read only with all twelve filed and at least {need} producing"
               if not whole else
               "the formation it landed in could not be read from the formation tops filed for it and around it"
               if not where else
               f"{_s(len(same), 'well like it is', 'wells like it are')} fewer than the {MIN_SIMILAR} a comparison is "
               "said from")
        unknown.insert(0, f"a like-for-like comparison: {why}. {funnel}")
    return {"statements": out, "unknown": unknown, "counts": counts}


def _geology(wells: list[dict]) -> dict:
    out: list[dict] = []
    for r in wells[:WELLS_LISTED]:
        w = _well(r["api"])
        if not w:
            continue
        hz = bool(w.get("horizontal"))
        bits = [f"total depth {_n(w['td'])} ft" + (" (true vertical)" if hz else "") if w.get("td") else None,
                f"completed {w.get('compl') or w.get('orig_compl')}" if (w.get("compl") or w.get("orig_compl")) else None]
        if hz:
            land = oilwells.landing(w["lat"], w["lon"], w)
            bits += [f"a horizontal with {_n(w['lateral_ft'])} ft of lateral" if w.get("lateral_ft") else "a horizontal",
                     ("landed " + (land if land.startswith(("below ", "above ")) else "in the " + land)
                      + " by the formation tops filed for it and around it") if land else None]
        bits += [oilwells.casing_phrase(w) and f"casing {oilwells.casing_phrase(w)}", oilwells.frac_phrase(w),
                 oilwells.pc_phrase(w), oilwells.test_phrase(w)]
        bits = [b for b in bits if b]
        if bits:
            out.append(_st(f"API {_api(r['api'])}: " + "; ".join(bits) + ".", "reported", _d(W_STORE)))
    unknown = ["open-hole logs, cores, pressure and fluid analyses, and the operator's own interpretation: none is read here",
               "the formation a vertical well produces from beyond its perforated interval and the tops its filings record"]
    if len(wells) > WELLS_LISTED:
        unknown.insert(0, f"the other {len(wells) - WELLS_LISTED} well bores' records, held in the wells store and not "
                          "listed here")
    return {"statements": out, "unknown": unknown}


def _rights() -> dict:
    return {"statements": [_st("RRC's records name an operator by number for each month and say nothing of who owns the "
                               "minerals, the lease or the production. No deed, lease, division order or title opinion is "
                               "read into this dossier.", "reported", _d(P_STORE))],
            "unknown": ["the mineral owners of each tract and their fractions",
                        "the lease's terms: royalty, primary term, depth and acreage limits, and whether it is held by "
                        "production",
                        "the working interest and net revenue interest of any party, and any overriding royalty",
                        "the unit or agreement that joins tracts under a horizontal, and each tract's share in it",
                        "liens, unreleased leases and gaps in the chain of title"]}


@functools.lru_cache(maxsize=1)
def _county_features() -> list[dict]:
    p = os.path.join(oilwells.ROOT, "data", "boundaries", "tx_counties.geojson")
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)["features"]


@functools.lru_cache(maxsize=1)
def _county_names() -> dict[str, str]:
    """{the last three digits of a county's FIPS code: its name}, from the boundary file."""
    return {str(f["properties"]["fips"])[-3:]: str(f["properties"]["name"]) for f in _county_features()}


@functools.lru_cache(maxsize=1)
def _county_shapes() -> list:
    from shapely.geometry import shape
    return [(shape(f["geometry"]), str(f["properties"]["name"])) for f in _county_features()]


def _county_at(lat: float, lon: float) -> str | None:
    """The county whose boundary holds the point (data/boundaries/tx_counties.geojson), by name; None offshore."""
    from shapely.geometry import Point
    pt = Point(lon, lat)
    for g, name in _county_shapes():
        if g.contains(pt):
            return name
    return None


def _centroid(wells: list[dict]) -> tuple[float, float] | None:
    pts = [(r["lat"], r["lon"]) for r in wells if r.get("lat") is not None and r.get("lon") is not None]
    if not pts:
        return None
    return round(sum(p[0] for p in pts) / len(pts), 6), round(sum(p[1] for p in pts) / len(pts), 6)


def _rows(parts: list[dict]) -> tuple[list[dict], list[dict], list[str]]:
    """(the water section's statements, the issues', what is not known) from the oilfield lens's parts. A row with a
    sentence is a statement. A row that searched its stores and found nothing is a statement too: it says nothing is on
    record and what was searched, and carries the stores searched and their dates. A row whose store is not built yet
    was not searched, and is not known."""
    water: list[dict] = []
    issues: list[dict] = []
    unknown: list[str] = []
    for p in parts:
        for f in p["facts"]:
            target = issues if f["row"] in ISSUE_ROWS else water
            stores = dict(f.get("stores") or {})
            silence = str(f.get("silence") or "").rstrip(".")
            if f.get("text"):
                target.append(_st(f"{f['reach']}: {f['text']}", "context", stores, {"row": f["row"]}))
            elif silence.startswith("not yet held"):
                unknown.append(f"{f['row'].replace('_', ' ')}: {silence}")
            elif silence:
                target.append(_st(f"{f['reach']}: nothing on record. {silence[0].upper()}{silence[1:]}.", "context", stores,
                                  {"row": f["row"], "nothing_on_record": True}))
        unknown += list(p.get("not_held") or [])
    return water, issues, unknown


def _absent(statements: list[dict]) -> list[str]:
    """[ABSENCE] where a statement says nothing is on record, else []: what such a row leaves open."""
    return [ABSENCE] if any((x.get("detail") or {}).get("nothing_on_record") for x in statements) else []


def _around(wells: list[dict]) -> tuple[dict, dict]:
    """(the water section, the issues the lens's rows raise): the oilfield lens and the power, rail, traffic, highway
    and bridges lines at the mean of the wells' surface points, each row with its reach and its stores' dates. Those
    lines read what pointsite.py measures at that point from the layers held; what no held layer can measure there is
    listed as not known, with the reason."""
    import oilfieldlens                                                    # here: it loads the site lines
    import pointsite
    import sitelines
    at = _centroid(wells)
    if at is None:
        return ({"statements": [], "unknown": ["everything around its wells: none of them has a position in the wells "
                                               "store"]}, {"statements": [], "unknown": []})
    rec = {"location.lat": at[0], "location.lon": at[1], "parcel.county": _county_at(at[0], at[1])}
    lz = oilfieldlens.lens(rec)
    water, issues, w_unknown = _rows(lz.get("parts") or [])
    site, layers = pointsite.fields(at[0], at[1])
    here = dict(rec, **site)
    for k in AROUND:
        line = sitelines.LINES[k](here) if k in sitelines.LINES else None
        if line:
            mine = {p: d for p, d in layers.items() if p in pointsite.LAYERS_OF.get(k, ())}
            water.append(_st(f"{AT_THE_POINT[k]}: {line}", "context", mine, {"row": k}))
        elif pointsite.LAYERS_OF.get(k):
            w_unknown.append(f"{k}: the layers it is read from at a point are not held here, so nothing is said of it")
        if k in NOT_AT_A_POINT:
            w_unknown.append(NOT_AT_A_POINT[k])
    where = f"the mean of its wells' surface points ({at[0]}, {at[1]}" + (f", in {rec['parcel.county']} County" if rec["parcel.county"] else "") + ")"
    water.insert(0, _st(f"What follows is read at {where}. Each row gives its own reach, and speaks of that point as "
                        "the centroid or the parcel.", "calculated", _d(W_STORE)))
    return ({"statements": water, "unknown": w_unknown + _absent(water), "district": lz.get("district")},
            {"statements": issues, "unknown": []})


def _permit_phrase(api: str, p: dict, asof: str) -> str:
    kind = f"type of application {p['type']}" + (f", {p['type_means']}" if p.get("type_means") else "")
    path = ", horizontal" if p.get("horizontal") else ", directional" if p.get("directional") else ""
    depth = f", total depth on the permit {_n(p['total_depth_ft'])} ft" if p.get("total_depth_ft") else ""
    if p.get("spud"):
        done = f", spud date {p['spud']}"
    elif p.get("expires"):
        done = f", no spud date, {'expiring' if p['expires'] > asof else 'expired'} {p['expires']}"
    else:
        done = ", no spud date"
    return f"API {_api(api)}: permit {p['permit']}, issued {p.get('issued') or 'on a date the file does not give'} ({kind}){path}{depth}{done}"


def _own_permits(wells: list[dict]) -> tuple[list[dict], list[str]]:
    """(statements, what is not known) on the drilling permits RRC's Drilling Permit Master holds for the entity's own
    well bores, by API number. The store keeps the permits issued, or with a well spudded under them, in the ten years
    to its file's date: a bore drilled before then has none here, and the sentence gives the window so that an absence
    is read as that. A permit is leave to drill, never a well drilled."""
    m = drillingpermits.meta()
    apis = [w["api"] for w in wells]
    if not m:
        return [], ["its wells' own drilling permits: the permits store is not built"]
    if not apis:
        return [], []
    own = drillingpermits.of(apis)
    win = m.get("window") or {}
    asof = str(m.get("as_of") or win.get("to") or "")
    span = f"among the permits issued, or with a well spudded under them, from {win.get('from')} to {win.get('to')}"
    of_its = f"its {_s(len(apis), 'well bore', 'well bores')}"
    stores = _d(DP_STORE)
    filed = [(w["api"], list(w["permits"])) for w in wells if w.get("permits") and w["api"] not in own]
    numbered = []
    if filed:
        said = "; ".join(f"API {_api(a)}: permit{'s' if len(ns) != 1 else ''} " + ", ".join(str(n) for n in ns[:3])
                         + (" and others" if len(ns) > 3 else "") for a, ns in filed[:PERMITS_LISTED])
        more = f"; and {len(filed) - PERMITS_LISTED:,} more" if len(filed) > PERMITS_LISTED else ""
        numbered = [_st(f"RRC's Full Wellbore file lists a drilling permit number for {_s(len(filed), 'well bore', 'well bores')} "
                        f"with none in that store ({said}{more}). A number is all the file gives of it: the permit's "
                        "dates and terms are not held.", "reported", _d(W_STORE), {"permit_numbers": dict(filed)})]
    if not own:
        return ([_st(f"RRC's Drilling Permit Master of {asof} holds no permit for {of_its} {span}. A permit issued "
                     "before then, with no well spudded since, is not in the store.", "reported", stores,
                     {"nothing_on_record": True, "window": win})] + numbered, [])
    flat = [(a, p) for a in sorted(own) for p in own[a]]
    said = "; ".join(_permit_phrase(a, p, asof) for a, p in flat[:PERMITS_LISTED])
    more = f"; and {len(flat) - PERMITS_LISTED:,} more" if len(flat) > PERMITS_LISTED else ""
    whose = (of_its if len(apis) == 1 else f"all of {of_its}") if len(own) == len(apis) else f"{len(own):,} of {of_its}"
    out = [_st(f"RRC's Drilling Permit Master of {asof} holds {_s(len(flat), 'permit', 'permits')} for {whose} {span}: "
               f"{said}{more}. A permit is leave to drill, not a well drilled.", "reported", stores,
               {"permits": own, "window": win})]
    waiting = [(a, p) for a, p in flat if not p.get("spud") and (p.get("expires") or "") > asof]
    if waiting:
        out.append(_st(f"{len(waiting):,} of those permits carr{'ies' if len(waiting) == 1 else 'y'} no spud date and had "
                       f"not expired on the file's date: " + ", ".join(f"permit {p['permit']} (API {_api(a)}, expiring "
                                                                       f"{p['expires']})" for a, p in waiting[:PERMITS_LISTED])
                       + (f", and {len(waiting) - PERMITS_LISTED:,} more" if len(waiting) > PERMITS_LISTED else "")
                       + ". Whether a well will be drilled under one is not in the records read here.", "reported", stores,
                       {"permits_waiting": [{"api": a, "permit": p["permit"], "expires": p["expires"]} for a, p in waiting]}))
    unknown = ([f"the drilling permits of the {_s(len(apis) - len(own), 'well bore', 'well bores')} of its {len(apis):,} "
                "with none in the store, which keeps the ten years to its file's date"] if len(own) < len(apis) else [])
    return out + numbered, unknown


def _plug_phrase(p: list) -> str:
    on, w3, ty = p
    return ((f"plugged {on}" if on else "a plugging record with no date plugged")
            + (f", its W-3 received {w3}" if w3 else "")
            + (f", type of well at the time {PLUG_TYPE[ty]}" if ty in PLUG_TYPE else ""))


def _ext_phrase(e: dict) -> str:
    bits = [f"status {e['status']} ({EXT_STATUS[e['status']]})" if e.get("status") in EXT_STATUS else "no status on the record"]
    bits += [f"{what} {e[k]}" for k, what in (("approved", "approved"), ("denied", "denied"), ("expires", "scheduled to expire"))
             if e.get(k)]
    if e.get("flags"):
        bits.append(f"flag{'s' if len(e['flags']) != 1 else ''} " + ", ".join(e["flags"]))
    opts = [n + ("" if v == "Y" else " rejected" if v == "R" else f" ({v})") for n, v in (e.get("options") or {}).items()]
    if opts:
        bits.append(f"option{'s' if len(opts) != 1 else ''} " + ", ".join(opts))
    return ", ".join(bits)


def _h15_phrase(h: dict) -> str:
    def one(r: dict) -> list[str]:
        bits = []
        if r.get("status") in H15_STATUS:
            bits.append(f"status {r['status']} (\"{H15_STATUS[r['status']]}\")"
                        + (f" assigned {r['status_date']}" if r.get("status_date") else ""))
        if r.get("test"):
            bits.append(f"test {r['test']}" + (f" ({H15_TEST[r['type']]})" if r.get("type") in H15_TEST else ""))
        if r.get("next_due"):
            bits.append(f"next due {r['next_due']}")
        return bits
    cur, last = h.get("current") or {}, h.get("last_test")
    said = ", ".join(one(cur)) or "nothing on its most current record"
    if not cur.get("status"):
        said += ", no status on that record"
    if last:
        said += "; its latest record with a test date: " + ", ".join(one(last))
    return said


def _own_records(wells: list[dict]) -> list[dict]:
    """What RRC's Full Wellbore file holds on the entity's own well bores that bears on closing them: the plugging
    records of bores not marked plugged, the Rule 14(b)(2) extensions on file and the H-15 records, each as the file
    gives it and in the words of RRC's guide. Nothing here says what follows for a buyer."""
    out: list[dict] = []
    n = len(wells)

    def listed(rows: list, phrase) -> str:
        return ("; ".join(f"API {_api(a)}: {phrase(x)}" for a, x in rows[:LISTED])
                + (f"; and {len(rows) - LISTED:,} more" if len(rows) > LISTED else ""))
    loose = [(r["api"], r["plugs"][-1]) for r in wells if r.get("plugs") and not r.get("plugged")]
    if loose:
        out.append(_st(f"{_s(len(loose), 'of its well bores has', 'of its well bores have')} a plugging record in RRC's "
                       f"Full Wellbore file and no plugged mark ({listed(loose, _plug_phrase)}). Nothing read here says "
                       "why.", "reported", _d(W_STORE), {"plugs": {r["api"]: r["plugs"] for r in wells if r.get("plugs")
                                                                   and not r.get("plugged")}}))
    ext = [(r["api"], r["ext"]) for r in wells if r.get("ext")]
    if ext:
        notes = ["RRC's guide to the file says the record exists only when a well is subject to Rule 14(b)(2) and has an "
                 "extension on file"]
        if any(e.get("flags") for _a, e in ext):
            notes.append("that a flag is a violation that would cause an extension to be denied")
        if any(e.get("options") for _a, e in ext):
            notes.append("that an option is one of those of which the operator must meet at least one to fulfil HB "
                         "2259's requirements")
        nl = sum(1 for _a, e in ext if e.get("approved") and e.get("expires") and e["approved"] > e["expires"])
        late = ("" if not nl else " Its approval date is later than its scheduled expiry date." if len(ext) == 1 else
                f" {_s(nl, 'of them has', 'of them have')} an approval date later than the scheduled expiry date.")
        out.append(_st(f"RRC's Full Wellbore file holds a Rule 14(b)(2) extension record for {len(ext)} of its {n} well "
                       f"bore{'s' if n != 1 else ''} ({listed(ext, _ext_phrase)}). " + ", ".join(notes[:-1])
                       + (", and " if len(notes) > 1 else "") + notes[-1] + "." + late + " The dates are the file's own "
                       "and are not reconciled here, and what follows for a buyer is not in the records read.", "reported",
                       _d(W_STORE), {"extensions": dict(ext)}))
    h15 = [(r["api"], r["h15"]) for r in wells if r.get("h15")]
    if h15:
        out.append(_st(f"RRC's Full Wellbore file holds H-15 records for {len(h15)} of its {n} well bore{'s' if n != 1 else ''} "
                       f"({listed(h15, _h15_phrase)}). RRC's guide gives an H-15 status as that of \"the 25+ year old "
                       "inactive wellbore relative to H-15 test requirements\", and a status in quotation marks is the "
                       "guide's own wording.", "reported", _d(W_STORE), {"h15": dict(h15)}))
    base = _h15_bases(wells)
    if base:
        out.append(base)
    return out


def _h15_bases(wells: list[dict]) -> dict | None:
    """The base of usable water the entity's well bores' H-15s give (protectiondepths.h15_records: each bore's most
    current H-15 that gives one), each bore with its base and its test, and how many fluid level tests found the top of
    fluid above that base. None where none gives one."""
    pd = protectiondepths
    got = pd.h15_records([r["api"] for r in wells])
    if not got:
        return None
    order = [r["api"] for r in wells if r["api"] in got]
    above = [a for a in order if got[a][3] and got[a][3] < got[a][1]]
    say = lambda a: f"API {_api(a)}: {got[a][1]:,} ft, {pd.h15_test_text(got[a])}"          # noqa: E731
    one = len(order) == 1
    tail = ("" if not above else " Its fluid level test found the top of fluid above that base." if one else
            f" At {_s(len(above), 'of them', 'of them')} the fluid level test found the top of fluid above that base.")
    return _st(f"RRC's Full Wellbore file gives the base of usable water on the H-15s of "
               f"{_s(len(order), 'of its well bores', 'of its well bores')} (segment 23's WB-H15-BASE-USABLE-WATER, "
               "\"The bottom of the deepest usable water in the bore area. This is determined by the Texas Water "
               "Commission.\"), each from its most current H-15 that gives one: "
               + "; ".join(say(a) for a in order[:LISTED])
               + (f"; and {len(order) - LISTED:,} more" if len(order) > LISTED else "") + "." + tail,
               "reported", _d(W_STORE, PD_STORE), {"h15_base": {a: got[a] for a in order}})


def _plugs_water(wells: list[dict]) -> dict | None:
    """Of the entity's well bores, those whose latest W-3 plugging record the protection-depths store holds with the
    depth of usable water in the bore (protectiondepths.plug_records): how many report a plug across that depth, which
    report none across it (each with its depth and plugs), how many a plug with a depth not given, or given out of
    order, that could lie across it, and how many give a depth below the bore's own total depth. None where no bore's
    W-3 gives the depth."""
    pd = protectiondepths
    got = {a: v for a, v in pd.plug_records([r["api"] for r in wells]).items() if v[0] != pd.NO_DEPTH}
    if not got:
        return None
    order = [r["api"] for r in wells if r["api"] in got]
    across = [a for a in order if got[a][0] == pd.ACROSS]
    none = [a for a in order if got[a][0] in (pd.AROUND, pd.ABOVE, pd.BELOW)]
    maybe = [a for a in order if got[a][0] == pd.MAYBE]
    deeper = [a for a in order if got[a][0] == pd.DEEPER]
    n = len(order) - len(deeper)
    tail = (". A W-3 is the operator's report of the plugs set, not a test of them, and its usable-water depth is its own, "
            "which can differ from a protection letter's.")
    detail = {a: {"class": got[a][0], "record": got[a][1]} for a in order}
    if not n:
        whose = _s(len(deeper), "of its well bores", "of its well bores")
        depths = ("; ".join(f"API {_api(a)}: usable water to {got[a][1][1]:,} ft, a total depth of {got[a][1][2]:,} ft"
                            for a in deeper[:LISTED]) + (f"; and {len(deeper) - LISTED:,} more" if len(deeper) > LISTED else ""))
        one = len(deeper) == 1
        return _st(f"RRC's Full Wellbore file gives the latest W-3 plugging record of {whose} with a usable-water depth "
                   f"(segments 14 and 16), and {'it lies' if one else 'each lies'} below the bore's own total depth on the "
                   f"same W-3 ({depths}), so {'it is not' if one else 'none is'} read against the plugs" + tail, "calculated",
                   _d(W_STORE, PD_STORE), detail)
    parts = [f"{_s(len(across), 'reports', 'report')} a plug across that depth"] if across else []
    if none:
        say = lambda a: (f"API {_api(a)}: usable water to {got[a][1][1]:,} ft, plugs at "        # noqa: E731
                         f"{pd._plug_text(got[a][1][3])}")
        parts.append(f"{_s(len(none), 'reports', 'report')} none across it (" + "; ".join(say(a) for a in none[:LISTED])
                     + (f"; and {len(none) - LISTED:,} more" if len(none) > LISTED else "") + ")")
    if maybe:
        parts.append(f"at {len(maybe):,} a plug with a depth not given, or given out of order, could lie across it")
    if deeper:
        parts.append(f"{_s(len(deeper), 'more gives', 'more give')} a usable-water depth below the bore's own total "
                     "depth on the same W-3, not read against its plugs")
    whose = _s(n, "of its well bores", "of its well bores")
    return _st(f"RRC's Full Wellbore file gives the latest W-3 plugging record of {whose} with the depth of usable water "
               "in the bore and the plugs set (segments 14 and 16): " + "; ".join(parts) + tail, "calculated",
               _d(W_STORE, PD_STORE), detail)


def _plugs_letters(wells: list[dict]) -> dict | None:
    """Of the entity's plugged bores in the protection-depths store, those its letters give a protection depth (the
    WBFRESH table's, each bore's latest dated letter's, protectiondepths.letter_records): where their plugs lie against
    that depth, by the rule the W-3's own depth is read by, whatever depth the W-3 gives or none. None where none of its
    plugged bores carries a letter."""
    pd = protectiondepths
    got = pd.letter_records([r["api"] for r in wells])
    if not got:
        return None
    order = [r["api"] for r in wells if r["api"] in got]
    across = [a for a in order if got[a][0] == pd.ACROSS]
    none = [a for a in order if got[a][0] in (pd.AROUND, pd.ABOVE, pd.BELOW)]
    maybe = [a for a in order if got[a][0] == pd.MAYBE]
    deeper = [a for a in order if got[a][0] == pd.DEEPER]
    parts = [f"{_s(len(across), 'reports', 'report')} a plug across it"] if across else []
    if none:
        say = lambda a: f"API {_api(a)}: its letters' depth {got[a][1]:,} ft, plugs at {pd._plug_text(got[a][2][3])}"  # noqa: E731
        parts.append(f"{_s(len(none), 'reports', 'report')} none across it (" + "; ".join(say(a) for a in none[:LISTED])
                     + (f"; and {len(none) - LISTED:,} more" if len(none) > LISTED else "") + ")")
    if maybe:
        parts.append(f"at {len(maybe):,} a plug with a depth not given, or given out of order, could lie across it")
    if deeper:
        parts.append(f"{_s(len(deeper), 'has', 'have')} it below the bore's own total depth on its W-3")
    return _st(f"RRC's protection letters give {_s(len(order), 'of its plugged well bores', 'of its plugged well bores')} a "
               "depth to which usable-quality water must be protected (the Full Wellbore file's WBFRESH records, each "
               "bore's latest dated letter), and against that depth, on each bore's latest W-3: " + "; ".join(parts)
               + ". A letter's depth is what the letter of its date found for that well, not today's determination, and a "
               "W-3 is the operator's report of the plugs set, not a test of them.", "calculated", _d(W_STORE, PD_STORE),
               {a: {"class": got[a][0], "letter_depth": got[a][1]} for a in order})


def _plugs_flags(wells: list[dict]) -> list[dict]:
    """The two W-3 flags the protection-depths store keeps for the entity's plugged bores (protectiondepths.plug_records,
    any usable-water depth or none): the bores plugged with state funds and the bores whose W-3 reports non-drillable
    material left in the hole, a statement for each that has one, its bores listed with their dates plugged."""
    pd = protectiondepths
    got = pd.plug_records([r["api"] for r in wells])
    order = [r["api"] for r in wells if r["api"] in got]
    flag = {a: (got[a][1][4] if len(got[a][1]) > 4 else 0) for a in order}

    def listed(apis: list) -> str:
        return ("; ".join(f"API {_api(a)}" + (f": plugged {got[a][1][0]}" if got[a][1][0] else "") for a in apis[:LISTED])
                + (f"; and {len(apis) - LISTED:,} more" if len(apis) > LISTED else ""))
    out: list[dict] = []
    sf = [a for a in order if flag[a] & pd.STATE_FUNDED]
    if sf:
        one = len(sf) == 1
        out.append(_st(f"{_s(len(sf), 'of its well bores was', 'of its well bores were')} plugged with state funds: "
                       f"{'its latest W-3' if one else 'the latest W-3 of each'} in RRC's Full Wellbore file gives a "
                       "state-funded plugging number, which RRC's guide to the file says \"IS ASSIGNED TO EACH LEASE THAT IS PLUGGED "
                       f"WITH STATE FUNDS\" ({listed(sf)}). What follows from that for this lease is not in the records "
                       "read here.", "reported", _d(W_STORE, PD_STORE), {"apis": sf}))
    ml = [a for a in order if flag[a] & pd.MATERIAL_LEFT]
    if ml:
        one = len(ml) == 1
        out.append(_st(f"The latest W-3{'' if one else 's'} of {_s(len(ml), 'of its well bores', 'of its well bores')} "
                       f"report{'s' if one else ''} non-drillable material left in the hole ({listed(ml)}). RRC's guide "
                       "gives the field as \"OPERATOR INDICATES WHETHER OR NOT ANY NON-DRILLABLE MATERIAL WAS LEFT IN "
                       "HOLE\"; what was left is not in the file.", "reported", _d(W_STORE, PD_STORE), {"apis": ml}))
    return out


def _plugs_zones(wells: list[dict]) -> dict | None:
    """Of the entity's plugged bores in the protection-depths store, those whose latest W-3 lists usable-water zones (a
    record's sixth element, protectiondepths.zone_classes): of the zones read, how many a plug lies across the base of,
    which bores have one that none does (each with its zones and plugs), how many a plug with a depth not given, or
    given out of order, could lie across, and how many lie below the bore's own total depth; a zone with no bottom, or
    a bottom above its top, is counted apart. None where no bore's W-3 lists a zone."""
    pd = protectiondepths
    got = {a: v for a, v in pd.plug_records([r["api"] for r in wells]).items() if len(v[1]) > 5 and v[1][5]}
    if not got:
        return None
    order = [r["api"] for r in wells if r["api"] in got]
    cls = {a: pd.zone_classes(got[a][1]) for a in order}
    n_z = sum(len(z) for z, _u in cls.values())
    kinds = (("across", (pd.ACROSS,)), ("missed", pd.MISSED), ("maybe", (pd.MAYBE,)), ("deeper", (pd.DEEPER,)))
    count = {k: sum(1 for a in order for _zone, c in cls[a][0] if c in ks) for k, ks in kinds}
    unread = sum(u for _z, u in cls.values())
    missed = [a for a in order if any(c in pd.MISSED for _zone, c in cls[a][0])]
    n = len(order)
    parts = [f"a plug lies across the base of {count['across']:,}"] if count["across"] else []
    if missed:
        say = lambda a: (f"API {_api(a)}: usable water at {pd._zone_text(got[a][1][5])}, plugs at "      # noqa: E731
                         f"{pd._plug_text(got[a][1][3])}")
        parts.append(f"none across the base of {count['missed']:,}, at {_s(len(missed), 'bore', 'bores')} ("
                     + "; ".join(say(a) for a in missed[:LISTED])
                     + (f"; and {len(missed) - LISTED:,} more" if len(missed) > LISTED else "") + ")")
    if count["maybe"]:
        parts.append(f"at {count['maybe']:,} a plug with a depth not given, or given out of order, could lie across it")
    if count["deeper"]:
        parts.append(f"{count['deeper']:,} lie{'s' if count['deeper'] == 1 else ''} below the bore's own total depth")
    if unread:
        parts.append(f"{unread:,} more {'is' if unread == 1 else 'are'} not read, a bottom not given or given above "
                     "its top")
    no_depth = sum(1 for a in order if not got[a][1][1])
    one = n == 1
    them = "it" if n_z + unread == 1 else "them"
    many = _s(no_depth, "of these W-3s gives", "of these W-3s give")
    tail = ("" if not no_depth else f" Its W-3 gives no usable-water depth beside {them}." if one
            else f" {many} no usable-water depth beside the zones.")
    return _st(f"The latest W-3{'' if one else 's'} of {_s(n, 'of its well bores', 'of its well bores')} in RRC's Full "
               f"Wellbore file list{'s' if one else ''} {n_z:,} usable-water zone{'' if n_z == 1 else 's'} that can be "
               "read against the plugs set (segment 14's WB-PLUG-UWQP, a top and a bottom given and the bottom at or "
               "below the top; RRC's guide gives the bottom as \"THE DEPTH OF THE BOTTOM OF USABLE WATER ZONE\")"
               + (": " + "; ".join(parts) if parts else "") + "." + tail
               + " A W-3 is the operator's report of the plugs set, not a test of them.", "calculated",
               _d(W_STORE, PD_STORE),
               {a: {"zones": got[a][1][5], "classes": [c for _zone, c in cls[a][0]]} for a in order})


def _permits(key: str, wells: list[dict], issues: dict, ops: list[dict]) -> dict:
    own, own_unknown = _own_permits(wells)
    out = own + list(issues.get("statements") or [])
    plugged = [r["api"] for r in wells if r.get("plugged")]
    shut = [(r["api"], r["shut_in"]) for r in wells if r.get("shut_in")]
    out[len(own):len(own)] = _own_records(wells)
    if plugged:
        dated = [(r["api"], r["plugs"][-1]) for r in wells if r.get("plugged") and r.get("plugs")]
        when = (" (" + "; ".join(f"API {_api(a)}: {_plug_phrase(p)}" for a, p in dated[:LISTED])
                + (f"; and {len(dated) - LISTED:,} more" if len(dated) > LISTED else "") + ")") if dated else ""
        out.insert(0, _st(f"{len(plugged)} of its well bores {'are' if len(plugged) != 1 else 'is'} marked plugged in RRC's "
                          f"Full Wellbore file{when}.", "reported", _d(W_STORE),
                          {"apis": plugged, "plugs": {r["api"]: r["plugs"] for r in wells if r.get("plugged") and r.get("plugs")}}))
    water = _plugs_water(wells)
    if water:
        out.insert(1 if plugged else 0, water)
    letters = _plugs_letters(wells)
    if letters:
        out.insert((1 if plugged else 0) + (1 if water else 0), letters)
    flagged = _plugs_flags(wells)
    if flagged:
        at = (1 if plugged else 0) + (1 if water else 0) + (1 if letters else 0)
        out[at:at] = flagged
    zoned = _plugs_zones(wells)
    if zoned:
        at = (1 if plugged else 0) + (1 if water else 0) + (1 if letters else 0) + len(flagged)
        out.insert(at, zoned)
    if shut:
        out.insert(0, _st(f"{len(shut)} of its well bores carr{'y' if len(shut) != 1 else 'ies'} a shut-in date in RRC's "
                          "Full Wellbore file (" + ", ".join(f"API {_api(a)}: {m}" for a, m in shut[:4])
                          + ("; and others" if len(shut) > 4 else "") + "). RRC's guide to the file gives the field as the "
                          "date that all wells in the well bore have been inactive.", "reported", _d(W_STORE),
                          {"apis": [a for a, _m in shut]}))
    if ops:
        o = ops[-1]["operator"]
        p5 = o.get("p5") or {}
        if p5.get("status") and p5["status"] != P5_ACTIVE:
            out.insert(0, _st(f"RRC's P-5 status for its operator number {o['number']} is {p5['status']}"
                              + (f", {p5['status_means']}" if p5.get("status_means")
                                 else ", a status no RRC document read here defines")
                              + f", in the dump listed {oiloperators.meta().get('published')}. What follows from that "
                              "for this lease is not in the records read here.", "reported", _d(O_STORE)))
        if p5.get("financial_assurance_option"):
            out.append(_st(f"The operator number's financial assurance option code is {p5['financial_assurance_option']}"
                           + (f", {p5['financial_assurance_means']}" if p5.get("financial_assurance_means")
                              else ", a code no RRC document read here defines") + ".", "reported", _d(O_STORE)))
    unknown = ["the cost to plug its wells and restore the surface, and who would bear it",
               "open enforcement dockets and complaints beyond the violations store's rows",
               "permits pending at RRC that the held drilling-permit file does not yet carry"]
    return {"statements": out, "unknown": unknown + own_unknown + _absent(out)}


def _cash(key: str, rows: list[dict]) -> dict:
    last = rows[-12:]
    table = []
    for r in last:
        table.append({"month": r["month"], "state": r["state"], **{s: r[s] for s in STREAMS},
                      "texas_first_purchase": oilprices.price("texas_first_purchase", r["month"])})
    out: list[dict] = []
    ps = [t["texas_first_purchase"] for t in table if t["texas_first_purchase"] is not None]
    if table:
        mine = ("oil", "csg") if key[0] == "O" else ("gas", "cnd")
        vol = {s: sum((t[s] or 0) for t in table if t["state"] == "filed") for s in mine}
        out.append(_st(f"Its last twelve months of cycle, {table[0]['month']} to {table[-1]['month']}, reported "
                       + " and ".join(f"{_n(vol[s])} {UNITS[s]}" for s in mine)
                       + " in all: gross volumes at the lease, before any owner's share.", "calculated", _d(P_STORE),
                       {"months": table}))
    if ps:
        out.append(_st(f"EIA's Texas crude oil first purchase price for {len(ps)} of those months ran from ${min(ps):,.2f} to "
                       f"${max(ps):,.2f} a barrel: a statewide average over every grade and lease, not what this oil sold "
                       "for. It is given for scale and is not multiplied by the volume.", "context", _d(X_STORE)))
    unknown = ["a cash-flow range: it needs the interest's decimal, the price realized after quality and transport, "
               "severance and ad valorem taxes, and the lease's operating and capital costs, none of which a public "
               "record read here states",
               "a Texas gas price at the wellhead: EIA publishes none; its hub price is by the million Btu and RRC "
               "reports gas by the mcf, and nothing is converted"]
    return {"statements": out, "unknown": unknown, "months": table}


def _open(rows: list[dict], wells: list[dict], ops: list[dict]) -> dict:
    """Three questions, by rule. Title is always the first. The other two are the first two that apply, in this order.
    For an entity that made nothing in its last twelve months: its months not filed; its operator's standing, where
    the P-5 status is not the active one; the cost to plug its wells; what would bring it back. For one that produced:
    its months not filed; its operator's standing; what a well that also reported elsewhere made on each entity;
    which of several wells make the production; what it sold for and what the lease costs to run; the cost to plug."""
    qs = ["Who owns what: the size of the interest in question, and whether the title to it is clear. Nothing here "
          "answers it, and every figure in the cash section turns on it."]
    last = rows[-12:]
    nf = sum(1 for r in last if r["state"] != "filed")
    made = sum((r[s] or 0) for r in last if r["state"] == "filed" for s in STREAMS)
    shared = [r for r in wells if r["also_on"]]
    o = ops[-1]["operator"] if ops else {}
    p5 = o.get("p5") or {}
    unplugged = [r for r in wells if not r.get("plugged")]
    shut = sum(1 for r in unplugged if r.get("shut_in"))
    q_filed = (f"Why {nf} of its last twelve months are not filed: late paperwork, or a lease that has stopped "
               "producing. A month not filed is not a zero.") if nf else None
    q_operator = (f"What its operator's standing means for it: RRC's P-5 status for operator number {o.get('number')} is "
                  f"{p5.get('status')}" + (f", {p5['status_means']}" if p5.get("status_means")
                                           else ", a status no RRC document read here defines")
                  + ". What follows for this lease is not in the records read here."
                  ) if p5.get("status") and p5["status"] != P5_ACTIVE else None
    q_plug = ("What it will cost to plug its " + ("well" if len(unplugged) == 1 else f"{len(unplugged)} wells")
              + " and who bears it" + (f": {shut} of them carr{'y' if shut != 1 else 'ies'} a shut-in date." if shut and
                                       len(unplugged) > 1 else ": it carries a shut-in date." if shut else ".")
              ) if unplugged else None
    q_shared = (f"What its {len(shared)} well bore{'s' if len(shared) != 1 else ''} that also reported on another entity "
                "made on each: a recompletion or a lease change moves a well's production between entities."
                ) if shared else None
    q_which = (f"Which of its {len(wells)} wells make the production. Texas reports the lease, so a well test or the "
               "operator's own allocation is the only evidence.") if len(wells) > 1 else None
    q_price = ("What the oil and gas actually sold for, net of deductions, and what the lease costs to run: a "
               "statewide average price is not this lease's.")
    q_back = "Whether anything would bring it back into production, and at what cost: nothing here says."
    order = [q_filed, q_operator, q_shared, q_which, q_price, q_plug] if made else [q_filed, q_operator, q_plug, q_back]
    qs += [q for q in order if q][:2]
    return {"statements": [_st(q, "calculated", {}) for q in qs], "unknown": []}


def dossier(key: str, around: bool = True) -> dict | None:
    """The entity's dossier: {"key", "kind", "as_of", "wells", "sections": [{"n", "id", "question", "statements",
    "unknown"}], "is_not"}; None for a key the production store does not hold. `around=False` leaves out what the
    oilfield lens reads at the wells (sections 7 and 8 then say so): the entity's own record without the stores around
    it."""
    ix = oilproduction.entity(key)
    if not ix:
        return None
    rows = oilproduction.series(key)
    ops = oiloperators.of_entity(key)
    secs: dict[str, dict] = {"asset": _asset(key, ix, rows)}
    secs["wells"] = _wells(key, ix)
    wells = secs["wells"].pop("wells")
    secs["production"] = _production(key, rows)
    secs["similar"] = _similar(key, wells)
    secs["geology"] = _geology(wells)
    secs["rights"] = _rights()
    not_read = "what the stores hold around its wells: not read for this dossier (around=False)"
    if around:
        secs["water"], issues = _around(wells)
    else:
        secs["water"], issues = {"statements": [], "unknown": [not_read]}, {"statements": [], "unknown": []}
    secs["permits"] = _permits(key, wells, issues, ops)
    if not around:
        secs["permits"]["unknown"].insert(0, not_read)
    secs["cash"] = _cash(key, rows)
    secs["open"] = _open(rows, wells, ops)
    pm = oilproduction.meta()
    return {"key": key, "kind": "oil lease" if key[0] == "O" else "gas well",
            "as_of": {"latest_month": pm.get("latest_month"), "dump_listed": pm.get("published"), "stores": _dates()},
            "wells": wells,
            "sections": [{"n": n, "id": sid, "question": q, **secs[sid]} for n, (sid, q) in enumerate(QUESTIONS, 1)],
            "is_not": ("a title opinion, an appraisal, a reserve estimate, a forecast or a statement of anyone's revenue. "
                       "RRC's records do not say who owns what, and a price beside a volume is context")}


def for_wells(apis: list[str], around: bool = True) -> list[dict]:
    """The dossier of each entity the given well bores (API numbers, eight digits) report on: each entity once, by key,
    however many of the wells are on it."""
    return [d for k in sorted(oilproduction.entities_of(apis)) for d in [dossier(k, around)] if d]


def wells_on(tract: dict) -> list[dict]:
    """The well bores that touch a tract (a GeoJSON Polygon or MultiPolygon, or a Feature holding one, in WGS84 or
    NAD83 degrees): those with a point in it first, then those listed by their line, each group by API number. Each is
    {"api", "horizontal", "surface_in", "bottom_in", "line_crosses", "surface_edge_ft", "bottom_edge_ft",
    "line_inside_ft", "relation", "basis"}. A ring that crosses itself is repaired first (a zero-width buffer), and an
    empty shape touches nothing.

    `surface_in` and `bottom_in` say whether the bore's surface location and its bottom spot, as RRC holds them, lie in
    the tract. bottom_in is None where no bottom spot is held, and surface_in is None for a bore RRC's file gives no
    surface location (the wells store keeps it at its bottom spot). Those are RRC's positions tested against the
    polygon as given: `basis` reported. `surface_edge_ft` and `bottom_edge_ft` are each point's distance to the tract's
    boundary, whichever side it is on, so that a point a few feet from the line can be seen for what it is: no
    accuracy is read here for a position or for the polygon.

    `line_crosses` is said of a horizontal with both points outside the tract: whether the straight line between them
    crosses it, and `line_inside_ft` how much of that line lies inside. That is an estimate (`basis` estimate). No
    directional survey is read, and a lateral is drilled along a planned path, not along that line: a bore that bends
    round the tract is listed, and one that reaches it off the line is not.

    A bore is listed when any of the three holds. Only the bores whose surface location is within TRACT_REACH_MI of
    the tract are looked at, so a bore whose two points lie farther apart than that can be missed. Distances are
    measured in a flat frame at the tract's latitude (pointgrid.local_m_per_deg)."""
    from shapely.affinity import affine_transform
    from shapely.geometry import LineString, Point, shape
    from shapely.prepared import prep
    g = shape(tract.get("geometry") or tract)
    if not g.is_valid:
        g = g.buffer(0)
    if g.is_empty:
        return []
    x0, y0, x1, y1 = g.bounds
    lon0, lat0 = (x0 + x1) / 2, (y0 + y1) / 2
    ke, kn = (k * FT_PER_M for k in pointgrid.local_m_per_deg(lat0))        # feet per degree, east and north

    def flat(lon: float, lat: float) -> tuple[float, float]:
        return (lon - lon0) * ke, (lat - lat0) * kn

    gf = affine_transform(g, [ke, 0, 0, kn, -lon0 * ke, -lat0 * kn])
    held, edge = prep(gf), gf.boundary
    fx0, fy0, fx1, fy1 = gf.bounds
    half_m = ((fx1 - fx0) ** 2 + (fy1 - fy0) ** 2) ** 0.5 / 2 / FT_PER_M
    out: list[dict] = []
    for _d0, w in oilwells.within(lat0, lon0, half_m + TRACT_REACH_MI * oilwells.MILE_M) or []:
        at_bottom = w.get("placed") == "bottom spot"
        sp = None if at_bottom else Point(flat(w["lon"], w["lat"]))
        bp = Point(flat(w["blon"], w["blat"])) if w.get("blat") is not None and w.get("blon") is not None else None
        s_in = bool(held.covers(sp)) if sp is not None else None
        b_in = bool(held.covers(bp)) if bp is not None else None
        line = (LineString([sp, bp]) if sp is not None and bp is not None and w.get("horizontal") and not s_in and not b_in
                and not sp.equals(bp) else None)
        crosses = bool(held.intersects(line)) if line is not None else None
        if not (s_in or b_in or crosses):
            continue
        relation = ("its surface location and its bottom spot lie in the tract" if s_in and b_in else
                    "its surface location lies in the tract" if s_in else
                    "its bottom spot lies in the tract, and RRC's file gives it no surface location" if b_in and at_bottom else
                    "its bottom spot lies in the tract" if b_in else
                    "the straight line between its surface location and its bottom spot crosses the tract")
        out.append({"api": w["api"], "horizontal": bool(w.get("horizontal")), "surface_in": s_in, "bottom_in": b_in,
                    "line_crosses": crosses,
                    "surface_edge_ft": round(edge.distance(sp)) if sp is not None else None,
                    "bottom_edge_ft": round(edge.distance(bp)) if bp is not None else None,
                    "line_inside_ft": round(line.intersection(gf).length) if line is not None and crosses else None,
                    "relation": relation, "basis": "reported" if (s_in or b_in) else "estimate"})
    out.sort(key=lambda r: (r["basis"] != "reported", r["api"]))
    return out


def for_tract(tract: dict, around: bool = True) -> dict:
    """A tract's well bores (`wells_on`) and the dossier of each entity they report on, each entity once:
    {"wells", "entities": {key: the tract's bores on it}, "without_an_entity": the tract's bores that report on none,
    "dossiers", "unknown"}. A bore that reports on none is one neither the dump's completion table nor the Full
    Wellbore file's filings put on a lease or gas well the production store holds. Nothing read here says why."""
    wells = wells_on(tract)
    entities: dict[str, list[str]] = {}
    without: list[str] = []
    for w in wells:
        keys = oilproduction.entities_of([w["api"]])
        for k in keys:
            entities.setdefault(k, []).append(w["api"])
        if not keys:
            without.append(w["api"])
    return {"wells": wells, "entities": dict(sorted(entities.items())), "without_an_entity": without,
            "dossiers": for_wells([w["api"] for w in wells], around),
            "unknown": ["the path of each lateral between its two points: no directional survey is read, so a "
                        "horizontal listed by the straight line may not cross the tract, and one that does off the line "
                        "is not listed",
                        "whether a well bore here produces this tract's minerals: a surface location is not a lease, "
                        "and the unit or lease that joins a tract to a well is in RRC's plats and the county's records, "
                        "none read here",
                        "which side of the boundary a point a few feet from it is on: RRC's positions and the polygon "
                        "are taken as given, and no accuracy is read here for either",
                        "a well bore whose surface location lies more than "
                        f"{TRACT_REACH_MI:g} mi from the tract, whatever its bottom spot"]}


def text(d: dict) -> list[str]:
    """The dossier as plain lines: each question, its statements with their basis and the date of their oldest store,
    and what is not known."""
    out = [f"Dossier of {d['kind']} {d['key']}: reports through {d['as_of']['latest_month']}, from RRC's dump listed "
           f"{d['as_of']['dump_listed']}."]
    for s in d["sections"]:
        out.append("")
        out.append(f"{s['n']}. {s['question']}")
        for x in s["statements"]:
            ds = sorted(v for v in (x.get("stores") or {}).values() if v)
            out.append(f"  [{x['basis']}{', read ' + ds[0] if ds else ''}] {x['says']}")
        for u in s.get("unknown") or []:
            out.append(f"  [not known] {u}")
    out.append("")
    out.append(f"This is not {d['is_not']}.")
    return out
