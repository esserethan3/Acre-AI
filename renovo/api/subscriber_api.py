"""Subscriber app endpoints (the /app front end).

    GET  /api/app/me                         the signed-in account (demo for now)
    POST /api/app/credits?n=                 add demo credits
    GET  /api/app/search                     abstract / block-section / vol-page /
                                             instrument / party search across counties
    GET  /api/app/tract/{id}/wells           wells on the tract, grouped by field
    GET  /api/app/tract/{id}/production      12-month and monthly RRC production, by lease / gas well
    GET  /api/app/tract/{id}/analysis        chain of title, leases, pooling, flags
    GET  /api/app/tract/{id}/runsheet        instruments oldest first, with notes
    GET  /api/app/tract/{id}/runsheet.csv    the same, for Excel
    PUT  /api/app/notes/{instrument_id}      save a runsheet note
    POST /api/app/download                   ZIP of selected documents, metered
    GET  /api/app/downloads                  download history
    GET  /api/app/indexbooks/search?name=    Index Book pages where a surname is written
    GET  /api/app/indexbooks                 every Index Book with its letter sections
    GET  /api/app/indexbooks/page.pdf        pages cut from an Index Book scan
    GET  /api/app/records/text               typed / form / handwritten, per record book

Sign-in is not built yet: current_account() returns the demo account from
schema/020_subscriber.sql. Swap that one function for a real session lookup.
"""
import csv, io, re, uuid, zipfile
from datetime import date

from fastapi import APIRouter, Body, HTTPException, Query
from fastapi.responses import Response

import db
import clerk_api

router = APIRouter(prefix="/api/app")
CREDITS_PER_DOC = 1


def current_account():
    a = db.one("SELECT * FROM app_account WHERE email = 'demo@local'")
    if not a:
        raise HTTPException(503, "run schema/020_subscriber.sql to create the demo account")
    return a


def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9& ]", " ", (s or "").upper())).strip()


# ---------------------------------------------------------------- account
@router.get("/me")
def me():
    a = current_account()
    a["downloads"] = db.one("SELECT count(*) AS n FROM app_download WHERE account_id = %s", (a["id"],))["n"]
    a["credits_per_doc"] = CREDITS_PER_DOC
    return a


@router.post("/credits")
def add_credits(n: int = Query(25, ge=1, le=500)):
    a = current_account()
    if a["plan"] != "demo":
        raise HTTPException(403, "credits are bought, not added, on a paid plan")
    with db.cursor() as cur:
        cur.execute("UPDATE app_account SET credits = credits + %s WHERE id = %s", (n, a["id"]))
        cur.execute("INSERT INTO app_credit_ledger (account_id, delta, reason) VALUES (%s, %s, 'demo top-up')",
                    (a["id"], n))
        cur.connection.commit()
    return me()


# ---------------------------------------------------------------- search
@router.get("/search")
def search(county: str = None, abstract: str = None, block: str = None,
           section: str = None, township: str = None, party: str = None,
           volume: str = None, page: str = None, instrument: str = None,
           category: str = None, recorded_from: date = None, recorded_to: date = None,
           limit: int = Query(100, le=500)):
    """Any combination of fields; blank ones are ignored. Returns survey tracts
    and recorded instruments. Tracts come from the abstract or block/section
    fields; instruments from the recording, party, type and date fields, plus
    the tracts found, when no recording field narrows them."""
    county = county or None
    tracts = []
    if abstract or (block and section):
        bkey = re.sub(r"[^A-Z0-9]", "", ((block or "") + (township or "")).upper())
        tracts = db.rows("""
            SELECT t.id, t.county_fips, c.name AS county_name, t.abstract_label, t.survey_name,
                   t.block, t.section, t.acres, t.wells, t.owners, t.val_ri,
                   (SELECT count(DISTINCT l.instrument_id) FROM instrument_legal l
                     WHERE l.tract_id = t.id) AS documents
            FROM   survey_tract t JOIN county c ON c.fips = t.county_fips
            WHERE  (%(county)s::text IS NULL OR t.county_fips = %(county)s)
              AND  (%(abs)s::text IS NULL OR t.label_num = %(abs)s)
              AND  (%(bkey)s::text IS NULL OR t.block_key = %(bkey)s
                    OR t.block_key LIKE %(bkey)s || 'T%%')
              AND  (%(sec)s::text IS NULL OR t.section = %(sec)s)
            ORDER  BY (t.county_fips = coalesce(%(county)s, t.county_fips)) DESC,
                      t.acres DESC NULLS LAST
            LIMIT  50""",
            {"county": county,
             "abs": (re.sub(r"^A[- ]?", "", abstract.strip().upper()).lstrip("0") or None) if abstract else None,
             "bkey": bkey or None, "sec": (section or "").strip().lstrip("0") or None})
    want_docs = any([party, volume, page, instrument, category, recorded_from, recorded_to])
    docs = []
    if want_docs or tracts:
        pn = _norm(party) if party else None
        docs = db.rows("SELECT " + clerk_api._DOC_COLS + """, c.name AS county_name,
                (SELECT string_agg(DISTINCT t.abstract_label, ', ') FROM instrument_legal l
                  JOIN survey_tract t ON t.id = l.tract_id WHERE l.instrument_id = i.id) AS tracts
            FROM instrument i JOIN county c ON c.fips = i.county_fips
            WHERE (%(county)s::text IS NULL OR i.county_fips = %(county)s)
              AND (%(vol)s::text IS NULL OR i.volume = %(vol)s)
              AND (%(pg)s::text IS NULL OR i.page = %(pg)s)
              AND (%(inst)s::text IS NULL OR i.inst_number = %(inst)s)
              AND (%(cat)s::text IS NULL OR i.category = %(cat)s)
              AND (%(dfrom)s::date IS NULL OR i.recorded_date >= %(dfrom)s)
              AND (%(dto)s::date IS NULL OR i.recorded_date <= %(dto)s)
              AND (%(pn)s::text IS NULL OR EXISTS (SELECT 1 FROM instrument_party p
                    WHERE p.instrument_id = i.id AND (p.name_norm = %(pn)s OR p.name_norm LIKE %(pnl)s)))
              AND (%(narrow)s OR EXISTS (SELECT 1 FROM instrument_legal l
                    WHERE l.instrument_id = i.id AND l.tract_id = ANY(%(tids)s::bigint[])))
            ORDER BY i.recorded_date DESC NULLS LAST
            LIMIT %(lim)s""",
            {"county": county, "vol": (volume or "").strip().lstrip("0") or None,
             "pg": (page or "").strip().lstrip("0") or None, "inst": (instrument or "").strip() or None,
             "cat": category or None, "dfrom": recorded_from, "dto": recorded_to,
             "pn": pn, "pnl": (pn + "%") if pn else None,
             "narrow": want_docs, "tids": [t["id"] for t in tracts], "lim": limit})
    return {"tracts": tracts, "documents": docs}


