#!/usr/bin/env python3
"""
plan_coverage — the intake ledger, written into docs/data-intake-plan.md.
    python3 platform/bulk/plan_coverage.py          # rewrite the block in place
    python3 platform/bulk/plan_coverage.py --print  # just show it
The block between <!-- coverage:start --> and <!-- coverage:end --> is
generated; everything else in the plan is prose and stays hand-written.
Counts are counties, out of the county files on disk; a FAILED pass is one
the ledger recorded as failed on its last attempt (an outage, mostly), and
the ledger message says which.
"""
from __future__ import annotations
import os, sys
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import intake_chain as ic                                           # noqa: E402

PLAN = os.path.join(ROOT, "platform", "docs", "data-intake-plan.md")
START, END = "<!-- coverage:start -->", "<!-- coverage:end -->"
LABEL = {"highway": "state highway / interstate / freeway exit distance", "roads": "nearest mapped public road",
         "traffic": "TxDOT count station",
         "city": "city limits / ETJ, nearest 50k+ city", "designations": "Opportunity Zone, nonattainment, electric utility",
         "zoning": "city zoning (where published)", "schools": "school district + TEA rating",
         "projects": "funded TxDOT project", "growth": "county growth, tract jobs",
         "facilities": "rail, airport, military", "services": "hospital, fire station, school, cemetery, dam, wind, solar, quakes, freight terminals", "environment": "TCEQ registries",
         "wells": "TWDB drillers' reports", "grid": "transmission and substations",
         "soil": "SSURGO map unit, septic, slope, dwellings", "geology": "Geologic Atlas formation, lithology, faults",
         "pipelines": "RRC pipelines, gas line, disposal wells",
         "streams": "NHD nearest reach, perennial water, pond or lake",
         "wetlands": "NWI nearest vegetated wetland",
         "landcover": "NLCD 2021 class mix", "buildings": "Overture footprints in a parcel-sized circle", "flood": "FEMA SFHA share",
         "floodzones": "NFHL floodway and 0.2% shares, NFIP claims, disasters",
         "slope": "3DEP elevation, slope, relief", "fuels": "LANDFIRE fuel model, burnable share",
         "activity": "platted lots within a mile, tenure-guarded sales", "growth": "county growth, tract jobs, permits per 1k",
         "fiber": "FCC 477 fiber block: provider, speeds, distance to the nearest served block",
         "energy": "ERCOT queue for the county; nearest EIA-860 plant, operating and proposed; nearest planned transmission project (ERCOT TPIT)",
         "drivetime": "minutes by road to the freeway exit, hospital and town (OSM graph)",
         "roll": "new on the roll, changed hands, new accounts and turnover within a mile since the earlier StratMap vintage",
         "taxroll": "the district's exemptions, homestead, total exemption, open-space appraisal and rollback estimate (its own roll export)"}
TAXROLL_LEDGER = os.path.join(ic.CAD, ".taxroll.json")


def taxroll_row(all_c: list) -> str:
    """The tax-roll pass keeps its own ledger (taxroll_sweep): ok where the
    district's export stamped the county, and the rest are not failures but
    districts whose export this network cannot reach — said as such."""
    led = ic._load(TAXROLL_LEDGER) if os.path.exists(TAXROLL_LEDGER) else {}
    ok = [c for c in all_c if led.get(c, {}).get("status") == "ok"]
    tried = [c for c in all_c if c in led and c not in ok]
    rest = len(all_c) - len(ok) - len(tried)
    note = f"no reachable export: {rest} districts (manual downloads; see taxroll-sweep.md)" + (f"; unread: {', '.join(sorted(tried)[:4])}" if tried else "")
    return f"| `taxroll` | {LABEL['taxroll']} | {len(ok)} | {len(tried)} | {rest} | {note} |"


def block() -> str:
    ledger, grid_led = ic._load(ic.LEDGER), ic._load(ic.GRID_LEDGER)
    all_c = ic.counties_on_disk()
    rows = []
    for p in ic.ORDER:
        if p == "taxroll":
            rows.append(taxroll_row(all_c)); continue
        ok = [c for c in all_c if ledger.get(c, {}).get(p) == "ok" or (p == "grid" and grid_led.get(c) == "ok")]
        failed = [c for c in all_c if c not in ok and str(ledger.get(c, {}).get(p, "")).startswith("FAILED")]
        todo = len(all_c) - len(ok) - len(failed)
        note = ("" if not failed else
                f"failed: {', '.join(sorted(failed)[:6])}{'…' if len(failed) > 6 else ''}")
        rows.append(f"| `{p}` | {LABEL.get(p, p)} | {len(ok)} | {len(failed)} | {todo} | {note} |")
    return "\n".join([
        START,
        f"Intake ledger, {date.today().isoformat()} — counties of {len(all_c)} on disk "
        f"(`python3 platform/bulk/plan_coverage.py` rewrites this block; `intake_chain.py --status` prints it live).",
        "The ledger was reset on 2026-09-15 for the parcel-repair chain, so a county still to run keeps the stamps the",
        "last statewide run gave the parcels it had then and none on the parcels the repair added: \"to run\" is the",
        "repair re-run, not a county never measured; a failed pass names its reason and is retried by rerunning the chain.",
        "",
        "| pass | stamps | ok | failed | to run | |",
        "|---|---|---:|---:|---:|---|",
        *rows,
        END])


def main() -> None:
    text = block()
    if "--print" in sys.argv:
        print(text); return
    with open(PLAN, encoding="utf-8") as fh:
        plan = fh.read()
    if START in plan and END in plan:
        plan = plan[:plan.index(START)] + text + plan[plan.index(END) + len(END):]
    else:
        anchor = "\n## "
        i = plan.index(anchor, plan.index("## ") + 3) if plan.count("## ") > 1 else len(plan)
        plan = plan[:i] + "\n" + text + "\n" + plan[i:]
    with open(PLAN, "w", encoding="utf-8") as fh:
        fh.write(plan)
    print(f"coverage block written to {os.path.relpath(PLAN, ROOT)}")


if __name__ == "__main__":
    main()
