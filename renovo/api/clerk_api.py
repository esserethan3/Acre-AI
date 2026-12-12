"""County clerk records: documents for a tract or parcel, instrument detail,
the recorded page itself, and name search.

    GET /api/tract/{id}/documents       instruments whose legal description names the tract
    GET /api/parcel/{id}/documents      the same for the survey tracts under a parcel,
                                        plus instruments naming the surface owner
    GET /api/instrument/{id}            parties, legals, what it cites, what cites it
    GET /api/instrument/{id}/document.pdf   the recorded pages, cut from the volume PDF
    GET /api/records/search?q=          party names across the clerk index
    GET /api/records/party?name=        every instrument for one party name
    GET /api/probate?q=                 probate causes by decedent name

Tables come from schema/018_clerk.sql; the pipeline in db/clerk loads them.
"""
import glob, io, os, re

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, RedirectResponse, Response

import db

router = APIRouter()
_HERE = os.path.dirname(os.path.abspath(__file__))
_COUNTIES = os.path.join(os.path.dirname(_HERE), "clerk", "counties")

MATCH_LABEL = {"abstract": "abstract", "block_section": "block & section"}
MAX_PAGES = 12          # longest cut served from a volume PDF


def match_label(method, has_section):
    """The subscriber-facing label. EXACT: the indexed legal names this tract's
    section (by block and section, or by abstract with the section agreeing).
    ABSTRACT: the abstract number only. NAME ONLY is assigned by callers that
    link through a party name."""
    if method in ("abstract", "block_section") and has_section:
        return "EXACT"
    if method == "abstract":
        return "ABSTRACT"
    return "EXACT" if method else "NAME ONLY"


# ------------------------------------------------------------- shared SQL
_DOC_COLS = """
    i.id, i.series, i.volume, i.page, i.inst_number, i.recorded_date,
    i.instrument_date, i.inst_type, i.inst_type_raw, i.category, i.description,
    i.grantor_count, i.grantee_count,
    (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p
      WHERE p.instrument_id = i.id AND p.role = 'grantor') AS grantors,
    (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p
      WHERE p.instrument_id = i.id AND p.role = 'grantee') AS grantees,
    (EXISTS (SELECT 1 FROM clerk_volume v WHERE v.county_fips = i.county_fips
            AND v.series = i.series AND v.volume = i.volume
            AND v.source_file_id IS NOT NULL)
     OR EXISTS (SELECT 1 FROM instrument_image m WHERE m.instrument_id = i.id)) AS has_image,
    i.adapter,
    (SELECT row_to_json(a) FROM (SELECT x.doc_type, x.legal_text, x.interest, x.reservations,
            x.source_recital, x.read_method, x.confidence, x.notes, x.cite, x.recorded_raw, x.dated_raw
            FROM instrument_abstract x WHERE x.instrument_id = i.id) a) AS abstract"""


def _docs_for_tracts(tract_ids, category=None, q=None, limit=200, offset=0):
    if not tract_ids:
        return {"total": 0, "by_category": {}, "items": []}
    cat = """ AND (%(cat)s::text IS NULL OR i.category = %(cat)s)"""
    qq = """ AND (%(q)s::text IS NULL OR EXISTS (SELECT 1 FROM instrument_party p
                  WHERE p.instrument_id = i.id AND p.name_norm LIKE %(qlike)s)
              OR i.description ILIKE %(qany)s)"""
    params = {"t": list(tract_ids), "cat": category or None, "q": q or None,
              "qlike": "%%%s%%" % (q or "").upper(), "qany": "%%%s%%" % (q or ""),
              "lim": limit, "off": offset}
    base = """FROM instrument i
              JOIN (SELECT instrument_id,
                           string_agg(DISTINCT coalesce(aliquot || ' ', '') || 'Sec ' || section, ', ') AS aliquot,
                           min(match_method) AS match_method,
                           bool_or(section IS NOT NULL) AS has_section
                    FROM   instrument_legal WHERE tract_id = ANY(%(t)s)
                    GROUP  BY instrument_id) l ON l.instrument_id = i.id
              WHERE true"""
    by_cat = {r["category"]: r["n"] for r in db.rows(
        "SELECT i.category, count(*) AS n " + base + qq + " GROUP BY 1 ORDER BY 2 DESC", params)}
    items = db.rows("SELECT " + _DOC_COLS + ", l.aliquot, l.match_method, l.has_section " + base + cat + qq +
                    " ORDER BY i.recorded_date DESC NULLS LAST, i.id DESC"
                    " LIMIT %(lim)s OFFSET %(off)s", params)
    for r in items:
        r["match_label"] = match_label(r["match_method"], r.pop("has_section"))
        r["match"] = MATCH_LABEL.get(r.pop("match_method"), "legal")
    total = sum(by_cat.values()) if not category else by_cat.get(category, 0)
    return {"total": total, "by_category": by_cat, "items": items}


