"""Reagan County clerk delivery (E:\\Reagan\\Reagan County Bulk Data, copied Nov 2026): two index formats.

Book series (Oil & Gas 1-329, Deed Record A, B, 1-160, Deed of Trust 1-181, Release 1-29): one tab-separated
index per book, "index Book_Reel 0100.txt", ONE ROW PER PARTY:

    InstrumentNumber InstrumentDate FileDate Book/Reel Page/Frame Account Subdivision Lot Block Unit Track Plus
    MailName Address City State Zip Code Style Name NameType Pages
    19070000000      2/27/1907      6/12/1916 0001     0142       ...                                     Release of Lien  DOE JOHN  Grantee  1

    The instrument number is often only a year placeholder (19070000000), so a document is its book and page.
    "Style" is the document type, cut at 30 characters. The legal columns are empty in this delivery.
    Images: one TIFF per frame, <CODE><book>_<seq>_<page>.tif (OG100_0004_5.tif = book 100, page 5), in a folder
    named after the book, either beside the index (Deed of Trust/50/50/, Release/1/1/) or under the series'
    "... Images" folder (Oil & Gas/Oil & Gas 1-329 Images/100/).

OPR (Sep 1999 - 2026): one folder per period with IndexDocs.txt and IndexParties.txt (quoted CSV) and numbered
volume folders holding <document number>.pdf:

    IndexDocs     "2026-148853", "2/2/2026 12:07:06 PM", "11/1/2025", "Memorandum", 6, , "<return to>", ...
                  number, recorded, instrument date, type, pages, (blank), return-to name and address
    IndexParties  "2026-148853", "Canes Midstream G&P LLC", "Grantor", "", "", "", "", ""

Neither index carries a legal description, so documents load without tract links; those come later from the
pages themselves (OCR of the leases first). Writes the clerk stage tables as gzipped COPY files plus
stage_image and profile.json, like clerk/kofile_xml.py; schema/_clerk_load_rg/load_reagan.sql loads them.

    python -m clerk.reagan_idx reagan --out schema\\_clerk_load_rg      (from the db folder)
"""
import argparse, collections, csv, io, json, os, re, time

from .core import load_config
from .normalize import norm_name, is_entity, classify_type
from .kofile_xml import Tsv

ADAPTER = "reagan_idx"
SERIES = {"Oil & Gas": "OGL", "Deed Record": "DR", "Deed of Trust": "DT", "Release": "RE"}
_DT = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
_IMG = re.compile(r"^([A-Z]{2})([0-9A-Z]+)_(\d+)_(\d+)\.tif$", re.I)
# second style, one multi-page TIFF per document: "19950084064 - 0306_0001.tif" (Oil & Gas 7, ~280-329)
_IMG2 = re.compile(r"^\d+ - [0-9A-Z]+_(\d+)\.tif$", re.I)


def _page(fn):
    m = _IMG.match(fn)
    if m:
        return int(m.group(4))
    m = _IMG2.match(fn)
    return int(m.group(1)) if m else None
_PLACEHOLDER = re.compile(r"^(\d{4})?0{7,}$")


def _iso(s, lo=1790):
    m = _DT.search(s or "")
    if not m:
        return None
    y = int(m.group(3))
    if y < lo or y > 2027 or (y == 1901 and m.group(1) == "1" and m.group(2) == "1"):   # 1/1/1901 = unknown
        return None
    return "%04d-%02d-%02d" % (y, int(m.group(1)), int(m.group(2)))


def _read(path):
    raw = open(path, "rb").read()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _book(s):
    s = (s or "").strip().upper()
    return (s.lstrip("0") or "0") if s.isdigit() else (re.sub(r"^0+(?=[0-9A-Z])", "", s) or s)   # "000A" -> "A"


