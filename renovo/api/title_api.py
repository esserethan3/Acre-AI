"""Parcel title research: find a property by address, owner or legal description and get its recorded history.

    GET /api/title/search?q=&county=        parcels by street address, owner name, lot/block/subdivision or abstract
    GET /api/title/parcel/{id}              ownership & encumbrance report for one parcel

The report is research, not title insurance or a legal opinion. Town lots reach their documents through
parcel_instrument (schema/051, title/build_links.py); acreage reaches them through the survey tracts under it.
"""
import re
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query

import db

router = APIRouter(prefix="/api/title")

SURFACE_DEEDS = ("WARRANTY_DEED", "DEED", "QUITCLAIM", "GIFT_DEED", "FIDUCIARY_OR_CORRECTION_DEED", "CONVEYANCE",
                 "PATENT", "PARTITION")
LIENS = ("DEED_OF_TRUST", "LIEN_OR_JUDGMENT")
NOT_NEW_LIEN = ("TRANSFL", "AL", "EXTL", "MOD", "UCCT")    # transfers, assignments, extensions and modifications of an existing lien
RELEASES = ("LIEN_RELEASE", "RELEASE")
DOC_COLS = """i.id, i.county_fips, i.series, i.volume, i.page, i.inst_number, i.recorded_date, i.inst_type, i.inst_type_raw,
    i.category, i.description,
    (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantor') AS grantors,
    (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantee') AS grantees"""


def _norm(s):
    s = re.sub(r"[^A-Z0-9& ]+", " ", (s or "").upper().replace(",", " "))
    return re.sub(r"\s+", " ", s).strip()


def owner_names(owner):
    """'DOE, JOHN Q & JANE M' -> ['DOE JOHN Q', 'DOE JANE M']."""
    if not owner:
        return []
    parts = [p.strip() for p in owner.split("&") if p.strip()]
    out, surname = [], None
    for i, p in enumerate(parts):
        if "," in p:
            surname = p.split(",")[0].strip()
            out.append(_norm(p))
        elif surname and i > 0 and len(p.split()) <= 3:
            out.append(_norm(surname + " " + p))
        else:
            out.append(_norm(p))
    return [n for n in dict.fromkeys(out) if len(n) >= 5]


def _tokens(s):
    return {t for t in _norm(s).split() if len(t) > 1 and t not in ("LLC", "INC", "THE", "AND", "TRUST", "ET", "UX", "AL")}


@router.get("/search")
def search(q: str = Query(..., min_length=2), county: str = None, limit: int = Query(40, le=200)):
    q = q.strip()
    qn = _norm(q)
    m_abs = re.match(r"^A[- ]?(\d+)$", qn.replace(" ", "-")) or re.match(r"^A (\d+)$", qn)
    lot = re.match(r"^(?:LOT\s+)?(\d+[A-Z]?)\s+(?:BLK|BLOCK)\s+(\S+)\s+(.+)$", qn)
    params = {"q": "%" + qn + "%", "c": county or None, "lim": limit, "raw": q.upper()}
    # each branch can use its own trigram index (an OR across columns scans the whole table)
    cf = "county_fips = %(c)s AND " if county else ""
    where = ("p.id IN (SELECT id FROM parcel WHERE " + cf + "upper(situs_address) LIKE %(q)s"
             " UNION SELECT id FROM parcel WHERE " + cf + "owner_norm LIKE %(q)s"
             " UNION SELECT id FROM parcel WHERE " + cf + "upper(legal_desc) LIKE %(q)s" +
             (" UNION SELECT id FROM parcel WHERE county_fips = %(c)s AND prop_id = %(raw)s"
              " UNION SELECT id FROM parcel WHERE county_fips = %(c)s AND geo_id = %(raw)s" if county else "") + ")")
    if m_abs:
        params["abs"] = m_abs.group(1)
        where = """EXISTS (SELECT 1 FROM survey_tract t WHERE t.county_fips = p.county_fips AND t.label_num = %(abs)s
                          AND ST_Intersects(t.geom, p.geom))"""
    elif lot:
        from title.lots import sub_key
        k, town = sub_key(lot.group(3))
        params.update(lt=lot.group(1), bk=re.sub(r"[^A-Z0-9]", "", lot.group(2)).lstrip("0"), sk=k)
        where = "EXISTS (SELECT 1 FROM parcel_lot l WHERE l.parcel_id = p.id AND l.lot = %(lt)s AND l.block = %(bk)s AND l.sub_key = %(sk)s)"
    rows = db.rows("""
        SELECT p.id, p.county_fips, c.name AS county_name, p.prop_id, p.owner_name, p.situs_address,
               split_part(replace(p.legal_desc, chr(13), ''), chr(10), 1) AS legal, p.acres, p.market_value,
               (SELECT count(*) FROM parcel_instrument x WHERE x.parcel_id = p.id) AS lot_docs
        FROM parcel p JOIN county c ON c.fips = p.county_fips
        WHERE (%(c)s::text IS NULL OR p.county_fips = %(c)s) AND """ + where + """
        ORDER BY (upper(p.situs_address) LIKE %(q)s) DESC, p.market_value DESC NULLS LAST
        LIMIT %(lim)s""", params)
    for r in rows:
        r["situs_address"] = (r["situs_address"] or "").strip(" ,") or None
    return {"q": q, "parcels": rows}


