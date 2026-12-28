"""
diligence — the Diligence Data Room's reader: a document per site, its text,
and the issues in it.

A workspace uploads the papers a deal produces — the title commitment with
its Schedule B, the survey, the Phase I, the geotechnical report, a
utility's or a district's letter, a zoning letter — and the room reads each
one for what an acquisition officer reads it for: the pipeline and
transmission easements, a mineral reservation, a lien or a lis pendens, an
encroachment, a recognised environmental condition, expansive clay, a
capacity refusal, a moratorium. Every finding carries the rule that fired,
a severity — blocking, material, minor, or good — and a short excerpt kept
in the room. The findings overlay the parcel's record so the readiness
engine states them and takes their weight; the memo lists them without
the excerpts; the team is alerted.

Text comes from a PDF (pypdf, then pdftotext), a .docx (its XML) or a text
file; a scan with no text layer reads as nothing and the room says so.
Nothing is rendered or executed; the file is bytes on disk under a safe
name, read once for its text.
"""
from __future__ import annotations

import html, os, subprocess, zipfile

import paper_land
import paper_letters
import paper_patterns as re
import paper_phase1
import paper_title
from denials import DENIER, SCOPE, bounds, leads, prose
from paper_mentions import MOST, is_so

KINDS = {"title": "Title commitment", "survey": "Survey", "phase1": "Phase I environmental site assessment", "geotech": "Geotechnical report",
         "utility": "Utility letter", "water": "Water or district letter", "zoning": "Zoning or entitlement letter", "appraisal": "Appraisal", "other": "Other document"}
SEVERITY = ("blocking", "material", "minor", "good")
MAX_TEXT = 2_000_000
EXCERPT = 160
READER = 3                  # raised when the reading changes: the monitor then reads the papers on file again
# the rules of each kind of paper, and what is asked of what they match
PAPERS = {"title": paper_title, "survey": paper_land, "geotech": paper_land, "phase1": paper_phase1,
          **dict.fromkeys(("utility", "water", "zoning", "appraisal", "other"), paper_letters)}


def _sort(path: str, name: str) -> str:
    """The ending that a file's own first bytes call for; that of its name, where they say nothing."""
    with open(path, "rb") as fh:
        head = fh.read(2048)
    if b"%PDF-" in head[:1024]:
        return ".pdf"
    if head.startswith(b"PK\x03\x04"):
        return ".docx"
    ext = os.path.splitext(name or path)[1].lower()
    if re.fullmatch(r"\.\w{1,5}", ext) or b"\0" in head:
        return ext
    try:
        head[:2000].decode("utf-8")
    except UnicodeDecodeError as e:
        if e.start < 1990:                                   # not a letter that is cut in two at the end
            return ext
    return ".txt"


def _word(xml: str) -> str:
    """The text of a Word file, a paragraph to a part of its own, an item of a list marked as one."""
    out = []
    xml = re.sub(r"</w:p>\s*(?=</w:tc>)", " ", xml).replace("</w:tr>", "</w:p>")      # a table's row is a line
    xml = re.sub(r"<w:(delText|instrText)\b[^>]*(?<!/)>.*?</w:\1>", "", xml, flags=re.S)
    for p in xml.split("</w:p>"):
        text = re.sub(r"<w:p?tab\b(?! w:val)[^>]*/>|</w:tc>", " ", p)
        text = re.sub(r"<w:noBreakHyphen\b[^>]*>", "-", text)
        text = re.sub(r"<[^>]+>", "", re.sub(r"<w:(?:br|cr)\b[^>]*>", "\n", text))
        rows = [" ".join(x.split()) for x in html.unescape(text).split("\n")]
        item = re.search(r'<w:numPr>|<w:pStyle w:val="List(?:Bullet|Number)', p)
        out.append(("• " if item else "") + "\n".join(rows))
    return "\n\n".join(out)


