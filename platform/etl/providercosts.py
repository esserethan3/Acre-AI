"""What a provider publishes that it charges, read at render time from
data/water/provider_costs.json (build_provider_costs.py) and said on the
water-system line (by PWS id), the utilities line (by CCN number) and the
groundwater line (by district name).

Only a figure whose quote the builder found in its source is ever printed;
each is printed with its class, meter, side of the city limits, tier and
effective date, in the unit the source states, and nothing is added
across kinds — a monthly availability charge, a per-thousand-gallon
volume charge and a one-time impact fee are different money. A published
tariff is what the provider charges a customer it has agreed to serve; it
is not a will-serve, not capacity, and not the cost of extending a main,
and the clause says so every time.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "provider_costs.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "providers": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()
    _index.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


@functools.lru_cache(maxsize=1)
def _index() -> dict:
    """{("pws", id) | ("ccn", no) | ("district", name): provider key}."""
    idx = {}
    for k, p in (_load().get("providers") or {}).items():
        ids = p.get("identifiers") or {}
        for pid in ids.get("pwsids") or []:
            idx[("pws", str(pid).upper())] = k
        for no in ids.get("ccn_water") or []:
            idx[("ccn", str(no))] = k
        if p.get("district_name"):
            idx[("district", _norm(p["district_name"]))] = k
    return idx


def _norm(s) -> str:
    return " ".join(str(s or "").upper().split())


def provider(key) -> dict | None:
    return (_load().get("providers") or {}).get(key)


def provider_for(kind: str, ident) -> dict | None:
    if ident is None:
        return None
    k = _index().get((kind, _norm(ident) if kind == "district" else str(ident).strip().upper() if kind == "pws" else str(ident).strip()))
    return provider(k) if k else None


def fig(p: dict, key: str) -> dict | None:
    """One VERIFIED figure of a provider by key, or None."""
    for f in p.get("figures") or []:
        if f.get("key") == key and f.get("status") == "VERIFIED":
            return f
    return None


def amt(p: dict, key: str) -> str | None:
    f = fig(p, key)
    return f["amount"] if f else None


def _srcdate(p: dict) -> str:
    dates = {f.get("retrieved") for f in p.get("figures") or [] if f.get("retrieved")}
    return max(dates) if dates else "undated"


def _saws(p: dict) -> str:
    """The SAWS clause, assembled from the verified figures; a figure that
    failed the check drops its fragment rather than printing a number."""
    parts = []
    g58i, g58o, g2i, g2o = amt(p, "water.general.availability.5/8″.inside"), amt(p, "water.general.availability.5/8″.outside"), amt(p, "water.general.availability.2″.inside"), amt(p, "water.general.availability.2″.outside")
    if g2i and g58i:
        parts.append(f"general class (commercial, industrial, apartment) water service availability ${g2i}/month on a 2″ meter inside city limits (${g2o} outside; 5/8″ ${g58i}/${g58o})")
    vb, vt, vbo, vto = amt(p, "water.general.volume.Base.inside"), amt(p, "water.general.volume.>175% of Base.inside"), amt(p, "water.general.volume.Base.outside"), amt(p, "water.general.volume.>175% of Base.outside")
    if vb and vt:
        parts.append(f"general water volume ${vb} per 1,000 gal at base use rising to ${vt} above 175% of base (outside ${vbo}–${vto}; base = the customer's prior-year average)")
    s2i, svi, svo = amt(p, "sewer.general.availability.2″.inside"), amt(p, "sewer.general.volume.inside"), amt(p, "sewer.general.volume.outside")
    if s2i and svi:
        parts.append(f"general sewer availability ${s2i}/month (2″, inside) and ${svi} per 1,000 gal on all use (${svo} outside)")
    r58i, r58o, rv1, rv5 = amt(p, "water.residential.availability.5/8″.inside"), amt(p, "water.residential.availability.5/8″.outside"), amt(p, "water.residential.volume.4,000.inside"), amt(p, "water.residential.volume.Over 20,000.inside")
    if r58i and rv1:
        parts.append(f"residential 5/8″ availability ${r58i} inside/${r58o} outside and ${rv1}–${rv5} per 1,000 gal by block")
    wb, wt = amt(p, "water_supply_fee.general.Base*"), amt(p, "water_supply_fee.general.Over 175% of Base")
    if wb and wt:
        parts.append(f"a water supply fee on all potable use, general class ${wb}–${wt} per 1,000 gal by block (the 2024 schedule)")
    e, tw, ts = amt(p, "eaa_pass_through"), amt(p, "tceq_pass_through.water"), amt(p, "tceq_pass_through.wastewater")
    if e:
        parts.append(f"an Edwards Aquifer Authority permit-fee pass-through of ${e} per 1,000 gal (2026)")
    if tw and ts:
        parts.append(f"TCEQ pass-through ${tw} water and ${ts} wastewater a month")
    ws, fl, lo, mi, hi = amt(p, "impact.water_supply"), amt(p, "impact.water_flow"), amt(p, "impact.water_sysdev.low"), amt(p, "impact.water_sysdev.middle"), amt(p, "impact.water_sysdev.high")
    t58l, t58h, t2l, t2h = amt(p, 'impact.total_water.low.5/8"'), amt(p, 'impact.total_water.high.5/8"'), amt(p, 'impact.total_water.low.2"'), amt(p, 'impact.total_water.high.2"')
    if ws and fl and lo and hi:
        parts.append(f"impact fees on plats recorded on or after 2024-07-01, per EDU: water supply ${ws} + flow ${fl} + system development ${lo}/${mi}/${hi} by elevation"
                     + (f" (a 5/8″ meter is 1 EDU, ${t58l}–${t58h} in total; a 2″ meter is 14 EDU, ${t2l}–${t2h})" if t58l and t2h else ""))
    wtl, wtm, cl, ch = amt(p, "impact.ww_treatment.clouse_leon"), amt(p, "impact.ww_treatment.medio"), amt(p, "impact.ww_collection.lower_medina"), amt(p, "impact.ww_collection.upper")
    if wtl and cl:
        parts.append(f"wastewater impact fees per EDU: treatment ${wtl} (Clouse/Leon Creek) or ${wtm} (Medio Creek) plus collection ${cl}–${ch} by sewershed — the elevation and the sewershed come from SAWS's impact-fee area maps, not from this record")
    sl1s, sl1l, sl2s, sl2l = amt(p, "service_line.¾”.short"), amt(p, "service_line.¾”.long"), amt(p, "service_line.2”.short"), amt(p, "service_line.2”.long")
    if sl1s and sl2l:
        parts.append(f"service-line installation estimates ¾″ ${sl1s} short/${sl1l} long to 2″ ${sl2s}/${sl2l}, billed on time and materials (Utility Service Regulations approved 2024-05-23)")
    pr, pc = amt(p, "prorata.pre2003.residential"), amt(p, "prorata.pre2003.commercial")
    if pr:
        parts.append(f"pro-rata ${pr} residential/${pc} commercial per foot of frontage on mains installed before 2003, and the project's actual cost per foot on later mains")
    return "; ".join(parts)


def money(f: dict) -> str:
    """"$10 per acre-foot per year", "20 cents per 1,000 gallons" — the amount
    in the unit the source states, the currency word dropped once the sign
    carries it, a ceiling said as one."""
    unit = str(f.get("unit") or "")
    lead = "up to " if f.get("is_ceiling") else ""
    if unit.lower().startswith("cents"):
        return f"{lead}{f['amount']} {unit}"
    unit = unit[4:].strip() if unit.upper().startswith("USD ") else ("" if unit.upper() == "USD" else unit)
    return f"{lead}${f['amount']}" + (f" {unit}" if unit else "")


def _district(p: dict) -> str:
    """A district's verified charges, production fees first, then applications, export and transport."""
    figs = [f for f in p.get("figures") or [] if f.get("status") == "VERIFIED"]
    if not figs:
        return ""
    def group(prefix):
        return [f for f in figs if f["key"].startswith(prefix)]
    parts = []
    prod = group("production.") + group("amf.")
    if prod:
        parts.append("; ".join(f"{f.get('component')} {money(f)}" for f in prod))
    apps = group("application.") + group("well_registration")
    if apps:
        parts.append("applications: " + "; ".join(f"{f.get('component')} {money(f)}" for f in apps[:4]))
    ext = group("export") + group("transport")
    if ext:
        parts.append("; ".join(f"{f.get('component')} {money(f)}" for f in ext))
    eff = sorted({f.get("effective") for f in figs if f.get("effective")})
    return "; ".join(parts) + (f" (effective {eff[0]}" + ("" if len(eff) == 1 else "; other figures as dated in the store") + ")" if eff else "")