def _released(lien, docs_by_id, parcel_docs):
    """How a lien was released: by the release that names it (related document / citation), else by a release
    on the same property from the lien holder after the lien. Returns (status, release row or None)."""
    r = db.one("""
        SELECT r.id, r.recorded_date, r.inst_type FROM instrument r
        LEFT JOIN instrument_image m ON m.instrument_id = r.id
        WHERE r.county_fips = %(c)s AND r.category IN ('RELEASE') AND r.id <> %(id)s
          AND ((m.related_doc IS NOT NULL AND (m.related_doc = %(num)s OR m.related_doc = %(vp)s))
               OR EXISTS (SELECT 1 FROM instrument_ref f WHERE f.instrument_id = r.id AND f.ref_instrument_id = %(id)s))
        ORDER BY r.recorded_date LIMIT 1""", {"c": lien["county_fips"], "id": lien["id"], "num": lien["inst_number"],
                                         "vp": "%s-%s" % (lien["volume"], lien["page"]) if lien["volume"] and lien["page"] else "-"})
    if r:
        return "RELEASED", r
    holders = set().union(*[_tokens(n) for n in (lien["grantees"] or "").split(";")]) if lien["grantees"] else set()
    for d in parcel_docs:
        if d["category"] == "RELEASE" and d["recorded_date"] and lien["recorded_date"] and d["recorded_date"] >= lien["recorded_date"]:
            if holders and holders & _tokens(d["grantors"] or ""):
                return "PROBABLY_RELEASED", d
    # the borrower later sold the property: a purchase-money or home loan is normally paid off at that closing
    borrowers = set().union(*[_tokens(n) for n in (lien["grantors"] or "").split(";")]) if lien["grantors"] else set()
    for d in parcel_docs:
        if d["inst_type"] in SURFACE_DEEDS and d["recorded_date"] and lien["recorded_date"] and d["recorded_date"] > lien["recorded_date"]:
            if borrowers and len(borrowers & _tokens(d["grantors"] or "")) >= min(2, len(borrowers)):
                return "SOLD_SINCE_NO_RELEASE", d
    return "NO_RELEASE_FOUND", None


_INDEX_START = {}