# ------------------------------------------------------------ tract, parcel
@router.get("/api/tract/{tract_id}/documents")
def tract_documents(tract_id: int, category: str = None, q: str = None,
                    limit: int = Query(200, le=1000), offset: int = 0):
    out = _docs_for_tracts([tract_id], category, q, limit, offset)
    out["tract_id"] = tract_id
    out["coverage"] = _coverage_note(tract_id)
    return out


def _coverage_note(tract_id):
    n = db.one("""SELECT count(DISTINCT l.instrument_id) AS n FROM instrument_legal l
                  JOIN instrument i ON i.id = l.instrument_id
                  WHERE l.tract_id = %s AND i.adapter = 'pre1993_abstract'""", (tract_id,))
    base = _coverage_index(tract_id)
    if n and n["n"]:
        base += (" Also %d earlier instrument%s (patents and pre-1993 deeds) read by hand from the "
                 "deed records and the GLO; marked HAND-READ." % (n["n"], "" if n["n"] == 1 else "s"))
    return base


def _coverage_index(tract_id):
    r = db.one("""SELECT min(i.recorded_date) AS first, max(i.recorded_date) AS last
                  FROM instrument i JOIN survey_tract t ON t.county_fips = i.county_fips
                  WHERE t.id = %s""", (tract_id,))
    if not r or not r["first"]:
        return "No clerk records loaded for this county yet."
    return ("Clerk index %s to %s. Instruments are listed when their indexed legal "
            "description names this tract; many index lines say only 'SEE INSTRUMENT' "
            "and cannot be placed." % (r["first"].year, r["last"].isoformat()))


@router.get("/api/parcel/{parcel_id}/documents")
def parcel_documents(parcel_id: int, category: str = None, limit: int = Query(200, le=1000)):
    p = db.one("SELECT id, county_fips, owner_name, owner_norm FROM parcel WHERE id = %s", (parcel_id,))
    if not p:
        raise HTTPException(404, "no such parcel")
    # survey tracts under the parcel, largest overlap first; slivers under 1% skipped
    tracts = db.rows("""
        SELECT t.id, t.abstract_label, t.section, t.block,
               round((100 * ST_Area(ST_Intersection(t.geom, p.geom)) /
                      NULLIF(ST_Area(p.geom), 0))::numeric, 1) AS pct_of_parcel
        FROM   parcel p JOIN survey_tract t
               ON t.county_fips = p.county_fips AND ST_Intersects(t.geom, p.geom)
        WHERE  p.id = %s
        ORDER  BY 5 DESC NULLS LAST""", (parcel_id,))
    tracts = [t for t in tracts if (t["pct_of_parcel"] or 0) >= 1] or tracts[:1]
    out = _docs_for_tracts([t["id"] for t in tracts], category, None, limit, 0)
    out["tracts"] = tracts
    # the surface owner by name: secondary, labelled, never mixed into the legal list
    norm = re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9& ]", " ", (p["owner_name"] or "").upper())).strip()
    out["by_owner_name"] = db.rows("SELECT " + _DOC_COLS + """
        FROM instrument i
        WHERE i.county_fips = %(c)s AND EXISTS (SELECT 1 FROM instrument_party x
              WHERE x.instrument_id = i.id AND x.name_norm = %(n)s)
        ORDER BY i.recorded_date DESC NULLS LAST LIMIT 100""",
        {"c": p["county_fips"], "n": norm}) if len(norm) >= 4 else []
    out["owner_name"] = p["owner_name"]
    return out


