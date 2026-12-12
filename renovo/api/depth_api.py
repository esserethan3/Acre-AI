"""Lease depth engine: depth limits per lease, when they take effect, reviewer overrides, the exception queue
and the rules library. Folds in the Renovo Atlas v0.4 review (Nov 2026).

    GET  /api/app/depth-rules                    the parser's rules library, version and run history
    GET  /api/app/depth-exceptions?county=48317  leases whose depth limit cannot be computed from the text read
    GET  /api/app/lease/{instrument_id}/depths   one lease: parsed reading, overrides, history, tracts
    POST /api/app/lease/depth-override           enter a reviewer's reading (takes priority over the parser)
    POST /api/app/lease/depth-override/{id}/retire

lease_depth_lines() is called by the Pay zones endpoint (hbp_api.tract_payzones). Every depth it returns is
TVD below the surface (what a lease means by "below the surface"), with the subsea value where the wells'
elevations are known. Nothing is assumed silently: each line carries its basis, its timing and its caveats,
and anything that cannot be computed goes to the exception list with the reason.
A screen, not a title opinion.
"""
import datetime, importlib.util, os, statistics

from fastapi import APIRouter, Body, HTTPException

import db

router = APIRouter(prefix="/api/app")
TODAY = datetime.date.today
DEAD = ("LIKELY_TERMINATED", "PUGH_RELEASED", "RELEASED", "AMENDMENT")
REF_TXT = {"perforation": "deepest producing perforation", "producing_formation": "deepest producing formation",
           "formation_penetrated": "deepest formation penetrated", "depth_drilled": "deepest depth drilled"}
TRIGGER_TXT = {"primary_term": "at the end of the primary term", "end_of_cd": "when continuous development ends",
               "later_of_term_or_cd": "at the later of the end of the primary term and the end of continuous development",
               "years_after_term": "{n} years after the primary term ends", "years_after_date": "{n} years after the lease date",
               "unstated": "timing not stated in the text read (taken as the end of the primary term)"}


def _safe_rows(sql, params):
    try:
        return db.rows(sql, params)
    except Exception:
        return []