# ---------------------------------------------------------------- tract tabs
@router.get("/tract/{tract_id}/wells")
def tract_wells(tract_id: int):
    try:
        # schema/024+: every well whose lateral crosses the tract, with its share,
        # plus the wells sitting on it
        wells = db.rows("""
            SELECT w.id, w.api8, w.operator, w.lease_name, w.well_number, w.field_name, w.completion,
                   w.plug_date, w.total_depth, w.oil_gas, w.horizontal,
                   w.prod_boe_12, w.prod_kind, w.prod_last,
                   round(vt.share, 4) AS share_here, vt.how, (w.tract_id = vt.tract_id) AS surface_here
            FROM   v_well_tract vt JOIN well w ON w.id = vt.well_id
            WHERE  vt.tract_id = %s
            ORDER  BY (w.plug_date IS NULL OR w.plug_date = '') DESC, w.completion DESC NULLS LAST""", (tract_id,))
    except Exception:
        wells = db.rows("""
            SELECT id, api8, operator, lease_name, well_number, field_name, completion,
                   plug_date, total_depth, oil_gas, horizontal
            FROM   well WHERE tract_id = %s
            ORDER  BY (plug_date IS NULL OR plug_date = '') DESC, completion DESC NULLS LAST""", (tract_id,))
    fields = {}
    for w in wells:
        f = (w["field_name"] or "Unknown field").strip()
        x = fields.setdefault(f, {"field": f, "wells": 0, "active": 0, "horizontal": 0, "years": {}})
        x["wells"] += 1
        x["active"] += 0 if str(w["plug_date"] or "").strip() else 1
        x["horizontal"] += 1 if w["horizontal"] else 0
        y = str(w["completion"] or "")[:4]
        if y.isdigit():
            x["years"][y] = x["years"].get(y, 0) + 1
    return {"wells": wells, "by_field": sorted(fields.values(), key=lambda f: -f["wells"])}


@router.get("/tract/{tract_id}/production")
def tract_production(tract_id: int):
    """Reported RRC production on the tract: trailing 12 months, a monthly
    series, and the oil leases and gas wells it comes from.

    Volumes are each well's share of what its lease or gas well reported
    (schema/025_link_production_pdq.sql): a gas well's own volume, an oil
    lease's volume split equally across its wells."""
    try:
        t = db.one("""SELECT prod_oil_12, prod_cond_12, prod_gas_12, vol12, last_prod,
                             wells_producing, gas_wells_producing
                      FROM survey_tract WHERE id = %s""", (tract_id,))
    except Exception:
        return {"available": False}
    if t is None:
        raise HTTPException(404, "no such tract")
    months = db.rows("""
        SELECT m.month,
               round(sum(m.oil_bbl  * m.share * vt.share)) AS oil,
               round(sum(m.cond_bbl * m.share * vt.share)) AS cond,
               round(sum(m.csgd_mcf * m.share * vt.share)) AS csgd,
               round(sum(m.gas_mcf  * m.share * vt.share)) AS gas
        FROM   v_well_tract vt
        JOIN   v_well_prod_month m ON m.well_id = vt.well_id
        WHERE  vt.tract_id = %s AND m.share > 0
        GROUP  BY m.month ORDER BY m.month""", (tract_id,))
    leases = db.rows("""
        SELECT l.district, l.oil_gas, l.lease_no, l.lease_name, l.operator_name, l.field_name,
               count(DISTINCT k.well_id) AS wells_here,
               (SELECT count(*) FROM well_prod_key x WHERE x.district = l.district
                  AND x.oil_gas = l.oil_gas AND x.lease_no = l.lease_no) AS wells_total,
               round(sum(k.share * vt.share), 4) AS share_here,
               bool_or(vt.how = 'lateral') AS by_lateral,
               l.oil_12, l.cond_12, l.csgd_12, l.gas_12, l.boe_12, l.last_month
        FROM   v_well_tract vt
        JOIN   well_prod_key k ON k.well_id = vt.well_id
        JOIN   pdq_lease l     ON l.district = k.district AND l.oil_gas = k.oil_gas AND l.lease_no = k.lease_no
        WHERE  vt.tract_id = %s
        GROUP  BY l.district, l.oil_gas, l.lease_no, l.lease_name, l.operator_name, l.field_name,
                  l.oil_12, l.cond_12, l.csgd_12, l.gas_12, l.boe_12, l.last_month
        ORDER  BY l.boe_12 * sum(k.share * vt.share) DESC""", (tract_id,))
    newest = db.one("SELECT max(month) AS m FROM pdq_month")["m"]
    return dict(t, available=True, months=months, leases=leases, newest_month=newest)


