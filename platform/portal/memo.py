#!/usr/bin/env python3
"""
memo — the acquisition memo, in sixty seconds: the document a customer
would pay a consultant five thousand dollars and three weeks for, built
from the Site Intelligence payload the portal already holds.

Sections, in the order a buyer reads them: executive recommendation, site
overview, ownership (flags only), power readiness, water readiness, sewer,
transportation, environmental, flood, topography, restrictions and the
county's gates, market, comparable land, potential problems, outstanding
diligence, next actions. Every figure keeps its tier — a FACT carries its
public source, an ESTIMATE says it is Acre's reading, CONFIRM says whose
answer is still needed — because the memo's value is that a reader can
tell which is which.

Also here: the analysis paragraphs the site page shows, the diligence
list, the next actions, the markdown twin of the memo, and the exports
(CSV, GeoJSON, KML, Excel) of any row set.
"""
from __future__ import annotations
import itertools, math
import csv, io, json, re
import html as _html
import aerial
import ccnprovider
import changes
import readiness as _rd
import offers
import texasday
import outline
from instruments import _cell

MI = 1609.344
SECTION_TITLES = {"power": "Power readiness", "water": "Water readiness", "development": "Development readiness",
                  "transportation": "Transportation", "commercial": "Commercial signals", "land": "Land fit"}


