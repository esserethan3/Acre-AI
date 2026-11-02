"""What each public water system was CITED for, and what it was told to fix
→ data/water/pws_compliance.json.

TWO SDWIS RECORDS ON ONE SYSTEM. The VIOLATION table (Envirofacts, primacy TX)
is every violation the state recorded against each system, with its category
(MCL, treatment technique, monitoring, reporting), whether EPA classes it as
health-based, the contaminant or rule it was under, the period it began in and
the date it was returned to compliance -- or no such date, which is an open
violation. The county store (build_pws.py) rolls these up per county since
2020; this file keeps them PER SYSTEM, back as far as SDWIS holds them, so the
water-system line can say what THIS utility was cited for and whether it has
been closed.

The EVENTS_MILESTONES table is not served by Envirofacts but is in EPA's ECHO
bulk archive (SDWA_EVENTS_MILESTONES.csv); it is the schedule of things a
system was told to do and whether it did them: the CORRECTIVE ACTION for a
significant deficiency or sanitary defect (SDFF -- the follow-through on the
S grade a sanitary survey gave), the fecal-indicator corrective action (FICF),
the Revised Total Coliform Rule assessment triggers (RTL1, RTL2), corrosion
control (DONE, DEEM), the lead service line replacement requirement (LSLR).
Codes EPA's data dictionary defines are named; the rest -- PFAS initial
monitoring, lead service line inventory and others the dictionary has not
caught up with -- are published as codes with their counts and named nowhere.
EVENT_COMMENTS_TEXT is free text and is dropped at the row, unread.

WHAT A VIOLATION IS AND IS NOT. It is a record that a system failed to do
something or exceeded something in a period, not a measurement of today's
water. Monitoring and reporting violations outnumber health-based ones and mean
a sample or a report was missed; they are never summed with an MCL exceedance
here. A violation without a return-to-compliance date is open in the record;
that is a statement about the record, and the clause says so.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pws as _bp                                              # noqa: E402
import build_pws_facilities as _fac                                  # noqa: E402
import sdwa_archive as _arc                                          # noqa: E402

OUT = os.path.join(ROOT, "data", "water", "pws_compliance.json")
VIO_CACHE = os.path.join(_fac.RAW, "violation_tx_projected.jsonl")
EVENTS_MEMBER = "SDWA_EVENTS_MILESTONES.csv"
EVENTS_CACHE = os.path.join(_fac.RAW, "sdwa_events_milestones_tx.csv")
EVENTS_DROPPED = ("EVENT_COMMENTS_TEXT",)
GEO = os.path.join(_fac.RAW, "geographic_area_tx.jsonl")
# The archive's violation x enforcement member: one row per violation per action,
# with the violation's measured value, unit and the level it was measured against
# on the row. Read once here for the measures and the older history, and by
# build_pws_enforcement for what each action was recorded against.
VE_MEMBER = "SDWA_VIOLATIONS_ENFORCEMENT.csv"
VE_CACHE = os.path.join(_fac.RAW, "sdwa_violations_enforcement_tx.csv")
VE_DROPPED = ("SUBMISSIONYEARQUARTER", "FACILITY_ID", "COMPL_PER_END_DATE", "NON_COMPL_PER_BEGIN_DATE",
              "NON_COMPL_PER_END_DATE", "PWS_DEACTIVATION_DATE", "VIOLATION_CODE", "IS_MAJOR_VIOL_IND",
              "SEVERITY_IND_CNT", "PUBLIC_NOTIFICATION_TIER", "CALCULATED_PUB_NOTIF_TIER", "VIOL_ORIGINATOR_CODE",
              "SAMPLE_RESULT_ID", "CORRECTIVE_ACTION_ID", "RULE_CODE", "RULE_GROUP_CODE", "VIOL_FIRST_REPORTED_DATE",
              "VIOL_LAST_REPORTED_DATE", "ENF_FIRST_REPORTED_DATE", "ENF_LAST_REPORTED_DATE")
# the categories whose violation IS an exceedance of a level, so a measure means something
OVER_LEVEL = ("MCL", "MRDL")
# a ratio this large is more likely a unit slip in the source than a measurement
IMPLAUSIBLE_TIMES = 50.0
VERSION = "pws-compliance-2"

# The projection build_pws.py uses: the violation and nothing about the person
# who administers the system. Cached HERE only after projection, so the
# withheld columns are never on disk.
VIOLATION_COLS = _bp.VIOLATION_COLS
# Milestone codes EPA's SDWA download data dictionary defines (read
# 2026-09-18); anything else is a code.
MILESTONES = {
    "SDFF": "significant deficiency or sanitary defect corrective action",
    "SDFI": "significant deficiency or sanitary defect interim step",
    "FICF": "fecal indicator contamination corrective action",
    "FICI": "fecal indicator interim step",
    "RTL1": "Revised Total Coliform Rule Level 1 assessment trigger",
    "RTL2": "Revised Total Coliform Rule Level 2 assessment trigger",
    "DONE": "optimal corrosion control treatment installed",
    "DEEM": "deemed optimised without corrosion control treatment",
    "LSLR": "lead service line replacement required",
}


class SourceNotAsDeclared(_fac.SourceNotAsDeclared):
    pass


def pull_violations(force: bool = False) -> list[dict]:
    """Every Texas VIOLATION row, projected to VIOLATION_COLS as it arrives, cached as JSON lines."""
    if os.path.exists(VIO_CACHE) and not force:
        with open(VIO_CACHE, encoding="utf-8") as fh:
            return [json.loads(l) for l in fh if l.strip()]
    rows = _bp._pull("VIOLATION", VIOLATION_COLS)
    if not rows:
        raise SourceNotAsDeclared("VIOLATION returned nothing")
    off = [r for r in rows if not str(r.get("pwsid") or "").upper().startswith("TX")]
    if off:
        raise SourceNotAsDeclared(f"VIOLATION: {len(off)} rows are not Texas rows")
    os.makedirs(_fac.RAW, exist_ok=True)
    tmp = VIO_CACHE + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    os.replace(tmp, VIO_CACHE)
    return rows


def pull_archive_violations(force: bool = False) -> dict:
    """The archive member's Texas rows to the cache; the acquisition record back."""
    return _arc.fetch_texas_rows(VE_MEMBER, VE_CACHE, dropped=VE_DROPPED, force=force)