# ---------------------------------------------------------- root of title
@router.get("/api/tract/{tract_id}/root")
def tract_root(tract_id: int):
    """The State grant for a tract: the GLO Land Grant record, the patent scan when
    it has been downloaded, and the earliest hand-read link in the county records."""
    g = db.one("""SELECT g.*, t.abstract_label FROM glo_land_grant g JOIN survey_tract t ON t.id = g.tract_id
                  WHERE g.tract_id = %s""", (tract_id,))
    if not g:
        return {"tract_id": tract_id, "glo": None}
    g["has_pdf"] = bool(g["local_pdf"] and os.path.exists(os.path.join(_PROJECT, g["local_pdf"])))
    g["pdf_url"] = "/api/glo/%s/%s/patent.pdf" % (g["county_fips"], g["abstract_no"]) if g["has_pdf"] else None
    first = db.one("""SELECT i.id, i.series, i.volume, i.page, i.recorded_date, i.instrument_date, i.inst_type,
                             (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p
                               WHERE p.instrument_id = i.id AND p.role = 'grantee') AS grantees
                      FROM instrument i JOIN instrument_legal l ON l.instrument_id = i.id
                      WHERE l.tract_id = %s AND i.adapter = 'pre1993_abstract' AND i.series <> 'GLO'
                        AND i.inst_type <> 'PATENT' AND i.category = 'CONVEYANCE'
                      ORDER BY coalesce(i.instrument_date, i.recorded_date) NULLS LAST LIMIT 1""", (tract_id,))
    n = db.one("""SELECT count(DISTINCT l.instrument_id) AS n, min(i.recorded_date) AS first_rec
                  FROM instrument_legal l JOIN instrument i ON i.id = l.instrument_id
                  WHERE l.tract_id = %s AND i.recorded_date < '1993-01-01'""", (tract_id,))
    return {"tract_id": tract_id, "glo": g, "first_private": first,
            "pre1993_count": n["n"] if n else 0}


_PROJECT = os.environ.get("RENOVO_PROJECT_DIR") or os.path.dirname(os.path.dirname(_HERE))


@router.get("/api/glo/{fips}/{abstract_no}/patent.pdf")
def glo_patent_pdf(fips: str, abstract_no: str):
    g = db.one("SELECT local_pdf FROM glo_land_grant WHERE county_fips = %s AND abstract_no = %s", (fips, abstract_no))
    path = os.path.join(_PROJECT, g["local_pdf"]) if g and g["local_pdf"] else None
    if not path or not os.path.exists(path):
        raise HTTPException(404, "the patent file for this abstract has not been downloaded")
    return FileResponse(path, media_type="application/pdf",
                        headers={"Content-Disposition": 'inline; filename="%s"' % os.path.basename(path)})


