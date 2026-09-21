"""Wastewater treatment capacity within reach of a site, with the five
capacity concepts kept in separate fields and never averaged into one.

Read at render time from three stores already held:

    data/water/outfalls.json     TCEQ's mapped outfalls — a point, a county and
                                 an NPDES id (build_outfalls.py)
    data/water/npdes_permits.json  EPA ICIS-NPDES — the permit's DESIGN FLOW,
                                 whether the permittee is a POTW, status, dates
    data/water/dmr_flows.json    EPA discharge monitoring reports — what the
                                 permittee REPORTED for a federal fiscal year,
                                 and the effluent LIMIT in force on that base

WHY THIS EXISTS. Every line in this repo that touched wastewater said what it
was not — "no plant capacity", "not spare capacity", "not a will-serve" — and
none of them said what it was. A developer asking "can this site get sewer?"
got a distance to an outfall. The permit's design flow and the plant's reported
flow were both already on disk; nothing put them side by side, and nothing said
which of the five things a reader means by "capacity" each number is.

THE FIVE CONCEPTS, and which of them this can answer:

  design_capacity_mgd     the flow the works was permitted for. ICIS
                          DESIGN_FLOW_NMBR on the permit. A FACT about the
                          permit, dated by the permit.
  permitted_limit_mgd     the effluent limit actually in force on the average
                          base at that outfall, as the DMR record states it.
                          Often equals the design flow; when it does not, the
                          limit is what the permittee may discharge.
  reported_flow_mgd       what the permittee reported, averaged over the
                          monitoring periods of the newest CLOSED federal
                          fiscal year. A MEASUREMENT, by the permittee.
  committed_demand_mgd    ALWAYS None here. The flow a utility has already
                          promised to connections not yet built lives in that
                          utility's own commitment ledger. No public dataset
                          carries it; a reader is told what to ask for.
  confirmed_available_mgd ALWAYS None here. That figure only exists in a
                          will-serve or capacity-commitment letter signed by
                          the provider. Nothing computed from public files is
                          that letter, and this module never pretends it is.

THE SCREENING HEADROOM. design - reported is computed and published as
`screening_headroom_mgd`, labelled a screening figure with the four reasons it
overstates what a project could actually get: it ignores committed-but-unbuilt
demand, peak-day and wet-weather factors against an annual mean, the capacity
of the collection system between the site and the works, and any regulatory
limit other than the one on this outfall. It is never called available capacity.

WHAT IS NOT INFERRED. Nearness is not service. A plant three miles away with
headroom may serve a different CCN, a different city, or nothing at all outside
its own lines. This module reports distance as distance, and says which body
answers the service question. The parcel-to-provider link is left unresolved
rather than guessed from a name: the outfall carries an NPDES id, and the join
runs on that identifier alone.

AND WHEN IT CANNOT BE RESOLVED, THE COUNTY STILL COUNTS. county_capacity()
totals the POTW design flow and reported flow permitted in a county from the
outfall layer's own county attribute. That finding is valid whether or not any
parcel resolves to a provider, and it is published on its own terms.
"""
from __future__ import annotations

import functools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dmrflow                                                    # noqa: E402
import npdes                                                      # noqa: E402
import outfalls                                                   # noqa: E402
from npdes import npdes_id                                        # noqa: E402
from pointgrid import MILE_M                                      # noqa: E402

# How far out a treatment works is still worth naming. Ten miles is not a
# service radius -- there is no such thing -- it is the distance beyond which
# an extension stops being a line item and becomes a different project.
RADIUS_M = 10 * MILE_M

# The two concepts no public file carries, and the document that does.
UNKNOWABLE = {
    "committed_demand_mgd":
        "the flow the provider has already promised to connections not yet built — it lives in the "
        "provider's own commitment ledger and no public dataset carries it. Ask the provider for its "
        "committed-capacity figure as of a stated date.",
    "confirmed_available_mgd":
        "the capacity a provider will commit to THIS site — it exists only in a will-serve or "
        "capacity-commitment letter. Request one for the parcel, naming the flow the project needs.",
}