def _rules_module():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline", "lease_rule_parse.py")
    spec = importlib.util.spec_from_file_location("lease_rule_parse", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _d(x):
    if not x: return None
    if isinstance(x, datetime.date): return x
    try: return datetime.date.fromisoformat(str(x)[:10])
    except ValueError: return None


def _add_years(d, n):
    m = int(round(float(n) * 12)); y, mo = divmod(d.month - 1 + m, 12)
    return datetime.date(d.year + y, mo + 1, min(d.day, 28))


# ---------------------------------------------------------------- reference depths from a set of wells
def _refs(col, wells, place):
    """Deepest perforation, producing-interval base, formation penetrated and TVD drilled, from these wells.
    Horizontal TDs count only when reported as TVD; MD is never used as a vertical depth."""
    perf, active, td, fm = [], 0, 0, None
    for r in wells:
        if not r.get("completed") and not r.get("plugged") and not r.get("producing"):
            continue   # permitted, not drilled
        zs, _ = place(col, r)
        h = r.get("horizontal")
        tvd = str(r.get("td_is_tvd") or "")
        t = float(r.get("pz_td") or r.get("td") or 0) if h else float(r.get("td") or 0)
        if not h or tvd != "0": td = max(td, t)
        if r.get("producing"):
            if zs:
                b = max(c["base"] for c in col if c["name"] in zs)
                if b > active: active, fm = b, [c["name"] for c in col if c["name"] in zs][-1]
            if not h and r.get("perf_base"): perf.append(float(r["perf_base"]))
            if h and r.get("pz_td") and tvd == "1": perf.append(float(r["pz_td"]))
    pen = max([c["base"] for c in col if td and c["top"] <= td] or [0]) or None
    return dict(perforation=max(perf) if perf else (active or None), perforation_exact=bool(perf),
                producing_formation=active or None, producing_fm=fm, formation_penetrated=pen, depth_drilled=td or None)


# ---------------------------------------------------------------- when a depth clause takes effect
def _effective(L, well_dates):
    """(date, status, explanation). status: in_effect / pending / unknown."""
    trg = L.get("sev_trigger") or "unstated"
    te = _d(L.get("term_end_max")) or _d(L.get("term_end"))
    ld = _d(L.get("lease_date"))
    if trg == "years_after_date":
        if not ld or not L.get("sev_trigger_years"): return None, "unknown", "lease date or years not read"
        d = _add_years(ld, L["sev_trigger_years"]); why = f"{L['sev_trigger_years']:g} years after the lease date"
    elif trg == "years_after_term":
        if not te or not L.get("sev_trigger_years"): return None, "unknown", "primary term end or years not read"
        d = _add_years(te, L["sev_trigger_years"]); why = f"{L['sev_trigger_years']:g} years after the primary term"
    elif trg in ("end_of_cd", "later_of_term_or_cd"):
        if not te: return None, "unknown", "primary term end not read"
        days = L.get("cd_days")
        if not days: return None, "unknown", "waits for continuous development to end, and the days allowed between wells were not read"
        cur, n = te, 0
        for wd in sorted(x for x in well_dates if x):
            if wd <= te: continue
            if (wd - cur).days <= days: cur, n = wd, n + 1
            else: break
        d = cur + datetime.timedelta(days=days)
        why = (f"continuous development: {n} well{'s' if n != 1 else ''} completed within {days} days of each other after the term"
               if n else f"no well completed within {days} days after the term, so development ended then") + \
              " (from completion dates; spud dates are not in the data)"
    else:
        if not te: return None, "unknown", "primary term end not read"
        d = te; why = "end of the primary term" + (" (option included)" if L.get("term_end_max") and L.get("term_end_max") != L.get("term_end") else "")
        if trg == "unstated": why += "; the clause does not say when it applies in the text read"
    return d, ("pending" if d > TODAY() else "in_effect"), why


# ---------------------------------------------------------------- the depth line per lease
def _fm_depth(col, spec):
    if not spec: return None
    edge, _, fm = spec.partition(" ")
    fm = fm.strip().upper()
    hit = [c for c in col if c["name"].upper() == fm] or [c for c in col if c["group"] == fm or c["name"].upper().endswith(fm)]
    if not hit: return None
    return min(c["top"] for c in hit) if edge == "top" else max(c["base"] for c in hit)


def _savings(L):
    s = []
    if L.get("ops_clause"): s.append("continuous operations" + (f" ({L['ops_days']} days)" if L.get("ops_days") else ""))
    if L.get("cd_clause"): s.append("continuous development" + (f" ({L['cd_days']} days between wells)" if L.get("cd_days") else ""))
    if L.get("shut_in"): s.append("shut-in royalty")
    if L.get("cess_days"): s.append(f"cessation of production ({L['cess_days']} days)")
    return s


def lease_depth_lines(tract_id, col, here, leases, place, elev=None):
    """Annotate each lease with its depth line, timing and caveats; return (depth_lines, retained, exceptions)."""
    keys = set()
    for L in leases:
        if L.get("instrument_id"): keys.add(str(L["instrument_id"]))
        if L.get("cite"): keys.add(L["cite"])
        if L.get("series"): keys.add(f"{L['series']} {L.get('volume')}/{L.get('page')}")
    lease_wells = {}
    for r in _safe_rows("""
            SELECT lp.lease_key, lp.on_tract, w.id, w.api8, w.horizontal, w.total_depth AS td, true AS producing, false AS plugged,
                   left(w.completion::text, 10) AS completed, p.bench, p.landing_zone, p.perf_top, p.perf_base, p.perf_zones,
                   p.td AS pz_td, p.td_is_tvd
            FROM lease_producing_well lp JOIN well w ON w.id = lp.well_id LEFT JOIN pz_well p ON p.api8 = w.api8
            WHERE lp.lease_key = ANY(%s) AND lp.on_tract <> %s""", (list(keys), tract_id)):
        lease_wells.setdefault(r["lease_key"], []).append(r)
    ovr = _safe_rows("""
            SELECT * FROM lease_depth_override WHERE retired_at IS NULL AND (tract_id IS NULL OR tract_id = %s)
              AND (instrument_id = ANY(%s) OR cite = ANY(%s)) ORDER BY created_at DESC""",
                     (tract_id, [L["instrument_id"] for L in leases if L.get("instrument_id")], [L["cite"] for L in leases if L.get("cite")]))
    ref_here = _refs(col, here, place)
    here_dates = [_d(r.get("completed")) for r in here]
    exceptions = []

    for L in leases:
        L.update(line_ft=None, line_basis=None, line_note=None, line_kind=None, line_fm=None, effective_date=None,
                 timing=None, timing_note=None, source="parser", caveats=[], savings=_savings(L), crosses=[])
        lk = [str(L.get("instrument_id") or ""), L.get("cite") or "", f"{L.get('series')} {L.get('volume')}/{L.get('page')}"]
        off_wells = list({w["id"]: w for k in lk for w in lease_wells.get(k, [])}.values())
        if off_wells:
            ref = _refs(col, here + off_wells, place)
            L["caveats"].append(f"reference depths include {len(off_wells)} producing well{'s' if len(off_wells) > 1 else ''} on the lease's other lands")
        else:
            ref = ref_here
        dates = here_dates + [_d(w.get("completed")) for w in off_wells]
        live = (L.get("verdict") or "") not in DEAD
        o = next((x for x in ovr if (x.get("instrument_id") and x["instrument_id"] == L.get("instrument_id")) or (x.get("cite") and x["cite"] == L.get("cite"))), None)
        if o:
            L["source"] = "reviewer"
            L["override"] = dict(id=o["id"], reviewer=o["reviewer"], note=o["note"], created=str(o["created_at"])[:10], kind=o["limit_kind"])
            L["parsed"] = dict(depth_status=L.get("depth_status"), sev_ref=L.get("sev_ref"), sev_offset_ft=L.get("sev_offset_ft"),
                               grant_top_ft=L.get("grant_top_ft"), grant_bottom_ft=L.get("grant_bottom_ft"))
            k = o["limit_kind"]
            if k == "no_limit":
                L["line_note"] = "reviewer: no depth limit applies"; continue
            if k == "not_effective":
                L["line_note"] = "reviewer: the depth clause has not taken effect"; L["timing"] = "pending"; continue
            if k in ("granted_bottom", "granted_top"):
                d = o["line_ft"] or _fm_depth(col, o["line_fm"])
                if k == "granted_top":
                    L["line_note"] = "reviewer: lease covers only depths below " + (f"{round(d):,} ft" if d else (o["line_fm"] or "")); continue
                if not d:
                    L["line_note"] = "reviewer's formation is not on this tract's column"; continue
                L.update(line_ft=round(d), line_kind="granted", line_fm=o["line_fm"], timing="in_effect",
                         line_basis="reviewer: lease covers only to " + (f"{o['line_ft']:,} ft" if o["line_ft"] else "the " + o["line_fm"]))
                continue
            # severance by the reviewer
            if o["line_ft"] or o["line_fm"]:
                base, why = (o["line_ft"] or _fm_depth(col, o["line_fm"])), "reviewer's depth"
                off = 0
            else:
                base, off, why = ref.get(o["ref"] or ""), o["offset_ft"] or 0, f"{o['offset_ft'] or 0:,} ft below the {REF_TXT.get(o['ref'], o['ref'])}"
            if not base:
                L["line_note"] = "reviewer's reference depth is not known for this tract"; continue
            ed = _d(o["effective_date"])
            L.update(line_ft=round(base + off), line_kind="stratigraphic" if o["strat"] else "severance", timing=("pending" if ed and ed > TODAY() else "in_effect"),
                     effective_date=str(ed) if ed else None, line_basis="reviewer: " + why, timing_note="effective date entered by the reviewer" if ed else "effective date not entered")
            continue

        # granted depths (fixed from the start)
        if L.get("grant_bottom_ft") or L.get("grant_bottom_fm"):
            d = L["grant_bottom_ft"] or _fm_depth(col, L["grant_bottom_fm"])
            if d:
                L.update(line_ft=round(d), line_kind="granted", line_fm=L.get("grant_bottom_fm"), timing="in_effect",
                         line_basis="lease covers only to " + (f"{L['grant_bottom_ft']:,} ft" if L.get("grant_bottom_ft") else "the base of the " + L["grant_bottom_fm"].split(" ", 1)[1].title()))
            else:
                L["line_note"] = "granted depths read, but the formation is not on this tract's column"
                if live: exceptions.append(dict(L=L, reason="formation_not_on_column", detail=L["line_note"]))
            if L.get("sev_ref"): L["caveats"].append("the lease also has a severance clause; confirm which governs")
            continue
        if L.get("grant_top_ft") or L.get("grant_top_fm"):
            d = L["grant_top_ft"] or _fm_depth(col, L["grant_top_fm"])
            L["line_note"] = "lease covers only depths below " + (f"{round(d):,} ft" if d else (L.get("grant_top_fm") or ""))
            continue

        # severance tied to production
        rf = L.get("sev_ref")
        if not rf:
            if L.get("depth_clause"): L["line_note"] = "depth clause present; its wording could not be parsed. Read the lease"
            continue
        ed, timing, why = _effective(L, dates)
        L.update(effective_date=str(ed) if ed else None, timing=timing, timing_note=why)
        base = ref.get(rf)
        if base is None:
            L["line_note"] = "measured from the " + REF_TXT[rf] + ", which is not known for this tract"
            if live: exceptions.append(dict(L=L, reason="reference_unknown", detail=L["line_note"]))
            continue
        if L.get("sev_offset_ft") is None:
            L["line_note"] = "measured from the " + REF_TXT[rf] + f" (about {round(base):,} ft here); the footage below it is not stated in the text read"
            continue
        L["line_ft"] = round(base + L["sev_offset_ft"])
        strat = bool(L.get("sev_strat")) and rf in ("producing_formation", "perforation", "formation_penetrated")
        L["line_kind"] = "stratigraphic" if strat else "severance"
        if strat and rf == "producing_formation" and ref.get("producing_fm"):
            L["line_fm"] = "base " + ref["producing_fm"]
        L["line_basis"] = (f"{L['sev_offset_ft']:,} ft below the {REF_TXT[rf]}"
                           + (f" (the base of the {ref['producing_fm']} here)" if rf == "producing_formation" and ref.get("producing_fm") else "")
                           + (" · perforation depth approximated from the producing interval" if rf == "perforation" and not ref.get("perforation_exact") else "")
                           + ("" if L.get("sev_offset_stated") else " · footage inferred from the wording"))
        if strat:
            L["caveats"].append("stratigraphic equivalent: the limit follows the formation across the tract; "
                                f"{L['line_ft']:,} ft is its depth at this tract's column, not one footage for the whole lease")
        if timing == "pending":
            L["caveats"].append(f"not yet in effect: takes effect about {ed:%b %Y}" if ed else "not yet in effect")
        if timing == "unknown":
            L["caveats"].append("when this clause takes effect could not be worked out: " + why)
        if (L.get("sev_trigger") or "unstated") == "unstated":
            L["caveats"].append("the clause's timing is not stated in the text read; taken as the end of the primary term")
        ld = _d(L.get("lease_date"))
        if ld and ld.year < 1993:
            L["caveats"].append("whether production continued before 1993 is not tested (statewide monthly production starts in 1993)")

    # lines that count: live leases, limit in effect
    lines = {}
    for L in leases:
        if not L.get("line_ft") or (L.get("verdict") or "") in DEAD: continue
        k = (int(round(L["line_ft"] / 50.0) * 50), L["timing"] == "in_effect")
        e = lines.setdefault(k, dict(ft=L["line_ft"], basis=L["line_basis"], kind=L["line_kind"], fm=L.get("line_fm"),
                                     in_effect=L["timing"] == "in_effect", timing=L["timing"], effective_date=L.get("effective_date"),
                                     reviewer=L["source"] == "reviewer", leases=[]))
        e["leases"].append(((L.get("series") or "") + " " + str(L.get("volume") or "") + "/" + str(L.get("page") or "")).strip() if L.get("series") else (L.get("cite") or ""))
        if elev: e["ft_ss"] = round(elev - e["ft"])
    depth_lines = sorted(lines.values(), key=lambda e: (not e["in_effect"], e["ft"]))
    # a granted-depth lease never covered the depths below its limit: that is "not covered", not a release
    eff = [e["ft"] for e in depth_lines if e["in_effect"] and e["kind"] != "granted"]
    retained = min(eff) if eff else None
    # which intervals each line crosses
    for L in leases:
        if L.get("line_ft"):
            L["crosses"] = [dict(name=c["name"], above_ft=round(L["line_ft"] - c["top"]), below_ft=round(c["base"] - L["line_ft"]))
                            for c in col if c["top"] < L["line_ft"] < c["base"]]
    # parsed exceptions for this tract (the queue), plus what only the tract view can see
    out = []
    for r in _safe_rows("SELECT instrument_id, cite, reason, detail, severity FROM v_depth_exception WHERE tract_id = %s", (tract_id,)):
        L = next((x for x in leases if (r["instrument_id"] and x.get("instrument_id") == r["instrument_id"]) or (r["cite"] and x.get("cite") == r["cite"])), None)
        out.append(dict(instrument_id=r["instrument_id"], cite=r["cite"], reason=r["reason"], detail=r["detail"], severity=r.get("severity") or "blocks",
                        lease=_lease_label(L) if L else (r["cite"] or str(r["instrument_id"]))))
    for e in exceptions:
        L = e["L"]
        out.append(dict(instrument_id=L.get("instrument_id"), cite=L.get("cite"), reason=e["reason"], detail=e["detail"], severity="blocks", lease=_lease_label(L)))
    for L in leases:
        if L.get("timing") == "unknown" and (L.get("verdict") or "") not in DEAD and L["source"] == "parser":
            out.append(dict(instrument_id=L.get("instrument_id"), cite=L.get("cite"), reason="timing_unknown",
                            detail="When the depth clause takes effect could not be worked out: " + (L.get("timing_note") or ""), severity="blocks", lease=_lease_label(L)))
    seen, ex = set(), []
    for x in out:
        k = (x["instrument_id"], x["cite"], x["reason"])
        if k not in seen: seen.add(k); ex.append(x)
    ex.sort(key=lambda x: x.get("severity") != "blocks")
    return depth_lines, retained, ex


def _lease_label(L):
    c = (f"{L.get('series')} {L.get('volume')}/{L.get('page')}" if L.get("series") else L.get("cite")) or f"instrument {L.get('instrument_id')}"
    return f"{L.get('lessee') or 'Lessee not read'} · {c}"


def tract_elevation(api8s):
    """Median ground (or rig-floor) elevation of these wells, for subsea depths."""
    r = _safe_rows("SELECT elevation, elev_code FROM wb_elev WHERE api8 = ANY(%s)", (list(api8s),))
    if not r: return None, None, 0
    codes = sorted({x["elev_code"] or "?" for x in r})
    return round(statistics.median(float(x["elevation"]) for x in r)), "/".join(codes), len(r)


# ---------------------------------------------------------------- endpoints
@router.get("/depth-rules")
def depth_rules():
    m = _rules_module()
    runs = _safe_rows("SELECT rule_version, county_fips, run_at, leases, changed FROM depth_rule_run ORDER BY run_at DESC LIMIT 20", ())
    fired = _safe_rows("""SELECT x AS id, count(*) AS leases FROM lease_rule, regexp_split_to_table(coalesce(rule_ids, ''), ',') x
                          WHERE x <> '' GROUP BY 1""", ())
    n = {r["id"]: r["leases"] for r in fired}
    return dict(rule_version=m.RULE_VERSION, rules=[dict(r, leases=n.get(r["id"], 0)) for r in m.RULES], runs=runs,
                note="Depths are TVD below the surface unless marked. A screen, not a title opinion.")


@router.get("/depth-rules/changes")
def depth_rule_changes(county: str = "48317", limit: int = 200):
    return _safe_rows("SELECT * FROM v_lease_rule_change WHERE county_fips = %s ORDER BY instrument_id LIMIT %s", (county, min(limit, 2000)))


@router.get("/depth-exceptions")
def depth_exceptions(county: str = "48317", reason: str = None, limit: int = 500):
    rows = _safe_rows("""
        SELECT e.*, i.series, i.volume, i.page FROM v_depth_exception e LEFT JOIN instrument i ON i.id = e.instrument_id
        WHERE e.county_fips = %s AND (%s::text IS NULL OR e.reason = %s)
        ORDER BY (e.severity = 'blocks') DESC, e.lease_date DESC NULLS LAST LIMIT %s""", (county, reason, reason, min(limit, 5000)))
    counts = _safe_rows("""SELECT reason, min(severity) AS severity, count(*) AS n, count(DISTINCT coalesce(instrument_id::text, cite)) AS leases
                           FROM v_depth_exception WHERE county_fips = %s GROUP BY 1 ORDER BY 2 DESC""", (county,))
    return dict(county=county, counts=counts, rows=rows)


@router.get("/lease/{instrument_id}/depths")
def lease_depths(instrument_id: int):
    lr = db.one("SELECT * FROM lease_rule WHERE instrument_id = %s", (instrument_id,))
    lt = db.one("""SELECT lease_date, lessors, lessee, lands, primary_term_years, term_end, term_end_max, depth_terms, granted_depths,
                          pugh_terms, cd_terms, shut_in_terms, cessation_days FROM lease_terms WHERE instrument_id = %s""", (instrument_id,))
    if not lr and not lt:
        raise HTTPException(404, "no lease reading for this instrument")
    return dict(instrument_id=instrument_id, rule=lr, terms=lt,
                overrides=_safe_rows("SELECT * FROM lease_depth_override WHERE instrument_id = %s ORDER BY created_at DESC", (instrument_id,)),
                history=_safe_rows("""SELECT archived_at, rule_version, depth_status, sev_ref, sev_offset_ft, grant_top_ft, grant_bottom_ft, sev_trigger
                                      FROM lease_rule_hist WHERE instrument_id = %s ORDER BY archived_at DESC LIMIT 10""", (instrument_id,)),
                tracts=_safe_rows("""SELECT r.tract_id, t.abstract_label, r.verdict, r.verdict_basis FROM hbp_lease_read r
                                     JOIN survey_tract t ON t.id = r.tract_id WHERE r.instrument_id = %s""", (instrument_id,)),
                exceptions=_safe_rows("SELECT tract_id, reason, detail FROM v_depth_exception WHERE instrument_id = %s", (instrument_id,)))


KINDS = ("severance", "granted_bottom", "granted_top", "no_limit", "not_effective")


@router.post("/lease/depth-override")
def add_override(body: dict = Body(...)):
    """A reviewer's reading. Inconsistent or incomplete entries are refused with the reason."""
    g = lambda k: (body.get(k) if body.get(k) not in ("", None) else None)
    kind, note, who = g("limit_kind"), (g("note") or "").strip(), (g("reviewer") or "").strip()
    errs = []
    if kind not in KINDS: errs.append("limit_kind must be one of " + ", ".join(KINDS))
    if not g("instrument_id") and not g("cite"): errs.append("give the lease's instrument_id or cite")
    if len(note) < 8: errs.append("note: say how you read the clause")
    if not who: errs.append("reviewer name is required")
    ft = g("line_ft"); off = g("offset_ft")
    try:
        ft = int(float(ft)) if ft is not None else None
        off = int(float(off)) if off is not None else None
    except ValueError:
        errs.append("depths must be numbers (feet)")
    if ft is not None and not (100 <= ft <= 30000): errs.append("line_ft must be between 100 and 30,000 ft (TVD below the surface)")
    if off is not None and not (0 <= off <= 1000): errs.append("offset_ft must be between 0 and 1,000 ft")
    if kind in ("granted_bottom", "granted_top") and ft is None and not g("line_fm"):
        errs.append("a granted-depth limit needs a depth (line_ft) or a formation edge (line_fm, e.g. 'base Wolfcamp B')")
    if kind == "severance" and ft is None and not g("line_fm") and not (g("ref") in REF_TXT and off is not None):
        errs.append("a severance limit needs either a depth / formation edge, or a reference (" + ", ".join(REF_TXT) + ") and an offset")
    if g("line_fm") and not str(g("line_fm")).lower().startswith(("top ", "base ")):
        errs.append("line_fm must start with 'top ' or 'base ', e.g. 'base Wolfcamp B'")
    ed = None
    if g("effective_date"):
        ed = _d(g("effective_date"))
        if not ed: errs.append("effective_date must be YYYY-MM-DD")
    if errs:
        raise HTTPException(422, "; ".join(errs))
    r = db.one("""INSERT INTO lease_depth_override (instrument_id, cite, tract_id, limit_kind, line_ft, line_fm, ref, offset_ft, strat,
                                                    effective_date, note, reviewer)
                  VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *""",
               (g("instrument_id"), g("cite"), g("tract_id"), kind, ft, g("line_fm"), g("ref"), off, bool(body.get("strat")), ed, note, who))
    return r


@router.post("/lease/depth-override/{oid}/retire")
def retire_override(oid: int, body: dict = Body(default={})):
    who = (body.get("reviewer") or "").strip()
    if not who: raise HTTPException(422, "reviewer name is required")
    r = db.one("UPDATE lease_depth_override SET retired_at = now(), retired_by = %s WHERE id = %s AND retired_at IS NULL RETURNING id",
               (who, oid))
    if not r: raise HTTPException(404, "no active override with that id")
    return r
