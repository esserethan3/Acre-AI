"""Crosby County clerk exports: one pipe-delimited .txt per delivery, one folder of PDFs per instrument.

    INST.NUM|GRANTOR.LNAME|GRANTOR.FNAME|GRANTOR.MNAME|GRANTOR.TITLE|GRANTEE.LNAME|...|BOOK.TYPE|BOOK.NUM|PAGE.NUM|
    NUM.OF.PAGES|FILE.DATE|FILE.TIME|INST.DESC|INST.DATE|LEGAL.DESC|AMOUNT|BENEFICIARY|IMG.PATH|IMAGE:PAGES|
    252362|ODOM|BETTY|J| |HADDERTON!HADDERTON|SUMMER!FRANKLIN|GAIL!ROSS| |OPR|000 |0000|1|10/01/2026|09:32am|
        CORRECTED WARRANTY DEED|09/18/2026|THE EAST HALF OF LOTS 33, 34, 35, AND 36, BLOCK 24 O.T. OF CROSBYTON ...|
        0.00| |/county.clerk/OPRS/252362|2337093948.pdf:1|

Several parties share one row: each name column holds the parts separated by "!" (last names
"HADDERTON!HADDERTON", first names "SUMMER!FRANKLIN"). The image is <delivery>/<INST.NUM>/<file>.pdf; the
deliveries arrive as zips, unpacked under <root>/_unzipped/, so files are found by name (image_layout: find).
Instrument types come as words ("WARRANTY DEED W/ VENDOR'S LIEN") and go through the shared type rules.
"""
import os, re

from ..normalize import parse_legal, parse_lots
from .doc_csv_index import _iso, _image_index, _packed, _SECBLKL

NAME = "crosby_pipe"


def _parties(r, role):
    cols = [(r.get("%s.%s" % (role.upper(), k)) or "").split("!") for k in ("LNAME", "FNAME", "MNAME")]
    n = max(len(c) for c in cols)
    out = []
    for i in range(n):
        parts = [c[i].strip() if i < len(c) else "" for c in cols]
        nm = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip(" ,")
        if nm:
            out.append([role, nm])
    return out


def legals(text):
    u = re.sub(r"\s+", " ", (text or "").upper())
    if not u or u.startswith(("SEE ", "MULTIPLE")):
        return []
    u = re.sub(r"\b(SECS?|BLK|BLOCK|SECTION)\s*[-#:]\s*", r"\1 ", u)
    u = re.sub(r"\bSECTION\b", "SEC", u)
    u = re.sub(r"\b(BL(?:OC)?K)\s+([A-Z])\s*-\s*(\d{1,3})\b", r"\1 \2\3", u)          # "BLOCK Z-2" -> "BLOCK Z2"
    u = re.sub(r"\bABST(?:RACT)?\.?\s*(?:NO\.?|#)?\s*(\d{1,5})", r"ABST \1", u)         # "ABSTRACT # 352", "ABST. 224"
    rows = parse_legal(u) or _packed(u)
    if not rows:
        rows = [dict(aliquot=None, section=m.group(1).lstrip("0") or m.group(1), block=m.group(2).upper(),
                     township=None, survey=None, abstract=None, acres=None) for m in _SECBLKL.finditer(u)]
    return [r for r in rows if r.get("section") or r.get("abstract")]


def lots(text):
    u = re.sub(r"\s+", " ", (text or "").upper())
    if not re.search(r"\bLOTS?\b", u) or not re.search(r"\bBL(?:OC)?K\b", u):
        return []
    u = re.sub(r"\b(?:O\.? ?T\.?|ORIGINAL TOWN)\s+(?:OF\s+)?", "ORIGINAL TOWN ", u)
    u = re.sub(r",?\s*CROSBY COUNTY.*$", "", u)
    u = re.sub(r"\b(?:ALL|ALLL)\s+(?:OF\s+)?(?=LOTS?\b)|\bTHE\s+(?=O\.?T|ORIGINAL)|\bOF\s+(?=ORIGINAL)", "", u)
    u = re.sub(r"\bAND THE [NSEW][A-Z]*\s+[\d.]+\s*(?:'|FT|FEET)?\s+OF\s+LOTS?\b", ",", u)   # "AND THE NORTH 25' OF LOTS 5"
    u = re.sub(r"\s*,\s*(?=BL(?:OC)?K\b)", " ", u)
    u = re.sub(r"(\bBL(?:OC)?K\s+\w+)\s*,\s*", r"\1 ", u)
    return parse_lots(u) or []


def extract(path, ctx, emit):
    cfg = ctx.get("cfg") or {}
    idx = _image_index(cfg["root"]) if cfg.get("image_layout") == "find" else {}
    stats = dict(rows=0, unparsed=0, skipped=0, examples=[], img_missing=0)
    with open(path, encoding="latin-1", newline="") as fh:
        head = None
        for n, line in enumerate(fh, 1):
            f = line.rstrip("\r\n").split("|")
            if head is None:
                head = [h.strip() for h in f]
                if "INST.NUM" not in head:
                    stats["unparsed"] += 1
                    stats["examples"].append("no INST.NUM header")
                    return stats
                continue
            if not line.strip():
                continue
            stats["rows"] += 1
            r = dict(zip(head, f))
            doc = (r.get("INST.NUM") or "").strip()
            if not doc:
                stats["unparsed"] += 1
                continue
            btype = re.sub(r"[^A-Z]", "", (r.get("BOOK.TYPE") or "").upper())[:4] or "OPR"
            vol, pg = (r.get("BOOK.NUM") or "").strip(), (r.get("PAGE.NUM") or "").strip()
            if vol.isdigit() and int(vol) > 0:
                series, vol, pg = btype, vol.lstrip("0"), (pg.lstrip("0") or pg) or None
                key = "%s|%s-%s" % (doc, vol, pg)
            else:
                series, vol, pg, key = "OPR", None, None, doc
            typ = re.sub(r"\s+", " ", (r.get("INST.DESC") or "").strip().upper())
            legal = re.sub(r"\s+", " ", (r.get("LEGAL.DESC") or "")).strip()
            parties = _parties(r, "grantor") + _parties(r, "grantee")
            flags = []
            if typ.startswith("VOID"): flags.append("void")
            if not any(p[0] == "grantor" for p in parties): flags.append("no_grantor")
            if not any(p[0] == "grantee" for p in parties): flags.append("no_grantee")
            img_rel = None
            files = [x.split(":")[0].strip() for x in re.split(r"[;,]", r.get("IMAGE:PAGES") or "") if x.strip()]
            hits = []
            for fn in files:
                cands = idx.get(fn.lower()) or []
                if cands:
                    hits.append(max(cands, key=lambda c: (("/%s/" % doc) in ("/" + c), -len(c))))
            if files and not hits:
                stats["img_missing"] += 1
            img_rel = "|".join(dict.fromkeys(hits)) or None
            np_ = (r.get("NUM.OF.PAGES") or "").strip()
            emit(dict(kind="instrument", series=series, inst_key=key, inst_number=doc, volume=vol, page=pg,
                      inst_type_raw=typ, recorded_date=_iso(r.get("FILE.DATE")), instrument_date=_iso(r.get("INST.DATE")),
                      description=legal[:2000], source_page=n, confidence=1.0, flags=";".join(flags), parties=parties,
                      legals=legals(legal), refs=[], lots=lots(legal), image_rel=img_rel,
                      pages=int(np_) if np_.isdigit() else None, related_doc=None))
    return stats
