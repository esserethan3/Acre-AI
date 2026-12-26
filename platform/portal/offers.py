"""
offers — the acquisition CRM and the offer generator: the people on the
other side of a deal, the letters of intent and the offers a workspace
sends, the counters that come back, the calls and emails along the way,
the deadlines each round sets, and the history of the whole negotiation.

The ranking engine never sees any of it. Contacts (the owner of record's
name, the agent, the broker, the attorney, the title company) live in the
workspace database and nowhere else: not in the index, not in the site
payload's overview, not in the memo, not in an export, not in a tile.
What the site page and the memo carry is the arithmetic of the deal — the
price offered, the counter, the gap, the round, the dates — and that is a
workspace's own figure, served to the workspace that made it.

The opening offer is suggested from the site's own evidence: the price
card's estimated acquisition (the roll, an asking price or closed comps)
as the anchor, the residual land value (the most the program can pay) as
the ceiling, and a conventional opening a tenth under the anchor, never
over the ceiling. Earnest money, the option fee, the feasibility period
and the closing follow the terms a Texas land contract usually carries
(the TREC/TAR unimproved-property and farm-and-ranch forms), and the
contingencies are read from the site's facts: the utility's study where
the load is not yet confirmed, the district where the water is not, the
city where the zoning is not a fit, TxDOT where the frontage is a state
highway, the rollback where the tract is under special appraisal, the
floodplain where the map says so, the corridors where the encumbrance
layer found one, and the State where its Land Office maps the oil and gas
as its own. Every figure is a starting point the buyer edits; the
letter says the LOI is non-binding, and the offer says a contract governs.
"""
from __future__ import annotations
import time
import pooledunits                                                       # platform/etl, on the portal's path
import stateleases                                                       # platform/etl, on the portal's path

KINDS = {"loi": "Letter of intent", "offer": "Offer to purchase", "counter": "Counter"}
DIRECTIONS = ("out", "in")                                               # out: the workspace's; in: the other side's
STATES = ("draft", "sent", "countered", "accepted", "rejected", "expired", "withdrawn")
TRANSITIONS = {"draft": ("sent", "withdrawn"), "sent": ("countered", "accepted", "rejected", "expired", "withdrawn", "draft"),
               "countered": ("accepted", "rejected", "withdrawn"), "accepted": ("withdrawn",), "rejected": ("draft",), "expired": ("draft",), "withdrawn": ("draft",)}
CONTACT_ROLES = ("owner", "owner_agent", "broker", "attorney", "title", "lender", "consultant", "other")
ROLE_LABEL = {"owner": "Owner of record", "owner_agent": "Owner's representative", "broker": "Broker", "attorney": "Attorney", "title": "Title company",
              "lender": "Lender", "consultant": "Consultant", "other": "Other"}
COMM_KINDS = ("call", "email", "letter", "meeting", "text", "note")
TASK_KINDS = {"follow_up": "Follow up", "send": "Send", "respond": "Respond by", "earnest": "Earnest money due", "feasibility": "Feasibility period ends",
              "title": "Title commitment due", "survey": "Survey due", "closing": "Closing", "custom": "Task"}
OPENING_UNDER = 0.10                                                     # the conventional opening: a tenth under the anchor
CEILING_UNDER = 0.15                                                     # when the ceiling sits under the anchor, open this far under the ceiling
EARNEST_SHARE = 0.01                                                     # earnest money, a share of the price
EARNEST_MIN = 10_000.0
OPTION_SHARE = 0.0025                                                    # the termination-option fee (TREC ¶23), a share of the price
OPTION_MIN, OPTION_MAX = 2_500.0, 50_000.0
FEASIBILITY_DAYS = {"data_center": 150, "industrial": 120, "residential": 90, "land": 90}
CLOSING_DAYS = 30                                                        # after the feasibility period
EXTENSIONS = (2, 30, 25_000.0)                                           # extensions of the feasibility period: count, days each, added earnest each
EXPIRES_DAYS = 10                                                        # the letter's own expiry
EXPIRES_DAYS_COUNTER = 5
# The mineral condition, and what it says where the General Land Office's map of its leases has the land at the tract's
# center, the one point that is tried, as the State's or as land it keeps a royalty in (stateleases.owner; 2026-12-26).
# A seller cannot convey what the State owns. It can bring a waiver only the State could give, where it gave one when it
# sold the land (Natural Resources Code, Sec. 51.054(a)), and a lessee's own agreement to limit its use of the surface,
# which the office's guidelines let a surface owner make for no money. Where nothing is leased there is neither, and the
# State, or the buyer as its agent, may lease later: so the buyer may terminate over the surface itself, not only over a
# paper that is missing. The rest of a large tract may be land of another kind, and keeps the condition on private
# minerals.
WAIVER = ("Surface waiver from the mineral estate",
          "Texas severs the minerals; the seller to convey what it owns and to deliver a surface-use waiver from any "
          "severed mineral owner, or the buyer may terminate")
