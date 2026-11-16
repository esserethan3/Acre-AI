"""The storage_brine row re-read at each golden parcel from the Railroad Commission's UIC well location table on the
Texas Open Data Portal, live, apart from build_uic.py, uic.py and storagewells.py (2026-11-16).

RRC-UIC well location (givw-z9t4): the wells of injection types 5 to 8 in a box around each parcel, by named fields
only: the UIC and API numbers, the injection type, the activated flag, the W-3 plugging date, the permitted maximum
liquid injection pressure, the permitted injection interval and the NAD83 latitude and longitude. The operator, lease,
well and field fields are never asked for. Each box's rows are held to the portal's own count of the same query
(qa_common.soda). The kinds, as the row names them from RRC's own documents: type 5 liquid hydrocarbons stored in a
salt formation (Statewide Rule 95), 6 gas stored in a reservoir (Rule 96), 7 gas stored in a salt formation (Rule 97)
and 8 brine mining (Rule 81). A well counts as active where its permit is active (the activated flag) and no plugging
date is given; any plugging date given, in whatever form, is a plugging report. Within 1 and 5 mi along the GRS80
ellipsoid: each kind's wells and active wells, and the nearest active well (else the nearest) with its UIC and API
numbers, distance and permit, written as the row writes them.

    python3 platform/qa/storage_check.py platform/etl/golden/oilfield_parcels.json OUT.json
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa  # noqa: E402

DATASET = "givw-z9t4"
FIELDS = ("uic_number", "api_no", "uic_type_injection", "activated_flag", "w3_plugged_date", "max_liq_inj_pressure",
          "top_inj_zone", "bot_inj_zone", "latitude_nad83", "longitude_nad83")
KINDS = {5: ("liquid hydrocarbon storage well in a salt formation",
             "liquid hydrocarbon storage wells in a salt formation", "Statewide Rule 95"),
         6: ("gas storage well in a reservoir", "gas storage wells in a reservoir", "Statewide Rule 96"),
         7: ("gas storage well in a salt formation", "gas storage wells in a salt formation", "Statewide Rule 97"),
         8: ("brine mining well", "brine mining wells",
             "Statewide Rule 81: fresh water injected to dissolve salt and the brine produced")}
RINGS_MI = (1, 5)


def num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def wells_near(lat: float, lon: float) -> list[tuple[float, dict]]:
    """[(metres, well)] of the type 5 to 8 wells within 5 mi, nearest first."""
    s, w, n, e = qa.box(lat, lon, RINGS_MI[-1])
    where = (f"uic_type_injection in (5, 6, 7, 8) AND latitude_nad83 between {s:.6f} and {n:.6f} "
             f"AND longitude_nad83 between {w:.6f} and {e:.6f}")
    out = []
    for r in qa.soda(DATASET, {"$select": ",".join(FIELDS), "$where": where, "$order": "uic_number"}):
        la, lo, t = num(r.get("latitude_nad83")), num(r.get("longitude_nad83")), num(r.get("uic_type_injection"))
        if la is None or lo is None or t is None or int(t) not in KINDS:
            continue
        d = qa.hav(lat, lon, la, lo)
        if d < RINGS_MI[-1] * qa.MILE:
            plugged = str(r.get("w3_plugged_date") or "").strip()
            out.append((d, {"uic": str(r.get("uic_number") or "").strip(), "api": str(r.get("api_no") or "").strip(),
                            "type": int(t), "plugged": plugged[:10] if plugged else None,
                            "active": r.get("activated_flag") in (True, "true", "True", "1") and not plugged,
                            "psi": num(r.get("max_liq_inj_pressure")), "top": num(r.get("top_inj_zone")),
                            "bottom": num(r.get("bot_inj_zone"))}))
    out.sort(key=lambda t: (t[0], t[1]["uic"]))
    return out


def api(s: str) -> str:
    if len(s) == 8 and s.isdigit():
        return "not given" if s[3:] == "00000" else f"42-{s[:3]}-{s[3:]}"
    return s or "not given"


def dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / qa.MILE:,.1f} mi"


def kinds(ring: dict, rule: bool) -> str:
    parts = []
    for t in sorted(ring):
        one, many, why = KINDS[t]
        n, a = ring[t]
        act = ("none with an active permit" if not a else "its permit active" if n == 1 else
               "each with an active permit" if a == n else f"{a:,} with an active permit")
        parts.append(f"{n:,} {one if n == 1 else many}" + (f" ({why}; {act})" if rule else ""))
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def phrases(wells: list) -> list[str]:
    if not wells:
        return []
    rings = {}
    for r in RINGS_MI:
        ring: dict = {}
        for d, w in wells:
            if d < r * qa.MILE:
                n, a = ring.get(w["type"], (0, 0))
                ring[w["type"]] = (n + 1, a + (1 if w["active"] else 0))
        rings[r] = ring
    a, b = rings[RINGS_MI[0]], rings[RINGS_MI[1]]
    total5 = sum(n for n, _a in b.values())
    held = (f"the Commission's UIC records hold {kinds(b, True)} within 5 mi of the centroid" if len(b) == 1 else
            f"the Commission's UIC records hold {total5:,} wells within 5 mi of the centroid permitted for underground "
            f"storage or brine mining: {kinds(b, True)}")
    one = f"within 1 mi, {kinds(a, False)}" if a else "none within 1 mi"
    live = [x for x in wells if x[1]["active"]]
    m, w = live[0] if live else wells[0]
    s = f"the nearest{' active' if w['active'] else ''} is a {KINDS[w['type']][0]}, "
    s += f"UIC {w['uic']} (API {api(w['api'])}) {dist(m)} away"
    if not w["active"]:
        s += ", its permit not active" + (f" (plugging report {w['plugged']})" if w["plugged"] else "")
    permit = ([f"up to {w['psi']:,.0f} psi"] if w["psi"] else []) + (
        [f"into {w['top']:,.0f}–{w['bottom']:,.0f} ft"] if w["top"] and w["bottom"] else [])
    if permit:
        s += ", permitted " + " ".join(permit)
    return [held, one, s]


def main() -> int:
    results = []
    for name, p in qa.parcels(sys.argv[1]).items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        ph = phrases(wells_near(lat, lon))
        results.append(qa.compare(name, "storage_brine", p["lines"].get("storage_brine"), ph, silent=not ph))
    return qa.report(results, sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
