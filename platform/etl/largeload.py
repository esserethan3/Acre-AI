#!/usr/bin/env python3
"""
largeload: what a load of 75 megawatts and more must do before the Texas grid takes it, and when.

    grid(rec) -> {"grid": "ERCOT" | "SPP" | "MISO" | "WECC", "open": why it is not certain, or None, ...}
    step(rec, load, util) -> the timeline's step: label, authority, months, basis        (timeline.py)
    asks(rec, load) -> str | None        what the State asks before a study              (readiness.py)
    security(rec, load) -> str | None    what that comes to in dollars for this load     (readiness.py)
    open_questions(rec, load) -> [str]   what only the utility and ERCOT can answer      (readiness.py)
    halt() -> str                        the stop on data centers that was announced     (readiness.py)
    county(rec, acres) -> dict | None    what the county itself asks of a data center    (readiness.py)
    unknown(rec) -> str                  the question where no rule of the county is on file (readiness.py)
    county_step(rec) -> dict | None      the step that this puts before the plat         (timeline.py)
    letter(rec, load) -> str             the power letter's question on it               (verify.py)

    python3 platform/etl/largeload.py [--due DAYS]       # each fact, the day it was read, the day it is due

The facts stand in data/ercot/large_load.yaml, each with its papers, the day it was read and the day by which it is to
be read again. Four things follow from them that a planning range alone got wrong:

- THE STATE'S RULE AND ERCOT'S BATCHES HOLD ON ERCOT'S GRID ALONE. The Panhandle and Northeast Texas lie in the
  Southwest Power Pool, Southeast Texas in MISO, El Paso in the western grid (power_econ.zone_for reads which). A tract
  there is told its own utility's study. Where the record cannot settle the grid (two utilities of two grids, a
  cooperative that operates on both, no utility at all) the question is asked first.
- A REQUEST WAITS FOR A BATCH. ERCOT studies large loads together. The first batch closed on July 24, 2026, so a site
  with no request on file waits for the next one, and its months are counted from the day of the question: to the
  opening of that batch, through a study as long as the first batch's, to the sixty days for signing.
- CONTROL OF THE LAND COMES FIRST. Before a study the State asks for a deed, a lease or a signed option, a fee and
  security by the megawatt. That is a cost of asking, met before anyone knows whether the grid can serve the site.
- A COUNTY CAN HAVE RULES OF ITS OWN. Two are on file. Hood County lets a data center cover a tenth of its tract, and
  Austin County takes no application until a review is done. Both hold outside a city's limits.

A fact past its day is still told, with the day it was last read.
"""
from __future__ import annotations
import argparse, calendar, functools, os, re, sys
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PATH = os.path.join(ROOT, "data", "ercot", "large_load.yaml")
sys.path.append(HERE)
import elecprovider                                        # noqa: E402
import power_econ                                          # noqa: E402

GRIDS = {"SPP": "the Southwest Power Pool's grid", "MISO": "MISO's grid", "WECC": "the western grid"}
OPERATORS = {"SPP": "the Southwest Power Pool", "MISO": "MISO"}
HALTED = "moratorium on data centers"  # a halt in force, as county() says it: the readiness read looks for these words
# a utility's studies outside ERCOT: a planning range, no calendar is on file for them
PLANNED = (12.0, 24.0, 36.0)
MONTH = 365.25 / 12


def today() -> date:
    raw = os.environ.get("ACRE_TODAY")
    return date.fromisoformat(raw.strip()) if raw else date.today()


@functools.lru_cache(maxsize=2)
def facts(path: str = PATH) -> dict:
    import yaml
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _day(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v))


def said(v) -> str:
    """A day as a sentence says it: October 8, 2027."""
    d = _day(v)
    return f"{calendar.month_name[d.month]} {d.day}, {d.year}"


def dollars(v: float) -> str:
    """$100,000, and from a million on "$7.5 million"."""
    return f"${v / 1e6:,.4g} million" if v >= 1e6 else f"${v:,.0f}"


def _dated() -> dict:
    """Every fact with a day of its own, by its name: the State's and the grids', and each county's."""
    f = facts()
    return {**{k: v for k, v in f.items() if isinstance(v, dict) and v.get("read_again_by")},
            **{f"{k} County": v for k, v in f["counties"].items()}}


def late(key: str, day: date | None = None) -> bool:
    """Whether a fact is past the day by which it was to be read again."""
    return (day or today()) > _day(_dated()[key]["read_again_by"])


def unread(key: str, day: date | None = None) -> str:
    """What to say behind a fact nobody has read since its day: nothing while it is fresh."""
    return f" (last read {said(_dated()[key]['read_on'])})" if late(key, day) else ""