_MAPPED = "the General Land Office maps the land at the tract's center as "
_LEASED = "each lessee's written agreement, on terms the buyer accepts, to limit its use of the surface"
_REST = ("; for any part of the tract whose oil and gas are not the State's, the seller to convey what it owns and to "
         "deliver a surface-use waiver from any severed mineral owner; the buyer may terminate where these leave the "
         "surface open to drilling")
STATE_MINERALS = {
    "relinquishment act": (
        "The State's oil and gas",
        _MAPPED + "Relinquishment Act land: the oil and gas are the State's, and the surface owner leases them as its "
        "agent for half of the bonus, rental and royalty; the seller to deliver every lease of them, to assign from "
        f"closing the surface owner's part, if any, of what each pays, and to deliver {_LEASED} (made for no money, as "
        "that office's guidelines require)" + _REST),
    "state land": (
        "The State's oil and gas",
        _MAPPED + "land whose oil and gas the State leases itself; the seller to deliver any lease of them it holds, "
        f"any waiver of surface rights or designated drilling sites the State set when it sold the land, and {_LEASED}"
        + _REST),
    "agency": (
        "The State's oil and gas",
        _MAPPED + "a State agency's, whose oil and gas, or a part of them, the State leases; the seller to deliver any "
        f"lease of them it holds and {_LEASED}" + _REST),
    "judgment": (WAIVER[0], f"{WAIVER[1]}; {_MAPPED}land where a court's judgment gave the State the oil and gas, or a "
                            "part of them"),
    "state part": (WAIVER[0], f"{WAIVER[1]}; {_MAPPED}land of whose oil and gas the State owns a part"),
    "free royalty": (WAIVER[0], f"{WAIVER[1]}; {_MAPPED}land the State sold keeping a royalty in the oil and gas"),
    "mixed": (WAIVER[0], f"{WAIVER[1]}; {_MAPPED}land whose oil and gas the State owns or keeps a royalty in"),
    "unsure": (WAIVER[0], WAIVER[1] + "; the General Land Office's map leaves it unsure whether the State owns the oil "
                                      "and gas at the tract's center or keeps a royalty in them"),
}
# A lease is held by a well anywhere in the unit it is pooled in, and which tracts are in it the unit's recorded
# designation says, not the map (pooledunits.py; 2026-12-26).
POOLED = ("; the General Land Office maps {} at the tract's center ({}), so the seller to deliver {}, which name{} the "
          "tracts committed to {}, and any division order it holds")
# no word of leases or minerals here: the developer presentation blanks a text that holds one
STATE_SURFACE = ("; the General Land Office's map files the land at the tract's center as {}, so the seller to show "
                 "how the State parted with it")


def _n(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def permit_from(o: dict) -> str:
    """The district a permit would come from, or each of a two-district stamp, "A or B", with the Edwards Aquifer
    Authority passed over where no Edwards is mapped, as the water read reads it (2026-12-20)."""
    gcd = o.get("gcd")
    try:
        import readiness as _rd
        gcd = _rd.stamp_read(gcd, {"parcel.major_aquifer": o.get("aquifer")})
    except ImportError:                                    # the engine is not on the path: the stamp as it stands
        pass
    gs = [x.strip() for x in str(gcd).split(" / ") if x.strip()]
    return gs[0] if len(gs) == 1 else ", ".join(gs[:-1]) + " or " + gs[-1] if gs else str(gcd)


def _named(v) -> bool:
    return bool(v) and str(v).strip().upper() not in ("NONE", "NULL", "")


def _round(v: float, to: float = 1000.0) -> float:
    return float(round(v / to) * to)


def _money(v) -> str:
    v = _n(v)
    if v is None:
        return "—"
    return f"${v:,.0f}"


def _day(ts) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts)) if ts else ""