@router.get("/tract/{tract_id}/shape")
def tract_shape(tract_id: int):
    """The tract outline and its bounding box, for the small map on the tract page."""
    r = db.one("""SELECT ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.00002), 6)::json AS geometry,
                         ST_XMin(geom) AS min_lon, ST_YMin(geom) AS min_lat,
                         ST_XMax(geom) AS max_lon, ST_YMax(geom) AS max_lat, county_fips
                  FROM survey_tract WHERE id = %s""", (tract_id,))
    if not r:
        raise HTTPException(404, "no such tract")
    return r


@router.get("/stats")
def stats():
    """Headline numbers for the landing page, all from the loaded data."""
    c = db.one("""SELECT count(*) AS counties, coalesce(sum(wells), 0) AS wells,
                         coalesce(sum(parcels), 0) AS parcels,
                         coalesce(sum(mineral_interests), 0) AS interests,
                         coalesce(sum(tracts), 0) AS tracts
                  FROM county WHERE is_loaded""")
    k = db.one("""SELECT count(*) AS instruments, count(DISTINCT county_fips) AS clerk_counties,
                         min(recorded_date) AS first, max(recorded_date) AS last FROM instrument""")
    c.update(k)
    c["pages"] = db.one("SELECT coalesce(sum(pages), 0) AS n FROM clerk_source_file WHERE kind = 'pdf'")["n"]
    return c


_PARTY_SQL = """
    (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p
      WHERE p.instrument_id = i.id AND p.role = '%s')"""


@router.get("/tract/{tract_id}/analysis")
def tract_analysis(tract_id: int):
    """Built from the clerk index only: what was recorded, by whom, and what
    later recordings cite it. Terms inside the documents are not read yet."""
    base = """FROM instrument i WHERE EXISTS (SELECT 1 FROM instrument_legal l
              WHERE l.instrument_id = i.id AND l.tract_id = %s)"""
    counts = db.one("""SELECT count(*) AS documents,
               count(*) FILTER (WHERE category = 'LEASE') AS leases,
               count(*) FILTER (WHERE category = 'CONVEYANCE') AS conveyances,
               count(*) FILTER (WHERE category = 'POOLING') AS pooling,
               count(*) FILTER (WHERE inst_type = 'UNKNOWN' OR coalesce(flags, '') <> '') AS need_review,
               min(recorded_date) AS first, max(recorded_date) AS last """ + base, (tract_id,))
    counts["wells"] = db.one("SELECT count(*) AS n FROM well WHERE tract_id = %s", (tract_id,))["n"]
    chain = db.rows("""SELECT i.id, i.recorded_date, i.instrument_date, i.inst_type, i.category,
               i.series, i.volume, i.page,""" + _PARTY_SQL % "grantor" + " AS grantors," +
               _PARTY_SQL % "grantee" + " AS grantees " + base +
               " AND i.category IN ('CONVEYANCE', 'PROBATE') ORDER BY i.recorded_date, i.id", (tract_id,))
    leases = db.rows("""SELECT i.id, i.recorded_date, i.instrument_date, i.inst_type, i.series, i.volume, i.page,""" +
               _PARTY_SQL % "grantor" + " AS lessors," + _PARTY_SQL % "grantee" + """ AS lessees,
               (SELECT json_agg(json_build_object('id', s.id, 'type', s.inst_type, 'date', s.recorded_date)
                                ORDER BY s.recorded_date)
                  FROM instrument_ref r JOIN instrument s ON s.id = r.instrument_id
                 WHERE r.ref_instrument_id = i.id) AS later """ + base +
               """ AND i.inst_type IN ('OIL_GAS_LEASE', 'MEMO_OIL_GAS_LEASE')
               ORDER BY i.recorded_date DESC, i.id DESC""", (tract_id,))
    for L in leases:
        later = L["later"] or []
        rel = [x for x in later if x["type"] in ("LEASE_RELEASE", "RELEASE")]
        amd = [x for x in later if x["type"] in ("LEASE_AMENDMENT", "RATIFICATION")]
        L["status"] = "RELEASE RECORDED" if rel else ("AMENDED / RATIFIED" if amd else "NO RELEASE FOUND")
    pooling = db.rows("""SELECT i.id, i.recorded_date, i.inst_type, i.series, i.volume, i.page,""" +
               _PARTY_SQL % "grantor" + " AS parties " + base +
               " AND i.category = 'POOLING' ORDER BY i.recorded_date DESC", (tract_id,))
    flags = []
    open_leases = [L for L in leases if L["status"] == "NO RELEASE FOUND"]
    if open_leases:
        flags.append({"level": "check", "text": "%d recorded lease%s on this tract %s no release in the index "
                      "that cites %s. Older leases may have expired by their terms or been released without a "
                      "reference, so read them." % (len(open_leases), "" if len(open_leases) == 1 else "s",
                      "has" if len(open_leases) == 1 else "have", "it" if len(open_leases) == 1 else "them")})
    if pooling:
        one = len(pooling) == 1
        flags.append({"level": "info", "text": "%d pooling or unit instrument%s this tract. The tract's "
                      "share of the unit is in the document, not the index." % (len(pooling), " names" if one else "s name")})
    if counts["need_review"]:
        one = counts["need_review"] == 1
        flags.append({"level": "check", "text": "%d instrument%s an unrecognised type or an index problem; "
                      "open %s to classify." % (counts["need_review"], " has" if one else "s have", "it" if one else "them")})
    if counts["first"] and counts["first"].year >= 1993:
        flags.append({"level": "info", "text": "The searchable index starts in 1993. Earlier title lives in the "
                      "handwritten index books and deed records, not loaded yet."})
    return {"counts": counts, "chain": chain, "leases": leases, "pooling": pooling, "flags": flags}


