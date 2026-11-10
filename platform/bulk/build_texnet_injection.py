#!/usr/bin/env python3
"""TexNet's Injection Volume Reporting Tool → data/water/texnet_injection.json.gz: the disposal wells that report daily
volume and pressure to the Railroad Commission through TexNet, each with the twelve months to the last one complete by
the rule below summarized.

    python3 platform/bulk/build_texnet_injection.py [--months 12]

THE WINDOW. Operators report a month's daily rows after it ends, and RRC's notice sets no day of the month for it, so the
month just past is still coming in for weeks. Read 2026-11-02, October held 18 of the 678 wells that reported September,
and September 91.8% of August's. So the window ends at the last complete month, by a rule the store records: a month is
complete when at least 95% of the wells that reported in the month before it have reported in it (from 2025-07 to
2026-07 each month held 96.4 to 99.6% of the one before, but for July 2025's 93.8%). Until 2026-11-02 the window was the
twelve calendar months before the month of the build, and run early in a month it ended on one no operator near the
golden parcels had reported (oilfield-water round 8, step 72).

Complete is the rule's word, not TexNet's: no month is ever closed. TexNet dates each row it adds (DateRowAdded), and
read back that way to the 18 build days from 2025-09-03 to 2026-05-20 (the 3rd and the 20th, each month), the rule
ended the window two to five months before the build, at a month that then held a median 95.1% of the wells it holds
now, of the wells TexNet already held (85.9% at the lowest, in the spring of 2026). Some operators report several months
at once, months late, and the same wells missing from two months running is what a month-to-month rule cannot see.
Wells that join TexNet later also load their back months. So the window's volume as built was 93.2 to 95.7% of what
TexNet holds for it now. A 96% share did not raise the lowest, and 97% left 7 of the 18 builds with no month to end
on; a fixed lag of five or six months raised the lowest to about 91% only by holding the window that far behind.

SOURCE. The tool (injection.texnet.beg.utexas.edu, run by the Bureau of Economic Geology's TexNet for the Railroad
Commission) holds the daily volume and surface pressure operators report under RRC's notice of December 19, 2023: new and
amended Permian disposal permits, and existing Permian disposal wells permitted at 5,000 bbl/day or more. Its public map
service (maps.texnet.beg.utexas.edu/arcgis/rest/services/injection/Injection/MapServer) serves the wells (layer 0) and the
daily rows (table 1) with no account. The rows are summarized per well on the server — counts, sums, medians, maxima — so
no daily row is downloaded. The tool says it "exists to allow well operators in Texas to share information regarding
injection ... and for stakeholders, including scientists, regulators and the public, to get access to those data", that
its data are "provided entirely by third-party well operators" and that TexNet "is unable to verify the accuracy" of
them; it gives them "as is".

TLS. TexNet's certificates chain to emSign Root CA - G1, which is in Mozilla's root list but not this image's trust store,
so requests verify against the proxy's CA bundle joined to certifi's Mozilla roots. Verification is never turned off.

WHAT IS KEPT, per well: TexNet's well id, the UIC number, the API number (written with Texas's 42), the UIC type, county,
RRC district, the surface point, the injection interval, MSIP and TotalBPDMax as TexNet carries them (TotalBPDMax kept by
TexNet's own name and never called a permit: the layer does not say what it is), the most recent injection interval and
formation, the first and last day it holds and how many daily rows; and for the
window: the days reported, the days with a volume, the barrels in all, the median and largest daily volume on the days
with one, the median and largest daily maximum pressure, the median daily maximum pressure in each half of the window,
and the last day reported. Not read: operator, lease name, lease number, well number. A well whose point lies more than
a mile outside the county TexNet gives it is kept and flagged, and never measured from.

AGAINST THE PERMIT. Each well is joined to its UIC permit in the Commission's records (platform/etl/uic.py over
data/water/uic_wells.json.gz): by its UIC number as TexNet gives it, else by its API number, never padded — TexNet gives
one well's number a digit short, and the padded number is a different well. The permit's daily volume and surface
pressure are kept beside the well, and for a well whose largest day went above either, TexNet's server counts the days
that did. Read 2026-10-30, 106 of the 739 wells with a volume had a largest day above the permitted volume, some by
twenty times and one with its median above it, which a day's injection is unlikely to be and an entry error can be: a
count of the days says which it looks like, without this store deciding.

POSSIBLE CAPPED VALUES. A day reported at 32,767, 32,768 or 65,535 bbl — the largest a signed 16-bit field holds, the next
value, and the largest an unsigned one holds — may be a field's cap or overflow rather than a day's injection: one Yoakum
County well's only day over its permit is exactly 32,768 bbl, every other day 12,911 bbl or less. Such days are counted
apart, on the server, for every well: never as days over the permit, and left out of the largest day set against it
(bbl_max_uncapped). They stay in the days, the barrels in all and the median as the operator reported them.

WHAT IT IS NOT. What operators reported injecting on those days: not a capacity, not a permit, and not verified by TexNet.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import gzip
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from positions import keep  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "texnet_injection.json.gz")
SERVICE = "https://maps.texnet.beg.utexas.edu/arcgis/rest/services/injection/Injection/MapServer"
TOOL = "https://injection.texnet.beg.utexas.edu/"
PROXY_CA = "/root/.ccr/ca-bundle.crt"
PAGE = 2000
CONFLICT_MI = 1.0
MILE_M = 1609.344
WELL_FIELDS = ("Id", "UICNumber", "APINumber", "UICType", "InjectionTopInterval", "InjectionBottomInterval", "MSIP",
               "TotalBPDMax", "SurfaceLatitude", "SurfaceLongitude", "CountyName", "RRCDistrict", "FormationName",
               "InjectionCount", "FirstInjection", "LastInjection", "MostRecentInjectionIntervalTop",
               "MostRecentInjectionIntervalBottom")
NOT_READ = ("LeaseName", "LeaseNumber", "WellNumber", "OperatorId")
FIELDS = ["well_id", "uic", "api10", "uic_type", "county", "district", "lat", "lon", "top_ft", "base_ft", "msip_psig",
          "total_bpd_max", "formation", "recent_top_ft", "recent_base_ft", "first_day", "last_day", "rows",
          "days", "days_with_volume", "bbl", "bbl_median", "bbl_max", "psi_median", "psi_max", "psi_median_first_half",
          "psi_median_last_half", "window_last_day", "off_county_mi", "psi_days", "permit_match", "permit_active",
          "permit_bbl_day", "permit_psi", "days_over_permit_bbl", "days_over_permit_psi", "days_at_capped_values",
          "bbl_max_uncapped", "capped_values_seen", "so_far_bbl"]   # so_far_bbl since round 9, step 81
# The largest a signed 16-bit field holds, the next value (2^15) and the largest an unsigned one holds: possible caps.
CAPPED = (32767, 32768, 65535)
NOT_CAPPED = f"VolumeInjectedBBL NOT IN ({', '.join(str(v) for v in CAPPED)})"


def _context() -> ssl.SSLContext:
    """Verification on: the proxy's CA bundle and certifi's Mozilla roots, which hold TexNet's emSign root."""
    import certifi
    ctx = ssl.create_default_context(cafile=certifi.where())
    if os.path.exists(PROXY_CA):
        ctx.load_verify_locations(cafile=PROXY_CA)
    return ctx


