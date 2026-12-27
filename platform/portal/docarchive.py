"""
archive — a county's whole delivered archive, searchable: every supplied file and page from the
manifest, the page readings (lgs_ocr.py) and the instruments assembled from them (lgs_extract.py),
in one SQLite file with full-text indexes, cad_local/archive/<County>.sqlite (built from the durable
results in data/records/<county>/, so it is a cache: delete it and it is built again).

The search reports what it searched: how many of the delivery's pages have been read and in what
state, so an answer is never presented as the whole archive when part of it is still unread; and a
document is found whether or not it matches any tract.
"""
from __future__ import annotations
import gzip, json, os, re, sqlite3, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DB_DIR = os.path.join(ROOT, "cad_local", "archive")
_LOCK = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (source_id TEXT PRIMARY KEY, path TEXT, series TEXT, name TEXT, format TEXT, bytes INTEGER, pages INTEGER,
    page_error TEXT, quickxor TEXT, dup_of TEXT, vol TEXT, state TEXT);
CREATE TABLE IF NOT EXISTS pages (page_id TEXT PRIMARY KEY, source_id TEXT, pos INTEGER, status TEXT, label TEXT, label_where TEXT,
    mean_conf REAL, words INTEGER, ink REAL, duplicate_of TEXT, rotated INTEGER, w INTEGER, h INTEGER, ocr_w INTEGER, ocr_h INTEGER,
    reliability TEXT, error TEXT, processed TEXT, pipeline TEXT, text TEXT, lines TEXT);
CREATE INDEX IF NOT EXISTS pages_src ON pages(source_id, pos);
CREATE TABLE IF NOT EXISTS docs (doc_id TEXT PRIMARY KEY, source_id TEXT, kind TEXT, status TEXT, title TEXT, first_page TEXT, last_page TEXT,
    n_pages INTEGER, pages TEXT, boundary_start TEXT, boundary_end TEXT, boundary_confidence TEXT, ocr_conf REAL, text TEXT, extract TEXT,
    date_first TEXT, date_last TEXT, series TEXT, path TEXT, parties TEXT, index_types TEXT, index_ids TEXT, extra TEXT);