def _n(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _mi(m) -> str:
    v = _n(m)
    return "—" if v is None else f"{v / MI:,.1f} mi" if v >= 160 else f"{v:,.0f} m"


def _elev(v) -> str:
    """An elevation, or a plain statement that none was read.

    This was "{o.get('elev_m') or 0:,.0f} m", so a parcel the slope pass has
    not reached said "Elevation 0 m" — a fact line putting a Texas tract at sea
    level. Same defect as "0 acres on the roll", in a memo the prose sweep does
    not render."""
    n = _n(v)
    return "not read here" if n is None else f"{n:,.0f} m"


def _slope(v) -> str:
    """Mean slope, or a statement that none was measured — "or 0" made an
    unmeasured parcel read as dead flat, which is a claim about the ground."""
    n = _n(v)
    return "not measured here" if n is None else f"{n:.1f}%"


def _money(v) -> str:
    v = _n(v)
    return "—" if v is None else f"${v:,.0f}"


def _pct(v) -> str:
    v = _n(v)
    return "—" if v is None else f"{100 * v:.0f}%"


# WHAT A MEMO'S HEAD SAYS OF A TRACT AND A TARGET (2026-12-16). The heads and the overview tables printed
# "{acres or 0:,.1f} acres" and "{lat or 0:.5f}, {lon or 0:.5f}", so a tract with no acreage or no coordinates on the
# record was "0.0 acres" at "0.00000, 0.00000", and one of 0.04 acres "0.0 acres" too. The target was given by whole
# numbers: a load of 7.5 MW as "8 MW", a need of 0.4 acre-feet as "0 acre-ft/yr". Each is said by one of these.
def _acres_head(v) -> str:
    """A tract's acres as a memo's head gives them: to one decimal, to two under one acre, and a plain statement
    where the record holds none."""
    n = _n(v)
    if n is None or n <= 0:
        return "acreage not on the record"
    return f"{n:,.2f} acres" if n < 1 else f"{n:,.1f} acres"


def _size(o: dict) -> str:
    """The tract's acres with the basis of the figure, or the plain statement alone where the record holds none."""
    n = _n(o.get("acres"))
    return _acres_head(n) + (f" — {o.get('acres_basis') or 'mapped polygon'}" if n is not None and n > 0 else "")


def _centroid(o: dict, note: str = "") -> str:
    """The centroid's coordinates, with a note after them if one is given, or a plain statement that the record
    holds none."""
    lat, lon = _n(o.get("lat")), _n(o.get("lon"))
    return f"{lat:.5f}, {lon:.5f}{note}" if lat and lon else "coordinates not on the record"


def _target_figures(t: dict) -> str:
    """A target's load and its need as they are, each after a comma, and nothing of one the target does not have:
    ", 150 MW, 1,500 acre-ft/yr"."""
    load, need = _n(t.get("load_mw")) or 0.0, _n(t.get("water_afy")) or 0.0
    return (f", {load:,.10g} MW" if load > 0 else "") + (f", {_rd._afy(need)} acre-ft/yr" if need > 0 else "")


def _net_of_gross(lots: dict) -> str:
    """The lot test's net developable acres of the gross, or a plain statement where it measured none."""
    net, gross = _n(lots.get("net_acres")), _n(lots.get("gross_acres"))
    return (f"Net developable {net:,.0f} of {gross:,.0f} gross acres" if net is not None and gross
            else "Net developable acreage not measured")


def _both(v):
    """A stamp that joins two of a layer's areas at one point, "Edwards / Trinity", said as both (2026-12-20); a slash
    inside one name, "Barton Springs/Edwards Aquifer CD", joins nothing."""
    return v if v is None else " and ".join(x.strip() for x in str(v).split(" / "))


def _ccn(v, each: bool = False):
    """The holder of a certificate, or both where two overlap, "A WSC | CITY OF B" (2026-12-25), for a letter "each of"
    them; a stamp that names none as it stands."""
    return ("each of " if each and len(ccnprovider.parts(v)) > 1 else "") + ccnprovider.said(v) or v


def _aq_gcd(o: dict) -> str:
    """The memo's aquifer and district cell, each stamp's names said as both."""
    return (_esc(_stamp(_both(o.get("aquifer")), "outside every major aquifer")) + " / "
            + _esc(_stamp(_both(o.get("gcd")), "no groundwater district at the centroid")))


def _stamp(v, none_text: str) -> str:
    """A stamped field's three states, kept apart: never read (None) is "not evaluated", read and
    empty ("NONE") is the row's own words for none, anything else is the value. A parcel the pass
    never reached must not read as one it found outside every district."""
    if v is None or str(v).strip() == "":
        return "not evaluated"
    return none_text if str(v).strip().upper() == "NONE" else str(v)


def _esc(s) -> str:
    return _html.escape("" if s is None else str(s))


def _top_pct_text(rank, top_pct, analysed) -> str | None:
    if rank and top_pct is not None:
        share = f" (the top {top_pct:.2f}%)" if top_pct >= 0.01 else ""
        return f"#{rank} of {analysed:,} Texas parcels analysed against these criteria{share}"
    return None


# ---------------------------------------------------------------- analysis --

def analysis(site: dict) -> list[str]:
    """The AI Analysis: a few paragraphs a reader can act on, written from
    the engine's own facts, estimates and confirmations — nothing the data
    does not carry."""
    o = site["overview"]; s = site["sections"]; t = site["target"]
    # the program with its article: a target's label is a heading, and "for a {label}" read "for a industrial /
    # manufacturing" and "for a master-planned residential" (2026-12-16)
    use = _rd.as_a(t)
    paras = []
    v = site["verdict"]; r = site["readiness"]
    lead = {"LIKELY GO": f"This is a site to pursue for {use}.",
            "INVESTIGATE": f"This site is worth a closer look for {use}, with specific questions to answer before "
                           "spending on diligence.",
            "LIKELY NO-GO": f"Acre would not spend diligence money on this site for {use}."}.get(v, "")
    why = []
    for reason in site["reasons"][:3]:
        if reason.startswith("readiness "):
            if "weak:" in reason:
                # the reason lists them "water, land": a space put after each comma doubled the one already there
                weak = [x.strip() for x in reason.split("weak:", 1)[1].split(";")[0].split(",") if x.strip()]
                if weak:
                    why.append(("The weak component is " + weak[0] if len(weak) == 1 else
                                "The weak components are " + ", ".join(weak[:-1]) + " and " + weak[-1]) + ".")
            if "of the inputs measured" in reason:
                why.append("Only " + reason.split("only", 1)[1].strip() + ".")
            if "every measured component" in reason:
                why.append("Every measured component is at 45 or better.")
        else:
            why.append(reason[0].upper() + reason[1:] + ("" if reason.endswith(".") else "."))
    paras.append(f"{lead} Site readiness is {r:.0f}/100 on {site['coverage']:.0%} measured inputs. " + " ".join(why) if r is not None else lead)
    by: dict = {}                      # paragraph per component, emitted in the target's weight order below
    p = s["power"]
    if p["score"] is not None:
        line = f"Power scores {p['score']:.0f}/100. " + _clauses(p["facts"][:3])
        if p["estimates"]:
            line += " Acre's reading: " + "; ".join(p["estimates"][:2]) + "."
        if p["confirm"]:
            line += " Still to confirm: " + "; ".join(p["confirm"][:2]) + "."
        by["power"] = line
    w = s["water"]
    if w["score"] is not None:
        # a target with no need is scored against none, and a need under an acre-foot is said as it is: both read
        # "against 0 acre-feet a year"
        need = _n(t.get("water_afy")) or 0.0
        line = (f"Water scores {w['score']:.0f}/100"
                + (f" against {_rd._afy(need)} acre-feet a year" if need > 0 else "") + ". " + _clauses(w["facts"][:3]))
        if w["estimates"]:
            line += " Acre's reading: " + "; ".join(w["estimates"][:2]) + "."
        if w["confirm"]:
            line += " Still to confirm: " + "; ".join(w["confirm"][:2]) + "."
        by["water"] = line
    d = s["development"]
    if d["score"] is not None:
        line = f"Development scores {d['score']:.0f}/100. " + _clauses(d["facts"][:3])
        if d["penalties"]:
            line += " Against it: " + "; ".join(d["penalties"][:3]) + "."
        by["development"] = line
    tr = s["transportation"]
    if tr["score"] is not None:
        by["transportation"] = f"Transportation scores {tr['score']:.0f}/100. " + _clauses(tr["facts"][:3])
    c = s["commercial"]
    if c["score"] is not None:
        line = f"Commercially, " + _clauses(c["facts"][:3])
        if o.get("owner_is_entity") is not None:
            line += (" The owner of record is an entity" if o.get("owner_is_entity") else " The owner of record is an individual or family")
            line += _tenure_clause(o)
            line += (", with an out-of-state mailing address." if o.get("owner_out_of_state") else ".")
        by["commercial"] = line
    # The engine's weights for this target decide which paragraph comes first: power for a data
    # center, development and the market for a residential community. Ties keep the engine's order.
    wts = site.get("weights") or {}
    for k in sorted(by, key=lambda k_: -(wts.get(k_) or 0)):
        paras.append(by[k])
    sp = site.get("success_probability") or {}
    if sp.get("value") is not None:
        paras.append(f"Acre's success probability for sites like this is {sp['value']:.0%}, from {sp.get('note')}.")
    return paras


def _clauses(facts: list) -> str:
    """The engine's facts are clauses without a full stop; joined with
    semicolons and closed with one they read as a sentence, not a run-on."""
    facts = [str(f).strip().rstrip(".;") for f in facts if f]
    return ("; ".join(facts) + ".") if facts else ""


def _tenure_clause(o: dict) -> str:
    """Tenure as the roll history measured it (the bracket from the StratMap
    vintages) before the 2024 roll's own years, which can say 1 where the
    bracket says 8 or more."""
    def yrs(n: float) -> str:
        return f"{n:.0f} year" + ("" if round(n) == 1 else "s")
    tmin, tmax, ten = o.get("tenure_min_years"), o.get("tenure_max_years"), o.get("tenure_years")
    # UNDER A YEAR (2026-12-16). A floor under one year read "holding for at least 0 years", a ceiling of nought
    # "under 0 years" and a roll's count that rounds to nought "0 years". Each is said as the engine's own line says
    # it (commercial_readiness in readiness.py).
    if tmin is not None:
        if math.floor(tmin) >= 1:
            return f" holding for at least {yrs(math.floor(tmin))}"   # a floor of 7.5 is "at least 7", never 8
        return " (the rolls can show under a year of holding)"
    if tmax is not None:
        return f" holding for under {yrs(max(1, math.ceil(tmax)))}"   # a ceiling of 2.5 is "under 3"
    if ten is not None:
        if round(ten) < 1:
            return " holding for under a year (the roll's own flag)"
        return f" holding for {yrs(ten)} (the roll's own flag)"
    return ""


def problems(site: dict) -> list[str]:
    out = list(dict.fromkeys(site.get("penalties") or []))
    g = site.get("gates") or {}
    if g.get("note"):
        out.append(g["note"])
    elif g.get("unverified"):
        out.append(f"{g['unverified']} of {g['n']} encoded county rule nodes "
                   + ("is" if g["unverified"] == 1 else "are") + " not yet verified against the adopted text")
    if (site.get("coverage") or 0) < 0.7:
        out.append(f"only {site['coverage']:.0%} of the engine's inputs are measured here — the score can move when the missing passes run")
    return out[:12]


def diligence(site: dict) -> list[str]:
    import present
    seen, out = set(), []
    for c in site.get("confirm") or []:
        if c not in seen:
            seen.add(c); out.append(c)
    card = site.get("card") or {}
    for k in card.get("not_measured") or []:
        out.append(f"{k}: not measured — order it")
    out += ["Title commitment and survey (easements, access, minerals, the legal description behind the roll)",
            "Phase I environmental site assessment", "Geotechnical borings for the building pads",
            "Written will-serve letters: electric, water, wastewater, fiber"]
    return present.outstanding(out, 14)


def _kept_back(of: dict) -> str:
    """What the copy of a memo that is written for a project's outside consultants says of the part that is not in it
    (guest.py); nothing in the client's own."""
    kept = (of.get("kept_back") or {}).get("deal")
    return f"This copy is for the project's outside consultants: {kept}, and is not in it." if kept else ""


def next_actions(site: dict) -> list[str]:
    v = site["verdict"]; o = site["overview"]; t = site["target"]
    acts = []
    if v == "LIKELY NO-GO":
        acts.append("Do not spend on diligence; keep the parcel on the watch list in case the data under it changes (queue, roll, projects)")
        return acts
    util = o.get("electric_utility")
    # WHAT THE NEXT ACTIONS SAY OF THE RECORD (2026-12-16). The voltage was printed as the record keeps it: "345.0
    # kV", HIFLD's mark for an unrecorded one ("-999999.0 kV"), and a dash where there is none ("the nearest — kV
    # line"). A target with no load was told to open the conversation about "0 MW", and one with no need to ask the
    # district about "0 acre-feet a year". A target with no load opens no interconnection conversation.
    load, need = _n(t.get("load_mw")) or 0.0, _n(t.get("water_afy")) or 0.0
    kv = _rd.volts(o.get("grid_hv_kv"))
    if load > 0:
        acts.append(f"Open the load-interconnection conversation with {util or 'the transmission service provider'}: "
                    f"{load:,.10g} MW, target energisation year, "
                    + (f"the nearest {kv:,.10g} kV line" if kv else "the nearest transmission line"))
    if o.get("gcd") and str(o["gcd"]).upper() not in ("NONE", "NULL"):       # the pass writes "NONE" where there is no district
        # a two-district stamp: the district that would permit the well, or each by its aquifer (2026-12-20)
        gs = [x.strip() for x in _rd.stamp_read(o["gcd"], {"parcel.major_aquifer": o.get("aquifer")}).split(" / ")]
        acts.append(f"Ask {_rd.names_said(gs, 'or')}" + ("" if len(gs) == 1 else ", whichever permits the well,")
                    + " about permitted production"
                    + (f" for {_rd._afy(need)} acre-feet a year" if need > 0 else "")
                    + " and the spacing and export rules that apply")
    else:
        acts.append("No groundwater district: confirm the county's rule-of-capture position and the aquifer's yield with a test well before relying on it")
    if o.get("water_ccn") and str(o["water_ccn"]).upper() not in ("NONE", "NULL"):
        acts.append(f"Request a capacity and will-serve letter from {_ccn(o['water_ccn'], each=True)}")
    if o.get("sewer_ccn") and str(o["sewer_ccn"]).upper() not in ("NONE", "NULL"):
        acts.append(f"Request a wastewater will-serve letter from {_ccn(o['sewer_ccn'], each=True)}")
    else:
        acts.append("No sewer CCN at the parcel: price an on-site wastewater plant or a TPDES permit into the pro forma")
    a = site.get("acquisition") or {}
    if a.get("accepted"):
        acts.append(f"Offer accepted at ${a['accepted']['price']:,.0f} on {a['accepted']['date']}: execute the purchase agreement, deposit the earnest money and start the feasibility period's clock")
    elif a.get("their_last") and (not a.get("our_last") or a["their_last"]["round"] > a["our_last"]["round"]):
        acts.append(f"Answer the counter at ${a['their_last']['price']:,.0f} of {a['their_last']['date']}" + (f" (the gap is {a['gap_pct'] * 100:+.0f}% on our last figure)" if a.get("gap_pct") is not None else ""))
    elif a.get("our_last") and a["our_last"].get("status") == "sent":
        acts.append(f"{offers.KINDS.get(a['our_last']['kind'], 'Offer')} out at ${a['our_last']['price']:,.0f} since {a['our_last']['date']}: follow up before it expires")
    elif not site.get("kept_back"):                      # (a consultant is told nothing of the deal: guest.py)
        acts.append("Approach the owner of record (an entity" + (" with an out-of-state address" if o.get("owner_out_of_state") else "") + ")" if o.get("owner_is_entity")
                    else "Approach the owner of record (an individual or family; a broker-led approach usually lands better)")
    if a.get("next_due"):
        acts.append(f"Deadline: {a['next_due']['title']} by {a['next_due']['date']}" + (f" — {a['overdue']} task(s) already overdue" if a.get("overdue") else ""))
    if o.get("etj_of") and str(o["etj_of"]).upper() not in ("NONE", "NULL"):
        acts.append(f"Pre-application meeting with {o['etj_of']} (the parcel is in its extraterritorial jurisdiction)")
    if o.get("in_city") and str(o["in_city"]).upper() not in ("NONE", "NULL"):
        acts.append(f"Zoning and entitlement path with {o['in_city']}: {o.get('zoning') or 'zoning to confirm'}")
    acts.append("Order the title commitment and an ALTA survey once the owner engages")
    return acts[:8]


# --------------------------------------------------------------------- HTML --

CSS = """
:root{--ink:#14202b;--mute:#5d6b78;--line:#d9dee3;--paper:#ffffff;--tint:#f3f6f8;--go:#1f7a4d;--inv:#96600d;--nogo:#b3261e;--acc:#1f5560;--fact:#1f5560;--est:#8a5a12;--conf:#6b3fa0}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:14px/1.5 "IBM Plex Sans",-apple-system,"Segoe UI",Helvetica,Arial,sans-serif}
.page{max-width:900px;margin:0 auto;padding:40px 44px}
h1{font-size:26px;margin:0 0 4px;letter-spacing:-.01em}h2{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);margin:34px 0 10px;border-bottom:1px solid var(--line);padding-bottom:6px}
h3{font-size:14px;margin:14px 0 6px}p{margin:6px 0}small,.mute{color:var(--mute)}
.head{display:flex;justify-content:space-between;align-items:flex-start;gap:24px;border-bottom:2px solid var(--ink);padding-bottom:14px}
.brand{font-weight:700;letter-spacing:.14em;font-size:12px;color:var(--acc)}
.verdict{display:inline-block;padding:4px 10px;border-radius:3px;color:#fff;font-weight:700;letter-spacing:.06em}
.go{background:var(--go)}.inv{background:var(--inv)}.nogo{background:var(--nogo)}
.score{font-size:44px;font-weight:700;line-height:1;font-variant-numeric:tabular-nums}
.tiles{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;margin:16px 0}
.tile{border:1px solid var(--line);padding:8px 10px;border-radius:4px}.tile b{display:block;font-size:20px;font-variant-numeric:tabular-nums}.tile span{font-size:11px;color:var(--mute);text-transform:uppercase;letter-spacing:.06em}
table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left}th{color:var(--mute);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.06em}
td.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
ul{margin:6px 0 6px 18px;padding:0}li{margin:3px 0}
.tier{font-size:10px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;margin-right:6px;padding:1px 5px;border-radius:2px;color:#fff}
.tier.fact{background:var(--fact)}.tier.est{background:var(--est)}.tier.conf{background:var(--conf)}.tier.pen{background:var(--nogo)}
.rec{background:var(--tint);padding:16px 18px;border-left:4px solid var(--acc);margin:18px 0}
.decisive{border:1px solid var(--line);border-left:4px solid var(--nogo);padding:10px 14px;margin:14px 0;break-inside:avoid}.decisive b{font-size:12px;letter-spacing:.08em;text-transform:uppercase}
@media (max-width:640px){.page{padding:20px 16px}.tiles{grid-template-columns:repeat(3,1fr)}.head{flex-direction:column}}
.foot{margin-top:40px;border-top:1px solid var(--line);padding-top:10px;font-size:11px;color:var(--mute)}
@media print{.page{padding:0}body{font-size:12px}h2{break-after:avoid}.tiles{break-inside:avoid}}
"""


def _cls(v: str) -> str:
    return {"LIKELY GO": "go", "INVESTIGATE": "inv", "LIKELY NO-GO": "nogo"}.get(v, "inv")


def _tiered(sec: dict) -> str:
    items = ([("fact", f) for f in sec.get("facts") or []] + [("est", f) for f in sec.get("estimates") or []]
             + [("conf", f) for f in sec.get("confirm") or []] + [("pen", f) for f in sec.get("penalties") or []])
    if not items:
        return "<p class=mute>Not measured here yet.</p>"
    lab = {"fact": "Verified fact", "est": "Acre estimate", "conf": "Requires confirmation", "pen": "Against it"}
    return "<ul>" + "".join(f'<li><span class="tier {k}">{lab[k]}</span>{_esc(t)}</li>' for k, t in items) + "</ul>"


def _strong(t: str) -> str:
    """A line written for Markdown on a page: its **bold** words in bold."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", _esc(t))


def _lines(sec: dict) -> str:
    ls = sec.get("lines") or {}
    return ("<table>" + "".join(f"<tr><th>{_esc(k)}</th><td>{_esc(v)}</td></tr>" for k, v in ls.items()) + "</table>") if ls else ""


def _aerial_figure(site: dict) -> str:
    """The cached NAIP window with the parcel-sized circle, embedded so the
    PDF carries it; nothing is fetched here — the site page's first look
    fetches, and a memo written before that says so in one line."""
    import base64
    o = site.get("overview") or {}
    m = aerial.cached(site.get("county") or "", site.get("apn") or "")
    if not m:
        return "<p class=mute>No aerial cached for this parcel yet — the Site Intelligence page fetches the newest NAIP window on its first look.</p>"
    with open(m["png"], "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode("ascii")
    alt = aerial.alt_text(m, site.get("county") or "", site.get("apn") or "", o.get("acres"))
    ac = _n(o.get("acres"))
    circle = ("the circle is the parcel's own area on its centroid" if ac is not None and ac > 0
              else "the circle marks the centroid: the roll gives no acreage")
    return (f"<figure style='margin:10px 0'><img src='data:image/png;base64,{b64}' alt=\"{_esc(alt)}\" style='width:100%;max-width:640px;border:1px solid #ccc'>"
            f"<figcaption class=mute>NAIP {_esc(m.get('date') or '')} at {m.get('gsd_m') or 0.6} m, "
            f"about {_rd.figure(m.get('side_m'))} m across; {circle} — "
            "what the camera saw that day, not a survey. USDA, public domain, via the Planetary Computer.</figcaption></figure>")


def _budget_html(site: dict) -> str:
    """The estimator's lines and the residual, as the memo's section 14."""
    b = site.get("budget") or {}; r = site.get("residual") or {}
    if not b.get("lines"):
        return f"<p class=mute>{_esc(b.get('why_none') or 'No budget: no acreage on the roll.')}</p>"
    rows = "".join(f"<tr><th>{_esc(x['label'])}</th><td>{_esc(_money_range(x['low'], x['high']))}</td><td class=mute>{_esc(x['basis'])}</td></tr>" for x in b["lines"])
    out = (f"<p><b>{_esc(b['label'])}</b> — {b['developed_acres'][0]:,}–{b['developed_acres'][1]:,} developed acres of {b['acres']:,.0f}; "
           f"{_esc(_money_range(b['per_acre'][0], b['per_acre'][1]))} an acre.</p><table>{rows}"
           f"<tr><th>Total</th><td><b>{_esc(_money_range(b['total'][0], b['total'][1]))}</b></td><td class=mute>land {_esc(_money_range(*b['land']))} · hard {_esc(_money_range(*b['hard']))} · soft {_esc(_money_range(*b['soft']))}</td></tr></table>")
    out += "".join(f"<p class=mute>{_esc(n)}</p>" for n in b.get("notes") or [])
    if r.get("residual"):
        out += (f"<h3>Residual land value</h3><p><b>{_esc(r['label'])}</b></p><p>{_esc(r['program'])} · site work {_esc(_money_range(*r['site']))} · "
                f"required return {round(r['margin_pct'][0] * 100)}–{round(r['margin_pct'][1] * 100)}% on cost.</p><p><span class='tier est'>Acre estimate</span> {_esc(r['verdict'])}.</p>")
    elif r.get("why_none"):
        out += f"<p class=mute>Residual land value: {_esc(r['why_none'])}.</p>"
    out += f"<p class=mute>Planning allowances (assumptions {_esc(b.get('version') or '')}, data/costs/assumptions.yaml) — a range, never a bid; {_esc(b.get('basis') or '')}.</p>"
    return out


def _more(n: int | None, one: str, many: str) -> str:
    """The line under a list of which a presentation shows a part."""
    return f"<p class=mute>{n} more {one if n == 1 else many}, not shown in this presentation.</p>" if n else ""


def _verifications_html(site: dict, hidden: int = 0) -> str:
    """The requests on file and their answers — a verified answer is a fact
    with its provenance; a request out is diligence in motion. The recipient's
    name and the response text stay in the workspace; the memo carries the
    authority, the status, the date and the structured answer. `hidden` is how
    many more there are that a presentation does not show."""
    rows = [v for v in site.get("verifications") or [] if v.get("status") != "withdrawn"]
    title = "<h3>Requests and confirmations on file</h3>"
    if not rows:
        return title + _more(hidden, "request on file", "requests on file") if hidden else ""
    out = title + "<table><tr><th>Request</th><th>Status</th><th>Answer</th></tr>"
    for v in rows:
        head = v.get("summary") or ""
        label, _, rest = head.partition(": ")
        answer = rest.split(" — ", 1)[1] if " — " in rest else ""
        when = texasday.day(v["response_at"]) if v.get("response_at") else (texasday.day(v["sent_at"]) + " (sent)" if v.get("sent_at") else "")
        tier = "<span class='tier fact'>Verified fact</span> " if v.get("status") == "verified" else ""
        out += f"<tr><th>{_esc(label)}</th><td>{_esc(v.get('status') or '')}{(' · ' + _esc(when)) if when else ''}</td><td>{tier}{_esc(answer) if answer else '<span class=mute>' + _esc(v.get('question') or '') + '</span>'}</td></tr>"
    return out + "</table>" + _more(hidden, "request on file", "requests on file")


def _geometry_html(site: dict) -> str:
    """The tract measured on its own outline — net developable acres and where
    the acres went — when the site page has measured it."""
    g = site.get("geometry") or {}
    if not g or g.get("net_developable_acres") is None:
        return ""
    def _added(c):
        return "" if c.get("added_acres") is None else f"{c['added_acres']:,.1f}"
    rows = "".join(f"<tr><th>{_esc(c['label'])}</th><td>{c['acres']:,.1f}</td><td>{_added(c)}</td><td class=mute>{_esc(c['basis'])}</td></tr>"
                   for c in g.get("constraints") or [])
    # the outline and the layers are measured; what the screen leaves is the screen's estimate, as the tract page tiers it
    out = (f"<h3>Parcel geometry — net developable acres</h3><p><span class='tier est'>Acre estimate</span> <b>{g['net_developable_acres']:,.1f} net developable of {g['gross_acres']:,.1f} acres</b> "
           f"({(g.get('net_share') or 0) * 100:.0f}%) on the district's outline; {g.get('excluded_acres', 0):,.1f} acres taken out"
           + (f", the developable ground in {g['net_pieces']} pieces (largest {g.get('net_largest_piece_acres', 0):,.1f})" if (g.get("net_pieces") or 1) > 1 else "") + ".</p>"
           f"<table><tr><th>Constraint</th><th>Acres inside</th><th>Added to the exclusion</th><th>Basis</th></tr>{rows}</table>")
    facts = [f for f in site.get("geometry_facts") or [] if not f.startswith("net developable")]
    if facts:
        out += "<ul>" + "".join(f"<li>{_esc(f)}</li>" for f in facts) + "</ul>"
    out += "".join(f"<p class=mute>{_esc(n)}</p>" for n in g.get("notes") or [])
    p = site.get("pads") or {}
    if p.get("pads"):
        out += ("<h3>Buildable pads</h3><p><span class='tier fact'>Verified fact</span> " + _esc((site.get("pads_facts") or [""])[0]) + "</p>"
                "<table><tr><th>Pad</th><th>Acres</th><th>Long × short</th><th>Long axis</th><th>Piece</th></tr>"
                + "".join(f"<tr><th>{x.get('rank', i)}</th><td>{x['acres']:,.1f}</td><td>{x['long_ft']:,} × {x['short_ft']:,} ft</td><td>{x['heading_deg']:.0f}° from east</td><td>{x['piece']}</td></tr>" for i, x in enumerate(p["pads"], 1))
                + "</table>" + "".join(f"<p class=mute>{_esc(n)}</p>" for n in p.get("notes") or []))
    elif p and not p.get("why_none"):
        out += "<h3>Buildable pads</h3><p>" + _esc((site.get("pads_facts") or ["no pad found"])[0]) + "</p>"
    return out


def _feasibility_html(site: dict) -> str:
    """The saved investment model, when the workspace has one for the parcel."""
    f = site.get("feasibility") or {}
    b = f.get("base") or {}; sm = b.get("summary") or {}
    if not f or not sm:
        return ""
    pct = lambda v: "—" if v is None else f"{v * 100:,.1f}%"
    out = (f"<h3>Financial feasibility — {_esc(f.get('name') or '')}</h3><p><span class='tier est'>Acre estimate</span> {_esc(f.get('verdict') or '')}</p>"
           f"<p>{_esc(b.get('program') or '')}.</p><table><tr><th>All-in cost</th><td>{_money(b.get('total_cost'))}</td><th>Exit, net</th><td>{_money(b.get('exit_net'))}</td></tr>"
           f"<tr><th>Profit</th><td>{_money(sm.get('profit'))}</td><th>Equity in</th><td>{_money(sm.get('equity_in'))}</td></tr>"
           f"<tr><th>Unlevered IRR</th><td>{pct(sm.get('unlevered_irr'))}</td><th>Levered IRR</th><td>{pct(sm.get('levered_irr'))}</td></tr>"
           f"<tr><th>Equity multiple</th><td>{sm.get('equity_multiple') or '—'}×</td><th>NPV at {(b.get('discount_rate') or 0) * 100:.0f}%</th><td>{_money(sm.get('npv'))}</td></tr></table>")
    sens = f.get("sensitivity") or []
    if sens:
        out += "<table><tr><th>Change</th><th>Levered IRR</th><th>Multiple</th><th>NPV</th></tr>" + "".join(f"<tr><th>{_esc(x['case'])}</th><td>{pct(x.get('levered_irr'))}</td><td>{x.get('equity_multiple') or '—'}×</td><td>{_money(x.get('npv'))}</td></tr>" for x in sens) + "</table>"
    out += "".join(f"<p class=mute>{_esc(t)}</p>" for t in (f.get("text") or [])[1:])
    out += "<p class=mute>Planning ranges from the assumptions file, never a quote; the low case pairs the high costs with the low values.</p>"
    return out


def _timeline_html(site: dict) -> str:
    """The entitlement and permitting sequence with its authorities and durations."""
    t = site.get("timeline") or {}
    if not t or t.get("why_none") or not t.get("steps"):
        return ""
    rows = "".join(f"<tr><th>{_esc(s['label'])}{' ★' if s.get('critical') else ''}</th><td>{_esc(s['authority'])}</td><td>{s['months'][0]:g} / {s['months'][1]:g} / {s['months'][2]:g}</td>"
                   f"<td>{s['start']:g}–{s['finish']:g}</td><td class=mute>{_esc(s['basis'])}</td></tr>" for s in t["steps"])
    out = (f"<h3>Entitlement and permitting timeline</h3><p><span class='tier est'>Acre estimate</span> {_esc(t['verdict'])}.</p>"
           "<table><tr><th>Step</th><th>Authority</th><th>Best / expected / difficult (months)</th><th>Expected start–finish</th><th>Basis</th></tr>" + rows + "</table>"
           "<p class=mute>★ on the critical path. " + " ".join(_esc(n) for n in t.get("notes") or []) + "</p>")
    return out


def _dataroom_html(site: dict) -> str:
    """The documents in the room and what the reader found — labels and counts, never an excerpt."""
    room = site.get("dataroom") or {}
    ls = room.get("lines") or []
    if not ls:
        return ""
    return ("<h3>Data room</h3><p>" + f"{room.get('n', len(ls))} document{'s' if room.get('n', len(ls)) != 1 else ''} on file; {_esc(room.get('summary') or '')}.</p><ul>"
            + "".join(f"<li>{_esc(x)}</li>" for x in ls) + "</ul>")


def _encumbrances_html(site: dict) -> str:
    """The encumbrance layer — mapped corridors and recorded exceptions — when the site holds one."""
    e = site.get("encumbrances") or {}
    if not e or not (e.get("items") or e.get("recorded") or e.get("not_shown")):
        return ""
    rows = "".join(f"<tr><th>{_esc(i['label'])}</th><td>{i['acres']:,.1f}</td><td>{_esc(i['detail'])}</td><td class=mute>{_esc(i['source'])}</td></tr>" for i in e.get("items") or [])
    out = f"<h3>Encumbrances</h3><p><span class='tier fact'>Verified fact</span> {_esc((site.get('encumbrance_facts') or [''])[0])}.</p>"
    if rows:
        out += "<table><tr><th>Encumbrance</th><th>Acres</th><th>Detail</th><th>Source</th></tr>" + rows + "</table>"
    rec = e.get("recorded") or []
    if rec:
        out += "<table><tr><th>Of record (the commitment)</th><th>Status</th></tr>" + "".join(f"<tr><th>{_esc(r['label'])}</th><td>{_esc(r['status'])}</td></tr>" for r in rec) + "</table>"
    out += _more(e.get("not_shown"), "exception of record", "exceptions of record")
    out += "".join(f"<p class=mute>{_esc(n)}</p>" for n in e.get("notes") or [])
    return out


def _money_range(lo, hi) -> str:
    m = lambda v: (f"${v / 1e9:,.2f}B" if v >= 1e9 else f"${v / 1e6:,.1f}M" if v >= 1e6 else f"${v / 1e3:,.0f}k" if v >= 1e3 else f"${v:,.0f}")
    return f"{m(lo)}–{m(hi)}" if lo != hi else m(lo)


def _changes_html(site: dict, clean=None) -> str:
    """The cached year-to-year comparison — three panels, the facts, the
    patches on the tract — embedded so the PDF carries it; nothing is
    fetched here."""
    import base64
    county, apn = site.get("county") or "", site.get("apn") or ""
    m = changes.cached(county, apn)
    if not m:
        return ""
    with open(m["png"], "rb") as fh:
        b64 = base64.b64encode(fh.read()).decode("ascii")
    alt = changes.alt_text(m, county, apn)
    fs = changes.facts(m)
    if clean:                                              # the presentation's own wording (present.clean_text)
        fs = [t for t in (clean(x) for x in fs) if t]
    ps = [p for p in m.get("patches") or [] if p.get("on_tract")][:10]
    rows = "".join(f"<tr><th>{_esc(p['label'])}{' (linear)' if p.get('linear') else ''}</th><td>{p['acres']:,.1f}</td><td>{p.get('lat', 0):.5f}, {p.get('lon', 0):.5f}</td></tr>" for p in ps)
    return (f"<h3>What changed, {_esc(m.get('date_from') or '')} to {_esc(m.get('date_to') or '')}</h3>"
            f"<figure style='margin:10px 0'><img src='data:image/png;base64,{b64}' alt=\"{_esc(alt)}\" style='width:100%;max-width:900px;border:1px solid #ccc'>"
            f"<figcaption class=mute>NAIP {_esc(m.get('date_from') or '')} and {_esc(m.get('date_to') or '')} on one grid, about {_rd.figure(m.get('side_m'))} m across; orange cleared, red new hard surface, blue new water, purple water gone, green greened; the cyan line is the parcel's outline. "
            "What the camera saw on two days, not a survey. USDA, public domain, via the Planetary Computer.</figcaption></figure>"
            + "<ul>" + "".join(f"<li><span class='tier est'>Acre estimate</span> {_esc(t)}</li>" for t in fs) + "</ul>"
            + (f"<table><tr><th>Patch on the tract</th><th>Acres</th><th>Centre (lat, lon)</th></tr>{rows}</table>" if rows else "")
            + "".join(f"<p class=mute>{_esc(n)}</p>" for n in m.get("notes") or []))


_VKIND = {"assessed": "Assessed", "asking": "Asking", "transaction": "Transaction", "modeled": "Modeled"}


def _values_html(site: dict) -> str:
    """The value ledger — every figure with its kind and its source, never averaged."""
    v = site.get("values") or {}
    es = v.get("entries") or []
    if not es:
        return ""
    rows = "".join(f"<tr><th>{_esc(_VKIND.get(e['kind'], e['kind']))}</th><td>{_esc(e['label'])}</td><td>{_money(e['value']) if e.get('value') is not None else '—'}</td>"
                   f"<td>{('$' + format(e['per_acre'], ',.0f') + '/ac') if e.get('per_acre') else '—'}</td><td>{_esc(e.get('date') or '')}</td>"
                   f"<td>{_esc(e.get('source') or '')}{(' · ' + _esc(e['licence'])) if e.get('licence') else ''}{' · verified' if e['kind'] == 'transaction' and e.get('verified') else ' · not verified' if e['kind'] == 'transaction' else ''}</td>"
                   f"<td class=mute>{_esc(e.get('basis') or '')}</td></tr>" for e in es)
    s = v.get("summary") or {}
    return ("<h3>Value ledger</h3>" + (f"<p>{_esc(s.get('headline') or '')}</p>" if s.get("headline") else "")
            + "<table><tr><th>Kind</th><th>Figure</th><th>Value</th><th>Per acre</th><th>Date</th><th>Source</th><th>Basis</th></tr>" + rows + "</table>"
            + (f"<p>{_esc(s['against_residual'])}</p>" if s.get("against_residual") else "")
            + f"<p class=mute>{_esc(v.get('note') or '')}</p>")


_ISTATUS = {"eligible": "Eligible", "likely": "Likely eligible", "uncertain": "Uncertain", "not_eligible": "Not eligible", "expired": "Expired", "discretionary": "Ask"}


def _incentives_html(site: dict) -> str:
    """The programmes in reach, valued where the terms allow, and the net effective development cost."""
    b = site.get("incentives") or {}
    rows = [r for r in b.get("programs") or [] if r.get("status") not in ("not_eligible", "expired")]
    if not rows:
        return ""
    fs = site.get("incentive_facts") or []
    tr = "".join(f"<tr><th>{_esc(r['name'])}</th><td>{_esc(_ISTATUS.get(r['status'], r['status']))}</td><td>{_esc(r.get('terms') or '')}</td>"
                 f"<td>{(_money(r['value'][0]) + '–' + _money(r['value'][1])) if r.get('value') else '—'}</td><td class=mute>{_esc(r.get('why') or '')}{(' Ask: ' + _esc(r['ask'])) if r.get('ask') and r['ask'] != '—' else ''}</td></tr>" for r in rows)
    return ("<h3>Incentives</h3>" + "".join(f"<p><span class='tier est'>Acre estimate</span> {_esc(f)}</p>" for f in fs[:2])
            + "<table><tr><th>Programme</th><th>Status</th><th>Terms</th><th>Value (PV)</th><th>Why, and whom to ask</th></tr>" + tr + "</table>"
            + "".join(f"<p class=mute>{_esc(f)}</p>" for f in fs[2:]) + "".join(f"<p class=mute>{_esc(n)}</p>" for n in b.get("notes") or []))


def _power_html(site: dict) -> str:
    """The power economics: the zone's prices by year, the scenarios, the mix, the queue, the congestion."""
    b = site.get("power_economics") or {}
    if not b:
        return ""
    fs = site.get("power_facts") or []
    by = b.get("prices_by_year") or {}
    prow = "".join(f"<tr><th>{_esc(y)}</th><td>${v['mean']:,.2f}</td><td>${v['p95']:,.0f}</td><td>{v['share_gt100'] * 100:.1f}%</td><td>{v['share_neg'] * 100:.1f}%</td>"
                   f"<td>{('$' + format(v['north_mean'], ',.2f')) if v.get('north_mean') is not None else '—'}</td></tr>" for y, v in sorted(by.items()))
    rows = "".join(f"<tr><th>{_esc(s['name'])}</th><td>{_esc(s['basis'])}</td><td>{_money(s['total'][0])}–{_money(s['total'][1])}</td><td>${s['per_mwh'][0]:,.0f}–{s['per_mwh'][1]:,.0f}</td></tr>" for s in b.get("scenarios") or [])
    return ("<h3>Power economics</h3>" + "".join(f"<p><span class='tier est'>Acre estimate</span> {_esc(f)}</p>" for f in fs[:3])
            + (f"<table><tr><th>Year</th><th>{_esc(b.get('zone') or '')} mean $/MWh</th><th>95th percentile</th><th>Intervals over $100</th><th>Under $0</th><th>North mean</th></tr>{prow}</table>" if prow else "")
            + (f"<table><tr><th>Scenario</th><th>Basis</th><th>A year, all-in</th><th>$/MWh</th></tr>{rows}</table>" if rows else "")
            + "".join(f"<p class=mute>{_esc(f)}</p>" for f in fs[3:]) + "".join(f"<p class=mute>{_esc(n)}</p>" for n in b.get("notes") or []))


def _research_html(site: dict) -> str:
    """The research plan: every open question, who answers it and where it stands."""
    r = site.get("research")
    if not r or not r.get("n"):
        return ""
    out = f"<h3>Research plan — {r['verified']} of {r['n']} verified</h3><table><tr><th>Read</th><th>Question</th><th>Who answers</th><th>Status</th></tr>"
    for qn in r.get("questions") or []:
        tier = "<span class='tier fact'>Verified fact</span> " if qn.get("status") == "verified" else ""
        out += f"<tr><td>{_esc(qn.get('component') or '')}</td><td>{_esc(qn.get('question') or '')}</td><td>{_esc(qn.get('authority') or '')}</td><td>{tier}{_esc(qn.get('status') or '')}</td></tr>"
    return out + "</table>" + "".join(f"<p>{_esc(x)}</p>" for x in site.get("research_facts") or [])


def _knowledge_html(site: dict) -> str:
    """What the network knows that bears on this parcel — the authorities'
    past answers and the county's record, as counts, medians and ranges."""
    kn = site.get("knowledge")
    if not kn or not kn.get("n"):
        return ""
    out = "<h3>What the network knows</h3>"
    if kn.get("authorities"):
        out += "<table><tr><th>Authority</th><th>Answered</th><th>Median days</th><th>Figures</th><th>From</th></tr>"
        for a in kn["authorities"]:
            figs = "; ".join(x for x in ((f"{a['mw'][0]:,.0f}–{a['mw'][1]:,.0f} MW" if a.get("mw") else ""), (f"{a['afy'][0]:,.0f}–{a['afy'][1]:,.0f} AF/yr" if a.get("afy") else ""),
                                          (", ".join(a["in_service"][:3]) if a.get("in_service") else ""), ("; ".join(a["processes"][:3]) if a.get("processes") else "")) if x)
            out += f"<tr><th>{_esc(a['authority'])}</th><td>{a['n']} {_esc(a['label'].lower())}(s)</td><td>{a['median_days'] if a.get('median_days') is not None else '—'}</td><td>{_esc(figs) or '—'}</td><td>{'the pooled network' if a.get('pooled') else 'this workspace'}</td></tr>"
        out += "</table>"
    return out + "".join(f"<p>{_esc(x)}</p>" for x in site.get("knowledge_facts") or [])


def _acquisition_html(site: dict) -> str:
    """The negotiation as the memo carries it: the rounds, the figures, the
    dates and the gap. No name and no address — the contacts stay in the
    workspace's CRM and are never written here."""
    a = site.get("acquisition")
    if not a:
        return ""
    out = "<h3>Acquisition — offers and counters on file</h3>"
    rows = a.get("rounds") or []
    if rows:
        out += "<table><tr><th>Round</th><th>Letter</th><th>Side</th><th>Price</th><th>Per acre</th><th>Status</th><th>Date</th></tr>"
        for r in rows:
            out += (f"<tr><td>{r['round']}</td><td>{_esc(offers.KINDS.get(r['kind'], r['kind']))}</td><td>{'ours' if r['direction'] == 'out' else 'theirs'}</td>"
                    f"<td>{_money(r['price'])}</td><td>{_money(r['per_acre']) if r.get('per_acre') else '—'}</td><td>{_esc(r['status'])}</td><td>{_esc(r['date'])}</td></tr>")
        out += "</table>"
    out += "".join(f"<p>{_esc(x)}</p>" for x in site.get("acquisition_facts") or [])
    return out


def _outline_lines(site: dict) -> str:
    """What the cached outline says — nothing is fetched here."""
    o = outline.cached(site.get("county") or "", site.get("apn") or "")
    if not o:
        return ""
    fs = outline.facts(o, (site.get("overview") or {}).get("acres"))
    return "<ul>" + "".join(f"<li><span class='tier fact'>Verified fact</span> {_esc(t)}</li>" for t in fs) + "</ul>" if fs else ""


COMPONENTS = ("power", "water", "development", "transportation", "commercial", "land")


def component_order(site: dict) -> list[str]:
    """The components heaviest-first under the target's weights; a tie keeps the
    engine's own order (COMPONENTS), so two memos for the same target read alike."""
    order: list[str] = [str(k) for k in (site.get("order") or []) if k in COMPONENTS]
    if not order:
        wts = site.get("weights") or {}
        order = [str(k) for k in sorted(COMPONENTS, key=lambda k: -(wts.get(k) or 0))]
    return order + [k for k in COMPONENTS if k not in order]


DECISIVE_KIND = {"no-go": "Sets the verdict", "hard": "Named blocker"}


def _decisive_html(site: dict) -> str:
    """What decides this site, always printed above the sections whatever the weights:
    the verdict's own triggers and any named blocker (no utility water, a moratorium,
    unverified legal access …), so a light weight cannot bury a disqualifier."""
    rows = site.get("decisive") or []
    if not rows:
        return "<div class=decisive><b>What decides this</b><p class=mute>No finding on record disqualifies this site for the stated target; the verdict follows the weighted score.</p></div>"
    return ("<div class=decisive><b>What decides this</b><ul>"
            + "".join(f"<li><span class='tier {'pen' if r.get('kind') == 'no-go' else 'conf'}'>{_esc(DECISIVE_KIND.get(r.get('kind'), r.get('kind') or ''))}</span> "
                      f"{_esc(SECTION_TITLES.get(r.get('component'), r.get('component') or ''))}: {_esc(r.get('finding'))}</li>" for r in rows)
            + "</ul></div>")


EV_STATUS = {"reported": "Reported record", "estimate": "Acre estimate", "confirm": "Needs confirmation", "conflict": "Records disagree", "unavailable": "Not held"}
EV_KEY_DOMAINS = ("water", "power", "access", "title", "valuation")


def _evidence_html(site: dict) -> str:
    """The memo's register: the findings a decision turns on, and every one where records disagree or
    nothing is held, with the ids the site page uses. The full register is the site's evidence.json."""
    fs = [f for f in site.get("evidence") or [] if f.get("domain") in EV_KEY_DOMAINS or f.get("status") in ("conflict", "unavailable")]
    if not fs:
        return "<p class=mute>No evidence register was built for this memo.</p>"
    sm = site.get("evidence_summary") or {}
    rows = "".join(f"<tr><td><code>{_esc(f['id'])}</code></td><td>{_esc(f['claim'][:220])}{' …' if len(f['claim']) > 220 else ''}"
                   + ("".join(f"<br><small>{_esc(c.get('record'))}: {_esc(c.get('says'))}</small>" for c in f.get("conflicts") or []))
                   + f"</td><td>{_esc(EV_STATUS.get(f['status'], f['status']))}</td><td>{_esc(f.get('publisher') or '—')}"
                   + (f"<br><small>store built {_esc(f['dates']['store_built'])}</small>" if (f.get('dates') or {}).get('store_built') else "")
                   + f"</td><td><small>{_esc(f.get('limitation') or '—')}</small></td></tr>" for f in fs)
    more = f" {sm['not_shown']:,} more are not shown in this presentation." if sm.get("not_shown") else ""
    return (f"<p class=mute>{sm.get('n', len(fs))} findings on the site page; {len(fs)} printed here (water, power, access, title and acreage, valuation, and every one where records disagree or nothing is held). "
            f"The ids match the site page's evidence register.{more}</p><table><tr><th>Id</th><th>Finding</th>"
            "<th>Status</th><th>Source</th><th>What it is not</th></tr>" + rows + "</table>")


STATUS_WORD = {"measured": "measured", "estimated": "estimated", "assumed": "assumed", "unknown": "unknown"}


def _whole(v) -> str:
    return "—" if v is None else f"{v:.0f}"


def _dsl(site: dict) -> dict:
    return ((site.get("strategy_scores") or {}).get("develop_and_sell_lots")) or {}


def _strategy_line(site: dict) -> str:
    d = _dsl(site)
    if d.get("score") is None:
        return d.get("why_none") or "not scored"
    b = d.get("band") or [None, None]
    return (f"{d['score']:.1f}/100 (heuristic uncertainty range {b[0]:.1f}–{b[1]:.1f}, not a statistical interval; model {d.get('model_version')})"
            + ("" if d.get("gates_passed") else " — blocked by a gate"))


def _acreage_p(a) -> str:
    if not a:
        return ""
    acq, poly = _n(a.get("acquisition_acres")), _n(a.get("polygon_acres"))
    if not acq and not poly:
        return "<p>Acreage: none on the record.</p>"
    return ("<p>Acreage: "
            + (f"acquisition <b>{_acres_head(acq)}</b> ({_esc(a.get('acquisition_basis'))})" if acq
               else "no acquisition acreage on the record")
            + (f"; mapped polygon {_acres_head(poly)}" if poly else "; no mapped polygon measured")
            + (f"; district legal {a['legal_acres']:,.1f}" if a.get("legal_acres") else "")
            + (f"; <b>material discrepancy, {a['discrepancy_pct']:.0f}% apart</b>" if a.get("material_discrepancy") else "")
            + (f"; net developable {a['net_developable_acres']:,.0f} (estimated from the polygon, not the acquisition acreage)" if a.get("net_developable_acres") else "")
            + ".</p>")


def _strategy_html(site: dict) -> str:
    """The develop-and-sell-lots score in full: the same payload the site page shows and the
    search ranked by — components, deductions, the lot products with their assumptions, and
    every input that was not measured, labelled measured / estimated / assumed / unknown."""
    d = _dsl(site)
    if not d:
        return ""
    if d.get("score") is None:
        return f"<h3>Develop and sell lots</h3><p class=mute>{_esc(d.get('why_none') or 'not scored')}</p>"
    rows = "".join(
        f"<tr><th>{_esc(k)}</th><td>{c['weight']:.2f}</td><td>{_whole(c['used'])}"
        f"{' <i>(imputed placeholder — insufficient evidence, not a finding)</i>' if c['imputed'] else ''}</td><td>{c['confidence']:.2f}</td>"
        f"<td>{_esc('; '.join((c.get('drivers') or [])[:2]))}</td></tr>"
        for k, c in d["components"].items())
    lots = d.get("lots") or {}
    prod = "".join(
        f"<tr><td>{pr['lot_acres']:g} ac</td><td>{pr['lots']:,}</td><td>{pr['street_row_acres']:,}</td><td>~{pr['sellout_months']:,} (assumed rate)</td>"
        f"<td>{_money(pr['required_price'])}</td><td>{_money(pr['evidence_low'])}–{_money(pr['evidence_high'])}</td><td>{_esc(pr.get('verdict_label') or pr['verdict'])}</td></tr>"
        if "lots" in pr else f"<tr><td>{_esc(pr.get('product'))}</td><td colspan=6 class=mute>{_esc(pr.get('skipped') or '')}</td></tr>"
        for pr in lots.get("products") or [])
    ev = [e for c in d["components"].values() for e in c.get("evidence") or []]
    evrows = "".join(f"<tr><td>{_esc(e.get('item'))}</td><td>{_esc('—' if e.get('value') is None else str(e.get('value'))[:60])}</td>"
                     f"<td>{_esc(STATUS_WORD.get(e.get('status'), e.get('status')))}</td><td>{_esc(e.get('source') or '')}</td><td>{_esc(e.get('treatment') or '')}</td></tr>"
                     for e in ev)
    idx = d.get("index") or {}
    return ("<h3>Develop and sell lots — strategy score</h3>"
            f"<p><b>{_esc(_strategy_line(site))}</b>.</p>"
            + (f"<p class=warn>The search list holds {idx['score']:.1f} for this parcel, computed before this record changed.</p>"
               if idx.get("score") is not None and not idx.get("agrees") else "")
            + ("<p class=warn>Blocked: " + _esc("; ".join(g["reason"] for g in d.get("blocking") or [])) + "</p>" if not d.get("gates_passed") else "")
            + _acreage_p(d.get("acreage"))
            + f"<table><tr><th>Component</th><th>Weight</th><th>Value used</th><th>Confidence</th><th>Drivers</th></tr>{rows}</table>"
            + (f"<p>Financial: <b>{_esc(lots.get('financial_label'))}</b></p>" if lots.get("financial_label") else "")
            + (f"<p>Lot test: <b>{_esc(lots.get('verdict'))}</b>{(' — ' + _esc(lots['why'])) if lots.get('why') else ''}. "
               f"{_net_of_gross(lots)}; absorption "
               f"{lots.get('absorption_months_per_lot')} months a lot ({_esc(lots.get('absorption_source') or '')}).</p>"
               f"<table><tr><th>Product</th><th>Lots</th><th>Street ROW ac</th><th>Sell-out, months</th><th>Required $/lot</th><th>Asking band</th>"
               f"<th>{'Finding' if lots.get('supported') else 'Indicative only (not a finding)'}</th></tr>{prod}</table>"
               if lots.get("verdict") else "")
            + ("<p>Deductions and caveats:</p><ul>" + "".join(f"<li>{_esc(x['component'])}: {_esc(x['text'])}</li>" for x in d.get("deductions") or []) + "</ul>")
            + ("<h3>Next steps for the acquisition team</h3><ol>" + "".join(f"<li>{_esc(x)}</li>" for x in d.get("next_steps") or []) + "</ol>" if d.get("next_steps") else "")
            + f"<p class=mute>How the range is computed: {_esc(d.get('band_formula') or '')}.</p>"
            + f"<details><summary>Every input, measured / estimated / assumed / unknown</summary><table><tr><th>Input</th><th>Value</th><th>Standing</th><th>Source</th><th>Treatment</th></tr>{evrows}</table></details>")


def html(site: dict, ws: dict, author: str | None = None, project: dict | None = None, rank=None, top_pct=None, funnel: dict | None = None) -> str:
    o = site["overview"]; s = site["sections"]; t = site["target"]; v = site["verdict"]; r = site["readiness"]
    use = t.get("label") or t.get("use")
    rec_word = {"LIKELY GO": "PURSUE", "INVESTIGATE": "INVESTIGATE", "LIKELY NO-GO": "PASS"}.get(v, "INVESTIGATE")
    top = _top_pct_text(rank, top_pct, (funnel or {}).get("analysed") or 0)
    comps = site["components"]
    wts = site.get("weights") or {}                     # the tiles follow the target's weights, as the portal's do
    tiles = "".join(f"<div class=tile><b>{'—' if comps[k]['score'] is None else round(comps[k]['score'])}</b><span>{SECTION_TITLES[k].split()[0]}</span></div>"
                    for k in sorted(("power", "water", "development", "transportation", "commercial", "land"), key=lambda k_: -(wts.get(k_) or 0)))
    price = site.get("price") or {}
    acq = (price.get("estimated_acquisition") or {}); imp = (price.get("comparable_implied_value") or {})
    fits_rows = "".join(f"<tr><th>{_esc(f['persona'])}</th><td>{_esc(f.get('line') or '')}</td></tr>" for f in site.get("fits") or [])
    gates = site.get("gates") or {}
    gate_rows = "".join(f"<tr><td><code>{_esc(g['path'])}</code>{', ' + _esc(g['place']) if g.get('place') else ''}</td>"
                        f"<td>{'—' if g.get('value') is None else _esc(str(g['value'])[:60])}</td>"
                        f"<td>{_esc(g.get('status') or '—')}</td><td>{_esc(g.get('as_of') or '—')}</td></tr>"
                        for g in gates.get("load_bearing") or [])
    dev = site.get("development_score") or {}
    ds = f"{dev['score']:.0f}/100 (band {dev['band'][0]:.0f}–{dev['band'][1]:.0f}, confidence {dev['confidence']:.0%})" if dev.get("score") is not None else (dev.get("why_none") or "not scored")
    card = site.get("card") or {}
    tenure = "—" if o.get("tenure_years") is None else f"{o['tenure_years']:.0f} years on the roll"
    strat = site.get("strategy_context") == "develop_and_sell_lots" and _dsl(site).get("score") is not None
    d_ = _dsl(site)
    head_score = (f"<div style='text-align:right'><div class=score>{d_['score']:.1f}</div><div class=mute style='font-size:11px;letter-spacing:.08em'>DEVELOP &amp; SELL LOTS</div>"
                  f"<div class=mute style='font-size:11px'>heuristic range {d_['band'][0]:.1f}–{d_['band'][1]:.1f} · model {_esc((d_.get('model_version') or '').split(' ')[0])}</div>"
                  f"<div class=mute style='font-size:11px;margin-top:4px'>Acre readiness {'—' if r is None else round(r)} · {_esc(v)}</div></div></div>") if strat else (
                  f"<div style='text-align:right'><div class=score>{'—' if r is None else round(r)}</div><div class=mute style='font-size:11px;letter-spacing:.08em'>ACRE SCORE</div>"
                  f"<div style='margin-top:6px'><span class='verdict {_cls(v)}'>{_esc(v)}</span></div></div></div>")
    head_target = (f"screened for: develop and sell lots, {_rd.figure(t['acres'][0])}+ acquisition acres" if strat else
                   f"target: {_esc(use)}{_target_figures(t)}, "
                   f"{_rd.figure(t['acres'][0])}–{_rd.figure(t['acres'][1])} acres")
    rec_html = (f"<div class=rec><b>SCREENING RESULT</b> — ranked by the develop-and-sell-lots score. "
                f"{_esc((d_.get('lots') or {}).get('financial_label') or '')}. This memo screens the tract; it does not establish profitability, "
                f"utility capacity, legal access or development approval.</div>") if strat else (
                f"<div class=rec><b>{rec_word}</b>" + (f" — {_esc(top)}" if top else "") + "<br>" + " ".join(f"<p>{_esc(p)}</p>" for p in (site.get('analysis') or [])[:2]) + "</div>")
    parts = [f"<!doctype html><html lang=en><head><meta charset=utf-8><title>Acre memo — {_esc(site['county'])} County {_esc(site['apn'])}</title><style>{CSS}</style></head><body><div class=page>",
             f"<div class=head><div><div class=brand>ACRE AI · ACQUISITION MEMO</div><h1>{_esc(site['county'])} County, parcel {_esc(site['apn'])}</h1>"
             f"<div class=mute>{_acres_head(o.get('acres'))} · "
             f"{'' if strat or not o.get('site_class') else _esc(o['site_class']) + ' · '}"
             f"{_centroid(o)} · {head_target}</div>"
             + (f"<div class=mute>Project: {_esc(project['name'])}</div>" if project else "") + "</div>"
             + head_score,
             rec_html,
             _strategy_html(site) if strat else "",
             f"<div class=tiles>{tiles}</div>",
             _decisive_html(site),
             "<h2>1 · Site overview</h2><table>"
             f"<tr><th>Location</th><td>{_esc(site['county'])} County · {_centroid(o)}</td></tr>"
             f"<tr><th>Size</th><td>{_acres_head(o.get('acres'))}"
             f"{'' if strat or not o.get('site_class') else ' (' + _esc(o['site_class']) + ')'}"
             f"{' — ' + _esc(o.get('acres_basis') or 'mapped polygon') if (_n(o.get('acres')) or 0) > 0 else ''}"
             + (f"; mapped polygon {o['polygon_acres']:,.1f} acres, <b>{o['acres_discrepancy_pct']:.0f}% apart — a survey settles which acreage is being bought</b>"
                if (o.get("acres_discrepancy_pct") or 0) >= 10 and o.get("polygon_acres") else "") + "</td></tr>"
             f"<tr><th>Jurisdiction</th><td>city limits: {_esc(_stamp(o.get('in_city'), 'none'))} · ETJ: {_esc(_stamp(o.get('etj_of'), 'none'))} · zoning: {_esc(o.get('zoning') or 'none mapped')}{(' — ' + _esc(o.get('zoning_desc'))) if o.get('zoning_desc') else ''}</td></tr>"
             f"<tr><th>Assessed land value</th><td>{_money(o.get('land_value'))} ({_money(o.get('land_value_per_acre'))}/acre)</td></tr>"
             "<tr><th>Electric utility</th><td>"
             f"{_esc(o.get('electric_service') or o.get('electric_utility') or '—')}</td></tr>"
             f"<tr><th>Water / sewer CCN</th><td>{_esc(_stamp(_ccn(o.get('water_ccn')), 'none'))} / "
             f"{_esc(_stamp(_ccn(o.get('sewer_ccn')), 'none'))}</td></tr>"
             f"<tr><th>Aquifer / district</th><td>{_aq_gcd(o)}</td></tr>"
             f"<tr><th>Industrial development score</th><td>{_esc(ds)}</td></tr>"
             f"<tr><th>Develop-and-sell-lots score</th><td>{_esc(_strategy_line(site))}</td></tr></table>",
             _aerial_figure(site) + _outline_lines(site) + _changes_html(site),
             "" if strat else _strategy_html(site),
             "<h2>2 · Ownership</h2><table>"
             f"<tr><th>Owner of record</th><td>{'an entity' if o.get('owner_is_entity') else 'an individual or family' if o.get('owner_is_entity') is not None else 'not read'}"
             f"{' with an out-of-state mailing address' if o.get('owner_out_of_state') else ''}</td></tr>"
             f"<tr><th>Tenure</th><td>{tenure}</td></tr>"
             f"<tr><th>Roll signals</th><td>{'new account since the prior roll' if o.get('roll_new') else 'owner changed since the prior roll' if o.get('roll_owner_changed') else 'no change since the prior roll'}"
             f"{' · recent buyer' if o.get('recent_buyer') else ''}</td></tr></table>"
             "<p class=mute>Names, mailing addresses and legal descriptions are licensed appraisal-roll fields and are not printed; the workspace's contact sheet carries them under the licence.</p>"]
    # The component sections follow the target's weights (heaviest first; a tie keeps the
    # engine's own component order), numbered as they print, so a memo scored for a
    # residential community leads with development and a data-center memo with power.
    d = s["development"]; dl = d.get("lines") or {}
    env = {k: dl[k] for k in ("property_line", "property_line_wells", "environment", "leaking_tanks",
                              "cleanup_programs", "superfund_site", "air", "habitat", "protected", "historic",
                              "mineral_sites", "aggregate_sites", "wetlands", "wildfire", "landcover") if k in dl}
    fld = {k: dl[k] for k in ("floodzones", "flood_map_status", "flood_elevations", "wave_action", "flood_map_changes") if k in dl}
    topo = {k: dl[k] for k in ("terrain", "soil", "geology") if k in dl}
    land = {k: dl[k] for k in ("zoning", "highland_lakes", "structures") if k in dl}
    hz = {k: dl[k] for k in ("severe_weather", "hazard_index", "levees", "sea_level", "tide_station", "storm_surge", "radon") if k in dl}
    sewer = o.get("sewer_ccn")

    def _scored(k):
        return f"{SECTION_TITLES[k]} — {'—' if s[k]['score'] is None else round(s[k]['score'])}/100"
    blocks = {
        "power": [(_scored("power"), _tiered(s["power"]) + _lines(s["power"]) + _power_html(site))],
        "water": [(_scored("water"), _tiered(s["water"]) + _lines(s["water"])),
                  ("Sewer", "<p>" + (f"Sewer CCN: {_esc(_ccn(sewer))}."
                                     if sewer and str(sewer).upper() not in ("NONE", "NULL") else
                                     "No sewer CCN at the parcel — wastewater is on-site treatment or a TPDES permit, and belongs in the pro forma.") + "</p>")],
        "transportation": [(_scored("transportation"), _tiered(s["transportation"]) + _lines(s["transportation"]))],
        "development": [(_scored("development"), _tiered(d) + _lines({"lines": land})),
                        ("Environmental", _lines({"lines": env}) or "<p class=mute>No environmental rows stamped here yet.</p>"),
                        ("Flood", f"<p>Special flood hazard area: {_pct(o.get('sfha_fraction'))} of the parcel · regulatory floodway: {_pct(o.get('floodway_fraction'))} · {_esc(card.get('flood_risk') or '')}</p>{_lines({'lines': fld})}"),
                        ("Hazard history and area risk", (_lines({"lines": hz}) + "<p class=mute>Context for insurance and design questions, not a damage forecast; none of these rows feeds the scores above.</p>") if hz
                         else "<p class=mute>Severe-weather history, FEMA's risk index, levees, sea-level rise and the radon zone were not evaluated for this parcel.</p>"),
                        ("Topography and ground", f"<p>Elevation {_elev(o.get('elev_m'))} · mean slope {_slope(o.get('slope_pct'))} · {_esc(card.get('terrain') or '')}</p>{_lines({'lines': topo})}" + _geometry_html(site)),
                        ("Restrictions and the county's gates",
                         (f"<p>{gates['n']} cited rule nodes for {_esc(site['county'])} County; {gates['unverified']} not yet verified. Load-bearing:</p><table><tr><th>Rule</th><th>Value</th><th>Status</th><th>As of</th></tr>{gate_rows}</table>"
                          if gates.get("n") else f"<p class=mute>{_esc(gates.get('note') or '')}</p>") + _encumbrances_html(site) + _timeline_html(site))],
        "commercial": [(_scored("commercial").replace(SECTION_TITLES["commercial"], "Market"), _tiered(s["commercial"]) + _lines(s["commercial"]) + f"<h3>Buyer fits</h3><table>{fits_rows}</table>"),
                       ("Comparable land and price",
                        (f"<table><tr><th>Evidence tier</th><td>{_esc(price.get('tier'))} — {_esc(price.get('provenance') or '')}</td></tr>"
                         f"<tr><th>Estimated acquisition</th><td>{_money(acq.get('value'))} ({_esc(acq.get('basis') or '')})</td></tr>"
                         f"<tr><th>Comparable implied value</th><td>{_money(imp.get('value'))}{(' (' + _esc(imp.get('basis')) + ')') if imp.get('basis') else ''}</td></tr>"
                         + (f"<tr><th>Spread</th><td>{_money(price.get('spread'))} ({price.get('spread_pct'):+.0f}%)</td></tr>" if price.get("spread") is not None else "")
                         + (f"<tr><th>Acquisition score</th><td>{price['acquisition_score']:.0f}/100 — {_esc(price.get('label'))}</td></tr>" if price.get("acquisition_score") is not None else "")
                         + (f"<tr><th>Floor</th><td>{_esc(price['usda_floor'])}</td></tr>" if price.get("usda_floor") else "") + "</table>"
                         if price.get("tier") else f"<p class=mute>{_esc(price.get('why_none') or 'no price card')}</p>")
                        + (f"<p>{_esc(card['potential_entitled_value'].get('basis'))}: {_money(card['potential_entitled_value'].get('value'))} (an assumption table, not a comp)</p>" if isinstance(card.get("potential_entitled_value"), dict) else "")
                        + _values_html(site) + _acquisition_html(site))],
        "land": [(_scored("land"), _tiered(s["land"]) + _lines(s["land"]))] if "land" in s else [],
    }
    n = 2
    for k in component_order(site):
        for title, body in blocks.get(k) or []:
            n += 1
            parts.append(f"<h2>{n} · {title}</h2>{body}")
    for title, body in (("Development budget and residual land value", _budget_html(site) + _feasibility_html(site) + _incentives_html(site)),
                        ("Potential problems", "<ul>" + "".join(f"<li>{_esc(p)}</li>" for p in problems(site)) + "</ul>"),
                        ("Outstanding diligence", _research_html(site) + _knowledge_html(site) + _verifications_html(site) + _dataroom_html(site) + "<ol>" + "".join(f"<li>{_esc(p)}</li>" for p in site.get("diligence") or diligence(site)) + "</ol>"),
                        ("Next actions", "<ol>" + "".join(f"<li>{_esc(p)}</li>" for p in site.get("next_actions") or next_actions(site)) + "</ol>"),
                        ("Evidence register", _evidence_html(site))):
        n += 1
        parts.append(f"<h2>{n} · {title}</h2>{body}")
    sp = site.get("success_probability") or {}
    spv = ("%.0f%%" % (100 * sp["value"])) if sp.get("value") is not None else "not yet calibrated"
    parts.append(f"<div class=foot>Generated {texasday.minute()} by Acre AI for {_esc(ws.get('name'))}" + (f" · prepared by {_esc(author)}" if author else "")
                 + f" · success probability: {spv} ({_esc(sp.get('note') or '')})"
                 + (f"<br>{_esc(kept)}" if (kept := _kept_back(site)) else "")
                 + "<br>Facts are public records with their source; estimates are Acre's reading against the stated target; items marked confirmation need an engineer's or the utility's answer. "
                 "Acre promises neither power nor water — it narrows the search. Every distance is straight-line unless a drive time is stated. Texas is a non-disclosure state; price figures are assessed comparisons unless a licensed feed is cited.</div>")
    parts.append("</div></body></html>")
    return "".join(parts)


# ----------------------------------------------------------------- markdown --

def markdown(site: dict, ws: dict) -> str:
    o = site["overview"]; s = site["sections"]; t = site["target"]
    L = [f"# Acre acquisition memo — {site['county']} County, parcel {site['apn']}", "",
         f"**ACRE SCORE {'—' if site['readiness'] is None else round(site['readiness'])}/100 — "
         f"{site['verdict']}** · {_acres_head(o.get('acres'))} · target {t.get('label') or t.get('use')}"
         f"{_target_figures(t)}", ""]
    L += [f"- {p}" for p in site.get("analysis") or []]
    if _dsl(site):
        import strategyscore as _sts
        L += ["", "## Develop and sell lots — strategy score", ""] + (
            [f"    {x}" for x in _sts.memo_lines(_dsl(site))] if _dsl(site).get("score") is not None else [f"- {_dsl(site).get('why_none') or 'not scored'}"])
    L += ["", "## What decides this", ""] + ([f"- {DECISIVE_KIND.get(r.get('kind'), r.get('kind'))} — {SECTION_TITLES.get(r.get('component'), r.get('component'))}: {r.get('finding')}" for r in site.get("decisive") or []]
                                           or ["- No finding on record disqualifies this site for the stated target; the verdict follows the weighted score."])
    for k in component_order(site):
        if k not in s:
            continue
        c = s[k]
        L += ["", f"## {SECTION_TITLES[k]} — {'—' if c['score'] is None else round(c['score'])}/100", ""]
        L += [f"- FACT {f}" for f in c["facts"]] + [f"- ESTIMATE {f}" for f in c["estimates"]] + [f"- CONFIRM {f}" for f in c["confirm"]] + [f"- AGAINST {f}" for f in c["penalties"]]
        L += [f"- {n}: {v}" for n, v in (c.get("lines") or {}).items()]
    L += ["", "## Potential problems", ""] + [f"- {p}" for p in problems(site)]
    L += ["", "## Outstanding diligence", ""] + [f"{i + 1}. {p}" for i, p in enumerate(site.get("diligence") or diligence(site))]
    L += ["", "## Next actions", ""] + [f"{i + 1}. {p}" for i, p in enumerate(site.get("next_actions") or next_actions(site))]
    ev = [f for f in site.get("evidence") or [] if f.get("domain") in EV_KEY_DOMAINS or f.get("status") in ("conflict", "unavailable")]
    if ev:
        L += ["", "## Evidence register", ""] + [f"- `{f['id']}` {EV_STATUS.get(f['status'], f['status'])} — {f['claim']} (source: {f.get('publisher') or '—'}; not: {f.get('limitation') or '—'})" for f in ev]
    L += ["", f"_Generated {texasday.day()} for {ws.get('name')}. "
          + (f"{kept} " if (kept := _kept_back(site)) else "") + "Owner names and legal descriptions are not printed._"]
    return "\n".join(L) + "\n"


# ------------------------------------------------------------- project memo --

STAGE_LABEL = {"identified": "identified", "viewed": "viewed", "contacted": "contacted", "interested": "owner interested", "loi": "LOI", "diligence": "diligence",
               "rejected": "rejected", "closed": "closed", "compared": "compared", "shortlist": "on the shortlist"}
LIVE_STAGES = ("identified", "viewed", "contacted", "interested", "loi", "diligence", "compared", "shortlist")
MEMO_KINDS = {"pipeline": ("PIPELINE MEMO", "in the pipeline", "The pipeline at a glance"), "comparison": ("COMPARISON MEMO", "compared", "The sites at a glance"),
              "shortlist": ("SHORTLIST MEMO", "on the shortlist", "The shortlist at a glance")}
# what each memo's footer says its figures are
MEMO_FOOT = {"shortlist": "Each site's figures are the screen's own — the funnel's score and verdict against the ask, read from the statewide index, not a parcel opened one at a time; "
                          "open a site for its own memo, its budget and its measured ground. A parcel already in one of the workspace's pipelines carries the stage it stands at.",
             "": "Each site's figures are its own memo's: facts from public records, estimates against the project's target, questions still open where an authority has not answered. "
                 "Site basis figures are planning ranges, never bids; an offer figure is a letter on file, not a contract."}
PROJECT_MEMO_DETAIL = 40


def _acres(v) -> str:
    return "—" if v is None else f"{v:,.1f}"


def _site_row(entry: dict) -> dict:
    """One pipeline site reduced to the figures the project memo tables: from the
    live payload where the parcel is still in the index, from the saved snapshot
    where it is not."""
    s = entry["site"]; pay = entry.get("payload") or {}; snap = s.get("snapshot") or {}
    o = pay.get("overview") or {}
    b = pay.get("budget") or {}; a = pay.get("acquisition") or {}; r = pay.get("research") or {}
    row = {"county": s["county"], "apn": s["apn"], "who": s.get("assignee"), "stage": s.get("stage") or "identified", "stage_reason": s.get("stage_reason"),
           "acres": o.get("acres") if o.get("acres") is not None else s.get("acres"),
           "readiness": pay.get("readiness") if pay else s.get("readiness"), "verdict": pay.get("verdict") if pay else (s.get("verdict") or snap.get("verdict")),
           "analysis": (pay.get("analysis") or [])[:2], "reasons": (pay.get("reasons") or snap.get("reasons") or [])[:3],
           "next_action": ((pay.get("next_actions") or [None])[0]) if pay else None,
           "budget": tuple(b["total"]) if b.get("lines") and b.get("total") else None,
           "offer": None, "research": f"{r['verified']} of {r['n']} verified" if r.get("n") else None,
           "deadline": None, "in_index": bool(pay)}
    if a and (a.get("n") or a.get("open_tasks")):
        bits = []
        if a.get("our_last") is not None:
            bits.append(f"ours {_money(a['our_last']['price'])}")
        if a.get("their_last") is not None:
            bits.append(f"theirs {_money(a['their_last']['price'])}"
                        + (f" ({a['gap_pct'] * 100:+.0f}%)" if a.get("gap_pct") is not None else ""))
        if a.get("accepted"):
            bits.append("accepted")
        row["offer"] = ", ".join(bits) or (f"{a.get('open_tasks')} task(s) open" if a.get("open_tasks") else None)
        nd = a.get("next_due")
        if nd:
            row["deadline"] = f"{nd.get('title')} by {nd.get('date')}" + (" — overdue" if a.get("overdue") else "")
    return row


def _project_summary(project: dict, rows: list[dict], tasks: list[dict] | None, kind: str = "pipeline") -> dict:
    live = [r for r in rows if r["stage"] in LIVE_STAGES]
    aside = [r for r in rows if r["stage"] not in LIVE_STAGES]
    vc = {"LIKELY GO": 0, "INVESTIGATE": 0, "LIKELY NO-GO": 0}
    for r in live:
        if r.get("verdict") in vc:
            vc[r["verdict"]] += 1
    scored = [r for r in live if r.get("readiness") is not None]
    leader = max(scored, key=lambda r: r["readiness"]) if scored else None
    budgets = [r["budget"] for r in live if r.get("budget")]
    tasks = tasks or []
    lines = list(project.get("lead_lines") or [])      # a memo whose header needs saying first: the shortlist's own funnel
    where = MEMO_KINDS.get(kind, MEMO_KINDS["pipeline"])[1]
    lines.append(f"{len(rows)} site{'s' if len(rows) != 1 else ''} {where}" + (f", {len(live)} live" if kind == "pipeline" else "")
                 + f": {vc['LIKELY GO']} likely go, {vc['INVESTIGATE']} to investigate, {vc['LIKELY NO-GO']} likely no-go" + (f"; {len(aside)} set aside" if aside else "") + ".")
    if leader:
        lines.append(f"The leader is {leader['county']} County {leader['apn']} at {round(leader['readiness'])}/100 ({leader['verdict']}), {STAGE_LABEL.get(leader['stage'], leader['stage'])}"
                     + (f": {leader['analysis'][0]}" if leader.get("analysis") else "."))
    acres = sum(r["acres"] or 0 for r in live)
    if acres:
        lines.append(f"{acres:,.0f} acres across the live sites.")
    if budgets:
        lines.append(f"Estimated site basis runs {_money_range(min(b[0] for b in budgets), max(b[1] for b in budgets))} per site across the {len(budgets)} with a budget — planning ranges, never bids.")
    offers = [r for r in live if (r.get("offer") or "").startswith(("ours", "theirs"))]
    if offers:
        lines.append(f"{len(offers)} site{'s' if len(offers) != 1 else ''} with an offer or a counter on the table.")
    if tasks:
        od = sum(1 for t in tasks if t.get("overdue"))
        lines.append(f"{len(tasks)} open deadline{'s' if len(tasks) != 1 else ''}" + (f", {od} overdue" if od else "") + ".")
    return {"live": live, "aside": aside, "verdicts": vc, "leader": leader, "lines": lines}


def _target_line(project: dict) -> str:
    t = project.get("target") or {}
    if not t:
        return ""
    ac = t.get("acres")
    return (f"target: {t.get('label') or t.get('use') or ''}{_target_figures(t)}"
            + (f", {ac[0]:,.0f}–{ac[1]:,.0f} acres" if ac else ""))


def _funnel_lines(fn: dict | None) -> list[str]:
    """How the pipeline has moved, in sentences, from the funnel the portal computes for the project: the live and stale counts,
    the decided ones, the median days at each stage, the reasons sites were rejected. Nothing when there is no funnel."""
    if not fn:
        return []
    out = [f"{fn.get('live', 0)} live" + (f", {fn['stale']} of them at a stage for {fn.get('stale_days', 30)} days or more" if fn.get("stale") else "")
           + f"; {fn.get('closed', 0)} closed and {fn.get('rejected', 0)} rejected" + (f" (won {round(fn['win_rate'] * 100)}% of the decided)" if fn.get("win_rate") is not None else "")
           + f"; {fn.get('moves_30d', 0)} move{'s' if fn.get('moves_30d', 0) != 1 else ''} and {fn.get('added_30d', 0)} joined in the last thirty days."]
    days = fn.get("days_by_stage") or {}
    if days:
        out.append("Median days at a stage before moving on: " + ", ".join(f"{STAGE_LABEL.get(k, k)} {v['median_days']} ({v['n']} stay{'s' if v['n'] != 1 else ''})" for k, v in days.items() if k in STAGE_LABEL) + ".")
    if fn.get("reasons"):
        out.append("Rejected for: " + "; ".join(f"{r['reason']} ({r['n']})" for r in fn["reasons"]) + ".")
    return out


def project_html(project: dict, sites: list[dict], ws: dict, author: str | None = None, tasks: list[dict] | None = None, kind: str = "pipeline", funnel: dict | None = None) -> str:
    """The pipeline memo: every site in a project on one page for the committee —
    the pipeline at a glance, each live site's verdict, reasons, offer, research
    and next action, the sites set aside with their reasons, and the deadlines.
    No owner name, no address: the same rule as the site memo."""
    rows = [_site_row(e) for e in sites]
    sm = _project_summary(project, rows, tasks, kind)
    brand, _, glance = MEMO_KINDS.get(kind, MEMO_KINDS["pipeline"])
    name = project.get("name") or "Project"
    parts = [f"<!doctype html><html lang=en><head><meta charset=utf-8><title>Acre {brand.lower()} — {_esc(name)}</title><style>{CSS}</style></head><body><div class=page>",
             f"<div class=head><div><div class=brand>ACRE AI · {brand}</div><h1>{_esc(name)}</h1>"
             f"<div class=mute>{_esc(project.get('criteria_text') or project.get('description') or '')}</div><div class=mute>{_esc(_target_line(project))}</div></div>"
             f"<div style='text-align:right'><div class=score>{len(sm['live'])}</div><div class=mute style='font-size:11px;letter-spacing:.08em'>{'LIVE SITES' if kind == 'pipeline' else 'SITES'}</div>"
             f"<div style='margin-top:6px'><span class='verdict {_cls('LIKELY GO')}'>{sm['verdicts']['LIKELY GO']} GO</span> <span class='verdict {_cls('INVESTIGATE')}'>{sm['verdicts']['INVESTIGATE']} INVESTIGATE</span> "
             f"<span class='verdict {_cls('LIKELY NO-GO')}'>{sm['verdicts']['LIKELY NO-GO']} NO-GO</span></div></div></div>",
             "<div class=rec><b>SUMMARY</b><br>" + " ".join(f"<p>{_esc(x)}</p>" for x in sm["lines"]) + "</div>"]
    def cell(v):
        return "—" if v is None else _esc(str(v))
    kept = _kept_back(project)

    def deals(cells: str) -> str:
        """The cells of the two columns that a copy for consultants does not have."""
        return "" if kept else cells
    parts.append(f"<h2>1 · {glance}</h2><table><tr><th>Site</th><th>Stage</th><th>Who</th><th>Acres</th><th>ACRE score</th><th>Verdict</th><th>Site basis</th>{deals('<th>Offer</th>')}<th>Research</th>{deals('<th>Next deadline</th>')}</tr>"
                 + "".join(f"<tr><td>{_esc(r['county'])} {_esc(r['apn'])}{'' if r['in_index'] else ' <span class=mute>(not in the index now)</span>'}</td><td>{_esc(STAGE_LABEL.get(r['stage'], r['stage']))}</td><td>{cell(r.get('who'))}</td>"
                           f"<td>{_acres(r['acres'])}</td><td>{'—' if r['readiness'] is None else round(r['readiness'])}</td>"
                           f"<td><span class='verdict {_cls(r['verdict'] or '')}'>{_esc(r['verdict'] or '—')}</span></td><td>{_esc(_money_range(*r['budget'])) if r['budget'] else '—'}</td>"
                           + deals(f"<td>{cell(r['offer'])}</td>") + f"<td>{cell(r['research'])}</td>"
                           + deals(f"<td>{cell(r['deadline'])}</td>") + "</tr>" for r in rows) + "</table>")
    fl = _funnel_lines(funnel) if kind == "pipeline" else []
    if fl:
        parts.append("<h3>How the pipeline has moved</h3>" + "".join(f"<p>{_esc(x)}</p>" for x in fl))
    parts.append("<h2>2 · Site by site</h2>")
    for r in sm["live"][:PROJECT_MEMO_DETAIL]:
        parts.append(f"<h3>{_esc(r['county'])} County {_esc(r['apn'])} — <span class='verdict {_cls(r['verdict'] or '')}'>{_esc(r['verdict'] or '—')}</span> "
                     f"{'—' if r['readiness'] is None else round(r['readiness'])}/100 · {_esc(STAGE_LABEL.get(r['stage'], r['stage']))}"
                     + (f" <span class=mute>({_esc(r['stage_reason'])})</span>" if r.get("stage_reason") else "") + "</h3>")
        body = "".join(f"<p>{_esc(x)}</p>" for x in r["analysis"])
        if r["reasons"]:
            body += "<ul>" + "".join(f"<li>{_esc(x)}</li>" for x in r["reasons"]) + "</ul>"
        facts = [x for x in (f"Offer: {r['offer']}" if r.get("offer") else None, f"Research: {r['research']}" if r.get("research") else None,
                             f"Deadline: {r['deadline']}" if r.get("deadline") else None, f"Next: {r['next_action']}" if r.get("next_action") else None) if x]
        body += "".join(f"<p class=mute>{_esc(x)}</p>" for x in facts)
        parts.append(body or "<p class=mute>Scored from the saved snapshot; the parcel is not in the index now.</p>")
    if len(sm["live"]) > PROJECT_MEMO_DETAIL:
        parts.append(f"<p class=mute>{len(sm['live']) - PROJECT_MEMO_DETAIL} more live sites are in the table above.</p>")
    if sm["aside"]:
        parts.append("<h2>3 · Set aside</h2><table><tr><th>Site</th><th>Outcome</th><th>Reason</th><th>Score</th></tr>"
                     + "".join(f"<tr><td>{_esc(r['county'])} {_esc(r['apn'])}</td><td>{_esc(STAGE_LABEL.get(r['stage'], r['stage']))}</td><td>{_esc(r.get('stage_reason') or '—')}</td>"
                               f"<td>{'—' if r['readiness'] is None else round(r['readiness'])}</td></tr>" for r in sm["aside"]) + "</table>")
    if tasks:
        parts.append("<h2>4 · Deadlines</h2><table><tr><th>Due</th><th>Site</th><th>Task</th><th>Assignee</th></tr>"
                     + "".join(f"<tr><td>{_esc(texasday.day(t['due_at']) if t.get('due_at') else 'no date')}{' — overdue' if t.get('overdue') else ''}</td>"
                               f"<td>{_esc(t.get('county') or '')} {_esc(t.get('apn') or '')}</td><td>{_esc(t.get('title') or '')}</td><td>{_esc(t.get('assignee') or '—')}</td></tr>" for t in tasks) + "</table>")
    parts.append(f"<div class=foot>Generated {texasday.minute()} by Acre AI for {_esc(ws.get('name'))}" + (f" · prepared by {_esc(author)}" if author else "")
                 + (f"<br>{_esc(kept)}" if kept else "")
                 + "<br>" + MEMO_FOOT.get(kind, MEMO_FOOT[""]) + " Owner names, mailing addresses and legal descriptions are not printed.</div>")
    parts.append("</div></body></html>")
    return "".join(parts)


def project_markdown(project: dict, sites: list[dict], ws: dict, tasks: list[dict] | None = None, kind: str = "pipeline", funnel: dict | None = None) -> str:
    rows = [_site_row(e) for e in sites]
    sm = _project_summary(project, rows, tasks, kind)
    brand, _, glance = MEMO_KINDS.get(kind, MEMO_KINDS["pipeline"])
    L = [f"# Acre {brand.lower()} — {project.get('name') or 'Project'}", "", _target_line(project), ""] + [f"- {x}" for x in sm["lines"]]
    kept = _kept_back(project)
    head = ["Site", "Stage", "Who", "Acres", "ACRE score", "Verdict", "Site basis", *([] if kept else ["Offer"]), "Research",
            *([] if kept else ["Next deadline"])]
    L += ["", f"## {glance}", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        L.append("| " + " | ".join(str(c) for c in (
            f"{r['county']} {r['apn']}", STAGE_LABEL.get(r["stage"], r["stage"]), r.get("who") or "—", _acres(r["acres"]),
            "—" if r["readiness"] is None else round(r["readiness"]), r["verdict"] or "—",
            _money_range(*r["budget"]) if r["budget"] else "—", *([] if kept else [r["offer"] or "—"]), r["research"] or "—",
            *([] if kept else [r["deadline"] or "—"]))) + " |")
    fl = _funnel_lines(funnel) if kind == "pipeline" else []
    if fl:
        L += ["", "### How the pipeline has moved", ""] + [f"- {x}" for x in fl]
    L += ["", "## Site by site", ""]
    for r in sm["live"][:PROJECT_MEMO_DETAIL]:
        L += [f"### {r['county']} County {r['apn']} — {r['verdict'] or '—'} {'—' if r['readiness'] is None else round(r['readiness'])}/100 · {STAGE_LABEL.get(r['stage'], r['stage'])}" + (f" ({r['stage_reason']})" if r.get("stage_reason") else ""), ""]
        L += [x for x in r["analysis"]] + [f"- {x}" for x in r["reasons"]]
        L += [f"- {k}: {v}" for k, v in (("Offer", r.get("offer")), ("Research", r.get("research")), ("Deadline", r.get("deadline")), ("Next", r.get("next_action"))) if v]
        L.append("")
    if sm["aside"]:
        L += ["## Set aside", ""] + [f"- {r['county']} {r['apn']}: {STAGE_LABEL.get(r['stage'], r['stage'])}" + (f" — {r['stage_reason']}" if r.get("stage_reason") else "") for r in sm["aside"]]
    if tasks:
        L += ["", "## Deadlines", ""] + [f"- {texasday.day(t['due_at']) if t.get('due_at') else 'no date'}{' (overdue)' if t.get('overdue') else ''}: {t.get('county') or ''} {t.get('apn') or ''} — {t.get('title') or ''}" for t in tasks]
    L += ["", f"_Generated {texasday.day()} for {ws.get('name')}. " + (f"{kept} " if kept else "")
          + MEMO_FOOT.get(kind, MEMO_FOOT[""]) + " Owner names and legal descriptions are not printed._"]
    return "\n".join(L) + "\n"


# ------------------------------------------------------------- county brief --

def rule_said(g: dict) -> str:
    """A county rule and its figure, as a line has them. One rule in eight records a finding or an order, with its
    source, and no figure of its own: it stands by its name (it read "exempt well rules: None" until 2026-12-26)."""
    return _gate_label(g) + ("" if g.get("value") is None else f": {g['value']}")


def _gate_label(g: dict) -> str:
    """A county rule names itself by the path it sits at in the rule file — `lot_size_rules[1].min_lot_acres`.
    Read that back as words rather than printing an empty cell."""
    p = str(g.get("label") or g.get("key") or g.get("path") or "").strip()
    if not p:
        return "—"
    out = []
    for seg in p.split("."):
        m = re.fullmatch(r"([A-Za-z0-9_]+)(?:\[(\d+)\])?", seg)
        out.append((m.group(1).replace("_", " ") + (f" {int(m.group(2)) + 1}" if m.group(2) else "")) if m else seg)
    return " · ".join(out)


def _pctf(v) -> str:
    return "—" if v is None else f"{100 * v:.0f}%"


def _num(v, d: int = 0) -> str:
    return "—" if v is None else f"{v:,.{d}f}"


def _growth_said(g) -> str:
    """The county's population change as the roll's growth field holds it, the Census's estimates for July 2020 and
    July 2024 (growth_bulk.py), where the brief said "Population grew 3.4% over five years" of four years, and would
    have said a fall as growth (2026-12-19). Nothing where the field is empty."""
    if g is None:
        return ""
    if round(g, 1) == 0:
        return " The county's population was about the same in 2024 as in 2020, by the Census's estimates."
    return (f" The county's population {'rose' if g > 0 else 'fell'} {abs(g):,.1f}% from 2020 to 2024, by the "
            "Census's estimates.")


def _facts_only() -> bool:
    """Whether a presentation is on (present.py): a county's brief then says nothing of the scoring."""
    import present
    return present.ON


def _county_lines(c: dict, ask: dict | None) -> list[str]:
    f = c["facts"]; L = []
    big = sum(b["parcels"] for b in f["bands"] if b["from"] >= 100)
    L.append(f"{f['parcels']:,} parcels are indexed in {f['county']} County; {big:,} of them are 100 acres or more, "
             f"the largest {_num(f['acres_max'], 1)} acres, and the median tract of ten acres or more is {_num(f['acres_median_10plus'], 1)}.")
    if f.get("land_value_per_acre_median") is not None:
        L.append(f"The roll's median assessed land value on those tracts is ${f['land_value_per_acre_median']:,} an acre — an assessment, not a sale price; Texas discloses none.")
    if ask and ask.get("matched") is not None:
        detail = (f" — a median of {_num(ask.get('acres_median'), 1)} acres, the largest {_num(ask.get('acres_max'), 1)}, "
                  f"and {_num(ask.get('transmission_median_mi'), 1)} miles to high-voltage transmission at the median") if ask.get("acres_median") else ""
        L.append(f"Against the ask, {ask['matched']:,} parcels here meet the hard requirements{detail}."
                 + ("" if _facts_only() else " Readiness is not scored in this brief; the search page ranks them."))
    L.append(f"{f['hv345_within_3mi']:,} parcels sit within three miles of a 345 kV line and {f['hv_within_3mi']:,} within three miles of any high-voltage line."
             + (f" The county's ERCOT queue asks {_num(f['queue_mw'])} MW, {_num(f['queue_signed_mw'])} of it with a signed agreement." if f.get("queue_mw") else ""))
    if f.get("grid_upgrade"):
        L.append(f"The nearest planned transmission work on file: {f['grid_upgrade']}.")
    L.append(f"On the roll, {_pctf(f['special_appraisal_share'])} of parcels carry an open-space or other special appraisal, "
             f"{_pctf(f['homestead_share'])} a homestead, and {_pctf(f['held_7yr_share'])} have been held seven years or more by the same owner on every roll the county has."
             + _growth_said(f.get("growth_5yr_pct")))
    sp = c.get("spills")
    if sp and sp.get("incidents"):
        media = sp.get("media") or {}
        L += [f"TCEQ emergency response call-outs: **{sp['incidents_since_2015']:,} since 2015** "
              f"({sp['incidents']:,} on the record) — "
              + (", ".join(f"{v:,} into the {k}" for k, v in media.items()) or "no medium recorded") + ". "
              "It is a COUNTY rate, not a distance: TCEQ publishes no coordinate for these, so nothing "
              "here places a release near a tract. An incident is a report logged, not a finding of "
              "contamination."]
    w = c.get("water")
    if w and w.get("systems"):
        L.append(f"{w['systems']:,} active public water systems serve some part of this county, "
                 f"{w['community_systems']:,} of them serving people where they live and reaching "
                 f"{w['population_served']:,} between them"
                 + (f"; {w['groundwater_systems']:,} draw groundwater and {w['purchased_systems']:,} buy "
                    f"their water rather than produce it" if w.get("groundwater_systems") else "")
                 + ". "
                 + (f"Since 2020, {w['health_based']:,} health-based violations are on record across "
                    f"{w['systems_with_health_based']:,} of them"
                    + (f", most often {w['worst_contaminants'][0]['name']}" if w.get("worst_contaminants") else "")
                    + f"; the other {w['violations'] - w['health_based']:,} violations are a system "
                      f"failing to sample or failing to file, which is a different fact and is never "
                      f"added to the first."
                    if w.get("violations") else
                    "No violation is on record here since 2020 — which may mean good water or few "
                    "systems, and the system count above is the half that says which."))
    return L


def county_html(c: dict, ws: dict, author: str | None = None) -> str:
    """A county read as a county: what land there is, what the ask finds here, what the grid is
    doing, what the roll says, the county's own encoded rules, and which of Acre's reads have run
    here. Every figure is the index's own; nothing is a forecast."""
    f = c["facts"]; ask = c.get("ask"); gates = c.get("gates") or []; cov = c.get("coverage") or {}
    water = c.get("water")
    name = f"{f['county']} County"
    # Section numbers used to be written out as "'3' if ask else '2'" at every
    # heading, which held only while the sections never changed. Adding the
    # water section would have renumbered four headings by hand and silently
    # skipped one on the no-ask path. A counter cannot do that.
    _n = itertools.count(1)
    h = lambda t: f"<h2>{next(_n)} · {t}</h2>"
    parts = [f"<!doctype html><html lang=en><head><meta charset=utf-8><title>Acre county brief — {_esc(name)}</title><style>{CSS}</style></head><body><div class=page>",
             f"<div class=head><div><div class=brand>ACRE AI · COUNTY BRIEF</div><h1>{_esc(name)}</h1>"
             f"<div class=mute>{_esc(c.get('text') or 'The county as the index holds it')}</div>"
             f"<div class=mute>Indexed {_esc(cov.get('indexed') or 'not dated')}</div></div>"
             f"<div style='text-align:right'><div class=score>{f['parcels']:,}</div><div class=mute style='font-size:11px;letter-spacing:.08em'>PARCELS INDEXED</div></div></div>",
             "<div class=rec><b>SUMMARY</b><br>" + "".join(f"<p>{_strong(x)}</p>" for x in _county_lines(c, ask))
             + "</div>",
             h("The land, by size") + "<table><tr><th>Band</th><th>Parcels</th></tr>"
             + "".join(f"<tr><td>{b['from']:,}{'–' + format(b['to'], ',') if b['to'] else '+'} acres</td><td>{b['parcels']:,}</td></tr>" for b in f["bands"]) + "</table>"]
    if ask:
        parts.append(h("What the ask finds here") + f"<p>{_esc(c.get('text') or '')}</p>"
                     f"<table><tr><th>Parcels meeting the hard requirements</th><th>Median acres</th><th>Largest</th><th>Median miles to HV</th></tr>"
                     f"<tr><td>{_num(ask.get('matched'))}</td><td>{_num(ask.get('acres_median'), 1)}</td><td>{_num(ask.get('acres_max'), 1)}</td><td>{_num(ask.get('transmission_median_mi'), 1)}</td></tr></table>"
                     "<p class=mute>" + ("This is the screen's own count; the search page lists the tracts."
                                         if _facts_only() else
                                         "Readiness is not scored here: this is the screen's own count, not a "
                                         "shortlist. The search page ranks them.") + "</p>")
    parts.append(h("Power") + f"<table><tr><th>Within 3 miles of 345 kV</th><th>Within 3 miles of any HV line</th><th>County queue asking</th><th>With a signed agreement</th></tr>"
                 f"<tr><td>{f['hv345_within_3mi']:,}</td><td>{f['hv_within_3mi']:,}</td><td>{_num(f.get('queue_mw'))} MW</td><td>{_num(f.get('queue_signed_mw'))} MW</td></tr></table>"
                 + (f"<p>Nearest planned transmission work: {_esc(f['grid_upgrade'])}. A planned project is where the utility is investing, not capacity for a new load; the TSP answers that.</p>" if f.get("grid_upgrade") else ""))
    parts.append(h("The roll") + f"<table><tr><th>Special appraisal</th><th>Homestead</th><th>Held 7 years or more</th><th>Median assessed land value an acre</th></tr>"
                 f"<tr><td>{_pctf(f['special_appraisal_share'])}</td><td>{_pctf(f['homestead_share'])}</td><td>{_pctf(f['held_7yr_share'])}</td>"
                 f"<td>{'—' if f.get('land_value_per_acre_median') is None else '$' + format(f['land_value_per_acre_median'], ',')}</td></tr></table>")
    debt = c.get("debt")
    if debt and debt.get("tax_supported") is not None:
        parts.append(f"<p>What stands behind the rate, fiscal {debt.get('fiscal_year') or '—'}: "
                     f"the county government owes <b>${debt['tax_supported']:,}</b> of "
                     f"tax-supported debt"
                     + (f", and a further ${debt['revenue_supported']:,} is outstanding on the "
                        f"revenue side — toll, facility and finance-corporation bonds the board "
                        f"folds into this county's record, repaid from their own receipts rather "
                        f"than from the levy" if debt.get("revenue_supported") else
                        " and carries no revenue-supported debt")
                     + (". Some of that revenue-side balance is CONDUIT debt: sold through the "
                        "county for a private borrower who repays it, with the county pledging "
                        "nothing and no taxpayer here liable for any of it."
                        if debt.get("has_conduit_debt") else ".")
                     + "</p><p class=mute>Only the tax-supported figure is secured by the county's "
                       "taxing power, and it is not a rate: a county can retire debt, refund it, or "
                       "levy against a growing base and never raise the rate at all. This is the "
                       "COUNTY's debt alone — school district debt is normally the largest single "
                       "part of a rural tax bill and a MUD's bonds can dwarf both, and neither is "
                       "counted here.</p>")
    sp = c.get("spills")
    if sp and sp.get("incidents"):
        media = sp.get("media") or {}
        bits = ", ".join(f"{v:,} into the {k}" for k, v in media.items()) or "no medium recorded"
        nat = list((sp.get("top_natures") or {}).items())[:3]
        parts.append(f"<p>TCEQ's emergency responders were called out in this county "
                     f"<b>{sp['incidents_since_2015']:,} times since 2015</b> "
                     f"({sp['incidents']:,} on the whole record, "
                     f"{_esc(str(sp.get('first_incident') or '')[:4])}–"
                     f"{_esc(str(sp.get('last_incident') or '')[:4])}) — {_esc(bits)}."
                     + (f" Most often reported as: {_esc(', '.join(f'{k} ({v:,})' for k, v in nat))}."
                        if nat else "")
                     + "</p><p class=mute>This is a COUNTY RATE and cannot be a distance: TCEQ "
                       "publishes these incidents with a county and a ZIP and no coordinate, so "
                       "nothing here says a release happened near any particular tract, and a ZIP "
                       "centroid would invent a location none of them had. An incident is also a "
                       "REPORT the agency logged, not a finding of contamination — many are "
                       "resolved as nothing or referred to another agency. The parcel-level "
                       "environmental facts are the registry distances and the facility compliance "
                       "histories on the site page.</p>")
    if water and water.get("systems"):
        cats = water.get("categories") or []
        paper = sum(x["violations"] for x in cats if x["code"] in ("MR", "MON", "RPT"))
        # The split has to ADD UP. A table showing 3,674 violations of which 900
        # are health-based and 1,682 are monitoring invites the reader to
        # subtract and find 1,092 unaccounted for — which is real, and is EPA's
        # own "Other" category, so it gets its own column rather than a gap.
        other = max(0, water["violations"] - water["health_based"] - paper)
        parts.append(h("The water that is already here")
                     + "<table><tr><th>Active systems</th><th>Serving homes</th><th>People served</th>"
                       "<th>On groundwater</th><th>Buying their water</th></tr>"
                     + f"<tr><td>{water['systems']:,}</td><td>{water['community_systems']:,}</td>"
                       f"<td>{water['population_served']:,}</td><td>{water['groundwater_systems']:,}</td>"
                       f"<td>{water['purchased_systems']:,}</td></tr></table>"
                     + "<table><tr><th>Violations since 2020</th><th>Health-based</th>"
                       "<th>Monitoring or reporting</th><th>Other</th><th>Still open</th>"
                       "<th>Systems with a health-based one</th></tr>"
                     + f"<tr><td>{water['violations']:,}</td><td>{water['health_based']:,}</td>"
                       f"<td>{paper:,}</td><td>{other:,}</td><td>{water['unresolved']:,}</td>"
                       f"<td>{water['systems_with_health_based']:,}</td></tr></table>")
        if water.get("health_based_rules"):
            parts.append("<table><tr><th>What the health-based ones broke</th><th>Violations</th></tr>"
                         + "".join(f"<tr><td>{_esc(r['rule'])}</td><td>{r['violations']:,}</td></tr>"
                                   for r in water["health_based_rules"]) + "</table>")
        parts.append("<p class=mute>A health-based violation means the water left the plant outside a "
                     "limit or a required treatment was not performed. A monitoring or reporting "
                     "violation means the operator failed to sample or failed to file — worth knowing "
                     "about an operator, and never the same thing, so the two are never summed. A "
                     "violation is a record and not a measurement of today's water: a system that "
                     "fixed a problem still carries the violations that led to it, which is why the "
                     "still-open count is given apart. These are the systems serving the COUNTY, not "
                     "this parcel's own supplier — a PUC certificate and an EPA system id share no "
                     "key, and Acre does not guess at the join by name.</p>")
    st = c.get("rules") or {}
    parts.append(h("The county's own rules"))
    if st.get("encoded"):
        parts.append(f"<p><b>Standing: {_esc(st.get('standing') or '')}.</b> {_esc(st.get('note') or '')}"
                     + (f" {st['verified_nodes']} of {st['cited_nodes']} cited nodes are verified." if st.get("cited_nodes") else "") + "</p>")
        if st.get("lot_rules"):
            parts.append("<table><tr><th>Lot on</th><th>Minimum</th><th>Measured</th><th>From</th></tr>"
                         + "".join(f"<tr><td>{_esc((r.get('water') or '').replace('_', ' '))} · {_esc((r.get('sewer') or '').replace('_', ' '))}"
                                   f"{', ' + _esc(r['place']) if r.get('place') else ''}</td>"
                                   f"<td>{_num(r.get('acres'), 2)} acres</td><td>{_esc((r.get('measured_on') or 'gross').replace('_', ' '))}</td>"
                                   f"<td class=mute>{_esc((r.get('source_type') or '').replace('_', ' '))}"
                                   f"{(' · ' + _esc(r['as_of'])) if r.get('as_of') else ''}</td></tr>" for r in st["lot_rules"]) + "</table>")
        parts += [f"<p>The groundwater district asks {_esc(w['said'])}.</p>" for w in st.get("well_minimums") or []]
    if gates:
        parts.append("<table><tr><th>Rule</th><th>Value</th><th>Weight</th><th>Status</th><th>Source</th></tr>"
                     + "".join(f"<tr><td>{_esc(_gate_label(g))}</td><td>{_esc(str(g.get('value')) if g.get('value') is not None else '—')}</td>"
                               f"<td>{_esc((g.get('severity') or '—').lower())}</td><td>{_esc(g.get('status') or '—')}</td>"
                               f"<td class=mute>{_esc(g.get('source') or '—')}{(' · read ' + _esc(g['as_of'])) if g.get('as_of') else ''}</td></tr>" for g in gates[:24]) + "</table>")
        if len(gates) > 24:
            parts.append(f"<p class=mute>{len(gates) - 24} more rules are in the gate table.</p>")
    else:
        parts.append("<p class=mute>No rule set is encoded for this county yet: the engine reads the statutory floors and says so on every parcel here.</p>")
    parts.append(h("What Acre knows here") + f"<table><tr><th>Read</th><th>Source</th><th>Parcels</th><th>Share</th><th>A blank means</th></tr>"
                 + "".join(f"<tr><td>{_esc(r['label'])}</td><td class=mute>{_esc(r['source'])}</td><td>{r['stamped']:,}</td><td>{_pctf(r['share'])}</td><td class=mute>{_esc(r['blank'])}</td></tr>"
                           for r in (cov.get("reads") or [])) + "</table>"
                 + (f"<p class=mute>Terrain read at {_esc(', '.join(str(x['metres']) + ' m on ' + format(x['parcels'], ',') + ' parcels' for x in cov['terrain_res_m']))}.</p>" if cov.get("terrain_res_m") else ""))
    parts.append(f"<div class=foot>Generated {texasday.minute()} by Acre AI for {_esc(ws.get('name'))}" + (f" · prepared by {_esc(author)}" if author else "")
                 + "<br>Every figure is the statewide index's own, counted at the day it was built: an assessment is not a price, a queue is not capacity, "
                 "a planned project is not a bay for a new load, and a read at 0% is one this county is missing. Owner names, mailing addresses and legal descriptions are not printed.</div>")
    parts.append("</div></body></html>")
    return "".join(parts)


def county_markdown(c: dict, ws: dict) -> str:
    f = c["facts"]; ask = c.get("ask"); gates = c.get("gates") or []; cov = c.get("coverage") or {}
    L = [f"# Acre county brief — {f['county']} County", "", c.get("text") or "The county as the index holds it", ""]
    L += [f"- {x}" for x in _county_lines(c, ask)]
    L += ["", "## The land, by size", "", "| Band | Parcels |", "|---|---|"]
    L += [f"| {b['from']:,}{'–' + format(b['to'], ',') if b['to'] else '+'} acres | {b['parcels']:,} |" for b in f["bands"]]
    if ask:
        L += ["", "## What the ask finds here", "", "| Meeting the hard requirements | Median acres | Largest | Median miles to HV |", "|---|---|---|---|",
              f"| {_num(ask.get('matched'))} | {_num(ask.get('acres_median'), 1)} | {_num(ask.get('acres_max'), 1)} | {_num(ask.get('transmission_median_mi'), 1)} |"]
    L += ["", "## Power", "", f"- {f['hv345_within_3mi']:,} parcels within 3 miles of 345 kV; {f['hv_within_3mi']:,} within 3 miles of any high-voltage line",
          f"- county queue: {_num(f.get('queue_mw'))} MW asking, {_num(f.get('queue_signed_mw'))} MW with a signed agreement"]
    if f.get("grid_upgrade"):
        L.append(f"- nearest planned transmission work: {f['grid_upgrade']}")
    L += ["", "## The roll", "", f"- special appraisal on {_pctf(f['special_appraisal_share'])} of parcels",
          f"- homestead on {_pctf(f['homestead_share'])}", f"- held seven years or more: {_pctf(f['held_7yr_share'])}",
          f"- median assessed land value an acre: {'—' if f.get('land_value_per_acre_median') is None else '$' + format(f['land_value_per_acre_median'], ',')}"]
    dbt = c.get("debt")
    if dbt and dbt.get("tax_supported") is not None:
        L += [f"- county government debt, FY{dbt.get('fiscal_year') or '—'}: "
              f"**${dbt['tax_supported']:,} tax-supported**"
              + (f", ${dbt['revenue_supported']:,} revenue-supported (repaid from project "
                 f"receipts, not the levy)" if dbt.get("revenue_supported") else ""),
              "- _only the tax-supported figure is secured by the taxing power, and a balance is "
              "not a rate. School district and MUD debt — usually the larger part of a rural tax "
              "bill — are not counted here._"]
    w = c.get("water")
    if w and w.get("systems"):
        paper = sum(x["violations"] for x in (w.get("categories") or [])
                    if x["code"] in ("MR", "MON", "RPT"))
        other = max(0, w["violations"] - w["health_based"] - paper)
        L += ["", "## The water that is already here", "",
              f"- {w['systems']:,} active public water systems, {w['community_systems']:,} serving "
              f"homes, {w['population_served']:,} people served",
              f"- {w['groundwater_systems']:,} on groundwater; {w['purchased_systems']:,} buy their "
              f"water rather than produce it",
              f"- since 2020: {w['violations']:,} violations — **{w['health_based']:,} "
              f"health-based** across {w['systems_with_health_based']:,} systems, {paper:,} "
              f"monitoring or reporting, {other:,} other; {w['unresolved']:,} of the total still open"]
        L += [f"- health-based violations by rule: "
              + "; ".join(f"{r['rule']} {r['violations']:,}" for r in w["health_based_rules"])
              ] if w.get("health_based_rules") else []
        L += ["- _a health-based violation means the water was outside a limit; a monitoring or "
              "reporting one means the operator failed to sample or file. The two are never summed. "
              "These are the systems serving the COUNTY, not this parcel's supplier — a PUC "
              "certificate and an EPA system id share no key and Acre does not guess at the join._"]
    L += ["", "## The county's own rules", ""]
    st = c.get("rules") or {}
    if st.get("encoded"):
        L += [f"- Standing: **{st.get('standing')}**. {st.get('note')}", ""]
        L += [f"- minimum lot on {(r.get('water') or '').replace('_', ' ')} with {(r.get('sewer') or '').replace('_', ' ')}"
              f"{', ' + r['place'] if r.get('place') else ''}: {_num(r.get('acres'), 2)} acres, measured "
              f"{(r.get('measured_on') or 'gross').replace('_', ' ')} ({(r.get('source_type') or '').replace('_', ' ')})"
              for r in (st.get("lot_rules") or [])]
        L += [f"- the groundwater district asks {w['said']}" for w in st.get("well_minimums") or []] + [""]
    L += ([f"- {rule_said(g)} ({(g.get('severity') or '').lower()}, {g.get('status') or 'unverified'}) — "
           f"{g.get('source') or 'no source on file'}" for g in gates[:24]]
          or ["- No rule set is encoded for this county yet; the engine reads the statutory floors and says so."])
    L += ["", "## What Acre knows here", "", "| Read | Source | Parcels | Share |", "|---|---|---|---|"]
    L += [f"| {r['label']} | {r['source']} | {r['stamped']:,} | {_pctf(r['share'])} |" for r in (cov.get("reads") or [])]
    L += ["", f"_Generated {texasday.day()} for {ws.get('name')}. Every figure is the index's own: an assessment is not a price, a queue is not capacity, "
          "and a read at 0% is one this county is missing. Owner names and legal descriptions are not printed._"]
    return "\n".join(L) + "\n"


def _cmp_rows(cols: list, ask: bool) -> list:
    """One row per fact, one column per county. Each row carries its own label, a way of reading the
    value out of a county's facts, and how to print it; nothing is scored and no county is ranked —
    the reader compares."""
    band = lambda i: (lambda c: c["facts"]["bands"][i]["parcels"])
    rows = [("Parcels indexed", lambda c: c["facts"]["parcels"], _num),
            ("Tracts of 100 acres or more", lambda c: sum(b["parcels"] for b in c["facts"]["bands"] if b["from"] >= 100), _num),
            ("Tracts of 400 acres or more", lambda c: sum(b["parcels"] for b in c["facts"]["bands"] if b["from"] >= 400), _num),
            ("Median tract of 10 acres or more", lambda c: c["facts"]["acres_median_10plus"], lambda v: _num(v, 1)),
            ("Largest tract, acres", lambda c: c["facts"]["acres_max"], lambda v: _num(v, 1))]
    if ask:
        rows += [("Parcels meeting the ask", lambda c: (c["ask"] or {}).get("matched"), _num),
                 ("Their median acres", lambda c: (c["ask"] or {}).get("acres_median"), lambda v: _num(v, 1)),
                 ("Their median miles to HV", lambda c: (c["ask"] or {}).get("transmission_median_mi"), lambda v: _num(v, 1))]
    rows += [("Within 3 miles of 345 kV", lambda c: c["facts"]["hv345_within_3mi"], _num),
             ("Within 3 miles of any HV line", lambda c: c["facts"]["hv_within_3mi"], _num),
             ("Queue asking, MW", lambda c: c["facts"]["queue_mw"], _num),
             ("Queue with a signed agreement, MW", lambda c: c["facts"]["queue_signed_mw"], _num),
             ("Median assessed land value an acre", lambda c: c["facts"]["land_value_per_acre_median"], lambda v: "—" if v is None else "$" + format(int(v), ",")),
             ("Special appraisal", lambda c: c["facts"]["special_appraisal_share"], _pctf),
             ("Homestead", lambda c: c["facts"]["homestead_share"], _pctf),
             ("Held 7 years or more", lambda c: c["facts"]["held_7yr_share"], _pctf),
             ("Population 2024", lambda c: c["facts"]["pop_2024"], _num),
             ("Population change, 2020 to 2024", lambda c: c["facts"]["growth_5yr_pct"],
              lambda v: "—" if v is None else f"{v:+,.1f}%"),
             ("Homes permitted per 1,000 people", lambda c: c["facts"]["permits_per_1k"], lambda v: _num(v, 2)),
             ("Rules encoded for the county", lambda c: len(c["gates"]), _num),
             ("Reads at every parcel", lambda c: sum(1 for r in (c["coverage"].get("reads") or []) if (r.get("share") or 0) >= 0.99), _num),
             ("Reads the county is missing", lambda c: sum(1 for r in (c["coverage"].get("reads") or []) if not (r.get("share") or 0)), _num)]
    out = []
    for label, read, fmt_ in rows:
        vals = [read(c) for c in cols]
        if all(v is None for v in vals):          # a row no county has a figure for says nothing; the coverage table says which read is missing
            continue
        out.append((label, [fmt_(v) for v in vals]))
    return out


def _cmp_lines(cols: list, text: str | None) -> list:
    names = [c["county"] for c in cols]
    big = {c["county"]: sum(b["parcels"] for b in c["facts"]["bands"] if b["from"] >= 100) for c in cols}
    most = max(cols, key=lambda c: big[c["county"]])
    L = [f"{', '.join(names[:-1])} and {names[-1]} side by side, on the index's own figures and nothing else. "
         f"{most['county']} holds the most land in tracts of a hundred acres or more ({big[most['county']]:,} of them)."]
    if text:
        best = max(cols, key=lambda c: (c["ask"] or {}).get("matched") or 0)
        total = sum((c["ask"] or {}).get("matched") or 0 for c in cols)
        L.append(f"Against the ask, {total:,} parcels across the {len(cols)} meet the hard requirements"
                 + (f", {(best['ask'] or {}).get('matched'):,} of them in {best['county']}." if total else " — none in any of them."))
    hv = max(cols, key=lambda c: c["facts"]["hv345_within_3mi"])
    L.append(f"{hv['county']} has the most parcels within three miles of a 345 kV line ({hv['facts']['hv345_within_3mi']:,}).")
    gap = [c["county"] for c in cols if not c["gates"]]
    L.append("Every county here has a rule set encoded." if not gap
             else f"No rule set is encoded yet for {', '.join(gap)}: the engine reads the statutory floors there and says so on every parcel.")
    L.append(("A" if _facts_only() else "Nothing here is scored or ranked: readiness is a parcel's answer, not a "
              "county's, and a")
             + " county that looks better on these rows can still hold no tract that suits the ask.")
    return L


def counties_html(c: dict, ws: dict, author: str | None = None) -> str:
    """Two to four counties side by side, on the rows the county brief carries."""
    cols = c["columns"]; text = c.get("text"); ask = bool(text)
    names = [x["county"] for x in cols]
    head = "".join(f"<th>{_esc(n)}</th>" for n in names)
    body = "".join(f"<tr><td>{_esc(label)}</td>" + "".join(f"<td>{_esc(v)}</td>" for v in vals) + "</tr>" for label, vals in _cmp_rows(cols, ask))
    parts = [f"<!doctype html><html lang=en><head><meta charset=utf-8><title>Acre counties compared — {_esc(', '.join(names))}</title><style>{CSS}</style></head><body><div class=page>",
             f"<div class=head><div><div class=brand>ACRE AI · COUNTIES COMPARED</div><h1>{_esc(' · '.join(names))}</h1>"
             f"<div class=mute>{_esc(text or 'The counties as the index holds them')}</div></div>"
             f"<div style='text-align:right'><div class=score>{len(cols)}</div><div class=mute style='font-size:11px;letter-spacing:.08em'>COUNTIES</div></div></div>",
             "<div class=rec><b>SUMMARY</b><br>" + "".join(f"<p>{_esc(x)}</p>" for x in _cmp_lines(cols, text)) + "</div>",
             f"<h2>1 · Side by side</h2><table><tr><th>Row</th>{head}</tr>{body}</table>",
             "<h2>2 · What Acre knows in each</h2><table><tr><th>Read</th>" + head + "</tr>"
             + "".join("<tr><td>" + _esc(r["label"]) + "</td>" + "".join(f"<td>{_pctf((next((y for y in (x['coverage'].get('reads') or []) if y['label'] == r['label']), {}) or {}).get('share'))}</td>" for x in cols) + "</tr>"
                       for r in (cols[0]["coverage"].get("reads") or [])) + "</table>",
             "<h2>3 · The counties' own rules</h2>"]
    for x in cols:
        gs = x["gates"]
        parts.append(f"<h3>{_esc(x['county'])}</h3>" + ("<table><tr><th>Rule</th><th>Value</th><th>Weight</th><th>Status</th></tr>"
                     + "".join(f"<tr><td>{_esc(_gate_label(g))}</td><td>{_esc(str(g.get('value')) if g.get('value') is not None else '—')}</td>"
                               f"<td>{_esc((g.get('severity') or '—').lower())}</td><td>{_esc(g.get('status') or '—')}</td></tr>" for g in gs[:16])
                     + "</table>" if gs else "<p class=mute>No rule set encoded yet; the statutory floors apply.</p>"))
    parts.append(f"<div class=foot>Generated {texasday.minute()} by Acre AI for {_esc(ws.get('name'))}" + (f" · prepared by {_esc(author)}" if author else "")
                 + "<br>Every figure is the statewide index's own, counted at the day it was built"
                 + ("" if _facts_only() else ", and no county is ranked here") + ": an assessment is not a price, "
                 "a queue is not capacity, and a read at 0% is one that county is missing. Owner names, mailing addresses and legal descriptions are not printed.</div>")
    parts.append("</div></body></html>")
    return "".join(parts)


def counties_markdown(c: dict, ws: dict) -> str:
    cols = c["columns"]; text = c.get("text"); names = [x["county"] for x in cols]
    L = [f"# Acre counties compared — {', '.join(names)}", "", text or "The counties as the index holds them", ""]
    L += [f"- {x}" for x in _cmp_lines(cols, text)]
    L += ["", "## Side by side", "", "| Row | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    L += [f"| {label} | " + " | ".join(vals) + " |" for label, vals in _cmp_rows(cols, bool(text))]
    L += ["", "## What Acre knows in each", "", "| Read | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    L += ["| " + r["label"] + " | " + " | ".join(_pctf((next((y for y in (x["coverage"].get("reads") or []) if y["label"] == r["label"]), {}) or {}).get("share")) for x in cols) + " |"
          for r in (cols[0]["coverage"].get("reads") or [])]
    L += ["", "## The counties' own rules", ""]
    for x in cols:
        L.append(f"### {x['county']}")
        L += ([f"- {rule_said(g)} ({(g.get('severity') or '').lower()}, {g.get('status') or 'unverified'})"
               for g in x["gates"][:16]]
              or ["- No rule set encoded yet; the statutory floors apply."])
        L.append("")
    L += [f"_Generated {texasday.day()} for {ws.get('name')}. "
          + ("Every" if _facts_only() else "No county is ranked here: every")
          + " figure is the index's own, an assessment is not a price, a queue is not capacity, and a read at 0% is "
          "one that county is missing. Owner names and legal descriptions are not printed._"]
    return "\n".join(L) + "\n"


PACKET_CSS = """
.pk-cover{border-bottom:2px solid var(--ink);padding-bottom:14px;margin-bottom:18px}
.pk-cover h1,.pk-back{overflow-wrap:anywhere}
.pk-toc{margin:18px 0 0}.pk-toc li{margin:4px 0}
.pk-part{border-top:1px solid var(--line);margin-top:34px;padding-top:22px}
.pk-part .page{padding:0;max-width:none}
.pk-back{font-size:12px;color:var(--mute)}
@media print{.pk-part{break-before:page;border-top:0}}
"""


def _inner_page(doc: str) -> str:
    """One memo's page out of its own document, so several can be bound into one."""
    i = doc.find("<div class=page>")
    j = doc.rfind("</div></body></html>")
    return doc[i:j] + "</div>" if i >= 0 and j > i else doc


def packet_html(project: dict, parts: list, ws: dict, author: str | None = None, funnel: dict | None = None,
                note: str | None = None, facts: bool = False) -> str:
    """The packet: one project's sites bound into a single document — a cover, a contents, and
    each site's own memo in full, one after another. What a client is actually sent, in one link.
    `parts` is a list of {site, html} where html is that site's memo document. With `facts` (a presentation is on)
    they are fact memos, and the cover says no verdict, readiness or target."""
    name = project.get("name") or "Project"
    if facts:
        return _facts_packet_html(name, parts, note)
    t = project.get("target") or {}
    rows = "".join(
        f"<li><a href=\"#pk{i + 1}\">{i + 1}. {_esc(p_['site']['county'])} County {_esc(p_['site']['apn'])}</a> — "
        f"{_esc(p_['site'].get('verdict') or 'not scored')}, readiness {'—' if p_['site'].get('readiness') is None else round(p_['site']['readiness'])}"
        f"{(', ' + _esc(STAGE_LABEL.get(p_['site'].get('stage'), p_['site'].get('stage') or ''))) if p_['site'].get('stage') else ''}</li>"
        for i, p_ in enumerate(parts))
    fn = funnel or {}
    fline = (f"{fn.get('analysed'):,} parcels analysed, {fn.get('qualified'):,} qualified, {len(parts)} in this packet."
             if fn.get("analysed") else f"{len(parts)} site{'' if len(parts) == 1 else 's'} in this packet.")
    out = [f"<!doctype html><html lang=en><head><meta charset=utf-8><title>Acre packet — {_esc(name)}</title><style>{CSS}{PACKET_CSS}</style></head><body><div class=page>",
           f"<div class=pk-cover><div class=brand>ACRE AI · SITE PACKET</div><h1>{_esc(name)}</h1>",
           f"<div class=mute>{_esc(t.get('label') or t.get('use') or '')}"
           + (f" · {t['load_mw']:,.0f} MW" if t.get("load_mw") else "") + (f" · {t['water_afy']:,.0f} acre-ft/yr" if t.get("water_afy") else "")
           + (f" · {t['acres'][0]:,.0f}–{t['acres'][1]:,.0f} acres" if t.get("acres") else "") + "</div>",
           f"<div class=mute>{_esc(fline)}</div></div>",
           (f"<p>{_esc(note)}</p>" if note else ""),
           "<h2>Contents</h2><ol class=pk-toc>" + rows + "</ol>",
           "<p class=mute>Each site follows in full: the recommendation, every read with its tier, the county's own rules, the price and the "
           "outstanding diligence. Nothing here is a valuation or an offer, and no owner, mailing address or legal description is printed.</p>",
           "</div>"]
    for i, p_ in enumerate(parts):
        s_ = p_["site"]
        out.append(f"<div class=pk-part id=pk{i + 1}><div class=page><p class=pk-back>{i + 1} of {len(parts)} · "
                   f"{_esc(name)}</p></div>{_inner_page(p_['html'])}</div>")
    out.append("</body></html>")
    return "".join(out)


def _part_line(site: dict) -> str:
    """A tract on the cover of a packet of fact memos: its county and account, its acres on file and its stage."""
    stage = site.get("stage") or ""
    stage = STAGE_LABEL.get(stage, stage)
    return (f"{site['county']} County {site['apn']}" + (f" — {site['acres']:,.1f} acres" if site.get("acres") else "")
            + (f", {stage}" if stage else ""))


def _facts_packet_html(name: str, parts: list, note: str | None) -> str:
    """The packet a presentation writes: the same binding, over fact memos."""
    rows = "".join(f"<li><a href=\"#pk{i + 1}\">{i + 1}. {_esc(_part_line(p_['site']))}</a></li>"
                   for i, p_ in enumerate(parts))
    n = f"{len(parts)} site{'' if len(parts) == 1 else 's'} in this packet."
    out = ["<!doctype html><html lang=en><head><meta charset=utf-8>"
           f"<title>Acre packet — {_esc(name)}</title><style>{CSS}{PACKET_CSS}</style></head><body><div class=page>",
           f"<div class=pk-cover><div class=brand>ACRE AI · SITE PACKET</div><h1>{_esc(name)}</h1>"
           f"<div class=mute>{n}</div></div>",
           f"<p>{_esc(note)}</p>" if note else "",
           f"<h2>Contents</h2><ol class=pk-toc>{rows}</ol>",
           "<p class=mute>Each site's property fact memo follows in full: public records and measurements, each with "
           "its source and tier, the county's own rules and the outstanding diligence. Nothing here is a valuation or "
           "an offer, and no owner, mailing address or legal description is printed.</p></div>"]
    for i, p_ in enumerate(parts):
        out.append(f"<div class=pk-part id=pk{i + 1}><div class=page>"
                   f"<p class=pk-back>{i + 1} of {len(parts)} · {_esc(name)}</p></div>{_inner_page(p_['html'])}</div>")
    return "".join(out) + "</body></html>"


def packet_markdown(project: dict, parts: list, ws: dict, funnel: dict | None = None, note: str | None = None,
                    facts: bool = False) -> str:
    name = project.get("name") or "Project"
    L = [f"# Acre site packet — {name}", ""]
    if note:
        L += [note, ""]
    L += [f"{len(parts)} site{'' if len(parts) == 1 else 's'}.", "", "## Contents", ""]
    L += [f"{i + 1}. {_part_line(p_['site'])}" for i, p_ in enumerate(parts)] if facts else [
          f"{i + 1}. {p_['site']['county']} County {p_['site']['apn']} — "
          f"{p_['site'].get('verdict') or 'not scored'}, "
          f"readiness {'—' if p_['site'].get('readiness') is None else round(p_['site']['readiness'])}" for i, p_ in enumerate(parts)]
    for i, p_ in enumerate(parts):
        L += ["", "---", ""]
        L.append(p_["md"] if p_.get("md") else f"## {p_['site']['county']} County {p_['site']['apn']}\n\n_This site's memo could not be written; the parcel is no longer in the index._")
    L += ["", f"_Generated {texasday.day()} for {ws.get('name')}. Nothing here is a valuation or an offer, and no "
          "owner name, mailing address or legal description is printed._"]
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------ exports --

FLAT = ("rank", "county", "apn", "acres", "readiness", "verdict", "stage", "stage_reason", "top_pct", "lon", "lat")


FLAT_EXTRA = ("assigned_to", "project", "updated")


def _flat(r: dict) -> dict:
    d = {k: r.get(k) for k in FLAT}
    for k, c in (r.get("components") or {}).items():
        d[f"{k}_score"] = c.get("score") if isinstance(c, dict) else c
    d["reasons"] = "; ".join(r.get("reasons") or [])
    d["highlights"] = "; ".join(r.get("highlights") or [])
    d["penalties"] = "; ".join(r.get("penalties") or [])
    for k in FLAT_EXTRA:                                   # the Sites list's own columns ride along when a row carries them
        if k in r:
            d[k] = r.get(k)
    return d


def _flat_facts(r: dict) -> dict:
    """A row as the presentation exports it: its own facts, scalar fields only, lists joined; no score column."""
    d = {k: r.get(k) for k in ("county", "apn", "acres", "lon", "lat") if k in r}
    for k, v in r.items():
        if k in d or isinstance(v, dict):
            continue
        d[k] = "; ".join(map(str, v)) if isinstance(v, list) else _ccn(v) if k in ("water_ccn", "sewer_ccn") else v
    return d


def export_rows(rows: list, fmt: str, facts: bool = False) -> tuple[bytes, str, str]:
    flat = [{k: _cell(v) for k, v in (_flat_facts(r) if facts else _flat(r)).items()} for r in rows]
    cols = list(dict.fromkeys(k for d in flat for k in d))
    if fmt == "csv":
        buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=cols); w.writeheader(); w.writerows(flat)
        return buf.getvalue().encode("utf-8"), "text/csv", "csv"
    if fmt == "geojson":
        fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": ({"type": "Point", "coordinates": [d["lon"], d["lat"]]} if d.get("lon") is not None else None),
                                                          "properties": {k: v for k, v in d.items() if k not in ("lon", "lat")}} for d in flat]}
        return json.dumps(fc).encode("utf-8"), "application/geo+json", "geojson"
    if fmt == "kml":
        pm = []
        for d in flat:
            if d.get("lon") is None:
                continue
            desc = "<br>".join(f"{k}: {_esc(v)}" for k, v in d.items()
                               if v not in (None, "") and k not in ("lon", "lat"))
            pm.append(f"<Placemark><name>{_esc(d['county'])} {_esc(d['apn'])}{(' — ' + _esc(d['verdict'])) if d.get('verdict') else ''}</name><description><![CDATA[{desc}]]></description>"
                      f"<Point><coordinates>{d['lon']},{d['lat']},0</coordinates></Point></Placemark>")
        k = ('<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Acre AI sites</name>' + "".join(pm) + "</Document></kml>")
        return k.encode("utf-8"), "application/vnd.google-earth.kml+xml", "kml"
    if fmt == "xlsx":
        import openpyxl
        from openpyxl.utils import get_column_letter
        wb = openpyxl.Workbook(); sh = wb.active
        if sh is None:                                   # openpyxl always makes one; an assert would vanish under -O
            sh = wb.create_sheet()
        sh.title = "Sites"
        sh.append(cols)
        for d in flat:
            sh.append([d.get(c) for c in cols])
        for i, c in enumerate(cols, 1):
            sh.column_dimensions[get_column_letter(i)].width = min(60, max(10, max(len(str(d.get(c) or "")) for d in flat[:200]) + 2 if flat else 12))
        sh.freeze_panes = "A2"
        buf = io.BytesIO(); wb.save(buf)
        return buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    raise ValueError(f"format must be csv, geojson, kml or xlsx (not {fmt})")