# ----------------------------------------------------------------- suggest --

def suggest(site: dict) -> dict:
    """The opening offer the site's evidence supports, and the terms to open with."""
    o = site.get("overview") or {}; t = site.get("target") or {}
    acres = _n(o.get("acres")) or 0.0
    pc = site.get("price") or {}
    acq = (pc.get("estimated_acquisition") or {})
    anchor = _n(acq.get("value"))
    anchor_basis = acq.get("basis") or "the price card"
    implied = _n((pc.get("comparable_implied_value") or {}).get("value"))
    res = site.get("residual") or {}
    rlist = res.get("residual") if isinstance(res, dict) else None
    ceiling = _n(rlist[1]) if isinstance(rlist, (list, tuple)) and len(rlist) >= 2 else None
    ceiling_basis = f"the residual land value ({res.get('program')})" if ceiling else None
    if anchor is None and _n(o.get("land_value")):
        anchor = _n(o.get("land_value")) or 0.0; anchor_basis = "the assessed land value on the roll (no market evidence on file)"
    lines: list[str] = []
    if anchor is None:
        return {"price": None, "why_none": "no acreage or value on the roll to anchor an offer", "lines": ["The roll carries no value and no market fact is on file; an offer needs an appraisal or a comp first."],
                "contingencies": contingencies(site), "acres": acres}
    opening = _round(anchor * (1 - OPENING_UNDER))
    lines.append(f"Anchor {_money(anchor)} — {anchor_basis}; a conventional opening sits a tenth under it, {_money(opening)}.")
    over_ceiling = False
    if ceiling is not None and ceiling > 0:
        if opening > ceiling:
            over_ceiling = True
            opening = _round(ceiling * (1 - CEILING_UNDER))
            lines.append(f"The program's ceiling {_money(ceiling)} ({ceiling_basis}) sits under the market's figure: the opening is set {int(CEILING_UNDER * 100)}% under the ceiling, {_money(opening)}, and the deal only works if the owner comes to the program's price.")
        else:
            lines.append(f"Ceiling {_money(ceiling)} — {ceiling_basis}; the most the program can pay for the land and still return its margin.")
    if implied and implied != anchor:
        lines.append(f"The comparable-implied value is {_money(implied)}" + (" — the owner's likely expectation." if implied > anchor else " — under the anchor; the market around the parcel is cheaper than the roll's figure."))
    walk = min(x for x in (ceiling, implied, anchor * 1.15) if x)
    price = max(opening, 1000.0)
    earnest = max(EARNEST_MIN, _round(price * EARNEST_SHARE, 5000.0))
    option = min(OPTION_MAX, max(OPTION_MIN, _round(price * OPTION_SHARE, 500.0)))
    use = t.get("use") or "land"
    feas = FEASIBILITY_DAYS.get(use, 90)
    return {"price": price, "per_acre": round(price / acres) if acres else None, "acres": acres, "anchor": anchor, "anchor_basis": anchor_basis, "ceiling": ceiling, "ceiling_basis": ceiling_basis,
            "implied": implied, "walk_away": _round(walk), "over_ceiling": over_ceiling, "earnest": earnest, "option_fee": option, "feasibility_days": feas, "closing_days": CLOSING_DAYS,
            "extensions": {"count": EXTENSIONS[0], "days": EXTENSIONS[1], "earnest_each": EXTENSIONS[2]}, "expires_days": EXPIRES_DAYS,
            "contingencies": contingencies(site), "lines": lines,
            "note": "A starting point from the site's own evidence — the roll, the market facts on file and the program's residual — never an appraisal; the buyer sets the number."}


