"""The enhanced_recovery row re-read at each golden parcel from the Railroad Commission's UIC tables on the Texas Open
Data Portal, live, apart from build_uic.py, uic.py and recovery.py (2026-11-16).

RRC-UIC well location (givw-z9t4): the wells of injection types 1 and 2 (disposal) and 3 (secondary or tertiary
recovery) in a box around each parcel, by named fields only: the UIC and API numbers, the type, the activated flag,
the W-3 plugging date, the permitted daily volume, pressure and injection interval, and the NAD83 position; the
operator, lease, well and field fields are never asked for, and each box is held to the portal's own count. RRC-UIC
H10 Injection Monitoring (qq2j-f2zm), summed by the portal for those wells over the row's own window (the months the
row names, so a window that has moved on since is not read as a difference): the months each reported, its liquid
barrels and its highest pressure; and the nearest well's latest month of any year. A well counts as active where its
permit is active and no plugging date is given. Within 5 and 10 mi along the GRS80 ellipsoid: the recovery wells, the
active ones, those that reported and their barrels, a day's average over the window, the median permitted top of
the intervals of those that reported a volume, the disposal wells' barrels over the same months, and the nearest
active recovery well (else the nearest) beside its reports, written as the row writes them.

    python3 platform/qa/recovery_check.py platform/etl/golden/oilfield_parcels.json OUT.json
"""
from __future__ import annotations

import datetime as dt
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa  # noqa: E402

WELLS, H10 = "givw-z9t4", "qq2j-f2zm"
FIELDS = ("uic_number", "api_no", "uic_type_injection", "activated_flag", "w3_plugged_date", "bbl_vol_inj",
          "max_liq_inj_pressure", "top_inj_zone", "bot_inj_zone", "latitude_nad83", "longitude_nad83")
RECOVERY, DISPOSAL = 3, (1, 2)
RINGS_MI = (5, 10)
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
CHUNK = 80
DAYS_PER_MONTH = 365.25 / 12


def num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def window(golden: dict) -> tuple[dt.date, dt.date]:
    """The first and last month the rows name ("for August 2024 to July 2025"), the same in every row that names one."""
    pat = re.compile(r"for (" + "|".join(MONTHS) + r") (\d{4}) to (" + "|".join(MONTHS) + r") (\d{4})")
    seen = set()
    for p in golden.values():
        m = pat.search(p["lines"].get("enhanced_recovery") or "")
        if m:
            seen.add((dt.date(int(m[2]), MONTHS.index(m[1]) + 1, 1), dt.date(int(m[4]), MONTHS.index(m[3]) + 1, 1)))
    if len(seen) != 1:
        raise SystemExit(f"the rows name {len(seen)} windows, not one")
    return seen.pop()


def month_text(d: dt.date) -> str:
    return f"{MONTHS[d.month - 1]} {d.year}"


def wells_near(lat: float, lon: float) -> list[tuple[float, dict]]:
    s, w, n, e = qa.box(lat, lon, RINGS_MI[-1])
    where = (f"uic_type_injection in (1, 2, 3) AND latitude_nad83 between {s:.6f} and {n:.6f} "
             f"AND longitude_nad83 between {w:.6f} and {e:.6f}")
    out = []
    for r in qa.soda(WELLS, {"$select": ",".join(FIELDS), "$where": where, "$order": "uic_number"}):
        la, lo, t = num(r.get("latitude_nad83")), num(r.get("longitude_nad83")), num(r.get("uic_type_injection"))
        if la is None or lo is None or t is None:
            continue
        d = qa.hav(lat, lon, la, lo)
        if d < RINGS_MI[-1] * qa.MILE:
            plugged = str(r.get("w3_plugged_date") or "").strip()
            out.append((d, {"uic": str(r.get("uic_number") or "").strip(), "api": str(r.get("api_no") or "").strip(),
                            "type": int(t), "plugged": plugged[:10] if plugged else None,
                            "active": r.get("activated_flag") in (True, "true", "True", "1") and not plugged,
                            "permit_bbl": num(r.get("bbl_vol_inj")), "permit_psi": num(r.get("max_liq_inj_pressure")),
                            "top": num(r.get("top_inj_zone")), "bottom": num(r.get("bot_inj_zone"))}))
    out.sort(key=lambda t: (t[0], t[1]["uic"]))
    return out


