"""
research — the ACRE Research Agent: "Investigate site" turns every open
question on a parcel into a research plan, each question with the
authority that can answer it and the way to ask, and moves each one
UNKNOWN → REQUESTED → RECEIVED → VERIFIED.

Every read the platform makes ends with what it could not answer: the
readiness engine's *requires confirmation* lines on each component, the
industrial card's unmeasured inputs, the geometry layers that did not
answer, the incentive programmes marked uncertain, the county gates not
yet verified, the encumbrance layer's map-versus-commitment questions and
the standard deliverables a buyer orders. This module reads them all off
the site payload, classes each one — a letter to an authority (the
verification workflow writes it), a record to look up, a report to order
from a consultant, a call to make, a pass to run — names who answers and
where, and keeps the plan's state in the workspace: a letter's state is
the request's; a lookup's or an order's is recorded here with its answer
and its source, verified only when the source is named.

Nothing here reads a name: the questions are the engine's own words, the
authorities are the ones the designations pass stamped, and the plan is
the workspace's — the memo carries the questions and their status.
"""
from __future__ import annotations
import hashlib, os, re, sys

_ETL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "etl")
if _ETL not in sys.path:                                  # this module is loaded by itself too, without app.py's path
    sys.path.append(_ETL)
import ccnprovider                                        # noqa: E402

STATES = ("unknown", "requested", "received", "verified")
TRANSITIONS = {"unknown": ("requested", "received"), "requested": ("received", "unknown"), "received": ("verified", "requested"), "verified": ("received",)}
METHODS = {"ask": "Ask in writing", "lookup": "Look it up", "order": "Order the work", "call": "Make the call", "measure": "Run the pass", "read": "Read the record"}
METHOD_RANK = {"ask": 0, "order": 1, "call": 1, "read": 2, "lookup": 2, "measure": 3}
COMPONENT_RANK = {"power": 1, "water": 2, "development": 3, "title": 3, "transportation": 4, "commercial": 5, "land": 6, "incentives": 5, "gates": 3, "geometry": 3, "diligence": 3}
REQUEST_STATES = {"draft": "unknown", "requested": "requested", "received": "received", "verified": "verified"}
DOC_FOR = {"title": ("title", "survey"), "phase1": ("phase1",), "geotech": ("geotech",), "wetland": ("survey",)}
DUE_DAYS = 14