@router.get("/parcel/{parcel_id}")
def parcel_report(parcel_id: int):
    p = db.one("""SELECT p.id, p.county_fips, c.name AS county_name, p.prop_id, p.geo_id, p.owner_name, p.mail_address,
                         p.situs_address, p.legal_desc, p.acres, p.market_value, p.land_value, p.imp_value, p.tax_year,
                         ST_Y(ST_PointOnSurface(p.geom)) AS lat, ST_X(ST_PointOnSurface(p.geom)) AS lon
                  FROM parcel p JOIN county c ON c.fips = p.county_fips WHERE p.id = %s""", (parcel_id,))
    if not p:
        raise HTTPException(404, "no such parcel")
    lots = db.rows("SELECT lot, block, subdivision, sub_key, town FROM parcel_lot WHERE parcel_id = %s ORDER BY block, lot::text", (parcel_id,))
    tracts = []
    if lots:
        docs = db.rows("SELECT " + DOC_COLS + """, x.lot, x.block FROM parcel_instrument x JOIN instrument i ON i.id = x.instrument_id
                          WHERE x.parcel_id = %s ORDER BY i.recorded_date, i.id""", (parcel_id,))
        basis = "lot"
    else:
        tracts = db.rows("""
            SELECT t.id, t.abstract_label, t.survey_name, t.block, t.section,
                   round((100 * ST_Area(ST_Intersection(t.geom, p.geom)) / NULLIF(ST_Area(p.geom), 0))::numeric, 1) AS pct_of_parcel
            FROM parcel p JOIN survey_tract t ON t.county_fips = p.county_fips AND ST_Intersects(t.geom, p.geom)
            WHERE p.id = %s ORDER BY 6 DESC NULLS LAST""", (parcel_id,))
        tracts = [t for t in tracts if (t["pct_of_parcel"] or 0) >= 1] or tracts[:1]
        docs = db.rows("SELECT DISTINCT ON (i.recorded_date, i.id) " + DOC_COLS + """ FROM instrument i
                          JOIN instrument_legal l ON l.instrument_id = i.id
                          WHERE l.tract_id = ANY(%s) ORDER BY i.recorded_date, i.id LIMIT 3000""",
                       ([t["id"] for t in tracts],))
        basis = "survey tract"
    names = owner_names(p["owner_name"])
    owner_tok = set().union(*[_tokens(n) for n in names]) if names else set()
    for d in docs:
        d["image"] = bool(db.one("SELECT 1 AS x FROM instrument_image WHERE instrument_id = %s", (d["id"],))) or None
    deeds = [d for d in docs if d["inst_type"] in SURFACE_DEEDS]
    vesting = None
    for d in reversed(deeds):
        if owner_tok and len(owner_tok & _tokens(d["grantees"] or "")) >= min(2, len(owner_tok)):
            vesting = dict(d, matches_owner=True)
            break
    if not vesting and deeds:
        vesting = dict(deeds[-1], matches_owner=False)
    liens = []
    for d in docs:
        vendors_lien = bool(re.match(r"^(WDVL|WD ?W/ ?VL|WD VL|WARR.*VEND|DEED W/ ?VL|VL)", (d["inst_type_raw"] or "").upper()))
        if (d["inst_type"] in LIENS and d["inst_type_raw"] not in NOT_NEW_LIEN) or vendors_lien:
            if vendors_lien:
                d = dict(d, lien_note="Vendor's lien retained in the deed")
            # a vendor's lien is held by the grantor (or the lender it was assigned to) against the grantee
            probe = dict(d, grantors=d["grantees"], grantees=d["grantors"]) if vendors_lien else d
            st, rel = _released(probe, None, [x for x in docs if x["id"] != d["id"]])
            age = (date.today() - d["recorded_date"]).days // 365 if d["recorded_date"] else None
            liens.append(dict(d, status=st, release=rel and {"id": rel["id"], "recorded_date": rel["recorded_date"]}, age_years=age))
    # liens and judgments indexed against the current owner's name anywhere in the county (not tied to the lot)
    by_name = []
    if names:
        by_name = db.rows("SELECT DISTINCT ON (i.id) " + DOC_COLS + """ FROM instrument i JOIN instrument_party x ON x.instrument_id = i.id
                             WHERE i.county_fips = %(c)s AND x.name_norm = ANY(%(n)s) AND x.role = 'grantee'
                               AND (i.inst_type = 'LIEN_OR_JUDGMENT' OR i.inst_type_raw IN ('LP', 'AJ', 'FTL', 'STL', 'CSL', 'LIEN', 'ML'))
                             ORDER BY i.id, i.recorded_date""", {"c": p["county_fips"], "n": names})
        by_name = [b for b in by_name if b["id"] not in {d["id"] for d in docs}]
        for b in by_name:
            st, rel = _released(b, None, [])
            b["status"] = st
    easements = [d for d in docs if d["category"] == "SURFACE"]
    minerals = [d for d in docs if d["inst_type"] in ("MINERAL_ROYALTY_DEED", "OIL_GAS_LEASE", "MEMO_OIL_GAS_LEASE")]
    open_liens = [l for l in liens if l["status"] == "NO_RELEASE_FOUND"]
    flags = []
    if vesting and not vesting["matches_owner"]:
        flags.append("The latest deed of record does not name the current appraisal-roll owner; the vesting deed may be "
                     "unrecorded, recorded under another legal description, or the owner's name differs.")
    if open_liens:
        flags.append("%d lien(s) with no release found and no later sale; recent ones are likely live." % len(open_liens))
    sold = [l for l in liens if l["status"] == "SOLD_SINCE_NO_RELEASE"]
    if sold:
        flags.append("%d older lien(s) have no recorded release but the borrower later sold the property (usually paid at "
                     "closing); a title company would still want the release." % len(sold))
    if [b for b in by_name if b["status"] == "NO_RELEASE_FOUND"]:
        flags.append("Judgment or lien records are indexed against the owner's name; check that they are the same person.")
    if minerals:
        flags.append("Mineral conveyances or oil and gas leases are recorded on this land; minerals may be severed from the surface.")
    if not docs:
        flags.append("No recorded documents are linked to this parcel yet.")
    if p["county_fips"] not in _INDEX_START:
        _INDEX_START[p["county_fips"]] = db.one("""SELECT percentile_disc(0.01) WITHIN GROUP (ORDER BY recorded_date) AS d
                                                   FROM instrument WHERE county_fips = %s AND recorded_date IS NOT NULL""",
                                                (p["county_fips"],))
    first = _INDEX_START[p["county_fips"]]
    if first and first["d"] and first["d"].year > 1979:
        flags.append("%s County's typed clerk index starts in %d; deeds and liens recorded before then are not in this "
                     "report (search Old records for the lot)." % (p["county_name"], first["d"].year))
    return {"parcel": p, "basis": basis, "lots": lots, "tracts": tracts, "owner_names": names,
            "vesting": vesting, "chain": deeds, "liens": liens, "owner_name_liens": by_name, "easements": easements,
            "minerals_count": len(minerals), "documents": docs, "flags": flags,
            "disclaimer": "Research summary from county records. Not title insurance, a title commitment or a legal opinion."}


