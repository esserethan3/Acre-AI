"""Legal review leads: production below a lease's depth line (lead type DEPTH_PRODUCED).

    cd db
    python -m pipeline.legal_depth 48317            one county
    python -m pipeline.legal_depth                  every county with depth-limited leases
    python -m pipeline.legal_depth 48317 --dry-run  print the leads, write nothing

Run after schema/069_legal_lead.sql (it creates legal_lead and legal_lead_rescore()).

For each live lease on a tract whose depth limit the depth engine can compute (lease_rule, reviewer overrides in
lease_depth_override, schema/060 and 065), the line is set the way the clause sets it: from the wells that existed
when the clause TOOK EFFECT, not from today's wells. (The Pay zones tab uses today's producers, which is right for
"what is held now" but would let a later deep well move its own line down.) Any well on the tract completed after
that date whose producing interval sits below the line is a lead, unless nothing is producing from it.

Uses the app's own code (api/depth_api.py, api/hbp_api.py) so the formation column, well placement and override
rules are identical to what the app shows. A lead for attorney review, not a title opinion.
"""
import argparse
import datetime
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "api"))

import db            # noqa: E402  (api/db.py: the connection pool)
import depth_api     # noqa: E402
import hbp_api       # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402

TOL_FT = 50          # a producing interval must sit at least this far below the line
CLOSE_FT = 250       # closer than this, the formation-top estimates could explain it: lower confidence
DEAD = depth_api.DEAD

CANDIDATES = """
    SELECT DISTINCT r.tract_id, t.county_fips, t.abstract_label, t.acres
    FROM hbp_lease_read r
    JOIN survey_tract t ON t.id = r.tract_id
    JOIN hbp_tract h ON h.tract_id = r.tract_id
    LEFT JOIN lease_rule lr ON lr.instrument_id = r.instrument_id
    WHERE coalesce(r.verdict, '') NOT IN ('LIKELY_TERMINATED', 'PUGH_RELEASED', 'RELEASED', 'AMENDMENT')
      AND coalesce(h.deepest_td, 0) > 0
      AND (lr.sev_ref IS NOT NULL OR lr.grant_bottom_ft IS NOT NULL OR lr.grant_bottom_fm IS NOT NULL
           OR EXISTS (SELECT 1 FROM lease_depth_override o WHERE o.retired_at IS NULL
                      AND (o.instrument_id = r.instrument_id OR (o.cite IS NOT NULL AND o.cite = r.cite))))
      AND (%s::text IS NULL OR t.county_fips = %s::text)
    ORDER BY 1"""

# the same lease rows the Pay zones endpoint reads (hbp_api.tract_payzones), plus parties
LEASES = """
    SELECT r.cite, r.instrument_id, r.lease_date, r.lessors, r.lessee, r.lands, r.verdict, r.verdict_basis, r.depth_clause, r.pugh_clause,
           r.term_end, coalesce(lt.depth_terms, p.depth_terms) AS depth_terms, lt.granted_depths, lt.royalty,
           coalesce(i.series, p.series) AS series, coalesce(i.volume, p.vol::text) AS volume, coalesce(i.page, p.page::text) AS page,
           lr.roy_main, lr.roy_min, lr.roy_max, lr.roy_note, lr.grant_top_ft, lr.grant_bottom_ft, lr.grant_top_fm, lr.grant_bottom_fm,
           lr.grant_quote, lr.sev_ref, lr.sev_base, lr.sev_strat, lr.sev_offset_ft, lr.sev_offset_stated, lr.sev_quote,
           lr.sev_source, lr.sev_conf, lr.depth_status, r.term_end_max, lr.sev_trigger, lr.sev_trigger_years, lr.sev_trigger_quote,
           lr.cd_clause, lr.cd_days, lr.ops_clause, lr.ops_days, lr.shut_in, lr.cess_days, lr.rule_ids, lr.rule_version
    FROM hbp_lease_read r LEFT JOIN lease_terms lt ON lt.instrument_id = r.instrument_id
    LEFT JOIN lease_rule lr ON lr.instrument_id = r.instrument_id
    LEFT JOIN pre93_lease p ON p.cite = r.cite LEFT JOIN instrument i ON i.id = r.instrument_id
    WHERE r.tract_id = %s ORDER BY r.lease_date DESC NULLS LAST LIMIT 30"""

# producing wells on the lease's other lands (its footprint), with completion dates, for the reference depths
OFF_LEASE = """
    SELECT lp.lease_key, w.id, w.api8, w.horizontal, w.total_depth AS td, true AS producing, false AS plugged,
           left(w.completion::text, 10) AS completed, p.bench, p.landing_zone, p.perf_top, p.perf_base, p.perf_zones,
           p.td AS pz_td, p.td_is_tvd
    FROM lease_producing_well lp JOIN well w ON w.id = lp.well_id LEFT JOIN pz_well p ON p.api8 = w.api8
    WHERE lp.lease_key = ANY(%s) AND lp.on_tract <> %s"""

