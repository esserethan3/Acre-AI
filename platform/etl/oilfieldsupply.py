"""Oilfield supply wells around a tract — the `oilfield_supply_wells` site line, read at render time.

    reports     TWDB drillers' reports filed for Rig Supply and Fracking Supply within 1, 2 and 5 mi
                (data/water/oilfield_supply_wells.json.gz, build_oilfield_supply_wells.py): how many, of which use, in
                which years, how deep, how many carry a plugging report, and — joined by tracking number to the SDR
                technical store (sdrwell.record) — the depth to water the driller recorded and the yield figures with
                the kind of test behind each; then the county's total
    registers   the wells the districts' own registers list under an oilfield use in the county, by the district's own
                word for the use (the store's meta.registers; counts only, no row, id or owner), and apart from them the
                rows a district flags Confidential under an oilfield use (Middle Pecos), counted and never carried
    export      what the parcel's groundwater district charges on water taken out of it: the published fee schedule's
                rate where one is held (districtfees.export_rates), else what the district's own rules say
                (data/water/district_fees.json, charged_on EXPORT_OR_TRANSPORT or BOTH_APPEAR). Water sold for a frac
                job usually leaves the tract and often the district, so the export charge, not the production rate,
                is the one that reaches it. Where the same rules state a production fee and charge the export fee
                on top of it (Lost Pines GCD), the line says so
    production  not on this line: production_clause() is for the groundwater line (sitelines.groundwater_line), the
                production fee a district's own rules state, as a person read it, said there wherever the district's
                schedule is not held or does not speak of production
    own rules   what the district's own rules say about oilfield water — the rig-supply exemption, frac and production
                water, registration, metering, export and short-term permits, each with its rule number
                (districtoilfield.py over the hand-encoded oilfield: blocks in district_rules.yaml); SILENT is not NO

WHY A LINE OF ITS OWN. Rig Supply and Fracking Supply sit inside the supply uses the wells pass and the water desk count
(TwdbWellConnector.SUPPLY_USES, waterdesk.SUPPLY_USES), pooled with domestic, irrigation and stock, so no line said
"oilfield" — while TWDB holds about 41,000 such reports. SUPPLY_USES stays as it is: changing it would change the value
stamped in every county already run. This answers the oilfield question beside it.

WHAT NONE OF IT IS. A driller's report says someone drilled for that use on that date: not a well producing today, a
sale, a contract, or water available to the parcel. A yield on a report is what that hole gave during that test, and
most of these tests are not pumping tests. A rule's charge is a rule and a schedule's rate a rate, never a bill. The
digitised record effectively begins in 2000, so no report is not no well. Nothing is stamped and nothing feeds a score.
"""
from __future__ import annotations

import functools
import json
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import districtfees                                                        # noqa: E402
import districtoilfield                                                    # noqa: E402
import gcdnames                                                            # noqa: E402
import packedrows                                                          # noqa: E402
import sdrwell                                                             # noqa: E402
from pointgrid import MILE_M, Points, grid, rows_within                    # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "oilfield_supply_wells.json.gz")
RULES = os.path.join(ROOT, "data", "water", "district_fees.json")
RADIUS_M = 5 * MILE_M
USE_WORD = {"rig": "rig supply", "frac": "fracking supply"}
# the nearest reports joined to the SDR technical store; past this many the answer is a county's, not a neighbourhood's
JOIN_CAP = 500
# yield forms that state one figure (a range is a band and is counted, not put in the median)
ONE_FIGURE = ("number", "approximate", "at least", "reported zero")
TEST_WORD = {"Pump": ("pumping test", "pumping tests"), "Estimated": ("estimated",) * 2, "Jetted": ("jetted",) * 2,
             "Bailer": ("bailed",) * 2, "Other": ("other test", "other tests"), "Unknown": ("of an unrecorded kind",) * 2}
_ON = {"EXPORT_OR_TRANSPORT": "on water transported out of the district",
       "BOTH_APPEAR": "where the passage carries both production and export language and does not separate them"}
