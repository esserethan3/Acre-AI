"""Legal review leads (Nov 2026): schema/069_legal_lead.sql + pipeline/legal_depth.py.

    GET /api/app/legal-leads?county=48317&type=PRODUCING_NO_LIVE_LEASE&conf=high&q=A-160&sort=score&limit=100&offset=0
        sort: score | value (net USD in the limitations window) | aging (USD aging out per month) | stake | date | tract
        min_value: net USD floor
    GET /api/app/legal-leads.csv?...        the same filters, for Excel
    GET /api/app/legal-lead/{lead_id}       one lead: evidence packet, timeline, wells, caveats, questions for counsel
    GET /api/app/tract/{id}/legal-leads     every lead on one tract

Each lead is where the public record shows a lease, a unit or an ownership that does not match how the land is being
treated. Leads for attorney review, built from the public record: not title opinions, not legal conclusions.
"""
import csv
import io

from fastapi import APIRouter, HTTPException, Query, Response

import db

router = APIRouter(prefix="/api/app")
NOTE = ("Leads for attorney review, built from the county records, RRC production and the lease reader. "
        "Not a title opinion and not a legal conclusion: each lead lists what counsel would need to confirm.")
TYPES = {
    "PRODUCING_NO_LIVE_LEASE": ("Producing, no live lease",
                                "The tract produces today, but every lease read on it has ended, with nothing holding it from elsewhere."),
    "DEPTH_PRODUCED": ("Produced below a depth line",
                       "Wells completed after a depth clause took effect produce from below the depths the lease kept."),
    "PUGH_ACREAGE_PRODUCED": ("Produced on Pugh-released land",
                              "The first well on this tract came after the term ran out under a Pugh or retained-acreage lease."),
    "TERMINATED_UNRELEASED": ("Ended, not released",
                              "A lease the record reads as ended, with no release of record; some are still being assigned or ratified."),
    "COTENANT_PRODUCED": ("Unleased owners, producing tract",
                          "Record mineral owners with no lease, ratification or royalty of record on a tract that produces."),
    "POOLED_NO_CLAUSE": ("Pooled without a clause",
                         "A pooling designation on a lease the reader found no pooling authority in, with no ratification."),
    "ROYALTY_REVIEW": ("Royalty wording to check",
                       "A producing lease whose royalty clause reads cost-free or no deductions; compare with the check stubs."),
    "LESSOR_NOT_OWNER": ("Lessor may not have owned",
                         "A lease signed by someone who had deeded out, had died, signed as a fiduciary with no authority of record, or acquired only later."),
}
SORTS = {"score": "l.score DESC NULLS LAST, l.stake_boe_12 DESC NULLS LAST",
         "stake": "l.stake_boe_12 DESC NULLS LAST, l.score DESC",
         "value": "l.stake_net_usd DESC NULLS LAST, l.score DESC",
         "aging": "l.aging_usd_month DESC NULLS LAST, l.score DESC",
         "date": "l.key_date DESC NULLS LAST, l.score DESC",
         "tract": "l.abstract_label, l.score DESC"}
LIST_COLS = """l.lead_id, l.county_fips, c.name AS county_name, l.tract_id, l.abstract_label, l.tract_acres, l.lead_type,
               l.headline, l.summary, l.instrument_id, l.cite, l.lessee, l.lessors, l.lease_date, l.key_date, l.key_date_label,
               l.operators, l.boe_12, l.royalty, l.stake_boe_12, l.confidence, l.confidence_base, l.score,
               l.claim_kind, l.lim_years, l.lim_window_from, l.at_issue_since, l.stake_lookback_boe, l.stake_gross_usd, l.stake_net_usd,
               l.stake_badfaith_usd, l.aging_usd_month, l.ap_years, l.ap_warning IS NOT NULL AND l.ap_years >= 10 AS ap_risk,
               cardinality(coalesce(l.bad_faith_signals, '{}')) AS bad_faith_n,
               jsonb_array_length(coalesce(l.evidence, '[]')) AS evidence_n, cardinality(l.caveats) AS caveats_n,
               jsonb_array_length(coalesce(l.explained_by, '[]')) AS explained_n,
               (SELECT string_agg(e->>'label', '; ') FROM jsonb_array_elements(coalesce(l.explained_by, '[]')) e) AS explained_labels"""