# ---------------------------------------------------------------- instrument
@router.get("/api/instrument/{inst_id}")
def instrument(inst_id: int):
    r = db.one("SELECT " + _DOC_COLS + """, i.county_fips, c.name AS county_name,
                       i.adapter, i.confidence, i.flags, i.source_page,
                       f.rel_path AS index_file
                FROM instrument i JOIN county c ON c.fips = i.county_fips
                LEFT JOIN clerk_source_file f ON f.id = i.source_file_id
                WHERE i.id = %s""", (inst_id,))
    if not r:
        raise HTTPException(404, "no such instrument")
    r["parties"] = db.rows("""SELECT role, name_raw, name_norm, is_entity FROM instrument_party
                              WHERE instrument_id = %s ORDER BY role DESC, seq""", (inst_id,))
    r["legals"] = db.rows("""
        SELECT * FROM (
          SELECT DISTINCT ON (l.section, l.block, l.township, l.aliquot)
                 l.seq, l.aliquot, l.section, l.block, l.township, l.survey, l.abstract, l.acres,
                 l.match_method, t.id AS tract_id, t.abstract_label
          FROM instrument_legal l LEFT JOIN survey_tract t ON t.id = l.tract_id
          WHERE l.instrument_id = %s
          ORDER BY l.section, l.block, l.township, l.aliquot, l.seq) x
        ORDER BY seq""", (inst_id,))
    r["cites"] = db.rows("""
        SELECT r.ref_series, r.ref_volume, r.ref_page, r.ref_instrument_id AS id,
               t.recorded_date, t.inst_type
        FROM instrument_ref r LEFT JOIN instrument t ON t.id = r.ref_instrument_id
        WHERE r.instrument_id = %s ORDER BY r.ref_series, r.ref_volume::int NULLS LAST""", (inst_id,))
    r["cited_by"] = db.rows("""
        SELECT s.id, s.series, s.volume, s.page, s.recorded_date, s.inst_type
        FROM instrument_ref r JOIN instrument s ON s.id = r.instrument_id
        WHERE r.ref_instrument_id = %s ORDER BY s.recorded_date LIMIT 100""", (inst_id,))
    r["image"] = _image(r)
    return r


def _image(r):
    # counties with one image file per document (Winkler's multi-page TIFFs)
    if r.get("id"):
        m = db.one("SELECT rel_path, pages FROM instrument_image WHERE instrument_id = %s", (r["id"],)) \
            if db.one("SELECT to_regclass('instrument_image') AS t")["t"] else None
        if m:
            root = _root(r["county_fips"])
            # >>> pdf-range: "<file>.pdf#p=<first>-<last>" = those pages of a larger PDF (Sterling's monthly scans)
            rng = re.search(r"#p=(\d+)-(\d+)$", m["rel_path"].split("|")[0])
            if rng:
                f = m["rel_path"].split("|")[0][:rng.start()]
                a, b = int(rng.group(1)), int(rng.group(2))
                path = os.path.join(root, f) if root else None
                return {"file": f, "kind": "pdf", "pdf_page": a, "pdf_last": b, "pages": b - a + 1,
                        "offset_verified": True, "available": bool(path and os.path.exists(path))}
            # <<< pdf-range
            path = os.path.join(root, m["rel_path"].split("|")[0]) if root else None
            n = m["pages"] or 1
            # one PDF per document (Reagan OPR) or one or more TIFFs per document (Winkler, Glasscock ...)
            kind = "pdf" if m["rel_path"].lower().endswith(".pdf") else "tiff"
            return {"file": m["rel_path"], "kind": kind, "pdf_page": 1, "pdf_last": n, "pages": n,
                    "offset_verified": True, "available": bool(path and os.path.exists(path))}
    v = db.one("""SELECT v.page_offset, v.offset_verified, v.pages, f.rel_path
                  FROM clerk_volume v JOIN clerk_source_file f ON f.id = v.source_file_id
                  WHERE v.county_fips = %s AND v.series = %s AND v.volume = %s""",
               (r["county_fips"], r["series"], r["volume"]))
    if not v or not str(r["page"] or "").isdigit():
        return None
    first = int(r["page"]) + v["page_offset"]
    # the next instrument recorded in the same volume marks where this one ends
    nxt = db.one("""SELECT min(page::int) AS p FROM instrument
                    WHERE county_fips = %s AND series = %s AND volume = %s
                      AND page ~ '^[0-9]+$' AND page::int > %s""",
                 (r["county_fips"], r["series"], r["volume"], int(r["page"])))
    last = (nxt["p"] - 1 + v["page_offset"]) if nxt and nxt["p"] else first
    # a hand-read abstract knows its own last page; trust it over the next-instrument guess
    ab = db.one("SELECT page_last FROM instrument_abstract WHERE instrument_id = %s", (r["id"],)) if r.get("id") else None
    if ab and ab["page_last"]:
        last = ab["page_last"] + v["page_offset"]
    last = max(first, min(last, first + MAX_PAGES - 1, v["pages"] or last))
    root = _root(r["county_fips"])
    path = os.path.join(root, v["rel_path"]) if root else None
    return {"file": v["rel_path"], "pdf_page": first, "pdf_last": last,
            "pages": last - first + 1, "offset_verified": v["offset_verified"],
            "available": bool(path and os.path.exists(path))}