# ------------------------------------------------------------------ the fact memo --
# The developer presentation mode's memo (present.py): the same facts, sources and tiers as the acquisition memo,
# with no score, verdict, rank, tile, buyer fit or success probability, and no oil, gas or mineral subject. It
# reads the site payload through present.scrub, so a field the presentation leaves out cannot reach it, and it
# adds the evidence checklist — development readiness as statuses, never as a number.
# Every line of the page on neither excluded subject has its place here but two (smoke_present.py holds the memo to
# it): `terrain`, a slope measured in another way than the usable acreage screen's, and `incentives`, which reads what a
# program would come to for the target.
FACT_SECTIONS = (
    ("Water", "water", (
        "water_system", "water_district", "pws_sources", "ccn_release", "source_water_protection",
        "sole_source_aquifer", "municipal_setting", "aquifer_exemption", "drillers_reports", "groundwater",
        "groundwater_evidence", "aquifer_condition", "aquifer_geology", "groundwater_planning",
        "desired_future_conditions", "groundwater_pumpage", "usgs_groundwater", "groundwater_model",
        "brackish_evidence", "brackish_band", "brackish_production_zone", "salinity_trend", "recoverable_storage",
        "subsidence", "water_plan", "water_planning_area", "water_use", "entity_pumpage", "water_rights",
        "watermaster")),
    ("Wastewater", "water", ("wastewater_capacity", "outfalls", "general_permits", "tri_releases")),
    ("Flooding, drainage and surface water", "water", (
        "watershed", "highland_lakes", "streams", "wetlands", "gauge", "reservoir", "dams", "unique_sites", "springs",
        "impaired",
        "tmdl_watershed", "flood_history", "nfip_community", "coastal_barrier", "storm_surge", "sea_level",
        "tide_station", "flood_plan", "flash_flood_risk", "low_water_crossings", "water_quality_monitoring",
        "rainfall", "design_storm", "evaporation", "drought")),
    ("Soils, ground and hazards", "development", (
        "floodzones", "flood_map_status", "flood_elevations", "wave_action", "flood_map_changes", "soil", "geology",
        "landcover", "structures", "wildfire", "severe_weather", "hazard_index", "seismicity", "levees", "radon",
        "historic", "aggregate_sites", "air")),
    ("Environmental registries and protected land", "development", (
        "property_line", "environment", "leaking_tanks", "cleanup_programs", "superfund_site", "enforcement",
        "gw_contamination", "protected", "habitat")),
    ("Access and transportation", "transportation", (
        "road", "highway", "evacuation", "traffic", "bridges", "crossings", "rail", "airport", "aviation")),
    ("Market, taxes and the area", "commercial", (
        "housing_market", "tax", "city", "zoning", "schools", "services", "growth", "project", "deeds",
        "agriculture", "cropland", "incentive_geography")),
    ("Power", "power", ("utilities", "power", "fiber")))