CREATE INDEX IF NOT EXISTS docs_series ON docs(series);
CREATE INDEX IF NOT EXISTS docs_src ON docs(source_id);
CREATE TABLE IF NOT EXISTS fields (doc_id TEXT, key TEXT, value TEXT, value_iso TEXT, detail TEXT, page_id TEXT, lines TEXT, ocr_conf REAL, rule TEXT, review TEXT);
CREATE INDEX IF NOT EXISTS fields_doc ON fields(doc_id);
CREATE INDEX IF NOT EXISTS fields_key ON fields(key, value);
CREATE TABLE IF NOT EXISTS clauses (doc_id TEXT, type TEXT, text TEXT, detail TEXT, page_id TEXT, lines TEXT, ocr_conf REAL, rule TEXT, review TEXT);
CREATE INDEX IF NOT EXISTS clauses_doc ON clauses(doc_id);
CREATE VIRTUAL TABLE IF NOT EXISTS pages_fts USING fts5(text, content='pages', content_rowid='rowid', tokenize='porter unicode61');
CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(title, parties, text, content='docs', content_rowid='rowid', tokenize='porter unicode61');
CREATE TABLE IF NOT EXISTS doc_index (index_id TEXT, doc_id TEXT);
CREATE INDEX IF NOT EXISTS doc_index_id ON doc_index(index_id);
CREATE INDEX IF NOT EXISTS doc_index_doc ON doc_index(doc_id);
CREATE TABLE IF NOT EXISTS xrefs (from_doc TEXT, to_doc TEXT, to_page_id TEXT, status TEXT, kind TEXT, as_written TEXT, page_id TEXT, lines TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS xrefs_from ON xrefs(from_doc);
CREATE INDEX IF NOT EXISTS xrefs_to ON xrefs(to_doc);
CREATE TABLE IF NOT EXISTS doc_tracts (doc_id TEXT, apn TEXT, status TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS doc_tracts_doc ON doc_tracts(doc_id);
CREATE INDEX IF NOT EXISTS doc_tracts_apn ON doc_tracts(apn);
CREATE TABLE IF NOT EXISTS review (kind TEXT, doc_id TEXT, apn TEXT, page_id TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""


def db_path(county: str) -> str:
    return os.path.join(DB_DIR, f"{county}.sqlite")


SCHEMA_VERSION = "3"                                                      # a cache: a file of another version is built again


def connect(county: str) -> sqlite3.Connection:
    os.makedirs(DB_DIR, exist_ok=True)
    p = db_path(county)
    if os.path.exists(p):
        c = sqlite3.connect(p)
        try:
            v = c.execute("SELECT v FROM meta WHERE k='schema'").fetchone()
        except sqlite3.Error:
            v = None
        c.close()
        if not v or v[0] != SCHEMA_VERSION:
            os.remove(p)
    c = sqlite3.connect(p, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    c.execute("INSERT OR REPLACE INTO meta VALUES ('schema', ?)", (SCHEMA_VERSION,)); c.commit()
    return c


def _records(county: str) -> str:
    return os.path.join(ROOT, "data", "records", county.lower())


def _gz_lines(path: str):
    with gzip.open(path, "rt") as fh:
        for line in fh:
            yield json.loads(line)


def build(county: str, force: bool = False) -> dict:
    """Load the manifest, the page results and the instruments into the county's archive file. Each
    result file is loaded once and again only when it changes."""
    base = _records(county)
    with _LOCK:
        c = connect(county)
        cur = c.cursor()
        loaded = {r["k"]: r["v"] for r in cur.execute("SELECT k, v FROM meta")}
        man = os.path.join(base, "manifest", "files.jsonl"); later_p = os.path.join(base, "manifest", "counted_at_processing.jsonl")
        n_files = n_pages = n_docs = 0
        man_stamp = json.dumps([os.path.getmtime(p) if os.path.exists(p) else None for p in (man, later_p)])
        if os.path.exists(man) and (force or loaded.get("manifest") != man_stamp):
            later = {}                                                       # counts read when a file the manifest had not counted was processed
            if os.path.exists(later_p):
                for line in open(later_p):
                    try:
                        x = json.loads(line); later[x["source_id"]] = x["pages"]
                    except (json.JSONDecodeError, KeyError):
                        pass
            cur.execute("DELETE FROM files")
            for line in open(man):
                r = json.loads(line)
                if r.get("pages") is None and r["source_id"] in later:
                    r["pages"] = later[r["source_id"]]; r["page_error"] = None
                ext = os.path.splitext(r["name"])[1].lower()
                fmt = r.get("format") or {".pdf": "pdf", ".tif": "tiff", ".tiff": "tiff", ".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png"}.get(ext, "other")
                cur.execute("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            (r["source_id"], r["path"], r["series"], r["name"], fmt, r.get("bytes"), r.get("pages"), r.get("page_error"),
                             r.get("quickxor"), r.get("dup_of"), r.get("vol_from_name"), None))
                n_files += 1
            cur.execute("INSERT OR REPLACE INTO meta VALUES ('manifest', ?)", (man_stamp,))
        for kind in ("pages", "docs"):
            d = os.path.join(base, kind)
            if not os.path.isdir(d):
                continue
            for root, _, files in os.walk(d):
                for f in files:
                    if not f.endswith(".jsonl.gz"):
                        continue
                    p = os.path.join(root, f); key = f"{kind}:{os.path.relpath(p, base)}"; stamp = str(os.path.getmtime(p))
                    if not force and loaded.get(key) == stamp:
                        continue
                    sid = f.split(".")[0]
                    if kind == "pages":
                        old = [r[0] for r in cur.execute("SELECT rowid FROM pages WHERE source_id=?", (sid,))]
                        for rid in old:
                            row = cur.execute("SELECT text FROM pages WHERE rowid=?", (rid,)).fetchone()
                            cur.execute("INSERT INTO pages_fts(pages_fts, rowid, text) VALUES('delete', ?, ?)", (rid, row[0] or ""))
                        cur.execute("DELETE FROM pages WHERE source_id=?", (sid,))
                        for r in _gz_lines(p):
                            lab = r.get("printed_label") or {}
                            cur.execute("INSERT INTO pages VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                        (r["page_id"], sid, r["pos"], r["status"], lab.get("label"), lab.get("where"), r.get("mean_conf"), r.get("words"),
                                         r.get("ink"), r.get("duplicate_of"), r.get("rotated"), r.get("w"), r.get("h"), r.get("ocr_w"), r.get("ocr_h"),
                                         r.get("text_reliability"), r.get("error"), r.get("processed"), r.get("pipeline"), (r.get("text") or "\n".join(l[5] for l in r.get("lines") or [])),
                                         json.dumps(r.get("lines") or [])))
                            cur.execute("INSERT INTO pages_fts(rowid, text) VALUES (last_insert_rowid(), ?)", ((r.get("text") or "\n".join(l[5] for l in r.get("lines") or [])),))
                            n_pages += 1
                        cur.execute("UPDATE files SET state='read' WHERE source_id=?", (sid,))
                    else:
                        old = [r[0] for r in cur.execute("SELECT rowid FROM docs WHERE source_id=?", (sid,))]
                        for rid in old:
                            row = cur.execute("SELECT title, parties, text FROM docs WHERE rowid=?", (rid,)).fetchone()
                            cur.execute("INSERT INTO docs_fts(docs_fts, rowid, title, parties, text) VALUES('delete', ?, ?, ?, ?)", (rid, row[0] or "", row[1] or "", row[2] or ""))
                        for t in ("fields", "clauses", "doc_index"):
                            cur.execute(f"DELETE FROM {t} WHERE doc_id IN (SELECT doc_id FROM docs WHERE source_id=?)", (sid,))
                        cur.execute("DELETE FROM docs WHERE source_id=?", (sid,))
                        fr = cur.execute("SELECT series, path FROM files WHERE source_id=?", (sid,)).fetchone()
                        page_lines: dict = {}
                        def span_text(spans: list) -> str:
                            out = []
                            for pid, a, b in spans:
                                if pid not in page_lines:
                                    row = cur.execute("SELECT lines FROM pages WHERE page_id=?", (pid,)).fetchone()
                                    page_lines[pid] = json.loads(row[0] or "[]") if row else []
                                out += [ln[5] for ln in page_lines[pid][a:b + 1]]
                            return "\n".join(out)
                        for d in _gz_lines(p):
                            if "text" not in d and d.get("spans"):                  # the text is kept once, with the pages it is on
                                d["text"] = span_text(d["spans"])
                            dates = sorted(f["value_iso"] for f in d.get("fields", []) if f.get("value_iso"))
                            pg = d.get("pages") or []
                            idx = d.get("index") or []
                            # the parties and kind as the county's index gives them, searchable beside the machine reading
                            parties = "; ".join(sorted({n for e in idx for n in (e.get("grantors") or []) + (e.get("grantees") or [])}
                                                       | {e["index_id"] for e in idx} | {e["inst_no"] for e in idx if e.get("inst_no")}))
                            series, path = (fr[0], fr[1]) if fr else (d.get("tiff_folder", "").split("/")[0] or None, d.get("tiff_folder"))
                            extra = {k: d[k] for k in ("index", "possible_unindexed_starts", "unread_pages", "duplicate_pages", "shares_text_with",
                                                       "index_basis", "tiff_folder", "statement", "sensitive") if d.get(k)}
                            if d.get("sensitive"):
                                d["kind"] = "sensitive"                    # kept and viewable; left out of search
                            cur.execute("INSERT INTO docs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                        (d["doc_id"], sid, d["kind"], d.get("status"), d.get("title"), pg[0] if pg else None, pg[-1] if pg else None,
                                         len(pg), json.dumps(pg), d.get("boundary_start"), d.get("boundary_end"), d.get("boundary_confidence"),
                                         d.get("ocr_conf"), d.get("text") or "", d.get("extract"), dates[0] if dates else None, dates[-1] if dates else None,
                                         series, path, parties, "; ".join(sorted({e.get("type") or "" for e in idx} - {""})),
                                         json.dumps(d.get("index_ids") or []), json.dumps(extra)))
                            cur.execute("INSERT INTO docs_fts(rowid, title, parties, text) VALUES (last_insert_rowid(), ?, ?, ?)",
                                        (d.get("title") or "", parties, d.get("text") or ""))
                            cur.executemany("INSERT INTO doc_index VALUES (?, ?)", [(i, d["doc_id"]) for i in d.get("index_ids") or []])
                            for f in d.get("fields", []):
                                detail = {k: v for k, v in f.items() if k not in ("key", "value", "value_iso", "page_id", "lines", "ocr_conf", "rule", "review")}
                                cur.execute("INSERT INTO fields VALUES (?,?,?,?,?,?,?,?,?,?)",
                                            (d["doc_id"], f["key"], f.get("value"), f.get("value_iso"), json.dumps(detail), f.get("page_id"),
                                             json.dumps(f.get("lines") or []), f.get("ocr_conf"), f.get("rule"), f.get("review")))
                            for cl in d.get("clauses", []):
                                detail = {k: v for k, v in cl.items() if k not in ("type", "text", "page_id", "lines", "ocr_conf", "rule", "review")}
                                cur.execute("INSERT INTO clauses VALUES (?,?,?,?,?,?,?,?,?)",
                                            (d["doc_id"], cl["type"], cl.get("text"), json.dumps(detail), cl.get("page_id"), json.dumps(cl.get("lines") or []),
                                             cl.get("ocr_conf"), cl.get("rule"), cl.get("review")))
                            n_docs += 1
                    cur.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, stamp))
        # a file read whole whose count the manifest has not reached yet: its count is the pages read
        cur.execute("UPDATE files SET pages = (SELECT COUNT(*) FROM pages p WHERE p.source_id = files.source_id), page_error = NULL "
                    "WHERE pages IS NULL AND EXISTS (SELECT 1 FROM pages p WHERE p.source_id = files.source_id)")
        _load_links(cur, base, loaded, force)
        cur.execute("INSERT OR REPLACE INTO meta VALUES ('built', ?)", (time.strftime("%Y-%m-%d %H:%M"),))
        c.commit(); c.close()
    return {"files": n_files, "pages": n_pages, "docs": n_docs}


