"""Parse each lease's royalty and depth terms into structured rules (table lease_rule, schema/060).

No API calls: rules over the lease reader's extracted terms (lease_terms) and, where the depth
clause was saved only as a fragment, windows of the lease's own OCR text.

Input TSV columns: instrument_id, county_fips, royalty, depth_clause, depth_terms, granted, pugh_terms, win,
  and (v2) continuous_development, cd_terms, shut_in_clause, cessation_days, win2 (OCR windows around
  continuous-operations, shut-in and cessation wording), win3 (windows around the continuous development
  between-wells sentence). Missing v2 columns are treated as empty.
Output TSV: one row per lease, columns in OUT_COLS. Every row carries RULE_VERSION and the ids of the
rules (RULES) that produced its values, so a change in the parser can be traced lease by lease.
Usage: python lease_rule_parse.py in.tsv out.tsv
"""
import csv, re, sys
from fractions import Fraction

csv.field_size_limit(10 ** 9)

OUT_COLS = ["instrument_id", "county_fips", "roy_text", "roy_main", "roy_min", "roy_max", "roy_oil", "roy_gas",
            "roy_note", "grant_top_ft", "grant_bottom_ft", "grant_top_fm", "grant_bottom_fm", "grant_quote",
            "sev_ref", "sev_base", "sev_strat", "sev_offset_ft", "sev_offset_stated", "sev_quote", "sev_source",
            "sev_conf", "depth_status",
            "sev_trigger", "sev_trigger_years", "sev_trigger_quote", "cd_clause", "cd_days", "ops_clause", "ops_days",
            "shut_in", "cess_days", "savings_src", "rule_ids", "rule_version"]

RULE_VERSION = "2026-11-05.1"

# The rules library. Each id is recorded on the lease_rule rows it produced (rule_ids) and served by
# GET /api/app/depth-rules. Change a rule's behaviour -> bump RULE_VERSION and say what changed in `since`.
RULES = [
    dict(id="ROY-MAIN", kind="royalty", reads="royalty as the reader extracted it",
         means="The first fraction or percentage before 'additional', 'plus' or 'if pooled' is the lease royalty; the others set its range."),
    dict(id="GR-FT-RANGE", kind="granted depths", reads="granted depths", means="'From X feet to Y feet': the lease covers only that interval."),
    dict(id="GR-SURF-FT", kind="granted depths", reads="granted depths", means="'Surface to X feet': the lease covers only depths down to X."),
    dict(id="GR-BELOW-FT", kind="granted depths", reads="granted depths", means="'Below X feet': the lease covers only depths below X."),
    dict(id="GR-SURF-FM", kind="granted depths", reads="granted depths", means="'Surface to the base of <formation>': covers down to that formation's base on this tract."),
    dict(id="GR-FM", kind="granted depths", reads="granted depths", means="'From the top/base of <formation>' (to the base of another): covers only that stratigraphic interval."),
    dict(id="GR-AMEND-ALL", kind="granted depths", reads="granted depths", means="An amendment that removes a depth limit ('without depth limitation') is not a grant of limited depths."),
    dict(id="SEV-REF-PERF", kind="depth severance", reads="depth clause", means="Measured from the deepest producing perforation."),
    dict(id="SEV-REF-PEN", kind="depth severance", reads="depth clause", means="Measured from the deepest formation penetrated by a well."),
    dict(id="SEV-REF-TD", kind="depth severance", reads="depth clause", means="Measured from the deepest depth drilled (total depth)."),
    dict(id="SEV-REF-PROD", kind="depth severance", reads="depth clause", means="Measured from the deepest producing formation, zone, horizon or interval."),
    dict(id="SEV-OFF-FT", kind="depth severance", reads="depth clause", means="Stated footage below the reference ('100 feet below'); fixed depths below the surface are ignored and offsets over 500 ft rejected."),
    dict(id="SEV-OFF-WORD", kind="depth severance", reads="depth clause", means="Footage written in words ('one hundred feet below')."),
    dict(id="SEV-OFF-ZERO", kind="depth severance", reads="depth clause", means="'To the base of the deepest ...' / 'below, but not above': no offset, the reference itself (footage inferred, medium confidence)."),
    dict(id="SEV-BASE", kind="depth severance", reads="depth clause", means="Measured from the BASE of the reference formation."),
    dict(id="SEV-STRAT", kind="depth severance", reads="depth clause", means="'Stratigraphic equivalent': the line follows the formation across the tract instead of one footage."),
    dict(id="TRG-LATER", kind="when the depth clause applies", reads="depth and Pugh clauses",
         means="Applies at the later of the end of the primary term and the end of continuous development."),
    dict(id="TRG-CD", kind="when the depth clause applies", reads="depth and Pugh clauses", means="Applies when the continuous development program ends."),
    dict(id="TRG-YEARS", kind="when the depth clause applies", reads="depth and Pugh clauses", means="Applies a stated number of years after the lease date or the end of the term."),
    dict(id="TRG-PT", kind="when the depth clause applies", reads="depth and Pugh clauses", means="Applies at the end of the primary term."),
    dict(id="TRG-UNSTATED", kind="when the depth clause applies", reads="depth and Pugh clauses",
         means="Timing not stated in the text read; treated as the end of the primary term and flagged."),
    dict(id="CD-1", kind="savings clause", reads="continuous development terms, lease text",
         means="Continuous development / drilling program clause; the days allowed between wells are read where stated."),
    dict(id="CD-DAYS", kind="savings clause", reads="lease text around the continuous development sentence",
         means="Days allowed between wells, from the CD sentence ('not more than 180 days shall elapse between the completion of one well and the commencement of the next'); the count must sit just before the between-wells wording or follow 'within N days after completion of the prior well'."),
    dict(id="OPS-1", kind="savings clause", reads="lease text",
         means="Continuous operations: drilling or reworking at the end of the term keeps the lease while no more than N days elapse between operations."),
    dict(id="SI-1", kind="savings clause", reads="shut-in terms, lease text", means="Shut-in royalty clause present."),
    dict(id="CESS-1", kind="savings clause", reads="cessation days, lease text", means="Cessation of production clause; days allowed to restore production read where stated."),
]
RULE_IDS = {r["id"] for r in RULES}