CHECK_CLS = {"documented": "fact", "needs confirmation": "conf", "missing": "pen", "not applicable": "est"}


def _fact_lines(site: dict, comp: str, keys: tuple) -> str:
    sec = (site.get("sections") or {}).get(comp) or {}
    ls = {**(site.get("lines") or {}), **(sec.get("lines") or {})}
    rows = [(k, ls[k]) for k in keys if ls.get(k)]
    return ("<table>" + "".join(f"<tr><th>{_esc(k.replace('_', ' '))}</th><td>{_esc(v)}</td></tr>" for k, v in rows) + "</table>") if rows else ""


def _fact_tiered(sec: dict) -> str:
    items = ([("fact", "Verified fact", f) for f in sec.get("facts") or []] + [("est", "Acre estimate", f) for f in sec.get("estimates") or []]
             + [("conf", "Requires confirmation", f) for f in sec.get("confirm") or []] + [("pen", "Constraint noted", f) for f in sec.get("penalties") or []])
    return ("<ul>" + "".join(f'<li><span class="tier {k}">{lab}</span>{_esc(t)}</li>' for k, lab, t in items) + "</ul>") if items else ""


def checklist_html(items: list) -> str:
    rows = "".join(f"<tr><th>{_esc(x['item'])}</th><td><span class='tier {CHECK_CLS.get(x['status'], 'est')}'>{_esc(x['status'])}</span></td>"
                   f"<td>{_esc(x['evidence'])}</td><td>{_esc(x['authority'])}</td><td>{_esc(x['next'])}</td></tr>" for x in items)
    return ("<table><tr><th>Item</th><th>Status</th><th>What the record shows</th><th>Who answers</th><th>Next step</th></tr>" + rows + "</table>"
            "<p class=mute>Statuses, not a score: documented means a public record or measurement is on file; needs confirmation means the "
            "answer belongs to the authority named; missing means nothing is held yet.</p>")


