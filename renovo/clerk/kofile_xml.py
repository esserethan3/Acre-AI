"""Clerk deliveries with one XML index file per recorded document (Glasscock, Nov 2026).

Each document is <Number>.xml beside its images:

    <Document Number="2017-1406" RecordDateTime="5/4/2017 10:13:10 AM" Type="AMENDMENT" Pages="5"
              BookType="Official Public Records" Book="347" Page="24" DocumentDate="3/10/2017" Notes="...">
      <Party Name="DOE JOHN EST" Type="1" Sort="1" />            Type 1 = grantor, 2 = grantee
      <Legal Block="35" Custom1="T-4-S" Custom2="18" SurveyName="T &amp; P RY CO" AbstractNumber=""
             Section="" Subdivision="" Lot="" Description="" Notes="EXHIBIT NOT ATTACHED" />
      <RelatedDocument Number="2016-1574" Book="" Page="" />
      <Image Filename="2017-1406-0001.tif" Page="1" /> ...
    </Document>

Two layouts on the same drive:
    flat       <root>/<Number>.xml with one TIFF per page (<Number>-0001.tif ...): the converted back file
    Recording  <root>/Recording/<YYYY>/<Mon>/<DD>/<Number>.xml with one multi-page <Number>.tif

Writes the clerk stage tables as gzipped COPY files (text format) plus stage_image, a profile of what the
XML holds, and nothing else; schema/_clerk_load_<x>/load_<county>.sql loads them through the query runner.

    python -m clerk.kofile_xml glasscock --out schema\\_clerk_load_gc      (from the db folder)
"""
import argparse, collections, gzip, json, os, re, sys, time
import xml.etree.ElementTree as ET

from .core import load_config
from .normalize import norm_name, is_entity, classify_type, parse_refs
from .adapters.doc_csv_index import legals as text_legals, _expand, _lots, _twp

ADAPTER = "kofile_xml"
_DT = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
_BOOK = re.compile(r"^\s*([A-Z]*)\s*0*(\d+)\s*$")
_ALIQ = re.compile(r"\b(?:[NSEW]{1,2}/[248])(?:\s+(?:OF\s+)?(?:[NSEW]{1,2}/[248]))*\b")
_ACRES = re.compile(r"(\d{1,5}(?:\.\d+)?)\s*(?:AC|ACS|ACRES)\b")
_BOILER = re.compile(r"\*\*[^*]*converted[^*]*\*\*", re.I)


def _iso(s):
    m = _DT.search(s or "")
    return "%s-%02d-%02d" % (m.group(3), int(m.group(1)), int(m.group(2))) if m else None


def _survey(s):
    u = re.sub(r"\s+", " ", (s or "").upper()).strip(" ,.")
    if not u:
        return None
    k = u.replace(" ", "")
    if k.startswith(("T&P", "TP&", "T&PRY", "T&PRR")): return "T&P RR CO"
    if k.startswith(("H&TC",)): return "H&TC RR CO"
    if k.startswith(("G&MMB", "GMMB")): return "G&MMB&A"
    if k in ("PSL", "PUBLICSCHOOLLAND", "PUBLICSCHOOLLANDS"): return "PSL"
    if k.startswith(("UL", "UNIVERSITY")): return "UL"
    return u


class Tsv:
    """COPY text-format writer: tab separated, \\N for null, backslash escapes."""
    def __init__(self, path):
        self.fh = gzip.open(path, "wt", encoding="utf8", newline="\n", compresslevel=5)
        self.n = 0

    @staticmethod
    def _v(x):
        if x is None: return r"\N"
        if x is True: return "t"
        if x is False: return "f"
        return str(x).replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")

    def add(self, *row):
        self.fh.write("\t".join(self._v(x) for x in row) + "\n")
        self.n += 1

    def close(self):
        self.fh.close()