def _runsheet_rows(tract_id, account_id):
    return db.rows("""
        SELECT i.id, i.recorded_date, i.instrument_date, i.inst_type, i.inst_type_raw, i.category,
               i.series, i.volume, i.page, i.inst_number, i.description,""" +
        _PARTY_SQL % "grantor" + " AS grantors," + _PARTY_SQL % "grantee" + """ AS grantees,
               l.aliquot, l.match_method, l.has_section, n.note, i.adapter,
               x.reservations, x.interest, x.source_recital, x.read_method, x.notes AS abstract_notes
        FROM instrument i
        LEFT JOIN instrument_abstract x ON x.instrument_id = i.id
        JOIN (SELECT instrument_id, min(match_method) AS match_method, bool_or(section IS NOT NULL) AS has_section,
                     string_agg(DISTINCT coalesce(aliquot || ' ', '') || 'Sec ' || section, ', ') AS aliquot
              FROM instrument_legal WHERE tract_id = %s GROUP BY instrument_id) l ON l.instrument_id = i.id
        LEFT JOIN app_note n ON n.instrument_id = i.id AND n.account_id = %s
        ORDER BY coalesce(i.recorded_date, i.instrument_date), i.id""", (tract_id, account_id))


EFFECT = {"CONVEYANCE": "Conveys an interest in the tract; read for reservations.",
          "LEASE": "Leasing activity; check term, royalty and pooling clause.",
          "ASSIGNMENT": "Moves a lease or override interest.",
          "POOLING": "Pools all or part of the tract into a unit.",
          "PROBATE": "Passes title through an estate.",
          "RELEASE": "Releases a lien or lease.",
          "LIEN": "Encumbrance; check whether released.",
          "SURFACE": "Surface use or easement; no effect on minerals.",
          "AFFIDAVIT": "Affidavit; may establish heirship or facts of title.",
          "OTHER": "Read to classify."}


@router.get("/tract/{tract_id}/runsheet")
def runsheet(tract_id: int):
    a = current_account()
    rows = _runsheet_rows(tract_id, a["id"])
    for r in rows:
        r["match_label"] = clerk_api.match_label(r.pop("match_method"), r.pop("has_section"))
        r["effect"] = EFFECT.get(r["category"], EFFECT["OTHER"])
        if r.get("adapter") == "pre1993_abstract":
            bits = []
            if r.get("interest"):
                bits.append(r["interest"])
            res = (r.get("reservations") or "").strip()
            bits.append("Reservations: " + res if res and res.lower() not in ("none", "none seen", "n/a") else "No reservation found")
            r["effect"] = ". ".join(b.rstrip(". ") for b in bits) + "."
            r["match_label"] = "HAND-READ" if r["series"] != "GLO" else "GLO"
    t = db.one("""SELECT t.id, t.abstract_label, t.survey_name, t.block, t.section, t.acres,
                         c.name AS county_name FROM survey_tract t JOIN county c ON c.fips = t.county_fips
                  WHERE t.id = %s""", (tract_id,))
    return {"tract": t, "rows": rows}