# leases of record on the tract dated after a given day (read or not)
LATER_LEASES = """
    SELECT DISTINCT i.id, coalesce(i.series || ' ' || i.volume || '/' || i.page, i.series || ' ' || i.inst_number) AS cite,
           coalesce(i.instrument_date, i.recorded_date) AS d
    FROM instrument i JOIN instrument_legal il ON il.instrument_id = i.id
    WHERE il.tract_id = %s AND i.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE')
      AND coalesce(i.instrument_date, i.recorded_date) > %s AND i.id IS DISTINCT FROM %s
    ORDER BY 3"""

EXCEPTIONS = "SELECT reason, detail FROM v_depth_exception WHERE tract_id = %s AND (instrument_id = %s OR cite = %s)"


def _d(x):
    return depth_api._d(x)


def _keys(L):
    k = []
    if L.get("instrument_id"): k.append(str(L["instrument_id"]))
    if L.get("cite"): k.append(L["cite"])
    if L.get("series"): k.append(f"{L['series']} {L.get('volume')}/{L.get('page')}")
    return k


def _cite(L):
    return (f"{L['series']} {L['volume']}/{L['page']}" if L.get("series") and L.get("volume") else L.get("cite")) \
        or f"instrument {L.get('instrument_id')}"


def _interval_top(col, r):
    """Shallowest depth (TVD) of the interval a well produces from, and how it was placed."""
    zs, how = hbp_api._pz_place(col, r)
    if r.get("horizontal"):
        if r.get("pz_td") and str(r.get("td_is_tvd") or "") == "1":
            return float(r["pz_td"]), "landing depth (TVD)", zs
        tops = [c["top"] for c in col if c["name"] in zs]
        return (min(tops), f"top of {', '.join(zs)} ({how})", zs) if tops else (None, None, zs)
    if r.get("perf_top"):
        return float(r["perf_top"]), "top perforation", zs
    tops = [c["top"] for c in col if c["name"] in zs]
    return (min(tops), f"top of {', '.join(zs)} ({how})", zs) if tops else (None, None, zs)


def _line_at(L, col, here, off, ed):
    """The depth line as the clause set it on its effective date: (line_ft, basis, reference wells used)."""
    if L.get("line_kind") == "granted" or (L.get("line_basis") or "").startswith("reviewer: reviewer's depth"):
        return L["line_ft"], L["line_basis"], []          # fixed depths do not move with wells
    ov = L.get("override") or {}
    rf, offset = L.get("sev_ref"), L.get("sev_offset_ft")
    if L.get("source") == "reviewer":
        o = db.one("SELECT ref, offset_ft FROM lease_depth_override WHERE id = %s", (ov.get("id"),)) or {}
        rf, offset = o.get("ref"), o.get("offset_ft") or 0
    if not rf or offset is None:
        return None, None, []
    then = [dict(r, producing=True) for r in here + off if _d(r.get("completed")) and _d(r["completed"]) <= ed]
    if not then:
        return None, None, []
    ref = depth_api._refs(col, then, hbp_api._pz_place)
    base = ref.get(rf)
    if not base:
        return None, None, then
    basis = (f"{offset:,} ft below the {depth_api.REF_TXT.get(rf, rf)} of the {len(then)} well(s) completed by "
             f"{ed:%b %Y}" + (f" (the base of the {ref['producing_fm']} then)" if rf == "producing_formation" and ref.get("producing_fm") else ""))
    return round(base + offset), basis, then


