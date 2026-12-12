"""Chain-of-title package: one PDF with a cover that says what is missing from the chain and how to complete it,
a contents page, then every linked document's recorded pages in chain order (and, as an appendix, the pages cited
by open title requirements).  GET /api/title/chain/package.pdf?tract_id=  (route registered in title_api)."""
import io, json, os, re, zlib
from datetime import date, datetime

import clerk_api

_W = json.loads('{"Helvetica": [278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584, 761, 556, 761, 222, 556, 333, 1000, 556, 556, 333, 1000, 667, 333, 1000, 761, 611, 761, 761, 222, 222, 333, 333, 350, 556, 1000, 333, 1000, 500, 333, 944, 761, 500, 667, 278, 333, 556, 556, 556, 556, 260, 556, 333, 737, 370, 556, 584, 333, 737, 333, 400, 584, 333, 333, 333, 556, 537, 278, 333, 333, 365, 556, 834, 834, 834, 611, 667, 667, 667, 667, 667, 667, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278, 722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611, 556, 556, 556, 556, 556, 556, 889, 500, 556, 556, 556, 556, 278, 278, 278, 278, 556, 556, 556, 556, 556, 556, 556, 584, 611, 556, 556, 556, 556, 500, 556, 500], "Helvetica-Bold": [278, 333, 474, 556, 556, 889, 722, 238, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 333, 333, 584, 584, 584, 611, 975, 722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 333, 278, 333, 584, 556, 333, 556, 611, 556, 611, 556, 333, 611, 611, 278, 278, 556, 278, 889, 611, 611, 611, 611, 389, 556, 333, 611, 556, 778, 556, 556, 500, 389, 280, 389, 584, 761, 556, 761, 278, 556, 500, 1000, 556, 556, 333, 1000, 667, 333, 1000, 761, 611, 761, 761, 278, 278, 500, 500, 350, 556, 1000, 333, 1000, 556, 333, 944, 761, 500, 667, 278, 333, 556, 556, 556, 556, 280, 556, 333, 737, 370, 556, 584, 333, 737, 333, 400, 584, 333, 333, 333, 611, 556, 278, 333, 333, 365, 556, 834, 834, 834, 611, 722, 722, 722, 722, 722, 722, 1000, 722, 667, 667, 667, 667, 278, 278, 278, 278, 722, 722, 778, 778, 778, 778, 778, 584, 778, 722, 722, 722, 722, 667, 667, 611, 556, 556, 556, 556, 556, 556, 889, 556, 556, 556, 556, 556, 278, 278, 278, 278, 611, 611, 611, 611, 611, 611, 611, 584, 611, 611, 611, 611, 611, 556, 611, 556]}')
PW, PH, M = 612, 792, 54            # US letter, 0.75" margins


def _enc(s):
    s = str(s if s is not None else "")
    s = s.replace("→", "->").replace("←", "<-").replace("≤", "<=").replace("≥", ">=")
    return s.encode("cp1252", "replace")


def _w(s, font, size):
    t = _W["Helvetica-Bold" if font == "B" else "Helvetica"]
    return sum(t[b - 32] if 32 <= b < 256 else 556 for b in _enc(s)) * size / 1000.0


def _esc(b):
    return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