# The classifier: the first rule whose pattern matches the question wins.
# (pattern, method, request kind or None, authority key or literal, how)
RULES = [
    # A DISTRICT'S APPLICATION THRESHOLD IS THE DISTRICT'S TO ANSWER (2026-12-16). The water read says what a
    # district's rules ask of an application once a need reaches a stated volume, and the line names what they ask
    # for. A study by a hydrogeologist was classed, by the rule on that word below, as a hydrogeologist's to order,
    # and one district's "Phase I-b" hydrogeological report as a Phase I environmental site assessment for an
    # environmental consultant. The line's own words are tested first.
    (r"\bat which the rules ask\b", "ask", "water", "@gcd",
     "the groundwater-district inquiry on the Verification card: what an application of this size must bring"),
    # LARGE LOADS, AND WHAT THE STATE AND A COUNTY ASK OF A DATA CENTER (2026-12-30; platform/etl/largeload.py). These
    # stand before the water rules: a county's moratorium on data centers and its concept plan, which names water and
    # wastewater, would go to the groundwater district and to the sewer provider by the words below. The county's rules
    # go with no letter: the zoning letter may be a city's, whose answer settles nothing about the county.
    (r"which grid would serve", "ask", "power", "@utility",
     "the utility capacity request on the Verification card asks this first: the State's rule and ERCOT's batches turn "
     "on it"),
    (r"large-load interconnection|queue position", "ask", "power", "@utility",
     "the utility files the request and knows its batch; ERCOT posts the status of its large loads every month"),
    (r"large-load study", "ask", "power", "@utility", "the utility capacity request on the Verification card"),
    (r"halt on data center approvals", "lookup", None, "the Governor's office, the Public Utility Commission and TCEQ",
     "read the Governor's orders and the two agencies' notices for one on data centers, its terms and its last day"),
    (r"concept plan for a data center|rules of its own on data centers|County's moratorium still stands", "ask",
     None, "the county (commissioners court and development office)",
     "ask the county for its orders on data centers, in force and proposed; the agendas of its commissioners court "
     "show the newest"),
    (r"upgrades on this line — (?!ERCOT)", "lookup", None, "the grid operator the line names, or the utility",
     "search the operator's current transmission plan by the line's and the substation's names; ask the utility for "
     "its own"),
    (r"hosting capacity|spare bay|transmission service provider|interconnection agreement|adds a bay|\bTSP\b", "ask", "power", "@utility", "the utility capacity request on the Verification card"),
    (r"regional transmission plan|planned upgrades|grid congestion", "lookup", None, "ERCOT (the Regional Transmission Plan and the TPIT report)", "search ERCOT's Regional Transmission Plan and the Transmission Project Information Tracking report by the line's and the substation's names"),
    # LCRA ABOUT THE HIGHLAND LAKES, AND THE GEOLOGIST'S PART OF TCEQ'S EDWARDS PLAN (2026-12-30; platform/etl/lcra.py
    # and edwardsplan.py). They stand before the words "permit" and "TCEQ" below, which lead to a groundwater district
    # and to the air permits.
    (r"Highland Lakes itself, under an agreement", "ask", None, "@city",
     "ask the city whether it has a watershed ordinance of its own under an agreement with LCRA"),
    (r"Highland Lakes", "ask", None, "the Lower Colorado River Authority (watershed management)",
     "ask LCRA for its pre-development meeting; its map at waterquality.lcra.org shows where the ordinance holds"),
    (r"Edwards Aquifer plan", "order", None, "a licensed geologist",
     "engage a geologist for the geologic assessment that goes to TCEQ with the plan (30 TAC 213.5(b)(3))"),
    (r"will-serve", "ask", "water_ccn", "@water_ccn", "the will-serve request on the Verification card"),
    (r"sewer|wastewater", "ask", "sewer", "@sewer_ccn", "the sewer will-serve request on the Verification card"),
    (r"operating permit|production permit|spacing|tract-size|permittable|moratorium|halt on new production|export", "ask", "water", "@gcd", "the groundwater-district inquiry on the Verification card"),
    (r"surface-water right|water rights database|river authority", "lookup", None, "TCEQ's Water Rights Database and the river authority", "search TCEQ's water rights database by the basin and ask the river authority about raw water for sale or lease"),
    (r"hydrogeologist|test well|yield estimate", "order", None, "a hydrogeologist", "engage a hydrogeologist for a yield estimate on the aquifer and a test well during feasibility"),
    (r"state water plan|regional shortage", "lookup", None, "the Texas Water Development Board (the State Water Plan)", "read the county's projected shortage and strategies in the current State Water Plan"),
    (r"owner's intent|a price\b|a call\b", "call", None, "the owner of record (through the CRM)", "log the call on the Acquisition card; an offer follows from the evidence there"),
    (r"exempt entity|governing-body vote|surplus-property", "call", None, "the exempt owner's governing body (through the CRM)", "ask the owner's staff whether the tract is surplus and what its body must vote; a public owner sells by resolution, bid or auction, not by a private negotiation"),
    (r"title commitment|schedule b|title company|easements?\b.*survey|survey.*easement|mineral|liens?\b.*title", "ask", "title", "a title company", "the title commitment and survey request on the Verification card"),
    (r"phase i|environmental site assessment|\bESA\b", "order", None, "an environmental consultant", "order a Phase I ESA (ASTM E1527-21); a Phase II on a recognised condition"),
    (r"geotechnical|borings", "order", None, "a geotechnical engineer", "order borings on the building pads"),
    (r"wetland delineation|delineation", "order", None, "a wetland consultant (and the Corps for a jurisdictional determination)", "order a delineation; a jurisdictional determination from the Corps where the map shows waters"),
    (r"txdot|district engineer|access permit|driveway|turn lane", "ask", "access", "TxDOT district office", "the access and driveway request on the Verification card"),
    (r"zoning|specific use permit|rezoning|platting|plat\b|development agreement|annexation", "ask", "zoning", "@city", "the zoning and entitlement request on the Verification card"),
    (r"comparable transactions|licensed feed|closed comps?", "lookup", None, "a licensed listing or comps feed", "import the feed on the Data page or add a comp on the Price card"),
    (r"mortgage|lien position|county clerk", "lookup", None, "the county clerk's real property records", "search the clerk's records by the account's legal description for deeds of trust and liens"),
    (r"parcel outline|shape efficiency|contiguous ownership|neighbours", "read", None, "the appraisal district's parcel layer", "open the site page's outline and the assembly engine around it"),
    (r"has not run|layer .* not run|not measured|no .* layer read|not stamped", "measure", None, "the intake chain", "run the named pass on this county and rebuild the index"),
    (r"aerial|structures|what the mapped|roof, paving|improvement value|a visit", "read", None, "the aerial, the roll's improvement value, a site visit", "read the aerial and the change panels; a site visit settles it"),
    (r"commitment's schedule b|map and the commitment disagree|locate it on the survey|add the commitment", "ask", "title", "the title company and the surveyor", "add the commitment to the data room; the encumbrance layer reads it against the map"),
    (r"ocr|text layer", "measure", None, "the data room", "OCR the scan and upload it again"),
    (r"city's map|city's zoning", "ask", "zoning", "@city", "the zoning request on the Verification card"),
    (r"floodplain administrator|elevation certificate|\bLOMR\b|\bCLOMR\b", "ask", None, "the county's floodplain administrator", "ask the floodplain administrator for the effective map, any LOMR and the permit rule"),
    (r"critical habitat|section 7|\bUSFWS\b|endangered", "lookup", None, "the U.S. Fish and Wildlife Service (IPaC)", "run IPaC on the tract for the species list and the consultation need"),
    (r"railroad commission|pipeline operator|\bRRC\b", "lookup", None, "the Railroad Commission's pipeline layer and the operator", "read the operator from the RRC layer and ask for the easement's recorded width"),
    (r"air permit|nonattainment|\bTCEQ\b", "lookup", None, "TCEQ (air permits)", "read the standard permit's terms for the generators; NSR applies in a nonattainment county"),
]