# ------------------------------------------------------------------ chain of title
CHAIN_TYPES = SURFACE_DEEDS + ("MINERAL_ROYALTY_DEED", "AFFIDAVIT_OF_HEIRSHIP", "PROBATE_RECORD", "FORECLOSURE")
_GENERIC = {"ESTATE", "EST", "DECD", "DECEASED", "TRUSTEE", "TR", "ET", "AL", "UX", "VIR", "INDIV", "EXEC", "EXECUTOR", "ADMR",
            "INC", "LLC", "CO", "CORP", "LTD", "LP", "THE", "OF", "AND", "MRS", "MR", "JR", "SR", "IN", "RE", "PUBLIC", "COUNTY",
            "TEXAS", "STATE", "BANK", "NATIONAL", "FIRST", "COMPANY", "TRUST"}


_ABBR = [(r"\bT\s*&\s*P\b", "TEXAS PACIFIC"), (r"\bT\s*P\s*RY\b", "TEXAS PACIFIC RY"), (r"\bG\s*C\s*&\s*S\s*F\b", "GULF COLORADO SANTA FE"),
         (r"\bH\s*&\s*T\s*C\b", "HOUSTON TEXAS CENTRAL"), (r"\bH\s*&\s*G\s*N\b", "HOUSTON GREAT NORTHERN")]


def _ntok(s):
    import re as _re
    for pat, rep in _ABBR:
        s = _re.sub(pat, rep, s, flags=_re.I)
    return {t for t in _tokens(s) if t not in _GENERIC and len(t) > 2}