@router.get("/tract/{tract_id}/runsheet.csv")
def runsheet_csv(tract_id: int):
    rs = runsheet(tract_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    t = rs["tract"] or {}
    w.writerow(["Runsheet", "%s County" % t.get("county_name", ""), t.get("abstract_label", ""),
                "Blk %s Sec %s" % (t.get("block", ""), t.get("section", "")),
                "Built from the county clerk index (1993 on) and hand-read pre-1993 deeds and GLO patents. "
                "Not a title opinion; verify against the recorded images."])
    w.writerow([])
    w.writerow(["No.", "Instrument", "Type as indexed", "Dated", "Filed", "Book", "Volume", "Page",
                "Instrument no.", "Grantors", "Grantees", "Part of tract", "Effect on title", "Match",
                "Description as indexed", "Source recital (hand-read)", "Read by", "Your notes"])
    for n, r in enumerate(rs["rows"], 1):
        w.writerow([n, (r["inst_type"] or "").replace("_", " ").title(), r["inst_type_raw"],
                    r["instrument_date"] or "", r["recorded_date"] or "", r["series"], r["volume"], r["page"],
                    r["inst_number"] or "", r["grantors"] or "", r["grantees"] or "", r["aliquot"] or "",
                    r["effect"], r["match_label"], r["description"] or "", r.get("source_recital") or "",
                    r.get("read_method") or "", r["note"] or ""])
    name = "runsheet_%s_%s.csv" % ((t.get("county_name") or "county").lower(), (t.get("abstract_label") or tract_id))
    return Response("﻿" + buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="%s"' % name})


@router.put("/notes/{instrument_id}")
def save_note(instrument_id: int, body: dict = Body(...)):
    a = current_account()
    note = (body.get("note") or "").strip()[:2000]
    with db.cursor() as cur:
        if note:
            cur.execute("""INSERT INTO app_note (account_id, instrument_id, note) VALUES (%s, %s, %s)
                           ON CONFLICT (account_id, instrument_id) DO UPDATE SET note = EXCLUDED.note, updated = now()""",
                        (a["id"], instrument_id, note))
        else:
            cur.execute("DELETE FROM app_note WHERE account_id = %s AND instrument_id = %s", (a["id"], instrument_id))
        cur.connection.commit()
    return {"instrument_id": instrument_id, "note": note}


# ---------------------------------------------------------------- downloads
@router.post("/download")
def download(body: dict = Body(...)):
    """ZIP of the selected instruments' recorded pages plus a cover sheet.
    One credit per instrument; one already downloaded by this account is free.
    Instruments whose volume is not on this server are listed, not charged."""
    a = current_account()
    ids = [int(x) for x in (body.get("ids") or [])][:200]
    tract_id = body.get("tract_id")
    labels = body.get("labels") or {}
    if not ids:
        raise HTTPException(400, "select at least one document")
    rows = db.rows("""SELECT i.id, i.county_fips, i.series, i.volume, i.page, i.inst_number, i.recorded_date,
                             i.inst_type, """ + _PARTY_SQL % "grantor" + " AS grantors," +
                   _PARTY_SQL % "grantee" + """ AS grantees,
                             EXISTS (SELECT 1 FROM app_download d WHERE d.account_id = %s
                                     AND d.instrument_id = i.id) AS owned
                      FROM instrument i WHERE i.id = ANY(%s) ORDER BY i.recorded_date, i.id""", (a["id"], ids))
    files, missing = [], []
    for r in rows:
        try:
            data, name, pages = clerk_api.pdf_bytes(r)
            files.append((r, data, name, pages))
        except (LookupError, ImportError, OSError) as e:
            missing.append((r, str(e)))
    cost = sum(CREDITS_PER_DOC for r, *_ in files if not r["owned"])
    if cost > a["credits"]:
        raise HTTPException(402, "this download needs %d credits and the account has %d" % (cost, a["credits"]))
    batch = uuid.uuid4()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        cover = io.StringIO()
        w = csv.writer(cover)
        w.writerow(["File", "Instrument", "Book", "Volume", "Page", "Instrument no.", "Recorded",
                    "Grantors", "Grantees", "Match", "Pages", "Credits"])
        for r, data, name, pages in files:
            z.writestr(name, data)
            w.writerow([name, (r["inst_type"] or "").replace("_", " ").title(), r["series"], r["volume"],
                        r["page"], r["inst_number"] or "", r["recorded_date"] or "", r["grantors"] or "",
                        r["grantees"] or "", labels.get(str(r["id"]), ""), pages,
                        0 if r["owned"] else CREDITS_PER_DOC])
        for r, why in missing:
            w.writerow(["(not included)", (r["inst_type"] or "").replace("_", " ").title(), r["series"],
                        r["volume"], r["page"], r["inst_number"] or "", r["recorded_date"] or "",
                        r["grantors"] or "", r["grantees"] or "", labels.get(str(r["id"]), ""), 0, 0])
        z.writestr("cover_sheet.csv", "﻿" + cover.getvalue())
        z.writestr("README.txt", "Recorded pages cut from the county clerk's volume images.\n"
                   "Match labels: EXACT = the indexed legal description names this tract's section; "
                   "ABSTRACT = names the abstract only; NAME ONLY = linked through a party name.\n"
                   "Not a title opinion. Verify every instrument against the record.\n")
    with db.cursor() as cur:
        for r, data, name, pages in files:
            cur.execute("""INSERT INTO app_download (account_id, instrument_id, batch, credits, match_label)
                           VALUES (%s, %s, %s, %s, %s)""",
                        (a["id"], r["id"], str(batch), 0 if r["owned"] else CREDITS_PER_DOC,
                         labels.get(str(r["id"]))))
        if cost:
            cur.execute("UPDATE app_account SET credits = credits - %s WHERE id = %s", (cost, a["id"]))
            cur.execute("INSERT INTO app_credit_ledger (account_id, delta, reason) VALUES (%s, %s, %s)",
                        (a["id"], -cost, "download %s (%d documents)" % (batch, len(files))))
        cur.connection.commit()
    zname = "documents_%s.zip" % (("tract_%s" % tract_id) if tract_id else str(batch)[:8])
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="%s"' % zname,
                             "X-Credits-Charged": str(cost), "X-Documents": str(len(files)),
                             "X-Missing": str(len(missing))})


@router.get("/downloads")
def downloads(limit: int = Query(100, le=500)):
    a = current_account()
    return db.rows("""SELECT d.downloaded, d.credits, d.match_label, i.id, i.series, i.volume, i.page,
                             i.inst_type, i.recorded_date
                      FROM app_download d JOIN instrument i ON i.id = d.instrument_id
                      WHERE d.account_id = %s ORDER BY d.downloaded DESC LIMIT %s""", (a["id"], limit))


# ---------------------------------------------------------------- parcels
# A house lot or town parcel is described by subdivision, block and lot, never
# by a survey section, so its documents come from instrument_lot (schema 021)
# matched against the parcel's own legal description, plus a labelled list of
# instruments naming the surface owner.
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from clerk.normalize import parse_lots as _parse_lots, norm_name as _norm_name   # noqa: E402

LOT_LABEL = {"exact": "LOT & BLOCK", "similar": "LIKELY", "name": "NAME ONLY", "estate": "SAME SURNAME"}


