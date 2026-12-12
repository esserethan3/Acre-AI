"""Land descriptions as hand-written in Martin's General Index ("NW1/4 Sec 8, B-34, T-3N", "Sec 6-36-3N",
"Lots 1-2-3, Blk 9 Stanton", "Lot 16, Blk 50, O.T. Stanton")."""
import re

_DIR = r"(?:N|S|E|W|NE|NW|SE|SW|NORTH|SOUTH|EAST|WEST)"
_TWP = r"(?:T|TSP|TWP|TAP|TS|TOWNSHIP|TOWN)\s*-?\s*(\d)\s*-?\s*(N|S|NORTH|SOUTH)\b"
_BLK = r"(?:BLK|BLOCK|BK|BL|BLR|BER|B)\s*-?\s*(?:NO\s*)?[\"']?(\d{1,3}[A-Z]?|[A-Z](?=[\"'\s]|$))"


def _clean(s):
    u = (s or "").upper()
    u = u.replace("\u00bd", "1/2").replace("\u00bc", "1/4")
    u = re.sub(r"[.,;:()#]", " ", u)
    u = re.sub(r"\bSECT?(?:ION)?S?\s*-\s*", "SEC ", u)
    u = re.sub(r"\bSUR(?:VEY)?\s+(?=\d)", "SEC ", u)
    u = re.sub(r"\b(\d)\s*-?\s*(NORTH|SOUTH)\b", lambda m: m.group(1) + "-" + m.group(2)[0], u)
    u = re.sub(r"\bO\s+T\b|\bORIG(?:INAL)?\s+TOWN(?:SITE)?\b", " OT ", u)
    return re.sub(r"\s+", " ", u).strip()


def _nums(s):
    out = []
    for a, b in re.findall(r"(\d+)\s*(?:THRU|THROUGH|TO)\s*(\d+)|(\d+)", s) and [(m.group(1), m.group(2)) if m.group(1) else (m.group(3), None)
                                                                                  for m in re.finditer(r"(\d+)\s*(?:THRU|THROUGH|TO)\s*(\d+)|(\d+)", s)]:
        if b and int(b) - int(a) < 60:
            out += [str(i) for i in range(int(a), int(b) + 1)]
        elif a:
            out.append(a)
    return out


_CSL = ("BORDEN", "BRISCOE", "DICKENS", "GARZA", "HARTLEY", "KENT", "LA SALLE", "PARMER", "RUSK", "WARD", "WHEELER")


def _league(u):
    """'Labors 19 & 20, Leag. 364 Kent C S Land' / 'Labor 3, League 259, Borden Co. Sch. land' -> the county
    school-land league (Martin's grid stores it as survey '<COUNTY> CSL', section = league number)."""
    m = re.search(r"\bL(?:EA)?(?:GUE|G)?\s*(?:NO\s*)?(\d{3})\b|\bLEAGUE\s*(?:NO\s*)?(\d{3})\b", u)
    if not m or not re.search(r"\bLEA|\bLG|\bLEAG", u):
        return []
    lg = m.group(1) or m.group(2)
    cty = next((c for c in _CSL if re.search(r"\b%s\b" % c, u)), None)
    lab = re.search(r"\bLAB(?:OR)?S?\s*((?:\d{1,2}\s*(?:&|AND|-|,)?\s*)+)", u)
    labors = ",".join(re.findall(r"\d{1,2}", lab.group(1))) if lab else None
    return [dict(aliquot=("LABOR " + labors) if labors else None, section=lg, block=None, township=None,
                 survey=(cty + " CSL") if cty else "CSL", abstract=None, acres=_acres(u))]