def _records_html(site: dict) -> str:
    """Where the county's clerk real-property records stand for this tract (presentation memo)."""
    r = site.get("records") or {}
    if not r:
        return ""
    return (f"<p>{_esc(r.get('line') or '')}</p><p class=mute>Official Public Records hold the deeds, easements, plats, restrictions, "
            "liens and releases recorded against land. Until the county's records are acquired and linked, the access, utility, "
            "restriction and lien questions in this memo stay open for the title company.</p>")


def _scenario_html(site: dict) -> str:
    """The preliminary scenario yield as the tract page shows it: the acreage walk, each rule path, the conditions."""
    lot = site.get("lot_scenarios") or {}
    if not lot or not lot.get("walk"):
        return ""
    def fig(w):
        if w.get("pct") is not None:
            return f"{w['pct']:,.1f}%"
        return "—" if w.get("acres") is None else f"{w['acres']:,.1f}"
    walk = "".join(f"<tr><th>{_esc(w['step'])}</th><td class=n>{fig(w)}{(' · ' + format(w['pieces'], ',') + ' pieces') if w.get('pieces') else ''}</td>"
                   f"<td class=mute>{_esc(w.get('basis') or '')}</td></tr>" for w in lot["walk"])
    out = [f"<p><span class='tier est'>{_esc(lot.get('label') or 'Preliminary scenario yield')}</span> {_esc(lot.get('caveat') or '')}</p>",
           f"<table>{walk}</table>"]
    if lot.get("held"):
        out.append(f"<p><b>Lot counts held back:</b> {_esc(lot.get('held_why') or '')}.</p>")
    else:
        for p in lot.get("paths") or []:
            head = (f"<h3>{_esc(p['path'])} — minimum lot {p['min_lot_acres']:g} ac{' ' + _esc(p['measured']) if p.get('measured') else ''}"
                    + (f"; lots no more than the acreage ÷ {p['density_divisor']:g}" if p.get("density_divisor") else "") + "</h3>")
            said = p.get("passage") or (f"The rule's wording is not quoted on file: read it at {p['source']}" if p.get("source") else "")
            body = ("".join(f"<p>{_esc(x)}</p>" for x in p.get("says") or [])
                    + f"<p class=mute>{_esc(said)}{(' (read ' + _esc(p['as_of']) + ')') if p.get('as_of') else ''}</p>")
            if p.get("computed") and p.get("products"):
                rows = "".join(f"<tr><td>{x['lot_acres']:g} ac</td><td class=n>{x['lots']:,}</td><td class=n>{x['street_row_acres']:,.1f}</td><td class=n>{x['street_centreline_lf']:,}</td>"
                               f"<td class=mute>{'capped by the rule' if x.get('cap_binds') else ''}</td></tr>" for x in p["products"])
                body += (f"<table><tr><th>Lot</th><th>Lots</th><th>Street ROW ac</th><th>Street ft</th><th></th></tr>{rows}</table>"
                         + "".join(f"<p class=mute>{_esc(b)}.</p>" for b in p.get("below_minimum") or [])
                         + f"<p>Holds only if: {_esc(p.get('why') or '')}.</p>")
            else:
                body += f"<p><span class='tier conf'>Not computed</span> {_esc(p.get('why') or '')}.</p>"
            out.append(head + body)
    out.append(f"<p class=mute>{_esc(lot.get('street_rule') or '')}; a {lot.get('row_width_ft') or 60:g}-ft right-of-way.</p>")
    cond = lot.get("conditions") or []
    if cond:
        out.append("<h3>Conditions every count carries</h3><ul>" + "".join(f"<li><b>{_esc(c['item'])}</b> ({_esc(c['status'])}): {_esc(c['evidence'])}</li>" for c in cond) + "</ul>")
    return "".join(out)


