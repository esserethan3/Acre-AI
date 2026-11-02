"""Re-read the produced-water discharge applications row at each golden parcel at source, apart from the builder
(round 6, step 54).

TCEQ's Pending TPDES Applications page is read live; of its rows only the authorization number, the county, the two
notice dates and the notice packages' links are used — the applicant and facility columns are never read. An industrial
application (WQ000…) in a county whose centre lies west of 98°W (40 CFR 435 Subpart E) and within 100 mi of a golden
parcel is a candidate; its packages are downloaded to a temporary directory and read to text with pdftotext. It is a
produced-water application where its own package says "produced water" (or "produced wastewater") within 300 characters
of an oil and gas, disposal or Part 435 word, and not of seawater. Its site is the latitude and longitude its application
form states. Writes, per parcel, the row's figures as the row phrases them; no applicant, facility, address or package
name is printed or kept.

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
SITE = re.compile(r"La\S{0,2}\s?tude \(N\) In Decimal: *(-?\d{2}\.\d+) *28\. *Longitude \(W\) In Decimal: *(-?\d{2,3}\.\d+)")


def cells(row: str) -> list[str]:
    return re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)


def text(c: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", c)).strip()


def iso(c: str) -> str | None:
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", text(c))
    return f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else None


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
        apps.append({"wq": wq, "county": county, "admin": iso(c[4]), "tech": iso(c[5]), "links": links(c[4]) + links(c[5])})
    with tempfile.TemporaryDirectory() as tmp:
        for a in apps:
            t = "\n".join(pdf_text(u, tmp) for u in a["links"])
            a["produced_water"] = confirmed(t)
            m = SITE.search(re.sub(r"\s+", " ", t))
            a["site"] = (float(m.group(1)), -abs(float(m.group(2)))) if m else None
    pw = [a for a in apps if a["produced_water"]]
    print(f"{len(apps)} candidate applications read, {len(pw)} confirmed as produced water")
    results = []
    for name, p in golden.items():
        lat, lon, cty = p["record"]["location.lat"], p["record"]["location.lon"], p["record"]["parcel.county"]
        near = sorted((qa.hav(lat, lon, *a["site"]), a) for a in pw if a["site"])
        near = [(d, a) for d, a in near if d <= 50 * qa.MILE]
        nosite = [a for a in pw if not a["site"] and a["county"].lower() == cty.lower()]
        ph = []
        if near:
            k = len(near)
            ph.append(f"{k} pending application{'s' if k != 1 else ''} to discharge treated produced water within 50 mi of the centroid")
            d, a = near[0]
            ph.append(f"the nearest, {a['wq']} in {a['county']} County, is {d / qa.MILE:.1f} mi away")
            ph.append(f"administratively complete {a['admin']}, " + (f"technically complete {a['tech']}" if a["tech"] else "not yet technically complete"))
            for d, a in near[1:]:
                ph.append(f"{a['wq']} in {a['county']} County {d / qa.MILE:.1f} mi (administratively complete {a['admin']}")
        if nosite:
            ph.append(f"{len(nosite)} more in {cty} County ({', '.join(a['wq'] for a in nosite)}) state no coordinate in their application")
        results.append(qa.compare(name, "produced_water_permits", p["lines"].get("produced_water_permits"), ph, silent=not ph))
    return qa.report(results, sys.argv[3])


if __name__ == "__main__":
    sys.exit(main())
