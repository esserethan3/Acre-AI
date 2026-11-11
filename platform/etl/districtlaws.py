"""What a groundwater district's enabling law says it may and may not do, read at render time from
data/water/district_enabling_laws.json (build_district_enabling_laws.py).

WHY. A district's rules say what it charges and how it permits; its enabling law, a chapter of the Special District
Local Laws Code, says what the Legislature lets it do at all: the most it may tax on $100 of valuation, the most a
production or export fee may be, whether it may sell or supply water, whether it may take land by eminent domain, and in
some chapters that it may appear before the Railroad Commission on an injection well application or that wells the
Commission permits are outside its rules. For a buyer the tax limit is part of the holding cost, the fee limit bounds what
the district's own schedule can become, and the Railroad Commission provisions say who answers for oilfield water.

WHAT THE CLAUSE SAYS. The chapter it reads, then each limit in the chapter's own terms with its section: a figure as the
store parsed it from the code's own phrase, never converted between units. A limit is not a rate: what the district
charges is in its schedule (districtfees.py), and a tax limit is not the rate the district levies. Where the chapter is
silent the clause says nothing about it, because chapter 36 of the Water Code governs there and it is not read here. A
district with no chapter in the code gets no clause.

FOR THE OILFIELD LENS. oilfield() gives what a chapter says that bears on oilfield water, apart from the rest: for the
supply part, wells the Railroad Commission permits, a limit on an export fee, the chapter's own lines on water leaving
the district and its own lines naming oil, gas, injection, coal or lignite; for the disposal part, the district's
standing before the Commission on an injection well. A provision clause() also says is said in the same words, and a
provision no reader paraphrases is given as the code's own line in quotation marks.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gcdnames                                                             # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_enabling_laws.json")
_USE = {"agricultural": "for agricultural use", "other than agricultural": "for other use", "any purpose": "for any use"}
_USE_ORDER = ("agricultural", "other than agricultural", "any purpose", None)
# what a bar on the district's own dealing in water names, in the order a reader takes it
_VERBS = ("purchase", "sell", "transport", "export", "distribute", "supply")
# the two Railroad Commission provisions, in the words the groundwater line and the oilfield lens both say them
_STANDING = "may appear before the Railroad Commission on an injection well application"
_RRC_WELLS = ("wells the Railroad Commission permits are outside its rules, and water produced under that permit "
              "may leave the district without its permit")
# a line of a chapter's oil, gas and mining provisions that bears on oilfield water names one of these
_OILFIELD_WORDS = re.compile(r"\boil\b|\bgas\b|\binjection\b|\blignite\b|\bcoal\b", re.I)


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def chapter_for(district) -> tuple[str, dict] | None:
    """(chapter number, its record) for the district named, matched as gcdnames matches names; never a fuzzy match."""
    doc = _load()
    ds = doc.get("districts") or {}
    if not district or str(district).upper() == "NONE":
        return None
    k = gcdnames.match(district, ds)
    num = (ds.get(k) or {}).get("chapter") if k else None
    if not num:
        return None
    ch = (doc.get("chapters") or {}).get(num)
    return (str(num), ch) if ch else None


def _money(dollars: float) -> str:
    if dollars >= 1:
        return f"${dollars:,.2f}".replace(".00", "")
    return f"{round(dollars * 100, 4):g}¢"


def _per(unit: str) -> str:
    return "an acre-foot" if unit == "acre-foot" else "per 1,000 gallons"


_WHOLE = ("rrc_injection_standing", "rrc_permitted_wells", "eminent_domain")     # read over the whole section


def _cite(p: dict) -> str:
    """The section, with its subsection where a provision read line by line starts on one: "8802.1045(a)"."""
    m = re.match(r"^\(([a-z])\)", p["lines"][0]) if p["kind"] not in _WHOLE else None
    return p["section"] + (f"({m.group(1)})" if m else "")


def _secs(ps: list[dict]) -> str:
    out: list[str] = []
    for p in ps:
        c = _cite(p)
        if c not in out:
            out.append(c)
    return ("§ " if len(out) == 1 else "§§ ") + ", ".join(out)


def _tax(ps: list[dict]) -> str:
    no = [p for p in ps if p["kind"] == "no_tax"]
    lim = [p for p in ps if p["kind"] == "tax_limit" and not any(f.get("additional") for f in p["figures"])]
    if no and not lim:
        return f"no property tax ({_secs(no)})"
    if not lim:
        return ""
    mo = [p for p in lim if p["pays_for"] != ["bonds and notes"]]
    debt = [p for p in lim if p["pays_for"] == ["bonds and notes"]]
    said = []
    if mo:
        p = mo[0]
        v = min(f["dollars_per_100"] for f in p["figures"])
        said.append(f"property tax at most {_money(v)} per $100 of valuation"
                    + (" for maintenance and operations" if p["pays_for"] == ["maintenance and operations"] else "")
                    + (" with the voters' approval" if p["voter_approval"] else "") + f" ({_secs([p])})")
    if debt:
        p = debt[0]
        v = min(f["dollars_per_100"] for f in p["figures"])
        said.append(f"{'' if mo else 'property tax '}at most {_money(v)} per $100 for bonds and notes"
                    + (" with the voters' approval" if p["voter_approval"] else "") + f" ({_secs([p])})")
    return " and ".join(said)


def _groups(ps: list[dict]) -> list[list[dict]]:
    """Fee limits as the chapter states them: the items of one list (one section, the same lines introducing them) are
    one limit; a provision standing on its own line is a limit of its own."""
    out: dict[tuple, list[dict]] = {}
    for i, p in enumerate(ps):
        lead = tuple(p["lines"][:-1])
        out.setdefault((p["section"], lead) if lead else (p["section"], i), []).append(p)
    return list(out.values())


def _fee(ps: list[dict]) -> list[str]:
    fees = [p for p in ps if p["kind"] == "fee_limit"]
    prod = [g for g in _groups([p for p in fees if not p["export"]]) if any(p.get("figures") for p in g)]
    said = []
    if prod:
        g = prod[0]
        figs = sorted((f for p in g for f in (p.get("figures") or [])),
                      key=lambda f: _USE_ORDER.index(f["use"]) if f["use"] in _USE_ORDER else 9)
        words: list[str] = []
        for f in figs:
            w = f"{_money(f['dollars'])} {_per(f['per'])}" + (f" {_USE[f['use']]}" if f.get("use") in _USE else "")
            if w not in words:
                words.append(w)
        esc = next((p["escalator_percent_a_year"] for p in fees
                    if p.get("escalator_percent_a_year") and p["section"] == g[0]["section"]), None)
        rest = sorted({p["section"] for gg in prod[1:] for p in gg})
        said.append("production fee at most " + " and ".join(words) + (f", rising at most {esc}% a year" if esc else "")
                    + f" ({_secs(g)}" + (f"; other limits in {'§' if len(rest) == 1 else '§§'} {', '.join(rest)}" if rest else "")
                    + ")")
    exp = [p for p in fees if p["export"]]
    if exp:
        p = exp[0]
        if p.get("relative"):
            r = p["relative"]
            said.append(f"export fee at most {r['percent']} percent of the {r['of']} charged by {r['by']} ({_secs([p])})")
        elif p.get("figures"):
            f = p["figures"][0]
            both = re.search(r"production and export|combined", p["lines"][-1], re.I)
            said.append(f"{'production and export fee together' if both else 'export fee'} at most "
                        f"{_money(f['dollars'])} {_per(f['per'])} ({_secs([p])})")
    return said


def _trade(ps: list[dict]) -> str:
    t = [p for p in ps if p["kind"] == "no_water_trade"]
    if not t:
        return ""
    water = [p for p in t if not re.search(r"\brights\b", p["lines"][-1], re.I)]
    rights = [p for p in t if re.search(r"\brights\b", p["lines"][-1], re.I)]
    said = []
    if water:
        text = " ".join(p["lines"][-1] for p in water).lower()
        verbs = [v for v in _VERBS if re.search(rf"\b{v}\b", text)]
        if re.search(r"produce groundwater for the purpose of sale", text):
            verbs.append("produce for sale")
        if verbs:
            said.append(("may not " + (", ".join(verbs[:-1]) + " or " + verbs[-1] if len(verbs) > 1 else verbs[0]) + " water")
                        + f" ({_secs(water)})")
    if rights:
        text = " ".join(p["lines"][-1] for p in rights).lower()
        what = "buy groundwater rights" if "purchase" in text else "sell or grant rights in its groundwater"
        said.append(f"may not {what}" + (" except as the section allows" if re.search(r"\bunless\b|\bexcept\b", text) else "")
                    + f" ({_secs(rights)})")
    return "; ".join(said)


def clause(district) -> str:
    """One clause on what the district's enabling law limits, or ""."""
    hit = chapter_for(district)
    if not hit:
        return ""
    num, ch = hit
    ps = ch.get("provisions") or []
    bits = [b for b in [_tax(ps)] + _fee(ps) if b]
    st = [p for p in ps if p["kind"] == "rrc_injection_standing"]
    if st:
        bits.append(f"{_STANDING} ({_secs(st)})")
    rw = [p for p in ps if p["kind"] == "rrc_permitted_wells"]
    if rw:
        bits.append(f"{_RRC_WELLS} ({_secs(rw)})")
    tr = _trade(ps)
    if tr:
        bits.append(tr)
    ed = [p for p in ps if p["kind"] == "eminent_domain" and p.get("power") == "none"]
    if ed:
        bits.append(f"no eminent domain ({_secs(ed)})")
    if not bits:
        return ""
    read = meta().get("retrieved") or ""
    return (f"its enabling law (Special District Local Laws Code ch. {num}" + (f", read {read}" if read else "") + "): "
            + "; ".join(bits) + " — the Legislature's limits, not what the district charges or levies")