def idx_legal(desc):
    u = _clean(desc)
    if not u or u.startswith("SEE REC"):
        return []
    if not re.search(r"\bSEC", u):
        lg = _league(u)
        if lg:
            return lg
    tw = re.search(_TWP, u) or re.search(r"(?:\bBLK|\bBLOCK|\bBK|\bB)\s*-?\s*\d{1,3}\s*-\s*(\d)\s*-?\s*([NS])\b", u) \
        or re.search(r"\b(?:TAG|TSP|TAP|TWP|TP)\s*-?\s*(\d)\s*-?\s*([NS])\b", u)
    twp = "T%s%s" % (tw.group(1), tw.group(2)[0]) if tw else None
    # compact "SEC 6-36-3N" / "SEC 9-B-38-1-N" / "SEC 9 B-38 1-N"
    m = (re.search(r"\bSEC(?:TION)?S?\s*(\d{1,3})\s*-?\s*(?:B\s*-?\s*|BLK\s*)?(\d{2})\s*-\s*(?:T\s*-?\s*)?(\d)\s*-?\s*([NS])\b", u)
         or re.search(r"(?<![\d/])(\d{1,3})\s*-\s*(3[0-9])\s*-\s*(?:T\s*-?\s*)?([1-5])\s*-?\s*([NS])\b", u))
    if m:
        return [dict(aliquot=_aliq(u[:m.start()]), section=m.group(1), block=m.group(2), township="T%s%s" % (m.group(3), m.group(4)),
                     survey=None, abstract=None, acres=_acres(u))]
    b = re.search(r"(?<![A-Z])" + _BLK, u)
    secs = re.search(r"\bSEC(?:TION)?S?\s*(?:NO\s*)?((?:\d{1,3}[A-Z]?\s*(?:&|AND|-|,)?\s*){1,6})", u)
    if not secs or not b:
        return []
    sl = re.findall(r"\d{1,3}", secs.group(1))
    if b.start() < secs.end() and b.start() > secs.start():     # "Sec 9-B-38": block inside the section run
        sl = re.findall(r"\d{1,3}", u[secs.start():b.start()])
    return [dict(aliquot=_aliq(u[:secs.start()]), section=s, block=b.group(1), township=twp, survey=None, abstract=None,
                 acres=_acres(u)) for s in dict.fromkeys(sl)][:6]


def _aliq(pre):
    m = re.search(r"((?:%s\s*(?:\d\s*)?/\s*\d\s*(?:OF\s*)?(?:THE\s*)?)+)\s*(?:OF\s*)?$" % _DIR, pre.strip())
    return re.sub(r"\s+", "", m.group(1)) if m else None


def _acres(u):
    m = re.search(r"(\d+(?:\s\d+)?)\s*(?:AC|ACS|ACRES?)\b", u)
    try:
        return float(m.group(1).replace(" ", ".")) if m else None
    except ValueError:
        return None


TOWNS = ("STANTON", "ACKERLY", "LENORAH", "TARZAN", "BRISTOW")


def idx_lots(desc):
    """'Lots 1-2-3, Blk 9 Stanton' -> lot dicts with a subdivision text the title linker can key on."""
    u = _clean(desc)
    m = re.search(r"\bLOTS?\s+((?:\d{1,3}[A-Z]?\s*(?:&|AND|-|THRU|TO)?\s*)+)", u)
    b = re.search(r"(?<![A-Z])" + _BLK, u)
    if not m or not b:
        return []
    rest = u[b.end():].strip()
    rest = re.sub(r"^(?:OF|IN|THE)\s+", "", rest)
    rest = re.sub(r"\b(?:CITY|TOWN) OF\b", "", rest).strip()
    town = next((t for t in TOWNS if t in rest), None)
    if rest.startswith("OT") or rest in TOWNS:
        sub = "ORIGINAL TOWN OF %s" % (town or "STANTON")
    elif rest:
        sub = rest[:80]
    else:
        return []                       # lot and block with no subdivision named: ambiguous between towns
    lots = re.findall(r"\d{1,3}[A-Z]?", m.group(1))
    if re.search(r"\d\s*(?:THRU|TO)\s*\d", m.group(1)):
        a, z = re.findall(r"\d+", m.group(1))[:2]
        lots = [str(i) for i in range(int(a), int(z) + 1)] if 0 < int(z) - int(a) < 60 else lots
    return [dict(lot=l, part=False, block=b.group(1), subdivision=sub, town=town or ("STANTON" if sub.startswith("ORIGINAL TOWN OF STANTON") else None))
            for l in dict.fromkeys(lots)][:40]
