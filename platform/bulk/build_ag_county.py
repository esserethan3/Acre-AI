#!/usr/bin/env python3
"""
build_ag_county — agriculture by Texas county from two free USDA NASS sources:

  * the Census of Agriculture, 2022 and 2017, streamed from NASS's Quick Stats
    bulk files (www.nass.usda.gov/datasets/qs.census2022.txt.gz and
    qs.census2017.txt.gz; no key — the Quick Stats API needs one, the bulk
    files do not), county rows, domain TOTAL: farms, land in farms, farm size,
    cropland / harvested / pasture / woodland / irrigated / rented acres, the
    average value of land and buildings per acre and per farm, and the market
    value of agricultural products sold (crops, livestock);
  * the Cropland Data Layer's county statistics from CropScape (George Mason
    University's CSISS host for NASS, GetCDLStat by county FIPS): acres of
    every CDL class in the county for the latest year published.

    python3 platform/bulk/build_ag_county.py

    data/market/ag_county_tx.json.gz
        {"meta": …, "counties": {FIPS5: {"census": {"2022": {key: [value, cv]}, "2017": {…}},
                                           "cdl": {"year": Y, "classes": [[code, name, acres], …]}}}}

WHAT IT IS. County statistics. The Census of Agriculture counts farms (any
place from which $1,000 of products were or normally would be sold); its value
of land and buildings is what operators REPORTED, averaged over every kind of
farm in the county — an area statistic, never an appraisal of this parcel and
never a comparable sale. A figure NASS withholds to avoid disclosing a single
operation is "(D)" and is kept as the code, never zero; "(Z)" is less than half
the unit shown. The CDL is a 30 m satellite classification with published
per-crop accuracy that varies by class and state; county acres are pixel
counts × 0.2224 acres, not a field survey. The CDL at the parcel itself is not
read (the Texas raster does not fit this host's disk); that stays a gap.

Terms: USDA NASS; U.S. government work. CropScape is NASS's public service.
"""
from __future__ import annotations
import csv, gzip, hashlib, json, os, re, sys, time, urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import restpull  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "market", "ag_county_tx.json.gz")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
QS = "https://www.nass.usda.gov/datasets/qs.census{year}.txt.gz"
CDL_STAT = "https://nassgeodata.gmu.edu/axis2/services/CDLService/GetCDLStat?year={year}&fips={fips}&format=csv"
ITEMS = {
    "farms": "FARM OPERATIONS - NUMBER OF OPERATIONS",
    "acres": "FARM OPERATIONS - ACRES OPERATED",
    "avg_size": "FARM OPERATIONS - AREA OPERATED, MEASURED IN ACRES / OPERATION",
    "median_size": "FARM OPERATIONS - AREA OPERATED, MEASURED IN ACRES / OPERATION, MEDIAN",
    "pct_land": "FARM OPERATIONS - AREA OPERATED, MEASURED IN PCT OF TOTAL LAND",
    "value_acre": "AG LAND, INCL BUILDINGS - ASSET VALUE, MEASURED IN $ / ACRE",
    "value_farm": "AG LAND, INCL BUILDINGS - ASSET VALUE, MEASURED IN $ / OPERATION",
    "sales": "COMMODITY TOTALS - SALES, MEASURED IN $",
    "crop_sales": "CROP TOTALS - SALES, MEASURED IN $",
    "animal_sales": "ANIMAL TOTALS, INCL PRODUCTS - SALES, MEASURED IN $",
    "cropland": "AG LAND, CROPLAND - ACRES",
    "harvested": "AG LAND, CROPLAND, HARVESTED - ACRES",
    "pasture": "AG LAND, PASTURELAND - ACRES",
    "woodland": "AG LAND, WOODLAND - ACRES",
    "irrigated": "AG LAND, IRRIGATED - ACRES",
    "rented": "AG LAND, RENTED FROM OTHERS, IN FARMS - ACRES",
}
BY_DESC = {v: k for k, v in ITEMS.items()}
CODES = {"(D)": "withheld to avoid disclosing individual operations", "(Z)": "less than half the unit shown",
         "(NA)": "not available", "(X)": "not applicable", "(H)": "coefficient of variation 99.95% or more", "(L)": "coefficient of variation below 0.05%"}


def _val(s: str):
    s = (s or "").strip()
    if s in CODES:
        return s
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return s or None


RAW = os.environ.get("ACRE_RAW", "/dev/shm/acre_raw")


