"""Lease gap finder v1 (Nov 2026): ranked gaps from schema/067_lease_gap.sql.

    GET /api/app/gaps?county=48317&type=DEPTH&conf=high&min_acres=40&q=A-160&sort=score&limit=100&offset=0
    GET /api/app/gaps.csv?...            the same filters, for Excel
    GET /api/app/tract/{id}/gaps         every gap on one tract

A gap is a piece of the mineral estate that no live lease appears to cover, or will not cover soon.
Leads to verify against the recorded instruments, not title opinions.
"""
import csv, io

from fastapi import APIRouter, Query, Response

import db

router = APIRouter(prefix="/api/app")
TYPES = ("DEPTH", "ACREAGE", "OWNER", "TIME", "EXPIRING")
LABEL = {"DEPTH": "Depth gap", "ACREAGE": "Acreage gap (Pugh)", "OWNER": "Owner gap", "TIME": "Time gap",
         "EXPIRING": "Expiring, nothing drilled"}
SORTS = {"score": "g.score DESC NULLS LAST, g.gap_acres DESC NULLS LAST", "acres": "g.gap_acres DESC NULLS LAST",
         "clock": "g.clock_date NULLS LAST, g.score DESC", "activity": "g.permits_near_3y DESC NULLS LAST, g.score DESC"}
COLS = """g.gap_id, g.county_fips, c.name AS county_name, g.tract_id, g.abstract_label, g.tract_acres, g.mineral_class,
          g.gap_type, g.gap_acres, g.instrument_id, g.cite, g.lessee, g.lessors, g.lease_date, g.clock_date, g.clock_note,
          g.headline, g.evidence, g.confidence, g.needs_review, g.title_blocking, g.permits_near_3y, g.neighbor_boe_ac,
          g.deepest_prod_td, g.deepest_td, g.score"""


def _where(county, type_, conf, min_acres, q):
    w, p = ["TRUE"], []
    if county:
        w.append("g.county_fips = %s"); p.append(county)
    if type_:
        ts = [t for t in type_.upper().split(",") if t in TYPES]
        if ts:
            w.append("g.gap_type = ANY(%s)"); p.append(ts)
    if conf:
        w.append("g.confidence = ANY(%s)"); p.append(conf.lower().split(","))
    if min_acres:
        w.append("coalesce(g.gap_acres, 0) >= %s"); p.append(min_acres)
    if q:
        w.append("(g.abstract_label ILIKE %s OR g.lessee ILIKE %s OR g.lessors ILIKE %s OR g.cite ILIKE %s)")
        p += ["%" + q.strip() + "%"] * 4
    return " AND ".join(w), p


def _query(county, type_, conf, min_acres, q, sort, limit, offset):
    w, p = _where(county, type_, conf, min_acres, q)
    order = SORTS.get(sort, SORTS["score"])
    rows = db.rows("SELECT " + COLS + " FROM lease_gap g LEFT JOIN county c ON c.fips = g.county_fips WHERE " + w +
                   " ORDER BY " + order + " LIMIT %s OFFSET %s", p + [limit, offset])
    total = db.one("SELECT count(*) AS n FROM lease_gap g WHERE " + w, p)["n"]
    return rows, total


@router.get("/gaps")
def gaps(county: str = None, type: str = None, conf: str = None, min_acres: float = None, q: str = None,
         sort: str = "score", limit: int = Query(100, le=1000), offset: int = 0):
    rows, total = _query(county, type, conf, min_acres, q, sort, limit, offset)
    # summary by type for the chosen county (ignores the type filter so the tiles always show all five)
    w, p = _where(county, None, conf, min_acres, q)
    summary = db.rows("""SELECT gap_type, count(*) AS gaps, count(DISTINCT tract_id) AS tracts,
                                round(sum(a)) AS acres, max(score) AS top_score,
                                count(*) FILTER (WHERE confidence = 'high') AS high
                         FROM (SELECT g.*, CASE WHEN row_number() OVER (PARTITION BY g.tract_id, g.gap_type ORDER BY g.gap_acres DESC NULLS LAST) = 1
                                               THEN g.gap_acres ELSE 0 END AS a
                               FROM lease_gap g WHERE """ + w + """) x GROUP BY 1""", p)
    counties = db.rows("""SELECT g.county_fips, c.name, count(*) AS gaps, array_agg(DISTINCT g.gap_type) AS types
                          FROM lease_gap g LEFT JOIN county c ON c.fips = g.county_fips GROUP BY 1, 2 ORDER BY 2""")
    built = db.one("SELECT max(built_at) AS t FROM lease_gap")
    return {"rows": rows, "total": total, "summary": summary, "counties": counties, "labels": LABEL,
            "built_at": built and built["t"],
            "note": "Leads to verify against the recorded instruments, not title opinions."}


@router.get("/gaps.csv")
def gaps_csv(county: str = None, type: str = None, conf: str = None, min_acres: float = None, q: str = None,
             sort: str = "score"):
    rows, _ = _query(county, type, conf, min_acres, q, sort, 20000, 0)
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["Score", "Gap", "County", "Abstract", "Tract acres", "Gap acres", "Mineral class", "What", "Evidence",
                "Confidence", "Needs review", "Title blocking", "Clock date", "Clock", "Lease", "Lessee", "Lessors",
                "Lease date", "Permits nearby (3y)", "Neighbour BOE/acre", "Deepest producing TD", "Deepest TD", "Tract id"])
    for r in rows:
        w.writerow([r["score"], LABEL.get(r["gap_type"], r["gap_type"]), r["county_name"], r["abstract_label"],
                    r["tract_acres"], r["gap_acres"], r["mineral_class"], r["headline"], r["evidence"], r["confidence"],
                    r["needs_review"], "yes" if r["title_blocking"] else "", r["clock_date"] or "", r["clock_note"] or "",
                    r["cite"] or "", r["lessee"] or "", r["lessors"] or "", r["lease_date"] or "", r["permits_near_3y"],
                    r["neighbor_boe_ac"], r["deepest_prod_td"], r["deepest_td"], r["tract_id"]])
    w.writerow([]); w.writerow(["Leads to verify against the recorded instruments, not title opinions."])
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="lease_gaps.csv"'})


@router.get("/tract/{tract_id}/gaps")
def tract_gaps(tract_id: int):
    return {"rows": db.rows("SELECT " + COLS + """ FROM lease_gap g LEFT JOIN county c ON c.fips = g.county_fips
                                WHERE g.tract_id = %s ORDER BY g.score DESC""", (tract_id,)), "labels": LABEL}
