"""Re-read the daily-injection row at each golden parcel from TexNet's daily rows, apart from the builder and from the
server's own summaries (round 6, step 54).

TexNet's public map service (maps.texnet.beg.utexas.edu …/injection/Injection/MapServer): the wells (layer 0) within 5 mi
of the centroid, measured here from their surface points, and every daily row (table 1) of each in the window the row
names, recomputed here — days reported, days with a volume, barrels, the median and largest day, the daily maximum
pressure's median and largest and its median in each half of the window; a day at 32,767, 32,768 or 65,535 bbl (a 16-bit
field's edge) is counted apart and left out of the largest day. Since round 9, step 81, only the rows TexNet held on the
row's read date are counted (those it stamped, DateRowAdded, before the next day), as the builder counts them, and the
months after the window are re-read with them exactly. The permit is the Railroad Commission's UIC record
(data.texas.gov givw-z9t4) by the UIC number TexNet gives. TLS verifies against certifi's Mozilla roots (TexNet's chain
ends at emSign Root CA - G1) and the proxy's CA. No operator, lease or well name is read.

    python3 platform/qa/daily_injection_check.py platform/etl/golden/oilfield_parcels.json OUT.json
"""
import datetime as dt
import json
import re
import statistics
import sys
import urllib.parse
from decimal import ROUND_HALF_UP, Decimal
from typing import cast

import qa_common as qa

SERVICE = "https://maps.texnet.beg.utexas.edu/arcgis/rest/services/injection/Injection/MapServer"
CAPPED = (32767, 32768, 65535)
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def hu(x: float) -> str:
    """A whole number rounded half up, with commas: 24,624.5 bbl is 24,625."""
    return f"{int(Decimal(str(x)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)):,}"