def _lens_html(lz: dict) -> str:
    """The oilfield presentation's lens (oilfieldlens.py): each part's facts with their reach and read dates, an absence
    said as one, and what each part does not hold yet."""
    def read(f):
        return "" if not f.get("read") else f["read"] if f["read"] == f.get("read_last") else f"{f['read']} to {f['read_last']}"
    out = []
    for p in lz.get("parts") or []:
        rows = "".join(f"<tr><th>{_esc(f['row'].replace('_', ' '))}</th><td>{_esc(f['reach'])}</td>"
                       + (f"<td>{_esc(f['text'])}</td>" if f.get("text") else f"<td class=mute>Nothing on record — {_esc(f.get('silence') or '')}</td>")
                       + f"<td class=mute>{_esc(read(f))}</td></tr>" for f in p.get("facts") or [])
        out.append(f"<h3>{_esc(p['title'])} — {_esc(p['about'])}</h3><table><tr><th>Row</th><th>Reach</th><th>On record</th><th>Read</th></tr>{rows}</table>"
                   + "".join(f"<p class=mute>{_esc(n)}</p>" for n in p.get("not_held") or []))
    return "".join(out) + f"<p class=mute>These are {_esc(lz.get('is_not') or '')}.</p>"


def _screened(html: str) -> str:
    """The cautious screen's result named as the presentation names it: screened acreage, not ground declared developable."""
    return html.replace("net developable", "screened").replace("Net developable", "Screened")