def reports(uics: list[str], a: dt.date, b: dt.date) -> dict:
    """{UIC: (months, liquid bbl, highest psi)} over the window, summed by the portal."""
    out = {}
    for i in range(0, len(uics), CHUNK):
        part = ", ".join("'" + u.replace("'", "") + "'" for u in uics[i:i + CHUNK])
        rows = qa.soda(H10, {"$select": "uic_no, count(*) as months, sum(vol_liq) as bbl, max(inj_press_max) as psi",
                             "$where": f"uic_no in ({part}) AND formatted_date >= '{a.isoformat()}T00:00:00' AND "
                                       f"formatted_date <= '{b.isoformat()}T00:00:00'", "$group": "uic_no"})
        for r in rows:
            out[str(r["uic_no"]).strip()] = (int(num(r.get("months")) or 0), num(r.get("bbl")), num(r.get("psi")))
    return out


def latest(uic: str) -> dt.date | None:
    rows = qa.soda(H10, {"$select": "uic_no, max(formatted_date) as latest", "$where": f"uic_no = '{uic}'",
                         "$group": "uic_no"})
    s = str((rows[0] if rows else {}).get("latest") or "")[:10]
    return dt.date.fromisoformat(s) if len(s) == 10 else None


def median(vals: list) -> float | None:
    s = sorted(vals)
    if not s:
        return None
    k = len(s) // 2
    return float(s[k]) if len(s) % 2 else (s[k - 1] + s[k]) / 2.0


def api(s: str) -> str:
    if len(s) == 8 and s.isdigit():
        return "not given" if s[3:] == "00000" else f"42-{s[:3]}-{s[3:]}"
    return s or "not given"


def dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / qa.MILE:,.1f} mi"