def archive_violations() -> dict[tuple[str, str], dict]:
    """Every distinct Texas violation in the archive member, keyed (pwsid, violation_id).

    The member repeats a violation once per enforcement action; the first row is
    kept and every repeat is checked against it, because a measure that differed
    between rows would be a defect worth stopping on.
    """
    out: dict[tuple[str, str], dict] = {}
    disagree = 0
    with open(VE_CACHE, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            k = (r["PWSID"].strip().upper(), r["VIOLATION_ID"].strip())
            rec = {"begin": _arc.mdy(r.get("COMPL_PER_BEGIN_DATE")), "cat": (r.get("VIOLATION_CATEGORY_CODE") or "Other").strip(),
                   "hb": (r.get("IS_HEALTH_BASED_IND") or "").strip() == "Y", "contaminant": (r.get("CONTAMINANT_CODE") or "").strip(),
                   "family": (r.get("RULE_FAMILY_CODE") or "").strip(), "status_word": (r.get("VIOLATION_STATUS") or "").strip(),
                   "calculated_rtc": _arc.mdy(r.get("CALCULATED_RTC_DATE")),
                   "measure": (r.get("VIOL_MEASURE") or "").strip(), "unit": (r.get("UNIT_OF_MEASURE") or "").strip(),
                   "federal_mcl": (r.get("FEDERAL_MCL") or "").strip(), "state_mcl": (r.get("STATE_MCL") or "").strip()}
            if k in out:
                if out[k] != rec:
                    disagree += 1
            else:
                out[k] = rec
    if disagree:
        raise SourceNotAsDeclared(f"{VE_MEMBER}: {disagree} violations carry different values on different rows")
    return out


_LEVEL = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*(.+?)\s*$")


def over_level(v: dict) -> dict | None:
    """The measured value behind an MCL/MRDL violation, verbatim, and its ratio to
    the federal level ONLY when the level parses as a number with a unit that
    matches the measure's unit exactly. Nothing is converted; a blank unit, a
    "% of samples" level or a unit that differs from the level's is published as
    recorded with the reason no ratio is given."""
    if v["cat"] not in OVER_LEVEL or not v["measure"]:
        return None
    out = {"measure": v["measure"], "unit": v["unit"] or None, "federal_mcl": v["federal_mcl"] or None,
           "state_mcl": v["state_mcl"] or None, "times_the_level": None, "why_no_ratio": None}
    try:
        x = float(v["measure"])
    except ValueError:
        out["why_no_ratio"] = "measure is not a plain number"; return out
    m = _LEVEL.match(v["federal_mcl"] or "")
    if not m:
        out["why_no_ratio"] = "no federal level stated" if not v["federal_mcl"] else "federal level is not a number with a unit"; return out
    lvl, lunit = float(m.group(1)), m.group(2)
    if "% of samples" in lunit:
        out["why_no_ratio"] = "a count-based level (% of samples), not a concentration"; return out
    if not v["unit"]:
        out["why_no_ratio"] = "no unit on the measure"; return out
    if lunit.lower() != v["unit"].lower():
        out["why_no_ratio"] = f"units differ ({v['unit']} against {lunit}), not converted here"; return out
    if lvl <= 0:
        out["why_no_ratio"] = "federal level is zero"; return out
    out["times_the_level"] = round(x / lvl, 3)
    return out


def acquire(force: bool = False) -> dict:
    vio = pull_violations(force)
    ev = _arc.fetch_texas_rows(EVENTS_MEMBER, EVENTS_CACHE, dropped=EVENTS_DROPPED, force=force)
    ve = pull_archive_violations(force)
    return {"violations": {"rows": len(vio), "columns": list(VIOLATION_COLS),
                           "retrieved": dt.date.fromtimestamp(os.path.getmtime(VIO_CACHE)).isoformat()},
            "milestones": ev,
            "archive_violations": {"member": ve["member"], "archive": ve["archive"], "retrieved": ve["retrieved"],
                                   "rows_national": ve["rows_national"], "rows_texas": ve["rows_texas"],
                                   "columns_kept": ve["columns_kept"], "columns_dropped_unread": ve["columns_dropped_unread"]}}


REF = os.path.join(_fac.RAW, _fac.REF_MEMBER)
REF_TYPES = ("CONTAMINANT_CODE", "RULE_FAMILY_CODE", "VIOLATION_CATEGORY_CODE", "COMPLIANCE_STATUS_CODE",
             "EVENT_MILESTONE_CODE", "EVENT_REASON_CODE")
SINCE_RECENT = 2020
TOP = 6


def ref_codes() -> dict[str, dict[str, str]]:
    """EPA's own decodes for the vocabularies this file prints, from the reference
    member build_pws_facilities already reads out of the archive. build_pws.py
    named four rule families and fourteen contaminants from evidence because
    Envirofacts does not serve this table; the archive does, so every code here
    is named by EPA or printed as its code."""
    _fac.ref_codes(REF)
    out: dict[str, dict[str, str]] = {t: {} for t in REF_TYPES}
    with open(REF, newline="", encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            t = (r.get("VALUE_TYPE") or "").strip()
            if t in out:
                out[t][(r.get("VALUE_CODE") or "").strip()] = (r.get("VALUE_DESCRIPTION") or "").strip()
    if len(out["CONTAMINANT_CODE"]) < 500 or not out["COMPLIANCE_STATUS_CODE"]:
        raise SourceNotAsDeclared("the reference member no longer carries the contaminant and status vocabularies")
    return out


def _counties() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    if not os.path.exists(GEO):
        return out
    with open(GEO, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                if r.get("area_type_code") == "CN":
                    names = sorted({c.strip() for c in str(r.get("county_served") or "").split(",") if c.strip()})
                    if names:
                        out[str(r["pwsid"]).upper()] = names
    return out


def build(force: bool = False, out_path: str = OUT) -> dict:
    acq = acquire(force)
    vio = pull_violations(False)
    ref = ref_codes()
    inventory = _fac._systems()
    counties = _counties()
    with open(EVENTS_CACHE, newline="", encoding="utf-8") as fh:
        events = list(csv.DictReader(fh))
    if events and any(c in events[0] for c in EVENTS_DROPPED):
        raise SourceNotAsDeclared("the milestones cache carries a column that was to be dropped")
    retrieved = acq["milestones"]["retrieved"]

    # TWO EXTRACTS OF ONE DATABASE. Envirofacts serves the current VIOLATION table
    # with the recorded return-to-compliance date and the four status codes; the
    # archive member carries the measured value behind every MCL/MRDL violation,
    # EPA's calculated return-to-compliance date, and about a hundred thousand
    # older Texas violations the current table no longer serves. They agree
    # exactly on category, health-based flag, contaminant and period wherever
    # both hold a violation (measured on every build), so the union is one
    # record per (pwsid, violation_id) with its source named. "Open in the
    # record" keeps its meaning — no RECORDED return-to-compliance date in
    # Envirofacts — and an archive-only row, which the archive words Resolved or
    # Archived, is never counted open.
    arch = archive_violations()
    seen = set()
    by_sys: dict[str, list[dict]] = collections.defaultdict(list)
    undated = 0
    src = collections.Counter(); disagree = collections.Counter()
    for r in vio:
        key = (str(r["pwsid"]).upper(), str(r["violation_id"]).strip())
        if key in seen:
            continue
        seen.add(key)
        begin = _arc.mdy(r.get("compl_per_begin_date"))
        if not begin:
            undated += 1
            continue
        v = {
            "begin": begin, "rtc": _arc.mdy(r.get("rtc_date")),
            "cat": (r.get("violation_category_code") or "Other").strip(),
            "hb": r.get("is_health_based_ind") == "Y",
            "contaminant": (r.get("contaminant_code") or "").strip(),
            "family": (r.get("rule_family_code") or "").strip(),
            "status": (r.get("compliance_status_code") or "").strip(),
            "source": "envirofacts", "calculated_rtc": None, "over_level": None,
        }
        a = arch.get(key)
        if a:
            v["source"] = "both"
            for f_, g_ in (("cat", "cat"), ("hb", "hb"), ("contaminant", "contaminant"), ("begin", "begin")):
                if a[g_] != v[f_]:
                    disagree[f_] += 1
            v["calculated_rtc"] = a["calculated_rtc"]
            v["over_level"] = over_level(a)
        src[v["source"]] += 1
        by_sys[key[0]].append(v)
    for key, a in arch.items():
        if key in seen:
            continue
        seen.add(key)
        if not a["begin"]:
            undated += 1
            continue
        by_sys[key[0]].append({
            "begin": a["begin"], "rtc": None, "cat": a["cat"], "hb": a["hb"], "contaminant": a["contaminant"],
            "family": a["family"], "status": "", "status_word": a["status_word"] or None,
            "source": "archive", "calculated_rtc": a["calculated_rtc"], "over_level": over_level(a),
        })
        src["archive"] += 1
    if any(disagree.values()):
        raise SourceNotAsDeclared(f"the two extracts disagree on a violation they both hold: {dict(disagree)}")
    ev_by: dict[str, list[dict]] = collections.defaultdict(list)
    for r in events:
        ev_by[r["PWSID"].strip().upper()].append({
            "code": r["EVENT_MILESTONE_CODE"].strip(), "reason": r["EVENT_REASON_CODE"].strip(),
            "due": _arc.mdy(r["EVENT_END_DATE"]), "recorded": _arc.mdy(r["EVENT_ACTUAL_DATE"])})

    def name(t: str, code: str) -> str:
        return ref[t].get(code) or (f"code {code}" if code else "unspecified")

    per: dict[str, dict] = {}
    for pwsid in sorted(set(by_sys) | set(ev_by)):
        rec: dict = {"active": (inventory.get(pwsid) or {}).get("activity") == "A",
                     "counties": counties.get(pwsid) or []}
        vs = sorted(by_sys.get(pwsid, []), key=lambda v: v["begin"])
        if vs:
            hb = [v for v in vs if v["hb"]]
            nhb = [v for v in vs if not v["hb"]]
            mcl = collections.Counter(name("CONTAMINANT_CODE", v["contaminant"]) for v in vs if v["cat"] == "MCL")
            last = hb[-1] if hb else None
            # an archive-only row is closed in the archive's own words; "open in
            # the record" is Envirofacts' recorded date, unchanged
            open_hb = [v for v in hb if not v["rtc"] and v["source"] != "archive"]
            ol = [v for v in vs if v["cat"] in OVER_LEVEL]
            olm = [v for v in ol if v["over_level"]]
            rated = [v for v in olm if v["over_level"]["times_the_level"] is not None]
            hi = max(rated, key=lambda v: v["over_level"]["times_the_level"]) if rated else None
            rec["violations"] = {
                "total": len(vs), "first_year": vs[0]["begin"][:4], "last_year": vs[-1]["begin"][:4],
                "health_based": len(hb), "health_based_since_recent": sum(1 for v in hb if v["begin"][:4] >= str(SINCE_RECENT)),
                "health_based_open_in_record": len(open_hb),
                "non_health_based": len(nhb), "non_health_based_open_in_record": sum(1 for v in nhb if not v["rtc"] and v["source"] != "archive"),
                "sources": dict(collections.Counter(v["source"] for v in vs)),
                "archive_only": ({"count": sum(1 for v in vs if v["source"] == "archive"),
                                  "first_year": min(v["begin"] for v in vs if v["source"] == "archive")[:4],
                                  "last_year": max(v["begin"] for v in vs if v["source"] == "archive")[:4],
                                  "health_based": sum(1 for v in vs if v["source"] == "archive" and v["hb"]),
                                  "status_words": dict(collections.Counter(v.get("status_word") or "unstated" for v in vs if v["source"] == "archive").most_common())}
                                 if any(v["source"] == "archive" for v in vs) else None),
                "over_level": ({
                    "violations": len(ol), "measured": len(olm), "unmeasured": len(ol) - len(olm),
                    "measured_since_recent": sum(1 for v in olm if v["begin"][:4] >= str(SINCE_RECENT)),
                    "latest": ({"period_begin": olm[-1]["begin"], "category": olm[-1]["cat"],
                                "contaminant": name("CONTAMINANT_CODE", olm[-1]["contaminant"]), **olm[-1]["over_level"],
                                "source": olm[-1]["source"]} if olm else None),
                    "highest_times_the_level": ({"times_the_level": hi["over_level"]["times_the_level"],
                                                 "contaminant": name("CONTAMINANT_CODE", hi["contaminant"]),
                                                 "period_begin": hi["begin"], "measure": hi["over_level"]["measure"],
                                                 "unit": hi["over_level"]["unit"], "federal_mcl": hi["over_level"]["federal_mcl"]} if hi else None),
                } if ol else None),
                "by_category": dict(collections.Counter(v["cat"] for v in vs).most_common()),
                "by_status": dict(collections.Counter(v["status"] for v in vs).most_common()),
                "latest_health_based": ({
                    "period_begin": last["begin"], "category": last["cat"],
                    "category_means": name("VIOLATION_CATEGORY_CODE", last["cat"]),
                    "contaminant": name("CONTAMINANT_CODE", last["contaminant"]),
                    "rule_family": name("RULE_FAMILY_CODE", last["family"]),
                    "status": last["status"] or None,
                    "status_means": (name("COMPLIANCE_STATUS_CODE", last["status"]) if last["status"] else (last.get("status_word") or "unstated") + " (archive)"),
                    "returned_to_compliance": last["rtc"], "calculated_rtc": last["calculated_rtc"], "source": last["source"],
                    "over_level": last["over_level"]} if last else None),
                "open_health_based": [{"period_begin": v["begin"], "category": v["cat"],
                                       "contaminant": name("CONTAMINANT_CODE", v["contaminant"]),
                                       "status": v["status"], "status_means": name("COMPLIANCE_STATUS_CODE", v["status"]),
                                       "calculated_rtc": v["calculated_rtc"], "over_level": v["over_level"]}
                                      for v in sorted(open_hb, key=lambda v: v["begin"], reverse=True)[:8]],
                "mcl_contaminants_all_years": dict(mcl.most_common(TOP)),
            }
        es = sorted(ev_by.get(pwsid, []), key=lambda e: e["recorded"] or "")
        if es:
            def _last(code):
                xs = [e for e in es if e["code"] == code]
                return ({"count": len(xs), "last_recorded": xs[-1]["recorded"], "last_due": xs[-1]["due"],
                         "last_reason": name("EVENT_REASON_CODE", xs[-1]["reason"]) if xs[-1]["reason"] else None}
                        if xs else None)
            l1 = [e for e in es if e["code"] == "RTL1"]
            l2 = [e for e in es if e["code"] == "RTL2"]
            cc = [e for e in es if e["code"] in ("DONE", "DEEM")]
            lslr = [e for e in es if e["code"] == "LSLR"]
            rec["milestones"] = {
                "deficiency_corrective_actions": _last("SDFF"),
                "deficiency_interim_steps": _last("SDFI"),
                "fecal_corrective_actions": _last("FICF"),
                "coliform_assessment_triggers": ({"level1": len(l1), "level2": len(l2),
                                                  "last": max(e["recorded"] or "" for e in l1 + l2) or None}
                                                 if l1 or l2 else None),
                "corrosion_control": ({"code": cc[-1]["code"], "means": MILESTONES[cc[-1]["code"]],
                                       "recorded": cc[-1]["recorded"]} if cc else None),
                "lead_service_line_replacement_required": lslr[-1]["recorded"] if lslr else None,
                "other_codes": dict(collections.Counter(e["code"] for e in es if e["code"] not in MILESTONES).most_common()),
            }
        per[pwsid] = rec

    roll: dict[str, dict] = {}
    for pwsid, rec in per.items():
        if not rec["active"]:
            continue
        v = rec.get("violations") or {}
        m = rec.get("milestones") or {}
        for c in rec["counties"]:
            k = roll.setdefault(c, {"active_systems_with_a_violation_record": 0,
                                    "active_systems_with_a_health_based_violation_since_recent": 0,
                                    "active_systems_with_a_health_based_violation_open_in_record": 0,
                                    "active_systems_with_a_measured_exceedance_since_recent": 0,
                                    "active_systems_with_a_deficiency_corrective_action": 0})
            if v:
                k["active_systems_with_a_violation_record"] += 1
                if v["health_based_since_recent"]:
                    k["active_systems_with_a_health_based_violation_since_recent"] += 1
                if v["health_based_open_in_record"]:
                    k["active_systems_with_a_health_based_violation_open_in_record"] += 1
                if (v.get("over_level") or {}).get("measured_since_recent"):
                    k["active_systems_with_a_measured_exceedance_since_recent"] += 1
            if m.get("deficiency_corrective_actions"):
                k["active_systems_with_a_deficiency_corrective_action"] += 1
    by_county = dict(sorted(roll.items()))

    act = [r for r in per.values() if r["active"]]
    out = {
        "meta": {
            "version": VERSION, "built": dt.date.today().isoformat(), "retrieved": retrieved,
            "source": ("EPA Envirofacts SDWIS VIOLATION (primacy TX), projected to the violation columns, united with EPA ECHO's "
                       "SDWA bulk archive member SDWA_VIOLATIONS_ENFORCEMENT.csv (Texas rows: the measured value behind each "
                       "MCL/MRDL violation, EPA's calculated return to compliance, and the older violations the current table "
                       "no longer serves); SDWA_EVENTS_MILESTONES.csv, Texas rows; vocabularies from SDWA_REF_CODE_VALUES.csv"),
            "source_urls": {"violations": f"{_fac.EF}/VIOLATION/PRIMACY_AGENCY_CODE/TX", "archive": _arc.ARCHIVE,
                            "data_dictionary": "https://echo.epa.gov/tools/data-downloads/sdwa-download-summary"},
            "acquisition": acq,
            "since_recent": SINCE_RECENT,
            "milestone_codes_named": MILESTONES,
            "status_codes": ref["COMPLIANCE_STATUS_CODE"],
            "category_codes": ref["VIOLATION_CATEGORY_CODE"],
            "counts": {
                "violations": sum(len(v) for v in by_sys.values()),
                "violations_undated_dropped": undated,
                "milestones": len(events),
                "milestone_codes_seen": dict(collections.Counter(e["code"] for es in ev_by.values() for e in es).most_common()),
                "systems_with_a_record": len(per),
                "active_systems_with_a_violation_record": sum(1 for r in act if r.get("violations")),
                "active_systems_with_a_health_based_violation_since_recent":
                    sum(1 for r in act if (r.get("violations") or {}).get("health_based_since_recent")),
                "active_systems_with_a_health_based_violation_open_in_record":
                    sum(1 for r in act if (r.get("violations") or {}).get("health_based_open_in_record")),
                "active_systems_with_a_deficiency_corrective_action":
                    sum(1 for r in act if (r.get("milestones") or {}).get("deficiency_corrective_actions")),
                "active_systems_in_the_inventory": sum(1 for v in inventory.values() if v.get("activity") == "A"),
                "counties_with_an_active_system": len(by_county),
                "violation_periods_from": min(v["begin"] for vs in by_sys.values() for v in vs),
                "violation_periods_to": max(v["begin"] for vs in by_sys.values() for v in vs),
                "contaminant_codes_named": len(ref["CONTAMINANT_CODE"]),
                "violations_by_source": dict(src),
                "over_level_violations": sum(1 for vs in by_sys.values() for v in vs if v["cat"] in OVER_LEVEL),
                "over_level_measured": sum(1 for vs in by_sys.values() for v in vs if v["over_level"]),
                "over_level_ratio_computable": sum(1 for vs in by_sys.values() for v in vs if v["over_level"] and v["over_level"]["times_the_level"] is not None),
                "over_level_measured_below_the_federal_level": sum(
                    1 for vs in by_sys.values() for v in vs if v["over_level"] and v["over_level"]["times_the_level"] is not None and v["over_level"]["times_the_level"] < 1),
                "over_level_implausible_ratio": sum(
                    1 for vs in by_sys.values() for v in vs if v["over_level"] and (v["over_level"]["times_the_level"] or 0) >= IMPLAUSIBLE_TIMES),
                "over_level_no_ratio_because": dict(collections.Counter(
                    v["over_level"]["why_no_ratio"] for vs in by_sys.values() for v in vs if v["over_level"] and v["over_level"]["why_no_ratio"]).most_common()),
                "measure_units_seen": dict(collections.Counter(
                    v["over_level"]["unit"] or "(none)" for vs in by_sys.values() for v in vs if v["over_level"]).most_common()),
                "active_systems_with_a_measured_exceedance_since_recent":
                    sum(1 for r in act if ((r.get("violations") or {}).get("over_level") or {}).get("measured_since_recent")),
                "active_systems_with_a_measured_exceedance_ever":
                    sum(1 for r in act if ((r.get("violations") or {}).get("over_level") or {}).get("measured")),
                "active_systems_with_archive_only_history": sum(1 for r in act if (r.get("violations") or {}).get("archive_only")),
            },
            "what_this_is_evidence_of": (
                "what the state recorded against each system — every violation with its category, whether EPA "
                "classes it as health-based, the contaminant or rule, the period and whether it was returned to "
                "compliance — and the milestones the system was told to reach: the corrective action after a "
                "sanitary survey's significant deficiency, fecal-indicator actions, coliform assessment triggers, "
                "corrosion control and lead service line replacement"),
            "what_this_is_not": (
                "a measurement of today's water. A violation is a record that a system failed to do or exceeded "
                "something in a period; a monitoring or reporting violation means a sample or a report was "
                "missed, not that the water was unsafe, and it is never summed with an MCL exceedance here. "
                "'Open in the record' means no return-to-compliance date is recorded — a statement about the "
                "record, not about the tap"),
            "open_note": ("a violation with no RECORDED return-to-compliance date in Envirofacts is counted open in the "
                          "record whatever its status code says; the code (Open, Known, Returned to Compliance, System "
                          "Inactive) is published beside it in EPA's words, and EPA's CALCULATED return-to-compliance "
                          "date from the archive is published beside that when it exists. A violation only the archive "
                          "holds, which it words Resolved or Archived, is never counted open"),
            "measure_note": ("`over_level` on an MCL or MRDL violation is the compliance value SDWIS recorded for that "
                             "period — a running annual average for disinfection by-products, a sample result for most "
                             "others — at the system's own sampling points, never at a parcel. The measure, its unit and "
                             "the federal and state levels are published VERBATIM; times_the_level is computed only when "
                             "the federal level parses as a number whose unit equals the measure's unit exactly, and the "
                             "reason it was not computed is published otherwise. Nothing is converted between units. A "
                             f"ratio of {IMPLAUSIBLE_TIMES:g} or more is flagged as more likely a unit slip in the source than a "
                             "measurement, and left as recorded"),
            "sources_note": ("Envirofacts' current VIOLATION table and the archive member are two extracts of SDWIS/FED; "
                             "they agree on category, health-based flag, contaminant and period on every violation both "
                             "hold (checked on every build) and each holds violations the other does not: the archive "
                             "carries older rows the current table no longer serves, Envirofacts carries rows newer than "
                             "the archive's quarterly snapshot. Both are kept, each row named by source"),
            "milestone_note": ("every Texas milestone row carries a recorded date, so a milestone is the record that "
                               "the thing happened; codes EPA's data dictionary defines are named and the rest are "
                               "published as codes with counts"),
            "withheld": ("EVENT_COMMENTS_TEXT is dropped at the row, unread; nothing about the administrator is requested; "
                         "twenty columns of the violation member are dropped unread for size"),
            "county_note": "counties are SDWIS's own GEOGRAPHIC_AREA; the rollup counts active systems only",
        },
        "systems": per,
        "by_county": by_county,
    }
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    os.replace(tmp, out_path)
    return out["meta"]


def main() -> None:
    ap = argparse.ArgumentParser(description="violations and milestones per public water system")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--acquire-only", action="store_true")
    ap.add_argument("--out", default=OUT, help=argparse.SUPPRESS)
    a = ap.parse_args()
    acq = acquire(a.force)
    print(f"  violations {acq['violations']['rows']:,} rows; milestones {acq['milestones']['rows_texas']:,} Texas rows "
          f"of {acq['milestones']['rows_national']:,}; dropped {acq['milestones']['columns_dropped_unread']}")
    if a.acquire_only:
        return
    c = build(a.force, a.out)["counts"]
    print(f"  archive violations: {acq['archive_violations']['rows_texas']:,} Texas rows of {acq['archive_violations']['rows_national']:,}")
    print(f"→ {a.out}: {c['systems_with_a_record']:,} systems; active with a violation record "
          f"{c['active_systems_with_a_violation_record']:,}; health-based since {SINCE_RECENT}: "
          f"{c['active_systems_with_a_health_based_violation_since_recent']:,}; open in the record: "
          f"{c['active_systems_with_a_health_based_violation_open_in_record']:,}; deficiency corrective actions: "
          f"{c['active_systems_with_a_deficiency_corrective_action']:,}; contaminant codes named {c['contaminant_codes_named']}")


if __name__ == "__main__":
    main()
