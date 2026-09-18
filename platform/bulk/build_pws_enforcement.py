"""What the state DID about each public water system's violations
→ data/water/pws_enforcement.json.

THE STATE'S RESPONSE, PER SYSTEM. SDWIS's ENFORCEMENT_ACTION table is every
action a primacy agency or EPA recorded against a system: the formal ones (a
formal notice of violation, an administrative order with or without a penalty,
a boil-water order, a civil or criminal case) and the outcomes (compliance
achieved, a variance issued, unresolved). The violations store says what a
system was cited for and whether the record shows it closed; this says what
was done about it, in EPA's own action vocabulary.

THE TABLE HAS NO PRIMACY COLUMN, AND THE FILTER THAT LOOKS RIGHT IS WRONG. A
request for ENFORCEMENT_ACTION/PRIMACY_AGENCY_CODE/TX answers with a 200 and
the NATIONAL table -- 2,246,037 rows, the first of them an Arizona system --
because the column is not on this table and Envirofacts ignores a filter it
cannot apply. The first draft of the acquisition queue recorded that figure as
a Texas count; it is not. The filter that works is PWSID/BEGINNING/TX, which
build_pws_facilities verified selects the primacy set exactly, and every row is
checked for the prefix on arrival (307,708 Texas rows in all; 3,574 formal
state actions, 227 formal federal, 67,002 outcomes -- counted 2026-09-18).

WHAT IS PULLED. Only the formal actions (type codes SF*, EF*) and the outcomes
(SO*, EO*) -- the informal notices and reminders (SI*, EI*: 237,000 rows) are
correspondence, not consequence, and are left where they are. The free-text
comment column (docket numbers, deadlines, occasionally names) is never
requested: the projection happens as each page arrives, so it is never on
disk.

AN ENFORCEMENT ACTION IS NOT A MEASUREMENT. It is the state's response to a
violation, dated. A boil-water order says the state ordered one, on a date; it
says nothing about the water today. And an absent action is an absent record.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pws as _bp                                              # noqa: E402
import build_pws_facilities as _fac                                  # noqa: E402
import build_pws_compliance as _cmp                                  # noqa: E402
import sdwa_archive as _arc                                          # noqa: E402

OUT = os.path.join(ROOT, "data", "water", "pws_enforcement.json")
GEO = os.path.join(_fac.RAW, "geographic_area_tx.jsonl")
VERSION = "pws-enforcement-1"
COLS = ("pwsid", "enforcement_id", "originator_code", "enforcement_date", "enforcement_action_type_code")
DROPPED = ("enforcement_comment_text",)
# The type-code prefixes pulled, each its own Envirofacts query so the count
# per prefix is measured and the informal rows are never fetched.
PREFIXES = ("SF", "EF", "SO", "EO")
SINCE_RECENT = 2020
# The action kinds the clause names, by code, in EPA's words from the reference
# member; anything else prints as its EPA description or its code.
NOTICE = ("SFJ", "EFJ")
ORDER_PENALTY = ("SFO", "SFM", "EFL", "EF!")
ORDER_NO_PENALTY = ("SFL",)
BOIL = ("SFH", "EFH")
HOOKUP_BAN = ("SF5",)
COURT = ("SFQ", "SFR", "SFS", "SFT", "SFU", "SFV", "SFW", "SF%", "SF9", "SF&", "SFP",
         "EFQ", "EFR", "EFS", "EFT", "EFU", "EFV", "EFW", "EF%", "EF9", "EF&", "EF-", "EF<", "EF=")
ACHIEVED = ("SOX", "EOX")
VARIANCE = ("SOY", "SOZ")
UNRESOLVED = ("SO7", "EO7")


class SourceNotAsDeclared(_fac.SourceNotAsDeclared):
    pass


def _pull_prefix(prefix: str, force: bool) -> list[dict]:
    """Every Texas row whose action type begins `prefix`, projected to COLS as it arrives."""
    cache = os.path.join(_fac.RAW, f"enforcement_tx_{prefix}_projected.jsonl")
    if os.path.exists(cache) and not force:
        with open(cache, encoding="utf-8") as fh:
            return [json.loads(l) for l in fh if l.strip()]
    base = f"{_fac.EF}/ENFORCEMENT_ACTION/PWSID/BEGINNING/TX/ENFORCEMENT_ACTION_TYPE_CODE/BEGINNING/{prefix}"
    total = json.loads(_fac._curl(f"{base}/COUNT/JSON"))[0]["TOTALQUERYRESULTS"]
    rows, start = [], 0
    while start < total:
        end = min(start + _fac.PAGE, total) - 1
        page = json.loads(_fac._curl(f"{base}/ROWS/{start}:{end}/JSON"))
        if not page:
            raise SourceNotAsDeclared(f"ENFORCEMENT_ACTION {prefix}: nothing at rows {start}:{end}")
        rows.extend({c: r.get(c) for c in COLS} for r in page)
        start = end + 1
        print(f"  ENFORCEMENT_ACTION {prefix} {len(rows):,}/{total:,}", file=sys.stderr)
    if len(rows) != total:
        raise SourceNotAsDeclared(f"ENFORCEMENT_ACTION {prefix}: asked for {total:,}, assembled {len(rows):,}")
    off = [r for r in rows if not str(r.get("pwsid") or "").upper().startswith("TX")]
    if off:
        raise SourceNotAsDeclared(f"ENFORCEMENT_ACTION {prefix}: {len(off)} rows are not Texas rows")
    wrong = [r for r in rows if not str(r.get("enforcement_action_type_code") or "").startswith(prefix)]
    if wrong:
        raise SourceNotAsDeclared(f"ENFORCEMENT_ACTION {prefix}: {len(wrong)} rows carry another prefix")
    os.makedirs(_fac.RAW, exist_ok=True)
    tmp = cache + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    os.replace(tmp, cache)
    return rows


def acquire(force: bool = False) -> dict:
    counts = {}
    for p in PREFIXES:
        counts[p] = len(_pull_prefix(p, force))
    return {"retrieved": dt.date.today().isoformat(), "rows_by_prefix": counts, "columns": list(COLS),
            "columns_never_requested": list(DROPPED),
            "filter": "PWSID/BEGINNING/TX — the table carries no primacy column and ignores a primacy filter"}


def build(force: bool = False, out_path: str = OUT) -> dict:
    acq = acquire(force)
    rows = [r for p in PREFIXES for r in _pull_prefix(p, False)]
    ref = _cmp.ref_codes()
    with open(os.path.join(_fac.RAW, _fac.REF_MEMBER), newline="", encoding="utf-8-sig") as fh:
        types = {r["VALUE_CODE"].strip(): r["VALUE_DESCRIPTION"].strip() for r in csv.DictReader(fh)
                 if (r.get("VALUE_TYPE") or "").strip() == "ENFORCEMENT_ACTION_TYPE_CODE"}
    if len(types) < 50:
        raise SourceNotAsDeclared("the reference member no longer names the enforcement action types")
    inventory = _fac._systems()
    counties = _cmp._counties()

    seen = set()
    by_sys: dict[str, list[dict]] = collections.defaultdict(list)
    undated = 0
    for r in rows:
        key = (str(r["pwsid"]).upper(), str(r["enforcement_id"]))
        if key in seen:
            continue
        seen.add(key)
        d = _arc.mdy(r.get("enforcement_date"))
        if not d:
            undated += 1
            continue
        by_sys[key[0]].append({"date": d, "code": (r.get("enforcement_action_type_code") or "").strip(),
                               "originator": (r.get("originator_code") or "").strip()})

    def name(code: str) -> str:
        return types.get(code) or f"code {code}"

    def _kind(es, codes):
        xs = [e for e in es if e["code"] in codes]
        return {"count": len(xs), "last": xs[-1]["date"], "last_means": name(xs[-1]["code"])} if xs else None

    per: dict[str, dict] = {}
    for pwsid, es in by_sys.items():
        es.sort(key=lambda e: e["date"])
        formal = [e for e in es if e["code"].startswith(("SF", "EF"))]
        outcomes = [e for e in es if e["code"].startswith(("SO", "EO"))]
        rec: dict = {"active": (inventory.get(pwsid) or {}).get("activity") == "A",
                     "counties": counties.get(pwsid) or []}
        if formal:
            rec["formal"] = {
                "count": len(formal), "first": formal[0]["date"], "last": formal[-1]["date"],
                "since_recent": sum(1 for e in formal if e["date"][:4] >= str(SINCE_RECENT)),
                "federal": sum(1 for e in formal if e["code"].startswith("EF")),
                "by_type": {name(k): n for k, n in collections.Counter(e["code"] for e in formal).most_common()},
                "latest": {"date": formal[-1]["date"], "code": formal[-1]["code"], "means": name(formal[-1]["code"])},
                "notices_of_violation": _kind(formal, NOTICE),
                "orders_with_penalty": _kind(formal, ORDER_PENALTY),
                "orders_without_penalty": _kind(formal, ORDER_NO_PENALTY),
                "boil_water_orders": _kind(formal, BOIL),
                "hookup_or_extension_bans": _kind(formal, HOOKUP_BAN),
                "court_actions": _kind(formal, COURT),
            }
        if outcomes:
            rec["outcomes"] = {
                "compliance_achieved": _kind(outcomes, ACHIEVED),
                "variance_or_waiver": _kind(outcomes, VARIANCE),
                "unresolved": _kind(outcomes, UNRESOLVED),
                "by_type": {name(k): n for k, n in collections.Counter(e["code"] for e in outcomes).most_common()},
            }
        per[pwsid] = rec

    roll: dict[str, dict] = {}
    for pwsid, rec in per.items():
        if not rec["active"]:
            continue
        f = rec.get("formal") or {}
        for c in rec["counties"]:
            k = roll.setdefault(c, {"active_systems_with_a_formal_action": 0,
                                    "active_systems_with_a_formal_action_since_recent": 0,
                                    "active_systems_with_an_order_since_recent": 0,
                                    "active_systems_with_a_boil_water_order_since_recent": 0})
            if f:
                k["active_systems_with_a_formal_action"] += 1
                if f["since_recent"]:
                    k["active_systems_with_a_formal_action_since_recent"] += 1
                if any(e["date"][:4] >= str(SINCE_RECENT) and e["code"] in ORDER_PENALTY + ORDER_NO_PENALTY
                       for e in by_sys[pwsid]):
                    k["active_systems_with_an_order_since_recent"] += 1
                if any(e["date"][:4] >= str(SINCE_RECENT) and e["code"] in BOIL for e in by_sys[pwsid]):
                    k["active_systems_with_a_boil_water_order_since_recent"] += 1
    by_county = dict(sorted(roll.items()))
    act = [r for r in per.values() if r["active"]]
    code_counts = collections.Counter(e["code"] for es in by_sys.values() for e in es)
    out = {
        "meta": {
            "version": VERSION, "built": dt.date.today().isoformat(), "retrieved": acq["retrieved"],
            "source": "EPA Envirofacts SDWIS ENFORCEMENT_ACTION, Texas rows by pwsid prefix, formal actions and outcomes only; "
                      "action types named from SDWA_REF_CODE_VALUES.csv",
            "source_url": f"{_fac.EF}/ENFORCEMENT_ACTION/PWSID/BEGINNING/TX",
            "acquisition": acq,
            "since_recent": SINCE_RECENT,
            "action_types_seen": {k: {"n": n, "means": name(k)} for k, n in code_counts.most_common()},
            "counts": {
                "actions": sum(len(v) for v in by_sys.values()),
                "actions_undated_dropped": undated,
                "formal_actions": sum(1 for es in by_sys.values() for e in es if e["code"].startswith(("SF", "EF"))),
                "outcomes": sum(1 for es in by_sys.values() for e in es if e["code"].startswith(("SO", "EO"))),
                "systems_with_a_record": len(per),
                "active_systems_with_a_formal_action": sum(1 for r in act if r.get("formal")),
                "active_systems_with_a_formal_action_since_recent": sum(1 for r in act if (r.get("formal") or {}).get("since_recent")),
                "active_systems_with_a_boil_water_order_ever": sum(1 for r in act if (r.get("formal") or {}).get("boil_water_orders")),
                "active_systems_with_a_hookup_or_extension_ban_ever": sum(1 for r in act if (r.get("formal") or {}).get("hookup_or_extension_bans")),
                "active_systems_in_the_inventory": sum(1 for v in inventory.values() if v.get("activity") == "A"),
                "counties_with_an_active_system": len(by_county),
                "action_dates_from": min(e["date"] for es in by_sys.values() for e in es),
                "action_dates_to": max(e["date"] for es in by_sys.values() for e in es),
                "action_types_named": len(types),
            },
            "what_this_is_evidence_of": (
                "what the state or EPA recorded doing about a system's violations: formal notices, "
                "administrative orders with and without penalties, boil-water orders, hook-up or extension "
                "bans, court actions, and the outcomes recorded afterwards (compliance achieved, a variance "
                "or waiver, unresolved)"),
            "what_this_is_not": (
                "a measurement of the water and not a statement about supply. An order is dated; it says the "
                "state ordered something on that day. The informal notices and reminders (type codes SI*, EI*) "
                "are not pulled, so an absence here is an absence of FORMAL action, not of correspondence"),
            "filter_note": (
                "ENFORCEMENT_ACTION carries no primacy column; a primacy filter is silently ignored and the "
                "national table comes back. Rows are selected by pwsid prefix and each is checked on arrival"),
            "withheld": "enforcement_comment_text (free text: docket numbers, deadlines, occasionally names) is never requested",
            "county_note": "counties are SDWIS's own GEOGRAPHIC_AREA; the rollup counts active systems only",
        },
        "systems": dict(sorted(per.items())),
        "by_county": by_county,
    }
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, out_path)
    return out["meta"]


def main() -> None:
    ap = argparse.ArgumentParser(description="formal enforcement actions and outcomes per public water system")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--acquire-only", action="store_true")
    ap.add_argument("--out", default=OUT, help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.acquire_only:
        print(acquire(a.force))
        return
    c = build(a.force, a.out)["counts"]
    print(f"→ {a.out}: {c['formal_actions']:,} formal actions and {c['outcomes']:,} outcomes on {c['systems_with_a_record']:,} systems; "
          f"active with a formal action {c['active_systems_with_a_formal_action']:,} ({c['active_systems_with_a_formal_action_since_recent']:,} since "
          f"{SINCE_RECENT}); boil-water orders ever {c['active_systems_with_a_boil_water_order_ever']:,}; hook-up bans ever "
          f"{c['active_systems_with_a_hookup_or_extension_ban_ever']:,}; types named {c['action_types_named']}")


if __name__ == "__main__":
    main()
