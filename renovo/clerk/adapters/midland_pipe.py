"""Midland County (48329) clerk delivery: Indexes/<year>.txt (pipe-delimited) + Images/<year>/<type>/<YYYYMMDD>/<doc>.tif.

Columns: Document Name|Total Pages|Document Number|Pointer to Image|DocID|Consideration|Book/Volume/Page|
         Recorder Date/Time|Instrument Date|Doc Type|Parties|Description|References|NEWPATH|NEWSIZE
  Parties      "GRANTOR X~GRANTOR Y~GRANTEE Z"
  Book/Vol/Pg  "DR/229/346" (series/volume/page); "--/--/--" for the modern instrument-number records
  Description  repeating groups "Desc <text>~DevName <survey or subdivision>~Lot <l>~Block <b>~Abstract <a>~Section <s>
               ~Township <t>~Acres <ac>~Unit <u>~". Older records only fill Desc, in two styles:
                 survey   "T&P RY CO SURV-35 T-2-S BLK-39 640-ACS", "E/2 S/320-ACS SEC-18 T-4-S T&P RR CO SUR"
                 town lot "GREENWOOD ADDN 12 0031 00000 0000" = subdivision, lot(s), block, then two codes
  References   "2024-11513-C6~1912-77003119-WD": related documents by document name
  NEWPATH      "F:\\Images\\2026\\MINERAL DEED\\20260331\\2026-9787-MD.tif" = Images/2026/... under the county root
"""
import collections, csv, datetime, os, re

from ..normalize import parse_legal, sub_key

NAME = "midland_pipe"

_SURVEYS = [(re.compile(r"\bT\s*&\s*P\b|TEXAS\s*&\s*PACIFIC"), "T&P RR CO"), (re.compile(r"\bPSL\b|PUBLIC SCHOOL"), "PSL"),
            (re.compile(r"\bH\s*&\s*TC\b"), "H&TC RR CO"), (re.compile(r"UNIVERSITY|\bUL\b"), "UL"),
            (re.compile(r"\bCCSD"), "CCSD&RGNG RR CO")]


def _survey(txt):
    u = (txt or "").upper()
    for rx, name in _SURVEYS:
        if rx.search(u):
            return name
    return None


def _twp(t):
    m = re.search(r"T\s*-?\s*(\d)\s*-?\s*([NS])\b", (t or "").upper())
    return ("T%s%s" % m.groups()) if m else None


def _iso(s):
    s = (s or "").strip()
    for fmt in ("%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y"):
        try:
            d = datetime.datetime.strptime(s, fmt).date()
            return d.isoformat() if 1800 <= d.year <= 2100 else None
        except ValueError:
            pass
    return None


def _num(x):
    x = (x or "").strip().upper()
    return (x.lstrip("0") or "0") if re.fullmatch(r"\d{1,4}[A-Z]?", x) else (x or None)


# old survey text: SURV-35 / SEC-18 / SEC 18, T-2-S, BLK-39, 640-ACS, E/2
_OLD_SEC = re.compile(r"\b(?:SURV|SEC|SECTION|SUR)\s*-?\s*(\d{1,3}[A-Z]?)\b")
_OLD_BLK = re.compile(r"\bBL(?:K|OCK)\s*-?\s*([A-Z]?\d{1,3}[A-Z]?)\b")
_OLD_ABS = re.compile(r"\bA(?:BST(?:RACT)?)?\s*-\s*(\d{1,5})\b|\bABST(?:RACT)?\s+(\d{1,5})\b")
_OLD_AC = re.compile(r"(\d{1,5}(?:\.\d+)?)\s*-?\s*ACS?\b")
_ALIQ = re.compile(r"\b((?:[NSEW]{1,2}|NE|NW|SE|SW)/\d)\b")
# old town lot: "<subdivision> [lots] <block 4-5 digits> <5 chars> <4 digits>"
_OLD_LOT = re.compile(r"^(?P<sub>.*?[A-Z][A-Z .&'/-]*?)\s+(?:(?P<lot>[0-9A-Z]{1,5}(?:\s*-\s*[0-9A-Z]{1,5})?)\s+)?"
                      r"(?P<blk>[0-9A-Z]{4,5})\s+[0-9A-Z]{5}\s+[0-9A-Z]{4}$")


def _expand_lots(txt):
    out = []
    for part in re.split(r"\s*[,&]\s*|\s+AND\s+", (txt or "").upper().strip()):
        m = re.fullmatch(r"0*(\d{1,4})\s*-\s*0*(\d{1,4})", part)
        if m and 0 <= int(m.group(2)) - int(m.group(1)) <= 40:
            out += [str(i) for i in range(int(m.group(1)), int(m.group(2)) + 1)]
        elif re.fullmatch(r"[0-9A-Z]{1,5}", part):
            out.append(part.lstrip("0") or "0")
    return out


def _lot_rows(sub, lots, blk):
    rows = []
    sub = re.sub(r"\s+", " ", (sub or "").strip(" ,.")).upper()
    if not sub:
        return rows
    k, town = sub_key(sub)
    for l in _expand_lots(lots):
        rows.append(dict(lot=l, part=None, block=_num(blk) or "", subdivision=sub, sub_key=k, town=town or "MIDLAND"))
    return rows