@router.get("/parcels")
def parcel_search(q: str = Query(..., min_length=2), county: str = None, limit: int = Query(30, le=100)):
    """Surface parcels by street address, owner, property id or legal description."""
    qn = q.strip()
    return db.rows("""
        SELECT p.id, p.county_fips, c.name AS county_name, p.prop_id, p.owner_name, p.situs_address,
               p.legal_desc, p.acres, p.market_value, p.category
        FROM   parcel p JOIN county c ON c.fips = p.county_fips
        WHERE  (%(c)s::text IS NULL OR p.county_fips = %(c)s)
          AND  (p.situs_address ILIKE %(like)s OR p.owner_name ILIKE %(like)s
                OR p.legal_desc ILIKE %(like)s OR p.prop_id = %(q)s OR p.account = %(q)s)
        ORDER  BY (p.situs_address ILIKE %(pre)s) DESC, (p.owner_name ILIKE %(pre)s) DESC,
                  p.market_value DESC NULLS LAST
        LIMIT  %(lim)s""", {"c": county or None, "q": qn, "like": "%%%s%%" % qn,
                             "pre": "%s%%" % qn, "lim": limit})


def _parcel(parcel_id):
    p = db.one("""SELECT p.id, p.county_fips, c.name AS county_name, p.prop_id, p.geo_id, p.account,
                         p.owner_name, p.owner_norm, p.care_of, p.mail_address, p.legal_desc,
                         p.situs_address, p.acres, p.market_value, p.land_value, p.imp_value,
                         p.net_taxable, p.category, p.deed_volume, p.deed_page, p.deed_date,
                         p.instrument, p.tax_year
                  FROM parcel p JOIN county c ON c.fips = p.county_fips WHERE p.id = %s""", (parcel_id,))
    if not p:
        raise HTTPException(404, "no such parcel")
    return p


def _lot_docs(p, lots):
    """Instruments naming the parcel's lots. EXACT key match -> LOT & BLOCK;
    a close subdivision spelling (RIDGLEA / RIDGELEA) -> LIKELY."""
    if not lots:
        return []
    keys = sorted({l["sub_key"] for l in lots})
    rows = db.rows("SELECT " + clerk_api._DOC_COLS + """,
            string_agg(DISTINCT 'Lot ' || il.lot || CASE WHEN il.part THEN ' (part)' ELSE '' END, ', ') AS lots_named,
            max(il.subdivision) AS subdivision, bool_or(il.sub_key = ANY(%(keys)s)) AS exact,
            bool_or(il.part) AS part
        FROM instrument_lot il JOIN instrument i ON i.id = il.instrument_id
        WHERE i.county_fips = %(c)s
          AND (il.block, il.lot) IN (SELECT * FROM unnest(%(blocks)s::text[], %(lots)s::text[]))
          AND (il.sub_key = ANY(%(keys)s) OR EXISTS (SELECT 1 FROM unnest(%(keys)s::text[]) k
                                                     WHERE similarity(il.sub_key, k) >= 0.5))
          AND (il.town IS NULL OR %(town)s::text IS NULL OR il.town = %(town)s)
        GROUP BY i.id
        ORDER BY i.recorded_date DESC NULLS LAST, i.id DESC""",
        {"c": p["county_fips"], "keys": keys,
         "blocks": [l["block"] for l in lots], "lots": [l["lot"] for l in lots],
         "town": next((l["town"] for l in lots if l["town"]), None)})
    for r in rows:
        r["match_label"] = LOT_LABEL["exact" if r.pop("exact") else "similar"]
    return rows


@router.get("/parcel/{parcel_id}")
def parcel_detail(parcel_id: int):
    p = _parcel(parcel_id)
    lots = _parse_lots(p["legal_desc"], lot_after_block=True)
    p["lots"] = lots
    if lots:
        nums = sorted({l["lot"] for l in lots}, key=lambda x: (len(x), x))
        p["lot_summary"] = "%s %s, Block %s, %s" % ("Lots" if len(nums) > 1 else "Lot", ", ".join(nums),
                                                   lots[0]["block"], lots[0]["sub_key"].title())
    else:
        p["lot_summary"] = None
    docs = _lot_docs(p, lots)
    have = {d["id"] for d in docs}
    # the surface owner by name: "DOE JOHN" also finds "DOE JOHN E"
    owner = _norm_name(p["owner_name"])
    owner = re.sub(r"\b(?:&|AND)\b.*$", "", owner).strip()          # first owner of "SMITH JOHN & MARY"
    by_name = []
    if len(owner) >= 5:
        by_name = [r for r in db.rows("SELECT " + clerk_api._DOC_COLS + """
            FROM instrument i WHERE i.county_fips = %(c)s AND EXISTS (SELECT 1 FROM instrument_party x
                 WHERE x.instrument_id = i.id AND (x.name_norm = %(n)s OR x.name_norm LIKE %(nl)s))
            ORDER BY i.recorded_date DESC NULLS LAST LIMIT 150""",
            {"c": p["county_fips"], "n": owner, "nl": owner + " %"}) if r["id"] not in have]
        for r in by_name:
            r["match_label"] = LOT_LABEL["name"]
    # estates under the owner's surname: leads for how title passed, labelled as such
    surname = owner.split(" ")[0] if owner else ""
    estates = []
    if len(surname) >= 4:
        seen = have | {r["id"] for r in by_name}
        estates = [r for r in db.rows("SELECT " + clerk_api._DOC_COLS + """
            FROM instrument i WHERE i.county_fips = %(c)s AND i.category = 'PROBATE'
              AND EXISTS (SELECT 1 FROM instrument_party x WHERE x.instrument_id = i.id
                          AND x.name_norm LIKE %(s)s)
            ORDER BY i.recorded_date DESC NULLS LAST LIMIT 30""",
            {"c": p["county_fips"], "s": surname + " %"}) if r["id"] not in seen]
        for r in estates:
            r["match_label"] = LOT_LABEL["estate"]
        p["probate_cases"] = db.rows("""SELECT cause_no, name, case_type, filed_date, order_date, minutes_refs
                                        FROM probate_case WHERE county_fips = %s AND name_norm LIKE %s
                                        ORDER BY filed_date DESC NULLS LAST LIMIT 20""",
                                     (p["county_fips"], surname + " %"))
    else:
        p["probate_cases"] = []
    # the survey tract under the parcel, for the minerals beneath it
    p["tracts"] = db.rows("""
        SELECT t.id, t.abstract_label, t.survey_name, t.block, t.section
        FROM parcel x JOIN survey_tract t ON t.county_fips = x.county_fips AND ST_Intersects(t.geom, x.geom)
        WHERE x.id = %s ORDER BY ST_Area(ST_Intersection(t.geom, x.geom)) DESC LIMIT 3""", (parcel_id,))
    a = current_account()
    notes = {r["instrument_id"]: r["note"] for r in db.rows(
        "SELECT instrument_id, note FROM app_note WHERE account_id = %s AND instrument_id = ANY(%s)",
        (a["id"], [d["id"] for d in docs] or [0]))}
    for d in docs:
        d["note"] = notes.get(d["id"])
    p["documents"] = docs
    p["by_owner_name"] = by_name
    p["estates"] = estates
    return p


