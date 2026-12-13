"""Re-read the disposal-site screen at each golden parcel from the Railroad Commission's tables on the Texas Open Data
Portal, apart from the builder (round 6, step 54):

    givw-z9t4  the county's RRC district (the district code most of its UIC records carry, by the API county code), and
               the disposal wells (W-14 and H-1, types 1 and 2) within 5 mi, measured here
    qq2j-f2zm  their Form H-10 months and barrels over the window the row names
    qxfy-wcfs  each one's latest bottom-hole pressure gradient, where it has filed one
    uumf-5r4y, wfzn-9fje, u9m4-xnh6  the bottom spots within ½ mi and 2 mi and their records (qa_wells.py)

The earthquakes and the Seismic Response Area the row also names are read by seismicity_check.py and sra_check.py. No
operator or lease is read. Writes the row's figures as the row phrases them and says which the row as rendered carries.

    python3 platform/qa/swd_screen_check.py platform/etl/golden/oilfield_parcels.json data/boundaries/tx_counties.geojson OUT.json
"""
import json
import re
import sys

import qa_common as qa
import qa_wells as qw

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def district(fips3: str) -> str | None:
    rows = qa.soda("givw-z9t4", {"$select": "district_code, count(*) as n", "$where": f"starts_with(api_no, '{fips3}')", "$group": "district_code"})
    rows = [r for r in rows if r.get("district_code")]
    return max(rows, key=lambda r: int(r["n"]))["district_code"].lstrip("0") if rows else None      # "08" is District 8


def window(line: str) -> tuple[str, str] | None:
    m = re.search(r"on Form H-10 for (\w+) (\d{4}) to (\w+) (\d{4})", line or "")
    if not m:
        return None
    a = f"{m.group(2)}-{MONTHS.index(m.group(1)) + 1:02d}-01T00:00:00"
    b = f"{m.group(4)}-{MONTHS.index(m.group(3)) + 1:02d}-01T00:00:00"
    return a, b


def pressure_phrase(grads: list[float]) -> str:
    """The row's statement of the reservoir pressure measured at the disposal wells near, whole (2026-12-13)."""
    lo, hi, k = min(grads), max(grads), len(grads)
    span = f"{lo:.2f} psi/ft" if round(lo, 2) == round(hi, 2) else f"{lo:.2f}–{hi:.2f} psi/ft"
    return (f"{k:,} of the disposal wells within 5 mi {'has measured it' if k == 1 else 'have measured theirs'}, "
            f"the latest at {span} — at {'that well' if k == 1 else 'those wells'}, not here")


def disposal(lat: float, lon: float, line: str) -> list[str]:
    s, w, n, e = qa.box(lat, lon, 5.0)
    wells = qa.soda("givw-z9t4", {"$select": "uic_number,uic_type_injection,latitude_nad83,longitude_nad83",
                                  "$where": f"latitude_nad83 between {s:.6f} and {n:.6f} and longitude_nad83 between {w:.6f} and {e:.6f}"})
    near = sorted((qa.hav(lat, lon, float(x["latitude_nad83"]), float(x["longitude_nad83"])), x["uic_number"]) for x in wells
                  if str(x.get("uic_type_injection")) in ("1", "2"))
    near = [x for x in near if x[0] <= 5 * qa.MILE]
    out = []
    uics = [u for _, u in near]
    grads = []
    for i in range(0, len(uics), 100):
        inlist = ",".join(f"'{u}'" for u in uics[i:i + 100])
        latest = {}
        for r in qa.soda("qxfy-wcfs", {"$select": "uic_no,report_id,report_conducted_date,gradient_psi_ft", "$where": f"uic_no in ({inlist})"}):
            try:
                g = float(r.get("gradient_psi_ft"))
            except (TypeError, ValueError):
                continue
            if g:                                         # the latest test: by date, then the later report of the same day
                d = (str(r.get("report_conducted_date") or "")[:10], int(re.sub(r"\D", "", str(r.get("report_id") or "")) or 0))
                if r["uic_no"] not in latest or d >= latest[r["uic_no"]][0]:
                    latest[r["uic_no"]] = (d, g)
        grads += [g for _, g in latest.values()]
    if grads:
        out.append(pressure_phrase(grads))
    win = window(line)
    if near and win:
        rep, bbl = 0, 0.0
        for i in range(0, len(uics), 100):
            inlist = ",".join(f"'{u}'" for u in uics[i:i + 100])
            for r in qa.soda("qq2j-f2zm", {"$select": "uic_no, count(*) as months, sum(vol_liq) as bbl",
                                           "$where": f"formatted_date >= '{win[0]}' AND formatted_date <= '{win[1]}' AND uic_no in ({inlist})", "$group": "uic_no"}):
                if int(r.get("months") or 0):
                    rep += 1
                    bbl += float(r.get("bbl") or 0)
        out.append(f"{len(near):,} disposal wells within 5 mi, {rep:,} reporting {bbl:,.0f} bbl on Form H-10")
    return out


def wellbores(lat: float, lon: float) -> list[str]:
    ring = qw.spots(lat, lon, 2.0)
    recs = qw.records([k for _, k in ring])
    half = [x for x in ring if x[0] <= 0.5 * qa.MILE]
    t, r2 = qw.tally(half, recs), qw.tally(ring, recs)
    if not half:
        out = ["no mapped bottom spots lie within it"]
    else:
        toc = f" ({qw.num(t['toc'])} with a top of cement)" if t["casing"] else ""
        tail = f"{qw.num(t['neither'])} with neither" if t["neither"] else "every one with at least one"
        out = [f"{t['n']:,} mapped bottom spots lie within it — {qw.num(t['w3'])} with a W-3 plugging record, {qw.num(t['casing'])} with casing on file{toc}, {tail}"]
    s = f"the 2-mile ring, which looks for unknown and orphaned wells, holds {r2['n']:,}, of which {r2['neither']:,} have no plugging or casing record in the digital files"
    out.append(s + (f" ({r2['no_api']:,} mapped with no API number)" if r2["no_api"] else ""))
    return out


def main() -> int:
    with open(sys.argv[2], encoding="utf-8") as fh:
        fips = {f["properties"]["name"]: f["properties"]["fips"][-3:] for f in json.load(fh)["features"]}
    results = []
    for name, p in qa.parcels(sys.argv[1]).items():
        lat, lon, cty = p["record"]["location.lat"], p["record"]["location.lon"], p["record"]["parcel.county"]
        line = p["lines"].get("swd_screen")
        d = district(fips[cty])
        if d not in ("7C", "8", "8A"):                       # the 2025 Permian review covers these districts only
            results.append({**qa.compare(name, "swd_screen", line, [], silent=True), "district": d})
            continue
        ph = [f"the centroid lies in {cty} County, RRC District {d}"] + disposal(lat, lon, line) + wellbores(lat, lon)
        results.append({**qa.compare(name, "swd_screen", line, ph), "district": d})
    return qa.report(results, sys.argv[3])


if __name__ == "__main__":
    sys.exit(main())