_VERB = {"ADOPTED_IN_RULES": "charge", "DISCRETIONARY_RATE_IN_RULES": "print", "CEILING_ONLY": "cap a fee at"}


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, the located reports as Points, their grid); ({}, [], {}) without the store."""
    if not os.path.exists(PATH):
        return {}, [], {}
    d = packedrows.load(PATH, "wells", at=("lat", "lon"), plain=True,
                        fields=("tn", "use", "lat", "lon", "county", "completed", "depth_ft", "plugged"))
    wells = Points.of(d.get("wells") or [])
    rows = Points(wells.lats, wells.lons, lambda i: dict(wells[i], plugged=bool(wells[i]["plugged"])))
    return d.get("meta") or {}, rows, grid(rows)


@functools.lru_cache(maxsize=1)
def _rules() -> dict:
    if not os.path.exists(RULES):
        return {}
    with open(RULES, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()
    _rules.cache_clear()


def meta() -> dict:
    return _load()[0]


def _county(c) -> str | None:
    s = re.sub(r"(?i)\s+county$", "", str(c or "").strip())
    return s if s and s.upper() != "NONE" else None


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


def _n(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 10 or float(v).is_integer() else f"{v:,.1f}"


# ------------------------------------------------------------------------------------------------------ reports

def nearby(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """What the reports within the radius say; None without the store or a usable point."""
    m, rows, g = _load()
    if not rows:
        return None
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    near = rows_within(rows, g, lat, lon, radius_m)
    by_use: dict = {}
    years: dict = {}
    for w, _d in near:
        by_use[w["use"]] = by_use.get(w["use"], 0) + 1
        if w.get("completed"):
            y = int(w["completed"][:4])
            years[y] = years.get(y, 0) + 1
    try:
        read = int(str(m.get("retrieved"))[:4])
    except ValueError:
        read = None
    depths = [w["depth_ft"] for w, _d in near if w.get("depth_ft")]
    levels, gpm, kinds, joined, ranges = [], [], {}, 0, 0
    for rec in sdrwell.records((w.get("county"), w["tn"]) for w, _d in near[:JOIN_CAP]):
        if not rec:
            continue
        joined += 1
        lv = sorted((r for r in rec.get("levels") or [] if isinstance(r.get("ft"), (int, float))), key=lambda r: r.get("date") or "")
        if lv:
            levels.append(lv[-1]["ft"])
        for t in rec.get("tests") or []:
            k = t.get("type") or "Unknown"
            kinds[k] = kinds.get(k, 0) + 1
            if t.get("form") in ONE_FIGURE and isinstance(t.get("gpm"), (int, float)):
                gpm.append(float(t["gpm"]))
            elif t.get("form") == "range":
                ranges += 1
    top = max(years.values()) if years else 0
    peak = (sorted(y for y, n in years.items() if n == top), top) if years else None      # ([years tied at the top], count)
    return {"searched_m": radius_m, "n": len(near), "by_use": by_use,
            "within_1mi": sum(1 for _w, d in near if d < MILE_M), "within_2mi": sum(1 for _w, d in near if d < 2 * MILE_M),
            "first_year": min(years) if years else None, "last_year": max(years) if years else None,
            "peak": peak, "read_year": read,
            "last_ten": sum(n for y, n in years.items() if read and y > read - 10) if read else None,
            "median_depth_ft": statistics.median(depths) if depths else None,
            "plugged": sum(1 for w, _d in near if w.get("plugged")),
            "joined": joined, "joined_of": min(len(near), JOIN_CAP),
            "levels": len(levels), "median_level_ft": statistics.median(levels) if levels else None,
            "tests": sum(kinds.values()), "test_kinds": kinds, "ranges": ranges,
            "median_gpm": statistics.median(gpm) if gpm else None,
            "nearest": {"report": near[0][0], "m": round(near[0][1], 1)} if near else None}


def _ckey(name) -> str:
    """The builder's county key (build_oilfield_supply_wells.county_key): letters only, so "De Witt" is "DeWitt"."""
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def _by_county(field: str, county) -> dict:
    c = _county(county)
    if not c:
        return {}
    table = meta().get(field) or {}
    hit = table.get(c)
    if hit is None:
        k = _ckey(c)
        hit = next((v for n, v in table.items() if _ckey(n) == k), None)
    return dict(hit or {})