def legal_rows(lg, prof):
    """Survey legals and lots from one <Legal> element."""
    a = {k: (v or "").strip() for k, v in lg.attrib.items()}
    for k, v in a.items():
        if v and k not in ("LegalMatrix", "Page"): prof["legal_attr"][k] += 1
    sub, lot = a.get("Subdivision", ""), a.get("Lot", "")
    blk = a.get("Block", "").upper().replace("-", "").strip() or None
    text = " ".join(x for x in (a.get("Description"), a.get("Notes")) if x)
    if sub and lot:
        return [], _lots(lot, a.get("Block") or None, sub)
    sec = a.get("Section") or a.get("Custom2") or ""
    twp = _twp(a.get("Township") or a.get("Custom1"))
    ab = re.sub(r"\D", "", a.get("AbstractNumber", "")).lstrip("0") or None
    survey = _survey(a.get("SurveyName"))
    aliq = " ".join(_ALIQ.findall(text.upper())) or None
    am = _ACRES.search(text.upper())
    ac = float(am.group(1)) if am and float(am.group(1)) < 100000 else None
    secs = _expand(sec)
    rows = []
    if secs or ab:
        rows = [dict(aliquot=aliq, section=s, block=blk, township=twp, survey=survey,
                     abstract=ab if len(secs) <= 1 else None, acres=ac if len(secs) <= 1 else None) for s in (secs or [None])]
    elif text:
        rows = text_legals(text)
        for r in rows:
            r["survey"] = r.get("survey") or survey
            r["block"] = r.get("block") or blk
            r["township"] = r.get("township") or twp
    return rows, []