class Doc:
    """A tiny PDF writer: Helvetica text, wrapping, rules and fills. Enough for a cover memo."""
    def __init__(self, footer="", size=(PW, PH)):
        self.pages, self.footer, self.size = [], footer, size
        self.new_page()

    def new_page(self):
        self.ops = []; self.pages.append(self.ops); self.y = PH - M

    def need(self, h):
        if self.y - h < M + 20:
            self.new_page()

    def text(self, x, y, s, font="R", size=10, rgb=(0, 0, 0)):
        self.ops.append(b"BT %.3f %.3f %.3f rg /%s %.1f Tf %.2f %.2f Td (%s) Tj ET" % (rgb[0], rgb[1], rgb[2], b"F2" if font == "B" else b"F1", size, x, y, _esc(_enc(s))))

    def rect(self, x, y, w, h, rgb):
        self.ops.append(b"%.3f %.3f %.3f rg %.2f %.2f %.2f %.2f re f" % (rgb[0], rgb[1], rgb[2], x, y, w, h))

    def rule(self, rgb=(.8, .8, .8)):
        self.rect(M, self.y, PW - 2 * M, .6, rgb); self.y -= 8

    def wrap(self, s, width, font="R", size=10):
        out = []
        for para in str(s or "").split("\n"):
            line = ""
            for word in para.split():
                t = (line + " " + word).strip()
                if _w(t, font, size) <= width or not line:
                    line = t
                else:
                    out.append(line); line = word
            out.append(line)
        return out

    def para(self, s, font="R", size=10, rgb=(0, 0, 0), x=M, width=None, lead=1.35, after=4):
        width = width or (PW - M - x)
        for ln in self.wrap(s, width, font, size):
            self.need(size * lead)
            self.y -= size * lead
            self.text(x, self.y + size * .25, ln, font, size, rgb)
        self.y -= after

    def label_para(self, label, s, x=M, size=9.5, rgb=(0, 0, 0)):
        lw = _w(label + " ", "B", size)
        lines = self.wrap(s, PW - M - x - lw, "R", size)
        for i, ln in enumerate(lines):
            self.need(size * 1.35); self.y -= size * 1.35
            if i == 0:
                self.text(x, self.y + size * .25, label, "B", size, rgb)
            self.text(x + lw, self.y + size * .25, ln, "R", size)
        self.y -= 2

    def bytes(self):
        objs = [None, b"", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
                b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"]
        kids = []
        n = len(self.pages)
        for i, ops in enumerate(self.pages):
            if self.footer:
                ops = ops + [b"BT 0.45 0.45 0.45 rg /F1 7.5 Tf %.2f 30 Td (%s) Tj ET" % (M, _esc(_enc(self.footer))),
                             b"BT 0.45 0.45 0.45 rg /F1 7.5 Tf %.2f 30 Td (%s) Tj ET" % (PW - M - _w("Page %d of %d" % (i + 1, n), "R", 7.5), _esc(_enc("Page %d of %d" % (i + 1, n))))]
            data = zlib.compress(b"\n".join(ops))
            objs.append(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(data) + data + b"\nendstream")
            objs.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents %d 0 R >>" % (self.size[0], self.size[1], len(objs) - 1))
            kids.append(len(objs) - 1)
        objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objs[2] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
        out = io.BytesIO(); out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"); offs = []
        for i in range(1, len(objs)):
            offs.append(out.tell()); out.write(b"%d 0 obj\n" % i + objs[i] + b"\nendobj\n")
        x = out.tell()
        out.write(b"xref\n0 %d\n0000000000 65535 f \n" % len(objs) + b"".join(b"%010d 00000 n \n" % o for o in offs))
        out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs), x))
        return out.getvalue()


def _stamp(text, w, h):
    """A one-line band across the top of a scanned page, as a PDF page to merge over it."""
    d = Doc(size=(w, h)); d.pages = []; d.new_page()
    d.ops.append(b"1 1 1 rg 0 %.2f %.2f 16 re f" % (h - 16, w))
    d.ops.append(b"BT 0.6 0.3 0 rg /F2 8 Tf 8 %.2f Td (%s) Tj ET" % (h - 11.5, _esc(_enc(text))))
    raw = d.bytes()
    from pypdf import PdfReader
    return PdfReader(io.BytesIO(raw)).pages[0]


def _cite(s):
    if s.get("series") == "OPR" or not s.get("volume"):
        return "OPR %s" % (s.get("inst_number") or "%s/%s" % (s.get("volume"), s.get("page")))
    return "%s %s/%s" % (s.get("series"), s.get("volume"), s.get("page"))