def _query(layer: int, ctx, **params) -> dict:
    data = urllib.parse.urlencode({**params, "f": "json"}).encode()
    for attempt in range(4):
        try:
            req = urllib.request.Request(f"{SERVICE}/{layer}/query", data=data, method="POST")
            with urllib.request.urlopen(req, context=ctx, timeout=300) as r:
                out = json.load(r)
            if "error" in out:
                if (out["error"] or {}).get("code") in (403, 407):
                    raise PermissionError(f"layer {layer}: refused ({out['error'].get('code')}), not retried")
                raise RuntimeError(f"layer {layer}: {out['error']}")
            return out
        except PermissionError:
            raise
        except (OSError, RuntimeError) as e:
            if getattr(e, "code", None) in (403, 407):     # a refusal is never retried (round 6's network rule)
                raise
            if attempt == 3:
                raise
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError("unreachable")


def _pages(layer: int, ctx, **params) -> list[dict]:
    rows, offset = [], 0
    while True:
        r = _query(layer, ctx, resultOffset=offset, resultRecordCount=PAGE, **params)
        got = [f["attributes"] for f in r.get("features") or []]
        rows += got
        if len(got) < PAGE and not r.get("exceededTransferLimit"):
            return rows
        offset += len(got)


def _day(ms) -> str | None:
    """A date field (epoch milliseconds, stored at midnight UTC or at midnight Central) as its calendar day."""
    if ms is None:
        return None
    return _dt.datetime.fromtimestamp(ms / 1000, _dt.timezone.utc).date().isoformat()