def build_chain(docs, patent=None):
    """docs: instruments on the land (DOC_COLS + inst_type), any order. Returns steps in date order, each linked to the
    earlier step whose grantee matches its grantor (surname tokens), with gaps where no earlier holder is on record.
    Surface and mineral conveyances form separate chains; heirship/probate pass title by death."""
    steps = []
    if patent:
        steps.append({"id": None, "recorded_date": patent.get("patent_date"), "inst_type": "PATENT", "inst_type_raw": "GLO patent",
                      "grantors": "State of Texas", "grantees": patent.get("patentee") or patent.get("original_grantee"),
                      "estate": "all", "link_from": None, "gap": False, "source": "GLO"})
    for d in sorted([d for d in docs if d["inst_type"] in CHAIN_TYPES], key=lambda x: (x["recorded_date"] or date.min, x["id"])):
        estate = "minerals" if d["inst_type"] == "MINERAL_ROYALTY_DEED" else "all"
        gtok = _ntok(d["grantors"] or "")
        if d["inst_type"] in ("AFFIDAVIT_OF_HEIRSHIP", "PROBATE_RECORD"):
            gtok = gtok or _ntok(d["grantees"] or "")
        link = None
        for prev in reversed(steps):
            if prev["estate"] not in ("all", estate):
                continue
            if gtok and gtok & _ntok(prev["grantees"] or ""):
                link = prev
                break
        first_after_root = not any(s["id"] for s in steps)
        is_root = d["inst_type"] == "PATENT" or "STATE OF TEXAS" in (d["grantors"] or "").upper()
        if is_root:  # clerk copy of a patent / state grant: a root, never a gap
            link = next((s for s in steps if s["id"] is None), link)
        steps.append(dict(d, estate=estate, link_from=link and (link["id"] or "patent"),
                          gap=link is None and not is_root and not (first_after_root and not patent), source="clerk"))
    # who holds now: grantees of steps that no later step conveys out of
    holders = []
    for i, s in enumerate(steps):
        later = [t for t in steps[i + 1:] if t["link_from"] == (s["id"] or "patent")]
        if not later and s["estate"] == "all":
            holders.append({"id": s["id"], "recorded_date": s["recorded_date"], "grantees": s["grantees"]})
    holders.sort(key=lambda h: h["recorded_date"] or date.min, reverse=True)
    return steps, holders[:40]


_CITE_SER = r"(DR|DT|OPR|OGL|MISC|ASGN|REL|LIEN|PM)"
_VOLS = {}


def _vol_ok(county, series, volume):
    k = (county, series, volume)
    if k not in _VOLS:
        _VOLS[k] = bool(db.one("""SELECT 1 AS x FROM clerk_volume WHERE county_fips = %s AND series = %s AND volume = %s
                                  AND source_file_id IS NOT NULL""", k))
    return _VOLS[k]


def _cite(county, ser, vol, pg, to=None, label=None):
    pg, to = int(pg), int(to) if to else None
    if to and to < pg:                      # "359-72" style short range
        to = int(str(pg)[:len(str(pg)) - len(str(to))] + str(to))
    n = min((to - pg + 1) if to else 3, 12)
    c = {"label": label or "%s %s/%s%s" % (ser, vol, pg, "-%d" % to if to else ""), "series": ser, "volume": vol, "page": pg,
         "page_to": to, "scan": None, "instrument": None, "index": None}
    if _vol_ok(county, ser, vol):
        c["scan"] = "/api/records/book.pdf?" + "series=%s&volume=%s&page=%d&count=%d&county=%s" % (ser, vol, pg, n, county)
    ins = db.one("""SELECT i.id, i.inst_type_raw, i.recorded_date,
                      (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantor') AS grantors,
                      (SELECT string_agg(p.name_raw, '; ' ORDER BY p.seq) FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantee') AS grantees
                    FROM instrument i WHERE i.county_fips = %s AND i.series = %s AND i.volume = %s AND i.page = %s
                    ORDER BY i.id LIMIT 1""", (county, ser, vol, str(pg)))
    if ins:
        c["instrument"] = ins
    if db.one("SELECT to_regclass('idx_cite') AS r")["r"]:
        # the index line for this record, or for the instrument that starts a few pages earlier (a will at 514 runs to 519)
        ix = db.one("""SELECT rel_path, pdf_page, grantor, grantee, kind, file_date, page FROM idx_cite
                       WHERE series = %s AND volume = %s AND page ~ '^[0-9]+$' AND page::int BETWEEN %s AND %s
                       ORDER BY page::int DESC LIMIT 1""", (ser, vol, pg - 6, pg))
        if ix:
            ix["url"] = "/api/app/indexbooks/page.pdf?rel_path=%s&page=%d&count=1" % (quote(ix["rel_path"]), ix["pdf_page"])
            ix["book"] = ix["rel_path"].split("/")[-1].rsplit(".", 1)[0]
            c["index"] = ix
    return c