# A reported annual mean above the works' design flow is a real and important
# condition -- a plant at or over capacity has no headroom, and the read says so.
# A reported mean at MANY TIMES the design flow is not a plant condition; it is an
# unreconciled unit. Measured across the 1,393 Texas POTW permits carrying both
# numbers: 1,352 report at or under design, 27 between 1x and 3x, and then a
# clean break -- 3 between 3x and 10x, 11 above 10x, topped by Brazos ISD at
# 1,010,712x (0.025 MGD permitted, 25,267.8 "MGD" reported, which is that figure
# in gallons per day). The cap sits at 10x: above it the value is REFUSED and
# carried as unreconciled, never rescaled. Dividing by a million because the
# number looks like gallons would be guessing a unit the source did not state,
# and a guessed unit in a capacity figure is a wrong answer about a plant.
REPORTED_MAX_RATIO = 10.0

HEADROOM_CAVEATS = (
    "committed but unbuilt demand is not subtracted",
    "an annual mean is not a peak day, and wet-weather inflow is not in it",
    "the collection system between the site and the works has its own capacity",
    "a permit can be limited by something other than the flow limit on this outfall",
)


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


@functools.lru_cache(maxsize=1)
def _by_county() -> dict:
    """POTW design and reported flow totalled per county, from the outfall
    layer's own county attribute. Built once; the layer is ~4,600 points."""
    out: dict = {}
    seen: dict = {}
    for p in (outfalls._load()[1] or []):                     # noqa: SLF001 - one grid, one loader
        cty = (p.get("county") or "").strip()
        nid = npdes_id(p.get("npdes"))
        if not cty or not nid:
            continue
        perm = npdes.permit(nid)
        if not perm or not perm.get("potw"):
            continue
        e = out.setdefault(cty, {"county": cty, "potw_permits": 0, "with_design": 0,
                                 "design_capacity_mgd": 0.0, "with_reported": 0,
                                 "reported_flow_mgd": 0.0, "outfalls": 0, "reported_refused": 0})
        e["outfalls"] += 1
        key = (cty, nid)
        if key in seen:                                       # a permit with several outfalls counts once
            continue
        seen[key] = True
        e["potw_permits"] += 1
        d = _f(perm.get("design_flow_mgd"))
        if d is not None:
            e["with_design"] += 1
            e["design_capacity_mgd"] += d
        r, _refused = _gate(d, _f(_permit_reported(nid)))
        if _refused is not None:
            e["reported_refused"] = e.get("reported_refused", 0) + 1
        if r is not None:
            e["with_reported"] += 1
            e["reported_flow_mgd"] += r
    for e in out.values():
        # A sum over nothing is not zero. A county whose POTWs filed no flow for
        # the headline year has an UNKNOWN reported total; publishing 0.0 would
        # tell a reader its plants discharge nothing, which is the opposite of
        # what the absence means.
        e["design_capacity_mgd"] = round(e["design_capacity_mgd"], 3) if e["with_design"] else None
        e["reported_flow_mgd"] = round(e["reported_flow_mgd"], 3) if e["with_reported"] else None
    return out


def _permit_reported(nid: str):
    """The permit's reported average for the headline fiscal year: the largest
    outfall average under it. Summing outfalls would double-count a works that
    reports the same treated flow at more than one discharge point, and this
    module would rather understate a measurement than invent one."""
    d = dmrflow._load()                                       # noqa: SLF001 - same store, one loader
    best = None
    for key, rec in (d.get("outfalls") or {}).items():
        if not key.startswith(f"{nid}/"):
            continue
        v = _f(((rec or {}).get("avg") or {}).get("mean_mgd"))
        if v is not None and (best is None or v > best):
            best = v
    return best


def _gate(design, reported):
    """(usable reported flow, refused value). Refuses; never rescales."""
    if design is None or reported is None or design <= 0:
        return reported, None
    if reported > REPORTED_MAX_RATIO * design:
        return None, reported
    return reported, None


