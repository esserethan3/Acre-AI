"""Rules engine: read the deciding terms of an oil and gas lease from (noisy) OCR text.

read_lease(text) -> dict with the lease_terms fields it can find, a per-field evidence map,
and an overall confidence ('high' | 'medium' | 'low'). Patterns tolerate common OCR damage
(l/1, o/0, rn/m, dropped letters); absence of a clause is only trusted on clean text, so a
missing Pugh or depth clause on poor OCR comes back as unknown (None) and the lease is queued
for the API reader.
"""
import re

NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
       "eleven": 11, "twelve": 12, "fifteen": 15, "eighteen": 18, "twenty": 20, "thirty": 30, "forty-five": 45, "forty five": 45,
       "sixty": 60, "ninety": 90, "one hundred twenty": 120, "one hundred eighty": 180, "one hundred and twenty": 120,
       "one hundred and eighty": 180, "thirty-six": 36, "twenty-four": 24}
FRAC = {"one-eighth": "1/8", "one eighth": "1/8", "three-sixteenths": "3/16", "three sixteenths": "3/16", "one-fifth": "1/5",
        "one fifth": "1/5", "one-fourth": "1/4", "one fourth": "1/4", "one-quarter": "1/4", "one quarter": "1/4",
        "twenty-five percent": "25%", "twenty five percent": "25%", "twenty percent": "20%", "three-sixteenth": "3/16",
        "one-sixth": "1/6", "one sixth": "1/6", "twenty-two and one-half percent": "22.5%", "twenty-two and one half percent": "22.5%"}
MON = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september",
                                   "october", "november", "december"], 1)}


def clean(t):
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = re.sub(r"[ \t]+", " ", t)
    return t


def quality(t):
    """Share of tokens that look like dictionary-ish words: a rough OCR quality measure."""
    toks = re.findall(r"[A-Za-z]{2,}", t)
    if not toks:
        return 0.0
    good = sum(1 for w in toks if re.fullmatch(r"[a-z]+|[A-Z][a-z]+|[A-Z]+", w) and not re.search(r"[bcdfghjklmnpqrstvwxz]{5}", w.lower()))
    return good / len(toks)


def _num(s):
    s = s.lower().strip()
    if s.isdigit():
        return int(s)
    return NUM.get(s)


def find_kind(t):
    head = t[:2500].lower()
    if re.search(r"memorand[uo]m\s+of\s+(oil[\s,]+(and\s+)?gas\s+(and\s+mineral\s+)?)?lease", head) or re.search(r"\bmemorandum\b", head[:600]):
        return "memorandum"
    if re.search(r"ratif(y|ication)", head[:800]):
        return "ratification"
    if re.search(r"amend(ment|ed)\s+(of|to)\s+(oil|lease)", head[:1200]):
        return "amendment"
    if re.search(r"(oil|o1l|oi1),?\s*(gas|qas)", head) and re.search(r"lease", head):
        return "lease"
    return "other"


def find_term(t):
    pats = [r"term of\s+([a-z\- ]{3,20}?)\s*\(?(\d{1,2})?\)?\s*(years|year|months)\s+(from|after)",
            r"primary term[^.]{0,80}?\b([a-z\-]{3,15}|\d{1,2})\s*\(?(\d{1,2})?\)?\s*(years|year|months)",
            r"for a (?:primary )?(?:term|period) of\s+([a-z\-]{3,15}|\d{1,2})\s*\(?(\d{1,2})?\)?\s*(years|year|months)"]
    for p in pats:
        m = re.search(p, t, re.I)
        if m:
            n = _num(m.group(2)) if m.group(2) else _num(m.group(1).split()[-1] if m.group(1) else "")
            if n:
                yrs = n / 12 if m.group(3).lower().startswith("month") else n
                if 0.25 <= yrs <= 15:
                    return round(yrs, 2), m.group(0)[:160]
    return None, None