def _where(county, type_, conf, q, min_stake, min_value=None, explained=None):
    w, p = ["TRUE"], []
    # explained: "hide" leaves out leads that records on file likely answer, "only" shows just those
    if explained == "hide":
        w.append("l.explained_by IS NULL")
    elif explained == "only":
        w.append("l.explained_by IS NOT NULL")
    if county:
        w.append("l.county_fips = %s"); p.append(county)
    if type_:
        ts = [t for t in type_.upper().split(",") if t in TYPES]
        if ts:
            w.append("l.lead_type = ANY(%s)"); p.append(ts)
    if conf:
        w.append("l.confidence = ANY(%s)"); p.append([x.strip() for x in conf.lower().split(",")])
    if min_stake:
        w.append("coalesce(l.stake_boe_12, 0) >= %s"); p.append(min_stake)
    if min_value:
        w.append("coalesce(l.stake_net_usd, 0) >= %s"); p.append(min_value)
    if q:
        w.append("(l.abstract_label ILIKE %s OR l.lessee ILIKE %s OR l.lessors ILIKE %s OR l.cite ILIKE %s OR l.operators ILIKE %s)")
        p += ["%" + q.strip() + "%"] * 5
    return " AND ".join(w), p


def _query(county, type_, conf, q, min_stake, sort, limit, offset, min_value=None, explained=None):
    w, p = _where(county, type_, conf, q, min_stake, min_value, explained)
    rows = db.rows("SELECT " + LIST_COLS + " FROM legal_lead l LEFT JOIN county c ON c.fips = l.county_fips WHERE " + w +
                   " ORDER BY " + SORTS.get(sort, SORTS["score"]) + " LIMIT %s OFFSET %s", p + [limit, offset])
    total = db.one("SELECT count(*) AS n FROM legal_lead l WHERE " + w, p)["n"]
    return rows, total


def _assumptions():
    try:
        return {r["key"]: dict(val=float(r["val"]), note=r["note"]) for r in db.rows("SELECT key, val, note FROM legal_assumption")}
    except Exception:
        return {}


def _labels():
    return {k: dict(label=v[0], about=v[1]) for k, v in TYPES.items()}


@router.get("/legal-leads")
def legal_leads(county: str = None, type: str = None, conf: str = None, q: str = None, min_stake: float = None,
                min_value: float = None, explained: str = None, sort: str = "score", limit: int = Query(100, le=1000),
                offset: int = 0):
    rows, total = _query(county, type, conf, q, min_stake, sort, limit, offset, min_value, explained)
    w, p = _where(county, None, conf, q, min_stake, min_value, explained)       # tiles ignore the type filter so all types always show
    # money counts each tract once per lead type: several leads on one tract share the same production
    summary = db.rows("""SELECT lead_type, sum(n) AS leads, count(*) AS tracts, sum(hi) AS high,
                                round(sum(boe)) AS stake_boe_12, round(sum(usd)) AS net_usd, round(sum(aging)) AS aging_usd_month,
                                max(top) AS top_score
                         FROM (SELECT l.lead_type, l.tract_id, count(*) AS n, count(*) FILTER (WHERE l.confidence = 'high') AS hi,
                                      max(coalesce(l.stake_boe_12, 0)) AS boe, max(coalesce(l.stake_net_usd, 0)) AS usd,
                                      max(coalesce(l.aging_usd_month, 0)) AS aging, max(l.score) AS top
                               FROM legal_lead l WHERE """ + w + """ GROUP BY 1, 2) t GROUP BY 1""", p)
    counties = db.rows("""SELECT l.county_fips, c.name, count(*) AS leads FROM legal_lead l
                          LEFT JOIN county c ON c.fips = l.county_fips GROUP BY 1, 2 ORDER BY 2""")
    built = db.one("SELECT max(built_at) AS t FROM legal_lead")
    return {"rows": rows, "total": total, "summary": summary, "counties": counties, "types": _labels(),
            "built_at": built and built["t"], "assumptions": _assumptions(), "note": NOTE}