FORMATIONS = ["san andres", "clearfork", "clear fork", "glorieta", "yates", "queen", "grayburg", "capitan",
              "upper spraberry", "middle spraberry", "lower spraberry", "jo mill", "spraberry", "sprayberry", "dean", "wolfcamp", "wolfberry", "cline", "pennsylvanian", "strawn",
              "atoka", "mississippian", "barnett", "woodford", "devonian", "silurian", "fusselman", "montoya",
              "ellenburger", "wichita albany", "tubb", "drinkard", "abo", "bone spring", "delaware", "cherry canyon"]
FM_RE = "(" + "|".join(sorted(FORMATIONS, key=len, reverse=True)) + ")"
WORDNUM = {"fifty": 50, "one hundred": 100, "two hundred": 200, "three hundred": 300, "five hundred": 500,
           "one-hundred": 100, "hundred": 100, "twenty-five": 25, "seventy-five": 75, "one hundred fifty": 150}


def norm(s):
    s = (s or "").replace("’", "'").replace("‘", "'").replace("°", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip()


def ftnum(x):
    try:
        return int(x.replace(",", ""))
    except Exception:
        return None


# ---------------------------------------------------------------- royalty
def parse_royalty(text):
    t = norm(text).lower()
    if not t:
        return {}
    cut = re.search(r"\b(additional|plus|if pooled|in addition)\b", t)
    main_part = t[:cut.start()] if cut else t
    note = t[cut.start():] if cut else ""
    vals = []  # (pos, value)
    for m in re.finditer(r"(\d+)\s+(\d)\s*/\s*(\d)\s*%", main_part):            # 22 1/2%
        vals.append((m.start(), (int(m.group(1)) + int(m.group(2)) / int(m.group(3))) / 100, m.end()))
    taken = [(a, c) for a, _, c in vals]
    def free(a, b): return not any(a < y and b > x for x, y in taken)
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*%", main_part):
        if free(m.start(), m.end()): vals.append((m.start(), float(m.group(1)) / 100, m.end()))
    for m in re.finditer(r"(?<![\d.])(\d{1,3})\s*/\s*(\d{1,3})(?![\d])", main_part):
        if free(m.start(), m.end()) and m.group(2) != "8" or (m.group(2) == "8" and m.group(1) != "8"):
            if free(m.start(), m.end()): vals.append((m.start(), int(m.group(1)) / int(m.group(2)), m.end()))
    for m in re.finditer(r"(?<![\d/])0\.(\d{2,6})(?![\d/])", main_part):
        if free(m.start(), m.end()): vals.append((m.start(), float("0." + m.group(1)), m.end()))
    vals = sorted([v for v in vals if 0.01 <= v[1] <= 0.5], key=lambda v: v[0])
    if not vals:
        return dict(roy_text=norm(text), roy_note="no fraction read")
    uniq = []
    for v in vals:
        if not any(abs(v[1] - u[1]) < 1e-6 for u in uniq): uniq.append(v)
    out = dict(roy_text=norm(text), roy_main=uniq[0][1], roy_min=min(u[1] for u in uniq), roy_max=max(u[1] for u in uniq))
    # oil / gas labels: the label nearest after or before each value
    for pos, v, end in uniq:
        after = re.split(r"[\d;]", main_part[end:end + 30])[0]; before = re.split(r"[\d;]", main_part[max(0, pos - 20):pos])[-1]
        if re.search(r"\boil\b", after) or re.search(r"\boil\b\W*$", before): out.setdefault("roy_oil", v)
        if re.search(r"\bgas\b", after) or re.search(r"\bgas\b\W*$", before): out.setdefault("roy_gas", v)
    notes = []
    if len(uniq) > 1: notes.append("several rates")
    if re.search(FM_RE, main_part) or "formation" in main_part: notes.append("rate varies by formation")
    if note: notes.append(note[:120])
    out["roy_note"] = "; ".join(notes)
    return out


# ---------------------------------------------------------------- granted depths (fixed)
REL_AFTER = re.compile(r"^[^.;]{0,25}?(?:below|beneath)\s+(?:the\s+)?(?:stratigraphic equivalent of the\s+)?(?:base of the\s+)?(?:deepest|total depth|then deepest|base of the dean|base of the wolfcamp|base of)")


def parse_grant(text, hits=None):
    """Fixed depths the lease covers from the start ('surface to 4,000 feet', 'below 8,500 feet',
    'surface to the base of the Spraberry'). Depths tied to production are severance clauses, not grants."""
    hits = hits if hits is not None else []
    t = norm(text)
    tl = t.lower()
    if not tl or re.fullmatch(r"(all depths?|all lands and depths.*)", tl):
        return {}
    if re.search(r"without (?:any )?depth limit|depth limitation (?:is|was) (?:hereby )?(?:deleted|removed)|to cover all depths|amended to all depths|ratified as to all (?:acreage and )?depths", tl):
        hits.append("GR-AMEND-ALL")
        return {}   # an amendment that removes a depth limit is not a grant of limited depths
    out = {}
    m = re.match(r"^(?:limited to (?:that interval |those depths )?)?from (?:a (?:subsurface )?depth (?:stratigraphically equivalent to |of )?)?([\d,]{3,6})\s*(?:feet|foot|ft\b|')", tl)
    if m and ftnum(m.group(1)) and ftnum(m.group(1)) >= 500:
        out["grant_top_ft"] = ftnum(m.group(1))
        m2 = re.search(r"to (?:a depth (?:stratigraphically equivalent to |of )?)?([\d,]{3,6})\s*(?:feet|foot|ft\b|')", tl[m.end():])
        if m2 and ftnum(m2.group(1)) and ftnum(m2.group(1)) > out["grant_top_ft"]: out["grant_bottom_ft"] = ftnum(m2.group(1))
        out["grant_quote"] = t[:240]
        hits.append("GR-FT-RANGE")
        return out
    for m in re.finditer(r"surface[^.;]{0,60}?(?:to|down to|through)\b[^.;]{0,40}?([\d,]{3,6})\s*(?:feet|foot|ft\b|')", tl):
        v = ftnum(m.group(1))
        if v and v >= 500 and not REL_AFTER.match(tl[m.end():]): out["grant_bottom_ft"] = v; hits.append("GR-SURF-FT"); break
    if "grant_bottom_ft" not in out:
        for m in re.finditer(r"(?:rights|depths|all depths)?\s*(?:below|beneath|deeper than)\s+(?:a (?:subsurface )?depth (?:of\s+)?)?([\d,]{3,6})\s*(?:feet|foot|ft\b|')", tl):
            v = ftnum(m.group(1))
            if v and v >= 500 and not REL_AFTER.match(tl[m.end():]): out["grant_top_ft"] = v; hits.append("GR-BELOW-FT"); break
    m = re.search(r"surface[^.;]{0,60}?(?:to|down to|through)\b[^.;]{0,30}?base of (?:the )?" + FM_RE, tl)
    if m and not re.search(r"deepest", tl[max(0, m.start() - 5):m.end()]): out["grant_bottom_fm"] = "base " + m.group(1).replace("sprayberry", "spraberry"); hits.append("GR-SURF-FM")
    m = re.search(r"(?<!feet )(?<!foot )(?<!' )(?:from|below) (?:the )?(?:stratigraphic equivalent of the )?(top|base) of (?:the )?" + FM_RE, tl)
    if m and "grant_bottom_fm" not in out and not re.search(r"\d\s*(?:feet|foot|ft|')\s*$", tl[max(0, m.start() - 14):m.start()]):
        out["grant_top_fm"] = m.group(1) + " " + m.group(2).replace("sprayberry", "spraberry"); hits.append("GR-FM")
        m2 = re.search(r"to (?:the )?(?:base|top) of (?:the )?" + FM_RE, tl[m.end():])
        if m2: out["grant_bottom_fm"] = "base " + m2.group(1).replace("sprayberry", "spraberry")
    if out: out["grant_quote"] = t[:240]
    return out


# ---------------------------------------------------------------- depth severance (relative to production)
REF_ID = {"perforation": "SEV-REF-PERF", "formation_penetrated": "SEV-REF-PEN", "depth_drilled": "SEV-REF-TD",
          "producing_formation": "SEV-REF-PROD"}
REF_RULES = [
    ("perforation", r"perforat"),
    ("formation_penetrated", r"formation penetrated|penetrated in any well|deepest formation penetrated"),
    ("depth_drilled", r"depth drilled|total depth|depth attained|deepest well|depth reached|deepest depth (?:of|in|at)|drilled depth|cemented|depth penetrated"),
    ("producing_formation", r"producing formation|productive formation|formation from which|producing horizon|productive horizon|producing zone|productive zone|producing interval|productive interval|designated field|producing reservoir|from which (?:commercial )?production|producing depth|productive depth|deepest formation|deepest zone|deepest horizon"),
]


def parse_offset(s):
    """Footage held below the reference: '100 feet (100') below the deepest ...'. Ignores fixed depths
    ('8,190 feet beneath the surface') and anything over 500 ft, which is never a severance offset."""
    for m in re.finditer(r"(\d[\d,]{0,4})\s*(?:\(\s*[\d,]+\s*'?\s*\)\s*)?[-\s.]*(?:feet|foot|ft\.?|')[\s.)]*(?:below|beneath|under)\b(?!\s+(?:the\s+)?(?:surface|ground))", s):
        v = ftnum(m.group(1))
        if v is not None and v <= 500: return v, "SEV-OFF-FT"
    for m in re.finditer(r"\b(one hundred fifty|one[- ]hundred|two hundred|three hundred|five hundred|fifty|seventy-five|twenty-five)\b\s*(?:\(\s*[\d,]+\s*'?\s*\)\s*)?[-\s.]*(?:feet|foot|ft\.?|')?\s*(?:\(\s*[\d,]+\s*'?\s*\)\s*)?(?:feet|foot)?[\s.)]*(?:below|beneath|under)\b(?!\s+(?:the\s+)?(?:surface|ground))", s):
        return WORDNUM.get(m.group(1).replace("one-hundred", "one hundred"), WORDNUM.get(m.group(1))), "SEV-OFF-WORD"
    return None, None


def parse_sev(text):
    s = norm(text).lower()
    if not s: return None
    ref = None
    for name, rx in REF_RULES:
        if re.search(rx, s): ref = name; break
    if not ref: return None
    off, off_rule = parse_offset(s)
    stated = off is not None
    if off is None:
        # "save and except from the surface to the base of the deepest formation" / "below, but not above, the deepest formation"
        if re.search(r"(to|below,? but not above,?) (?:the )?(?:stratigraphic equivalent of the )?(base of the )?deepest", s): off = 0
        elif re.search(r"(?<!feet )(?<!foot )(?<!') below (?:a depth (?:of|beginning at) )?(?:the )?(?:stratigraphic equivalent of )?(?:the )?(?:base of )?(?:the )?(?:then )?deepest", s) and not re.search(r"\d\s*(feet|foot|')", s): off = 0
        if off == 0: off_rule = "SEV-OFF-ZERO"
    return dict(_rules=[REF_ID[ref]] + ([off_rule] if off_rule else []), sev_ref=ref, sev_base=bool(re.search(r"base of (?:the )?(?:deepest|any|such)", s)) or ref in ("producing_formation", "formation_penetrated") and "base" in s,
                sev_strat="stratigraphic" in s, sev_offset_ft=off, sev_offset_stated=stated)


def best_sev(depth_terms, wins):
    cands = []
    if depth_terms:
        r = parse_sev(depth_terms)
        if r: cands.append((r, norm(depth_terms), "reader"))
    for w in (wins or "").split(" ||| "):
        w = norm(w)
        if not w: continue
        # cut the window to the sentence(s) around the depth words
        m = re.search(r"(below|beneath|deeper than|down to)[^.]{0,80}(deepest|total depth|base of|perforat|stratigraphic)", w, re.I)
        if not m: continue
        a = max(0, w.rfind(".", 0, max(0, m.start() - 40)) + 1); a = max(a, m.start() - 330)
        b = w.find(".", m.end()); b = len(w) if b < 0 else b + 1
        seg = w[a:b].strip()
        r = parse_sev(seg)
        if r: cands.append((r, seg[:420], "ocr"))
    if not cands: return {}
    def score(c):
        r, _, src = c
        return (r["sev_offset_stated"], r["sev_offset_ft"] is not None, src == "reader")
    r, q, src = max(cands, key=score)
    conf = "high" if r["sev_offset_stated"] else ("medium" if r["sev_offset_ft"] is not None else "low")
    return dict(r, sev_quote=q, sev_source=src, sev_conf=conf)


# ---------------------------------------------------------------- when the depth clause applies, and savings clauses
CD_RX = r"continuous(?:ly)?\s+(?:drilling|development|operations?)|(?:drilling|development) program"
DAYWORD = {"thirty": 30, "forty-five": 45, "forty five": 45, "sixty": 60, "seventy-five": 75, "ninety": 90,
           "one hundred twenty": 120, "one hundred and twenty": 120, "one hundred fifty": 150, "one hundred and fifty": 150,
           "one hundred eighty": 180, "one hundred and eighty": 180, "two hundred seventy": 270, "three hundred sixty-five": 365}
YEARWORD = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def days_in(s):
    """The first day count in a clause: '180 days', '(120) days', 'one hundred twenty (120) consecutive days'."""
    for m in re.finditer(r"\(?\s*(\d{2,3})\s*\)?\s*(?:consecutive\s+|calendar\s+)?days", s or ""):
        v = int(m.group(1))
        if 15 <= v <= 730: return v
    m = re.search(r"\b(" + "|".join(sorted(DAYWORD, key=len, reverse=True)) + r")\b\s*(?:consecutive\s+|calendar\s+)?days", (s or "").lower())
    return DAYWORD[m.group(1)] if m else None


CD_PHRASE = re.compile(r"between\s+(?:the\s+)?(?:completion|drilling|plugging|release)[^.;]{0,80}?(?:one|a|any|each|the)\s+(?:such\s+)?(?:\w+\s+){0,3}well|between\s+wells|(?:commencement|spudding)[^.;]{0,40}?(?:next|another|additional|succeeding|subsequent)\s+(?:\w+\s+){0,3}well|from\s+the\s+completion\s+of\s+one\s+well\s+to", re.I)
DAYS_RX = r"\(?\s*(\d{2,3})\s*\)?\s*(?:consecutive\s+|calendar\s+)?days"


def cd_days_from_text(seg):
    """Days between wells in a continuous development sentence. The count must sit within ~140 characters
    before the between-wells wording, in an 'elapse / lapse / period / cessation of more than' frame, or follow
    'within N days after the completion of the prior well'. Returns (days, quote) or (None, None)."""
    s = norm(seg)
    for m in CD_PHRASE.finditer(s):
        pre = s[max(0, m.start() - 140): m.start()]
        hits = list(re.finditer(DAYS_RX, pre, re.I))
        if hits and re.search(r"elaps|lapse|period|cessation|more than|exceed|in excess", pre[max(0, hits[-1].start() - 60):] + s[m.start() - 20 if m.start() >= 20 else 0:m.start()], re.I):
            v = int(hits[-1].group(1))
            if 15 <= v <= 365: return v, s[max(0, m.start() - 140): m.end() + 40]
        post = s[m.start(): m.end() + 200]
        w = re.search(r"within\s+[a-z \-]{0,40}" + DAYS_RX + r"\s+(?:after|from|following)\s+(?:the\s+)?(?:date of\s+)?(?:completion|abandonment|plugging|release)", post, re.I) or \
            re.search(r"within\s+[a-z \-]{0,40}" + DAYS_RX + r"\s+(?:after|from|following)\s+(?:the\s+)?(?:date of\s+)?(?:completion|abandonment|plugging|release)[^.;]{0,40}(?:prior|previous|preceding|last|such|each)\s+well", s[max(0, m.start() - 160): m.end()], re.I)
        if w:
            v = int(w.group(1))
            if 15 <= v <= 365: return v, s[max(0, m.start() - 140): m.end() + 120]
    return None, None


def parse_trigger(texts):
    """When a depth severance takes effect, from the depth and Pugh clauses' own words."""
    s = norm(" ".join(t for t in texts if t)).lower()
    if not s: return dict(sev_trigger="unstated", _rules=["TRG-UNSTATED"])
    cd = re.search(CD_RX, s)
    pt = re.search(r"(?:end|expiration|termination|expiry)\s+of\s+(?:the\s+|said\s+)?(?:primary term|pt)\b|after\s+(?:the\s+)?primary term|primary term\s+(?:has\s+)?expire", s)
    later = re.search(r"whichever\s+(?:is|occurs|shall occur|last occurs|is the)\s+(?:the\s+)?(?:later|last)|whichever\s+(?:shall\s+)?last\s+occur|\(\s*(?:whichever is\s+)?later\s*\)|\bor\s+later\b", s)
    yrs = re.search(r"\b(\d{1,2}|" + "|".join(YEARWORD) + r")\s*(?:\(\s*\d+\s*\)\s*)?years?\s+(?:after|from|following)\s+(?:the\s+)?(date hereof|date of this lease|effective date|expiration|end)", s)
    q = lambda m: s[max(0, m.start() - 120): m.end() + 60]
    if cd and (later or pt):
        return dict(sev_trigger="later_of_term_or_cd", sev_trigger_quote=q(cd), _rules=["TRG-LATER"])
    if cd:
        return dict(sev_trigger="end_of_cd", sev_trigger_quote=q(cd), _rules=["TRG-CD"])
    if yrs:
        n = yrs.group(1); n = int(n) if n.isdigit() else YEARWORD[n]
        return dict(sev_trigger="years_after_date" if "date" in yrs.group(2) else "years_after_term", sev_trigger_years=n,
                    sev_trigger_quote=q(yrs), _rules=["TRG-YEARS"])
    if pt:
        return dict(sev_trigger="primary_term", sev_trigger_quote=q(pt), _rules=["TRG-PT"])
    return dict(sev_trigger="unstated", _rules=["TRG-UNSTATED"])


def parse_savings(r):
    """Continuous development, continuous operations, shut-in and cessation clauses: from the reader's fields
    where it read them, else from OCR windows around those words. Absence is never asserted (left empty)."""
    out, rules, src = {}, [], set()
    tf = lambda v: (v or "").lower() in ("t", "true", "1")
    segs = []
    for w in (r.get("win2") or "").split(" ||| "):
        w = norm(w)
        if w: segs += [x.strip() for x in re.split(r"(?<=[.;])\s+", w) if x.strip()]
    def seg_with(rx):
        return [x for x in segs if re.search(rx, x, re.I)]
    # continuous development
    cdt = norm(r.get("cd_terms"))
    cd_segs = seg_with(CD_RX)
    if tf(r.get("continuous_development")) or cdt:
        out["cd_clause"] = True; src.add("reader")
        out["cd_days"] = days_in(cdt) or next((days_in(x) for x in cd_segs if days_in(x)), None)
    elif cd_segs:
        out["cd_clause"] = True; src.add("ocr"); out["cd_days"] = next((days_in(x) for x in cd_segs if days_in(x)), None)
    if out.get("cd_clause"):
        rules.append("CD-1")
        if not out.get("cd_days"):
            for w in [cdt] + (r.get("win3") or "").split(" ||| ") + [x for x in segs]:
                v, _q = cd_days_from_text(w)
                if v: out["cd_days"] = v; rules.append("CD-DAYS"); break
    # continuous operations (drilling or reworking at the end of the term)
    ops = seg_with(r"(?:drilling|reworking|re-working|operations for drilling)[^.;]{0,160}(?:cessation|lapse|elapse|cease|discontinu)|(?:cessation|lapse)[^.;]{0,80}(?:drilling|reworking) operations")
    if ops:
        out["ops_clause"] = True; src.add("ocr"); out["ops_days"] = next((days_in(x) for x in ops if days_in(x)), None); rules.append("OPS-1")
    # shut-in
    if tf(r.get("shut_in_clause")):
        out["shut_in"] = True; src.add("reader")
    elif seg_with(r"shut[- ]?in[^.;]{0,120}(?:royalt|payment|gas well|well)"):
        out["shut_in"] = True; src.add("ocr")
    if out.get("shut_in"): rules.append("SI-1")
    # cessation of production
    cd_read = r.get("cessation_days")
    try: cd_read = int(float(cd_read)) if cd_read not in (None, "") else None
    except ValueError: cd_read = None
    if cd_read:
        out["cess_days"] = cd_read; src.add("reader"); rules.append("CESS-1")
    else:
        cs = seg_with(r"(?:cease|cessation|ceases)[^.;]{0,60}production|production[^.;]{0,80}(?:cease|cessation|ceases)")
        v = next((days_in(x) for x in cs if days_in(x)), None)
        if v: out["cess_days"] = v; src.add("ocr"); rules.append("CESS-1")
    if src: out["savings_src"] = "+".join(sorted(src))
    out["_rules"] = rules
    return out


def main(inp, outp):
    w = csv.DictWriter(open(outp, "w", newline="", encoding="utf-8"), fieldnames=OUT_COLS, delimiter="\t", extrasaction="ignore")
    w.writeheader()
    n = 0
    for r in csv.DictReader(open(inp, newline="", encoding="utf-8", errors="replace"), delimiter="\t"):
        o = dict(instrument_id=r["instrument_id"], county_fips=r["county_fips"])
        hits = []
        roy = parse_royalty(r.get("royalty"))
        if roy.get("roy_main") is not None: hits.append("ROY-MAIN")
        o.update(roy)
        g = parse_grant(r.get("granted"), hits) or (parse_grant(r.get("depth_terms"), hits) if re.search(r"(?i)limited|only covers|only as to|cover(?:s)? (?:only )?(?:the )?(?:rights|depths)", r.get("depth_terms") or "") else {})
        o.update(g)
        dc = (r.get("depth_clause") or "").lower() in ("t", "true", "1")
        sev = best_sev(r.get("depth_terms") if dc else "", r.get("win") if dc or not g else "") if (dc or r.get("win")) else {}
        if sev and not dc and sev["sev_conf"] == "low":
            sev = {}
        if sev:
            hits += sev.pop("_rules", [])
            if sev.get("sev_base"): hits.append("SEV-BASE")
            if sev.get("sev_strat"): hits.append("SEV-STRAT")
            trg = parse_trigger([sev.get("sev_quote"), r.get("depth_terms"), r.get("pugh_terms")])
            hits += trg.pop("_rules", [])
            if trg.get("sev_trigger_quote"): trg["sev_trigger_quote"] = trg["sev_trigger_quote"][:300]
            sev.update(trg)
        o.update(sev)
        sv = parse_savings(r)
        hits += sv.pop("_rules", [])
        o.update(sv)
        has_g = any(k in g for k in ("grant_top_ft", "grant_bottom_ft", "grant_top_fm", "grant_bottom_fm"))
        o["depth_status"] = ("both" if has_g and sev else "granted" if has_g else "severance" if sev else
                             "present_unparsed" if dc else "none")
        for k in ("sev_base", "sev_strat", "sev_offset_stated", "cd_clause", "ops_clause", "shut_in"):
            if k in o: o[k] = "t" if o[k] else "f"
        bad = [h for h in hits if h not in RULE_IDS]
        assert not bad, bad
        o["rule_ids"] = ",".join(dict.fromkeys(hits))
        o["rule_version"] = RULE_VERSION
        for k in ("roy_main", "roy_min", "roy_max", "roy_oil", "roy_gas"):
            if o.get(k) is not None: o[k] = "%.6f" % o[k]
        w.writerow(o); n += 1
    print("parsed", n)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
