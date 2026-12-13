"""The UIC clause of the disposal-wells row re-read at each golden parcel from the Railroad Commission's tables on the
Texas Open Data Portal, apart from build_uic.py and uic.py (the catch-up merge of 2026-12-12):

    givw-z9t4  RRC-UIC well location: the disposal wells (W-14 and H-1, types 1 and 2) within 5 mi, measured here, by
               named fields only: the UIC and API numbers, the type, the activated flag, the W-3 plugging date, the
               permitted volume, pressure and interval and the NAD83 position, never the operator, lease, well or field
    qq2j-f2zm  RRC-UIC H10 Injection Monitoring, summed by the portal for those wells over the window the row names
               (so a window that has moved on since is not read as a difference), and whether any H-10 a well has
               filed marks it commercial
    qxfy-wcfs  the bottom-hole pressure tests those wells have filed: each well's latest that gives a gradient, by
               its date and then the later report of a day (since 2026-12-13)

It writes the clause's statements as the row words them: the wells within 5 mi with their kinds, active permits and
commercial marks, those that reported in the window and their barrels; the nearest active well's permit beside its
months and barrels; and how many have filed a bottom-hole pressure test, with the span of their latest gradients and
the years they were measured. A well is active where its permit is active and no plugging date is given.
`viewer_check.py` reads the row's map points; this reads the records the map leaves out. A parcel whose row carries
no such clause agrees when the table holds no disposal well within 5 mi.

    python3 platform/qa/disposal_uic_check.py platform/etl/golden/oilfield_parcels.json OUT.json
"""
from __future__ import annotations

import datetime as dt
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa  # noqa: E402

WELLS, H10, BHP = "givw-z9t4", "qq2j-f2zm", "qxfy-wcfs"
FRESH_PSI_FT = 0.433                  # a column of fresh water, which the row sets the gradients against
FIELDS = ("uic_number", "api_no", "uic_type_injection", "activated_flag", "w3_plugged_date", "bbl_vol_inj",
          "max_liq_inj_pressure", "top_inj_zone", "bot_inj_zone", "latitude_nad83", "longitude_nad83")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
RADIUS_MI = 5.0
DAYS_PER_MONTH = 365.25 / 12          # the average month, for a well that reported only some of the window's months


def num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def api(s: str) -> str:
    if len(s) == 8 and s.isdigit():
        return "not given" if s[3:] == "00000" else f"42-{s[:3]}-{s[3:]}"
    return s or "not given"


def dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / qa.MILE:,.1f} mi"


def window(line: str | None) -> tuple[dt.date, dt.date] | None:
    """The first days of the first and last months the row names for its H-10 reports."""
    m = re.search(r"reported on Form H-10 for (\w+) (\d{4}) to (\w+) (\d{4})", line or "")
    if not m or m.group(1) not in MONTHS or m.group(3) not in MONTHS:
        return None
    return (dt.date(int(m.group(2)), MONTHS.index(m.group(1)) + 1, 1),
            dt.date(int(m.group(4)), MONTHS.index(m.group(3)) + 1, 1))


def wells_near(lat: float, lon: float) -> list[dict]:
    """The disposal wells within 5 mi, nearest first."""
    s, w, n, e = qa.box(lat, lon, RADIUS_MI)
    where = (f"uic_type_injection in (1, 2) AND latitude_nad83 between {s:.6f} and {n:.6f} "
             f"AND longitude_nad83 between {w:.6f} and {e:.6f}")
    out = []
    for r in qa.soda(WELLS, {"$select": ",".join(FIELDS), "$where": where, "$order": "uic_number"}):
        la, lo, t = num(r.get("latitude_nad83")), num(r.get("longitude_nad83")), num(r.get("uic_type_injection"))
        if la is None or lo is None or t is None or int(t) not in (1, 2):
            continue
        d = qa.hav(lat, lon, la, lo)
        if d <= RADIUS_MI * qa.MILE:
            plugged = str(r.get("w3_plugged_date") or "").strip()
            out.append({"m": d, "uic": str(r.get("uic_number") or "").strip(),
                        "api": str(r.get("api_no") or "").strip(), "type": int(t), "plugged": plugged[:10] or None,
                        "active": r.get("activated_flag") in (True, "true", "True", "1") and not plugged,
                        "bbl_day": num(r.get("bbl_vol_inj")), "psi": num(r.get("max_liq_inj_pressure")),
                        "top": num(r.get("top_inj_zone")), "bottom": num(r.get("bot_inj_zone"))})
    out.sort(key=lambda x: (x["m"], x["uic"]))
    return out


