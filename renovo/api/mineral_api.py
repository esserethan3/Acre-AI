"""Mineral Desk (Nov 2026): lease terms for the tract Summary.

    GET /api/app/tract/{id}/lease-terms   every lease read on the tract: status, royalty, depth terms, the words read

Royalty and depth terms come from the lease clause reader (pipeline/lease_rule_parse.py, schema/060), status
from the lease-by-lease verdicts (schema/030b). A memorandum of lease usually leaves the royalty out.
A screen, not a title opinion.
"""
from fastapi import APIRouter

import db

router = APIRouter(prefix="/api/app")
STATUS = {"HELD": "Held by production", "HELD_DEPTH": "Held, depth-limited", "HELD_PUGH": "Held, Pugh-limited",
          "PRIMARY_TERM": "In primary term", "OPTION_WINDOW": "In option period", "CESSATION_WINDOW": "Production stopped; in cessation window",
          "TERMS_UNKNOWN": "Status not settled", "LIKELY_TERMINATED": "Likely ended", "PUGH_RELEASED": "Released in part (Pugh)",
          "RELEASED": "Released", "AMENDMENT": "Amendment"}
LIVE = ("HELD", "HELD_DEPTH", "HELD_PUGH", "PRIMARY_TERM", "OPTION_WINDOW", "CESSATION_WINDOW")


@router.get("/tract/{tract_id}/lease-terms")
def lease_terms(tract_id: int):
    rows = db.rows("""
        SELECT r.instrument_id, r.lease_date, i.recorded_date, i.series, i.volume, i.page, r.doc_kind,
               r.lessors, r.lessee, r.gross_acres, r.primary_term_years, r.term_end, r.term_end_max, r.verdict, r.verdict_basis,
               r.pugh_clause, r.depth_clause, r.shut_in_clause, r.confidence,
               lr.roy_main, lr.roy_text, lr.roy_oil, lr.roy_gas, lr.roy_min, lr.roy_max, lr.roy_note,
               lr.depth_status, lr.grant_top_ft, lr.grant_bottom_ft, lr.grant_top_fm, lr.grant_bottom_fm, lr.grant_quote,
               lr.sev_ref, lr.sev_offset_ft, lr.sev_trigger, lr.sev_quote
        FROM hbp_lease_read r
        LEFT JOIN lease_rule lr ON lr.instrument_id = r.instrument_id
        LEFT JOIN instrument i ON i.id = r.instrument_id
        WHERE r.tract_id = %s
        ORDER BY r.lease_date DESC NULLS LAST, r.instrument_id DESC""", (tract_id,))
    for r in rows:
        r["status"] = STATUS.get(r["verdict"], (r["verdict"] or "").replace("_", " ").capitalize())
        r["live"] = r["verdict"] in LIVE
    live = [r for r in rows if r["live"]]
    roys = sorted({r["roy_text"] for r in rows if r["roy_text"]})
    return {"rows": rows, "live": len(live), "total": len(rows),
            "with_royalty": sum(1 for r in rows if r["roy_main"] is not None),
            "royalties": roys,
            "lessees_live": sorted({r["lessee"] for r in live if r["lessee"]})}


# ---------------------------------------------------------------- ownership by title tract (attorney review, 4 Nov 2026)
import importlib.util, os

_FACTS = None