def image_index(folder):
    """page -> [file names] for one book folder, in frame order."""
    out = collections.defaultdict(list)
    if not os.path.isdir(folder):
        return out
    # some books keep their frames one folder deeper (Oil & Gas 1-329 Images/306/1/OG306_....tif)
    found = []
    for dp, dn, fns in os.walk(folder):
        sub = os.path.relpath(dp, folder).replace("\\", "/")
        found += [((sub + "/") if sub != "." else "") + fn for fn in fns if _page(fn) is not None]
    for rel in sorted(found, key=lambda f: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", os.path.basename(f))]):
        out[_page(os.path.basename(rel))].append(rel)
    return out


def book_series(root, T, prof, fips, keys, types, log):
    for top, code in SERIES.items():
        base = os.path.join(root, top)
        if not os.path.isdir(base):
            continue
        idx_files = []
        for dp, dn, fn in os.walk(base, followlinks=True):
            idx_files += [os.path.join(dp, f) for f in fn if f.lower().startswith("index book_reel") and f.lower().endswith(".txt")]
        img_parent = [os.path.join(base, d) for d in os.listdir(base) if "image" in d.lower()]
        for ip in sorted(idx_files):
            bk_tok = re.search(r"Book_Reel\s+(\S+)\.txt$", os.path.basename(ip), re.I).group(1)
            bk = _book(bk_tok)
            cands = [os.path.join(os.path.dirname(ip), bk)] + [os.path.join(p, bk) for p in img_parent]
            img_dir = next((c for c in cands if os.path.isdir(c)), None)
            pages_idx = image_index(img_dir) if img_dir else {}
            if not img_dir:
                prof["books_without_images"].append("%s %s" % (code, bk))
            rel_img = os.path.relpath(img_dir, root).replace("\\", "/") + "/" if img_dir else ""
            docs = collections.OrderedDict()
            rdr = csv.reader(io.StringIO(_read(ip)), delimiter="\t")
            head = next(rdr, None)
            for r in rdr:
                if len(r) < 20 or not r[0].strip():
                    continue
                num, idate, fdate, rbook, rpage = (x.strip() for x in r[:5])
                style, name, role = r[17].strip(), r[18].strip(), r[19].strip().lower()
                pages = r[20].strip() if len(r) > 20 else ""
                k = (num, idate, fdate, rbook, rpage, style)
                d = docs.setdefault(k, dict(parties=[], pages=pages))
                if name and name.upper() != "VOID" and name not in [x[1] for x in d["parties"]]:
                    d["parties"].append(("grantor" if role.startswith("grantor") else "grantee" if role.startswith("grantee") else "party", name))
                if pages.isdigit() and (not d["pages"].isdigit() or int(pages) > int(d["pages"])):
                    d["pages"] = pages
            for (num, idate, fdate, rbook, rpage, style), d in docs.items():
                prof["rows"] += 1
                if not d["parties"]:
                    prof["void"] += 1
                    continue
                vol, pg = _book(rbook) or bk, (rpage.lstrip("0") or "0") if rpage.isdigit() else rpage or None
                key = "%s-%s" % (vol, pg)
                n = 2
                while (code, key) in keys:
                    key = "%s-%s#%d" % (vol, pg, n); n += 1
                keys.add((code, key))
                typ = re.sub(r"\s+", " ", style.upper()).strip()
                types.add(typ)
                inst_no = None if _PLACEHOLDER.match(num) else num
                rec = _iso(fdate)
                prof["docs"] += 1; prof["series"][code] += 1; prof["types"][typ] += 1; prof["years"][(rec or "????")[:3] + "0s"] += 1
                np_ = int(d["pages"]) if d["pages"].isdigit() and 0 < int(d["pages"]) < 500 else 1
                files = []
                if pg and str(pg).isdigit():
                    for p in range(int(pg), int(pg) + np_):
                        files += pages_idx.get(p, [])
                if not files:
                    prof["no_image"] += 1
                flags = [x for x, ok in (("no_grantor", any(p[0] == "grantor" for p in d["parties"])),
                                         ("no_grantee", any(p[0] == "grantee" for p in d["parties"]))) if not ok]
                T["stage_instrument"].add(fips, code, key, inst_no, vol, pg, typ, rec, _iso(idate), None, ADAPTER,
                                          os.path.relpath(ip, root).replace("\\", "/"), None, 1.0, ";".join(flags))
                for seq, (role, nm) in enumerate(sorted(d["parties"], key=lambda x: x[0] != "grantor"), 1):
                    T["stage_party"].add(fips, code, key, role, seq, nm, norm_name(nm), is_entity(nm))
                if files:
                    T["stage_image"].add(fips, code, key, "|".join(rel_img + f for f in files), np_, None)
            log("  %-3s book %-4s %5d documents  images %s" % (code, bk, len(docs), "yes" if img_dir else "MISSING"))


def opr(root, T, prof, fips, keys, types, log):
    base = os.path.join(root, "OPR")
    if not os.path.isdir(base):
        return
    for period in sorted(os.listdir(base)):
        pd = os.path.join(base, period)
        f_docs, f_par = os.path.join(pd, "IndexDocs.txt"), os.path.join(pd, "IndexParties.txt")
        if not os.path.isfile(f_docs):
            continue
        pdfs = {}
        for v in os.listdir(pd):
            vd = os.path.join(pd, v)
            if os.path.isdir(vd):
                for fn in os.listdir(vd):
                    if fn.lower().endswith(".pdf"):
                        pdfs[os.path.splitext(fn)[0]] = (v, os.path.relpath(os.path.join(vd, fn), root).replace("\\", "/"))
        parties = collections.defaultdict(list)
        if os.path.isfile(f_par):
            for r in csv.reader(io.StringIO(_read(f_par)), skipinitialspace=True):
                if len(r) >= 3 and r[0].strip() and r[1].strip():
                    role = r[2].strip().lower()
                    parties[r[0].strip()].append(("grantor" if role.startswith("grantor") else "grantee" if role.startswith("grantee") else "party", r[1].strip()))
        n = 0
        for r in csv.reader(io.StringIO(_read(f_docs)), skipinitialspace=True):
            if len(r) < 5 or not r[0].strip():
                continue
            num = r[0].strip()
            key = num
            if ("OPR", key) in keys:
                continue                                   # same document listed in two periods
            keys.add(("OPR", key))
            typ = re.sub(r"\s+", " ", r[3].strip().upper())
            types.add(typ)
            rec, idate = _iso(r[1]), _iso(r[2])
            ny = re.match(r"(\d{4})-", num)
            flags = []
            if ny and rec and abs(int(rec[:4]) - int(ny.group(1))) > 1:
                prof["date_vs_number"] += 1
                flags.append("recorded_date_vs_number")
            vol, pdf = pdfs.get(num, (None, None))
            if not pdf:
                prof["no_image"] += 1
            ps = parties.get(num, [])
            for x, ok in (("no_grantor", any(p[0] == "grantor" for p in ps)), ("no_grantee", any(p[0] == "grantee" for p in ps))):
                if not ok: flags.append(x)
            ret = ", ".join(x.strip() for x in r[6:12] if x.strip()) if len(r) > 6 else ""
            T["stage_instrument"].add(fips, "OPR", key, num, vol, None, typ, rec, idate,
                                      ("Return to: " + ret)[:500] if ret else None, ADAPTER,
                                      os.path.relpath(f_docs, root).replace("\\", "/"), None, 1.0, ";".join(flags))
            for seq, (role, nm) in enumerate(sorted(ps, key=lambda x: x[0] != "grantor"), 1):
                T["stage_party"].add(fips, "OPR", key, role, seq, nm, norm_name(nm), is_entity(nm))
            if pdf:
                pages = int(r[4]) if r[4].strip().isdigit() else None
                T["stage_image"].add(fips, "OPR", key, pdf, pages, None)
            n += 1
            prof["docs"] += 1; prof["series"]["OPR"] += 1; prof["types"][typ] += 1; prof["years"][(rec or "????")[:3] + "0s"] += 1
        log("  OPR %-48s %5d documents, %5d PDFs" % (period[:48], n, len(pdfs)))


def run(cfg, out, log=print):
    fips, root = cfg["county_fips"], cfg["root"]
    overrides = {k.upper(): v for k, v in (cfg.get("type_overrides") or {}).items()}
    os.makedirs(out, exist_ok=True)
    T = {k: Tsv(os.path.join(out, k + ".tsv.gz")) for k in
         ("stage_instrument", "stage_party", "stage_legal", "stage_lot", "stage_ref", "stage_type_map", "stage_image")}
    prof = dict(rows=0, docs=0, void=0, no_image=0, date_vs_number=0, books_without_images=[],
                series=collections.Counter(), types=collections.Counter(), years=collections.Counter())
    keys, types, t0 = set(), set(), time.time()
    book_series(root, T, prof, fips, keys, types, log)
    opr(root, T, prof, fips, keys, types, log)
    for raw in sorted(t for t in types if t):
        canon, cat = classify_type(raw, overrides)
        T["stage_type_map"].add(fips, raw, canon, cat)
    for t in T.values():
        t.close()
    prof["seconds"] = round(time.time() - t0)
    prof["out_rows"] = {k: t.n for k, t in T.items()}
    prof["unclassified_types"] = sorted(t for t in types if classify_type(t, overrides)[0] == "UNKNOWN")
    for k in ("series", "types", "years"):
        prof[k] = dict(prof[k].most_common())
    json.dump(prof, open(os.path.join(out, "profile.json"), "w"), indent=1)
    log("%d documents (%s), %d void index entries, %d without image, in %ds -> %s"
        % (prof["docs"], ", ".join("%s %d" % kv for kv in prof["series"].items()), prof["void"], prof["no_image"], prof["seconds"], out))
    return prof


def main():
    ap = argparse.ArgumentParser(prog="python -m clerk.reagan_idx")
    ap.add_argument("county")
    ap.add_argument("--out", required=True)
    ap.add_argument("--root")
    a = ap.parse_args()
    run(load_config(a.county, a.root), a.out)


if __name__ == "__main__":
    main()