def find_royalty(t):
    low = t.lower()
    for m in re.finditer(r"royalt", low):
        win = low[m.start(): m.start() + 600]
        f = re.search(r"\b(1/8|3/16|1/5|1/4|1/6|3/8|7/32|9/40|21/80|\d{2}(?:\.\d{1,3})?\s*%|\d{2}(?:\.\d{1,3})?\s*percent)\b", win)
        w = None
        for k in FRAC:
            i = win.find(k)
            if i >= 0 and (w is None or i < w[0]):
                w = (i, FRAC[k])
        if f and (w is None or f.start() < w[0]):
            v = f.group(1).replace(" ", "").replace("percent", "%")
            return v, win[max(0, f.start() - 60): f.end() + 60]
        if w:
            return w[1], win[max(0, w[0] - 60): w[0] + 80]
    return None, None


def find_cessation(t):
    """Days allowed after production stops: prefer the cessation-of-production clause itself."""
    low = t.lower()
    for pat in (r"cessation\s+of\s+(?:all\s+)?production", r"production[^.]{0,80}?(?:should|shall)\s+cease", r"ceases?\s+(?:from\s+any\s+cause|to\s+produce)"):
        for m in re.finditer(pat, low):
            win = low[max(0, m.start() - 250): m.start() + 450]
            d = re.search(r"\(\s*(30|45|60|90|120|150|180)\s*\)\s*(?:consecutive\s+)?days", win) or \
                re.search(r"\b(thirty|sixty|ninety|one hundred twenty|one hundred eighty)\s+(?:consecutive\s+)?days", win)
            if d:
                return _num(d.group(1)), win[max(0, d.start() - 150): d.end()]
    return None, None


PUGH = [r"\bpugh\b",
        r"(?:terminate|expire)s?\s+as\s+to\s+all\s+(?:of\s+the\s+)?(?:lands?|leased\s+premises|acreage|portions?)[\s\S]{0,260}?(?:except|save|not\s+(?:included|located|within)|outside|other\s+than)[\s\S]{0,260}?(?:unit|well\s*tract|proration|wellsite|well\s+site|producing|spacing)",
        r"(?:release|relinquish)[\s\S]{0,160}?(?:lands?|acreage)[\s\S]{0,200}?(?:not\s+(?:included|located|within)|outside)[\s\S]{0,160}?(?:unit|proration|well\s*tract)",
        r"(?:save\s+and\s+except|except\s+(?:for\s+)?(?:only\s+)?those)\s+(?:lands?|tracts?|proration\s+units?)[\s\S]{0,240}?(?:proration|pooled|production|producing)\s*(?:unit|well)",
        r"retain(?:ed)?\s+(?:well\s*site|wellsite)\s+tracts?",
        r"well\s+tracts?\W{0,3}\s+(?:is|shall)\s+(?:be\s+)?defined",
        r"each\s+(?:section|tract)\s+(?:shall\s+be\s+)?(?:treated|considered)\s+as\s+(?:a\s+)?separate\s+lease",
        r"(?:production|operations)\s+(?:from|on)\s+(?:a|any|such)\s+(?:pooled\s+)?unit[\s\S]{0,200}?(?:maintain|keep|hold)[\s\S]{0,120}?(?:only|solely)[\s\S]{0,80}?(?:lands?|acreage)\s+(?:included|within)",
        r"retain[\s\S]{0,120}?(?:acres?|proration\s+unit)[\s\S]{0,120}?(?:each|per|around|surrounding)\s+(?:producing\s+)?well"]
DEPTH = [r"(?:feet|ft\.?|')\s*\)?\s*below[\s,]+(?:but\s+not\s+above,?\s+)?(?:the\s+)?(?:stratigraphic\s+equivalent\s+of\s+(?:the\s+)?)?(?:base\s+of\s+(?:the\s+)?)?deepest",
         r"below\s+the\s+(?:base\s+of\s+the\s+)?deepest\s+(?:producing\s+|productive\s+)?(?:formation|zone|depth|horizon|interval|reservoir)",
         r"(?:terminate|expire)s?\s+as\s+to\s+all\s+depths",
         r"depths?\s+below\s+[\s\S]{0,80}?(?:deepest|depth\s+drilled|total\s+depth)",
         r"(?:limited|restricted)\s+to\s+(?:depths|the\s+depths)\s+(?:from|above|down)",
         r"from\s+the\s+surface\s+(?:of\s+the\s+(?:earth|ground)\s+)?(?:down\s+)?to\s+(?:the\s+)?(?:base\s+of\s+the\s+)?deepest"]