def _api10(v) -> str | None:
    d = "".join(c for c in str(v or "") if c.isdigit())
    if len(d) == 8:                                    # the tool's API numbers omit Texas's state code
        return "42" + d
    return d[:10] if len(d) >= 10 and d.startswith("42") else None


def _num(v):
    return None if v is None else float(v)


COMPLETE_SHARE = 0.95       # of the month before's wells, for a month to be complete (round 8, step 72)
LOOKBACK_MONTHS = 6         # months read back from the last full one before the rule gives up


def add_months(first: _dt.date, k: int) -> _dt.date:
    """The first day of the month `k` months from the month of `first`."""
    y, m = first.year, first.month + k
    while m > 12:
        y, m = y + 1, m - 12
    while m < 1:
        y, m = y - 1, m + 12
    return _dt.date(y, m, 1)


def month_wells(ctx, first: _dt.date) -> set[int]:
    """The wells with a daily row in the month that starts on `first`, grouped on TexNet's server."""
    rows = _pages(1, ctx, where=_where(first, add_months(first, 1)), groupByFieldsForStatistics="WellId",
                  outStatistics=json.dumps([{"statisticType": "count", "onStatisticField": "Id", "outStatisticFieldName": "days"}]),
                  orderByFields="WellId")
    return {int(r["WellId"]) for r in rows if r.get("WellId") is not None}


def last_complete(today: _dt.date, wells_in, lookback: int = LOOKBACK_MONTHS,
                  share: float = COMPLETE_SHARE) -> tuple[_dt.date, list[dict]]:
    """(the first day of the last complete month, the months read to find it, latest first). A month is complete when at
    least `share` of the wells that reported in the month before it have reported in it; `wells_in(first)` gives a
    month's wells. Stops, writing nothing, when none of the last `lookback` full months is complete."""
    this, seen, read = today.replace(day=1), {}, []

    def got(first):
        if first not in seen:
            seen[first] = set(wells_in(first))
        return seen[first]
    for k in range(1, lookback + 1):
        m = add_months(this, -k)
        cur, before = got(m), got(add_months(m, -1))
        kept = len(cur & before)
        ok = bool(before) and kept >= share * len(before)
        read.append({"month": m.strftime("%Y-%m"), "wells": len(cur), "of_the_month_before": kept,
                     "the_month_before": len(before), "share": round(kept / len(before), 4) if before else None,
                     "complete": ok})
        if ok:
            return m, read
    raise SystemExit(f"none of the last {lookback} full months is complete by the rule ({read}); nothing is written, "
                     "and the store on disk is kept")


# Round 9, step 81: every daily row a build counts was added to TexNet before this day (its own DateRowAdded, a date that
# TexNet stamps on each day's batch), set by build() to the day after the read. A re-read with the same cut-off gets the
# same figures whenever it runs; without it the months still filling could not be re-read at all.
_ADDED_BEFORE: _dt.date | None = None