def _how(s):
    g = (s.get("grantors") or "the grantor").split(";")[0].strip()
    when = s.get("recorded_date") or ""
    if s.get("gap_kind") == "source_found" and s.get("source"):
        src = s["source"]
        return ("A deed to %s is on record at %s %s/%s (%s), but its land is not tied to this tract. Read it; if its "
                "description covers this land, it closes the gap." % (g, src.get("series"), src.get("volume"), src.get("page"), src.get("recorded_date") or ""))
    return ("No earlier deed to %s is in the records held. Search the grantee index for %s before %s, then probate, "
            "heirship and district-court records under that name; if nothing is indexed, ask the County Clerk or the "
            "current owner's attorney for the instrument." % (g, g, when))


SECTIONS = [("chain", "Chain of title", "Recorded conveyances in chain order."),
            ("verified", "Supporting documents, verified", "Read and confirmed for this chain (cited by resolved title requirements) but not conveyances themselves: heirship affidavits, lien releases, the railroad's own deeds."),
            ("review", "Suggested for verification", "Probable sources of breaks in the chain: a deed to the grantor that is on record but not yet tied to this land. Read to confirm."),
            ("open", "Pages cited by open title requirements", "Not yet tied to this land; read to complete the requirement.")]


def build(chain, county="48317"):
    """chain: the /api/title/chain response. Returns (pdf bytes, file name). Holds every document the chain page shows:
    the conveyances, the documents behind resolved requirements, the probable sources of gaps, and the pages cited by
    open requirements; each appears once and later mentions point to it."""
    from pypdf import PdfReader, PdfWriter
    label = chain.get("label") or "Tract"
    for i, s in enumerate(chain["steps"]):
        s["n"] = i + 1
    steps, reqs = chain["steps"], chain.get("requirements") or []
    open_reqs = [r for r in reqs if r.get("status") != "Resolved"]
    gaps = [s for s in steps if s.get("gap")]
    readers = {}

    def _pages(inst, page_to=None):
        try:
            img = clerk_api._image(inst)
        except Exception as e:
            return [], "no image index (%s)" % e
        if not img or not img.get("available"):
            return [], "scan not on this machine"
        root = clerk_api._root(inst["county_fips"])
        if img.get("kind") == "tiff":
            data, _, _ = clerk_api.tiff_pdf_bytes("|".join(os.path.join(root, x) for x in img["file"].split("|")))
            return list(PdfReader(io.BytesIO(data)).pages), None
        path = os.path.join(root, img["file"])
        rd = readers.get(path) or readers.setdefault(path, PdfReader(path))
        first, last = img["pdf_page"], img["pdf_last"]
        if page_to:                       # a citation that names its own last page beats the next-instrument guess
            last = first + (int(page_to) - int(inst["page"]))
        return [rd.pages[i] for i in range(first - 1, min(last, len(rd.pages)))], None

    def key(series, volume, page):
        return (str(series or ""), str(volume or ""), str(page or ""))

    # cited ranges by start page, used to widen chain documents (DR 2/388-392 is five pages, not one)
    ranges = {}
    for r in reqs:
        for c in r.get("cites") or []:
            if c.get("page_to"):
                for pg in range(int(c["page"]), int(c["page_to"]) + 1):
                    ranges.setdefault(key(c["series"], c["volume"], pg), (int(c["page"]), int(c["page_to"])))

    entries, where = [], {}            # where: (series, vol, page) -> entry holding those pages

    def add(section, title, meta, inst, page_to=None, note=""):
        k = key(inst.get("series"), inst.get("volume"), inst.get("page"))
        if inst.get("series") != "OPR" and k in where:
            e = where[k]
            entries.append({"section": section, "title": title, "meta": meta, "pages": [], "why": "same pages as %s" % e["title"], "ref": e, "note": note})
            return
        if inst.get("series") and inst.get("volume") and inst.get("page"):
            if not page_to and k in ranges:
                lo, hi = ranges[k]
                if lo < int(inst["page"]):
                    inst = dict(inst, page=str(lo))
                page_to = hi
            pg, why = _pages(inst, page_to)
        else:
            pg, why = [], "no county instrument"
        e = {"section": section, "title": title, "meta": meta, "pages": pg, "why": why, "note": note}
        entries.append(e)
        if pg and inst.get("series") != "OPR":
            for p_ in range(int(inst["page"]), int(page_to or inst["page"]) + 1):
                where.setdefault(key(inst["series"], inst["volume"], p_), e)
            where.setdefault(k, e)
        return e

    # A. the chain
    for s in steps:
        meta = {"n": "#%d" % s["n"], "date": s.get("recorded_date"), "type": s.get("inst_type_raw") or s.get("inst_type"),
                "cite": _cite(s) if s.get("id") else "GLO", "who": "%s -> %s" % ((s.get("grantors") or "")[:70], (s.get("grantees") or "")[:70]), "gap": s.get("gap")}
        title = "#%d  %s  %s  %s" % (s["n"], s.get("recorded_date") or "", meta["type"] or "", meta["cite"])
        stamp = "%s  %s%s" % (title, meta["who"][:110], ("   GAP: " + ("probable source found" if s.get("gap_kind") == "source_found" else "no earlier deed on record")) if s.get("gap") else "")
        if not s.get("id"):
            entries.append({"section": "chain", "title": title, "meta": meta, "pages": [], "why": "GLO record, see the GLO Archives", "stamp": stamp})
            continue
        e = add("chain", title, meta, {"id": s["id"], "county_fips": s.get("county_fips") or county, "series": s.get("series"), "volume": s.get("volume"), "page": s.get("page")})
        if e:
            e["stamp"] = stamp
        s["_entry"] = entries[-1]
    # B. documents behind resolved requirements, C. probable sources of gaps, D. pages cited by open requirements
    for r in reqs:
        sec = "verified" if r.get("status") == "Resolved" else "open"
        if sec == "open":
            continue
        for c in r.get("cites") or []:
            ins = c.get("instrument") or {}
            meta = {"n": "M%s" % r["req_no"], "date": ins.get("recorded_date"), "type": ins.get("inst_type_raw") or "", "cite": c["label"],
                    "who": ("%s -> %s" % ((ins.get("grantors") or "")[:60], (ins.get("grantees") or "")[:60])) if ins else (r.get("chain_point") or "")}
            e = add(sec, "M%s  %s" % (r["req_no"], c["label"]), meta, {"id": ins.get("id"), "county_fips": county, "series": c["series"], "volume": c["volume"], "page": str(c["page"])}, c.get("page_to"))
            entries[-1]["stamp"] = "VERIFIED SUPPORTING DOCUMENT  M%s  %s  %s" % (r["req_no"], c["label"], meta["who"][:100])
    for s in gaps:
        src = s.get("source") if isinstance(s.get("source"), dict) else None
        if not src:
            continue
        meta = {"n": "for #%d" % s["n"], "date": src.get("recorded_date"), "type": src.get("type") or "", "cite": "%s %s/%s" % (src.get("series"), src.get("volume"), src.get("page")),
                "who": "%s -> %s" % ((src.get("grantors") or "")[:60], (s.get("grantors") or "")[:60])}
        add("review", "Source for #%d  %s" % (s["n"], meta["cite"]), meta, {"id": src.get("id"), "county_fips": county, "series": src.get("series"), "volume": src.get("volume"), "page": src.get("page")})
        entries[-1]["stamp"] = "SUGGESTED FOR VERIFICATION  probable source of the break at #%d  %s  (not yet tied to this land)" % (s["n"], meta["cite"])
    for r in open_reqs:
        for c in r.get("cites") or []:
            ins = c.get("instrument") or {}
            meta = {"n": "M%s" % r["req_no"], "date": ins.get("recorded_date"), "type": ins.get("inst_type_raw") or "", "cite": c["label"],
                    "who": ("%s -> %s" % ((ins.get("grantors") or "")[:60], (ins.get("grantees") or "")[:60])) if ins else (r.get("chain_point") or "")}
            add("open", "M%s  %s" % (r["req_no"], c["label"]), meta, {"id": ins.get("id"), "county_fips": county, "series": c["series"], "volume": c["volume"], "page": str(c["page"])}, c.get("page_to"))
            entries[-1]["stamp"] = "OPEN REQUIREMENT M%s  %s  (not yet tied to this land)" % (r["req_no"], c["label"])

    def front(start):
        d = Doc(footer="%s chain of title package  |  generated %s  |  research summary, not title insurance or a legal opinion" % (label, date.today().isoformat()))
        d.para("CHAIN OF TITLE PACKAGE", "B", 9, (.45, .45, .45), after=0)
        d.para(label + (" - " + chain["patent"]["patentee"] if chain.get("patent") and chain["patent"].get("patentee") else ""), "B", 20, after=2)
        cnt = {k: sum(1 for e in entries if e["section"] == k) for k, _, _ in SECTIONS}
        d.para("%d conveyances, %s. %d gap%s in the chain (%d with no earlier deed on record, %d with a probable source). %d open title requirement%s. "
               "This package holds %d chain documents, %d verified supporting documents, %d suggested for verification and %d cited by open requirements."
               % (len(steps), "-".join(map(str, chain["span"])) if chain.get("span") else "no dates", len(gaps), "" if len(gaps) == 1 else "s",
                  chain.get("gaps_no_record") or 0, chain.get("gaps_source_found") or 0, len(open_reqs), "" if len(open_reqs) == 1 else "s",
                  cnt["chain"], cnt["verified"], cnt["review"], cnt["open"]), size=10, after=8)
        d.rule((.70, .42, 0))
        if open_reqs or gaps:
            d.para("WHAT IS MISSING AND HOW TO COMPLETE IT", "B", 12, (.70, .42, 0), after=6)
            if open_reqs:
                d.para("Title requirements", "B", 10.5, after=2)
                for r in open_reqs:
                    d.need(60)
                    d.para("M%s  [%s]  %s" % (r["req_no"], r.get("status") or "", r.get("chain_point") or ""), "B", 10, after=1)
                    d.para(r.get("item") or "", size=9.5, x=M + 12, after=2)
                    if r.get("cites"):
                        d.label_para("Documents:", ", ".join(c["label"] for c in r["cites"]) + "   (in this package; see Contents)", x=M + 12)
                    elif r.get("reference"):
                        d.label_para("Documents:", r["reference"] + "   (not held; see How to complete)", x=M + 12)
                    if r.get("next_step") and r["next_step"] != "None":
                        d.label_para("How to complete:", r["next_step"], x=M + 12, rgb=(.70, .42, 0))
                    hold = "; ".join(x for x in (r.get("holder"), r.get("est_cost")) if x)
                    if hold:
                        d.label_para("Held by:", hold, x=M + 12)
                    if r.get("url"):
                        d.label_para("Record:", r["url"], x=M + 12)
                    d.y -= 6
            if gaps:
                d.need(40)
                d.para("Breaks in the chain", "B", 10.5, after=2)
                d.para("Each is a conveyance whose grantor's own acquisition is not tied to this land in the records held.", size=8.5, rgb=(.4, .4, .4), after=4)
                for s in gaps:
                    d.need(50)
                    d.para("#%d  %s  %s  %s: %s -> %s" % (s["n"], s.get("recorded_date") or "", s.get("inst_type_raw") or s.get("inst_type") or "",
                           _cite(s) if s.get("id") else "", (s.get("grantors") or "")[:80], (s.get("grantees") or "")[:80]), "B", 9.5, after=1)
                    d.label_para("Status:", "probable source found (in Suggested for verification)" if s.get("gap_kind") == "source_found" else "no earlier deed on record", x=M + 12)
                    d.label_para("How to complete:", _how(s), x=M + 12, rgb=(.70, .42, 0))
                    d.y -= 4
        else:
            d.para("No breaks found: every conveyance links to an earlier deed on this land, and there are no open title requirements.", size=10.5, rgb=(.18, .49, .2))
        d.new_page()
        d.para("CONTENTS", "B", 12, after=4)
        d.para("Every document shown on the chain of title page. Page numbers are pages of this package; a document cited more than once is included once.", size=8.5, rgb=(.4, .4, .4), after=6)
        cols = (M, M + 40, M + 98, M + 170, M + 250, PW - M - 34)

        def row(vals, font="R", rgb=(0, 0, 0)):
            g = d.wrap(vals[4], cols[5] - cols[4] - 6, font, 8)
            d.need(10 * len(g) + 2)
            d.y -= 10
            for x, v in zip(cols, vals[:4] + [g[0], vals[5]]):
                d.text(x, d.y + 2, str(v or "")[:24 if x < cols[4] else 999], font, 8, rgb)
            for extra in g[1:]:
                d.y -= 9.5; d.text(cols[4], d.y + 2, extra, font, 8, rgb)
        p = start
        for k, head, blurb in SECTIONS:
            es = [e for e in entries if e["section"] == k]
            if not es:
                continue
            d.need(40); d.y -= 6
            d.para(head, "B", 10, (.70, .42, 0) if k != "chain" else (0, 0, 0), after=0)
            d.para(blurb, size=8, rgb=(.4, .4, .4), after=2)
            row(["#", "Recorded", "Document", "Citation", "Parties", "Page"], "B")
            for e in es:
                m = e["meta"]; e["start"] = p if e["pages"] else None
                pg = str(p) if e["pages"] else ("p. %s" % e["ref"]["start"] if e.get("ref") and e["ref"].get("start") else "-")
                who = m["who"] + ("" if e["pages"] else "   [%s]" % e["why"]) + (" (%d p.)" % len(e["pages"]) if len(e["pages"]) > 1 else "")
                row([m["n"], m.get("date") or "", (m.get("type") or "")[:14], m["cite"], who, pg], rgb=(.75, .1, .1) if m.get("gap") else (0, 0, 0))
                p += len(e["pages"])
        return d.bytes()

    fb = front(1)
    n_front = len(PdfReader(io.BytesIO(fb)).pages)
    fb = front(n_front + 1)
    w = PdfWriter()
    fr = PdfReader(io.BytesIO(fb))
    for pg in fr.pages:
        w.add_page(pg)
    w.add_outline_item("What is missing and how to complete it", 0)
    w.add_outline_item("Contents", 1 if len(fr.pages) > 1 else 0)
    for k, head, _ in SECTIONS:
        top = None
        for e in entries:
            if e["section"] != k or not e["pages"]:
                continue
            first = len(w.pages)
            for i, pg in enumerate(e["pages"]):
                np_ = w.add_page(pg)
                if i == 0 and e.get("stamp"):
                    try:
                        box = np_.mediabox
                        np_.merge_page(_stamp(e["stamp"], float(box.width), float(box.height)))
                    except Exception:
                        pass
            if top is None:
                top = w.add_outline_item(head, first)
            w.add_outline_item("%s  %s" % (e["title"], e["meta"]["who"][:60]), first, parent=top)
    buf = io.BytesIO(); w.write(buf)
    name = re.sub(r"[^A-Za-z0-9]+", "_", label).strip("_") + "_chain_package_%s.pdf" % date.today().strftime("%Y%m%d")
    return buf.getvalue(), name