def reports(uics: list[str], a: dt.date, b: dt.date) -> tuple[dict, dict]:
    """({uic: {months, bbl}} over the window, {uic: 1 or 0} commercial on any H-10), each summed by the portal."""
    h: dict = {}
    com: dict = {}
    for i in range(0, len(uics), 100):
        part = ",".join(f"'{u}'" for u in uics[i:i + 100])
        for r in qa.soda(H10, {"$select": "uic_no, count(*) as months, sum(vol_liq) as bbl",
                               "$where": f"uic_no in ({part}) AND formatted_date >= '{a.isoformat()}T00:00:00' AND "
                                         f"formatted_date <= '{b.isoformat()}T00:00:00'", "$group": "uic_no"}):
            h[r["uic_no"]] = {"months": int(r.get("months") or 0), "bbl": num(r.get("bbl")) or 0.0}
        for r in qa.soda(H10, {"$select": "uic_no, max(commercial) as com", "$where": f"uic_no in ({part})",
                               "$group": "uic_no"}):
            com[r["uic_no"]] = 1 if (num(r.get("com")) or 0) else 0
    return h, com


def gradients(uics: list[str]) -> list[tuple[float, str]]:
    """[(gradient psi/ft, the day it was measured)]: each well's latest bottom-hole pressure test that gives one."""
    out = []
    for i in range(0, len(uics), 100):
        part = ",".join(f"'{u}'" for u in uics[i:i + 100])
        latest: dict = {}
        for r in qa.soda(BHP, {"$select": "uic_no,report_id,report_conducted_date,gradient_psi_ft",
                               "$where": f"uic_no in ({part})"}):
            g = num(r.get("gradient_psi_ft"))
            if not g:
                continue
            report = int(re.sub(r"\D", "", str(r.get("report_id") or "")) or 0)
            d = (str(r.get("report_conducted_date") or "")[:10], report)
            if r["uic_no"] not in latest or d >= latest[r["uic_no"]][0]:
                latest[r["uic_no"]] = (d, g)
        out += [(g, d[0]) for d, g in latest.values()]
    return out


def tests_phrase(grads: list[tuple[float, str]]) -> list[str]:
    """The row's statement of the bottom-hole pressure tests filed; [] with none."""
    if not grads:
        return []
    n, lo, hi = len(grads), min(g for g, _d in grads), max(g for g, _d in grads)
    span = f"{lo:.2f} psi/ft" if round(lo, 2) == round(hi, 2) else f"{lo:.2f}–{hi:.2f} psi/ft"
    ys = sorted({d[:4] for _g, d in grads if d})
    yrs = "" if not ys else f" (measured {ys[0]})" if ys[0] == ys[-1] else f" (measured {ys[0]}–{ys[-1]})"
    latest = f"its latest pressure gradient {span}" if n == 1 else f"the latest pressure gradient of each {span}"
    return [f"{n:,} {'has' if n == 1 else 'have'} filed a bottom-hole pressure test, {latest}{yrs}, against "
            f"{FRESH_PSI_FT} psi/ft for a column of fresh water"]


