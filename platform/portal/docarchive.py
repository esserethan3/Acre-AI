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
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""


def db_path(county: str) -> str:
    return os.path.join(DB_DIR, f"{county}.sqlite")


SCHEMA_VERSION = "2"                                                      # a cache: a file of another version is built again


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
        man = os.path.join(base, "manifest", "files.jsonl")
        n_files = n_pages = n_docs = 0
        if os.path.exists(man) and (force or loaded.get("manifest") != str(os.path.getmtime(man))):
            cur.execute("DELETE FROM files")
            for line in open(man):
                r = json.loads(line)
                ext = os.path.splitext(r["name"])[1].lower()
                fmt = r.get("format") or {".pdf": "pdf", ".tif": "tiff", ".tiff": "tiff", ".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png"}.get(ext, "other")
                cur.execute("INSERT OR REPLACE INTO files VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                            (r["source_id"], r["path"], r["series"], r["name"], fmt, r.get("bytes"), r.get("pages"), r.get("page_error"),
                             r.get("quickxor"), r.get("dup_of"), r.get("vol_from_name"), None))
                n_files += 1
            cur.execute("INSERT OR REPLACE INTO meta VALUES ('manifest', ?)", (str(os.path.getmtime(man)),))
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
                        for t in ("fields", "clauses"):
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
                                                       "index_basis", "tiff_folder", "statement") if d.get(k)}
                            cur.execute("INSERT INTO docs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                        (d["doc_id"], sid, d["kind"], d.get("status"), d.get("title"), pg[0] if pg else None, pg[-1] if pg else None,
                                         len(pg), json.dumps(pg), d.get("boundary_start"), d.get("boundary_end"), d.get("boundary_confidence"),
                                         d.get("ocr_conf"), d.get("text") or "", d.get("extract"), dates[0] if dates else None, dates[-1] if dates else None,
                                         series, path, parties, "; ".join(sorted({e.get("type") or "" for e in idx} - {""})),
                                         json.dumps(d.get("index_ids") or []), json.dumps(extra)))
                            cur.execute("INSERT INTO docs_fts(rowid, title, parties, text) VALUES (last_insert_rowid(), ?, ?, ?)",
                                        (d.get("title") or "", parties, d.get("text") or ""))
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
        cur.execute("INSERT OR REPLACE INTO meta VALUES ('built', ?)", (time.strftime("%Y-%m-%d %H:%M"),))
        c.commit(); c.close()
    return {"files": n_files, "pages": n_pages, "docs": n_docs}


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
        built = (c.execute("SELECT v FROM meta WHERE k='built'").fetchone() or [None])[0]
    finally:
        c.close()
    read = sum(st.values())
    return {"files": f["n"] or 0, "paged_files": f["paged"] or 0, "pages_counted": f["pages"] or 0, "paged_files_unknown_count": f["unknown"] or 0,
            "pages_read": read, "pages_by_status": st, "docs_by_kind": docs, "by_series": by, "built": built,
            "complete": bool(f["n"]) and not f["unknown"] and read >= (f["pages"] or 0),
            "note": "pages_counted leaves out files whose page count is not yet known; while any remain, coverage of the whole delivery is not claimed"}


def search(county: str, q: str = "", series: str | None = None, kind: str | None = None, status: str | None = None,
           date_from: str | None = None, date_to: str | None = None, field: str | None = None, limit: int = 50, offset: int = 0) -> dict:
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
               "WHERE " + " AND ".join((["docs_fts MATCH ?"] if fq else []) + where or ["1=1"]) +
               (" ORDER BY rank" if fq else " ORDER BY d.date_first") + " LIMIT ? OFFSET ?")
        rows = [dict(r) for r in c.execute(sql, ([fq] if fq else []) + args + [limit, offset])]
        pages = []
        if fq:
            pages = [dict(r) for r in c.execute(
                "SELECT p.page_id, p.status, p.label, p.reliability, f.series, f.path, snippet(pages_fts, 0, '[', ']', ' … ', 18) snip "
                "FROM pages_fts JOIN pages p ON p.rowid = pages_fts.rowid JOIN files f ON f.source_id = p.source_id "
                "WHERE pages_fts MATCH ? AND p.status NOT IN ('transcribed') " + ("AND f.series = ? " if series else "") + "LIMIT 25",
                [fq] + ([series] if series else []))]
    finally:
        c.close()
    return {"query": q, "docs": rows, "other_pages": pages, "coverage": coverage(county),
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
        sid = out["source_id"]
        out["neighbours"] = [dict(r) for r in c.execute(
            "SELECT doc_id, title, kind FROM docs WHERE source_id = ? AND doc_id IN (?, ?)",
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
