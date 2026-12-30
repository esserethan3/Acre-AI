"""
edwardsplan: the plan TCEQ approves before ground is broken over the Edwards Aquifer (30 TAC chapter 213).

    at(rec) -> dict | None               which plan the tract needs, by the zone its centre lies in
    clause(rec) -> str                   the plan in few words, behind the zone's name  (sitelines.groundwater_line)
    read(rec, homes) -> dict | None      what the readiness read says and asks    (readiness.development_readiness)
    step(rec, homes) -> dict | None      the timeline's step                      (timeline.steps_for)
    next_step(rec) -> str | None         what a lot developer does about it       (strategyscore.develop_lots)
    row(rec) -> dict | None              the plan in the evidence checklist       (present.checklist)
    fee(acres, homes) -> int             TCEQ's fee for the application

The lots score has long taken 12 points for the recharge zone and the cost model $42,000 for the plan, and until
2026-12-30 no page said whose approval that is, how long it takes or what waits for it.

- Over the RECHARGE ZONE any building, road or clearing needs a water pollution abatement plan, and a geologist's
  assessment of the site with it, except for homes on less than ten acres. A home on a lot of more than five acres is
  no regulated activity, and the road that a subdivision builds to it is one.
- In the CONTRIBUTING ZONE upstream the same work needs a contributing zone plan where it disturbs five acres or more,
  or is part of a development that does.
- In the TRANSITION ZONE only fuel tanks need a plan, and none is told here.

The zone at the tract's centre is on its record (parcel.edwards_zone, platform/bulk/designations_bulk.py). The rule
holds in eight counties; where the layer's outlines run over their lines into a neighbour, no plan is told.
"""
from __future__ import annotations

import os
import re
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from landscore import acres_phrase                                         # noqa: E402

LII = "https://www.law.cornell.edu/regulations/texas/30-Tex-Admin-Code-SS-213-"
EAPP = "https://www.tceq.texas.gov/permitting/eapp/"
READ = "2026-12-30"
# The papers. Each number below stands in the passage on file, and a check holds the two together.
PAPERS = {
    "activity": {"url": LII + "3", "excerpt": "sources/state/30-tac-213.3-regulated-activity.excerpt.txt"},
    "approval": {"url": LII + "4", "excerpt": "sources/state/30-tac-213.4-edwards-plan-approval.excerpt.txt"},
    "plans": {"url": LII + "5", "excerpt": "sources/state/30-tac-213.5-edwards-plans.excerpt.txt"},
    "contributing": {"url": LII + "21", "excerpt": "sources/state/30-tac-213.21-contributing-zone.excerpt.txt"},
    "contributing approval": {"url": LII + "23",
                              "excerpt": "sources/state/30-tac-213.23-contributing-zone-plans.excerpt.txt"},
    "review": {"url": EAPP + "review.html", "excerpt": "sources/state/tceq-edwards-review-2026-12-30.excerpt.txt"},
    "plan page": {"url": EAPP + "wpap.html",
                  "excerpt": "sources/state/tceq-edwards-abatement-plan-2026-12-30.excerpt.txt"},
    "fees": {"url": "https://www.tceq.texas.gov/downloads/permitting/edwards-aquifer/forms/f-0574-fee-form.pdf",
             "excerpt": "sources/state/tceq-0574-edwards-fees.excerpt.txt"}}
COUNTIES = frozenset({"Kinney", "Uvalde", "Medina", "Bexar", "Comal", "Hays", "Travis", "Williamson"})  # 213.3(8)
PLANS = {"recharge": ("water pollution abatement plan", "30 TAC 213.4 and 213.5"),
         "contributing": ("contributing zone plan", "30 TAC 213.21 and 213.23")}