def pct(x: float) -> str:
    v = int(Decimal(str(x * 100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return f"{x * 100:.1f}%" if v == 100 and abs(x - 1) > 1e-9 else f"{v}%"


def query(layer: int, ctx, **params) -> list[dict]:
    out, off = [], 0
    while True:
        d = qa.get_json(f"{SERVICE}/{layer}/query?" + urllib.parse.urlencode({**params, "resultOffset": off, "resultRecordCount": 2000, "f": "json"}), context=ctx)
        if "error" in d:
            raise RuntimeError(f"TexNet layer {layer}: {d['error']}")
        page = [f["attributes"] for f in d.get("features") or []]
        out += page
        if not d.get("exceededTransferLimit") or not page:
            return out
        off += len(page)


def window(line: str) -> tuple[dt.date, dt.date, str]:
    m = cast(re.Match, re.search(r"for (\w+) (\d{4}) to (\w+) (\d{4})", line or ""))   # every row names its window
    a = dt.date(int(m.group(2)), MONTHS.index(m.group(1)) + 1, 1)
    last = dt.date(int(m.group(4)), MONTHS.index(m.group(3)) + 1, 1)
    b = (last.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return a, b, f"{m.group(1)} {m.group(2)} to {m.group(3)} {m.group(4)}"


def half_text(a: dt.date, b: dt.date) -> tuple[dt.date, str, str]:
    mid = dt.date(b.year - (1 if b.month <= 6 else 0), (b.month - 7) % 12 + 1, 1)
    e1, e2 = mid - dt.timedelta(days=1), b - dt.timedelta(days=1)
    t1 = f"{MONTHS[a.month - 1]} {a.year} to {MONTHS[e1.month - 1]} {e1.year}"
    t2 = (f"{MONTHS[mid.month - 1]} to {MONTHS[e2.month - 1]} {e2.year}" if mid.year == e2.year else f"{MONTHS[mid.month - 1]} {mid.year} to {MONTHS[e2.month - 1]} {e2.year}")
    return mid, t1, t2


# Round 9, step 81: the rows TexNet held on the day the row was read — those it stamped (DateRowAdded) before the day after
# the read date the row gives — as the builder counts them. Set for each parcel from its row; None reads every row.
ADDED_BEFORE: dt.date | None = None
READ = re.compile(r"summarized on TexNet's server, read (\d{4}-\d{2}-\d{2})")


def _added(where: str) -> str:
    return where + (f" AND DateRowAdded < DATE '{ADDED_BEFORE.isoformat()}'" if ADDED_BEFORE else "")


def rows(ctx, wid: int, a: dt.date, b: dt.date) -> list[tuple]:
    where = _added(f"WellId = {int(wid)} AND InjectionDate >= DATE '{a.isoformat()}' AND InjectionDate < DATE '{b.isoformat()}'")
    out = []
    for r in query(1, ctx, where=where, outFields="InjectionDate,VolumeInjectedBBL,InjectionPressureMaxPSIG", orderByFields="InjectionDate"):
        day = dt.datetime.fromtimestamp(r["InjectionDate"] / 1000, dt.timezone.utc).date()
        out.append((day, float(r.get("VolumeInjectedBBL") or 0), float(r.get("InjectionPressureMaxPSIG") or 0)))
    return out


SO_FAR = re.compile(r"for the months since, reported so far, not complete and in no total: (.*?)(?:; [a-z]| \(TexNet|$)")
SO_FAR_ITEM = re.compile(r"(\w+) (\d{4}) ([\d,]+) bbl \(([\d.]+)% of TexNet's wells in\)")


def _month_wells(ctx, a: dt.date, e: dt.date) -> set:
    rows_ = query(1, ctx, where=_added(f"InjectionDate >= DATE '{a.isoformat()}' AND InjectionDate < DATE '{e.isoformat()}'"),
                  groupByFieldsForStatistics="WellId", orderByFields="WellId",
                  outStatistics=json.dumps([{"statisticType": "count", "onStatisticField": "Id", "outStatisticFieldName": "n"}]))
    return {int(r["WellId"]) for r in rows_ if r.get("WellId") is not None}


def so_far(line: str, near: list, b: dt.date, ctx) -> str | None:
    """The row's months after the window, re-read (round 9, step 81): each month's barrels from the wells within 5 mi, and
    the share of the wells that reported in the window's last month that have reported for it, both from the rows TexNet
    held on the row's read date (ADDED_BEFORE), so the phrase is given exactly as read. (Before that cut-off, a figure at
    or above the row's was given as the row gave it, since reports only arrive; a row whose months all read 0 bbl, as the
    first build of step 81 gave them with the wells' figures dropped, would have passed.)"""
    m = SO_FAR.search(line or "")
    if not m:
        return None
    last = (b - dt.timedelta(days=1)).replace(day=1)
    ref = _month_wells(ctx, last, b)
    parts = []
    for mon, yr, bbl_t, pct_t in SO_FAR_ITEM.findall(m.group(1)):
        a = dt.date(int(yr), MONTHS.index(mon) + 1, 1)
        e = (a.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        live = sum(r[1] for _d, x in near for r in rows(ctx, x["Id"], a, e) if r[1] > 0)
        share = len(_month_wells(ctx, a, e) & ref) / len(ref) if ref else 0.0
        parts.append(f"{mon} {yr} {hu(live)} bbl ({pct(share)} of TexNet's wells in)")
    return "for the months since, reported so far, not complete and in no total: " + ", ".join(parts)


def capped_aside(capped: list) -> str:
    """The row's aside on the days a well reported at the edge of a 16-bit field's range, whole (2026-12-13); '' with
    none."""
    if not capped:
        return ""
    seen = [hu(q) for q in sorted(set(capped))]
    at = seen[0] if len(seen) == 1 else ", ".join(seen[:-1]) + " or " + seen[-1]
    one = len(capped) == 1
    what = ("a possible capped entry, counted apart and never as a day" if one else
            "possible capped entries, counted apart and never as days")
    return (f" (leaving out {len(capped):,} day{'' if one else 's'} reported at {at} bbl, at the edge of a 16-bit "
            f"field's range: {what} over the permit)")


def phrases(lat: float, lon: float, line: str, ctx) -> list[str]:
    global ADDED_BEFORE
    a, b, wtext = window(line)
    rd = READ.search(line or "")
    ADDED_BEFORE = dt.date.fromisoformat(rd.group(1)) + dt.timedelta(days=1) if rd else None
    s, w, n, e = qa.box(lat, lon, 5.0)
    wells = query(0, ctx, where="1=1", geometry=f"{w},{s},{e},{n}", geometryType="esriGeometryEnvelope", inSR="4326",
                  spatialRel="esriSpatialRelIntersects", outFields="Id,UICNumber,APINumber,SurfaceLatitude,SurfaceLongitude", returnGeometry="false")
    near = sorted((qa.hav(lat, lon, x["SurfaceLatitude"], x["SurfaceLongitude"]), x) for x in wells if x.get("SurfaceLatitude") is not None)
    near = [(d, x) for d, x in near if d <= 5 * qa.MILE]
    if not near:
        return []
    days = {x["Id"]: rows(ctx, x["Id"], a, b) for _, x in near}
    rep = sum(1 for v in days.values() if v)
    vol = sum(1 for v in days.values() if any(r[1] > 0 for r in v))
    total = sum(r[1] for v in days.values() for r in v)
    k = len(near)
    out = [f"{k} disposal well{'s' if k != 1 else ''} within 5 mi of the centroid report{'s' if k == 1 else ''} daily volume and pressure to the Railroad Commission through TexNet",
           f"for {wtext}, {rep} reported, {vol} with a volume, {hu(total)} bbl in all"]
    sf = so_far(line, near, b, ctx)                # the months since the window (round 9, step 81)
    if sf:
        out.append(sf)
    d, x = near[0]
    r = days[x["Id"]]
    api = str(x.get("APINumber") or "")
    s0 = f"the nearest, UIC {x['UICNumber']} (API 42-{api[:3]}-{api[3:]}), {d / qa.MILE:.1f} mi away, reported {len(r)} days"
    if r and r[0][0] > a:                          # a well that began reporting inside the window (round 8, step 72)
        s0 += f" from {r[0][0].isoformat()}"
    if r and r[-1][0] < b - dt.timedelta(days=1):
        s0 += f" to {r[-1][0].isoformat()}"
    v = [q[1] for q in r if q[1] > 0]
    capped = [q for q in v if q in CAPPED]
    uncapped = [q for q in v if q not in CAPPED]
    if not v:
        s0 += ", every one a zero volume"
    else:
        s0 += f", {len(v)} with a volume: {hu(sum(v))} bbl in all, a median {hu(statistics.median(v))} bbl a day on those days and at most {hu(max(uncapped))}"
        s0 += capped_aside(capped)
    out.append(s0)
    p = [q[2] for q in r if q[2] > 0]
    mid, t1, t2 = half_text(a, b)
    if p:
        if min(p) == max(p):
            out.append(f"its daily maximum pressure {hu(p[0])} psig on every day it gave one")
        else:
            p1 = [q[2] for q in r if q[2] > 0 and q[0] < mid]
            p2 = [q[2] for q in r if q[2] > 0 and q[0] >= mid]
            s1 = f"its daily maximum pressure {hu(statistics.median(p))} psig at the median and {hu(max(p))} at most"
            if p1 and p2:
                s1 += f", its median moving from {hu(statistics.median(p1))} psig ({t1}) to {hu(statistics.median(p2))} ({t2})"
            out.append(s1)
    permit = qa.soda("givw-z9t4", {"$select": "uic_number,bbl_vol_inj,max_liq_inj_pressure", "$where": f"uic_number = '{x['UICNumber']}'"})
    if permit:
        pb, pp = float(permit[0].get("bbl_vol_inj") or 0), float(permit[0].get("max_liq_inj_pressure") or 0)
        head = f"set against its UIC permit in the Commission's records — {hu(pb)} bbl a day, {hu(pp)} psi at the surface — "
        bits = []

        def above(n, of):
            # the days over a limit, as the row words them: a day at a possible capped value is never one (round 8, step
            # 72, the first window to put a nearest well's volume above its permit)
            return "" if not n else (f", the only day of {of:,} above it" if n == 1 else f", on {n:,} of {of:,} days above it")
        if v and pb:
            bits.append(f"the median day's volume is {pct(statistics.median(v) / pb)} of the permitted volume and the largest day's {pct(max(uncapped) / pb)}"
                        + above(sum(1 for q in uncapped if q > pb), len(v))
                        + (f", leaving out the {len(capped)} day{'s' if len(capped) != 1 else ''} at a possible capped value" if capped else ""))
        if p and pp:
            if min(p) == max(p):
                bits.append(f"the daily maximum pressure is {pct(p[0] / pp)} of the permitted pressure on every day it gave one")
            else:
                bits.append(f"the median daily maximum pressure is {pct(statistics.median(p) / pp)} of the permitted pressure and the largest {pct(max(p) / pp)}"
                            + above(sum(1 for q in p if q > pp), len(p)))
        out.append(head + ", and ".join(bits))
    return out


def main() -> int:
    ctx = qa.mozilla_context()
    results = []
    for name, p in qa.parcels(sys.argv[1]).items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        line = p["lines"].get("daily_injection")
        ph = phrases(lat, lon, line, ctx) if line else []
        results.append(qa.compare(name, "daily_injection", line, ph, silent=not ph))
    return qa.report(results, sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
