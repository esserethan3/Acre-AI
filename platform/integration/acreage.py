"""Acreage reconciliation: the mapped outline, the appraisal roll and a project's requirement, kept apart.

A tract's acreage has several measures, and they disagree as a rule rather than by exception:

    mapped      measured here from the parcel layer's polygon (geodesic area)
    appraisal   reported by the appraisal roll: the legal acres of each account
    legal       reported by a deed or survey, where one is read

Several appraisal accounts can share one outline (undivided interests, a split roll). Their outline is counted
once: adding each account's drawn acres would count the same ground several times. When the measures disagree,
a requirement that one meets and another fails is unresolved, never met: the tract is flagged for verification
by survey, and the disagreement is shown with its size.
"""
from __future__ import annotations

import math

from .provenance import plural

DEFAULT_TOLERANCE = 0.05          # acres: two drawn areas this close are the same outline's
CENTROID_TOLERANCE_M = 25.0       # metres: two centroids this close are the same outline's


def _close_m(a, b) -> bool | None:
    """Whether two (lat, lon) points lie within CENTROID_TOLERANCE_M. None when either is unknown."""
    if not a or not b:
        return None
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371008.8 * math.asin(math.sqrt(h)) <= CENTROID_TOLERANCE_M


def outlines(accounts: list[dict], tolerance: float = DEFAULT_TOLERANCE) -> list[dict]:
    """Group accounts by the outline they are drawn with. Two accounts share an outline when they name the same
    geometry id, or, without ids, when their drawn acres agree within tolerance and their centroids agree. Where a
    centroid is missing the grouping is inferred, and the group says so."""
    groups: list[dict] = []
    for acc in accounts:
        drawn = acc.get("drawn_acres")
        if drawn is None:
            continue
        gid, cen = acc.get("geometry_id"), acc.get("centroid")
        home = None
        for g in groups:
            if gid and g["geometry_id"]:
                same = gid == g["geometry_id"]
                how = "the same geometry id"
            else:
                near = _close_m(cen, g["centroid"])
                same = abs(drawn - g["acres"]) <= tolerance and near is not False
                how = "the same drawn acreage and centroid" if near else "the same drawn acreage; a centroid is missing"
            if same:
                home = g
                if "missing" in how:
                    g["basis"] = "inferred"
                    g["grouped_by"] = how
                break
        if home is None:
            groups.append({"geometry_id": gid, "centroid": cen, "acres": float(drawn), "accounts": [acc["account"]],
                           "basis": "measured", "grouped_by": "one account"})
        else:
            home["accounts"].append(acc["account"])
            if home["grouped_by"] == "one account":
                home["grouped_by"] = "the same geometry id" if gid else "the same drawn acreage and centroid"
            home["centroid"] = home["centroid"] or cen
    return groups


def reconcile(accounts: list[dict], tolerance: float = DEFAULT_TOLERANCE) -> dict:
    """The mapped and appraisal acreage of a set of accounts, and how they differ.

    accounts: [{"account": str, "legal_acres": float | None, "drawn_acres": float | None,
                "geometry_id": str | None, "centroid": (lat, lon) | None}, ...]
    """
    groups = outlines(accounts, tolerance)
    mapped = round(sum(g["acres"] for g in groups), 3) if groups else None
    legal = [a.get("legal_acres") for a in accounts]
    appraisal = round(sum(x for x in legal if x is not None), 3) if any(x is not None for x in legal) else None
    naive = round(sum(a["drawn_acres"] for a in accounts if a.get("drawn_acres") is not None), 3)
    out = {"accounts": len(accounts), "outlines": groups, "mapped_acres": mapped, "appraisal_acres": appraisal,
           "appraisal_accounts_missing_acres": [a["account"] for a in accounts if a.get("legal_acres") is None],
           "drawn_acres_if_each_account_were_counted": naive, "discrepancy_acres": None, "discrepancy_pct": None,
           "flags": []}
    shared = [g for g in groups if len(g["accounts"]) > 1]
    for g in shared:
        out["flags"].append(f"{len(g['accounts'])} accounts share one outline of {g['acres']:,.1f} ac: it is counted "
                            f"once, not {len(g['accounts'])} times ({g['grouped_by']})")
    if mapped is not None and appraisal:
        diff = round(mapped - appraisal, 3)
        out["discrepancy_acres"] = diff
        out["discrepancy_pct"] = round(100.0 * diff / appraisal, 1)
        if abs(diff) > tolerance:
            out["flags"].append(f"the mapped outline ({mapped:,.1f} ac) and the roll ({appraisal:,.1f} ac) differ by "
                                f"{abs(diff):,.1f} ac ({abs(out['discrepancy_pct']):.1f}%)")
    if out["appraisal_accounts_missing_acres"]:
        n = len(out["appraisal_accounts_missing_acres"])
        out["flags"].append(f"{plural(n, 'account')} {'carries' if n == 1 else 'carry'} no legal acreage")
    return out


def requirement(recon: dict, min_acres: float | None = None, max_acres: float | None = None) -> dict:
    """A project's acreage requirement against every measure known. Met only when every known measure meets it;
    not met when every known measure fails; unresolved when the measures disagree or none is known. An unresolved
    requirement asks for verification by survey, and is never reported as a confirmed match."""
    if min_acres is None and max_acres is None:
        raise ValueError("a requirement needs a minimum or a maximum")
    verdict = {}
    for name in ("mapped", "appraisal"):
        v = recon.get(f"{name}_acres")
        if v is None:
            verdict[name] = "unknown"
        else:
            ok = (min_acres is None or v >= min_acres) and (max_acres is None or v <= max_acres)
            verdict[name] = "meets" if ok else "fails"
    known = {k: v for k, v in verdict.items() if v != "unknown"}
    want = " to ".join(f"{x:,.0f}" for x in (min_acres, max_acres) if x is not None)
    if not known:
        status, why = "unresolved", "no acreage is known for the tract"
    elif all(v == "meets" for v in known.values()):
        status = "met"
        why = "every known measure meets it" + ("" if len(known) == 2 else ", and one measure is unknown")
    elif all(v == "fails" for v in known.values()):
        status, why = "not_met", "every known measure falls outside it"
    else:
        status = "unresolved"
        why = ("the measures disagree: " + ", ".join(f"the {k} acreage {v}" for k, v in known.items())
               + "; verify the acreage by survey before relying on it")
    return {"requirement_acres": want, "min_acres": min_acres, "max_acres": max_acres, "status": status,
            "by_measure": verdict, "reason": why, "verify_by_survey": status == "unresolved" and len(known) > 1}