def legal_groups(desc):
    """(legals, lots) from one Description cell."""
    legals, lots = [], []
    for g in re.split(r"~(?=Desc\b)", desc or ""):
        f = {}
        for part in g.split("~"):
            m = re.match(r"\s*(Desc|DevName|Lot|Block|Abstract|Section|Township|Acres|Unit)\b\s*(.*)$", part)
            if m:
                f[m.group(1)] = m.group(2).strip()
        dev, text = f.get("DevName", ""), f.get("Desc", "").upper()
        if f.get("Section") or f.get("Abstract"):
            legals.append(dict(aliquot=None, section=_num(f.get("Section")), block=_num(f.get("Block")),
                               township=_twp(f.get("Township")), survey=_survey(dev) or (dev.upper() or None),
                               abstract=re.sub(r"\D", "", f.get("Abstract", "")) or None,
                               acres=float(f["Acres"]) if re.fullmatch(r"\d+(?:\.\d+)?", f.get("Acres", "")) else None))
            continue
        if f.get("Lot") and dev:
            lots += _lot_rows(dev, f["Lot"], f.get("Block"))
            continue
        if not text:
            continue
        secs = _OLD_SEC.findall(text)
        if secs:
            blk = _OLD_BLK.search(text)
            ab = _OLD_ABS.search(text)
            ac = _OLD_AC.search(text)
            al = _ALIQ.search(text)
            for s in secs:
                legals.append(dict(aliquot=al.group(1) if al else None, section=_num(s), block=_num(blk.group(1)) if blk else None,
                                   township=_twp(text), survey=_survey(text),
                                   abstract=(ab.group(1) or ab.group(2)) if ab else None,
                                   acres=float(ac.group(1)) if ac and len(secs) == 1 else None))
            continue
        m = _OLD_LOT.match(text)
        if m and not re.match(r"^\d+\s", text):           # not a street address
            if m.group("lot"):
                lots += _lot_rows(m.group("sub"), m.group("lot"), m.group("blk"))
            continue
        legals += [l for l in parse_legal(text) if l.get("section") or l.get("abstract")]
    return legals[:40], lots[:60]


def extract(path, ctx, emit):
    cfg = (ctx or {}).get("cfg") or {}
    root = cfg.get("root") or os.path.dirname(os.path.dirname(path))
    stats = collections.Counter()
    examples = []
    with open(path, newline="", encoding="latin-1") as fh:
        rd = csv.reader(fh, delimiter="|", quoting=csv.QUOTE_NONE)
        head = next(rd, None)
        for n, r in enumerate(rd, 2):
            if len(r) < 14:
                stats["unparsed"] += 1
                if len(examples) < 3:
                    examples.append("|".join(r)[:120])
                continue
            if len(r) > 15:                                # a "|" inside a field: keep the known ends
                r = r[:11] + ["|".join(r[11:-3])] + r[-3:]
            name, pages, num, ptr, docid, cons, bvp, rec, idt, typ, parties, desc, refs, newpath = [x.strip() for x in r[:14]]
            if not name:
                stats["unparsed"] += 1
                continue
            ser, vol, pg = (bvp.split("/") + ["", "", ""])[:3]
            ser = ser.strip().upper()
            series = ser if re.fullmatch(r"[A-Z]{1,4}", ser) else "OPR"
            vol = vol.strip() if re.fullmatch(r"\s*\d{1,5}\s*", vol or "") else None
            pg = pg.strip() if re.fullmatch(r"\s*\d{1,5}\s*", pg or "") else None
            prt = []
            for p in parties.split("~"):
                m = re.match(r"\s*(GRANTOR|GRANTEE)\s+(.+)$", p, re.I)
                if m and m.group(2).strip() and [m.group(1).lower(), m.group(2).strip()] not in prt:
                    prt.append([m.group(1).lower(), m.group(2).strip()])
            legs, lots = legal_groups(desc)
            rel = None
            if newpath:
                rel = re.sub(r"^[A-Za-z]:[\\/]+", "", newpath).replace("\\", "/")
                if not os.path.exists(os.path.join(root, rel)):
                    stats["image_missing"] += 1
                    rel = None
            flags = []
            if not rel:
                flags.append("no_image")
            if not (legs or lots):
                flags.append("no_legal")
            texts = [re.sub(r"\s+", " ", m.strip()) for m in re.findall(r"Desc ([^~]*)", desc) if m.strip()]
            ref_list = [x for x in refs.split("~") if x.strip()]
            description = "; ".join(texts)
            if ref_list:
                description = (description + "; " if description else "") + "Related: " + ", ".join(ref_list[:10])
            try:
                npages = int(pages)
            except ValueError:
                npages = None
            stats["docs"] += 1
            stats["with_legal"] += bool(legs)
            stats["with_lot"] += bool(lots)
            emit(dict(kind="instrument", series=series, inst_key=name, inst_number=num or name, volume=vol, page=pg,
                      inst_type_raw=(typ or "UNKNOWN").upper(), recorded_date=_iso(rec), instrument_date=_iso(idt),
                      description=description[:2000], source_page=n, confidence=1.0, flags=";".join(flags),
                      parties=prt, legals=legs, refs=[], lots=lots, image_rel=rel, pages=npages,
                      related_doc=ref_list[0] if ref_list else None))
    out = dict(rows=stats["docs"] + stats["unparsed"], unparsed=stats["unparsed"], skipped=0, examples=examples)
    out.update({k: v for k, v in stats.items() if k not in out})
    return out