def build_tract(t):
    tid = t["tract_id"]
    loc, cty = hbp_api._pz_tops(tid)
    col = hbp_api._pz_column(loc, cty)
    if not col:
        return []
    here = db.rows(hbp_api.PZ_WELL_SQL, ([tid],))
    leases = db.rows(LEASES, (tid,))
    if not here or not leases:
        return []
    depth_api.lease_depth_lines(tid, col, here, leases, hbp_api._pz_place)   # pass 1: kind, timing, effective date
    out = []
    for L in leases:
        if (L.get("verdict") or "") in DEAD or not L.get("line_ft") or L.get("timing") != "in_effect":
            continue
        granted = L.get("line_kind") == "granted"
        ed = _d(L.get("lease_date")) if granted else _d(L.get("effective_date"))
        if not ed:
            continue
        off = [r for r in db.rows(OFF_LEASE, (_keys(L), tid))] if not granted else []
        line, basis, then = _line_at(L, col, here, off, ed)
        if not line:
            continue
        deep = []
        for r in here:
            c = _d(r.get("completed"))
            if not c or c <= ed:
                continue
            if not (r.get("producing") or float(r.get("prod_boe_12") or 0) > 0):
                continue
            top, how, zs = _interval_top(col, r)
            if top is None or top <= line + TOL_FT:
                continue
            deep.append(dict(api="42-%s-%s" % (r["api8"][:3], r["api8"][3:]), well_id=r["id"], operator=r.get("operator"),
                             lease_name=r.get("lease_name"), well_number=r.get("well_number"), horizontal=bool(r.get("horizontal")),
                             completed=str(c), interval_top_ft=round(top), below_line_ft=round(top - line), placed_by=how,
                             zones=zs, share=float(r.get("share") or 1), boe_12=float(r.get("prod_boe_12") or 0),
                             boe_12_tract=round(float(r.get("prod_boe_12") or 0) * float(r.get("share") or 1))))
        if not deep:
            continue
        deep.sort(key=lambda w: -w["boe_12_tract"])
        later = db.rows(LATER_LEASES, (tid, ed, L.get("instrument_id")))
        exc = db.rows(EXCEPTIONS, (tid, L.get("instrument_id"), L.get("cite")))
        # confidence
        if later or exc:
            conf = "low"
        elif L.get("source") == "reviewer" or (granted and L.get("grant_bottom_ft")) or \
                (L.get("sev_conf") == "high" and (L.get("sev_trigger") or "unstated") != "unstated"):
            conf = "high"
        else:
            conf = "medium"
        if conf == "high" and not any(w["placed_by"] in ("landing depth (TVD)", "top perforation") for w in deep):
            conf = "medium"
        close = all(w["below_line_ft"] < CLOSE_FT for w in deep)
        if close and conf == "high":
            conf = "medium"
        cite = _cite(L)
        stake = sum(w["boe_12_tract"] for w in deep)
        ops = ", ".join(sorted({w["operator"] for w in deep if w["operator"]}))
        quote = (L.get("grant_quote") if granted else L.get("sev_quote")) or L.get("depth_terms") or ""
        what = "covers only to" if granted else "releases the depths below"
        headline = (f"Produced below the depths the lease covers ({line:,} ft)" if granted
                    else f"Produced below a depth clause line (about {line:,} ft)")
        summary = (f"Lease {cite} to {L.get('lessee') or 'a lessee not read'} {what} about {line:,} ft here ({basis}). "
                   f"{'The limit applies from the lease date' if granted else 'The clause took effect about ' + ed.strftime('%b %Y')}"
                   f" ({L.get('timing_note') or 'in effect'}). {len(deep)} well(s) completed after that produce from below the line: "
                   + "; ".join(f"{w['api']} ({w['operator'] or '?'}, {w['completed'][:4]}, {w['interval_top_ft']:,} ft, "
                               f"{w['below_line_ft']:,} ft below)" for w in deep[:4])
                   + f". About {stake:,} BOE in 12 months from these wells on this tract.")
        caveats = list(L.get("caveats") or [])
        if not granted:
            caveats.append("The line is rebuilt from the wells completed by the effective date and assumes each was producing then; "
                           "a well shut in at that date would not have counted.")
        if later:
            caveats.append("Lease(s) of record on this tract dated after the clause took effect: "
                           + ", ".join(x["cite"] or str(x["id"]) for x in later[:6]) + ". A new lease may cover the deeper rights.")
        for x in exc:
            caveats.append("Depth reading flagged for review: " + x["detail"])
        if any(w["below_line_ft"] < CLOSE_FT for w in deep):
            caveats.append(f"{sum(w['below_line_ft'] < CLOSE_FT for w in deep)} well(s) sit less than {CLOSE_FT} ft below the line. "
                           "Formation tops on this tract are estimates from nearby wells' W-2 tops; confirm with the logs.")
        caveats.append("Depths are TVD below the surface; horizontal landing depths are used only where reported as TVD, "
                       "otherwise the well is placed by its bench or landing zone on this tract's formation column.")
        evidence = [dict(kind="lease", label=f"Lease to {L.get('lessee') or '?'}" + (f" from {L['lessors'][:80]}" if L.get("lessors") else ""),
                         cite=cite, instrument_id=L.get("instrument_id"), date=str(_d(L.get("lease_date")) or "") or None),
                    dict(kind="clause", label="Depth clause as read: " + quote[:300], cite=None, instrument_id=None, date=None) if quote else None,
                    dict(kind="finding", label=f"Line about {line:,} ft: {basis}" + (" (reviewer's reading)" if L.get("source") == "reviewer" else ""),
                         cite=None, instrument_id=None, date=str(ed))]
        if then:
            refw = sorted(then, key=lambda r: _d(r.get("completed")))[-3:]
            evidence.append(dict(kind="finding", label="Reference wells completed by then: " + ", ".join(
                "42-%s-%s (%s)" % (r["api8"][:3], r["api8"][3:], str(r.get("completed"))[:4]) for r in refw), cite=None, instrument_id=None, date=None))
        for w in deep[:6]:
            evidence.append(dict(kind="well", label=f"{w['api']} {w['operator'] or ''} {w['lease_name'] or ''} {w['well_number'] or ''}: "
                                 f"{w['placed_by']} {w['interval_top_ft']:,} ft, {w['below_line_ft']:,} ft below the line; "
                                 f"{w['boe_12_tract']:,} BOE in 12 months on this tract", cite=None, instrument_id=None, date=w["completed"]))
        evidence = [e for e in evidence if e]
        timeline = [dict(d=str(_d(L.get("lease_date"))), what=f"Lease to {L.get('lessee') or '?'}", cite=cite, instrument_id=L.get("instrument_id"))] \
            if _d(L.get("lease_date")) else []
        if not granted:
            timeline.append(dict(d=str(ed), what="Depth clause took effect (" + (L.get("timing_note") or "") + ")", cite=None, instrument_id=None))
        for w in sorted(deep, key=lambda w: w["completed"])[:6]:
            timeline.append(dict(d=w["completed"], what=f"Well {w['api']} completed below the line ({w['operator'] or '?'})", cite=None, instrument_id=None))
        timeline.sort(key=lambda e: e["d"])
        out.append(dict(county_fips=t["county_fips"], tract_id=tid, abstract_label=t["abstract_label"], tract_acres=t["acres"],
                        lead_type="DEPTH_PRODUCED", headline=headline, summary=summary, instrument_id=L.get("instrument_id"), cite=cite,
                        lessee=L.get("lessee"), lessors=L.get("lessors"), lease_date=_d(L.get("lease_date")),
                        key_date=ed, key_date_label="lease date (granted depths)" if granted else "depth clause took effect",
                        operators=ops, wells=deep, boe_12=None, royalty=L.get("roy_main"), stake_boe_12=stake, confidence=conf,
                        evidence=evidence, timeline=timeline, caveats=caveats,
                        questions=["Which depths did the lease keep when the clause took effect, read from its exact words and the wells then?",
                                   "Under which lease were the deeper wells drilled, and does it cover these depths?",
                                   "Who is being paid royalty on production from below the line?"]))
    return out


