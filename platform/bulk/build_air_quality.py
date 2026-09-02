#!/usr/bin/env python3
"""
build_air_quality — EPA's nonattainment designations over Texas, from the
Green Book's county list, drawn on our county boundaries:

    python3 platform/bulk/build_air_quality.py            # fetch + archive + build
    python3 platform/bulk/build_air_quality.py --offline  # rebuild from the archive

    sources/epa/greenbook_ancl_<date>.html   the page as fetched (provenance)
    data/overlays/nonattainment.geojson      one county polygon per designation:
                                             POLLUTANT, STANDARD, AREA, CLASS,
                                             PART (the county is only partly in)

Why the county list and not the Green Book map service: the service times
out on the Dallas-Fort Worth and Houston polygons (500/504 on every query
that returns geometry), and every Texas designation is drawn on county lines
anyway — the page marks the partial counties with an asterisk, and PART
carries that so the popup says "part of the county" rather than asserting.
Why an industrial screen cares: inside a nonattainment area a new MAJOR
source needs emission offsets and LAER under nonattainment NSR, with the
major-source threshold falling by classification. That is permitting cost and
time for an emitting project — not a prohibition, and whether it applies at
all is the project's own emissions, which nothing here knows.
"""
from __future__ import annotations
import glob, html, json, os, re, ssl, sys, urllib.request
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, OVERLAYS                      # noqa: E402

GREEN_BOOK = "https://www3.epa.gov/airquality/greenbook/ancl.html"
ARCHIVE = os.path.join(ROOT, "sources", "epa")
COUNTIES = os.path.join(ROOT, "platform", "app", "tx", "counties.geojson")
_CA = "/root/.ccr/ca-bundle.crt"
# a row, once tags are '|' and whitespace is one space:
#   "8-Hour Ozone (2015) || | | |Dallas-Fort Worth, TX - (Serious)|"
#   "Sulfur Dioxide (2010) || |*| |Rusk and Panola Counties, TX|"      (* = part of the county)
_ROW = re.compile(r"(?P<pollutant>8-Hour Ozone|1-Hour Ozone|Sulfur Dioxide|PM-10|PM-2\.5|Lead|Carbon Monoxide"
                  r"|Nitrogen Dioxide)\s*\((?P<year>\d{4})\)[\s|]*(?P<part>\*?)[\s|]*"
                  r"(?P<area>[^|]+?),\s*(?P<states>[A-Z]{2}(?:-[A-Z]{2})*)(?:\s*-\s*\((?P<cls>[^)]*)\))?\s*\|")


def fetch() -> str:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(GREEN_BOOK, headers={"User-Agent": "Mozilla/5.0 (acre-air)"})
    with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
        text = r.read().decode("utf-8", "replace")
    os.makedirs(ARCHIVE, exist_ok=True)
    with open(os.path.join(ARCHIVE, f"greenbook_ancl_{date.today().isoformat()}.html"), "w", encoding="utf-8") as fh:
        fh.write(text)
    return text


def parse_green_book(page: str) -> list[dict]:
    """Texas rows of the Green Book county list:
    [{county, pollutant, standard, area, cls, part}] — a county appears once per
    designation. Only areas whose state list includes TX are kept, so a Harris
    County in another state never lands here."""
    text = html.unescape(re.sub(r"<[^>]+>", "|", page))
    text = re.sub(r"[ \t\r\n]+", " ", text)
    # The page is grouped by state heading (|TEXAS|, |UTAH| ...). Keep the
    # Texas section only: Dona Ana County sits under NEW MEXICO with the same
    # "El Paso-Las Cruces, NM-TX" area, and the state list alone would keep it.
    head = re.search(r"\|\s*TEXAS\s*\|", text)
    if not head:
        return []
    tail = re.search(r"\|\s*[A-Z][A-Z ]{3,}\s*\|", text[head.end():])
    text = text[head.end(): head.end() + tail.start()] if tail else text[head.end():]
    out = []
    blocks = re.split(r"\|\s*([A-Z][A-Za-z .'\-]+? County)\s*\|", text)
    for county, body in zip(blocks[1::2], blocks[2::2]):
        for m in _ROW.finditer(body):
            if "TX" not in m.group("states").split("-"):
                continue
            out.append({"county": county[:-len(" County")].strip(), "pollutant": m.group("pollutant"),
                        "standard": f"{m.group('year')} NAAQS", "area": m.group("area").strip(),
                        "cls": (m.group("cls") or "").strip() or None, "part": bool(m.group("part"))})
    return out


def build(page: str) -> int:
    rows = parse_green_book(page)
    if not rows:
        raise SystemExit("Green Book page parsed to no Texas rows — layout changed?")
    with open(COUNTIES, encoding="utf-8") as fh:
        counties = {f["properties"]["name"]: f for f in json.load(fh)["features"]}
    feats, missing = [], set()
    for r in rows:
        cf = counties.get(r["county"])
        if cf is None:
            missing.add(r["county"]); continue
        feats.append({"type": "Feature", "geometry": cf["geometry"], "bbox": cf.get("bbox"),
                      "properties": {"COUNTY": r["county"], "FIPS": cf["properties"].get("fips"),
                                     "POLLUTANT": r["pollutant"], "STANDARD": r["standard"],
                                     "AREA": r["area"], "CLASS": r["cls"], "PART": r["part"]}})
    if missing:
        raise SystemExit(f"Green Book names counties the county layer lacks: {sorted(missing)}")
    _write(os.path.join(OVERLAYS, "nonattainment.geojson"), feats, {
        "source": "EPA Green Book, Current Nonattainment Counties for All Criteria Pollutants "
                  "(www3.epa.gov/airquality/greenbook/ancl.html), Texas rows, on Census TIGER county "
                  "boundaries — public domain",
        "archived": sorted(os.path.basename(p) for p in glob.glob(os.path.join(ARCHIVE, "greenbook_ancl_*.html"))),
        "fields": {"POLLUTANT": "what is out of attainment", "STANDARD": "which NAAQS",
                   "AREA": "EPA's area name", "CLASS": "Marginal/Moderate/Serious/Severe/Extreme, where classified",
                   "PART": "true where only part of the county is designated"},
        "note": "inside one, a NEW MAJOR SOURCE needs offsets and LAER under nonattainment NSR, with the "
                "major-source threshold falling by classification — a permitting cost, not a prohibition, "
                "and whether it applies depends on the project's own emissions"})
    by_area: dict = {}
    for r in rows:
        by_area.setdefault((r["area"], r["pollutant"], r["standard"], r["cls"]), []).append(r["county"] + ("*" if r["part"] else ""))
    for (area, pol, std, cls), cs in sorted(by_area.items()):
        print(f"  {area:<32} {pol} ({std}){' — ' + cls if cls else '':<18} {', '.join(cs)}")
    return len(feats)


def main() -> None:
    offline = "--offline" in sys.argv
    if offline:
        paths = sorted(glob.glob(os.path.join(ARCHIVE, "greenbook_ancl_*.html")))
        if not paths:
            raise SystemExit("no archived Green Book page — run without --offline")
        with open(paths[-1], encoding="utf-8") as fh:
            page = fh.read()
    else:
        page = fetch()
    print("EPA nonattainment designations → county overlay")
    build(page)


if __name__ == "__main__":
    main()