def phrases(wells: list, h10: dict, a: dt.date, b: dt.date) -> list[str]:
    rec = [(d, w) for d, w in wells if w["type"] == RECOVERY]
    if not rec:
        return []
    days = float(((b.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - a).days)
    span = (b.year - a.year) * 12 + b.month - a.month + 1
    wtext = f"{month_text(a)} to {month_text(b)}"
    rings, disp = {}, {}
    for r in RINGS_MI:
        inn = [w for d, w in rec if d < r * qa.MILE]
        rep = [w for w in inn if h10.get(w["uic"], (0, None, None))[0]]
        rings[r] = {"n": len(inn), "active": sum(1 for w in inn if w["active"]), "reporting": len(rep),
                    "bbl": sum(h10[w["uic"]][1] or 0 for w in rep), "zero": sum(1 for w in rep if not h10[w["uic"]][1]),
                    "top": median([w["top"] for w in rep if w["top"] and h10[w["uic"]][1]])}
        disp[r] = sum(h10[w["uic"]][1] or 0 for d, w in wells
                      if w["type"] in DISPOSAL and h10.get(w["uic"], (0, None, None))[0] and d < r * qa.MILE)
    x5, x10 = rings[5], rings[10]

    def active(n: int) -> str:
        return f"{n:,} with an active permit" if n else "none with an active permit"

    what = "wells permitted to inject for secondary or tertiary recovery"
    if x5["n"]:
        one = "well permitted to inject for secondary or tertiary recovery"
        held = (f"{x5['n']:,} {what if x5['n'] != 1 else one} "
                f"within 5 mi of the centroid, {active(x5['active'])}, and {x10['n']:,} within 10 mi, "
                f"{active(x10['active'])}")
    else:
        held = (f"no well permitted to inject for secondary or tertiary recovery within 5 mi of the centroid and "
                f"{x10['n']:,} within 10 mi, {active(x10['active'])}")
    out = [f"the Commission's UIC records hold {held}"]

    def per_day(bbl: float, first: bool) -> str:
        if not bbl:
            return ""
        if first:
            return f", {bbl / days:,.0f} a day over the window's {days:,.0f} days"
        return f", {bbl / days:,.0f} a day"

    def reported(x: dict, ring: int, first: bool) -> str:
        if not x["n"]:
            return ""
        if not x["reporting"]:
            return f"none of those within {ring} mi reported"
        some = x["zero"] and x["zero"] < x["reporting"]
        zeros = (f" ({x['zero']:,} of the {x['reporting']:,} reported only zeros)" if some
                 else (" (each of them only zeros)" if x["zero"] else ""))
        if first:
            top = f", into permitted intervals with a median top of {x['top']:,.0f} ft" if x["top"] else ""
            return (f"{x['reporting']:,} of those within {ring} mi reported {x['bbl']:,.0f} bbl of liquid in all"
                    f"{per_day(x['bbl'], True)}{top}{zeros}")
        return (f"{x['reporting']:,} of those within {ring} mi reported {x['bbl']:,.0f} bbl"
                f"{per_day(x['bbl'], False)}{zeros}")

    if not x10["reporting"]:
        out.append(f"none of them reported on Form H-10 for {wtext}")
    else:
        out.append(f"on Form H-10 for {wtext}, ")
        out += [p for p in (reported(x5, 5, True), reported(x10, 10, not x5["reporting"])) if p]
    out.append(f"over the same months the disposal wells within 5 mi reported {disp[5]:,.0f} bbl and those within "
               f"10 mi {disp[10]:,.0f}")
    live = [(d, w) for d, w in rec if w["active"]]
    m, w = live[0] if live else rec[0]
    s = f"the nearest{' active' if w['active'] else ''} is UIC {w['uic']} (API {api(w['api'])}) {dist(m)} away"
    if not w["active"]:
        s += ", its permit not active" + (f" (plugging report {w['plugged']})" if w["plugged"] else "")
    permit = ([f"{w['permit_bbl']:,.0f} bbl/day"] if w["permit_bbl"] else []) + (
        [f"up to {w['permit_psi']:,.0f} psi"] if w["permit_psi"] else []) + (
        [f"into {w['top']:,.0f}–{w['bottom']:,.0f} ft"] if w["top"] and w["bottom"] else [])
    if permit:
        s += ", permitted " + " at ".join(permit[:2]) + (" " + permit[2] if len(permit) > 2 else "")
    months, bbl, psi = h10.get(w["uic"], (0, None, None))
    mtext = f"{months} month{'s' if months != 1 else ''}"
    if months and not bbl:
        s += (f"; it reported zero barrels in each of the {mtext} it filed for {wtext} — reported zeros, not missing "
              "months")
    elif months and bbl:
        avg = bbl / (days if months == span else months * DAYS_PER_MONTH)
        s += (f"; it reported {bbl:,.0f} bbl in the {mtext} it filed for {wtext}, an average {avg:,.0f} bbl a day over "
              "those months")
        if w["permit_bbl"]:
            s += (f" ({avg / w['permit_bbl']:.0%} of its permitted daily volume — a reported figure against a permit "
                  "figure, not spare capacity)")
        if psi:
            s += f", at up to {psi:,.0f} psi"
    else:
        last = latest(w["uic"])
        s += f"; no H-10 month reported for {wtext}" + (f" (latest report {month_text(last)})" if last else "")
    out.append(s)
    return out


def main() -> int:
    ps = qa.parcels(sys.argv[1])
    a, b = window(ps)
    print(f"the rows' window: {month_text(a)} to {month_text(b)}")
    results = []
    for name, p in ps.items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        ws = wells_near(lat, lon)
        h10 = reports([w["uic"] for _d, w in ws], a, b) if any(w["type"] == RECOVERY for _d, w in ws) else {}
        ph = phrases(ws, h10, a, b)
        results.append(qa.compare(name, "enhanced_recovery", p["lines"].get("enhanced_recovery"), ph, silent=not ph))
    return qa.report(results, sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