def contingencies(site: dict) -> list[dict]:
    """The conditions the site's facts say an offer should carry."""
    o = site.get("overview") or {}; t = site.get("target") or {}
    theirs, fee = stateleases.owner(o.get("lat"), o.get("lon"))
    minerals = STATE_MINERALS.get(theirs or "", WAIVER)
    units = pooledunits.over(o.get("lat"), o.get("lon"))
    if units:
        one = len(units) == 1
        minerals = (minerals[0], minerals[1] + POOLED.format(
            "a pooled oil and gas unit" if one else f"{len(units)} pooled oil and gas units", pooledunits.named(units),
            "its recorded designation" if one else "their recorded designations", "s" if one else "",
            "it" if one else "each"))
    ver = {v.get("kind"): v for v in site.get("verifications") or [] if v.get("status") == "verified"}
    title = ("a title commitment with Schedule B and a survey showing every easement, at the seller's cost for the "
             "commitment; the buyer may object to any exception") + (
        STATE_SURFACE.format(fee if theirs == "agency" else "land whose surface is the State's unless sold since")
        if fee else "")
    out = [{"key": "title", "label": "Title and survey", "why": title},
           {"key": "feasibility", "label": "Feasibility period", "why": "an unrestricted right to terminate during the feasibility period, with the earnest money returned less the option fee"},
           {"key": "environmental", "label": "Phase I environmental site assessment", "why": "a Phase I and, on a recognised environmental condition, a Phase II; the seller to deliver any report it holds"},
           {"key": "minerals", "label": minerals[0], "why": minerals[1]}]
    load = _n(t.get("load_mw")) or 0.0
    if load >= 5 and "power" not in ver:
        out.append({"key": "power", "label": "Utility capacity", "why": f"a written confirmation from {o.get('electric_utility') or 'the transmission service provider'} that {load:,.0f} MW can be served on a schedule the buyer accepts; the study's cost is the buyer's"})
    need = _n(t.get("water_afy")) or 0.0
    if need > 0 and "water" not in ver and "water_ccn" not in ver:
        path = (f"a permit path from {permit_from(o)} for about {need:,.0f} acre-feet a year" if _named(o.get("gcd"))
                else f"a supply of about {need:,.0f} acre-feet a year confirmed by a test well or a will-serve")
        out.append({"key": "water", "label": "Water supply",
                    "why": path + "; the seller to allow a test well during feasibility"})
    if _named(o.get("in_city")) and "zoning" not in ver:
        out.append({"key": "zoning", "label": "Zoning and entitlement", "why": f"the City of {str(o['in_city']).title()} approving the zoning the program needs, the seller to join any application"})
    elif _named(o.get("etj_of")) and "zoning" not in ver:
        out.append({"key": "plat", "label": "Platting in the ETJ", "why": f"a development agreement or plat approval from {str(o['etj_of']).title()} and the county on terms the buyer accepts"})
    hw = _n(o.get("highway_m"))
    if hw is not None and hw <= 400 and "access" not in ver:
        out.append({"key": "access", "label": "TxDOT access permit", "why": "an access permit for the state-highway frontage on terms the buyer accepts"})
    if _named(o.get("special_appraisal")) or (_n(o.get("rollback_est")) or 0) > 0:
        out.append({"key": "rollback", "label": "Rollback taxes", "why": "the tract is under special appraisal; the rollback tax on the change of use is the seller's (TREC ¶13 — the party changing the use usually pays; the LOI puts it on the seller)"})
    if (_n(o.get("sfha_fraction")) or 0) > 0.05:
        out.append({"key": "flood", "label": "Floodplain", "why": f"{(_n(o.get('sfha_fraction')) or 0) * 100:.0f}% of the parcel is mapped flood hazard; the seller to deliver any elevation certificate or LOMR it holds, and the price may adjust to the developable acreage on the survey"})
    enc = site.get("encumbrances") or {}
    if isinstance(enc, dict) and (_n(enc.get("encumbered_acres")) or 0) > 0:
        out.append({"key": "easements", "label": "Mapped corridors", "why": f"about {enc.get('encumbered_acres'):,.1f} acres sit in mapped easement corridors; the survey to locate each, and the buyer may object to any not disclosed"})
    if _n(o.get("acres")) and (site.get("geometry") or {}).get("gis_acres") and abs((_n((site.get('geometry') or {}).get('gis_acres')) or 0) - (_n(o.get('acres')) or 0)) > 0.05 * (_n(o.get("acres")) or 1):
        out.append({"key": "acreage", "label": "Price per surveyed acre", "why": "the roll's acres and the mapped outline disagree; the price is per acre on the survey"})
    return out