DISTURBED_ACRES = 5                                    # 213.21(b): the contributing zone's rules begin here
GEOLOGIST_ACRES = 10                                   # 213.5(b)(3): homes on less need no geologic assessment
LIGHT_COVER = 20                                       # 213.5(b)(4): percent; below it homes build no lasting controls
DAYS = {"queue": 14, "comments": 30, "complete": 30, "review": 90, "answer": 14}
YEARS = "two"                                          # 213.4(h): the approval ends unless a tenth is built by then
FEES = {True: ((5, 1_500), (10, 3_000), (40, 4_000), (100, 6_500), (500, 8_000), (None, 10_000)),
        False: ((1, 3_000), (5, 4_000), (10, 5_000), (40, 6_500), (100, 8_000), (None, 10_000))}
MONTH = 365.25 / 12


def _acres(rec: dict) -> float | None:
    for f in ("parcel.gross_acres", "parcel.acquisition_acres"):
        try:
            a = float(rec.get(f) or 0)
        except (TypeError, ValueError):
            continue
        if a > 0:
            return a
    return None


def _county(rec: dict) -> str:
    return re.sub(r"\s+county$", "", str(rec.get("parcel.county") or rec.get("county") or "").strip(),
                  flags=re.I).title()


def _in_city(rec: dict) -> bool:
    return str(rec.get("parcel.in_city") or "").strip().upper() not in ("", "NONE")


def at(rec: dict) -> dict | None:
    """{"zone": "recharge" or "contributing", "acres", "county"}, or None: outside both, on the transition zone alone,
    in a county the rule does not name, or a tract of the contributing zone too small to disturb five acres."""
    zone, acres, county = str(rec.get("parcel.edwards_zone") or "").lower(), _acres(rec), _county(rec)
    if county and county not in COUNTIES:
        return None
    if "recharge" in zone:
        kind = "recharge"
    elif "contributing" in zone and (acres is None or acres >= DISTURBED_ACRES):
        kind = "contributing"
    else:
        return None
    return {"zone": kind, "acres": acres, "county": county}


def fee(acres: float, homes: bool) -> int:
    """TCEQ's fee by the acres inside the tract's lines: for more than one home, or for another use."""
    return next(usd for below, usd in FEES[homes] if below is None or acres < below)


def _geologist(r: dict, homes: bool) -> bool:
    return r["zone"] == "recharge" and not (homes and r["acres"] is not None and r["acres"] < GEOLOGIST_ACRES)


def clause(rec: dict) -> str:
    """The plan in few words, to stand behind the zone's name; nothing where none is needed."""
    r = at(rec)
    if not r:
        return ""
    plan = PLANS[r["zone"]][0]
    return (f": no ground is broken before TCEQ approves a {plan}" if r["zone"] == "recharge" else
            f": work that disturbs {DISTURBED_ACRES} acres or more waits for TCEQ's approval of a {plan}")


def read(rec: dict, homes: bool = False) -> dict | None:
    """The readiness read's facts, estimates and open questions."""
    r = at(rec)
    if not r:
        return None
    plan, cite = PLANS[r["zone"]]
    out: dict[str, list[str]] = {"facts": [], "estimates": [], "confirm": []}
    out["facts"].append(f"over the Edwards Aquifer's recharge zone — TCEQ approves a {plan} before any ground is "
                        f"broken ({cite})" if r["zone"] == "recharge" else
                        f"in the Edwards Aquifer's contributing zone — TCEQ approves a {plan} before ground is "
                        f"broken on work that disturbs {DISTURBED_ACRES} acres or more ({cite})")
    if r["acres"]:
        out["estimates"].append(f"TCEQ's fee for the Edwards Aquifer plan on {acres_phrase(r['acres'])}: "
                                f"${fee(r['acres'], homes):,} (form TCEQ-0574)")
    if _geologist(r, homes):
        out["confirm"].append("a geologist's assessment for TCEQ's Edwards Aquifer plan: every way by which a "
                              "contaminant could reach the aquifer from the tract")
    return out