_ROOTS = {}


def _root(fips):
    """Where this county's delivery sits on this machine: CLERK_ROOT_<fips>,
    else the root in its clerk/counties/*.yaml."""
    if fips in _ROOTS:
        return _ROOTS[fips]
    root = os.environ.get("CLERK_ROOT_" + fips)
    if not root:
        for y in glob.glob(os.path.join(_COUNTIES, "*.yaml")):
            txt = open(y, encoding="utf8").read()
            if re.search(r'^county_fips:\s*"?%s"?' % fips, txt, re.M):
                m = re.search(r'^root:\s*"?([^"\n]+)"?', txt, re.M)
                root = m.group(1).strip() if m else None
                break
    _ROOTS[fips] = root if root and os.path.isdir(root) else None
    return _ROOTS[fips]


@router.get("/api/instrument/{inst_id}/document.pdf")
def document_pdf(inst_id: int, pages: int = Query(None, ge=1, le=40)):
    r = db.one("SELECT id, county_fips, series, volume, page FROM instrument WHERE id = %s", (inst_id,))
    if not r:
        raise HTTPException(404, "no such instrument")
    img = _image(r)
    if not img or not img["available"]:
        raise HTTPException(404, "the volume holding this instrument is not on this machine")
    if img.get("kind") == "tiff":
        try:
            import PIL  # noqa: F401
        except ImportError:
            # no Pillow on this machine: hand back the TIFF itself (pip install pillow to get PDFs)
            from fastapi.responses import FileResponse
            return FileResponse(os.path.join(_root(r["county_fips"]), img["file"].split("|")[0]), media_type="image/tiff")
    try:
        import pypdf  # noqa: F401
    except ImportError:
        # no pypdf: hand back the whole volume opened at the right page
        return RedirectResponse("/api/volume/%d.pdf#page=%d" % (inst_id, img["pdf_page"]))
    data, name, _ = pdf_bytes(r, img, pages)
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="%s"' % name,
                             "Cache-Control": "private, max-age=3600"})


def tiff_pdf_bytes(path, pages=None):
    """A multi-page TIFF (one recorded document) as a PDF: (bytes, file name, page count). Needs Pillow."""
    import io
    from PIL import Image, ImageSequence
    # keep bi-level pages 1-bit (CCITT in the PDF: ~40 KB a page instead of ~600 KB as grayscale);
    # path may list several image files of one document joined by "|"
    frames = []
    for one in path.split("|"):
        frames += [f.copy() if f.mode in ("1", "L", "RGB") else f.convert("L") for f in ImageSequence.Iterator(Image.open(one))]
    if pages:
        frames = frames[:pages]
    buf = io.BytesIO()
    frames[0].save(buf, "PDF", save_all=True, append_images=frames[1:], resolution=300.0)
    return buf.getvalue(), os.path.splitext(os.path.basename(path.split("|")[0]))[0] + ".pdf", len(frames)