COLS = ("county_fips", "tract_id", "abstract_label", "tract_acres", "lead_type", "headline", "summary", "instrument_id", "cite",
        "lessee", "lessors", "lease_date", "key_date", "key_date_label", "operators", "wells", "boe_12", "royalty", "stake_boe_12",
        "confidence", "evidence", "timeline", "caveats", "questions")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("county", nargs="?", help="county FIPS, e.g. 48317 (default: every county)")
    ap.add_argument("--dry-run", action="store_true", help="print the leads, write nothing")
    ap.add_argument("--limit", type=int, help="stop after this many tracts (testing)")
    a = ap.parse_args()
    db.POOL.open(wait=True)
    tracts = db.rows(CANDIDATES, (a.county, a.county))
    if a.limit:
        tracts = tracts[: a.limit]
    print(f"{len(tracts)} tract(s) with a depth-limited live lease" + (f" in {a.county}" if a.county else ""))
    leads, failed = [], 0
    for n, t in enumerate(tracts, 1):
        try:
            leads += build_tract(t)
        except Exception as e:      # one bad tract must not stop the county
            failed += 1
            print(f"  {t['abstract_label']} ({t['tract_id']}): {type(e).__name__}: {e}")
        if n % 100 == 0:
            print(f"  {n}/{len(tracts)} tracts, {len(leads)} lead(s)")
    print(f"{len(leads)} DEPTH_PRODUCED lead(s); {failed} tract(s) failed")
    if a.dry_run:
        for x in sorted(leads, key=lambda x: -(x["stake_boe_12"] or 0))[:25]:
            print(f"  {x['abstract_label']:>8} {x['confidence']:<6} {x['stake_boe_12']:>9,} BOE  {x['cite']}  {x['headline']}")
        return
    with db.cursor() as cur:
        if a.county:
            cur.execute("DELETE FROM legal_lead WHERE lead_type = 'DEPTH_PRODUCED' AND county_fips = %s", (a.county,))
        else:
            cur.execute("DELETE FROM legal_lead WHERE lead_type = 'DEPTH_PRODUCED'")
        for x in leads:
            vals = [Jsonb(x[c]) if c in ("wells", "evidence", "timeline") else x[c] for c in COLS]
            cur.execute("INSERT INTO legal_lead (" + ", ".join(COLS) + ") VALUES (" + ", ".join(["%s"] * len(COLS)) + ")", vals)
        cur.execute("SET LOCAL statement_timeout = 0")   # the app pool sets a timeout; rescoring every lead takes longer
        cur.execute("SELECT legal_lead_rescore()")
    print("written; scores refreshed")
    db.POOL.close()


if __name__ == "__main__":
    main()