def _quote(p: dict) -> str:
    """A provision in the code's own words, with its section: the lines that introduce a list item and then the item,
    the "; and" or "; or" that closes an item dropped, and a line that only introduces a list ended with an ellipsis.
    A quotation mark inside the line is written as a single one."""
    text = re.sub(r";\s*(?:and|or)$", "", " ".join(ln.strip() for ln in p["lines"])).rstrip(";").replace('"', "'")
    return f'"{text}{" …" if text.endswith(":") else ""}" ({_secs([p])})'


def oilfield(district) -> dict | None:
    """What the district's enabling law says that bears on oilfield water: {"chapter", "read", "supply": [...],
    "disposal": [...]}, each list empty where the chapter says nothing of the kind; None for a district with no chapter
    in the code. supply: wells the Railroad Commission permits and a limit on an export fee, each in clause()'s words,
    then the chapter's own lines on water leaving the district and its own lines naming oil, gas, injection, coal or
    lignite (a line that only introduces a list is left out where an item of the list, or a limit read from it, is
    said). disposal: the district's standing before the Commission on an injection well, in clause()'s words. A
    chapter's silence is not read as anything: chapter 36 of the Water Code governs there."""
    hit = chapter_for(district)
    if not hit:
        return None
    num, ch = hit
    ps = ch.get("provisions") or []
    supply: list[str] = []
    rw = [p for p in ps if p["kind"] == "rrc_permitted_wells"]
    if rw:
        supply.append(f"{_RRC_WELLS} ({_secs(rw)})")
    supply += [s for s in _fee(ps) if s.startswith(("export fee", "production and export fee"))]
    own = [p for p in ps if p["kind"] == "export"
           or (p["kind"] == "oil_gas_mining" and _OILFIELD_WORDS.search(p["lines"][-1]))]
    for p in own:
        # a line that only introduces a list says nothing the list's own items, or a limit read from them, do not
        lead_only = p["lines"][-1].rstrip().endswith(":")
        said_already = any(f"({_secs([p])})" in s for s in supply) or any(
            q is not p and q["section"] == p["section"] and q["lines"][:len(p["lines"])] == p["lines"] for q in own)
        if not (lead_only and said_already):
            supply.append(_quote(p))
    st = [p for p in ps if p["kind"] == "rrc_injection_standing"]
    return {"chapter": num, "read": meta().get("retrieved") or None, "supply": supply,
            "disposal": [f"{_STANDING} ({_secs(st)})"] if st else []}