def extract_text(path: str, name: str = "") -> tuple[str, str]:
    """(text, method) from a PDF, a .docx or a text file; ('', 'none') where nothing readable."""
    try:
        ext = _sort(path, name)
        if ext in (".txt", ".md", ".csv", ".json", ".htm", ".html"):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                t = fh.read(MAX_TEXT)
            return (html.unescape(re.sub(r"<[^>]+>", " ", t)) if ext in (".htm", ".html") else t), "text"
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                return _word(z.read("word/document.xml").decode("utf-8", "replace"))[:MAX_TEXT], "docx"
        if ext == ".pdf":
            t = ""
            try:
                import pypdf
                with open(path, "rb") as fh:
                    r = pypdf.PdfReader(fh)
                    t = "\n".join((p.extract_text() or "") for p in r.pages[:400])
            except Exception:
                t = ""
            if len(t.strip()) < 50:
                try:
                    out = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=60)
                    t2 = out.stdout.decode("utf-8", "replace")
                    if len(t2.strip()) > len(t.strip()):
                        t = t2
                        return t[:MAX_TEXT], "pdftotext"
                except Exception:
                    pass
            return (t[:MAX_TEXT], "pypdf" if t.strip() else "none")
    except Exception:
        return "", "none"
    return "", "none"


def guess_kind(name: str, text: str) -> str:
    n = (name or "").lower(); t = (text or "")[:20000].lower()
    kinds = (("title", ("title commitment", "schedule b", "commitment for title")),
             ("survey", ("alta", "land title survey", "boundary survey", "surveyor")),
             ("phase1", ("phase i", "environmental site assessment", "astm e1527")),
             ("geotech", ("geotechnical", "boring log", "borings")),
             ("utility", ("hosting capacity", "interconnection", "substation", "megawatt", " mw ")),
             ("water", ("groundwater", "acre-feet", "conservation district", "will-serve", "will serve")),
             ("zoning", ("zoning", "rezoning", "land use", "specific use permit")),
             ("appraisal", ("appraisal report", "appraised value")))
    named = [k for k, words in kinds if any(w in n for w in words)]
    if not named and re.search(r"(?:this is to|hereby|undersigned) certif(?:y|ies)[^.]{0,250}\bsurvey", t):
        return "survey"                                      # which names the commitment and its Schedule B as often
    return (named + [k for k, words in kinds if sum(t.count(w) for w in words) >= 2] + ["other"])[0]


def _mentions(kind: str, key: str, pat: str, t: str) -> tuple[list[re.Match], list[re.Match]]:
    """What a rule matches in a paper: told as so, and not."""
    rule, at = re.compile(pat, re.I), 0
    so: list[re.Match] = []; not_so: list[re.Match] = []
    for _ in range(MOST):
        m = rule.search(t, at)
        if not m:
            break
        at = m.end()
        if is_so(PAPERS[kind].ASKED, kind, key, pat, t, m):
            so.append(m); continue
        not_so.append(m)
        # "no easement was found; the pipeline easement": a match over two things, the second still to be read
        cut = re.search(r"[;,]|\b(?:and|n?or|but|save|except)\b", m[0], re.I) if "{0,80}" in pat else None
        at = m.start() + cut.end() if cut else at
    return so, not_so


def _quoted(t: str, m: re.Match) -> str:
    """The words of a finding with some before and after, from its sentence's beginning where that is near."""
    a, b = m.span()
    s = bounds(t, a, b)[0]
    top = max(s, a - 60)
    if top > s:                                              # (whole words at both ends)
        top = t.find(" ", top, a) + 1 or top
    end = min(b + 100, max(b, top + EXCERPT))
    if end < len(t):
        end = max(t.rfind(" ", b, end), t.rfind("\n", b, end), b)
    return " ".join(t[top:end].split())[:EXCERPT]


# a sentence that needs none beside it to say that a thing is not so
_SETTLED = re.compile(rf"{DENIER.pattern}|\b(?:none|deleted|omitted|released|expired|terminated|if any)\b", re.I)


def _in_its_words(t: str, m: re.Match) -> str:
    """What a paper says of a thing that it names and that is no finding: the sentence, with the words over the list
    where it is a list's item, and with what follows where nothing in it denies the thing ("Landfills", and "None
    observed" on the next line)."""
    a, b = m.span()
    s, e = bounds(t, a, b)
    over = leads(t, a, s, e) or leads(t, a, s, e, SCOPE)
    if not (over or _SETTLED.search(t[s:e])):                # "Landfills", and on the next line "None observed"
        no = _SETTLED.search(t, e, b + 130)
        e = bounds(t, *no.span())[1] if no else len(t)
    top, end = max(s, a - 170), min(e + 1, b + 130)
    if top > s:                                              # of a long sentence whole words, and those that deny it
        top = t.find(" ", top, a) + 1 or top
        no = [d for d in DENIER.finditer(t, s, a) if d.start() < top]
        if no and not over and not DENIER.search(t[top:a]):
            over = t[max(s, t.rfind(" ", s, max(s, no[-1].start() - 50)) + 1):t.find(" ", no[-1].end() + 25, a)]
    if end == b + 130:
        end = max(t.rfind(" ", b, end), b)
    said = " ".join(re.sub(r"^\W+", "", t[top:end]).split())
    if over and over not in t[top:end]:
        said = f"{' '.join(over[-160:].split())} … {said}"
    return said[:3 * EXCERPT]