def _load_links(cur, base: str, loaded: dict, force: bool) -> None:
    """The links between instruments, and to tracts, and the review queue (lgs_links.py), reloaded whole when they change."""
    d = os.path.join(base, "links")
    files = {n: os.path.join(d, n + ".jsonl.gz") for n in ("xrefs", "tracts", "review")}
    stamp = json.dumps([os.path.getmtime(p) if os.path.exists(p) else None for p in files.values()])
    if not force and loaded.get("links") == stamp:
        return
    for t in ("xrefs", "doc_tracts", "review"):
        cur.execute(f"DELETE FROM {t}")
    if os.path.exists(files["xrefs"]):
        cur.executemany("INSERT INTO xrefs VALUES (?,?,?,?,?,?,?,?,?)",
                        [(x["from_doc"], x.get("to_doc"), x.get("to_page_id"), x["status"], x["kind"], x.get("as_written"), x.get("page_id"),
                          json.dumps(x.get("lines") or []), json.dumps({k: x[k] for k in ("cited", "how", "series", "candidates") if k in x}))
                         for x in _gz_lines(files["xrefs"])])
    if os.path.exists(files["tracts"]):
        cur.executemany("INSERT INTO doc_tracts VALUES (?,?,?,?)",
                        [(t["doc_id"], t["apn"], t["status"], json.dumps({k: t.get(k) for k in ("index", "text", "text_lands")})) for t in _gz_lines(files["tracts"])])
    if os.path.exists(files["review"]):
        cur.executemany("INSERT INTO review VALUES (?,?,?,?,?)",
                        [(r["kind"], r.get("doc_id"), r.get("apn"), r.get("page_id"), r.get("detail")) for r in _gz_lines(files["review"])])
    cur.execute("INSERT OR REPLACE INTO meta VALUES ('links', ?)", (stamp,))


