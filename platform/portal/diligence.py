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
import os, re, subprocess, zipfile

KINDS = {"title": "Title commitment", "survey": "Survey", "phase1": "Phase I environmental site assessment", "geotech": "Geotechnical report",
         "utility": "Utility letter", "water": "Water or district letter", "zoning": "Zoning or entitlement letter", "appraisal": "Appraisal", "other": "Other document"}
SEVERITY = ("blocking", "material", "minor", "good")
MAX_TEXT = 2_000_000
EXCERPT = 160

# (kind, key, label, severity, pattern) — a rule fires once per document with the count of its matches and the first excerpt.
RULES: list[tuple[str, str, str, str, str]] = [
    ("title", "no_access", "no access of record — landlocked", "blocking", r"\b(no (legal |recorded )?access|landlocked|lack of (legal )?access)\b"),
    ("title", "lien", "a lien, judgment or lis pendens", "blocking", r"\b(lis pendens|judgment lien|tax lien|federal tax lien|abstract of judgment|mechanic'?s lien|deed of trust to secure)\b"),
    ("title", "pipeline_easement", "a pipeline easement", "material", r"\b(pipe ?line|gas line|crude|petroleum)\b[^.\n]{0,80}\b(easement|right[- ]of[- ]way)\b|\b(easement|right[- ]of[- ]way)\b[^.\n]{0,80}\b(pipe ?line|gas line)\b"),
    ("title", "transmission_easement", "a transmission-line easement", "material", r"\b(transmission|electric(al)? (line|transmission)|power line|oncor|aep|cps energy|centerpoint|lcra|electric coop)\b[^.\n]{0,80}\b(easement|right[- ]of[- ]way)\b|\b(easement|right[- ]of[- ]way)\b[^.\n]{0,80}\b(transmission|electric(al)? (line|transmission)|power line|oncor|aep|cps energy|centerpoint|lcra|electric coop)\b"),
    ("title", "minerals", "a mineral reservation or severed mineral estate", "material", r"\b(mineral (reservation|interest|estate|rights)|reserv(ed|ation|ing) (of )?(all )?(the )?(oil|gas|minerals)|oil,? gas(,)? and (other )?minerals|royalty interest|mineral lease)\b"),
    ("title", "surface_waiver", "a surface-use waiver on the minerals", "good", r"\b(surface (use )?waiver|waiver of surface (use|rights)|non-?participating royalty)\b"),
    ("title", "restrictions", "restrictive covenants or deed restrictions", "material", r"\b(restrictive covenants?|deed restrictions?|declaration of (covenants|restrictions)|use restrictions?)\b"),
    ("title", "og_lease", "an oil and gas lease of record", "material", r"\b(oil (and|&) gas lease|mineral lease dated)\b"),
    ("title", "encroachment", "an encroachment", "material", r"\bencroach(es|ment|ing)?\b"),
    ("title", "easement", "a utility, drainage or access easement", "minor", r"\b(utility|drainage|access|roadway|water ?line|sewer|telephone|communications?) (line )?easement\b"),
    ("survey", "encroachment", "an encroachment shown", "material", r"\bencroach(es|ment|ing)?\b"),
    ("survey", "gap", "a gap, overlap or hiatus at a boundary", "material", r"\b(gap|overlap|hiatus|conflict) (in|at|with|along) (the )?(boundary|line|adjoiner|deed)\b|\b(boundary|deed) (gap|overlap|conflict)\b"),
    ("survey", "no_access", "no access shown", "blocking", r"\b(no (visible |apparent |legal )?access)\b"),
    ("survey", "fence", "a fence off the line", "minor", r"\bfence[^.\n]{0,40}\b(off|not on|outside|inside|over) (the )?(line|boundary)\b"),
    ("survey", "flood", "a flood zone shown", "minor", r"\bzone (a|ae|ah|ao|v|ve)\b"),
    ("survey", "line_crossing", "a pipeline or power line crossing shown", "minor", r"\b(pipeline|power line|transmission line|overhead (electric|line))\b"),
    ("phase1", "rec", "a recognised environmental condition", "material", r"\b(recognized environmental condition|recognised environmental condition|\bREC\b(?!OMMEND))"),
    ("phase1", "crec", "a controlled recognised environmental condition", "material", r"\b(controlled recognized environmental condition|controlled REC|\bCREC\b)"),
    ("phase1", "hrec", "a historical recognised environmental condition", "minor", r"\b(historical recognized environmental condition|historical REC|\bHREC\b)"),
    ("phase1", "ust", "an underground storage tank", "material", r"\b(underground storage tank|\bUSTs?\b|above ?ground storage tank|\bASTs?\b)"),
    ("phase1", "landfill", "a landfill, dump or disposal area", "material", r"\b(landfill|dump(ing)? (site|area)|disposal (pit|area)|debris pile)\b"),
    ("phase1", "oilgas", "oil and gas wells or pits on or near the site", "material", r"\b(oil (and|&) gas well|plugged well|abandoned well|tank battery|saltwater disposal|mud pit)\b"),
    ("phase1", "acm", "asbestos or lead-based paint", "minor", r"\b(asbestos|lead[- ]based paint|\bACM\b)"),
    ("phase1", "clean", "no recognised environmental conditions", "good", r"\b(no (recognized|recognised) environmental conditions?|revealed no evidence of (any )?RECs?|no RECs? (were|was) identified)\b"),
    ("geotech", "expansive", "expansive clay — a stiffened or pier foundation", "material", r"\b(expansive (clay|soil)s?|high(ly)? plastic(ity)? clay|potential vertical rise|\bPVR\b|shrink[- ]swell)\b"),
    ("geotech", "fill", "undocumented fill", "material", r"\b(undocumented fill|uncontrolled fill|fill material of unknown)\b"),
    ("geotech", "groundwater", "groundwater encountered in the borings", "minor", r"\bgroundwater (was |were )?(encountered|observed|measured)\b"),
    ("geotech", "rock", "rock excavation", "minor", r"\b(rock excavation|bedrock|limestone (was )?encountered|hard rock)\b"),
    ("geotech", "piers", "drilled piers recommended", "minor", r"\b(drilled piers?|pier and beam|deep foundation)\b"),
    ("utility", "refused", "capacity refused or not available", "blocking", r"\b(capacity (is )?(not |un)available|cannot (be )?serve|unable to serve|no (available )?capacity|decline[sd]? to serve)\b"),
    ("utility", "capacity", "capacity stated in megawatts", "good", r"\b\d{1,4}(\.\d+)?\s?MW\b"),
    ("utility", "in_service", "an in-service date stated", "good", r"\b(in[- ]service|energi[sz]ed?|energization)\b[^.\n]{0,40}\b(20\d\d|q[1-4])\b"),
    ("utility", "study", "a study or deposit required first", "minor", r"\b(system impact study|facilities study|load study|study (fee|deposit)|interconnection study)\b"),
    ("water", "denied", "a permit denied or a moratorium", "blocking", r"\b(denied|moratorium|suspended|cannot be permitted|no new permits)\b"),
    ("water", "will_serve", "a will-serve commitment", "good", r"\bwill[- ]serve\b"),
    ("water", "afy", "acre-feet stated", "good", r"\b\d[\d,]*(\.\d+)?\s?(acre[- ]feet|acre[- ]ft|AF/yr|AFY)\b"),
    ("water", "spacing", "a spacing or production limit", "minor", r"\b(spacing (rule|requirement)|production limit|per[- ]acre (limit|allocation)|allowable production)\b"),
    ("zoning", "rezoning", "a rezoning required", "material", r"\b(rezon(e|ing) (is |would be )?(required|necessary|needed)|not (a )?permitted use|prohibited use|not permitted)\b"),
    ("zoning", "sup", "a specific use permit", "minor", r"\b(specific use permit|special use permit|conditional use permit|\bSUP\b|\bCUP\b)"),
    ("zoning", "by_right", "permitted by right", "good", r"\b(permitted (use )?by right|permitted use|allowed by right)\b"),
    ("zoning", "moratorium", "a moratorium", "blocking", r"\bmoratorium\b"),
    ("appraisal", "value", "a value stated", "good", r"\$\s?\d[\d,]{4,}"),
]
GENERIC: list[tuple[str, str, str, str, str]] = [
    ("*", "lis_pendens", "a lis pendens or litigation", "blocking", r"\b(lis pendens|pending litigation|lawsuit)\b"),
    ("*", "condemnation", "condemnation or eminent domain", "material", r"\b(condemnation|eminent domain)\b"),
]


