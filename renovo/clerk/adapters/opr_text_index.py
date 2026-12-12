"""Clerk-system text index exports (grantor, grantee and instrument-number views).

Martin's 1993+ index comes out of the clerk software as text PDFs laid out in
fixed columns:

    REFER    INDEXED                         RECORDED   INST        RECORDED    INSTRUMENT  DESCRIPTION
    NUMBR       PARTY            GRANTEE     VOL/ PAGE  TYPE        DATE        DATE        ...
             1025 INVESTMENTS LLC                                              <- indexed party
    221651                       BOKF        855  653   AMEND DT    04/01/2022  03/22/2022  SEE INSTRUMENT
                                                                                            wrapped description

The column positions move a few characters between years, so they are read
from each page's own header line rather than hard-coded. The INSTRUMENT# view
has grantor and grantee columns instead of an indexed party.

Many Texas counties run the same few clerk systems; a county whose export
prints these headers should parse unchanged.
"""
import re, subprocess

from ..normalize import parse_legal, parse_refs, parse_lots

NAME = "opr_text_index"
_RIGHT = re.compile(r"^\s*(\d{1,5})\s+(\d{1,5})\s+(.*?)\s*(\d\d/\d\d/\d{4})"
                    r"(?:\s+(\d\d/\d\d/\d{4}))?\s?(.*)$")
# fallback when a 30-character name runs into the volume column
_ANY = re.compile(r"\s(\d{1,5})\s+(\d{1,5})\s+(.{0,12}?)\s*(\d\d/\d\d/\d{4})"
                  r"(?:\s+(\d\d/\d\d/\d{4}))?\s?(.*)$")
_DATE = re.compile(r"(\d\d)/(\d\d)/(\d{4})")


def _iso(s):
    m = _DATE.match(s or "")
    return "%s-%s-%s" % (m.group(3), m.group(1), m.group(2)) if m else None


def _layout(lines):
    """Find the column header on a page: view, vol column, name columns."""
    view = None
    for ln in lines[:3]:
        u = ln.upper()
        if "GRANTOR INDEX" in u: view = "grantor"
        elif "GRANTEE INDEX" in u: view = "grantee"
        elif "INSTRUMENT# INDEX" in u or "NUMERIC INDEX" in u: view = "numeric"
    for i, ln in enumerate(lines[:8]):
        if "NUMBR" in ln and "VOL/" in ln:
            vol = ln.index("VOL/")
            if view == "numeric":
                g, e = ln.index("GRANTOR"), ln.index("GRANTEE")
                return dict(view=view, vol=vol, c1=g, c2=e, start=i + 1)
            other = "GRANTEE" if view == "grantor" else "GRANTOR"
            c2 = ln.index(other) if other in ln else None
            return dict(view=view, vol=vol, c1=None, c2=c2, start=i + 1)
    return None


def extract(path, ctx, emit):
    """Parse one index PDF, emit one instrument record per instrument number."""
    txt = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True,
                         text=True, errors="replace", check=True).stdout
    insts, order = {}, []
    stats = dict(pages=0, rows=0, unparsed=0, examples=[])
    indexed = None
    last = None
    lay = None
    for pno, page in enumerate(txt.split("\f"), 1):
        lines = page.split("\n")
        lay = _layout(lines) or lay             # a page without a header keeps the last
        if not lay:
            continue
        stats["pages"] += 1
        for ln in lines[lay["start"]:]:
            if not ln.strip():
                continue
            if ln[:6].isdigit() and (len(ln) == 6 or ln[6] == " "):
                stats["rows"] += 1
                cut = max(lay["vol"] - 2, 0)
                left, right = ln[:cut], ln[cut:]
                m = _RIGHT.match(right)
                if not m:
                    back = max(cut - 12, 7)
                    m = _ANY.search(ln, back)
                    if m:
                        left = ln[:m.start()]
                if not m:
                    stats["unparsed"] += 1
                    if len(stats["examples"]) < 5:
                        stats["examples"].append(ln.rstrip())
                    continue
                num = ln[:6]
                vol, pg, typ, rec, idate, desc = m.groups()
                if lay["view"] == "numeric":
                    c1, c2 = lay["c1"] - 2, lay["c2"] - 2
                    gor, gee = left[c1:c2].strip(), left[c2:].strip()
                else:
                    c2 = (lay["c2"] or 44) - 2
                    other = left[c2:].strip()
                    # From about 2011 the clerk prints a person's surname on the
                    # heading line and the given names on each row ("ELROD" /
                    # "JON DAVID"); companies keep the whole name on the heading.
                    given = left[7:c2].strip()
                    party = "%s, %s" % (indexed, given) if given and indexed else (indexed or given)
                    gor, gee = (party, other) if lay["view"] == "grantor" else (other, party)
                r = insts.get(num)
                if r is None:
                    r = insts[num] = dict(
                        kind="instrument", series=ctx["series"], inst_key=num,
                        inst_number=num, volume=vol.lstrip("0") or vol,
                        page=pg.lstrip("0") or pg, inst_type_raw=typ.strip().upper(),
                        recorded_date=_iso(rec), instrument_date=_iso(idate),
                        description="", source_path=ctx["rel_path"], source_page=pno,
                        confidence=1.0, flags="", parties=[])
                    order.append(num)
                # the same instrument repeats under every indexed party; take its
                # description (and the wrapped lines after it) from one place only
                own_desc = bool(desc.strip()) and not r["description"]
                if own_desc:
                    r["description"] = desc.strip()
                for role, name in (("grantor", gor), ("grantee", gee)):
                    if name and [role, name] not in r["parties"]:
                        r["parties"].append([role, name])
                if own_desc:
                    last = r
                elif desc.strip():
                    last = None                  # a repeat: skip its wrapped lines
            elif len(ln) - len(ln.lstrip()) >= 50:
                # wrapped description, belongs to the row above
                if last is not None:
                    last["description"] = (last["description"] + " " + ln.strip()).strip()
            elif 3 <= len(ln) - len(ln.lstrip()) < 30 and lay["view"] != "numeric":
                indexed = ln.strip()           # the party the next rows are indexed under
                last = None
    for num in order:
        r = insts[num]
        flags = []
        if not r["recorded_date"]: flags.append("no_recorded_date")
        if not any(p[0] == "grantor" for p in r["parties"]): flags.append("no_grantor")
        if not any(p[0] == "grantee" for p in r["parties"]): flags.append("no_grantee")
        r["flags"] = ";".join(flags)
        r["legals"] = parse_legal(r["description"])
        r["refs"] = parse_refs(r["description"])
        r["lots"] = parse_lots(r["description"])
        emit(r)
    return stats