def _fts_query(q: str) -> str:
    """The user's words as an FTS5 query: quoted phrases kept, every other word required."""
    phrases = re.findall(r'"([^"]+)"', q)
    rest = re.sub(r'"[^"]+"', " ", q)
    words = [w for w in re.findall(r"[A-Za-z0-9&']+", rest) if len(w) > 1]
    parts = [f'"{p}"' for p in phrases] + [f'"{w}"' for w in words]
    return " AND ".join(parts)


def coverage(county: str) -> dict:
    """Pages supplied and pages read, by state: the frame every answer is given in."""
    c = connect(county)
    try:
        f = c.execute("SELECT COUNT(*) n, SUM(CASE WHEN format IN ('pdf','tiff','jpeg','png') THEN 1 ELSE 0 END) paged, "
                      "SUM(COALESCE(pages,0)) pages, SUM(CASE WHEN pages IS NULL AND format IN ('pdf','tiff','jpeg','png') THEN 1 ELSE 0 END) unknown "
                      "FROM files").fetchone()
        st = {r["status"]: r["n"] for r in c.execute("SELECT status, COUNT(*) n FROM pages GROUP BY status")}
        by = [dict(r) for r in c.execute(
            "SELECT f.series, COUNT(DISTINCT f.source_id) files, SUM(COALESCE(f.pages,0)) pages_supplied, "
            "SUM(CASE WHEN f.pages IS NULL AND f.format IN ('pdf','tiff','jpeg','png') THEN 1 ELSE 0 END) files_unknown_count, "
            "(SELECT COUNT(*) FROM pages p JOIN files g ON g.source_id=p.source_id WHERE g.series=f.series) pages_read "
            "FROM files f GROUP BY f.series ORDER BY f.series")]
        docs = {r["kind"]: r["n"] for r in c.execute("SELECT kind, COUNT(*) n FROM docs GROUP BY kind")}
        decades: dict = {}
        for r in c.execute("SELECT extra, date_first FROM docs WHERE kind = 'instrument'"):
            m = re.search(r'"filed":\s*"\d{1,2}/\d{1,2}/(\d{4})"', r["extra"] or "")
            y, how = (int(m.group(1)), "index") if m else ((int(r["date_first"][:4]), "text") if r["date_first"] else (None, "undated"))
            key = f"{y // 10 * 10}s" if y else "no date read"
            decades.setdefault(key, {"instruments": 0, "dated_by_index": 0, "dated_by_text": 0})
            decades[key]["instruments"] += 1
            if how == "index": decades[key]["dated_by_index"] += 1
            elif how == "text": decades[key]["dated_by_text"] += 1
        built = (c.execute("SELECT v FROM meta WHERE k='built'").fetchone() or [None])[0]
    finally:
        c.close()
    read = sum(st.values())
    return {"files": f["n"] or 0, "paged_files": f["paged"] or 0, "pages_counted": f["pages"] or 0, "paged_files_unknown_count": f["unknown"] or 0,
            "pages_read": read, "pages_by_status": st, "docs_by_kind": docs, "by_series": by, "built": built,
            "instruments_by_decade": dict(sorted(decades.items())),
            "complete": bool(f["n"]) and not f["unknown"] and read >= (f["pages"] or 0),
            "note": "pages_counted leaves out files whose page count is not yet known; while any remain, coverage of the whole delivery is not claimed"}