def _wrap(p: dict, body: str, what: str) -> str:
    if not body:
        return ""
    return (f"; documented charges — {p.get('name')}'s own {what}, read {_srcdate(p)}, every figure checked against the page it was read from: {body}"
            + (f"; rates set by {p['rate_regulated_by']}" if p.get("rate_regulated_by") else "")
            + " — the provider's published charges for a customer it agrees to serve: not a will-serve, not capacity, and not the cost of extending a main to this tract"
            + ("; " + p["extension_policy"] if p.get("extension_policy") else ""))


def pws_clause(pwsid) -> str:
    p = provider_for("pws", pwsid)
    if not p:
        return ""
    body = _saws(p) if p.get("kind", "").startswith("municipally owned") else _district(p)
    return _wrap(p, body, "rate schedules, fee pages and regulations")


def ccn_clause(ccn_no) -> str:
    p = provider_for("ccn", ccn_no)
    if not p:
        return ""
    body = _saws(p) if p.get("kind", "").startswith("municipally owned") else _district(p)
    return _wrap(p, body, "rate schedules, fee pages and regulations")


def district_clause(district) -> str:
    """The district's published fee schedule as verified figures, or ''.
    Where this exists the regex reading (districtfees.py) is not printed."""
    p = provider_for("district", district)
    if not p:
        return ""
    body = _district(p)
    if not body:
        return ""
    return (f"the {p.get('short') or 'District'}'s own published {p.get('doc_label') or 'fee schedule'} (read {_srcdate(p)}, every figure checked against the document): {body} — "
            f"the price of permitted water and of applying for a permit, not a permit and not a statement that one would be granted")