def pdf_bytes(r, img=None, pages=None):
    """The recorded pages of one instrument as a PDF: (bytes, file name, page
    count). r needs county_fips, series, volume, page. Raises LookupError when
    the volume is not on this machine."""
    img = img or _image(r)
    if not img or not img["available"]:
        raise LookupError("volume not on this machine")
    if img.get("kind") == "tiff":
        return tiff_pdf_bytes("|".join(os.path.join(_root(r["county_fips"]), x) for x in img["file"].split("|")), pages)
    from pypdf import PdfReader, PdfWriter
    src = os.path.join(_root(r["county_fips"]), img["file"])
    first = img["pdf_page"]
    last = first + pages - 1 if pages else img["pdf_last"]
    reader = PdfReader(src)
    last = min(last, len(reader.pages))
    w = PdfWriter()
    for i in range(first - 1, last):
        w.add_page(reader.pages[i])
    buf = io.BytesIO()
    w.write(buf)
    name = "%s_%s-%s_%s.pdf" % (r["series"], r["volume"], r["page"], r["county_fips"])
    return buf.getvalue(), name, last - first + 1


@router.get("/api/volume/{inst_id}.pdf")
def volume_pdf(inst_id: int):
    r = db.one("SELECT id, county_fips, series, volume, page FROM instrument WHERE id = %s", (inst_id,))
    img = _image(r) if r else None
    if not img or not img["available"]:
        raise HTTPException(404, "volume not on this machine")
    return FileResponse(os.path.join(_root(r["county_fips"]), img["file"]), media_type="application/pdf")


# ------------------------------------------------- pre-1993 OCR text, coverage
@router.get("/api/records/old")
def old_records(q: str = None, county: str = None, tract_id: int = None, limit: int = Query(40, le=200)):
    """Full-text search of the OCR'd pre-1993 books (pipeline stage pre93_text), or the pages that mention a
    tract. Each hit carries a highlighted snippet and the page it came from."""
    if not q and not tract_id:
        raise HTTPException(400, "give q or tract_id")
    where, params = ["true"], {"lim": limit}
    if q:
        where.append("p.tsv @@ websearch_to_tsquery('english', %(q)s)"); params["q"] = q
    if county:
        where.append("p.county_fips = %(c)s"); params["c"] = county
    if tract_id:
        where.append("EXISTS (SELECT 1 FROM pre93_page_tract x WHERE x.page_id = p.id AND x.tract_id = %(t)s)"); params["t"] = tract_id
    rows = _old_rows(where, params, q)
    total = db.one("SELECT count(*) AS n FROM pre93_page p WHERE " + " AND ".join(where), params)
    return {"total": total["n"] if total else 0, "items": rows}


def _old_rows(where, params, q):
    head = "websearch_to_tsquery('english', %(q)s)" if q else "to_tsquery('english', 'section | block')"
    return db.rows("""
        SELECT p.id, p.county_fips, p.series, p.volume, p.pdf_page, round(p.mean_conf) AS conf,
               ts_headline('english', p.text, """ + head + """, 'MaxWords=40, MinWords=18, MaxFragments=2, StartSel=<<, StopSel=>>') AS snippet,
               (SELECT string_agg(DISTINCT t.abstract_label || ' (' || x.how || ')', ', ') FROM pre93_page_tract x
                  JOIN survey_tract t ON t.id = x.tract_id WHERE x.page_id = p.id) AS tracts,
               EXISTS (SELECT 1 FROM clerk_volume v WHERE v.county_fips = p.county_fips AND v.series = p.series
                       AND v.volume = p.volume AND v.source_file_id IS NOT NULL) AS has_image
        FROM pre93_page p WHERE """ + " AND ".join(where) + """
        ORDER BY """ + ("ts_rank(p.tsv, websearch_to_tsquery('english', %(q)s)) DESC, " if q else "") + """p.series, p.volume::text, p.pdf_page
        LIMIT %(lim)s""", params)