def extract_text(path: str, name: str = "") -> tuple[str, str]:
    """(text, method) from a PDF, a .docx or a text file; ('', 'none') where nothing readable."""
    ext = os.path.splitext(name or path)[1].lower()
    try:
        if ext in (".txt", ".md", ".csv", ".json", ".htm", ".html"):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                t = fh.read(MAX_TEXT)
            return (re.sub(r"<[^>]+>", " ", t) if ext in (".htm", ".html") else t), "text"
        if ext == ".docx":
            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml").decode("utf-8", "replace")
            return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", xml))[:MAX_TEXT], "docx"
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
    for kind, words in (("title", ("title commitment", "schedule b", "commitment for title")), ("survey", ("alta", "land title survey", "boundary survey", "surveyor")),
                        ("phase1", ("phase i", "environmental site assessment", "astm e1527")), ("geotech", ("geotechnical", "boring log", "borings")),
                        ("utility", ("hosting capacity", "interconnection", "substation", "megawatt", " mw ")), ("water", ("groundwater", "acre-feet", "conservation district", "will-serve", "will serve")),
                        ("zoning", ("zoning", "rezoning", "land use", "specific use permit")), ("appraisal", ("appraisal report", "appraised value"))):
        if any(w in n for w in words) or sum(t.count(w) for w in words) >= 2:
            return kind
    return "other"


def findings(kind: str, text: str) -> list[dict]:
    """The rules that fire for this kind (and the generic ones): one finding each with its count and first excerpt."""
    t = text or ""
    if not t.strip():
        return []
    out = []
    for k, key, label, sev, pat in RULES + GENERIC:
        if k != "*" and k != kind:
            continue
        ms = list(re.finditer(pat, t, flags=re.I))
        if not ms:
            continue
        m = ms[0]
        a, b = max(0, m.start() - 60), min(len(t), m.end() + 100)
        ex = re.sub(r"\s+", " ", t[a:b]).strip()
        out.append({"key": key, "label": label, "severity": sev, "count": len(ms), "excerpt": ex[:EXCERPT]})
    order = {s: i for i, s in enumerate(SEVERITY)}
    out.sort(key=lambda f: (order.get(f["severity"], 9), -f["count"]))
    return out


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