def read(kind: str, text: str) -> tuple[list[dict], list[dict]]:
    """What a paper of this kind says of the things the room looks for: the findings, one a rule with its count and
    first excerpt; and what is named in it and is no finding, since the paper says that it is not so, or only names
    it. The second is for a person to look over: a rule about words can be wrong."""
    t = prose(text or "")
    if not t.strip():
        return [], []
    out: list[dict] = []; passed: list[dict] = []; clean: dict = {}; clear = False
    for k, key, label, sev, pat in PAPERS[kind].RULES:
        if k not in ("*", kind):
            continue
        so, not_so = _mentions(kind, key, pat, t)
        if key == "clean":                                   # told once, and only where no condition is
            clean = {"key": key, "label": label, "severity": sev, "count": 1, "excerpt": ""}; clear = clear or bool(so)
            continue
        if key == "rec":
            clear = clear or any(paper_phase1.clear(pat, t, m) for m in not_so)
        row = {"key": key, "label": label, "severity": sev}
        if so:
            out.append({**row, "count": len(so), "excerpt": _quoted(t, so[0])})
        elif not_so:
            passed.append({**row, "count": len(not_so), "excerpt": _in_its_words(t, not_so[0])})
    if clear and not any(f["key"] in ("rec", "crec") for f in out):
        out.append(clean)
    order = {s: i for i, s in enumerate(SEVERITY)}
    for rows in (out, passed):
        rows.sort(key=lambda f: (order.get(f["severity"], 9), -f["count"]))
    return out, passed


def findings(kind: str, text: str) -> list[dict]:
    """What the room finds in a paper: the first half of `read`."""
    return read(kind, text)[0]


def summary(fs: list[dict], hidden: int = 0) -> dict:
    """The findings by severity, and in a line; `hidden` counts the ones a presentation does not show (present.room)."""
    c = {s: sum(1 for f in fs if f["severity"] == s) for s in SEVERITY}
    bits = [f"{c[s]} {s}" for s in ("blocking", "material", "minor") if c[s]]
    if c["good"]:
        bits.append(f"{c['good']} in the buyer's favour")
    if hidden:
        bits.append(f"{hidden} not shown in this presentation")
    return {**c, "line": ", ".join(bits) if bits else "nothing the reader flags"}


def overlay(docs: list[dict]) -> dict:
    """What the readiness engine reads: the findings across the room by severity, deduplicated by label."""
    if not docs:
        return {}
    out: dict = {"diligence.docs": len(docs), "diligence.kinds": sorted({d.get("kind") or "other" for d in docs})}
    for sev in SEVERITY:
        labels: list[str] = []
        for d in docs:
            for f in d.get("findings") or []:
                if f["severity"] == sev and f["label"] not in labels:
                    labels.append(f"{f['label']} ({KINDS.get(d.get('kind') or 'other', 'document')})")
        out[f"diligence.{sev}"] = labels
    out["diligence.unread"] = [d.get("name") for d in docs if (d.get("text_chars") or 0) < 50]
    return out


def lines(docs: list[dict]) -> list[str]:
    """For the memo: each document's kind, date and its findings' labels — never an excerpt."""
    out = []
    for d in docs:
        fs = d.get("findings") or []
        s = summary(fs, d.get("not_shown") or 0)
        line = f"{KINDS.get(d.get('kind') or 'other', 'document')} ({d.get('uploaded_on') or ''}): {s['line']}"
        if fs:
            line += " — " + "; ".join(f"{f['label']}" + (f" ×{f['count']}" if f["count"] > 1 else "") for f in fs[:8])
        if (d.get("text_chars") or 0) < 50:
            line += " — no text layer read; a scan needs OCR before the room can read it"
        out.append(line)
    return out