# ------------------------------------------------------------------ letter --

def letter(kind: str, site: dict, offer: dict, buyer: str = "", to: str = "", contingencies_: list | None = None, counter_of: dict | None = None) -> str:
    """The letter: a non-binding LOI, an offer to purchase, or the response to a counter."""
    o = site.get("overview") or {}; t = site.get("target") or {}
    acres = _n(offer.get("acres")) or _n(o.get("acres")) or 0.0
    price = _n(offer.get("price")) or 0.0
    where = f"about {acres:,.1f} acres in {site.get('county')} County, Texas (appraisal account {site.get('apn')})"
    who = to or "the owner of record"
    buyer = buyer or "the buyer"
    cons = contingencies_ if contingencies_ is not None else (offer.get("contingencies") or [])
    per = f" ({_money(price / acres)} an acre)" if acres and price else ""
    L: list[str] = []
    if kind == "loi":
        L += [f"To: {who}", f"Re: Letter of intent — {where}", "",
              f"{buyer} proposes to purchase the property on the terms below. This letter states our intent and is not binding on either party except the paragraphs on confidentiality and access; a purchase and sale agreement on the TREC/TAR form or a negotiated contract will follow.", "",
              f"  1. Purchase price: {_money(price)}{per}, payable in cash at closing.",
              f"  2. Earnest money: {_money(offer.get('earnest'))}, deposited with the title company within three business days of the contract's effective date; refundable during the feasibility period.",
              f"  3. Termination option: {_money(offer.get('option_fee'))} paid to the seller for an unrestricted right to terminate during a feasibility period of {int(offer.get('feasibility_days') or 90)} days from the effective date.",
              f"  4. Closing: {int(offer.get('closing_days') or CLOSING_DAYS)} days after the feasibility period ends, at a title company of the buyer's choosing."]
        ex = offer.get("extensions") or {}
        if ex.get("count"):
            L.append(f"  5. Extensions: up to {int(ex['count'])} extensions of the feasibility period of {int(ex['days'])} days each, each for an additional {_money(ex['earnest_each'])} of earnest money credited to the price.")
        n = 6 if ex.get("count") else 5
        L.append(f"  {n}. Access: the buyer and its consultants may enter the property during the feasibility period for surveys, borings, a test well and environmental assessment, restoring any disturbance.")
        L.append(f"  {n + 1}. Confidentiality: the parties keep the terms of this letter confidential until closing, except as either must disclose to its advisers and lenders.")
        L.append(f"  {n + 2}. Broker: each party pays any broker it engaged.")
        if cons:
            L += ["", "The purchase would be conditioned on:"] + [f"  - {c.get('label')}: {c.get('why')}." for c in cons]
        L += ["", f"This proposal is open for {int(offer.get('expires_days') or EXPIRES_DAYS)} business days from the date below. We are prepared to move to contract promptly on acceptance.", ""]
    elif kind == "offer":
        L += [f"To: {who}", f"Re: Offer to purchase — {where}", "",
              f"{buyer} offers to purchase the property for {_money(price)}{per}, on the TREC Unimproved Property or Farm and Ranch contract with these terms:", "",
              f"  - Earnest money {_money(offer.get('earnest'))}; termination option {_money(offer.get('option_fee'))} for {int(offer.get('feasibility_days') or 90)} days;",
              f"  - closing {int(offer.get('closing_days') or CLOSING_DAYS)} days after the feasibility period; cash at closing;",
              "  - the seller conveys by general warranty deed, delivers a title commitment and any survey it holds, and pays the owner's title policy;",
              "  - the seller conveys all of the mineral estate it owns and delivers any surface-use waiver it holds."]
        if cons:
            L += ["", "Conditions:"] + [f"  - {c.get('label')}: {c.get('why')}." for c in cons]
        L += ["", f"This offer is open for {int(offer.get('expires_days') or EXPIRES_DAYS)} business days from the date below.", ""]
    else:                                                                  # a counter recorded, and the response to it
        their = counter_of or {}
        L += [f"To: {who}", f"Re: Response to your counter — {where}", "",
              f"Thank you for your counter of {_money(their.get('price'))}" + (f" ({_money((_n(their.get('price')) or 0) / acres)} an acre)" if acres and _n(their.get("price")) else "") + f" against our {KINDS.get(their.get('kind') or 'loi', 'proposal').lower()} of {_money(their.get('parent_price'))}." if their else "",
              f"{buyer} responds at {_money(price)}{per}, with the other terms of our letter unchanged" + (f" except: {offer.get('note')}" if offer.get("note") else "") + ".", "",
              f"This response is open for {int(offer.get('expires_days') or EXPIRES_DAYS_COUNTER)} business days from the date below.", ""]
    prog = f"{t.get('label') or t.get('use') or 'a development'}"
    L += [f"Program: {prog}" + (f", {t.get('load_mw'):,.0f} MW" if _n(t.get("load_mw")) else "") + ".", "", f"{buyer}", time.strftime("%Y-%m-%d")]
    return "\n".join(x for x in L if x is not None)