def search(county: str, q: str = "", series: str | None = None, kind: str | None = None, status: str | None = None,
           date_from: str | None = None, date_to: str | None = None, field: str | None = None, limit: int = 50,
           offset: int = 0, pages: int = 25) -> dict:
    c = connect(county)
    try:
        where, args = [], []
        if series:
            where.append("d.series = ?"); args.append(series)
        if kind:
            where.append("(d.title LIKE ? OR d.kind = ? OR d.index_types LIKE ?)"); args += [f"%{kind}%", kind, f"%{kind}%"]
        if status:
            where.append("(d.status = ? OR d.boundary_confidence = ?)"); args += [status, status]
        if date_from:
            where.append("d.date_last >= ?"); args.append(date_from)
        if date_to:
            where.append("d.date_first <= ?"); args.append(date_to)
        if field:
            k, _, v = field.partition(":")
            where.append("d.doc_id IN (SELECT doc_id FROM fields WHERE key = ? AND value LIKE ?)"); args += [k, f"%{v}%"]
        fq = _fts_query(q) if q else ""
        sql = ("SELECT d.doc_id, d.kind, d.status, d.title, d.first_page, d.last_page, d.n_pages, d.boundary_confidence, d.ocr_conf, d.date_first, d.date_last, "
               "d.series, d.path, d.parties, d.index_types, d.index_ids, " + ("snippet(docs_fts, 2, '[', ']', ' … ', 24) snip " if fq else "substr(d.text, 1, 240) snip ") +
               "FROM docs d " + ("JOIN docs_fts ON docs_fts.rowid = d.rowid " if fq else "") +
               "WHERE " + " AND ".join((["docs_fts MATCH ?"] if fq else []) + where + ["d.kind != 'sensitive'"]) +
               (" ORDER BY rank" if fq else " ORDER BY d.date_first") + " LIMIT ? OFFSET ?")
        rows = [dict(r) for r in c.execute(sql, ([fq] if fq else []) + args + [limit, offset])]
        other = []
        if fq:
            other = [dict(r) for r in c.execute(
                "SELECT p.page_id, p.status, p.label, p.reliability, f.series, f.path, snippet(pages_fts, 0, '[', ']', ' … ', 18) snip "
                "FROM pages_fts JOIN pages p ON p.rowid = pages_fts.rowid JOIN files f ON f.source_id = p.source_id "
                "WHERE pages_fts MATCH ? AND p.status NOT IN ('transcribed') " + ("AND f.series = ? " if series else "")
                + "LIMIT ?", [fq] + ([series] if series else []) + [pages])]
    finally:
        c.close()
    return {"query": q, "docs": rows, "other_pages": other, "coverage": coverage(county),
            "note": "Searched the machine readings of the pages read so far. Pages read as handwriting or drawings are matched on unreliable machine text "
                    "and listed apart; pages not yet read are not searched."}