def grid(rec: dict) -> dict:
    """Which grid serves the tract, and under "open" why the record does not settle it, where it does not."""
    z, w = power_econ.zone_for(rec), elecprovider.who(rec)
    both = power_econ.assumptions().get("either_grid") or []
    either = next((f"{elecprovider.spelled(n)} {r['why']}" for n in w.names if (r := power_econ.rule_for(n, both))),
                  None)
    why = ("the record names no electric utility for the tract" if not w.names
           else f"the electric utilities on file {f'for {w.county} County' if w.county else 'here'} lie on two grids"
           if len(z["sides"]) > 1 else either)
    return {**z, "open": why}


def applies(rec: dict, load: float) -> bool:
    """The State's rule and ERCOT's batches: a load of 75 MW and more at one site, on the ERCOT grid."""
    return load >= facts()["threshold_mw"] and grid(rec)["grid"] == "ERCOT"


def window(day: date | None = None) -> tuple[date, date, str]:
    """When the next batch takes requests, its first and its last day as far as ERCOT has said, and what to call it.
    ERCOT has named one season and means to run a batch a year: past that season it is the same one a year on."""
    d, n = day or today(), facts()["next_batch"]
    a, b, name = _day(n["opens"]), _day(n["opens_by"]), f"{n['name']}, in {n['season']}"
    while b < d:
        a, b = a.replace(year=a.year + n["every_months"] // 12), b.replace(year=b.year + n["every_months"] // 12)
        name = f"the batch of summer {a.year}, if ERCOT keeps to one a year"
    return a, b, name


def months(day: date | None = None) -> tuple[float, float, float]:
    """The months from the day to a signed agreement for a site with no request on file, best, expected and difficult:
    the wait for the next batch (to its first day; to the end of its season; a batch later), a study as long as Batch
    Zero's (as it was first planned; as it runs now) and the days to sign."""
    d, z, r = day or today(), facts()["batch_zero"], facts()["rule"]
    a, b, _ = window(d)
    sign, filed = r["sign_within_days"], _day(z["filed_by"])
    best = (max(a - d, timedelta(0)) + (_day(z["report_first_planned"]) - filed)).days + sign
    expected = (max(b - d, timedelta(0)) + (_day(z["report"]) - filed)).days + sign
    later = expected / MONTH + facts()["next_batch"]["every_months"]
    return round(best / MONTH * 2) / 2, round(expected / MONTH * 2) / 2, round(later * 2) / 2


def step(rec: dict, load: float, util: str, day: date | None = None) -> dict:
    """The timeline's step for a load of 75 MW and more: its label, who decides it, its months and what they rest on."""
    g, d = grid(rec), day or today()
    if g["grid"] != "ERCOT":
        op = OPERATORS.get(g["grid"])
        theirs = ", its grid operator's" if op else ""
        return {"label": f"Large-load interconnection ({load:,.0f} MW) and the utility's studies",
                "authority": f"{util}" + (f" and {op}" if op else "") + " (the utility's large-load study)",
                "months": PLANNED,
                "basis": f"{_outside(g)}; the utility's load study{theirs} and the agreement, on a planning range"
                         + (f"; {_pool()}" if g["grid"] == "SPP" else "") + _open(g)}
    z, r = facts()["batch_zero"], facts()["rule"]
    m, (_, _, batch) = months(d), window(d)
    study = [round((_day(z[k]) - _day(z["filed_by"])).days / MONTH * 2) / 2 for k in ("report_first_planned", "report")]
    return {"label": f"ERCOT large-load interconnection ({load:,.0f} MW) and the TSP's studies",
            "authority": f"{util} and ERCOT (the State's rule for 75 MW and above, {r['cite']}; ERCOT's batch study)",
            "months": m,
            "basis": "for a site with no request on file: ERCOT studies large loads in batches, and one not filed "
                     f"by {said(z['filed_by'])} waits for the next ({batch}{unread('next_batch', d)}); the study then "
                     f"takes {study[0]:g} months as the first batch was planned, {study[1]:g} as it runs now, with "
                     f"{r['sign_within_days']} days to sign after it; the difficult case is one batch later. A site in "
                     f"the first batch hears its megawatts by {said(z['report'])} and signs by {said(z['commit_by'])}"
                     f"{unread('batch_zero', d)}{_open(g)}"}


def stands(g: dict) -> str:
    """The tract's grid as a sentence says it, and as the record's guess where the record does not settle it."""
    return ("the record puts the tract on " if g["open"] else "the tract is on ") + GRIDS.get(g["grid"], "ERCOT's grid")


def operator(g: dict) -> str:
    """Whose transmission plan covers a tract outside ERCOT."""
    return f"{OPERATORS[g['grid']]}'s" if g["grid"] in OPERATORS else "the utility's own"


def _outside(g: dict) -> str:
    return (f"{stands(g)}, where the State's rule on large loads ({facts()['rule']['cite']}) and ERCOT's batches do "
            "not apply")


def _open(g: dict) -> str:
    return f". Which grid serves the tract is open: {g['open']}" if g["open"] else ""


def _pool() -> str:
    s = facts()["spp"]
    return (f"the Southwest Power Pool studies loads of {s['threshold_mw']} MW and more by a process of its own, in "
            f"effect since {said(s['in_effect'])}, in {s['study_days']} days where the load comes with generation"
            f"{unread('spp')}")


def asks(rec: dict, load: float) -> str | None:
    """What the State asks of a customer before a study: the land, the fee, the security, the water. It names no size,
    since a search shows a tract's facts to a client's consultant too, who is not told what the client screens for."""
    if not applies(rec, load):
        return None
    r = facts()["rule"]
    return ("before ERCOT studies a load of 75 MW and more the State asks for a deed, a lease or a signed option on "
            f"the land, {dollars(r['study_fee_usd'])} for the study, {dollars(r['security_usd_per_mw'])} a megawatt as "
            f"security, and the volume, source, supplier and cooling of its water (PUC rule, {r['cite']}, in effect "
            f"since {said(r['in_effect'])}{unread('rule')})")


def security(rec: dict, load: float) -> str | None:
    """What that security comes to for this load, and what of it a site can lose."""
    if not applies(rec, load):
        return None
    r = facts()["rule"]
    return (f"the State's security for {load:,.10g} MW comes to {dollars(r['security_usd_per_mw'] * load)}, posted "
            f"before the study; {r['kept_share']:.0%} of it is kept for megawatts that ERCOT allots and the request "
            f"gives up, and all of it where the request is neither signed nor withdrawn within {r['sign_within_days']} "
            f"days ({r['cite']}{unread('rule')})")


def open_questions(rec: dict, load: float, day: date | None = None) -> list[str]:
    """What only the utility and the grid operator can answer for a load of 75 MW and more."""
    d = day or today()
    if load < facts()["threshold_mw"]:
        return []
    g = grid(rec)
    out = [f"which grid would serve the tract: {g['open']}, and the State's rule on large loads and ERCOT's batches "
           "hold on ERCOT's grid alone; the utility says"] if g["open"] else []
    if g["grid"] != "ERCOT":
        return out + [f"the utility's large-load study, its cost and the earliest in-service year: {_outside(g)}"]
    z = facts()["batch_zero"]
    return out + ["whether a large-load interconnection request for this site is on file with ERCOT, and its queue "
                  f"position: one not filed by {said(z['filed_by'])} waits for {window(d)[2]}{unread('next_batch', d)}"]


def halt(day: date | None = None) -> str:
    """The stop on data center approvals the governor-elect has announced: as an announcement, and past its day as a
    question."""
    d, h = day or today(), facts()["halt"]
    if d <= _day(h["from"]):
        return ("whether a State halt on data center approvals takes effect: one has been announced for after "
                f"{said(h['from'])}, when the new governor takes office, until the Legislature passes new protections; "
                f"no order is out, so what it would stop is not known (read {said(h['read_on'])})")
    return ("whether a State halt on data center approvals is in force, and what it stops: one was announced for "
            f"after {said(h['from'])} (the State's orders were last read {said(h['read_on'])})")


def _named(rec: dict) -> str:
    """The county by its name alone, also where a file writes "HOOD COUNTY"."""
    return re.sub(r"\s+county$", "", str(rec.get("parcel.county") or rec.get("county") or "").strip(), flags=re.I)


def _own(rec: dict) -> tuple[str, dict] | None:
    """The tract's county and its own rules on data centers. Inside a city's limits the county's rules end."""
    name, city = _named(rec).casefold(), str(rec.get("parcel.in_city") or "")
    own = next(((f"{k} County", v) for k, v in facts()["counties"].items() if k.casefold() == name), None)
    return own if city.upper() in ("", "NONE") else None


def unknown(rec: dict) -> str:
    """The question where no rule of the county is on file: has it any of its own on data centers?"""
    known = " and ".join(f"{k}'s" for k in facts()["counties"])
    return (f"whether {_named(rec) or 'the'} County has rules of its own on data centers — only {known} are on file "
            "here; the orders of its commissioners court")


def county(rec: dict, acres: float | None = None, day: date | None = None) -> dict | None:
    """What the county itself asks of a data center: the facts, what stands against the tract, and what to confirm."""
    if not (own := _own(rec)):
        return None
    name, rule = own
    out: dict = {"facts": [], "penalties": [], "confirm": []}
    if h := rule.get("halt"):
        out["penalties"].append(f"{name}'s {HALTED}, in force since {said(h['since'])}: no construction and no permit "
                                f"until its review is done{unread(name, day)}")
        out["facts"].append(f"{name}'s own target dates for that review: the report {said(h['report'])}, the vote on "
                            f"it {said(h['vote'])}, draft rules {h['rules']} (its status report of December 14, 2026)")
        out["confirm"].append(f"whether {name}'s moratorium still stands: the Attorney General's Opinion KP-0545 of "
                              "December 2026 says that a county has no authority to halt development, and an opinion "
                              "does not bind the courts")
    if c := rule.get("cover"):
        room = f": {acres * c['share']:,.0f} of these {acres:,.0f} acres" if acres and acres >= 10 else ""
        out["penalties"].append(f"{name} lets buildings, power plants, parking and paving cover {c['share']:.0%} of a "
                                f"data center's tract and no more{room} ({c['cite']}, amended {said(c['since'])}; "
                                f"{c['power']}){unread(name, day)}")
    if p := rule.get("plan"):
        out["confirm"].append(f"{name}'s concept plan for a data center, which the commissioners court decides after a "
                              "public hearing: drainage, the water committed to the project, wastewater, noise, "
                              "light, traffic, a plan for battery fires and the money set aside for removal "
                              f"({p['cite']} and {p['hearing']})")
    return out


def county_step(rec: dict, day: date | None = None) -> dict | None:
    """The step a county's own rules on data centers put before the plat, on its own dates where it has given them."""
    if not (own := _own(rec)):
        return None
    (name, rule), d = own, day or today()
    if h := rule.get("halt"):
        wait = [max(1.0, round((_day(h[k]) - d).days / MONTH * 2) / 2) for k in ("vote", "rules_by")]
        return {"label": f"{name}'s {HALTED}", "authority": f"{name} commissioners court",
                "months": (wait[0], wait[1], wait[1] + 12),
                "basis": "no construction and no permit until its review is done; by its own target dates the vote on "
                         f"the report is on {said(h['vote'])} and draft rules follow in {h['rules']}; the difficult "
                         f"case is a year later{unread(name, d)}"}
    p = rule["plan"]
    return {"label": f"{name}'s concept plan for a data center",
            "authority": f"{name} commissioners court, after a public hearing", "months": (3.0, 6.0, 12.0),
            "basis": "the county takes in no plat or permit before it approves a concept plan with its studies of "
                     f"drainage, water, wastewater, noise and traffic ({p['cite']}, {p['hearing']}); a planning range"
                     f"{unread(name, d)}"}


def letter(rec: dict, load: float) -> str:
    """The question on the study in a letter to the utility, by the tract's grid and by the load where one is given."""
    g = grid(rec)
    which = "on which grid the meter would lie, ERCOT's or another; and " if g["open"] else ""
    if g["grid"] != "ERCOT":
        op = OPERATORS.get(g["grid"])
        return (f"{which}whether the load would enter your own large-load study" + (f" or {op}'s" if op else "")
                + ", what it costs and how long it takes")
    if load < facts()["threshold_mw"]:
        return (f"{which}whether the load, or a later phase of it, would enter ERCOT's large-load interconnection "
                "process (75 MW and above at one site)")
    z = facts()["batch_zero"]
    return (f"{which}whether a large-load interconnection request for this site is on file with ERCOT, in which batch "
            f"study and under what classification; and, where none was filed by {said(z['filed_by'])}, when you would "
            f"take one for the next batch and what you ask with it under {facts()['rule']['cite']}")


def due(within: int = 0, day: date | None = None) -> list[tuple[str, date, date]]:
    """The facts to be read again within so many days: the key, the day it was read, the day it is due."""
    d = (day or today()) + timedelta(days=within)
    return sorted(((k, _day(v["read_on"]), _day(v["read_again_by"])) for k, v in _dated().items()
                   if _day(v["read_again_by"]) <= d), key=lambda x: x[2])


def main() -> int:
    ap = argparse.ArgumentParser(description="the facts on large loads and the day by which each is to be read again")
    ap.add_argument("--due", type=int, default=3650, metavar="DAYS", help="only those due within so many days")
    rows = due(ap.parse_args().due)
    for k, read, by in rows:
        print(f"{k:<14} read {read}, to be read again by {by}{'  LATE' if late(k) else ''}")
        for p in _dated()[k]["papers"]:
            print(f"               {p['url']}")
    if not rows:
        print("nothing is due")
    return 0


if __name__ == "__main__":
    sys.exit(main())
