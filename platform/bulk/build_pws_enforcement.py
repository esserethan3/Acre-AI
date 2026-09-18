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

WHAT EACH ACTION WAS FOR. SDWIS records which violations an action was taken
against. Envirofacts serves that as VIOLATION_ENF_ASSOC (993,124 Texas rows)
but answered its deep pages in minutes and then not at all on 2026-09-18, so
the association is read instead from ECHO's bulk archive member
SDWA_VIOLATIONS_ENFORCEMENT.csv -- one row per violation x action, with the
violation's own health-based flag and contaminant on the row -- streamed and
filtered to Texas by sdwa_archive. Every formal action here carries `over`:
how many violations it was recorded against, how many of them health-based,
and the named contaminants -- an administrative order over an arsenic MCL is a
different fact from one over a missed report, and the two were
indistinguishable before. The archive and Envirofacts are two extracts of the
same SDWIS/FED database; an action is joined by its enforcement id and, where
the two extracts spell the id differently, by the exact (pwsid, date, type)
composite ONLY when that composite is unique on both sides, and the join
method is recorded on every action. An action with no association row is
printed as UNLINKED, never as an action over nothing.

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
VERSION = "pws-enforcement-2"
COLS = ("pwsid", "enforcement_id", "originator_code", "enforcement_date", "enforcement_action_type_code")
DROPPED = ("enforcement_comment_text",)
ASSOC_MEMBER = "SDWA_VIOLATIONS_ENFORCEMENT.csv"
ASSOC_CACHE = os.path.join(_fac.RAW, "sdwa_violations_enforcement_tx.csv")
# Everything the member carries that the link does not need. None of it names
# a person; it is dropped for size (the national member inflates to 4.1 GB).
ASSOC_DROPPED = ("SUBMISSIONYEARQUARTER", "FACILITY_ID", "COMPL_PER_END_DATE", "NON_COMPL_PER_BEGIN_DATE",
                 "NON_COMPL_PER_END_DATE", "PWS_DEACTIVATION_DATE", "VIOLATION_CODE", "IS_MAJOR_VIOL_IND",
                 "SEVERITY_IND_CNT", "PUBLIC_NOTIFICATION_TIER", "CALCULATED_PUB_NOTIF_TIER", "VIOL_ORIGINATOR_CODE",
                 "SAMPLE_RESULT_ID", "CORRECTIVE_ACTION_ID", "RULE_CODE", "RULE_GROUP_CODE", "VIOL_FIRST_REPORTED_DATE",
                 "VIOL_LAST_REPORTED_DATE", "ENF_FIRST_REPORTED_DATE", "ENF_LAST_REPORTED_DATE")
# how many named contaminants an action's `over` summary carries
TOP_OVER = 3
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


def _pull_assoc(force: bool) -> dict:
    """The archive member's Texas rows -- violation x action -- to the cache; the acquisition record back."""
    return _arc.fetch_texas_rows(ASSOC_MEMBER, ASSOC_CACHE, dropped=ASSOC_DROPPED, force=force)