# ----------------------------------------------------------------- history --

def _per_acre(o: dict) -> float | None:
    p = _n(o.get("price")); a = _n(o.get("acres"))
    return round(p / a) if p and a else None


def history(offers: list[dict], tasks: list[dict] | None = None, comms: list[dict] | None = None, now: float | None = None) -> dict:
    """The negotiation as rounds: every offer and counter in order, the gap
    between the two sides' last figures, the days since the first letter,
    the open and overdue deadlines, and what the pipeline stage should be."""
    now = now or time.time()
    live = [o for o in offers if o.get("status") != "withdrawn"]
    live.sort(key=lambda o: o.get("created") or 0)
    rounds = []
    for i, o in enumerate(live, 1):
        rounds.append({"round": i, "id": o.get("id"), "kind": o.get("kind"), "direction": o.get("direction"), "price": _n(o.get("price")), "per_acre": _per_acre(o), "status": o.get("status"),
                       "at": o.get("sent_at") or o.get("created"), "date": _day(o.get("sent_at") or o.get("created")), "expires_at": o.get("expires_at"), "parent_id": o.get("parent_id")})
    ours = [r for r in rounds if r["direction"] == "out" and r["status"] not in ("draft",)]
    theirs = [r for r in rounds if r["direction"] == "in"]
    our_last = ours[-1] if ours else None
    their_last = theirs[-1] if theirs else None
    gap = gap_pct = None
    if our_last and their_last and our_last["price"] and their_last["price"]:
        gap = their_last["price"] - our_last["price"]; gap_pct = gap / our_last["price"]
    accepted = next((r for r in reversed(rounds) if r["status"] == "accepted"), None)
    rejected = [r for r in rounds if r["status"] == "rejected"]
    open_ = [r for r in rounds if r["status"] in ("sent", "countered")]
    tasks = tasks or []
    open_tasks = [t for t in tasks if not t.get("done_at")]
    overdue = [t for t in open_tasks if (t.get("due_at") or 0) and t["due_at"] < now]
    nxt = min((t for t in open_tasks if t.get("due_at")), key=lambda t: t["due_at"], default=None)
    first = min((r["at"] for r in rounds if r["at"]), default=None)
    stage = None
    if accepted:
        stage = "diligence"
    elif any(r["direction"] == "out" and r["status"] in ("sent", "countered", "rejected", "expired") for r in rounds):
        stage = "loi"
    elif comms:
        stage = "contacted"
    return {"rounds": rounds, "n": len(rounds), "our_last": our_last, "their_last": their_last, "gap": gap, "gap_pct": gap_pct, "accepted": accepted, "rejected": len(rejected), "open": len(open_),
            "days": round((now - first) / 86400) if first else None, "open_tasks": len(open_tasks), "overdue": len(overdue), "next_due": ({"title": nxt.get("title"), "due_at": nxt.get("due_at"), "date": _day(nxt.get("due_at")), "kind": nxt.get("kind")} if nxt else None),
            "comms": len(comms or []), "last_comm": max((c.get("at") or 0 for c in comms or []), default=None) or None, "stage": stage}