def county_total(county) -> dict:
    """{"rig": n, "frac": n} — every report the store holds that names the county."""
    return _by_county("by_county", county)


def registers(county) -> dict:
    """{district: {"rig"/"frac"/"oil and gas": n, "labels": {the district's word: n}, "register_wells": n}}."""
    return _by_county("registers", county)


# ------------------------------------------------------------------------------------------------ export charge

def _money(s) -> str:
    """'$0.025) per thousand (1000) gallons' → '$0.025 per thousand gallons': the rule's own words, with the
    parenthesised numerals a statute repeats taken out."""
    t = re.sub(r"\s*\(\s*1,?000\s*\)", "", str(s))
    t = re.sub(r"(\d)\)", r"\1", t)
    return " ".join(t.split())


def rules_export(district) -> dict | None:
    """The district's own rules where the figure they carry is charged on export or sits beside both production and
    export language: {"district", "finding", "charged_on", "figures", "meaning", "source_url"}, or None. Penalty
    passages are never read; a passage worded as a cap is read only where the finding itself is CEILING_ONLY."""
    d = _rules()
    ds = d.get("districts") or {}
    name = gcdnames.match(district, ds)
    rec = ds.get(name) if name else None
    hand = (rec or {}).get("export_read_by_hand") or {}
    if hand.get("figures") and hand.get("finding"):
        # read by hand where the record's own finding is about production and the rule prints an export figure too
        return {"district": name, "finding": hand["finding"], "charged_on": "EXPORT_OR_TRANSPORT",
                "figures": list(hand["figures"]), "on_top_of_production": bool(hand.get("on_top_of_production")),
                "meaning": ((d.get("meta") or {}).get("finding_meanings") or {}).get(hand["finding"]) or "",
                "source_url": (rec or {}).get("source_url")}
    if not rec or rec.get("charged_on") not in _ON:
        return None
    figs = []
    for p in rec.get("passages") or []:
        if p.get("penalty_words"):
            continue
        if p.get("ceiling_words") and rec.get("finding") != "CEILING_ONLY":
            continue
        figs += [_money(x) for x in p.get("money") or []]
    return {"district": name, "finding": rec.get("finding"), "charged_on": rec.get("charged_on"),
            "figures": list(dict.fromkeys(figs)),
            "meaning": ((d.get("meta") or {}).get("finding_meanings") or {}).get(rec.get("finding")) or "",
            "source_url": rec.get("source_url")}


def rules_production(district) -> dict | None:
    """The production fee the district's own rules state, as a person read it: {"district", "figures", "basis",
    "caveat", "rule", "source_url"}, or None.

    Only where the store says the rules settle a production rate (settles_a_production_rate) and holds a person's
    reading of which figures are that fee (hand_read_findings, `production`). A rulebook prints its export fee, an
    agricultural rate and the amounts for settling a violation beside the production fee, and a rule can let its
    figure rise each year: a pattern tells none of that, so no figure is taken from a record's passages here."""
    d = _rules()
    ds = d.get("districts") or {}
    name = gcdnames.match(district, ds)
    rec = ds.get(name) if name else None
    if not rec or not rec.get("settles_a_production_rate"):
        return None
    hand = (((d.get("meta") or {}).get("hand_read_findings") or {}).get(name) or {}).get("production") or {}
    if not hand.get("figures"):
        return None
    return {"district": name, "figures": list(hand["figures"]), "basis": hand.get("basis") or "",
            "caveat": hand.get("caveat") or "", "rule": hand.get("rule") or "", "source_url": rec.get("source_url")}