def step(rec: dict, homes: bool = False) -> dict | None:
    """The approval as a step of the timeline: its label, its authority, its months at best, as expected and in a
    difficult case, and what they rest on. `plat_waits` holds the months by which a county's plat comes later for it:
    Comal County takes a plat application over the recharge zone only with TCEQ's word that the plan's application is
    accepted, and approves the final plat once the plan is approved (county_rules.yaml, COMAL_WPAP_REQUIRED)."""
    r = at(rec)
    if not r:
        return None
    plan, cite = PLANS[r["zone"]]
    where = ("over the recharge zone" if r["zone"] == "recharge" else
             f"in the contributing zone, on work that disturbs {DISTURBED_ACRES} acres or more,")
    waits = r["zone"] == "recharge" and r["county"] == "Comal"
    return {"label": f"TCEQ's approval of the Edwards Aquifer {plan}",
            "authority": f"TCEQ, Edwards Aquifer Protection Program ({cite})",
            "months": (round((DAYS["queue"] + DAYS["comments"]) / MONTH, 1),
                       round((DAYS["complete"] + DAYS["review"]) / MONTH, 1),
                       round((2 * DAYS["complete"] + DAYS["review"] + 2 * DAYS["answer"]) / MONTH, 1)),
            "basis": f"{where} no ground is broken before it. TCEQ takes up an application about two weeks after it "
                     f"comes, has {DAYS['complete']} days to say whether it is complete and {DAYS['review']} more to "
                     f"review it, and hears the public for {DAYS['comments']}; one sent back waits its turn again"
                     + ("; a geologist's assessment of the site goes with it" if _geologist(r, homes) else "")
                     + (f"; the fee is ${fee(r['acres'], homes):,}" if r["acres"] else "")
                     + f"; the approval ends after {YEARS} years unless more than a tenth is built",
            "plat_waits": tuple(round(d / MONTH, 1) for d in (DAYS["queue"], DAYS["complete"], 2 * DAYS["complete"]))
                          if waits else None,
            "plat_basis": "Comal County takes a plat application here with TCEQ's word that the Edwards Aquifer plan's "
                          "application is accepted, and approves the final plat once the plan is approved"
                          if waits else None}


def row(rec: dict) -> dict | None:
    """The plan as a row of the presentation's evidence checklist: item, evidence, authority, next."""
    r = at(rec)
    if not r:
        return None
    over = "over the Edwards Aquifer's recharge zone" if r["zone"] == "recharge" else (
        "in the Edwards Aquifer's contributing zone")
    return {"item": "Edwards Aquifer plan", "evidence": f"the tract's centre lies {over} on TCEQ's map",
            "authority": "TCEQ, Edwards Aquifer Protection Program",
            "next": f"A {PLANS[r['zone']][0]}, approved by TCEQ before ground is broken"
                    + (f" on {DISTURBED_ACRES} acres or more" if r["zone"] == "contributing" else "")
                    + ("; a geologist's assessment of the site goes with it" if _geologist(r, True) else "")}


def next_step(rec: dict) -> str | None:
    """What a lot developer does about the plan before the roads are laid out."""
    r = at(rec)
    if not r:
        return None
    plan, cite = PLANS[r["zone"]]
    if r["zone"] == "contributing":
        return ("Plan for TCEQ's approval before any ground is broken: the tract lies in the Edwards Aquifer's "
                f"contributing zone, where a subdivision that disturbs {DISTURBED_ACRES} acres or more needs a {plan} "
                f"({cite}).")
    study = " Hire a geologist for the assessment it asks." if _geologist(r, True) else ""
    plat = (" Comal County approves no final plat before TCEQ has approved the plan."
            if r["county"] == "Comal" and not _in_city(rec) else "")
    return ("Plan for TCEQ's approval before any ground is broken: the tract lies over the Edwards Aquifer's recharge "
            f"zone, where a subdivision's roads and buildings need a {plan} ({cite}).{study} Homes with "
            f"{LIGHT_COVER}% impervious cover or less need no lasting runoff controls.{plat}")