def _permit_limit(nid: str):
    """The stated effluent limit on the average base, taken as the largest across
    the permit's outfalls — the works-level limit rather than one leg of it."""
    d = dmrflow._load()                                       # noqa: SLF001
    best = None
    for key, rec in (d.get("outfalls") or {}).items():
        if not key.startswith(f"{nid}/"):
            continue
        v = _f(((rec or {}).get("avg") or {}).get("limit_mgd"))
        if v is not None and (best is None or v > best):
            best = v
    return best


def plant(nid) -> dict | None:
    """One permitted works, with the five concepts in five fields.

    Returns None when the id is not a POTW in the permit store: an industrial
    discharger's design flow is not municipal treatment capacity and must not be
    read as though a development could send sewage to it.
    """
    k = npdes_id(nid)
    p = npdes.permit(k)
    if not p or not p.get("potw"):
        return None
    design = _f(p.get("design_flow_mgd"))
    reported, refused = _gate(design, _permit_reported(k))
    head = round(design - reported, 3) if (design is not None and reported is not None) else None
    m = dmrflow.meta()
    return {
        "npdes": k,
        "permittee": p.get("name") or "",
        "status": p.get("status_name") or p.get("status") or "",
        "major": bool(p.get("major")),
        "issued": p.get("issued") or "",
        "expires": p.get("expires") or "",
        "receiving_water": p.get("receiving_water") or "",
        # the five, kept apart
        "design_capacity_mgd": design,
        "permitted_limit_mgd": _permit_limit(k),
        "reported_flow_mgd": reported,
        "reported_unreconciled_mgd": refused,
        "reported_refused_because": (
            f"the permittee's reported mean is {refused / design:,.0f}x the {design:g} MGD design flow — "
            "above the 10x plausibility cap, so it is carried unreconciled and left out of every total. "
            "It is not rescaled: the source states MGD and guessing another unit would be inventing one"
            if refused is not None and design else None),
        "committed_demand_mgd": None,
        "confirmed_available_mgd": None,
        # the screening figure, never one of the five
        "screening_headroom_mgd": head,
        "screening_headroom_caveats": list(HEADROOM_CAVEATS),
        "unknown_because": dict(UNKNOWABLE),
        "reported_fiscal_year": m.get("headline_fiscal_year"),
        "reported_period": m.get("period") or "",
        "design_source": f"EPA ICIS-NPDES, read {npdes.meta().get('retrieved') or 'undated'}",
        "reported_source": f"EPA discharge monitoring reports, read {m.get('retrieved') or 'undated'}",
    }