SHUTIN = [r"shut[\s\-]*in[^.]{0,200}?(?:royalt|payment|sum\s+of)", r"(?:royalt|payment)[^.]{0,120}?shut[\s\-]*in"]
POOL = [r"(?:right|power|privilege|option)[\s\S]{0,80}?(?:to\s+)?(?:pool|combine)\s+(?:or\s+unitize\s+)?(?:the\s+)?(?:leased\s+premises|said\s+land|lands?|this\s+lease|all\s+or\s+any)",
        r"\bpooling\s*(?:\.|:|clause|provision|authority)", r"lessee\s+(?:is\s+hereby\s+)?(?:granted|given)\s+the\s+right[\s\S]{0,80}?pool"]
CONT = [r"continuous\s+(?:drilling|development|operations)\s+(?:program|clause|obligation)?", r"not\s+more\s+than\s+[a-z\- ]*\(?\d{2,3}\)?\s+days\s+(?:shall\s+)?(?:elapse|between)"]
RETAIN = [r"retain[^.]{0,100}?acres", r"retained\s+acreage"]
TOP = [r"top\s+lease", r"subject\s+to\s+(?:that\s+certain|the)\s+(?:existing|prior|base)\s+(?:oil|lease)", r"(?:expiration|termination)\s+of\s+(?:the\s+)?(?:existing|prior|base)\s+lease"]


def any_re(pats, t):
    for p in pats:
        m = re.search(p, t, re.I | re.S)
        if m:
            return m.group(0)[:200]
    return None


def find_date(t):
    m = re.search(r"(?:made|entered\s+into|dated|effective)[^.]{0,60}?(\d{1,2})(?:st|nd|rd|th)?\s+day\s+of\s+([A-Za-z]+),?\s+(?:A\.?D\.?,?\s+)?(19\d\d|20\d\d)", t, re.I)
    if m and m.group(2).lower() in MON:
        return "%s-%02d-%02d" % (m.group(3), MON[m.group(2).lower()], int(m.group(1)))
    m = re.search(r"(?:dated|effective(?:\s+date)?)[^.]{0,20}?([A-Za-z]+)\s+(\d{1,2}),?\s+(19\d\d|20\d\d)", t, re.I)
    if m and m.group(1).lower() in MON:
        return "%s-%02d-%02d" % (m.group(3), MON[m.group(1).lower()], int(m.group(2)))
    return None


def read_lease(text):
    t = clean(text or "")
    q = quality(t)
    kind = find_kind(t)
    term, term_ev = find_term(t)
    roy, roy_ev = find_royalty(t)
    cess, cess_ev = find_cessation(t)
    pugh_ev, depth_ev = any_re(PUGH, t), any_re(DEPTH, t)
    si_ev, pool_ev, cd_ev, ret_ev, top_ev = any_re(SHUTIN, t), any_re(POOL, t), any_re(CONT, t), any_re(RETAIN, t), any_re(TOP, t)
    long_enough = len(t) > 6000            # a full lease form, not a one-page memorandum
    trust_absence = kind == "lease" and long_enough and q >= 0.72
    out = dict(doc_kind=kind, lease_date=find_date(t), primary_term_years=term, royalty=roy, cessation_days=cess,
               shut_in_clause=True if si_ev else (False if trust_absence else None),
               pugh_clause=True if pugh_ev else None,      # absence is never trusted from OCR: the API decides
               depth_clause=True if depth_ev else None,
               retained_acreage=True if ret_ev else (False if trust_absence else None),
               continuous_development=True if cd_ev else (False if trust_absence else None),
               pooling_allowed=True if pool_ev else (False if trust_absence else None),
               is_top_lease=bool(top_ev),
               pugh_terms=pugh_ev, depth_terms=depth_ev, shut_in_terms=si_ev, cd_terms=cd_ev, retained_terms=ret_ev,
               ocr_quality=round(q, 3))
    # confidence: a lease needs term, royalty and a determinate Pugh and depth reading
    if kind == "lease":
        got = sum(x is not None for x in (term, roy, out["pugh_clause"], out["depth_clause"]))
        out["confidence"] = "high" if got == 4 else "medium" if got == 3 else "low"
    elif kind == "memorandum":
        out["confidence"] = "medium" if term else "low"
    else:
        out["confidence"] = "low"
    out["evidence"] = dict(term=term_ev, royalty=roy_ev, cessation=cess_ev)
    return out