def doc(county: str, doc_id: str) -> dict | None:
    c = connect(county)
    try:
        d = c.execute("SELECT * FROM docs WHERE doc_id = ?", (doc_id,)).fetchone()
        if d is None:
            return None
        out = dict(d); out["pages"] = json.loads(out["pages"] or "[]"); out["index_ids"] = json.loads(out["index_ids"] or "[]")
        out.update(json.loads(out.pop("extra") or "{}"))
        out["fields"] = [{**dict(r), "detail": json.loads(r["detail"] or "{}"), "lines": json.loads(r["lines"] or "[]")}
                         for r in c.execute("SELECT * FROM fields WHERE doc_id = ?", (doc_id,))]
        out["clauses"] = [{**dict(r), "detail": json.loads(r["detail"] or "{}"), "lines": json.loads(r["lines"] or "[]")}
                          for r in c.execute("SELECT * FROM clauses WHERE doc_id = ?", (doc_id,))]
        out["page_info"] = [page(county, pid, c) for pid in out["pages"]]
        out["tracts"] = [{**dict(r), "detail": json.loads(r["detail"] or "{}")} for r in c.execute(
            "SELECT apn, status, detail FROM doc_tracts WHERE doc_id = ? ORDER BY CASE status WHEN 'corroborated' THEN 0 WHEN 'candidate' THEN 1 "
            "WHEN 'conflict' THEN 2 WHEN 'same_survey_only' THEN 3 ELSE 4 END, apn", (doc_id,))]
        out["cites"] = [{**dict(r), "detail": json.loads(r["detail"] or "{}"), "lines": json.loads(r["lines"] or "[]")} for r in c.execute(
            "SELECT x.*, d.title to_title FROM xrefs x LEFT JOIN docs d ON d.doc_id = x.to_doc WHERE x.from_doc = ?", (doc_id,))]
        out["cited_by"] = [dict(r) for r in c.execute(
            "SELECT x.from_doc, x.as_written, x.page_id, d.title from_title, d.series FROM xrefs x JOIN docs d ON d.doc_id = x.from_doc WHERE x.to_doc = ?", (doc_id,))]
        sid = out["source_id"]
        out["neighbours"] = [dict(r) for r in c.execute(
            "SELECT doc_id, title, kind, index_types FROM docs WHERE source_id = ? AND doc_id IN (?, ?)",
            (sid, f"{sid}:d{int(doc_id.split(':d')[1]) - 1:04d}", f"{sid}:d{int(doc_id.split(':d')[1]) + 1:04d}"))]
    finally:
        c.close()
    return out


def page(county: str, page_id: str, c: sqlite3.Connection | None = None) -> dict | None:
    own = c is None
    c = c or connect(county)
    try:
        r = c.execute("SELECT p.*, f.series, f.path, f.pages total FROM pages p JOIN files f ON f.source_id = p.source_id WHERE p.page_id = ?", (page_id,)).fetchone()
        if r is None:
            sid, _, n = page_id.partition("#p")
            f = c.execute("SELECT * FROM files WHERE source_id = ?", (sid,)).fetchone()
            return {"page_id": page_id, "status": "awaiting processing" if f else "unknown page", "path": f["path"] if f else None,
                    "pos": int(n) if n.isdigit() else None, "series": f["series"] if f else None} if f or not own else None
        out = dict(r); out["lines"] = json.loads(out["lines"] or "[]")
        return out
    finally:
        if own:
            c.close()


def export_doc_csv(county: str, doc_id: str) -> str:
    """One instrument's extracted fields and clauses with their citations, in the runsheet's CSV style."""
    import csv, io
    d = doc(county, doc_id)
    if d is None:
        return ""
    buf = io.StringIO(); w = csv.writer(buf)
    w.writerow(["doc_id", "series", "file", "kind", "key_or_clause", "value_as_written", "normalized", "page_id", "lines", "ocr_conf", "rule", "review"])
    for f in d["fields"]:
        w.writerow([doc_id, d["series"], d["path"], "field", f["key"], f["value"], f.get("value_iso") or "", f["page_id"], json.dumps(f["lines"]), f["ocr_conf"], f["rule"], f["review"]])
    for cl in d["clauses"]:
        w.writerow([doc_id, d["series"], d["path"], "clause", cl["type"], cl["text"], "", cl["page_id"], json.dumps(cl["lines"]), cl["ocr_conf"], cl["rule"], cl["review"]])
    return buf.getvalue()