@router.get("/api/records/oldpage/{page_id}.pdf")
def old_page_pdf(page_id: int, pages: int = Query(2, ge=1, le=6)):
    """The scanned page behind an OCR hit (plus the next page), cut from the volume PDF."""
    r = db.one("""SELECT p.county_fips, p.series, p.volume, p.pdf_page, f.rel_path, v.pages
                  FROM pre93_page p JOIN clerk_volume v ON v.county_fips = p.county_fips AND v.series = p.series AND v.volume = p.volume
                  JOIN clerk_source_file f ON f.id = v.source_file_id WHERE p.id = %s""", (page_id,))
    if not r or not _root(r["county_fips"]):
        raise HTTPException(404, "page image not on this machine")
    src = os.path.join(_root(r["county_fips"]), r["rel_path"])
    if not os.path.exists(src):
        raise HTTPException(404, "page image not on this machine")
    from pypdf import PdfReader, PdfWriter
    rd, w = PdfReader(src), PdfWriter()
    for i in range(r["pdf_page"] - 1, min(r["pdf_page"] - 1 + pages, len(rd.pages))):
        w.add_page(rd.pages[i])
    buf = io.BytesIO(); w.write(buf)
    name = "%s_%s_p%s.pdf" % (r["series"], r["volume"], r["pdf_page"])
    return Response(buf.getvalue(), media_type="application/pdf", headers={"Content-Disposition": 'inline; filename="%s"' % name})


@router.get("/api/records/book.pdf")
def book_pages_pdf(series: str, volume: str, page: int = Query(..., ge=1), count: int = Query(3, ge=1, le=MAX_PAGES),
                   county: str = "48317"):
    """Pages of a recorded volume by its stamped page number (DR 4/516), cut from the scan with the volume's page
    offset. For citations that have no indexed instrument behind them."""
    v = db.one("""SELECT v.page_offset, v.pages, f.rel_path FROM clerk_volume v JOIN clerk_source_file f ON f.id = v.source_file_id
                  WHERE v.county_fips = %s AND v.series = %s AND v.volume = %s""", (county, series.upper(), volume))
    root = _root(county)
    if not v or not root or not os.path.exists(os.path.join(root, v["rel_path"])):
        raise HTTPException(404, "that volume is not on this machine")
    from pypdf import PdfReader, PdfWriter
    rd, w = PdfReader(os.path.join(root, v["rel_path"])), PdfWriter()
    first = max(1, page + v["page_offset"])
    last = min(first + count - 1, len(rd.pages))
    for i in range(first - 1, last):
        w.add_page(rd.pages[i])
    buf = io.BytesIO(); w.write(buf)
    name = "%s_%s_p%s%s.pdf" % (series.upper(), volume, page, "-%d" % (page + last - first) if last > first else "")
    return Response(buf.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="%s"' % name, "Cache-Control": "private, max-age=86400"})


@router.get("/api/tract/{tract_id}/coverage")
def tract_coverage(tract_id: int):
    return db.one("SELECT * FROM tract_coverage WHERE tract_id = %s", (tract_id,)) or {"tract_id": tract_id, "completeness": None}


@router.get("/api/coverage")
def county_coverage(county: str = None):
    """County data coverage: totals, the completeness spread, the most common gaps, and the pipeline log."""
    c = county or "48317"
    return {
        "county": db.one("SELECT * FROM v_county_coverage WHERE county_fips = %s", (c,)),
        "bands": db.rows("""SELECT width_bucket(completeness, 0, 100, 10) AS b, count(*) AS n FROM tract_coverage
                            WHERE county_fips = %s GROUP BY 1 ORDER BY 1""", (c,)),
        "gaps": db.rows("""SELECT g AS gap, count(*) AS tracts FROM tract_coverage, unnest(string_to_array(missing, '; ')) g
                           WHERE county_fips = %s GROUP BY 1 ORDER BY 2 DESC""", (c,)),
        "tracts": db.rows("""SELECT c.tract_id AS id, c.abstract_label, c.acres, c.completeness, c.missing, c.roll_owners, c.clerk_holders,
                                    c.docs_indexed, c.leases, c.leases_read, c.avail_status, c.has_glo_grant, c.pre93_read, c.pre93_pages
                             FROM tract_coverage c WHERE c.county_fips = %s ORDER BY c.completeness, c.acres DESC""", (c,)),
        "pipeline": db.rows("""SELECT DISTINCT ON (stage) stage, status, finished, check_value FROM pipeline_run
                               WHERE county_fips = %s ORDER BY stage, id DESC""", (c,)) if db.one(
                               "SELECT to_regclass('pipeline_run') IS NOT NULL AS ok")["ok"] else [],
        "queues": db.rows("""SELECT priority, count(*) AS leases, count(*) FILTER (WHERE ocr_done) AS ocr_done,
                                    count(*) FILTER (WHERE api_status = 'queued') AS api_queued,
                                    count(*) FILTER (WHERE api_status = 'done') AS api_done
                             FROM lease_target WHERE county_fips = %s GROUP BY 1 ORDER BY 1""", (c,)) if db.one(
                             "SELECT to_regclass('lease_target') IS NOT NULL AS ok")["ok"] else []}


# ---------------------------------------------------------------- search
@router.get("/api/records/search")
def records_search(q: str = Query(..., min_length=3), county: str = None,
                   limit: int = Query(25, le=100)):
    """Party names, closest first. Trigram similarity catches the clerk's own
    misspellings (ACME MINRALS LTD for ACME MINERALS LTD)."""
    n = re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9& ]", " ", q.upper())).strip()
    return db.rows("""
        SELECT p.name_norm, max(p.name_raw) AS example, count(DISTINCT p.instrument_id) AS instruments,
               min(i.recorded_date) AS first, max(i.recorded_date) AS last,
               bool_or(p.is_entity) AS is_entity, similarity(p.name_norm, %(n)s) AS score
        FROM   instrument_party p JOIN instrument i ON i.id = p.instrument_id
        WHERE  (p.name_norm %% %(n)s OR p.name_norm LIKE %(pre)s)
          AND  (%(c)s::text IS NULL OR i.county_fips = %(c)s)
        GROUP  BY p.name_norm
        ORDER  BY (p.name_norm LIKE %(pre)s) DESC, score DESC, instruments DESC
        LIMIT  %(lim)s""", {"n": n, "pre": n + "%", "c": county, "lim": limit})