def _links() -> tuple[dict, dict, dict]:
    """Read the cached member once.

    by_id[(pwsid, enforcement_id)] -> the distinct violations that action was recorded
    against, as (violation_id, health_based, category, contaminant_code, period_begin);
    by_composite[(pwsid, action_date, type_code)] -> the archive's enforcement ids
    carrying that composite (so uniqueness can be tested before a fallback join);
    counts -> what the member held for Texas.
    """
    by_id: dict[tuple[str, str], dict[str, tuple]] = collections.defaultdict(dict)
    by_comp: dict[tuple[str, str, str], set] = collections.defaultdict(set)
    n_rows = n_no_action = 0
    violations: set = set()
    formal_ids: set = set()
    with open(ASSOC_CACHE, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            n_rows += 1
            pwsid, vid = r["PWSID"].strip().upper(), r["VIOLATION_ID"].strip()
            violations.add((pwsid, vid))
            eid = (r.get("ENFORCEMENT_ID") or "").strip()
            if not eid:
                n_no_action += 1
                continue
            by_id[(pwsid, eid)][vid] = (vid, r.get("IS_HEALTH_BASED_IND", "").strip() == "Y",
                                        (r.get("VIOLATION_CATEGORY_CODE") or "Other").strip(),
                                        (r.get("CONTAMINANT_CODE") or "").strip(),
                                        _arc.mdy(r.get("COMPL_PER_BEGIN_DATE")))
            d = _arc.mdy(r.get("ENFORCEMENT_DATE"))
            if d:
                by_comp[(pwsid, d, (r.get("ENFORCEMENT_ACTION_TYPE_CODE") or "").strip())].add(eid)
            if (r.get("ENF_ACTION_CATEGORY") or "").strip().lower() == "formal":
                formal_ids.add((pwsid, eid))
    counts = {"rows": n_rows, "rows_with_no_action": n_no_action, "violations": len(violations),
              "actions": len(by_id), "formal_actions": len(formal_ids)}
    return by_id, by_comp, counts


def acquire(force: bool = False) -> dict:
    counts = {}
    for p in PREFIXES:
        counts[p] = len(_pull_prefix(p, force))
    assoc = _pull_assoc(force)
    return {"retrieved": dt.date.today().isoformat(), "rows_by_prefix": counts, "columns": list(COLS),
            "columns_never_requested": list(DROPPED),
            "filter": "PWSID/BEGINNING/TX — the table carries no primacy column and ignores a primacy filter",
            "associations": {"member": assoc["member"], "archive": assoc["archive"], "retrieved": assoc["retrieved"],
                             "rows_national": assoc["rows_national"], "rows_texas": assoc["rows_texas"],
                             "columns_kept": assoc["columns_kept"], "columns_dropped_unread": assoc["columns_dropped_unread"],
                             "filter": "PWSID prefix TX at the row, streamed out of the archive member"}}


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
    # WHAT EACH ACTION WAS FOR: the archive's violation x action rows, joined by
    # enforcement id first and by the exact (pwsid, date, type) composite only
    # where that composite is unique in BOTH extracts. The Envirofacts VIOLATION
    # cache is read as a cross-check on identity, never as the source of the link.
    by_id, by_comp, assoc_counts = _links()
    ef_comp: collections.Counter = collections.Counter(
        (str(r["pwsid"]).upper(), _arc.mdy(r.get("enforcement_date")) or "", (r.get("enforcement_action_type_code") or "").strip())
        for r in rows)
    ef_vio: set = set()
    for r in _cmp.pull_violations(False):
        ef_vio.add((str(r["pwsid"]).upper(), str(r["violation_id"]).strip()))
    join = collections.Counter()

    def _cname(code: str) -> str:
        return ref["CONTAMINANT_CODE"].get(code) or (f"code {code}" if code else "unspecified")

    def over(pwsid: str, enforcement_id: str, date: str, code: str) -> dict:
        """The violations SDWIS records this action as taken against, summarised, with how they were joined."""
        vs, how = by_id.get((pwsid, enforcement_id)), "id"
        if vs is None:
            cands = by_comp.get((pwsid, date, code)) or set()
            if len(cands) == 1 and ef_comp[(pwsid, date, code)] == 1:
                vs, how = by_id.get((pwsid, next(iter(cands)))), "date_and_type"
        if not vs:
            join["unlinked"] += 1
            return {"violations": 0, "health_based": 0, "contaminants": [], "categories": {}, "linked_by": None}
        join[how] += 1
        found = list(vs.values())
        hb = [v for v in found if v[1]]
        join["violations_linked"] += len(found)
        join["violations_also_in_envirofacts_record"] += sum(1 for v in found if (pwsid, v[0]) in ef_vio)
        cont = collections.Counter(_cname(v[3]) for v in hb)
        return {"violations": len(found), "health_based": len(hb),
                "categories": dict(collections.Counter(v[2] for v in found).most_common()),
                "contaminants": [c for c, _ in cont.most_common(TOP_OVER)],
                "linked_by": how}

    seen = set()
    by_sys: dict[str, list[dict]] = collections.defaultdict(list)
    undated = 0
    for r in rows:
        key = (str(r["pwsid"]).upper(), str(r["enforcement_id"]).strip())
        if key in seen:
            continue
        seen.add(key)
        d = _arc.mdy(r.get("enforcement_date"))
        if not d:
            undated += 1
            continue
        code = (r.get("enforcement_action_type_code") or "").strip()
        e = {"date": d, "code": code, "originator": (r.get("originator_code") or "").strip()}
        if code.startswith(("SF", "EF")):
            e["over"] = over(key[0], key[1], d, code)
        by_sys[key[0]].append(e)

    def name(code: str) -> str:
        return types.get(code) or f"code {code}"

    def _kind(es, codes):
        xs = [e for e in es if e["code"] in codes]
        if not xs:
            return None
        k = {"count": len(xs), "last": xs[-1]["date"], "last_means": name(xs[-1]["code"])}
        if "over" in xs[-1]:
            k["last_over"] = xs[-1]["over"]
        return k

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
                "latest": {"date": formal[-1]["date"], "code": formal[-1]["code"], "means": name(formal[-1]["code"]),
                           "over": formal[-1]["over"]},
                # what the actions were recorded against, from SDWIS's own association table
                "over_health_based": sum(1 for e in formal if e["over"]["health_based"]),
                "over_health_based_since_recent": sum(1 for e in formal if e["over"]["health_based"]
                                                      and e["date"][:4] >= str(SINCE_RECENT)),
                "over_other_violations_only": sum(1 for e in formal if e["over"]["violations"] and not e["over"]["health_based"]),
                "unlinked": sum(1 for e in formal if not e["over"]["violations"]),
                "health_based_contaminants": [c for c, _ in collections.Counter(
                    c for e in formal for c in e["over"]["contaminants"]).most_common(TOP_OVER)],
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
                                    "active_systems_with_a_formal_action_over_health_based_since_recent": 0,
                                    "active_systems_with_an_order_since_recent": 0,
                                    "active_systems_with_a_boil_water_order_since_recent": 0})
            if f:
                k["active_systems_with_a_formal_action"] += 1
                if f["since_recent"]:
                    k["active_systems_with_a_formal_action_since_recent"] += 1
                if f["over_health_based_since_recent"]:
                    k["active_systems_with_a_formal_action_over_health_based_since_recent"] += 1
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
                      "VIOLATION_ENF_ASSOC for which violations each action was recorded against; "
                      "action types and contaminants named from SDWA_REF_CODE_VALUES.csv",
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
                "active_systems_with_a_formal_action_over_health_based_since_recent": sum(
                    1 for r in act if (r.get("formal") or {}).get("over_health_based_since_recent")),
                "formal_actions_over_a_health_based_violation": sum(
                    1 for es in by_sys.values() for e in es if "over" in e and e["over"]["health_based"]),
                "formal_actions_over_other_violations_only": sum(
                    1 for es in by_sys.values() for e in es if "over" in e and e["over"]["violations"] and not e["over"]["health_based"]),
                "formal_actions_unlinked": sum(1 for es in by_sys.values() for e in es if "over" in e and not e["over"]["violations"]),
                "association_rows_texas": assoc_counts["rows"],
                "association_actions_texas": assoc_counts["actions"],
                "association_formal_actions_texas": assoc_counts["formal_actions"],
                "association_violations_texas": assoc_counts["violations"],
                "formal_actions_joined_by_id": join["id"],
                "formal_actions_joined_by_date_and_type": join["date_and_type"],
                "linked_violations": join["violations_linked"],
                "linked_violations_also_in_the_envirofacts_violation_record": join["violations_also_in_envirofacts_record"],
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
            "linkage_note": (
                "`over` on each formal action is SDWIS's own association of action to violation, read from ECHO's "
                "archive member SDWA_VIOLATIONS_ENFORCEMENT (Envirofacts' VIOLATION_ENF_ASSOC serves the same rows but "
                "timed out on its deep pages): the violations the action was recorded against, counted, with the "
                "health-based ones named by contaminant from the row's own flag and code. Joined by enforcement id, or "
                "by the exact (pwsid, date, type) composite only where unique in both extracts, and `linked_by` says "
                "which. An action with no association row is UNLINKED — the record does not say what it was for — "
                "never an action over nothing"),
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
          f"{c['active_systems_with_a_hookup_or_extension_ban_ever']:,}; types named {c['action_types_named']}; "
          f"formal actions over a health-based violation {c['formal_actions_over_a_health_based_violation']:,}, "
          f"over other violations only {c['formal_actions_over_other_violations_only']:,}, unlinked {c['formal_actions_unlinked']:,} "
          f"(joined by id {c['formal_actions_joined_by_id']:,}, by date and type {c['formal_actions_joined_by_date_and_type']:,}; "
          f"{c['association_rows_texas']:,} Texas violation×action rows)")


if __name__ == "__main__":
    main()