def days(months: int, a: dt.date, b: dt.date) -> float:
    """The window's own days for a well that reported every month of it, else the average month's for each."""
    if months != (b.year - a.year) * 12 + b.month - a.month + 1:
        return months * DAYS_PER_MONTH
    return ((b.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - a).days


def phrases(near: list[dict], h: dict, com: dict, a: dt.date, b: dt.date,
            grads: list[tuple[float, str]] | None = None) -> tuple[list[str], dict]:
    wtxt = f"{MONTHS[a.month - 1]} {a.year} to {MONTHS[b.month - 1]} {b.year}"
    w14, h1 = sum(1 for x in near if x["type"] == 1), sum(1 for x in near if x["type"] == 2)
    active, ncom = sum(1 for x in near if x["active"]), sum(1 for x in near if com.get(x["uic"]))
    rep = [x for x in near if h.get(x["uic"], {}).get("months")]
    bbl = sum(h[x["uic"]]["bbl"] for x in rep)
    kinds = ", ".join(k for k in (f"{w14:,} W-14 into a nonproductive zone" if w14 else "",
                                  f"{h1:,} H-1 into a productive zone" if h1 else "") if k)
    held = (f"the Commission's UIC records hold {len(near):,} disposal well{'s' if len(near) != 1 else ''} "
            f"within 5 mi ({kinds}), {active:,} with an active permit"
            + (f", {ncom:,} marked commercial on at least one H-10 report" if ncom else "")
            + f"; {len(rep):,} reported on Form H-10 for {wtxt}, {bbl:,.0f} bbl in all")
    live = [x for x in near if x["active"]]
    x = live[0] if live else near[0]
    kind = ("a W-14 disposal well (into a nonproductive zone)" if x["type"] == 1 else
            "an H-1 disposal well (into a productive zone)")
    s = (f"the nearest{' active' if x['active'] else ''} is UIC {x['uic']} (API {api(x['api'])}) {dist(x['m'])} away, "
         f"{kind}")
    if not x["active"]:
        s += ", its permit not active" + (f" (plugging report {x['plugged']})" if x["plugged"] else "")
    permit = []
    if x["bbl_day"]:
        permit.append(f"{x['bbl_day']:,.0f} bbl/day")
    if x["psi"]:
        permit.append(f"up to {x['psi']:,.0f} psi")
    if x["top"] and x["bottom"]:
        permit.append(f"into {x['top']:,.0f}–{x['bottom']:,.0f} ft")
    if permit:
        s += ", permitted " + " at ".join(permit[:2]) + (" " + permit[2] if len(permit) > 2 else "")
    hx = h.get(x["uic"], {"months": 0, "bbl": 0.0})
    months = f"{hx['months']} month{'s' if hx['months'] != 1 else ''}"
    avg = None
    if hx["months"] and not hx["bbl"]:
        s += f"; it reported zero barrels in each of the {months} it filed for {wtxt}"
    elif hx["months"]:
        avg = hx["bbl"] / days(hx["months"], a, b)
        s += (f"; it reported {hx['bbl']:,.0f} bbl in the {months} it filed for {wtxt}, an average {avg:,.0f} bbl "
              "a day over those months")
    else:
        s += f"; no H-10 month reported for {wtxt}"
    read = {"wells": len(near), "w14": w14, "h1": h1, "active": active, "commercial": ncom, "reporting": len(rep),
            "bbl": bbl, "window": wtxt, "nearest": {**x, **hx, "average_bbl_a_day": avg},
            "bottom_hole_pressure_tests": len(grads or [])}
    return [held, s] + tests_phrase(grads or []), read


def main() -> int:
    results = []
    for name, p in qa.parcels(sys.argv[1]).items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        line = p["lines"].get("disposal_wells")
        near = wells_near(lat, lon)
        win = window(line)
        if not near or not win:
            # no clause to hold: the row agrees when it names no window and the table holds no disposal well in reach
            results.append({"parcel": name, "row": "disposal_wells", "silent_as_read": not near,
                            "row_silent": win is None, "agrees": (not near) == (win is None),
                            "read": {"wells": len(near)}})
            continue
        h, com = reports([x["uic"] for x in near], *win)
        ph, read = phrases(near, h, com, *win, grads=gradients([x["uic"] for x in near]))
        results.append({**qa.compare(name, "disposal_wells", line, ph), "read": read})
    return qa.report(results, sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