@router.get("/api/records/party")
def records_party(name: str = Query(..., min_length=2), county: str = None,
                  limit: int = Query(300, le=2000)):
    items = db.rows("SELECT " + _DOC_COLS + """,
            (SELECT string_agg(DISTINCT t.abstract_label, ', ') FROM instrument_legal l
              JOIN survey_tract t ON t.id = l.tract_id WHERE l.instrument_id = i.id) AS tracts,
            (SELECT string_agg(DISTINCT x.role, '/') FROM instrument_party x
              WHERE x.instrument_id = i.id AND x.name_norm = %(n)s) AS as_role
        FROM instrument i
        WHERE EXISTS (SELECT 1 FROM instrument_party x WHERE x.instrument_id = i.id AND x.name_norm = %(n)s)
          AND (%(c)s::text IS NULL OR i.county_fips = %(c)s)
        ORDER BY i.recorded_date DESC NULLS LAST LIMIT %(lim)s""",
        {"n": name, "c": county, "lim": limit})
    return {"name": name, "items": items,
            "probate": db.rows("""SELECT cause_no, name, case_type, filed_date, order_date, minutes_refs
                                  FROM probate_case WHERE name_norm = %s
                                     OR name_norm %% %s ORDER BY filed_date""", (name, name))}


@router.get("/api/probate")
def probate(q: str = Query(..., min_length=3), limit: int = Query(50, le=200)):
    n = re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9& ]", " ", q.upper())).strip()
    return db.rows("""SELECT county_fips, cause_no, name, case_type, filed_date, order_date, minutes_refs,
                             similarity(name_norm, %(n)s) AS score
                      FROM probate_case WHERE name_norm %% %(n)s OR name_norm LIKE %(pre)s
                      ORDER BY score DESC LIMIT %(lim)s""", {"n": n, "pre": n + "%", "lim": limit})