def _download(url: str, path: str) -> tuple[str, int]:
    """url → path (a scratch directory, not the repository disk), checked against
    Content-Length and retried; (sha256, bytes)."""
    import ssl
    ctx = ssl.create_default_context(cafile=restpull._CA if os.path.exists(restpull._CA) else None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    last = None
    for attempt in range(3):
        h, n = hashlib.sha256(), 0
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": restpull.UA}), timeout=1800, context=ctx) as r, \
                    open(path + ".part", "wb") as fh:
                want = int(r.headers.get("Content-Length") or 0)
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    h.update(chunk)
                    n += len(chunk)
                    fh.write(chunk)
            if want and n != want:
                raise OSError(f"short read {n} of {want} bytes")
            os.replace(path + ".part", path)
            return h.hexdigest(), n
        except OSError as e:
            last = e
            time.sleep(4 * (attempt + 1))
    raise SystemExit(f"{url}: {last}")


def _census(year: int) -> tuple[dict, str, int]:
    """{fips: {key: [value, cv]}} for Texas county rows, domain TOTAL; (rows, sha256 of the gz, bytes)."""
    done = os.path.join(RAW, "nass", f"census{year}_tx.json")
    if os.path.exists(done):
        with open(done, encoding="utf-8") as fh:
            d = json.load(fh)
        return d["rows"], d["sha256"], d["bytes"]
    path = os.path.join(RAW, "nass", f"qs.census{year}.txt.gz")
    sha, nbytes = _download(QS.format(year=year), path)
    out: dict = {}
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as text:
        rd = csv.reader(text, delimiter="\t")
        hdr = next(rd)
        ix = {k: hdr.index(k) for k in ("SHORT_DESC", "DOMAIN_DESC", "AGG_LEVEL_DESC", "STATE_ALPHA", "STATE_FIPS_CODE", "COUNTY_ANSI", "YEAR", "VALUE", "CV_%")}
        for row in rd:
            if len(row) < len(hdr) or row[ix["STATE_ALPHA"]] != "TX" or row[ix["AGG_LEVEL_DESC"]] != "COUNTY" or row[ix["DOMAIN_DESC"]] != "TOTAL":
                continue
            key = BY_DESC.get(row[ix["SHORT_DESC"]])
            if key is None or row[ix["YEAR"]] != str(year) or not row[ix["COUNTY_ANSI"]].strip():
                continue
            fips = row[ix["STATE_FIPS_CODE"]].zfill(2) + row[ix["COUNTY_ANSI"]].zfill(3)
            out.setdefault(fips, {})[key] = [_val(row[ix["VALUE"]]), _val(row[ix["CV_%"]])]
    os.remove(path)
    with open(done + ".part", "w", encoding="utf-8") as fh:
        json.dump({"rows": out, "sha256": sha, "bytes": nbytes}, fh)
    os.replace(done + ".part", done)
    return out, sha, nbytes


def _cdl(fips: str) -> tuple[int, list] | None:
    """The county's CDL class acres for the latest published year; each answer is
    cached under RAW so an interrupted build resumes where it stopped."""
    for year in (date.today().year - 1, date.today().year - 2):
        cache = os.path.join(RAW, "cdl", f"CDL_{year}_{fips}.csv")
        if os.path.exists(cache):
            with open(cache, encoding="utf-8") as fh:
                text = fh.read()
        else:
            xml = restpull.fetch(CDL_STAT.format(year=year, fips=fips), timeout=120, tries=6).decode("utf-8", "replace")
            m = re.search(r"<returnURL>([^<]+)</returnURL>", xml)
            if not m:
                continue
            text = restpull.fetch(m.group(1), timeout=120, tries=6).decode("utf-8", "replace")
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            with open(cache + ".part", "w", encoding="utf-8") as fh:
                fh.write(text)
            os.replace(cache + ".part", cache)
        rows = []
        for line in text.splitlines()[1:]:
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 4 and parts[0].isdigit():
                rows.append([int(parts[0]), parts[1], float(parts[3])])
        if rows:
            return year, rows
    return None


def main() -> None:
    with open(COUNTIES, encoding="utf-8") as fh:
        names = {str(f["properties"]["fips"]).zfill(5): f["properties"]["name"] for f in json.load(fh)["features"]}
    census, shas = {}, {}
    for y in (2022, 2017):
        rows, sha, nbytes = _census(y)
        if len(rows) < 250:
            raise SystemExit(f"Census of Agriculture {y}: {len(rows)} Texas counties read; nothing written")
        census[str(y)], shas[f"census{y}"] = rows, {"sha256": sha, "bytes": nbytes}
    counties: dict = {}
    cdl_years = set()
    for fips in sorted(names):
        c = _cdl(fips)
        if c is None:
            raise SystemExit(f"{names[fips]} ({fips}): no CDL county statistics for the last two years; nothing written")
        cdl_years.add(c[0])
        counties[fips] = {"name": names[fips], "census": {y: census[y].get(fips) for y in census},
                          "cdl": {"year": c[0], "classes": sorted(c[1], key=lambda r: -r[2])}}
        time.sleep(0.2)
    meta = {"source": "USDA NASS — Census of Agriculture 2022 and 2017 (Quick Stats bulk files) and Cropland Data Layer county statistics (CropScape)",
            "quick_stats": {y: QS.format(year=y) for y in (2022, 2017)}, "cropscape": CDL_STAT.split("?")[0], "retrieved": date.today().isoformat(),
            "files": shas, "items": ITEMS, "codes": CODES, "cdl_years": sorted(cdl_years),
            "counts": {"counties": len(counties), "census2022_counties": len(census["2022"]), "census2017_counties": len(census["2017"])},
            "meaning": "county statistics: the census value of land and buildings is what operators reported, averaged over all farms — never this parcel's "
                       "value; CDL county acres are 30 m satellite pixels × 0.2224 acres with per-crop accuracy that varies",
            "not_read": "the CDL raster at the parcel (the Texas raster does not fit this host's disk)",
            "terms": "USDA NASS; U.S. government work"}
    mb = restpull.write(OUT, {"meta": meta, "counties": counties})
    print(f"NASS agriculture by county → {os.path.relpath(OUT, ROOT)} ({mb:.2f} MB): {meta['counts']}, CDL {sorted(cdl_years)}")


if __name__ == "__main__":
    main()