def _where(a: _dt.date, b: _dt.date, extra: str = "") -> str:
    return (f"InjectionDate >= DATE '{a.isoformat()}' AND InjectionDate < DATE '{b.isoformat()}'" + (f" AND {extra}" if extra else "")
            + (f" AND DateRowAdded < DATE '{_ADDED_BEFORE.isoformat()}'" if _ADDED_BEFORE else ""))


def _stats(ctx, where: str, stats: list[tuple]) -> dict[int, dict]:
    """{WellId: {name: value}} — one grouped statistics query, paged. An output name must not be an SQL word: the server
    refuses "max" with a bare 400."""
    out_stats = []
    for kind, field, name in stats:
        s = {"statisticType": kind, "onStatisticField": field, "outStatisticFieldName": name}
        if kind == "PERCENTILE_CONT":
            s["statisticParameters"] = {"value": 0.5}
        out_stats.append(s)
    rows = _pages(1, ctx, where=where, groupByFieldsForStatistics="WellId", outStatistics=json.dumps(out_stats),
                  orderByFields="WellId")
    return {int(r["WellId"]): r for r in rows if r.get("WellId") is not None}


def _count(ctx, where: str) -> int:
    """The daily rows matching a where clause, counted on the server."""
    return int(_query(1, ctx, where=where, returnCountOnly="true").get("count") or 0)


def permits(wells: list[dict], ctx, a: _dt.date, b: _dt.date) -> dict:
    """Each well's UIC permit beside it (uic.permit), and for a well whose largest day went above the permitted daily
    volume or surface pressure, the days in the window that did, counted on TexNet's server. Returns the join's tally."""
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import uic                                                             # noqa: E402  (platform/etl)
    tally: dict = {"uic": 0, "api": 0, "unmatched": 0, "over_bbl_wells": 0, "over_psi_wells": 0}
    for w in wells:
        hit = uic.permit(w["uic"], w["api10"])
        p, how = hit if hit else ({}, None)
        tally[how or "unmatched"] += 1
        w["permit_match"] = how
        w["permit_active"] = (1 if p.get("active") and not p.get("plugged") else 0) if hit else None
        w["permit_bbl_day"] = _num(p.get("permit_bbl_day")) or None
        w["permit_psi"] = _num(p.get("permit_psi")) or None
        w["days_over_permit_bbl"] = w["days_over_permit_psi"] = None
        if w["permit_bbl_day"] and w["days_with_volume"]:
            w["days_over_permit_bbl"] = (_count(ctx, _where(a, b, f"WellId = {int(w['well_id'])} AND VolumeInjectedBBL > "
                                                                  f"{w['permit_bbl_day']:g} AND {NOT_CAPPED}"))
                                         if (w["bbl_max"] or 0) > w["permit_bbl_day"] else 0)
            tally["over_bbl_wells"] += bool(w["days_over_permit_bbl"])
        if w["permit_psi"] and w["psi_days"]:
            w["days_over_permit_psi"] = (_count(ctx, _where(a, b, f"WellId = {int(w['well_id'])} AND InjectionPressureMaxPSIG > {w['permit_psi']:g}"))
                                         if (w["psi_max"] or 0) > w["permit_psi"] else 0)
            tally["over_psi_wells"] += bool(w["days_over_permit_psi"])
    tally["uic_read"] = uic.meta().get("retrieved")
    return tally