def _measured_outline(site: dict):
    """The outline's acreage as Acre AI measured it (the lot card's acreage walk), or None where it was not measured."""
    walk = (site.get("lot_scenarios") or {}).get("walk") or []
    return next((w.get("acres") for w in walk if str(w.get("step") or "").startswith("Mapped outline") and w.get("acres")), None)


def facts_html(site: dict, ws: dict, author: str | None = None, project: dict | None = None) -> str:
    import present
    raw = site
    site = present.scrub_dict(site)
    o = site.get("overview") or {}
    county, apn = site.get("county") or "", site.get("apn") or ""
    city, etj = present._named(o.get("in_city")), present._named(o.get("etj_of"))
    juris = f"inside the city limits of {city}" if city else f"in the ETJ of {etj}" if etj else "unincorporated"
    parts = [f"<!doctype html><html lang=en><head><meta charset=utf-8><title>Acre property facts — {_esc(county)} County {_esc(apn)}</title><style>{CSS}</style></head><body><div class=page>",
             f"<div class=head><div><div class=brand>ACRE AI · PROPERTY FACT MEMO</div><h1>{_esc(county)} County, parcel {_esc(apn)}</h1>"
             f"<div class=mute>{_esc(_size(o))} · {_centroid(o)} · {_esc(juris)}</div>"
             + (f"<div class=mute>Project: {_esc(project['name'])}</div>" if project else "") + "</div></div>",
             "<div class=rec>A summary of public records and measurements for one tract, each with its source and tier. It carries no score, rank "
             "or recommendation" + ("" if present.OILFIELD else ", and it leaves oil, gas and mineral subjects out") + ". It is not a survey, a "
             "title examination, an engineering study, an appraisal or an approval, and listing the tract here does not mean it is for sale.</div>",
             "<h2>1 · Identity and acreage</h2><table>"
             f"<tr><th>County</th><td>{_esc(county)} County, Texas</td></tr><tr><th>Parcel</th><td>{_esc(apn)} (appraisal district account)</td></tr>"
             f"<tr><th>Location</th><td>{_centroid(o, ' (centroid)')}</td></tr>"
             f"<tr><th>Acreage</th><td>{_esc(_size(o))}"
             + (f"; district legal {o['legal_acres']:,.1f} ac" if o.get("legal_acres") else "")
             # the outline measured for this memo (the acreage walk's own figure) where there is one: the parcel index's
             # polygon is another drawing, and two "mapped" acreages side by side read as a contradiction
             + (f"; mapped outline (StratMap), measured {_measured_outline(raw):,.1f} ac" if _measured_outline(raw)
                else f"; mapped polygon {o['polygon_acres']:,.1f} ac" if o.get("polygon_acres") else "")
             + (f"; <b>{o['acres_discrepancy_pct']:.0f}% apart — a survey settles which acreage is being bought</b>" if (o.get("acres_discrepancy_pct") or 0) >= 10 else "") + "</td></tr>"
             f"<tr><th>Jurisdiction</th><td>{_esc(juris)} · zoning: {_esc(o.get('zoning') or 'none mapped')}</td></tr>"
             f"<tr><th>Assessed land value</th><td>{_money(o.get('land_value'))} ({_money(o.get('land_value_per_acre'))}/acre) — the appraisal district's assessment, not a price</td></tr></table>",
             _aerial_figure(raw) + _outline_lines(raw) + _changes_html(raw, clean=present.clean_text)]
    # the oilfield presentation opens on the lens, and leaves out the lot arithmetic written for a lot developer
    lens = raw.get("oilfield_lens") if present.OILFIELD else None
    n = 1
    for title, body in (([("The oilfield lens", _lens_html(lens))] if lens else [])
                        + [("The evidence checklist", checklist_html(raw.get("checklist") or present.checklist(raw))),
                           ("County clerk real-property records", _records_html(raw) or "<p class=mute>Not read for this county.</p>"),
                           ("Usable acreage screen", _screened(_geometry_html(site)) or "<p class=mute>Not measured on the outline yet — the site page measures it on its first look.</p>")]
                        + ([] if present.OILFIELD else
                           [("Preliminary scenario yield", _scenario_html(raw) or "<p class=mute>No lot arithmetic for this tract.</p>")])):
        n += 1
        parts.append(f"<h2>{n} · {title}</h2>{body}")
    for title, comp, keys in FACT_SECTIONS:
        sec = (site.get("sections") or {}).get(comp) or {}
        body = (_fact_tiered(sec) if keys == FACT_SECTIONS[0][2] or comp in ("transportation", "power") else "") + _fact_lines(site, comp, keys)
        if title == "Wastewater":
            sw = present._named(o.get("sewer_ccn"))
            body = (f"<p>Sewer service area (PUC CCN): {_esc(_ccn(sw))} — a service area is not a commitment to "
                    "serve.</p>" if sw else
                    "<p>No certificated sewer service area at the tract — on-site systems or a permitted plant would be the path.</p>") + body
        if title == "Power":
            body = (f"<p>Electric utility: {_esc(o.get('electric_service') or o.get('electric_utility') or '—')}. "
                    f"Nearest transmission line {_mi(o.get('grid_hv_m'))}"
                    + (f" ({o['grid_hv_kv']:,.0f} kV)" if o.get("grid_hv_kv") else "") + f"; substation {_mi(o.get('substation_m'))}; fiber {_mi(o.get('fiber_m'))}. "
                    "Nearby transmission is not distribution service to lots.</p>") + body
        if body:
            n += 1
            parts.append(f"<h2>{n} · {title}</h2>{body}")
    gates = site.get("gates") or {}
    gate_rows = "".join(f"<tr><td>{_esc(g['rule'])}</td><td>{_esc(g['value'])}</td><td>{_esc(g.get('status') or '—')}</td><td>{_esc(g.get('as_of') or '—')}</td></tr>"
                        for g in raw.get("rule_rows") or present.rule_rows(gates, raw.get("lot_rules")))
    unlisted = present.left_out([v for v in raw.get("verifications") or [] if v.get("status") != "withdrawn"])
    # The entitlement timeline is left out of the fact memo: its steps are written for a large electrical load (an
    # interconnection study, a substation), which a lot developer does not carry; on a subdivision it reads as a forecast it is not.
    for title, body in (("County rules and recorded restrictions",
                         (f"<p>{gates['n']} cited rule items for {_esc(county)} County; {gates.get('unverified', 0)} not yet verified.</p><table><tr><th>Rule</th><th>Value</th><th>Status</th><th>As of</th></tr>{gate_rows}</table>"
                          if gates.get("n") else "<p class=mute>No county rule set on file.</p>") + _encumbrances_html(site)),
                        ("Values and taxes", _values_html(site) or "<p class=mute>No value records on file.</p>"),
                        ("Requests, research and documents",
                         (_verifications_html(site, unlisted) + _research_html(site) + _dataroom_html(site))
                         or "<p class=mute>No request, research item or document on file.</p>"),
                        ("Outstanding diligence", "<ol>" + "".join(f"<li>{_esc(p)}</li>" for p in site.get("diligence") or []) + "</ol>"),
                        ("Next actions", "<ol>" + "".join(f"<li>{_esc(p)}</li>" for p in site.get("next_actions") or []) + "</ol>"),
                        ("Evidence register", _evidence_html(site))):
        n += 1
        parts.append(f"<h2>{n} · {title}</h2>{body}")
    parts.append(f"<div class=foot>Generated {texasday.minute()} by Acre AI for {_esc(ws.get('name'))}" + (f" · prepared by {_esc(author)}" if author else "")
                 + (f"<br>{_esc(kept)}" if (kept := _kept_back(raw)) else "")
                 + "<br>Facts are public records with their source and date; estimates are Acre's reading and say so; items marked confirmation need the "
                 "named authority's answer. A service area is not service, a mapped road is not legal access, a FEMA map is not a drainage study, and an "
                 "empty registry is not a clearance. Distances are straight-line unless a drive time is stated. "
                 + ("The oilfield lens gives facts on record with their dates and reach: not water available, a permit or a buyer.</div>" if present.OILFIELD
                    else "Oil, gas and mineral subjects are outside this memo.</div>"))
    parts.append("</div></body></html>")
    return "".join(parts)