def _facts():
    """Curated, record-cited title facts (db/title/report/tract_facts.py) for the tracts a reviewer has examined."""
    global _FACTS
    if _FACTS is None:
        try:
            p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "title", "report", "tract_facts.py")
            spec = importlib.util.spec_from_file_location("tract_facts", p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            _FACTS = m
        except Exception:
            _FACTS = False
    return _FACTS or None


def _report_for(abstract_label, county_fips):
    m = _facts()
    if not m or county_fips != "48317":
        return None
    for name in dir(m):
        v = getattr(m, name)
        if isinstance(v, dict) and v.get("ab") == abstract_label:
            return v
    return None


@router.get("/tract/{tract_id}/ownership")
def ownership(tract_id: int):
    """Surface and mineral estate kept apart, stated by title tract where a title report exists. Never from the
    appraisal roll. Where the deeds have not been read for fractions, says so."""
    t = db.one("SELECT id, abstract_label, county_fips FROM survey_tract WHERE id = %s", (tract_id,))
    if not t:
        return {"source": None}
    m = _facts()
    gloss = [{"term": a, "means": b} for a, b in (getattr(m, "GLOSSARY", []) if m else [])]
    status_key = [{"status": a, "means": b} for a, b in (getattr(m, "STATUS_KEY", []) if m else [])]
    rep = _report_for(t["abstract_label"], t["county_fips"])
    findings = []
    if rep:
        # apply the 10 Nov 2026 document readings (title/report/v3_findings.py), as the v3 title report does
        import copy
        rep = copy.deepcopy(rep)
        try:
            p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "title", "report", "v3_findings.py")
            spec = importlib.util.spec_from_file_location("v3_findings", p); vf = importlib.util.module_from_spec(spec); spec.loader.exec_module(vf)
            for sec, idx, col, new in vf.EDITS.get(rep["ab"], []):
                if col is None:
                    rep[sec][idx] = new
                else:
                    row = list(rep[sec][idx]); row[col] = new; rep[sec][idx] = tuple(row)
            ov = vf.ITEMS.get(rep["ab"], {})
            rep["items"] = [(a, b, ov[a][0], ov[a][1]) if a in ov else (a, b, c, d) for a, b, c, d in rep["items"]]
            findings = [dict(zip(("item", "heading", "text", "cites"), x)) for x in vf.FINDINGS.get(rep["ab"], [])]
        except Exception:
            findings = []
    out = {"source": "report" if rep else "records", "glossary": gloss, "status_key": status_key}
    if rep:
        out["report"] = {
            "title": rep.get("title"), "lands": rep.get("lands_short") or rep.get("lands"),
            "tracts": [dict(zip(("tract", "description", "acres"), x)) for x in rep.get("tracts", [])],
            "surface": [dict(zip(("tracts", "holder", "acres", "basis"), x)) for x in rep.get("surface", [])],
            "minerals": [dict(zip(("tract", "holder", "burdens", "basis"), x)) for x in rep.get("minerals", [])],
            "npri": [dict(zip(("interest", "terms", "record", "note"), x)) for x in rep.get("npri", [])],
            "items": [dict(zip(("no", "item", "next_step", "status"), x)) for x in rep.get("items", [])],
            "reviewed": "Title report v3, 10 Nov 2026: v2 (after the NL review of 4 Nov) with the recorded instruments behind the open items read" if findings else "Title report v2, 4 Nov 2026, after the NL review",
            "findings": findings}
    # from the records, for every tract
    out["mineral_deeds"] = db.rows("""
        SELECT DISTINCT i.id, i.recorded_date, i.series, i.volume, i.page, i.inst_type_raw,
               (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantor') AS grantors,
               (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantee') AS grantees
        FROM instrument i JOIN instrument_legal l ON l.instrument_id = i.id
        WHERE l.tract_id = %s AND i.inst_type = 'MINERAL_ROYALTY_DEED'
        ORDER BY i.recorded_date DESC NULLS LAST LIMIT 30""", (tract_id,))
    out["reservations"] = db.rows("""
        SELECT DISTINCT i.id, i.recorded_date, i.series, i.volume, i.page, i.inst_type_raw, x.reservations, x.interest,
               (x.reservations ~* '(reserv|royalty|npri|excep)' AND x.reservations !~* '(no (mineral |oil|royalty )?reserv|^none)') AS found
        FROM instrument i JOIN instrument_legal l ON l.instrument_id = i.id JOIN instrument_abstract x ON x.instrument_id = i.id
        WHERE l.tract_id = %s AND x.reservations IS NOT NULL AND lower(x.reservations) !~ '^(not read|n/a)'
        ORDER BY i.recorded_date""", (tract_id,))
    c = db.one("""SELECT count(DISTINCT i.id) AS deeds, count(DISTINCT x.instrument_id) AS read
                  FROM instrument i JOIN instrument_legal l ON l.instrument_id = i.id
                  LEFT JOIN instrument_abstract x ON x.instrument_id = i.id AND x.reservations IS NOT NULL AND lower(x.reservations) <> 'not read'
                  WHERE l.tract_id = %s AND i.category IN ('CONVEYANCE', 'PROBATE')""", (tract_id,))
    out["deeds"], out["deeds_read"] = c["deeds"], c["read"]
    return out