def place(wells: list[dict]) -> dict:
    """Each well's miles outside the county TexNet names (0.0 inside); None where the county or point is unknown."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import county_shapes                                                   # noqa: E402  (platform/bulk)
    names = {n.lower(): n for n in county_shapes.shapes()}
    counts = {"placed": 0, "outside_by_more_than_a_mile": 0, "not_tested": 0}
    for w in wells:
        n = names.get(str(w.get("county") or "").strip().lower())
        if n is None or w.get("lat") is None or w.get("lon") is None:
            w["off_county_mi"] = None
            counts["not_tested"] += 1
            continue
        w["county"] = n
        w["off_county_mi"] = round(county_shapes.shapes()[n].distance_m(w["lon"], w["lat"]) / MILE_M, 2)
        counts["outside_by_more_than_a_mile" if w["off_county_mi"] > CONFLICT_MI else "placed"] += 1
    return counts


def build(months: int = 12, today: _dt.date | None = None) -> dict:
    global _ADDED_BEFORE
    ctx = _context()
    today = today or _dt.date.today()
    _ADDED_BEFORE = today + _dt.timedelta(days=1)          # the rows added by the day of the read, and no later batch
    last, months_read = last_complete(today, lambda first: month_wells(ctx, first))
    b = add_months(last, 1)                                # the day after the window's last
    a = add_months(b, -months)
    mid = add_months(b, -(months // 2)) if months >= 2 else a
    wells_raw = _pages(0, ctx, where="1=1", outFields=",".join(WELL_FIELDS), returnGeometry="false", orderByFields="Id")
    w_all = _stats(ctx, _where(a, b), [("count", "Id", "days"), ("max", "InjectionDate", "last_day")])
    w_vol = _stats(ctx, _where(a, b, "VolumeInjectedBBL > 0"),
                   [("count", "Id", "days"), ("sum", "VolumeInjectedBBL", "bbl"), ("PERCENTILE_CONT", "VolumeInjectedBBL", "bbl_median"),
                    ("max", "VolumeInjectedBBL", "bbl_max")])
    w_psi = _stats(ctx, _where(a, b, "InjectionPressureMaxPSIG > 0"),
                   [("count", "Id", "days"), ("PERCENTILE_CONT", "InjectionPressureMaxPSIG", "psi_median"),
                    ("max", "InjectionPressureMaxPSIG", "psi_max")])
    w_p1 = _stats(ctx, _where(a, mid, "InjectionPressureMaxPSIG > 0"), [("PERCENTILE_CONT", "InjectionPressureMaxPSIG", "psi_median")])
    w_p2 = _stats(ctx, _where(mid, b, "InjectionPressureMaxPSIG > 0"), [("PERCENTILE_CONT", "InjectionPressureMaxPSIG", "psi_median")])
    # grouped by well and value, so a line can name the value it leaves out: [[bbl, days], ...] per well
    w_cap: dict = {}
    for r in _pages(1, ctx, where=_where(a, b, f"VolumeInjectedBBL IN ({', '.join(str(v) for v in CAPPED)})"),
                    groupByFieldsForStatistics="WellId,VolumeInjectedBBL",
                    outStatistics=json.dumps([{"statisticType": "count", "onStatisticField": "Id", "outStatisticFieldName": "days"}]),
                    orderByFields="WellId"):
        if r.get("WellId") is not None and r.get("days"):
            w_cap.setdefault(int(r["WellId"]), []).append([int(_num(r.get("VolumeInjectedBBL")) or 0), int(r["days"])])
    w_unc = _stats(ctx, _where(a, b, f"VolumeInjectedBBL > 0 AND {NOT_CAPPED}"), [("max", "VolumeInjectedBBL", "bbl_max")])
    # Round 9, step 81: the full months after the window, as TexNet holds them so far: each month's wells set against
    # the window's last month, and each well's barrels. Not complete, and in no total and no comparison with a permit.
    this, after, k = today.replace(day=1), [], 0
    while add_months(b, k) < this:
        after.append(add_months(b, k))
        k += 1
    ref = month_wells(ctx, last) if after else set()
    listed = {int(r["Id"]) for r in wells_raw}
    so_far, after_meta = {}, []
    for j, m0 in enumerate(after):
        wm = month_wells(ctx, m0)
        st = _stats(ctx, _where(m0, add_months(m0, 1), "VolumeInjectedBBL > 0"), [("count", "Id", "days"), ("sum", "VolumeInjectedBBL", "bbl")])
        for wid, v in st.items():
            so_far.setdefault(wid, [0.0] * len(after))[j] = _num(v.get("bbl")) or 0.0
        # the barrels of the wells the store lists, as the window's total counts them; rows for wells TexNet's well layer
        # does not list are counted apart (the window counts them in rows_for_unlisted_wells)
        after_meta.append({"month": m0.strftime("%Y-%m"), "wells": len(wm), "of_last_complete_month": len(wm & ref),
                           "share": round(len(wm & ref) / len(ref), 4) if ref else None,
                           "bbl": round(sum((_num(v.get("bbl")) or 0.0) for w, v in st.items() if w in listed)),
                           "bbl_of_wells_not_listed": round(sum((_num(v.get("bbl")) or 0.0) for w, v in st.items() if w not in listed))})
    wells = []
    for r in wells_raw:
        i = int(r["Id"])
        lat, lon = _num(r.get("SurfaceLatitude")), _num(r.get("SurfaceLongitude"))
        al, vo, ps = w_all.get(i) or {}, w_vol.get(i) or {}, w_psi.get(i) or {}
        wells.append({
            "well_id": i, "uic": str(r.get("UICNumber") or "").strip() or None, "api10": _api10(r.get("APINumber")),
            "uic_type": r.get("UICType"), "county": (r.get("CountyName") or "").strip().title() or None,
            "district": (str(r.get("RRCDistrict") or "").strip() or None),
            "lat": keep(lat), "lon": keep(lon),
            "top_ft": _num(r.get("InjectionTopInterval")), "base_ft": _num(r.get("InjectionBottomInterval")),
            "msip_psig": _num(r.get("MSIP")), "total_bpd_max": _num(r.get("TotalBPDMax")),
            "formation": str(r.get("FormationName") or "").strip() or None,
            "recent_top_ft": _num(r.get("MostRecentInjectionIntervalTop")),
            "recent_base_ft": _num(r.get("MostRecentInjectionIntervalBottom")),
            "first_day": _day(r.get("FirstInjection")), "last_day": _day(r.get("LastInjection")), "rows": r.get("InjectionCount"),
            "days": al.get("days") or 0, "days_with_volume": vo.get("days") or 0, "bbl": _num(vo.get("bbl")) or 0.0,
            "bbl_median": _num(vo.get("bbl_median")), "bbl_max": _num(vo.get("bbl_max")),
            "psi_median": _num(ps.get("psi_median")), "psi_max": _num(ps.get("psi_max")), "psi_days": ps.get("days") or 0,
            "psi_median_first_half": _num((w_p1.get(i) or {}).get("psi_median")),
            "psi_median_last_half": _num((w_p2.get(i) or {}).get("psi_median")),
            "window_last_day": _day(al.get("last_day")),
            "days_at_capped_values": sum(n for _v, n in w_cap.get(i, [])),
            "bbl_max_uncapped": _num((w_unc.get(i) or {}).get("bbl_max")),
            "capped_values_seen": sorted(w_cap[i]) if i in w_cap else None,
            "so_far_bbl": so_far.get(i)})
    placed = place(wells)
    joined = permits(wells, ctx, a, b)
    unmatched = sorted(set(w_all) - {w["well_id"] for w in wells})
    meta = {
        "version": "texnet-injection-3",
        "source": "TexNet Injection Volume Reporting Tool (Bureau of Economic Geology for the Railroad Commission)",
        "tool": TOOL, "service": SERVICE,
        "retrieved": today.isoformat(), "built": _dt.date.today().isoformat(),
        "rows_added_before": _ADDED_BEFORE.isoformat(),
        "rows_added_rule": ("every daily row counted here was added to TexNet before this day, by the date TexNet stamps on "
                            "each row it adds (DateRowAdded): the rows TexNet held on the day of the read. A re-read with "
                            "the same cut-off gets the same figures however much TexNet has added since (round 9, step 81)"),
        "window": [a.isoformat(), (b - _dt.timedelta(days=1)).isoformat()], "window_months": months,
        "window_rule": {"rule": (f"the {months} months ending with the last complete one; a month is complete when at least "
                                 f"{COMPLETE_SHARE:.0%} of the wells that reported in the month before it have reported "
                                 "in it, counted on TexNet's server"),
                        "share": COMPLETE_SHARE, "last_complete_month": last.strftime("%Y-%m"),
                        "months_read": months_read,
                        "not_final": ("complete is the rule's word: TexNet keeps adding rows to a month for six months and "
                                      "more (late reports, and wells that join with their back months), so a window's "
                                      "totals grow after it is built; read back on TexNet's own row dates, a window as "
                                      "built held 93.2 to 95.7% of the volume TexNet holds for it five months on and more "
                                      "(round 8, step 72)")},
        "half_split": mid.isoformat(),
        "after_window": {"months": [m0.strftime("%Y-%m") for m0 in after], "by_month": after_meta,
                         "reference_month": last.strftime("%Y-%m"),
                         "rule": ("each full month after the window to the build, as TexNet holds it so far: share is the "
                                  "wells that have reported for it of those that reported in the window's last month; "
                                  "each well's so_far_bbl is its barrels reported for it so far, and a month's bbl the sum "
                                  "of its listed wells' (round 9, step 81)"),
                         "not_complete": ("reported so far, and still filling: kept out of every total, the window's "
                                          "statistics and the comparison with the permit")},
        "wells": len(wells), "wells_reporting_in_window": sum(1 for w in wells if w["days"]),
        "wells_injecting_in_window": sum(1 for w in wells if w["days_with_volume"]),
        "bbl_in_window": round(sum(w["bbl"] for w in wells)),
        "rows_for_unlisted_wells": len(unmatched), "placement": placed,
        "capped_values": {"values": list(CAPPED),
                          "wells": sum(1 for w in wells if w["days_at_capped_values"]),
                          "days": sum(w["days_at_capped_values"] for w in wells),
                          "rule": ("a day reported at one of these values may be a 16-bit field's cap or overflow: counted "
                                   "apart on TexNet's server, never a day over the permit, and left out of the largest day "
                                   "set against it (bbl_max_uncapped); kept in the days, the barrels and the median as "
                                   "reported")},
        "permits": {**joined, "source": "the Railroad Commission's UIC records (data/water/uic_wells.json.gz)",
                    "rule": "by UIC number as TexNet gives it, else by API number where one UIC record carries it; never padded",
                    "days_over": ("counted on TexNet's server, for a well whose largest day went above its permitted daily "
                                  "volume or surface pressure: the days in the window above the limit, a day at a possible "
                                  "capped value (32,767, 32,768 or 65,535 bbl) not among them")},
        "statistics": ("summarized per well on TexNet's server: days reported, days with a volume above zero, barrels in "
                       "all, the median (PERCENTILE_CONT 0.5) and largest daily volume on the days with one; the median and "
                       "largest daily maximum pressure on days with one above zero, and that median in each half of the window"),
        "says": ("the tool exists 'for stakeholders, including scientists, regulators and the public, to get access to those "
                 "data'; its data are 'provided entirely by third-party well operators', TexNet 'is unable to verify the "
                 "accuracy' of them, and it gives them 'as is'"),
        "tls": "verified against the proxy's CA bundle joined to certifi's Mozilla roots (TexNet chains to emSign Root CA - G1)",
        "not_read": list(NOT_READ),
        "placement_rule": f"a well more than {CONFLICT_MI:g} mi outside the county TexNet gives it is kept, flagged and not measured from",
        "is_not": "what operators reported injecting on those days: not a capacity, not a permit, and not verified by TexNet",
        "fields": FIELDS}
    rows = sorted(wells, key=lambda w: (w["county"] or "", w["uic"] or "", w["well_id"]))
    return {"meta": meta, "wells": [[w.get(f) for f in FIELDS] for w in rows]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    doc = build(a.months)
    tmp = a.out + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, a.out)
    m = doc["meta"]
    print(f"{m['wells']:,} TexNet wells; {m['wells_reporting_in_window']:,} reported in {m['window'][0]} to {m['window'][1]}, "
          f"{m['wells_injecting_in_window']:,} with a volume, {m['bbl_in_window']:,} bbl in all; placement {m['placement']} → "
          f"{os.path.relpath(a.out, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