@router.get("/legal-leads.csv")
def legal_leads_csv(county: str = None, type: str = None, conf: str = None, q: str = None, min_stake: float = None,
                    min_value: float = None, explained: str = None, sort: str = "score"):
    rows, _ = _query(county, type, conf, q, min_stake, sort, 20000, 0, min_value, explained)
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["Score", "Lead", "Confidence", "County", "Abstract", "Tract acres", "What the record shows", "Summary",
                "Lease", "Lessee", "Lessors", "Lease date", "Key date", "Key date is", "Operators", "Tract BOE 12 mo",
                "Stake BOE 12 mo", "Claim", "Limitations (years)", "Window from", "BOE in window", "Net value in window (USD)",
                "No-cost-credit value (USD)", "Net value aging out per month (USD)", "Years under ended lease", "Bad-faith signals",
                "Royalty read", "Evidence items", "Caveats", "Likely answered by", "Lead id", "Tract id"])
    for r in rows:
        w.writerow([r["score"], TYPES.get(r["lead_type"], (r["lead_type"],))[0], r["confidence"], r["county_name"], r["abstract_label"],
                    r["tract_acres"], r["headline"], r["summary"], r["cite"] or "", r["lessee"] or "", r["lessors"] or "",
                    r["lease_date"] or "", r["key_date"] or "", r["key_date_label"] or "", r["operators"] or "", r["boe_12"] or "",
                    r["stake_boe_12"] or "", r["claim_kind"] or "", r["lim_years"] or "", r["lim_window_from"] or "",
                    r["stake_lookback_boe"] or "", r["stake_net_usd"] or "", r["stake_badfaith_usd"] or "", r["aging_usd_month"] or "",
                    r["ap_years"] or "", r["bad_faith_n"], r["royalty"] or "", r["evidence_n"], r["caveats_n"], r["explained_labels"] or "",
                    r["lead_id"], r["tract_id"]])
    w.writerow([]); w.writerow([NOTE])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="legal_review_leads.csv"'})


@router.get("/legal-lead/{lead_id}")
def legal_lead(lead_id: int):
    r = db.one("""SELECT l.*, c.name AS county_name FROM legal_lead l LEFT JOIN county c ON c.fips = l.county_fips
                  WHERE l.lead_id = %s""", (lead_id,))
    if not r:
        raise HTTPException(404, "no such lead")
    # every recorded instrument the packet cites, with its book/page and whether images exist, for the document links
    ids = sorted({e.get("instrument_id") for e in (r["evidence"] or []) + (r["timeline"] or []) + (r.get("explained_by") or [])
                  if e.get("instrument_id")}
                 | ({r["instrument_id"]} if r["instrument_id"] else set()))
    docs = db.rows("""SELECT i.id AS instrument_id, i.series, i.volume, i.page, i.inst_number, i.inst_type, i.recorded_date, i.instrument_date,
                             (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantor') AS grantors,
                             (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantee') AS grantees
                      FROM instrument i WHERE i.id = ANY(%s) ORDER BY coalesce(i.instrument_date, i.recorded_date)""", (ids,)) if ids else []
    others = db.rows("""SELECT lead_id, lead_type, headline, confidence, score FROM legal_lead
                        WHERE tract_id = %s AND lead_id <> %s ORDER BY score DESC""", (r["tract_id"], lead_id))
    r["type"] = _labels().get(r["lead_type"])
    return {"lead": r, "documents": docs, "other_leads_on_tract": others, "assumptions": _assumptions(), "note": NOTE}


@router.get("/tract/{tract_id}/legal-leads")
def tract_legal_leads(tract_id: int):
    return {"rows": db.rows("SELECT " + LIST_COLS + """ FROM legal_lead l LEFT JOIN county c ON c.fips = l.county_fips
                                WHERE l.tract_id = %s ORDER BY l.score DESC""", (tract_id,)),
            "types": _labels(), "note": NOTE}
