#!/usr/bin/env python3
"""
ossf_agents — which Texas counties run their own septic rules, from the state.

    python3 platform/bulk/ossf_agents.py            # fill the cache, then report
    python3 platform/bulk/ossf_agents.py --report   # report from cache only
    python3 platform/bulk/ossf_agents.py --redo Parker Kerr

WHY THIS EXISTS. The ordinance queue rests on a claim this repo has measured and
written down: there is no bulk source for Texas county subdivision rules.
Municode carries 337 Texas clients and zero counties; American Legal and
eCode360 refuse automated access; county domains rot. Every county is a
document hunt, and 237 of them are still on statutory floors.

That claim is true and it is also narrower than it has been treated. It is about
the LOT-SIZE NUMBER. A different question — DOES THIS COUNTY HAVE ITS OWN SEPTIC
ORDER AT ALL? — has a complete, authoritative, statewide answer, and the state
publishes it.

30 TAC 285.10 makes a local government an OSSF "authorized agent" only after
TCEQ approves its order, ordinance or resolution. TCEQ's own instructions add
the part that matters here: "If proposing more stringent standards than 30 TAC,
Chapter 285, the draft order ... must be submitted to TCEQ with a written
justification demonstrating how each more stringent requirement will provide
greater protection ... before publishing the notice for a public meeting."

So a county that is NOT an authorized agent cannot have a local septic rule
stricter than the state's, because there is no instrument to carry one — its
permits are issued by a TCEQ regional office against 30 TAC 285 itself. For
those counties 285.4(a)(1)'s half-acre and one-acre figures are not this
platform's assumption. They are the operative law, and the only remaining way
to raise a lot-size floor is the county's ch. 232 subdivision regulations.

WHAT THIS DOES AND DOES NOT SETTLE. It does not give a number. Parker proves
why: Parker IS an authorized agent, but its one-acre floor is written in its
SUBDIVISION regulations, not its septic order — so agent status did not predict
where the rule lived, only that a rule was plausible. What this does give is a
partition of 254 counties into the ~40 that hold a TCEQ-approved local order
and the ~214 that hold none, which is a far better prior on "will this county
deviate?" than lead count alone, and it converts a large block of counties from
"floor assumed, unread" to "floor is the statute, and here is the state's own
record that nothing local displaces it."

THE SOURCE. TCEQ's OSSF contacts search, one POST per county:
    https://www6.tceq.texas.gov/oars/index.cfm?fuseaction=search.results
It returns every authorized agent with jurisdiction in the county and the area
each serves — the county itself, cities within it, river authorities, and the
TCEQ region that covers the remainder. 254 requests, cached, one second apart;
a county already in the cache is never re-fetched.
"""

from __future__ import annotations
import argparse, json, os, re, sys, time, urllib.parse, urllib.request, html

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cadio                                            # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
CAD = os.path.join(ROOT, "cad_local")
CACHE = os.path.join(CAD, ".ossf_agents.json")

FORM = "https://www6.tceq.texas.gov/oars/index.cfm?fuseaction=search.county"
POST = "https://www6.tceq.texas.gov/oars/index.cfm?fuseaction=search.results"
UA = "Acre-AI research (county OSSF authorized-agent lookup; 1 req/sec)"
PAUSE = 1.0


def read_cache() -> tuple[dict, cadio.Stamp | None]:
    """The ledger, or an empty one on the first run.

    cadio.read raises on a missing file by design — every other caller reads a
    county file that must already exist, and inventing an empty dict there
    would turn "the 7.5 GB cache is gone" into a silent no-op. This ledger is
    the opposite case: absent IS the starting state, so the exception is
    handled here rather than softened there.
    """
    try:
        return cadio.read(CACHE)
    except FileNotFoundError:
        return {}, None


def _get(url: str, data: bytes | None = None) -> str:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as fh:
        return fh.read().decode("utf-8", "replace")


def _canon(name: str) -> str:
    """Fold a county name to a form both spellings agree on.

    .title() was doing this job and getting four counties wrong. TCEQ's form
    says MCLENNAN, MCMULLEN, MCCULLOCH and DE WITT; this platform says
    McLennan, McMullen, McCulloch and DeWitt. .title() produces "Mclennan" and
    "De Witt", neither of which matches, so those four resolved to "?" in the
    research queue — a silent hole in a register that reports 254 of 254.

    Case and internal spaces are the only differences that occur, so fold both
    away and compare on letters alone.
    """
    return re.sub(r"[^a-z]", "", name.lower())


def county_codes() -> dict[str, str]:
    """County name -> the form's CNTY_CD, read from the form itself.

    Read, never hardcoded: the codes are positional over an alphabetical list,
    so any future change to that list silently shifts every county after it.

    Keyed on the platform's own spelling where one matches, so the cache reads
    back under the names the rest of the code uses.
    """
    import sys as _sys
    _sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        from counties import ROSTER                          # noqa: PLC0415
        canon = {_canon(n): n for n in ROSTER}
    except Exception:                                        # noqa: BLE001
        canon = {}
    page = _get(FORM)
    out = {}
    for val, name in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)</option>',
                                page, flags=re.I):
        name = html.unescape(name).strip()
        if val and val.lower() != "all" and name:
            out[canon.get(_canon(name), name.title())] = val
    return out


