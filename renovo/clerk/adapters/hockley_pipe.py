"""Hockley County (48219) clerk delivery: IndexData.txt + Images/.

IndexData.txt is pipe-delimited in "long" form, one line per indexed field:
    DocNum|NumPages|Path|DocID|Book|Volume|Page|RecordDate|DocType|Data Field|Data
with Data Field one of Grantor, Grantee, Doc Dt, Legal Desc, Rel Doc#. DocID is unique per document; DocNum is
the clerk's number (instrument number "194000000587", or book-page "00053-00369" for older records) and can be
shared by two documents on one book page. "Volume" is the series (always OPR); Book is the volume number.

Images: Path is relative to Images/, but
  - the top folder's case differs ("/OPR/1940/3/1/x.tif" is Images/opr/1940/3/1/x.tif), and every segment is
    matched without regard to case;
  - some entries have no top folder ("1940\\3\\16\\x.tif"); those are tried under opr/ and at the top level;
  - some documents are stored a page per file: x_0001.tif, x_0002.tif ... (joined with "|", which the viewer reads).
Legal descriptions are rare in this index (street addresses, "TRACT 3", "SEE EXHIBIT A"); documents are linked
to tracts where one is written, the rest wait for a document-text read.
"""
import collections, csv, datetime, os, re

from ..normalize import parse_legal, parse_lots

NAME = "hockley_pipe"

_dir_cache = {}


def _listing(d):
    """{lowercase name: real name} for a folder (cached)."""
    if d not in _dir_cache:
        try:
            _dir_cache[d] = {n.lower(): n for n in os.listdir(d)}
        except OSError:
            _dir_cache[d] = {}
    return _dir_cache[d]


def _resolve(root, rel):
    """Real relative path for rel (case-insensitive per segment), or None."""
    cur, out = root, []
    for seg in rel.split("/"):
        real = _listing(cur).get(seg.lower())
        if real is None:
            return None
        out.append(real)
        cur = os.path.join(cur, real)
    return "/".join(out)


def find_image(root, path, stats):
    p = (path or "").replace("\\", "/").strip().lstrip("/")
    if not p:
        return None
    tries = [p]
    if re.match(r"\d{4}/", p):            # no top folder: the year folders live under opr/ and at the top
        tries = ["opr/" + p, p]
    for t in tries:
        r = _resolve(root, t)
        if r:
            stats["img_file"] += 1
            return r
        # a page per file: <stem>_0001.tif ...
        folder, name = t.rsplit("/", 1) if "/" in t else ("", t)
        rf = _resolve(root, folder) if folder else ""
        if rf is None:
            continue
        stem = os.path.splitext(name)[0].lower()
        pages = sorted(real for low, real in _listing(os.path.join(root, rf)).items()
                       if re.fullmatch(re.escape(stem) + r"_\d{3,4}\.tif{1,2}", low))
        if pages:
            stats["img_pages"] += 1
            return "|".join((rf + "/" if rf else "") + x for x in pages)
    stats["img_missing"] += 1
    if len(stats["missing_examples"]) < 8:
        stats["missing_examples"].append(path)
    return None


def _iso(s):
    s = (s or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    return None


_REL = re.compile(r"^\s*([A-Z]{2,4})\s+0*(\d{1,5})\s+0*(\d{1,5})\s*$")


def extract(path, ctx, emit):
    cfg = (ctx or {}).get("cfg") or {}
    img_root = cfg.get("image_root") or os.path.join(cfg.get("root", os.path.dirname(path)), "Images")
    # image paths are stored relative to the county root (CLERK_ROOT_48219 = .../hockley): "Images/opr/..."
    pre = os.path.relpath(img_root, cfg["root"]).replace("\\", "/") if cfg.get("root") else ""
    pre = "" if pre in (".", "") else pre
    stats = collections.Counter()
    stats["missing_examples"] = []
    docs = collections.OrderedDict()
    with open(path, newline="", encoding="latin-1") as fh:
        rd = csv.reader(fh, delimiter="|", quoting=csv.QUOTE_NONE)
        head = next(rd)
        for n, row in enumerate(rd, 2):
            if len(row) < 11:
                stats["unparsed"] += 1
                continue
            if len(row) > 11:                      # a "|" inside the data value
                row = row[:10] + ["|".join(row[10:])]
            docnum, npg, ipath, did, book, series, page, rdate, dtype, field, val = [x.strip() for x in row]
            d = docs.get(did)
            if d is None:
                d = docs[did] = dict(docnum=docnum, pages=npg, path=ipath, book=book, series=series or "OPR",
                                     page=page, recorded=rdate, type=dtype, line=n, grantor=[], grantee=[],
                                     legal=[], rel=[], doc_dt=None)
            f = field.upper()
            if not val:
                continue
            if f == "GRANTOR" and val not in d["grantor"]:
                d["grantor"].append(val)
            elif f == "GRANTEE" and val not in d["grantee"]:
                d["grantee"].append(val)
            elif f == "DOC DT":
                d["doc_dt"] = d["doc_dt"] or val
            elif f == "LEGAL DESC" and val not in d["legal"]:
                d["legal"].append(val)
            elif f.startswith("REL DOC"):
                d["rel"].append(val)
    stats["rows"] = n - 1 if docs else 0
    per_num = collections.Counter(d["docnum"] for d in docs.values())
    for did, d in docs.items():
        key = d["docnum"] if per_num[d["docnum"]] == 1 else "%s#%s" % (d["docnum"], did)
        img = find_image(img_root, d["path"], stats)
        if img and pre:
            img = "|".join(pre + "/" + x for x in img.split("|"))
        legal = "; ".join(d["legal"])
        u = legal.upper()
        legs = parse_legal(u) if u else []
        lots = parse_lots(u) if u else []
        refs = []
        for r in d["rel"]:
            m = _REL.match(r.upper())
            if m:
                refs.append((m.group(1), m.group(2), m.group(3)))
        flags = []
        if not img:
            flags.append("no_image")
        if not (legs or lots):
            flags.append("no_legal")
        vol = d["book"].lstrip("0") or None
        pg = d["page"].lstrip("0") or None
        try:
            npages = int(d["pages"])
        except ValueError:
            npages = None
        emit(dict(kind="instrument", series=d["series"].upper() or "OPR", inst_key=key, inst_number=d["docnum"],
                  volume=vol, page=pg, inst_type_raw=d["type"] or "UNKNOWN", recorded_date=_iso(d["recorded"]),
                  instrument_date=_iso(d["doc_dt"]), description=legal[:2000], source_page=d["line"],
                  confidence=1.0, flags=";".join(flags),
                  parties=[["grantor", x] for x in d["grantor"]] + [["grantee", x] for x in d["grantee"]],
                  legals=legs, refs=refs, lots=lots, image_rel=img, pages=npages, related_doc=None))
        stats["docs"] += 1
    ex = stats.pop("missing_examples")
    out = dict(rows=stats.get("rows", 0), unparsed=stats.get("unparsed", 0), skipped=0, examples=ex)
    out.update({k: v for k, v in stats.items() if k not in out})
    print("  hockley: %d documents; images: %d single file, %d page-per-file, %d not found%s" % (
        stats["docs"], stats["img_file"], stats["img_pages"], stats["img_missing"],
        (" e.g. " + ", ".join(ex[:4])) if ex else ""), flush=True)
    return out