def production_clause(district) -> str:
    """One sentence on the production fee the district's own rules state, or ''. A fee schedule is the later
    document: the groundwater line says this only where it holds none for the district that speaks of production."""
    r = rules_production(district)
    if not r:
        return ""
    return (f"{r['district']}'s rules state a production fee of {', '.join(r['figures'])}"
            + (f", {r['basis']}" if r["basis"] else "") + (f" ({r['rule']})" if r["rule"] else "")
            + (f"; {r['caveat']}" if r["caveat"] else "")
            + " — a rule, not a bill: what a well owes depends on its permit and its exemptions")


def export_clause(district) -> str:
    """One sentence on what the district charges on water leaving it, or ''."""
    s = districtfees.export_rates(district)
    if s:
        on = ("on water taken out of the district" if s["basis"] == "EXPORT_OR_TRANSPORT"
              else "on production and on export, which the passage does not separate")
        when, figs = s["when"].lstrip(", ").strip(), ", ".join(s["figures"])
        return (f"{s['district']}'s published fee schedule ({when}) charges {figs} {on}{s.get('since') or ''} — "
                "the figures as the schedule prints them; a rate, not a bill")
    r = rules_export(district)
    if not r:
        return ""
    on = _ON[r["charged_on"]]
    if r["finding"] == "FEE_ADDRESSED_AMOUNT_UNCLASSIFIED" or not r["figures"]:
        return (f"{r['district']}'s rules carry a fee figure {on} that is read as neither a rate nor a cap here — "
                "read the rule before quoting it")
    verb = _VERB.get(r["finding"], "carry")
    # an export fee the rules charge in addition to the production fee they state: the two are paid together
    prod = rules_production(district) if r.get("on_top_of_production") else None
    top = f", on top of the production fee of {prod['figures'][0]}" if prod else ""
    return (f"{r['district']}'s rules {verb} {', '.join(r['figures'])} {on}{top} — {r['meaning']}"
            + ("" if r["finding"] == "CEILING_ONLY" else "; a rule, not a bill"))


# --------------------------------------------------------------------------------------------------------- line

def _most(peak) -> str:
    """', most in 2014 (57)' / ', most in 2013 and 2014 (5 each)' from ([years tied at the top], count); '' where no year
    stands out: one report a year at most (Yoakum's two, 2008 and 2014, are not "most in 2014"), or more than three tied."""
    if not peak or peak[1] < 2 or len(peak[0]) > 3:
        return ""
    ys, n = peak
    said = str(ys[0]) if len(ys) == 1 else ", ".join(map(str, ys[:-1])) + f" and {ys[-1]}"
    return f", most in {said} ({n:,}{' each' if len(ys) > 1 else ''})"