def parse(page: str) -> dict:
    """Agent rows out of one result page.

    The page is a table of (authorized agent, area served) plus a TCEQ region
    row. Rows are recovered by stripping tags and reading the cell run after
    the "Search Results" heading, which survives the markup churn a table
    parser would not.
    """
    s = re.sub(r"<script.*?</script>", "", page, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", "", s, flags=re.S | re.I)
    cells = [html.unescape(c).strip() for c in re.split(r"<[^>]+>", s)]
    cells = [re.sub(r"\s+", " ", c) for c in cells if c.strip()]
    try:
        start = len(cells) - 1 - cells[::-1].index("Search Results")
    except ValueError:
        return {"agents": [], "region": None, "parsed": False}
    rows, region = [], None
    i = start + 1
    # skip the two header cells
    while i < len(cells) and cells[i] in ("Authorized Agent", "Area Served"):
        i += 1
    while i < len(cells):
        agent = cells[i]
        if agent.lower().startswith("return to top"):
            break
        if agent.upper().startswith("REGION "):
            region = agent
            i += 1
            continue
        area = cells[i + 1] if i + 1 < len(cells) else ""
        if area.lower().startswith("return to top") or area.upper().startswith("REGION "):
            area = ""
            i += 1
        else:
            i += 2
        rows.append({"agent": agent, "area": area})
    return {"agents": rows, "region": region, "parsed": True}


def classify(county: str, rec: dict) -> dict:
    """Is the COUNTY itself an authorized agent, and who else is?

    The distinction the queue cares about is county-level: a city agent inside
    the county governs its own limits, which is where this platform's leads are
    NOT — every lead is unincorporated by construction.
    """
    up = _canon(county)
    county_agent = None
    cities = []
    for r in rec.get("agents", []):
        a = _canon(r["agent"])
        # Folded the same way as the name, so "MCLENNAN COUNTY AUTHORIZED
        # AGENT" matches McLennan and "DE WITT COUNTY" matches DeWitt.
        if a.startswith(up + "county") or a.startswith("countyof" + up):
            county_agent = r
        else:
            cities.append(r)
    return {
        "county_is_agent": county_agent is not None,
        "county_area_served": (county_agent or {}).get("area"),
        "other_agents": len(cities),
        "region": rec.get("region"),
    }


def fetch(counties: list[str], codes: dict[str, str], cache: dict,
          pause: float = PAUSE) -> int:
    n = 0
    for c in counties:
        code = codes.get(c)
        if code is None:
            cache[c] = {"error": "county not in the TCEQ form's list"}
            continue
        try:
            page = _get(POST, urllib.parse.urlencode({"CNTY_CD": code}).encode())
            rec = parse(page)
            if not rec["parsed"]:
                cache[c] = {"error": "result page had no Search Results block"}
            else:
                cache[c] = {**rec, **classify(c, rec), "fetched": time.strftime("%Y-%m-%d")}
                n += 1
        except Exception as e:                          # noqa: BLE001
            cache[c] = {"error": f"{type(e).__name__}: {e}"}
        time.sleep(pause)
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true", help="report from cache, fetch nothing")
    ap.add_argument("--redo", nargs="*", default=[], help="re-fetch these counties")
    ap.add_argument("--pause", type=float, default=PAUSE)
    args = ap.parse_args()

    cache, stamp = read_cache()
    if not args.report:
        codes = county_codes()
        # Match on the folded name, not .title(). --redo McLennan happened to
        # work only because .title() produces exactly the mis-spelled key this
        # fix removes; once the cache holds the right spelling it would miss.
        for c in args.redo:
            for k in [k for k in cache if _canon(k) == _canon(c)]:
                cache.pop(k, None)
        todo = [c for c in codes if c not in cache or "error" in cache[c]]
        if todo:
            print(f"fetching {len(todo)} county(ies) from TCEQ, {args.pause:g}s apart "
                  f"(~{len(todo) * args.pause / 60:.0f} min)")
            # flush every 20 so a reaped process keeps what it already paid for
            for i in range(0, len(todo), 20):
                fetch(todo[i:i + 20], codes, cache, args.pause)
                cadio.write(CACHE, cache, stamp)
                cache, stamp = read_cache()
                print(f"  {min(i + 20, len(todo))}/{len(todo)}", flush=True)
        else:
            print("cache complete — nothing to fetch")

    ok = {c: v for c, v in cache.items() if "error" not in v}
    bad = {c: v for c, v in cache.items() if "error" in v}
    agents = sorted(c for c, v in ok.items() if v.get("county_is_agent"))
    print(f"\n{len(ok)} county(ies) resolved, {len(bad)} error(s)")
    print(f"{len(agents)} counties hold their own TCEQ-approved OSSF order; "
          f"{len(ok) - len(agents)} are permitted by a TCEQ regional office "
          f"against 30 TAC 285 directly.\n")
    print("COUNTIES WITH THEIR OWN ORDER (a local septic rule can exist here):")
    for i in range(0, len(agents), 4):
        print("  " + "".join(f"{a:<18}" for a in agents[i:i + 4]))
    if bad:
        print("\nerrors:")
        for c, v in sorted(bad.items()):
            print(f"  {c:<16} {v['error']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
