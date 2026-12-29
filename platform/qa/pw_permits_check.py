"""Re-read the produced-water discharge applications row at each golden parcel at source, apart from the builder
(round 6, step 54).

TCEQ's Pending TPDES Applications page is read live; of its rows only the authorization number, the county, the two
notice dates and the notice packages' links are used — the applicant and facility columns are never read. An industrial
application (WQ000…) in a county whose centre lies west of 98°W (40 CFR 435 Subpart E) and within 100 mi of a golden
parcel is a candidate; its packages are downloaded to a temporary directory and read to text with pdftotext. It is a
produced-water application where its own package says "produced water" (or "produced wastewater") within 300 characters
of an oil and gas, disposal or Part 435 word, and not of seawater. Its points are the latitude and longitude its
application form states and, once TCEQ has drafted the permit, each line of the technical summary's outfall table; an
application is as far as its nearest point. The route the row quotes is looked for in that application's own packages,
word for word. Writes, per parcel, the row's figures as the row phrases them; no applicant, facility, address or
package name is printed or kept.

Until 2026-12-29 it read the form's point alone, which stood in the first notice's package: TCEQ takes that one down
when it posts the second notice, and the reader then told three applications apart from the row that had them placed.

    python3 platform/qa/pw_permits_check.py platform/etl/golden/oilfield_parcels.json data/boundaries/tx_counties.geojson OUT.json
"""
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse

from shapely.geometry import shape

import qa_common as qa

PAGE = "https://www.tceq.texas.gov/permitting/wastewater/pending-permits/tpdes-applications"
HOST = "https://www.tceq.texas.gov"
PW = re.compile(r"(?i)produced\s+(?:waste)?water")
CONTEXT = re.compile(r"(?i)\boil\b|\bgas\b|\b435\b|\bswd\b|saltwater|salt water|disposal|produced\s+water\s+treatment")
NOT_OILFIELD = re.compile(r"(?i)seawater|sea water")
SITE = re.compile(r"La\S{0,2}\s?tude \(N\) In Decimal: *(-?\d{2}\.\d+)[ °]*28\. *"
                  r"Longitude \(W\) In Decimal: *(-?\d{2,3}\.\d+)")
OUTFALL = re.compile(r"^.{0,24}?\s(\d{2}\.\d{4,}) *N +(\d{2,3}\.\d{4,}) *W\s*$")


def cells(row: str) -> list[str]:
    return re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)


def text(c: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", c)).strip()


def iso(c: str) -> str | None:
    m = re.search(r"(\d\d?)/(\d\d?)/(\d{4})", text(c))
    return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None


def links(c: str) -> list[str]:
    return [h if h.startswith("http") else HOST + h for h in re.findall(r'href="([^"]+\.pdf)"', c, re.I)]


def pdf_text(url: str, tmp: str) -> str:
    path = os.path.join(tmp, f"p{abs(hash(url))}.pdf")
    if not os.path.exists(path):
        with open(path, "wb") as fh:
            fh.write(qa.get(url, timeout=600))
    r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=600)
    return r.stdout.decode("utf-8", "replace")


def confirmed(t: str) -> bool:
    flat = re.sub(r"\s+", " ", t)
    for m in PW.finditer(flat):
        w = flat[max(0, m.start() - 300): m.end() + 300]
        if CONTEXT.search(w) and not NOT_OILFIELD.search(w):
            return True
    return False


def outfalls(t: str) -> list[tuple[float, float]]:
    """The points of the technical summary's outfall table: the lines under its heading that end in a north and a west
    figure, up to the first line of prose."""
    out: list[tuple[float, float]] = []
    lines = t.splitlines()
    for i, ln in enumerate(lines):
        if ln.strip() != "OUTFALL LOCATIONS" or out:
            continue
        for row in lines[i + 1:]:
            m = OUTFALL.match(row)
            if m:
                out.append((float(m.group(1)), -float(m.group(2))))
            elif len(row.split()) > 4:
                break
    return out


def status(a: dict) -> str:
    """How far an application has come, by the page's three dates, as the row words it."""
    s = (f"technically complete {a['tech']}" if a["tech"]
         else f"administratively complete {a['admin']}, not yet technically complete")
    return s + (f", a public meeting noticed {a['meeting']}" if a["meeting"] else "")


def main() -> int:
    golden = qa.parcels(sys.argv[1])
    with open(sys.argv[2], encoding="utf-8") as fh:
        cents = {f["properties"]["name"].lower(): shape(f["geometry"]).centroid for f in json.load(fh)["features"]}
    page = qa.get(PAGE).decode("utf-8", "replace")
    apps = []
    for row in re.findall(r"(?is)<tr[^>]*>.*?</tr>", page):
        c = cells(row)
        if len(c) < 6:
            continue
        wq, county = text(c[2]), text(c[3])
        if not re.fullmatch(r"WQ000\d{7}", wq):
            continue
        ce = cents.get(county.lower())
        if ce is None or ce.x >= -98.0:
            continue
        if not any(qa.hav(p["record"]["location.lat"], p["record"]["location.lon"], ce.y, ce.x) <= 100 * qa.MILE for p in golden.values()):
            continue
        apps.append({"wq": wq, "county": county, "admin": iso(c[4]), "tech": iso(c[5]),
                     "meeting": iso(c[6]) if len(c) > 6 else None, "links": links(c[4]) + links(c[5])})
    with tempfile.TemporaryDirectory() as tmp:
        for a in apps:
            t = "\n".join(pdf_text(u, tmp) for u in a["links"])
            a["produced_water"] = confirmed(t)
            a["flat"] = re.sub(r"\s+", " ", t)
            m = SITE.search(a["flat"])
            a["points"] = ([(float(m.group(1)), -abs(float(m.group(2))))] if m else []) + outfalls(t)
    pw = [a for a in apps if a["produced_water"]]
    print(f"{len(apps)} candidate applications read, {len(pw)} confirmed as produced water")
    results = []
    for name, p in golden.items():
        lat, lon, cty = p["record"]["location.lat"], p["record"]["location.lon"], p["record"]["parcel.county"]
        near = sorted(((min(qa.hav(lat, lon, *q) for q in a["points"]), a) for a in pw if a["points"]),
                      key=lambda x: x[0])
        near = [(d, a) for d, a in near if d <= 50 * qa.MILE]
        nosite = [a for a in pw if not a["points"] and a["county"].lower() == cty.lower()]
        line = p["lines"].get("produced_water_permits")
        ph = []
        if near:
            k = len(near)
            ph.append(f"{k} pending application{'s' if k != 1 else ''} to discharge treated produced water within 50 mi of the centroid")
            d, a = near[0]
            ph.append(f"the nearest, {a['wq']} in {a['county']} County, is {d / qa.MILE:.1f} mi away")
            ph.append(status(a))
            quoted = re.search(r'discharge route, in [^"]*words: "([^"]+)"', line or "")
            if quoted and re.sub(r"\s+", " ", quoted.group(1)) in a["flat"]:
                ph.append(f'"{quoted.group(1)}"')
            elif quoted:
                ph.append("a route its packages state word for word")
            for d, a in near[1:]:
                ph.append(f"{a['wq']} in {a['county']} County {d / qa.MILE:.1f} mi ({status(a)})")
        if nosite:
            ph.append(f"{len(nosite)} more in {cty} County ({', '.join(a['wq'] for a in nosite)}) state no coordinate in their application")
        results.append(qa.compare(name, "produced_water_permits", line, ph, silent=not ph))
    return qa.report(results, sys.argv[3])


if __name__ == "__main__":
    sys.exit(main())