def cites(reference, county="48317"):
    """Turn a requirement's citation text into openable pages: the volume scan, the indexed instrument, and the
    handwritten index page that lists it. 'DR 5/442, 5/447, 471' carries the series and volume forward."""
    out, ref = [], reference or ""
    m = re.search(r"probate causes?\s+([\d,\s and]+)", ref, re.I)
    if m and db.one("SELECT to_regclass('probate_case') AS r")["r"]:
        for cause in re.findall(r"\d+", m.group(1)):
            pc = db.one("SELECT name, minutes_refs FROM probate_case WHERE county_fips = %s AND cause_no = %s", (county, cause))
            for part in re.split(r";", (pc or {}).get("minutes_refs") or ""):
                mm = re.match(r"\s*(\d+)-([\d,\s]+)", part)
                if mm:
                    for pg in re.findall(r"\d+", mm.group(2)):
                        out.append(_cite(county, "PM", mm.group(1), pg, None, "Cause %s · PM %s/%s" % (cause, mm.group(1), pg)))
    ser = vol = None
    for tok in re.finditer(_CITE_SER + r"\s+(\d+)/(\d+)(?:-(\d+))?|(?<![\w/])(\d+)/(\d+)(?:-(\d+))?|(?<=,\s)(\d+)(?:-(\d+))?(?=[,;\s(]|$)", ref):
        g = tok.groups()
        if g[0]:
            ser, vol = g[0], g[1]; out.append(_cite(county, ser, vol, g[2], g[3]))
        elif g[4] and ser:
            vol = g[4]; out.append(_cite(county, ser, vol, g[5], g[6]))
        elif g[7] and ser and vol:
            out.append(_cite(county, ser, vol, g[7], g[8]))
    return out


def _req_rows(tract_id):
    cols = "req_no, at_date, chain_point, estate, item, reference, holder, next_step, est_cost, status, updated"
    if db.one("SELECT 1 AS x FROM information_schema.columns WHERE table_name = 'title_requirement' AND column_name = 'url'"):
        cols += ", url"
    rows = db.rows("SELECT " + cols + " FROM title_requirement WHERE tract_id = %s ORDER BY at_date NULLS FIRST, req_no", (tract_id,))
    for r in rows:
        r["cites"] = cites(r["reference"])
    return rows