@router.get("/parcel/{parcel_id}/shape")
def parcel_shape(parcel_id: int):
    r = db.one("""SELECT ST_AsGeoJSON(geom, 6)::json AS geometry,
                         ST_XMin(geom) AS min_lon, ST_YMin(geom) AS min_lat,
                         ST_XMax(geom) AS max_lon, ST_YMax(geom) AS max_lat, county_fips
                  FROM parcel WHERE id = %s""", (parcel_id,))
    if not r:
        raise HTTPException(404, "no such parcel")
    return r


@router.get("/parcel/{parcel_id}/runsheet.csv")
def parcel_runsheet_csv(parcel_id: int):
    p = parcel_detail(parcel_id)
    a = current_account()
    rows = sorted(p["documents"], key=lambda r: (str(r["recorded_date"] or ""), r["id"]))
    notes = {r["instrument_id"]: r["note"] for r in db.rows(
        "SELECT instrument_id, note FROM app_note WHERE account_id = %s AND instrument_id = ANY(%s)",
        (a["id"], [r["id"] for r in rows] or [0]))}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Runsheet", "%s County" % p["county_name"], p["situs_address"] or "", p["legal_desc"] or "",
                "Machine-built from the county clerk index. Not a title opinion; verify against the recorded images."])
    w.writerow([])
    w.writerow(["No.", "Instrument", "Type as indexed", "Dated", "Filed", "Book", "Volume", "Page",
                "Instrument no.", "Grantors", "Grantees", "Lots named", "Effect on title", "Match",
                "Description as indexed", "Your notes"])
    for n, r in enumerate(rows, 1):
        w.writerow([n, (r["inst_type"] or "").replace("_", " ").title(), r["inst_type_raw"],
                    r["instrument_date"] or "", r["recorded_date"] or "", r["series"], r["volume"], r["page"],
                    r["inst_number"] or "", r["grantors"] or "", r["grantees"] or "", r["lots_named"] or "",
                    EFFECT.get(r["category"], EFFECT["OTHER"]), r["match_label"], r["description"] or "",
                    notes.get(r["id"], "")])
    name = "runsheet_parcel_%s.csv" % (p["prop_id"] or parcel_id)
    return Response("﻿" + buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="%s"' % name})


# ---------------------------------------------------------------- index books
# The handwritten Index Books are not transcribed. Each page carries the letter
# group its surnames share (schema/022_index_books.sql), so a surname finds the
# pages a landman would turn to by hand. See clerk/adapters/index_book_reads.py.
def _surname(name):
    s = (name or "").strip()
    s = s.split(",")[0] if "," in s else (s.split()[-1] if len(s.split()) > 1 and not _is_firm(s) else s)
    return re.sub(r"[^A-Za-z']", "", s)


def _is_firm(s):
    return bool(re.search(r"\b(CO|COMPANY|CORP|INC|LTD|LLC|BANK|OIL|GAS|RAILWAY|RY|TRUST|ESTATE)\b", s.upper()))


@router.get("/indexbooks/search")
def indexbook_search(name: str = Query(..., min_length=1), year_from: int = None, year_to: int = None,
                     view: str = None, county: str = "48317"):
    """Pages of the Index Books where `name` would be written.

    name   a surname ("Doe"), "Doe, J.D." or a firm ("Texas & Pacific Railway Co")
    view   D = grantor (Direct) side, R = grantee (Reverse) side, blank = both
    Each run is a stretch of consecutive pages in one book and view. Within a
    book the most specific letter group wins: when pages are tagged "Wi", the
    pages tagged only "W" are left out. Books that keep companies on their own
    pages are searched there for a firm name and skipped there for a person."""
    key = _surname(name)
    if not key:
        raise HTTPException(400, "give a surname")
    v = (view or "").upper()[:1] or None
    rows = db.rows("""
        WITH m AS (
            SELECT b.book, b.views, b.year_from, b.year_to, b.separate_firms, p.rel_path, p.pdf_page, p.view, p.kind,
                   p.prefix, p.first_name, p.last_name, p.corp, p.inferred, p.printed_page,
                   (SELECT max(length(x)) FROM unnest(p.prefix) x
                     WHERE upper(%(key)s) LIKE upper(x) || '%%') AS spec
            FROM idx_page p JOIN idx_book b USING (county_fips, rel_path)
            WHERE p.county_fips = %(county)s AND p.kind = 'index'
              AND (%(view)s::text IS NULL OR p.view = %(view)s)
              AND (%(y0)s::int IS NULL OR b.year_to   >= %(y0)s)
              AND (%(y1)s::int IS NULL OR b.year_from <= %(y1)s)
        ), k AS (
            SELECT m.*, max(spec) OVER (PARTITION BY rel_path, view, corp AND separate_firms) AS best FROM m
            -- books without separate company pages index firms with everyone else
            WHERE spec IS NOT NULL AND (corp = %(firm)s OR NOT separate_firms)
        )
        SELECT * FROM k WHERE spec = best
        ORDER BY year_from, book, view, pdf_page""",
        dict(key=key, county=county, view=v, y0=year_from, y1=year_to, firm=_is_firm(name)))
    runs = []
    for r in rows:
        cur = runs[-1] if runs else None
        if (cur and cur["rel_path"] == r["rel_path"] and cur["view"] == r["view"]
                and r["pdf_page"] - cur["last_page"] <= 2):
            cur["last_page"] = r["pdf_page"]
            cur["pages"].append(r["pdf_page"])
        else:
            cur = dict(book=r["book"], view=r["view"], year_from=r["year_from"], year_to=r["year_to"],
                       rel_path=r["rel_path"], first_page=r["pdf_page"], last_page=r["pdf_page"],
                       pages=[r["pdf_page"]], groups=[], names=[], corp=False)
            runs.append(cur)
        for g in r["prefix"] or []:
            if g not in cur["groups"]:
                cur["groups"].append(g)
        cur["corp"] = cur["corp"] or r["corp"]
        for n in (r["first_name"], r["last_name"]):
            if n and n not in cur["names"] and len(cur["names"]) < 6:
                cur["names"].append(n)
    for c in runs:
        c["page_count"] = len(c["pages"])
        c["side"] = {"D": "Grantor (Direct)", "R": "Grantee (Reverse)"}.get(c["view"], c["view"])
    return {"name": name, "surname": key, "runs": runs,
            "pages": sum(c["page_count"] for c in runs),
            "books": len({c["rel_path"] for c in runs})}


@router.get("/indexbooks")
def indexbook_list(county: str = "48317"):
    """Every book with its letter sections: the table of contents."""
    books = db.rows("""SELECT b.book, b.views, b.year_from, b.year_to, b.rel_path, b.pages,
                              count(p.*) FILTER (WHERE p.kind = 'index') AS index_pages,
                              count(p.*) FILTER (WHERE p.inferred) AS inferred_pages
                       FROM idx_book b LEFT JOIN idx_page p USING (county_fips, rel_path)
                       WHERE b.county_fips = %s
                       GROUP BY b.book, b.views, b.year_from, b.year_to, b.rel_path, b.pages
                       ORDER BY b.year_from, b.rel_path""", (county,))
    secs = db.rows("""SELECT rel_path, view, letter_group, first_page, last_page, pages
                      FROM v_idx_sections WHERE county_fips = %s
                      ORDER BY rel_path, view, first_page""", (county,))
    by = {}
    for s in secs:
        by.setdefault(s["rel_path"], []).append(s)
    for b in books:
        b["sections"] = by.get(b["rel_path"], [])
    return books


@router.get("/indexbooks/page.pdf")
def indexbook_page(rel_path: str, page: int = Query(..., ge=1), count: int = Query(2, ge=1, le=12),
                   county: str = "48317"):
    """`count` pages of an Index Book from `page`, cut from the scan."""
    b = db.one("SELECT rel_path, pages FROM idx_book WHERE county_fips = %s AND rel_path = %s", (county, rel_path))
    root = clerk_api._root(county)
    if not b or not root or not _os.path.exists(_os.path.join(root, b["rel_path"])):
        raise HTTPException(404, "that book is not on this machine")
    src = _os.path.join(root, b["rel_path"])
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        from fastapi.responses import FileResponse
        return FileResponse(src, media_type="application/pdf")
    reader = PdfReader(src)
    last = min(page + count - 1, len(reader.pages))
    w = PdfWriter()
    for i in range(page - 1, last):
        w.add_page(reader.pages[i])
    buf = io.BytesIO()
    w.write(buf)
    name = "index_%s_p%d-%d.pdf" % (re.sub(r"[^A-Za-z0-9]+", "_", _os.path.basename(src)[:-4]).strip("_"), page, last)
    return Response(buf.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="%s"' % name,
                             "Cache-Control": "private, max-age=86400"})


@router.get("/records/text")
def records_text(county: str = "48317"):
    """Which record books are typed, printed forms or handwriting, from sampled pages."""
    vols = db.rows("""SELECT series, volume, sampled, typed, form, handwritten, blank, volume_class
                      FROM v_volume_text WHERE county_fips = %s
                      ORDER BY series, nullif(regexp_replace(volume, '\\D', '', 'g'), '')::int NULLS LAST, volume""",
                   (county,))
    summary = {}
    for r in vols:
        s = summary.setdefault(r["series"], dict(series=r["series"], volumes=0, typed=0, mixed=0, handwritten=0, blank=0))
        s["volumes"] += 1
        s[r["volume_class"]] = s.get(r["volume_class"], 0) + 1
    pages = {x["series"]: x["pages"] for x in db.rows(
        """SELECT series, sum(pages) AS pages FROM clerk_volume WHERE county_fips = %s GROUP BY series""", (county,))}
    for s in summary.values():
        s["pages"] = pages.get(s["series"])
    return {"series": sorted(summary.values(), key=lambda s: -(s["pages"] or 0)), "volumes": vols}