def _n(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _named(v) -> bool:
    return bool(v) and str(v).strip().upper() not in ("NONE", "NULL", "")


def _key(component: str, text: str) -> str:
    return f"{component}:{hashlib.sha1(re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip().encode()).hexdigest()[:10]}"


def _authority(spec: str, o: dict) -> str:
    """A rule's authority: a literal, or a key on the overview with a fallback."""
    if not spec.startswith("@"):
        return spec
    k = spec[1:]
    if k == "utility":
        return str(o.get("electric_utility") or "the transmission service provider")
    if k == "water_ccn":
        return (ccnprovider.said(o.get("water_ccn"), "or") if _named(o.get("water_ccn")) else
                "the water CCN holder or the district")
    if k == "sewer_ccn":
        return (ccnprovider.said(o.get("sewer_ccn"), "or") if _named(o.get("sewer_ccn")) else
                "the sewer CCN holder or TCEQ (a TPDES permit)")
    if k == "gcd":
        if o.get("gcd") is None:                  # the district pass never reached this parcel: find out first
            return "the groundwater district, if any (not evaluated for this parcel), and a hydrogeologist"
        return str(o.get("gcd")) if _named(o.get("gcd")) else "the county (no groundwater district) and a hydrogeologist"
    if k == "city":
        if _named(o.get("in_city")):
            return f"City of {str(o['in_city']).title()}"
        if _named(o.get("etj_of")):
            return f"City of {str(o['etj_of']).title()} (ETJ) and the county"
        return "the county (commissioners court)"
    return spec


def classify(text: str, o: dict, component: str) -> dict:
    for pat, method, kind, auth, how in RULES:
        if re.search(pat, text, re.I):
            return {"method": method, "request_kind": kind, "authority": _authority(auth, o), "how": how}
    if component == "power":
        return {"method": "ask", "request_kind": "power", "authority": _authority("@utility", o), "how": "the utility capacity request on the Verification card"}
    if component == "water":
        return {"method": "ask", "request_kind": "water", "authority": _authority("@gcd", o), "how": "the groundwater-district inquiry on the Verification card"}
    return {"method": "lookup", "request_kind": None, "authority": "the record's own source", "how": "read the source the line names"}


def unknowns(site: dict) -> list[dict]:
    """Every open question on the site, classed, with its authority and its way."""
    o = site.get("overview") or {}
    out: list[dict] = []; seen: set = set()

    def add(component: str, text: str, **extra):
        text = str(text).strip().rstrip(".")
        if not text:
            return
        k = _key(component, text)
        if k in seen:
            return
        seen.add(k)
        c = classify(text, o, component)
        each = _holders(c["request_kind"], o)
        if len(each) > 1:                                 # to both, or to the one its words name
            c["holders"] = [h for h in each if h in text.split(": ", 1)[0]] or each
            c["beside"] = [h for h in each if h not in c["holders"]]
            if c["beside"]:
                c["authority"] = ccnprovider.said(" | ".join(c["holders"]), "or")
        c.update(extra)
        out.append({"key": k, "component": component, "question": text, **c,
                    "priority": COMPONENT_RANK.get(component, 5) * 10 + METHOD_RANK.get(c["method"], 2)})

    for comp, sec in (site.get("sections") or {}).items():
        for line in (sec or {}).get("confirm") or []:
            add(comp, line)
    card = site.get("card") or {}
    for k in card.get("not_measured") or []:
        add("development", f"{k}: not measured — the pass has not run here", method="measure", request_kind=None, authority="the intake chain", how="run the pass on this county and rebuild the index")
    geo = site.get("geometry") or {}
    for layer in (geo.get("unmeasured") or []) if isinstance(geo, dict) else []:
        add("geometry", f"{layer}: the layer did not answer when the tract was measured", method="measure", request_kind=None, authority="the geometry measurement", how="open the site page again once the service answers; nothing is subtracted for it until then")
    inc = site.get("incentives") or {}
    for p in (inc.get("programs") or []) if isinstance(inc, dict) else []:
        if p.get("status") == "uncertain":
            add("incentives", f"whether {p.get('name')} reaches this program — {p.get('why') or 'the authority decides'}", method="ask", request_kind=None, authority=str(p.get("decides") or p.get("authority") or "the authority"), how=f"ask: {p.get('ask') or 'the authority named'}")
    gates = site.get("gates") or {}
    for g in (gates.get("load_bearing") or []):
        if str(g.get("status") or "").lower() not in ("verified", "ok"):
            import present
            path, value, state = g.get("path"), g.get("value"), g.get("status") or "unverified"
            # an answer is on file under these words, whichever portal it was recorded in
            asked = f"confirm the county's rule {path} = {str(value)[:40]} ({state})"
            # a presentation names the rule in words, not by its key in the rule file; and a rule that records a finding
            # and no figure (memo.rule_said) is asked by its name alone
            rule, is_ = (f"— {g.get('rule') or present.rule_label(path)}", ":") if present.ON else (path, " =")
            figure = "" if value is None else f"{is_} {str(value)[:40]}"
            add("gates", asked, question=f"confirm the county's rule {rule}{figure} ({state})", method="lookup",
                request_kind=None,
                authority=f"{site.get('county')} County (the subdivision regulations and the commissioners court)",
                how="read the county's current order or ask the county's development office; the gate table cites "
                    "the source on file")
    for c in (site.get("encumbrance_facts") or []):
        if "question for the title company" in c or "not located" in c or "disagree" in c:
            add("title", c)
    # the deliverables every buyer orders, so the plan is complete on a parcel with no other question
    add("title", "a title commitment with Schedule B exceptions and a survey showing every easement, encroachment and access")
    add("development", "a Phase I environmental site assessment")
    add("development", "geotechnical borings for the building pads")
    out.sort(key=lambda x: (x["priority"], x["component"], x["question"]))
    return out


def _holders(kind: str | None, o: dict) -> list[str]:
    """The holders a will-serve question goes to, one letter each: two or more where certificates overlap."""
    return ccnprovider.parts(o.get({"water_ccn": "water_ccn", "sewer": "sewer_ccn"}.get(str(kind)) or ""))


def to_whom(letter: dict, holders: list[str]) -> list[str]:
    """Which of these holders a letter is to: the one its addressee names, however it is spelled, or the one on the
    letter's own "To:" line, which stays when the addressee is edited. A letter kept from before 2026-12-25 can be to
    both."""
    norm = ccnprovider._norm
    first = str(letter.get("body") or "").split("\n", 1)[0]
    for to in (letter.get("authority"), first[3:] if first.startswith("To:") else ""):
        hit = ([h for h in holders if norm(h) == norm(to)]
               or [h for h in holders if f" {norm(h)} " in f" {norm(to)} "])
        if hit:
            return hit
    return []


def _letters(made: list[dict], q: dict) -> list[dict]:
    """The letters a question stands on: the last of its kind, or, where it goes to the holders of overlapping
    certificates, the last to each, and none to a holder it does not go to. It stands where the furthest of them is."""
    holders, beside = q.get("holders") or [], q.get("beside") or []
    if not holders:
        return made[-1:]
    last: dict[tuple, dict] = {}
    for m in made:
        who = tuple(to_whom(m, holders))
        if who or not to_whom(m, beside):
            last[who or (str(m.get("authority") or ""),)] = m
    return list(last.values())


def merge(questions: list[dict], requests: list[dict], rows: list[dict], docs: list[dict], rec: dict | None = None) -> list[dict]:
    """The status of each question: a letter's from the verification request
    of its kind, a document's from the data room, the rest from the plan's
    own rows; a verified fact on the record settles its component."""
    by_kind: dict[str, list[dict]] = {}
    for r in sorted(requests, key=lambda r: r.get("updated") or r.get("created") or 0):
        if r.get("status") != "withdrawn":
            by_kind.setdefault(r["kind"], []).append(r)
    by_key = {r["key"]: r for r in rows}
    doc_kinds = {d.get("kind") for d in docs or []}
    rec = rec or {}
    out = []
    for q in questions:
        q = dict(q)
        row = by_key.get(q["key"])
        q["research_id"] = row["id"] if row else None
        q["status"] = "unknown"; q["basis"] = None
        if row:
            # (its own state too: a paper in the data room answers the question below, and not the row)
            q["status"] = q["row_status"] = row.get("status") or "unknown"
            q.update({k: row.get(k) for k in ("answer", "source", "answered_at", "task_id", "request_id", "updated")})
        kind = q.get("request_kind")
        each = _letters(by_kind.get(str(kind), []), q)
        if each:
            r = max(each, key=lambda r: STATES.index(REQUEST_STATES.get(r["status"], "unknown")))
            q["request_id"] = r["id"]; q["request_status"] = r["status"]
            q["status"] = REQUEST_STATES.get(r["status"], "unknown")
            q["basis"] = "; ".join(f"{'letter drafted' if m['status'] == 'draft' else m['status']} — "
                                   f"{ccnprovider.said(m.get('authority'))}".strip(" —") for m in each)
            if r["status"] == "verified" and ": verified — " in str(r.get("summary") or ""):
                q["answer"] = str(r["summary"]).split(": verified — ", 1)[1]
        if kind == "power" and rec.get("confirmed.power"):
            q["status"] = "verified"; q["basis"] = "utility confirmed on the record"
        if kind in ("water", "water_ccn") and rec.get("confirmed.water") and not q.get("beside"):
            q["status"] = "verified"; q["basis"] = "district confirmed on the record"
        for dk, words in DOC_FOR.items():
            if dk in doc_kinds and any(w in q["question"].lower() for w in {"title": ("title commitment", "survey"), "phase1": ("phase i", "environmental site assessment"), "geotech": ("geotechnical", "borings"), "wetland": ("delineation",)}[dk]) and q["status"] in ("unknown", "requested"):
                q["status"] = "received"; q["basis"] = f"in the data room ({dk})"
        out.append(q)
    return out


def progress(plan: list[dict], not_shown: int = 0) -> dict:
    """Where the plan stands. `not_shown`: the questions a presentation leaves out of the plan it lists."""
    n = len(plan)
    c = {s: sum(1 for q in plan if q["status"] == s) for s in STATES}
    nxt = [q for q in plan if q["status"] == "unknown"][:3]
    return {"n": n, **c, "pct": round(c["verified"] / n * 100) if n else 0, "open": n - c["verified"],
            **({"not_shown": not_shown} if not_shown else {}),
            "next": [{"question": q["question"], "authority": q["authority"], "method": q["method"]} for q in nxt],
            "by_component": {k: {"n": sum(1 for q in plan if q["component"] == k), "verified": sum(1 for q in plan if q["component"] == k and q["status"] == "verified")} for k in dict.fromkeys(q["component"] for q in plan)}}


def facts(p: dict | None) -> list[str]:
    if not p or not p.get("n"):
        return []
    out = [f"Research plan: {p['n']} question(s) — {p['verified']} verified, {p['received']} answered, "
           f"{p['requested']} requested, {p['unknown']} still unknown ({p['pct']}% verified)"
           + (f"; {p['not_shown']} more not shown in this presentation" if p.get("not_shown") else "") + "."]
    if p.get("next"):
        out.append("Next to ask: " + "; ".join(f"{_short(x['question'])} ({x['authority']})" for x in p["next"]) + ".")
    return out


def _short(question: str) -> str:
    """A question as the plan's line gives it. A presentation reads it whole before it is cut, and cuts it at a word:
    a rule that knows a sentence from its first word to its last does not know its first ninety letters."""
    import present
    if not present.ON:
        return question[:90]
    said = present.clean_text(question) or present.NOT_SHOWN
    return said if len(said) <= 120 else said[:120].rsplit(" ", 1)[0].rstrip(" ,;:(—") + "…"


def summary(p: dict | None) -> str | None:
    return None if not p or not p.get("n") else f"{p['verified']} of {p['n']} verified, {p['unknown']} unknown"


def validate(row: dict, status: str | None, answer, source) -> str | None:
    """Why a change to a plan row is refused, or None. An `answer` or a `source` that is None was not sent, and the one
    on file stays; a blank one empties it, which is refused as soon as the row, as it would stand, is answered."""
    if row.get("request_kind"):
        return "a letter's state moves on the Verification card — draft, send, record and verify it there"
    at = row.get("status") or "unknown"
    if status and (status not in STATES or status not in TRANSITIONS.get(at, ())):
        return f"a {at} question cannot become {status}"
    said = row.get("answer") if answer is None else answer
    named = row.get("source") if source is None else source
    if (status or at) == "received" and not said and (answer is not None or (status and at != "verified")):
        return "an answer received carries the answer's text"
    if (status or at) == "verified" and not (said and named) and (status or answer is not None or source is not None):
        return "a verified answer names its source — the document, the office, the person and the date"
    return None