def summary(h: dict | None) -> dict | None:
    """What the site payload carries: the figures and the dates, never a name."""
    if not h or not (h.get("n") or h.get("open_tasks") or h.get("comms")):
        return None
    return {k: h.get(k) for k in ("n", "rounds", "our_last", "their_last", "gap", "gap_pct", "accepted", "rejected", "open", "days", "open_tasks", "overdue", "next_due", "comms", "last_comm", "stage")}


def facts(h: dict | None) -> list[str]:
    """The lines the memo carries."""
    if not h or not h.get("n"):
        out = []
        if h and h.get("open_tasks"):
            out.append(f"{h['open_tasks']} acquisition task(s) open" + (f", {h['overdue']} overdue" if h.get("overdue") else "") + (f"; next: {h['next_due']['title']} by {h['next_due']['date']}" if h.get("next_due") else "") + ".")
        return out
    out = []
    ol, tl = h.get("our_last"), h.get("their_last")
    if ol:
        out.append(f"{KINDS.get(ol['kind'], ol['kind'])} {ol['status']} {ol['date']} at {_money(ol['price'])}" + (f" ({_money(ol['per_acre'])} an acre)" if ol.get("per_acre") else "") + ".")
    if tl:
        out.append(f"The other side's last figure: {_money(tl['price'])}" + (f" ({_money(tl['per_acre'])} an acre)" if tl.get("per_acre") else "") + f" on {tl['date']}" + (f"; the gap is {_money(h['gap'])} ({h['gap_pct'] * 100:+.0f}%)." if h.get("gap") is not None else "."))
    if h.get("accepted"):
        out.append(f"Accepted at {_money(h['accepted']['price'])} on {h['accepted']['date']}; the contract and the feasibility period follow.")
    elif h.get("rejected"):
        out.append(f"{h['rejected']} round(s) rejected.")
    if h.get("n"):
        d = h.get("days")
        over = "" if d is None else f" over {d} day" + ("" if d == 1 else "s")
        logged = f"; {h['comms']} communication(s) logged" if h.get("comms") else ""
        out.append(f"{h['n']} round(s){over}{logged}.")
    if h.get("open_tasks"):
        out.append(f"{h['open_tasks']} task(s) open" + (f", {h['overdue']} overdue" if h.get("overdue") else "") + (f"; next: {h['next_due']['title']} by {h['next_due']['date']}" if h.get("next_due") else "") + ".")
    return out


def tasks_for(kind: str, offer: dict, sent_at: float) -> list[dict]:
    """The deadlines a sent letter sets: the response date, and on an offer
    the earnest, the feasibility period and the closing as they would fall."""
    day = 86400.0
    out = [{"kind": "respond", "title": f"{KINDS.get(kind, 'Letter')}: response due", "due_at": sent_at + int(offer.get("expires_days") or EXPIRES_DAYS) * 1.4 * day}]
    if kind == "offer":
        out.append({"kind": "earnest", "title": "Earnest money to the title company", "due_at": sent_at + 3 * day + int(offer.get("expires_days") or EXPIRES_DAYS) * 1.4 * day})
        feas = sent_at + (int(offer.get("expires_days") or EXPIRES_DAYS) * 1.4 + int(offer.get("feasibility_days") or 90)) * day
        out.append({"kind": "feasibility", "title": "Feasibility period ends", "due_at": feas})
        out.append({"kind": "closing", "title": "Closing", "due_at": feas + int(offer.get("closing_days") or CLOSING_DAYS) * day})
    return out


def validate(kind: str, direction: str, price, acres, parent: dict | None) -> str | None:
    """The reason a proposed offer is refused, or None."""
    if kind not in KINDS:
        return f"kind must be one of {', '.join(KINDS)}"
    if direction not in DIRECTIONS:
        return "direction must be out (ours) or in (theirs)"
    p = _n(price)
    if p is None or p <= 0:
        return "the price is a number of dollars above zero"
    if acres is not None and (_n(acres) is None or _n(acres) <= 0):                       # type: ignore[operator]
        return "acres, when given, is a number above zero"
    if kind == "counter" and not parent:
        return "a counter answers an offer: name the offer it answers (parent_id)"
    if parent and parent.get("status") not in ("sent", "countered"):
        return f"the offer answered is {parent.get('status')}; only a sent or countered offer can be answered"
    return None