def tract_docs(county: str, apn: str, keep_extra: bool = False) -> dict:
    """The instruments in the delivered archive linked to one tract, by date, each with how it is linked."""
    c = connect(county)
    try:
        rows = [{**dict(r), "detail": json.loads(r["detail"] or "{}"), "index_ids": json.loads(r["index_ids"] or "[]")} for r in c.execute(
            "SELECT t.status link, t.detail, d.doc_id, d.title, d.kind, d.series, d.path, d.first_page, d.n_pages, d.date_first, d.date_last, "
            "d.index_types, d.index_ids, d.boundary_confidence, d.extra FROM doc_tracts t JOIN docs d ON d.doc_id = t.doc_id WHERE t.apn = ? "
            "ORDER BY COALESCE(d.date_first, '9999'), d.doc_id", (str(apn),))]
    finally:
        c.close()
    for r in rows:                                                       # the filing date the county's index gives, where it gives one
        for e in json.loads(r.get("extra") or "{}").get("index") or []:
            m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(e.get("filed") or ""))
            if m:
                r["date_filed"] = f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"; break
        if not keep_extra:
            r.pop("extra", None)
    rows.sort(key=lambda r: (r.get("date_filed") or r.get("date_first") or "9999", r["doc_id"]))
    return {"apn": str(apn), "docs": rows, "coverage": coverage(county),
            "note": "Instruments read so far that the county's index or the instrument's own text places on this tract; names alone never place one. "
                    "What they state is not a finding of present title."}


LANES = [("Minerals and royalty", re.compile(r"MINERAL|ROYALT", re.I)), ("Leases, assignments, pooling", None), ("Conveyances of the land", None),
         ("Financing", re.compile(r"DEED OF TRUST|\bD\.?/?T\b|MORTGAGE|SECURITY", re.I)), ("Liens and claims", None), ("Releases", None),
         ("Easements and rights of way", None), ("Probate", None), ("Court", None), ("Other", None)]
STATE_CLAUSES = ("reservation", "exception", "royalty", "term", "pooling", "release", "security", "warranty")


def _lane(title: str, index_types: str, clauses: list[dict]) -> str:
    import instruments as I
    text = f"{index_types or ''} {title or ''}"
    cls, chip = I.kind_of(text)
    if re.search(r"\bPOOL|UNIT", text, re.I): return "Leases, assignments, pooling"
    if chip == "Probate": return "Probate"
    if chip == "Releases": return "Releases"
    if chip in ("Leases",): return "Leases, assignments, pooling"
    if chip == "Easements": return "Easements and rights of way"
    if cls == "lien":
        return "Financing" if LANES[3][1].search(text) else "Liens and claims"   # type: ignore[union-attr]
    if cls == "conveyance":
        mineral = LANES[0][1].search(text) or any(c["type"] in ("reservation", "royalty") and re.search(r"mineral|royalt", c.get("text") or "", re.I) for c in clauses)  # type: ignore[union-attr]
        return "Minerals and royalty" if mineral and re.search(r"MINERAL|ROYALT", text, re.I) else "Conveyances of the land"
    if re.search(r"JUDG|CAUSE|DECREE|COURT", text, re.I): return "Court"
    return "Other"