def run(cfg, out, limit=None, log=print):
    fips = cfg["county_fips"]
    root = cfg["root"]
    overrides = {k.upper(): v for k, v in (cfg.get("type_overrides") or {}).items()}
    os.makedirs(out, exist_ok=True)
    T = {k: Tsv(os.path.join(out, k + ".tsv.gz")) for k in
         ("stage_instrument", "stage_party", "stage_legal", "stage_lot", "stage_ref", "stage_type_map", "stage_image")}
    prof = dict(types=collections.Counter(), depts=collections.Counter(), booktypes=collections.Counter(),
                series=collections.Counter(), legal_attr=collections.Counter(), years=collections.Counter(),
                no_image=0, bad_xml=0, docs=0, legals=0, lots=0, examples=[])
    types, seen = set(), set()
    t0 = time.time()
    dirs = [root] + sorted(os.path.join(dp) for dp, dn, fn in os.walk(os.path.join(root, "Recording")) if not dn)
    for d in dirs:
        names = os.listdir(d)
        have = set(n.lower() for n in names)
        rel_dir = os.path.relpath(d, root).replace("\\", "/")
        rel_dir = "" if rel_dir == "." else rel_dir + "/"
        for fn in sorted(n for n in names if n.lower().endswith(".xml")):
            if limit and prof["docs"] >= limit:
                break
            try:
                raw = open(os.path.join(d, fn), "rb").read()
                doc = ET.fromstring(raw.lstrip(b"\xef\xbb\xbf"))
            except Exception as e:
                prof["bad_xml"] += 1
                if len(prof["examples"]) < 20: prof["examples"].append("bad xml %s%s: %s" % (rel_dir, fn, e))
                continue
            A = doc.attrib
            num = (A.get("Number") or os.path.splitext(fn)[0]).strip()
            typ = re.sub(r"\s+", " ", (A.get("Type") or "").strip().upper())
            book = (A.get("Book") or "").strip().upper()
            m = _BOOK.match(book)
            series, vol = ((m.group(1) or "OPR"), m.group(2)) if m else ("OPR", None)
            pg = re.sub(r"\D", "", A.get("Page") or "").lstrip("0") or None
            key = num
            if (series, key) in seen:
                key = "%s|%s" % (num, rel_dir.rstrip("/"))
            seen.add((series, key))
            rec = _iso(A.get("RecordDateTime"))
            prof["docs"] += 1; prof["types"][typ] += 1; prof["depts"][A.get("Department", "")] += 1
            prof["booktypes"][A.get("BookType", "")] += 1; prof["series"][series] += 1; prof["years"][(rec or "????")[:4]] += 1
            parties = []
            for p in doc.findall("Party"):
                nm = re.sub(r"\s{2,}", " ", (p.get("Name") or "").strip())
                if nm:
                    parties.append(("grantor" if p.get("Type") == "1" else "grantee" if p.get("Type") == "2" else "party", int(p.get("Sort") or 0), nm))
            parties.sort(key=lambda x: (x[0] != "grantor", x[1]))
            legs, lots_, desc = [], [], []
            for lg in doc.findall("Legal"):
                r, l = legal_rows(lg, prof)
                legs += r; lots_ += l
                for k in ("Description", "Notes"):
                    v = (lg.get(k) or "").strip()
                    if v: desc.append(v)
                parts = [lg.get(k) for k in ("Subdivision", "Lot", "Block", "Custom1", "Custom2", "Section", "SurveyName", "AbstractNumber")]
                txt = " ".join("%s %s" % (k, v.strip()) for k, v in zip(("SUB", "LOT", "BLK", "TWP", "SEC", "SEC", "SUR", "A"), parts) if v and v.strip() and v.strip() != "0")
                if txt: desc.append(txt)
            seen_l, uniq = set(), []
            for r in legs:
                k = (r.get("abstract"), r.get("block"), r.get("township"), r.get("section"), r.get("aliquot"))
                if k not in seen_l and (r.get("section") or r.get("abstract")):
                    seen_l.add(k); uniq.append(r)
            note = _BOILER.sub("", A.get("Notes") or "").strip()
            if note: desc.append(note)
            description = "; ".join(dict.fromkeys(desc))[:2000]
            refs = []
            related = None
            for rd in doc.findall("RelatedDocument"):
                related = related or (rd.get("Number") or "").strip() or None
                bm = _BOOK.match((rd.get("Book") or "").upper())
                rp = re.sub(r"\D", "", rd.get("Page") or "").lstrip("0")
                if bm and rp:
                    refs.append((bm.group(1) or "OPR", bm.group(2), rp))
            refs += parse_refs(description)
            # images: per-page files where they exist, else one multi-page <Number>.tif
            files = [i.get("Filename") for i in doc.findall("Image") if i.get("Filename")]
            stem = os.path.splitext(fn)[0]
            if files and files[0].lower() in have:
                img = "|".join(rel_dir + f for f in files if f.lower() in have)
            elif (stem + ".tif").lower() in have:
                img = rel_dir + stem + ".tif"
            else:
                img = None; prof["no_image"] += 1
            flags = []
            if typ in ("VOID", "UFN") : flags.append("void")
            if not any(p[0] == "grantor" for p in parties): flags.append("no_grantor")
            if not any(p[0] == "grantee" for p in parties): flags.append("no_grantee")
            if A.get("Restricted") == "True": flags.append("restricted")
            T["stage_instrument"].add(fips, series, key, num, vol, pg, typ, rec, _iso(A.get("DocumentDate")), description,
                                      ADAPTER, rel_dir + fn, None, 1.0, ";".join(flags))
            types.add(typ)
            for seq, (role, _s, nm) in enumerate(parties, 1):
                T["stage_party"].add(fips, series, key, role, seq, nm, norm_name(nm), is_entity(nm))
            for seq, l in enumerate(uniq, 1):
                T["stage_legal"].add(fips, series, key, seq, l.get("aliquot"), l.get("section"), l.get("block"),
                                     l.get("township"), l.get("survey"), l.get("abstract"), l.get("acres"))
            for seq, l in enumerate(x for x in lots_ if x.get("lot")):
                T["stage_lot"].add(fips, series, key, seq + 1, l["lot"], bool(l.get("part")), l.get("block") or "",
                                   l["subdivision"], l["sub_key"], l["town"])
            for s, v, p in dict.fromkeys(refs):
                T["stage_ref"].add(fips, series, key, s, v, p)
            if img:
                pages = int(A["Pages"]) if (A.get("Pages") or "").isdigit() else None
                T["stage_image"].add(fips, series, key, img, pages, related)
            prof["legals"] += len(uniq); prof["lots"] += len(lots_)
            if prof["docs"] % 20000 == 0:
                log("  %7d documents  %5.0f/s  %s" % (prof["docs"], prof["docs"] / (time.time() - t0), rel_dir + fn))
    for raw in sorted(t for t in types if t):
        canon, cat = classify_type(raw, overrides)
        T["stage_type_map"].add(fips, raw, canon, cat)
    for t in T.values():
        t.close()
    prof["seconds"] = round(time.time() - t0)
    prof["rows"] = {k: t.n for k, t in T.items()}
    prof["unclassified_types"] = sorted(t for t in types if classify_type(t, overrides)[0] == "UNKNOWN")
    for k in ("types", "depts", "booktypes", "series", "legal_attr", "years"):
        prof[k] = dict(prof[k].most_common())
    json.dump(prof, open(os.path.join(out, "profile.json"), "w"), indent=1)
    log("%d documents, %d legals, %d lots, %d without image, %d bad XML in %ds -> %s"
        % (prof["docs"], prof["legals"], prof["lots"], prof["no_image"], prof["bad_xml"], prof["seconds"], out))
    return prof


def main():
    ap = argparse.ArgumentParser(prog="python -m clerk.kofile_xml")
    ap.add_argument("county")
    ap.add_argument("--out", required=True)
    ap.add_argument("--root")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    run(load_config(a.county, a.root), a.out, a.limit)


if __name__ == "__main__":
    main()