def nearby(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """Every permitted POTW within the radius, nearest first, plus the largest.

    The nearest outfall is often a small industrial or stormwater discharge; the
    works that could take a development's flow is the biggest one in reach. Both
    are named, because they are usually not the same plant.
    """
    pts = outfalls.within_radius(lat, lon, radius_m)
    if not pts:
        return None
    best: dict = {}
    for p, m in pts:
        k = npdes_id(p.get("npdes"))
        if not k:
            continue
        if k not in best or m < best[k]["m"]:
            best[k] = {"m": round(m, 1), "county": (p.get("county") or "").strip()}
    plants = []
    for k, where in best.items():
        rec = plant(k)
        if rec:
            rec["m"] = where["m"]
            rec["outfall_county"] = where["county"]
            plants.append(rec)
    plants.sort(key=lambda x: x["m"])
    biggest = max((x for x in plants if x["design_capacity_mgd"] is not None),
                  key=lambda x: x["design_capacity_mgd"], default=None)
    return {
        "searched_m": radius_m,
        "potw_plants": len(plants),
        "nearest": plants[0] if plants else None,
        "largest": biggest,
        "plants": plants,
        "outfalls_seen": len(pts),
    }


def county_capacity(county: str | None) -> dict | None:
    """The county's permitted POTW treatment capacity and reported use.

    Published whether or not any parcel resolves to a provider: an unresolved
    parcel-to-provider link is a missing join, not a reason to withhold a county
    finding that stands on its own.
    """
    if not county:
        return None
    return _by_county().get(str(county).strip())


def reload() -> None:
    _by_county.cache_clear()
    outfalls.reload()
    npdes.reload()
    dmrflow.reload()


def _mgd(v) -> str:
    return f"{v:,.3f}".rstrip("0").rstrip(".") + " MGD"


def clause(lat, lon, county: str | None = None, radius_m: float = RADIUS_M) -> str:
    """The site line's wastewater-capacity sentence."""
    hit = nearby(lat, lon, radius_m) if lat is not None and lon is not None else None
    cty = county_capacity(county)
    miles = radius_m / MILE_M
    parts = []
    if hit and hit["potw_plants"]:
        big = hit["largest"] or hit["nearest"]
        near = hit["nearest"]
        def one(p, label):
            bits = [f"{label} {p['permittee'] or 'permittee not named'} (NPDES {p['npdes']}, {p['status'] or 'status not stated'}) {p['m'] / MILE_M:,.1f} mi"]
            if p["design_capacity_mgd"] is not None:
                bits.append(f"design capacity {_mgd(p['design_capacity_mgd'])}")
            else:
                bits.append("no design flow on the permit")
            if p["permitted_limit_mgd"] is not None:
                bits.append(f"permitted limit {_mgd(p['permitted_limit_mgd'])}")
            if p["reported_flow_mgd"] is not None:
                bits.append(f"reported {_mgd(p['reported_flow_mgd'])} average over FY{p['reported_fiscal_year']}")
            else:
                bits.append("no reported flow for the headline fiscal year")
            if p.get("reported_unreconciled_mgd") is not None:
                bits.append("its reported figure failed the plausibility cap and is withheld as an unreconciled unit")
            if p["screening_headroom_mgd"] is not None:
                if p["screening_headroom_mgd"] <= 0:
                    bits.append(f"NO SCREENING HEADROOM — it reported {_mgd(-p['screening_headroom_mgd'])} ABOVE its design flow")
                else:
                    bits.append(f"screening headroom {_mgd(p['screening_headroom_mgd'])}")
            return " — ".join(bits)
        parts.append(one(big, "largest treatment works within " + f"{miles:,.0f} mi:"))
        if near and near["npdes"] != big["npdes"]:
            parts.append(one(near, "nearest:"))
        parts.append(f"{hit['potw_plants']} permitted POTW{'s' if hit['potw_plants'] != 1 else ''} within {miles:,.0f} mi")
    elif lat is None or lon is None:
        # No coordinates means no search was run. Saying "none within 10 mi"
        # here would report a measurement nobody made.
        parts.append("no centroid to search from, so no nearby-works read was run")
    else:
        parts.append(f"no permitted POTW outfall mapped within {miles:,.0f} mi of the centroid")
    if cty:
        d = (f"{_mgd(cty['design_capacity_mgd'])} of permitted design capacity across {cty['with_design']} with a design flow"
             if cty["design_capacity_mgd"] is not None else "no design flow on any of them")
        rep = (f"reporting {_mgd(cty['reported_flow_mgd'])} across {cty['with_reported']}"
               if cty["reported_flow_mgd"] is not None
               else f"none of them filed a flow for FY{dmrflow.meta().get('headline_fiscal_year')} — unknown, not zero")
        ref = (f", and {cty['reported_refused']} whose reported figure failed the {REPORTED_MAX_RATIO:g}x plausibility "
               "cap and is left out as an unreconciled unit" if cty.get("reported_refused") else "")
        parts.append(f"county-wide, {cty['potw_permits']} POTW permit{'s' if cty['potw_permits'] != 1 else ''} in {cty['county']} County total {d}, {rep}{ref}")
    return ("wastewater capacity: " + "; ".join(parts)
            + ". SCREENING HEADROOM IS NOT AVAILABLE CAPACITY — " + "; ".join(HEADROOM_CAVEATS)
            + ". Committed demand and confirmed available capacity are not published by anyone: "
            + UNKNOWABLE["confirmed_available_mgd"]
            + " Distance to a works is distance, not a service commitment, and which provider would serve "
              "this parcel is the CCN holder's answer, not this layer's.")