def tract_history(county: str, apn: str) -> dict:
    """The archive instruments placed on a tract, by kind of interest and by date, each with what it states in its own words
    (reservations, exceptions, royalty fractions as written, terms) and where on the page. A machine-built list of what the
    instruments say; not a title opinion, and not the present state of any interest."""
    t = tract_docs(county, apn, keep_extra=True)
    docs = [r for r in t["docs"] if r["link"] in ("corroborated", "candidate", "conflict")]
    c = connect(county)
    try:
        cl: dict = {}
        for r in docs:
            cl[r["doc_id"]] = [{**dict(x), "detail": json.loads(x["detail"] or "{}"), "lines": json.loads(x["lines"] or "[]")} for x in c.execute(
                "SELECT type, text, detail, page_id, lines FROM clauses WHERE doc_id = ?", (r["doc_id"],))]
        filed = {r["doc_id"]: r["value_iso"] for r in c.execute(
            f"SELECT doc_id, MIN(value_iso) value_iso FROM fields WHERE key='date' AND detail LIKE '%\"filed\"%' AND doc_id IN ({','.join('?' * len(docs))}) GROUP BY doc_id",
            [r["doc_id"] for r in docs])} if docs else {}
    finally:
        c.close()
    lanes: dict = {name: [] for name, _ in LANES}
    def index_filed(r: dict) -> str | None:
        for e in json.loads(r.get("extra") or "{}").get("index") or []:
            m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(e.get("filed") or ""))
            if m:
                return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
        return None
    for r in docs:
        cs = cl.get(r["doc_id"], [])
        fi = index_filed(r)
        states = [{"type": x["type"], "text": x["text"][:400], "fractions_as_written": x["detail"].get("fractions_as_written"), "page_id": x["page_id"], "lines": x["lines"]}
                  for x in cs if x["type"] in STATE_CLAUSES][:6]
        lanes[_lane(r.get("title") or "", r.get("index_types") or "", cs)].append({
            "doc_id": r["doc_id"], "title": r.get("title") or r.get("index_types"), "index_types": r.get("index_types"),
            "series": r["series"], "date_filed": fi or filed.get(r["doc_id"]),
            "date_filed_from": "the county's index" if fi else "the instrument's filing stamp" if filed.get(r["doc_id"]) else None,
            "date_first": r.get("date_first"), "link": r["link"], "states": states})
    for v in lanes.values():
        v.sort(key=lambda e: (e["date_filed"] or e["date_first"] or "9999", e["doc_id"]))
    return {"apn": str(apn), "lanes": {k: v for k, v in lanes.items() if v}, "coverage": t["coverage"],
            "note": ("What each instrument states, in its own words, with the page it is on: not a title opinion, and not the present state of any "
                     "interest. Only instruments read so far and placed on the tract by the county's index or their own text are here; a party's name "
                     "alone places nothing.")}


def by_index(county: str, ids: list[str]) -> dict:
    """index entry -> the archive instrument it was located as."""
    c = connect(county)
    try:
        out = {}
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            for r in c.execute(f"SELECT index_id, doc_id FROM doc_index WHERE index_id IN ({','.join('?' * len(chunk))})", chunk):
                out[r["index_id"]] = r["doc_id"]
    finally:
        c.close()
    return out


def review_queue(county: str, kind: str | None = None, limit: int = 100, offset: int = 0) -> dict:
    c = connect(county)
    try:
        counts = {r["kind"]: r["n"] for r in c.execute("SELECT kind, COUNT(*) n FROM review GROUP BY kind")}
        rows = [dict(r) for r in c.execute("SELECT r.*, d.title, d.index_types FROM review r LEFT JOIN docs d "
                                           "ON d.doc_id = r.doc_id " + ("WHERE r.kind = ? " if kind else "") +
                                           "ORDER BY r.kind, r.doc_id LIMIT ? OFFSET ?", ([kind] if kind else []) + [limit, offset])]
    finally:
        c.close()
    return {"counts": counts, "items": rows}


def volumes(county: str) -> list[dict]:
    """Pages supplied and read, by file (a volume, or one page of a folder of page TIFFs gathered by folder), with the dates its instruments state."""
    c = connect(county)
    try:
        rows = [dict(r) for r in c.execute(
            "SELECT f.series, CASE WHEN f.path LIKE '%.tif' AND f.bytes < 2000000 THEN rtrim(f.path, replace(f.path, '/', '')) ELSE f.path END unit, "
            "COUNT(*) files, SUM(COALESCE(f.pages, 0)) pages_counted, SUM(CASE WHEN f.pages IS NULL THEN 1 ELSE 0 END) files_unknown_count, "
            "SUM((SELECT COUNT(*) FROM pages p WHERE p.source_id = f.source_id)) pages_read, "
            "SUM((SELECT COUNT(*) FROM pages p WHERE p.source_id = f.source_id AND p.status IN ('transcribed', 'partial'))) pages_text, "
            "SUM((SELECT COUNT(*) FROM pages p WHERE p.source_id = f.source_id AND p.status IN ('handwriting_unreadable', 'image_mostly'))) pages_not_machine_readable "
            "FROM files f WHERE f.format IN ('pdf', 'tiff', 'jpeg', 'png') GROUP BY f.series, unit ORDER BY f.series, unit")]
        dates = {r["path"]: (r["lo"], r["hi"], r["n"]) for r in c.execute(
            "SELECT path, MIN(date_first) lo, MAX(date_last) hi, COUNT(*) n FROM docs WHERE kind = 'instrument' GROUP BY path")}
    finally:
        c.close()
    for r in rows:
        lo, hi, n = dates.get(r["unit"].rstrip("/"), (None, None, 0))
        r.update({"instruments": n, "dates_stated_from": lo, "dates_stated_to": hi})
    return rows