def clause(lat, lon, county=None, district=None) -> str | None:
    """The oilfield_supply_wells sentence, or None where nothing oilfield is held for the place: no report within
    5 mi, none naming the county, and no district register listing an oilfield use there."""
    m = meta()
    if not m:
        return None
    cty = _county(county)
    s = nearby(lat, lon) if lat is not None and lon is not None else None
    tot = county_total(cty)
    regs = registers(cty)
    if not (s and s["n"]) and not tot and not regs:
        return None
    where = f" of the centroid{' in ' + cty + ' County' if cty else ''}"
    bits = []
    if s and s["n"]:
        uses = ", ".join(f"{USE_WORD[u]} {s['by_use'][u]:,}" for u in ("rig", "frac") if s["by_use"].get(u))
        ring = (f"{s['within_1mi']:,} within 1 mi, {s['within_2mi']:,} within 2 mi" if s["within_1mi"]
                else f"none within 1 mi, {s['within_2mi']:,} within 2 mi" if s["within_2mi"] else "none within 2 mi")
        w0, m0 = s["nearest"]["report"], s["nearest"]["m"]
        b = (f"{s['n']:,} driller's report{'s' if s['n'] != 1 else ''} filed for oilfield water within 5 mi{where} ({uses}; {ring}; "
             f"nearest {_dist(m0)}, {USE_WORD[w0['use']]}" + (f", completed {w0['completed']}" if w0.get("completed") else "") + ")")
        if s["first_year"]:
            b += (f", completed {s['first_year']}" if s["first_year"] == s["last_year"] else f", completed {s['first_year']}–{s['last_year']}")
            if s["first_year"] != s["last_year"]:
                b += _most(s["peak"])
            if s["last_ten"] is not None:
                b += f", {s['last_ten']:,}" if s["last_ten"] else ", none"
                b += f" in the ten years to {s['read_year']}"
        if s["median_depth_ft"]:
            b += f"; median borehole {_n(s['median_depth_ft'])} ft"
        if s["plugged"]:
            b += f"; {s['plugged']:,} carr{'ies' if s['plugged'] == 1 else 'y'} a plugging report"
        bits.append(b)
        tech = []
        if s["levels"]:
            tech.append(f"a depth to water recorded while drilling on {s['levels']:,} (median {_n(s['median_level_ft'])} ft — "
                        "taken as each well was made, not today's level)")
        if s["tests"]:
            kinds = ", ".join(f"{n:,} {TEST_WORD.get(k, (k.lower(),) * 2)[n != 1]}"
                              for k, n in sorted(s["test_kinds"].items(), key=lambda kv: (-kv[1], kv[0])))
            pumped = s["test_kinds"].get("Pump", 0)
            tech.append(f"{s['tests']:,} yield figure{'s' if s['tests'] != 1 else ''} ({kinds})"
                        + (f", median {_n(s['median_gpm'])} gpm over the figures stated as one number" if s["median_gpm"] is not None else "")
                        + (f", {s['ranges']:,} given as a band" if s["ranges"] else "")
                        + " — what each hole gave during its test, never a sustained rate"
                        + ("; most were not pumping tests" if 2 * pumped < s["tests"] else ""))
        if tech:
            held = (f"{s['joined']:,} of them" if s["n"] <= JOIN_CAP else f"{s['joined']:,} of the nearest {s['joined_of']:,}")
            # The technical tables are a download of their own, read on their own date (sdr_tech.json's built), which can
            # trail the reports: the re-read of 2026-10-30 found reports at Stanton and Reagan newer than the tables.
            read = (sdrwell.meta() or {}).get("built")
            bits.append(f"the SDR technical tables{' (read ' + read + ')' if read else ''} hold {held}: " + "; ".join(tech))
    elif s is not None:
        bits.append(f"no driller's report filed for rig or fracking supply within 5 mi{where}")
    if tot:
        bits.append(f"{cty} County holds {sum(tot.values()):,} such report{'s' if sum(tot.values()) != 1 else ''} in all ("
                    + ", ".join(f"{USE_WORD[u]} {tot[u]:,}" for u in ("rig", "frac") if tot.get(u)) + ")")
    if regs:
        parts = []
        for dist, v in sorted(regs.items()):
            labels = ", ".join(f"{k} {n:,}" for k, n in sorted((v.get("labels") or {}).items(), key=lambda kv: (-kv[1], kv[0])))
            conf = ", ".join(f"{k} {n:,}" for k, n in sorted((v.get("confidential") or {}).items(), key=lambda kv: (-kv[1], kv[0])))
            if labels:
                nreg = v.get("register_wells", 0)
                parts.append(f"{dist} — {labels} of {nreg:,} registered well{'' if nreg == 1 else 's'}"
                             + (f", and among the rows it flags Confidential, counted and not carried, {conf}" if conf else ""))
            elif conf:
                parts.append(f"{dist} — among the rows it flags Confidential, counted and not carried, {conf}")
        bits.append(f"the districts' own registers list oilfield uses in {cty} County: " + "; ".join(parts)
                    + " (the district's own words, counted; no row is carried)")
    exp = export_clause(district)
    if exp:
        bits.append(exp)
    own = districtoilfield.clause(district)
    if own:
        bits.append(own)
    return ("oilfield supply wells: " + "; ".join(bits)
            + f" (TWDB Submitted Drillers' Reports, ProposedUse Rig Supply and Fracking Supply, read {m.get('retrieved') or 'undated'}) — "
            "a driller's report says someone drilled for that use on that date: not a well producing today, a sale, a contract, "
            "or water available to this parcel; the digitised record effectively begins in 2000")