@router.get("/chain")
def chain(tract_id: int = None, parcel_id: int = None):
    if not tract_id and not parcel_id:
        raise HTTPException(400, "tract_id or parcel_id")
    patent, label = None, None
    if parcel_id:
        rep = parcel_report(parcel_id)
        docs = rep["documents"]
        label = (rep["parcel"]["situs_address"] or "").strip(" ,") or "Parcel %s" % parcel_id
        if rep["tracts"]:
            tract_id = rep["tracts"][0]["id"]
    else:
        docs = db.rows("SELECT DISTINCT ON (i.id) " + DOC_COLS + """ FROM instrument i JOIN instrument_legal l ON l.instrument_id = i.id
                          WHERE l.tract_id = %s ORDER BY i.id""", (tract_id,))
    if tract_id:
        t = db.one("SELECT county_fips, label_num, abstract_label FROM survey_tract WHERE id = %s", (tract_id,))
        label = label or (t and t["abstract_label"])
        if t and db.one("SELECT to_regclass('glo_land_grant') AS r")["r"]:
            patent = db.one("""SELECT patentee, original_grantee, patent_date, patent_number, patent_volume FROM glo_land_grant
                               WHERE county_fips = %s AND abstract_no = %s""", (t["county_fips"], t["label_num"]))
    steps, holders = build_chain(docs, patent)
    gaps = [s for s in steps if s["gap"]]
    summary = None
    if tract_id and db.one("SELECT to_regclass('chain_gap') AS r")["r"]:
        # gap classes from the county-wide sweep (055_tract_chain.sql): did the grantor take title by a deed we hold
        # whose land is not tied to this tract (source found), or is there no earlier deed to them anywhere (no record)?
        kinds = {r["instrument_id"]: r for r in db.rows("""SELECT g.instrument_id, g.kind, g.source_instrument_id, i.recorded_date AS src_date,
                     i.series AS src_series, i.volume AS src_volume, i.page AS src_page, i.inst_type_raw AS src_type,
                     (SELECT string_agg(p.name_raw, '; ') FROM instrument_party p WHERE p.instrument_id = i.id AND p.role = 'grantor') AS src_grantors
                   FROM chain_gap g LEFT JOIN instrument i ON i.id = g.source_instrument_id WHERE g.tract_id = %s""", (tract_id,))}
        for s in gaps:
            k = kinds.get(s.get("id"))
            if k:
                s["gap_kind"] = "source_found" if k["kind"].startswith("FOUND") else "no_record"
                if k["source_instrument_id"]:
                    s["source"] = {"id": k["source_instrument_id"], "recorded_date": k["src_date"], "series": k["src_series"],
                                   "volume": k["src_volume"], "page": k["src_page"], "type": k["src_type"], "grantors": k["src_grantors"]}
        summary = db.one("SELECT * FROM tract_chain WHERE tract_id = %s", (tract_id,))
    requirements = []
    if tract_id and db.one("SELECT to_regclass('title_requirement') AS r")["r"]:
        requirements = _req_rows(tract_id)
    years = sorted(s["recorded_date"].year for s in steps if s.get("recorded_date"))
    return {"label": label, "tract_id": tract_id, "parcel_id": parcel_id, "patent": patent, "steps": steps, "holders": holders,
            "requirements": requirements,
            "gaps": len(gaps), "gaps_no_record": sum(1 for s in gaps if s.get("gap_kind") == "no_record"),
            "gaps_source_found": sum(1 for s in gaps if s.get("gap_kind") == "source_found"), "summary": summary,
            "span": [years[0], years[-1]] if years else None,
            "note": "Chain built by matching each grantor to an earlier grantee on the same land. A gap means the grantor's "
                    "acquisition is not on record here (unindexed years, a different legal description, or a name variant)."}


@router.get("/requirements")
def requirements(tract_id: int):
    """Open title requirements (missing documents + how to get them) and the chain-sweep summary for one tract."""
    reqs, summary = [], None
    if db.one("SELECT to_regclass('title_requirement') AS r")["r"]:
        reqs = _req_rows(tract_id)
    if db.one("SELECT to_regclass('tract_chain') AS r")["r"]:
        summary = db.one("SELECT * FROM tract_chain WHERE tract_id = %s", (tract_id,))
    return {"tract_id": tract_id, "requirements": reqs, "open": sum(1 for r in reqs if r["status"] != "Resolved"), "summary": summary}


@router.get("/chain/package.pdf")
def chain_package_pdf(tract_id: int = None, parcel_id: int = None, save: bool = False):
    """Every document linked in the chain as one PDF, led by what is missing and how to complete it.
    save=1 writes it to db/exports/title/ on this machine instead of sending it (for assembling reports)."""
    from fastapi.responses import Response
    import chain_package, os
    d = chain(tract_id=tract_id, parcel_id=parcel_id)
    data, name = chain_package.build(d)
    if save:
        out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exports", "title")
        os.makedirs(out, exist_ok=True)
        open(os.path.join(out, name), "wb").write(data)
        return {"saved": os.path.join("exports", "title", name), "bytes": len(data)}
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="%s"' % name})
