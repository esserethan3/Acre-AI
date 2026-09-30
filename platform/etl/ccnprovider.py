"""Who is certificated to serve this parcel, who regulates them, and what is
still unresolved about them.

The CCN overlay already stamps `parcel.water_ccn` / `parcel.sewer_ccn` (the
holder's name) and `parcel.water_ccn_no` / `parcel.sewer_ccn_no` (the CCN
number), and the utilities line names the holder. Nothing said anything about
the holder. This reads the PUC's own register of water and sewer
investor-owned utilities (data/water/puc_water_utilities.json) on the CCN
NUMBER — an identifier the parcel already carries — and never on a name.

WHAT IT ANSWERS

  who is certificated     the CCN holder, from the overlay
  who sets their rates    the Public Utility Commission where the holder is an
                          investor-owned utility; the utility's own council or
                          board where it is a city, a water supply corporation
                          or a district, because the PUC does not rate-regulate
                          those. The PUC register IS the population of IOUs, so
                          absence from it is informative rather than silent.
  where else they serve   the counties the PUC record names
  which layers carry them whether the CCN appears in the water service-area
                          layer, the sewer one, or both

WHAT IT REFUSES

  A HOLDER WITH NO CCN NUMBER IS NOT RESOLVED. Roughly a quarter of stamped
  parcels carry a holder's name and no number (Llano: 34,821 with a name,
  24,945 with a number). Matching those to the register by name is exactly the
  join this repo does not make — two utilities can share a trading name, and a
  wrong provider is a wrong answer about who must serve the land.

  NO SERVICE COMMITMENT IS IMPLIED. A CCN is an obligation to serve within a
  certificated area; it is not a main at the fence, not capacity, and not a
  will-serve. The register itself carries no rate, no tariff sheet, no
  connection or impact fee and no capacity figure of any kind, and says so.

THE UNRESOLVED RELATIONSHIP, RECORDED RATHER THAN INVENTED

  The SDWIS records this repo already holds for public water systems —
  connections, population served, compliance, enforcement, lead and copper,
  site visits, TWDB water-loss audits — are keyed by PWS identifier. The
  parcel reaches a CCN number. NO CCN-TO-PWS CROSSWALK IS PUBLISHED that this
  box can reach: the Texas open data portal carries the PUC's IOU register
  (auk8-env9) and no CCN/PWS mapping (searched 2026-09-21), and TCEQ's Water
  Utility Database, which carries both identifiers, sits behind the Drinking
  Water Watch viewer that the water programme already records as unreachable
  from here. So those records are NOT attached to a parcel, the relationship is
  reported as unresolved, and the read names what would resolve it.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "puc_water_utilities.json")

# What the read can say about a certificated provider.
READS = {
    "CERTIFICATED_IOU": "the CCN number resolves to a PUC rate-regulated investor-owned utility",
    "CERTIFICATED_NOT_IOU": "a CCN number is held and it is not in the PUC's investor-owned register — "
                            "a city, water supply corporation or district, which sets its own rates",
    "CERTIFICATED_NO_NUMBER": "a holder is named and no CCN number is stamped, so nothing can be resolved "
                              "on an identifier — and it will not be resolved on a name",
    "NOT_CERTIFICATED": "no provider is certificated for this ground",
    "UNKNOWN": "the CCN overlay has not run on this parcel",
}

UNRESOLVED_PWS = (
    "SDWIS records (connections, population served, compliance, enforcement, lead and copper, site visits) "
    "and the TWDB water-loss audits are keyed by PWS identifier; this parcel reaches a CCN number, and no "
    "CCN-to-PWS crosswalk is published that this box can reach — the PUC has been the custodian of CCN records "
    "since 1 September 2014 and publishes them with no PWS id (its investor-owned register and its CCN mapping "
    "data), and TCEQ's former Water Utility Database dropped its CCN information in that transfer and is now the "
    "Water Districts Database (TCEQ's own guidance, viewplaninst.pdf). That database does still name the CCN of each "
    "system a DISTRICT operates, and those pairs are VERIFIED in provider_links.json (build_district_registry.py) — "
    "but an investor-owned utility has no district record. Where a system's reported service area "
    "overlaps the certificated area, provider_links.json carries it as a CANDIDATE with the overlap's shares, "
    "never as the link. Resolved by the provider naming its PWS id under the CCN, by the PUC's utility record "
    "naming it, or by SDWIS/State's CCN field where TCEQ holds one — the prepared requests ask for exactly that."
)

NOT_IN_THIS_STORE = (
    "no rate, no tariff sheet, no connection or impact fee, no extension policy and no capacity figure — "
    "the register says who is regulated, not what they charge or whether they will serve"
)


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "utilities": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _no(v) -> str:
    return str(v or "").strip()


def _named(v) -> bool:
    return bool(v) and str(v).strip().upper() not in ("NONE", "N/A", "NA")


def _norm(v) -> str:
    return re.sub(r"[^A-Z0-9]+", " ", str(v or "").upper()).strip()


def _disagrees(holder, p: dict) -> str | None:
    """The overlay and the register can name the SAME CCN differently — a
    utility sold, renamed, or trading under another name. That is a conflict
    between two sources about one identifier, and it is reported rather than
    resolved: the register's name does not overwrite the one the service-area
    layer carries, because neither source is automatically the later one."""
    if not p:
        return None
    h = _norm(holder)
    if not h:
        return None
    known = {_norm(p.get("utility_name")), _norm(p.get("responsible_organization"))}
    known |= {_norm(n) for n in (p.get("dba_names") or [])}
    known.discard("")
    if h in known:
        return None
    return (f"the CCN service-area layer names the holder {holder} and the PUC register names "
            f"{p.get('utility_name') or 'a different utility'} under the same CCN number"
            + (f" (trading as {', '.join(p['dba_names'])})" if p.get("dba_names") else "")
            + " — two sources disagreeing about one identifier, kept as a conflict rather than resolved here")


def provider(ccn_no) -> dict | None:
    """The PUC's record for a CCN number, or None when that number is not an
    investor-owned utility. Identifier only — a name is never looked up."""
    k = _no(ccn_no)
    return (_load().get("utilities") or {}).get(k) if k else None


def read(holder, ccn_no) -> dict:
    """One side (water or sewer) of the provider question."""
    named, num = _named(holder), _no(ccn_no)
    if holder is None and not num:
        state = "UNKNOWN"
    elif not named:
        state = "NOT_CERTIFICATED"
    elif not num:
        state = "CERTIFICATED_NO_NUMBER"
    else:
        state = "CERTIFICATED_IOU" if provider(num) else "CERTIFICATED_NOT_IOU"
    p = provider(num) if state == "CERTIFICATED_IOU" else None
    return {
        "read": state,
        "why": READS[state],
        "holder": str(holder) if named else None,
        "ccn_no": num or None,
        "rate_regulated_by": (p or {}).get("rate_regulated_by") if p else (
            "its own governing body — a city council, a water supply corporation's board or a district's "
            "board, none of which the PUC rate-regulates" if state == "CERTIFICATED_NOT_IOU" else None),
        "responsible_organization": (p or {}).get("responsible_organization") if p else None,
        "dba_names": (p or {}).get("dba_names") or [] if p else [],
        "counties": (p or {}).get("counties") or [] if p else [],
        "in_water_service_area_layer": (p or {}).get("ccn_in_water_service_area_layer") if p else None,
        "in_sewer_service_area_layer": (p or {}).get("ccn_in_sewer_service_area_layer") if p else None,
        "name_disagreement": _disagrees(holder, p) if p else None,
        "pws_link": "unresolved",
        "pws_link_why": UNRESOLVED_PWS,
        "not_in_this_store": NOT_IN_THIS_STORE,
        "source": f"Public Utility Commission of Texas investor-owned utility register, read {meta().get('retrieved') or 'undated'}",
    }


def parcel_read(rec: dict) -> dict:
    return {"water": read(rec.get("parcel.water_ccn"), rec.get("parcel.water_ccn_no")),
            "sewer": read(rec.get("parcel.sewer_ccn"), rec.get("parcel.sewer_ccn_no"))}


def _side(label: str, r: dict, terse: bool = False) -> str | None:
    """terse omits the holder's name, for a caller that has just printed it."""
    st = r["read"]
    if st == "UNKNOWN":
        return None
    if st == "NOT_CERTIFICATED":
        return (f"{label}: no certificated provider — nobody is obliged to serve this ground, so the project "
                f"is a well or a plant of its own, an extension a provider agrees to build, or annexation "
                f"into a certificated area")
    if st == "CERTIFICATED_NO_NUMBER":
        return (f"{label}: {r['holder']} is named as the CCN holder and no CCN number is stamped, so the "
                f"register cannot be read for it on an identifier — and it is not looked up by name")
    who = (f"{label} CCN {r['ccn_no']}" if terse else f"{label}: {r['holder']} (CCN {r['ccn_no']})")
    if st == "CERTIFICATED_NOT_IOU":
        return (f"{who} — not in the PUC's investor-owned register, so its rates are set by "
                f"{r['rate_regulated_by']}")
    bits = [f"rates set by {r['rate_regulated_by']}"]
    if r.get("responsible_organization") and r["responsible_organization"] != r["holder"]:
        bits.append(f"responsible organisation {r['responsible_organization']}")
    if r.get("dba_names"):
        bits.append("trading as " + ", ".join(r["dba_names"]))
    if r.get("name_disagreement"):
        bits.append("NAMES DISAGREE: " + r["name_disagreement"])
    if r.get("counties"):
        bits.append(f"certificated in {len(r['counties'])} count{'ies' if len(r['counties']) != 1 else 'y'} "
                    f"({', '.join(r['counties'][:4])}{'…' if len(r['counties']) > 4 else ''})")
    layers = [n for n, v in (("water", r.get("in_water_service_area_layer")),
                             ("sewer", r.get("in_sewer_service_area_layer"))) if v]
    if layers:
        bits.append(f"its CCN is carried in the {' and '.join(layers)} service-area layer{'s' if len(layers) > 1 else ''}")
    return f"{who} — " + "; ".join(bits)


def clause(rec: dict, terse: bool = False) -> str:
    """The provider sentence for the utilities line, or '' when nothing is stamped."""
    r = parcel_read(rec)
    parts = [x for x in (_side("water", r["water"], terse), _side("sewer", r["sewer"], terse)) if x]
    if not parts:
        return ""
    resolved = [s for s in (r["water"], r["sewer"]) if s["read"] == "CERTIFICATED_IOU"]
    tail = f" The register carries {NOT_IN_THIS_STORE}."
    if resolved:
        tail += f" What is still unresolved: {UNRESOLVED_PWS}"
    return " · ".join(parts) + "." + tail