def facts_markdown(site: dict, ws: dict) -> str:
    import present
    raw = site
    site = present.scrub_dict(site)
    o = site.get("overview") or {}
    out = [f"# {site.get('county')} County, parcel {site.get('apn')} — property facts", "",
           f"{_size(o)} · {_centroid(o)}", "",
           "No score, rank or recommendation" + ("" if present.OILFIELD else "; oil, gas and mineral subjects are outside this memo")
           + ". Not a survey, title examination, engineering study or approval.", ""]
    if present.OILFIELD and raw.get("oilfield_lens"):          # the oilfield presentation opens on the lens
        import oilfieldlens
        out += ["## The oilfield lens", ""] + oilfieldlens.text_lines(raw["oilfield_lens"]) + [""]
    out += ["## Evidence checklist", "", "| Item | Status | What the record shows | Who answers | Next step |", "|---|---|---|---|---|"]
    out += [f"| {x['item']} | {x['status']} | {x['evidence']} | {x['authority']} | {x['next']} |" for x in (raw.get("checklist") or present.checklist(raw))]
    rs = raw.get("records") or {}
    if rs:
        out += ["", "## County clerk real-property records", "", rs.get("line") or ""]
    lot = {} if present.OILFIELD else raw.get("lot_scenarios") or {}     # the lot arithmetic is written for a lot developer
    if lot.get("walk"):
        out += ["", f"## {lot.get('label') or 'Preliminary scenario yield'}", "", lot.get("caveat") or "", ""]
        out += [f"- {w['step']}: " + (f"{w['pct']:,.1f}%" if w.get("pct") is not None else ("—" if w.get("acres") is None else f"{w['acres']:,.1f} acres"))
                + (f" ({w['pieces']:,} pieces)" if w.get("pieces") else "") + f" — {w.get('basis') or ''}" for w in lot["walk"]]
        if lot.get("held"):
            out += ["", f"Lot counts held back: {lot.get('held_why') or ''}."]
        for p in [] if lot.get("held") else lot.get("paths") or []:
            out += ["", f"### {p['path']} — minimum lot {p['min_lot_acres']:g} ac{' ' + p['measured'] if p.get('measured') else ''}"
                    + (f"; lots no more than the acreage ÷ {p['density_divisor']:g}" if p.get("density_divisor") else ""), ""]
            for x in p.get("says") or []:
                out += [x, ""]
            if p.get("passage"):
                out += [f"> {p['passage']}", ""]
            elif p.get("source"):
                out += [f"The rule's wording is not quoted on file: read it at {p['source']}", ""]
            if p.get("computed") and p.get("products"):
                out += ["| Lot | Lots | Street ROW ac | Street ft |", "|---|---|---|---|"]
                out += [f"| {x['lot_acres']:g} ac | {x['lots']:,}{' (capped by the rule)' if x.get('cap_binds') else ''} | {x['street_row_acres']:,.1f} | {x['street_centreline_lf']:,} |" for x in p["products"]]
                out += [f"", f"Holds only if: {p.get('why') or ''}."]
            else:
                out += [f"Not computed: {p.get('why') or ''}."]
        if lot.get("conditions"):
            out += ["", "Conditions every count carries:", ""] + [f"- **{c['item']}** ({c['status']}): {c['evidence']}" for c in lot["conditions"]]
    for title, comp, keys in FACT_SECTIONS:
        sec = (site.get("sections") or {}).get(comp) or {}
        ls = {**(site.get("lines") or {}), **(sec.get("lines") or {})}
        rows = [(k, ls[k]) for k in keys if ls.get(k)]
        if rows:
            out += ["", f"## {title}", ""] + [f"- **{k.replace('_', ' ')}**: {v}" for k, v in rows]
    papers = (site.get("dataroom") or {}).get("lines") or []
    if papers:
        out += ["", "## Documents on file", ""] + [f"- {x}" for x in papers]
    out += ["", "## Outstanding diligence", ""] + [f"1. {p}" for p in site.get("diligence") or []]
    out += ["", f"_Generated {texasday.minute()} by Acre AI for {ws.get('name')}."
            + (f" {kept}" if (kept := _kept_back(raw)) else "") + "_"]
    return "\n".join(out) + "\n"
