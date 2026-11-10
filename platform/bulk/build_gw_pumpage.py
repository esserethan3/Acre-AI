"""TWDB historical groundwater pumpage estimates by county, aquifer and
water-use category, 1980 onward, from the public report
SumFinal_Groundwater_Pumpage (the "Historical Groundwater Pumpage"
page of the Water Use Survey).

The report is served by a Microsoft ReportViewer web form with a Year
dropdown and an export menu; there is no login, CAPTCHA or bulk file. This
fetcher does what the browser does for each year — opens the report,
selects the year, presses View Report, follows the viewer's own
"Export → CSV" link — and caches each year's CSV under
data/water/raw/gw_pumpage/<year>.csv with a manifest (bytes, sha256, rows,
fetched time, the report's own ReportExecutionTime). Resumable: years in
the manifest are skipped. One year per request with a pause between.

--build parses the cached years into data/water/gw_pumpage.json:
counties → aquifer → year → [municipal, manufacturing, mining,
steam-electric, irrigation, livestock] in acre-feet.

Pumpage is TWDB's estimate of where groundwater was pumped from an aquifer
in a county in a year, produced from the survey and the irrigation,
livestock and mining estimates, and refreshed periodically. It is not the
place of use (water-use estimates are), not a permit, not what remains in
the aquifer, and never a parcel's entitlement.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import html
import io
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storeio
import tlsextra                                                      # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "gw_pumpage")
MANIFEST = os.path.join(RAW, "manifest.json")
OUT = os.path.join(ROOT, "data", "water", "gw_pumpage.json")
BASE = "https://www3.twdb.texas.gov/apps/reports/"
REPORT = "WU_REP/SumFinal_Groundwater_Pumpage"
VIEW = "Views/Report/ViewReport.aspx"
PAGE = "https://www.twdb.texas.gov/waterplanning/waterusesurvey/historical-pumpage.asp"
VERSION = "gw-pumpage-1"
CATS = ("Municipal", "Manufacturing", "Mining", "SteamElectricPower", "Irrigation", "Livestock")
LABELS = ("municipal", "manufacturing", "mining", "steam-electric", "irrigation", "livestock")
PAUSE_S = 2.0


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _manifest() -> dict:
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as fh:
            return json.load(fh)
    return {"report": BASE + REPORT, "page": PAGE, "years": {}}


def _save_manifest(m: dict) -> None:
    os.makedirs(RAW, exist_ok=True)
    storeio.write_json(MANIFEST, m, indent=1, sort_keys=True)


def _hidden(text: str) -> dict:
    f = {}
    for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>', text):
        n = re.search(r'name="([^"]*)"', m.group(0))
        v = re.search(r'value="([^"]*)"', m.group(0))
        if n:
            f[n.group(1)] = html.unescape(v.group(1)) if v else ""
    return f


def _year_options(text: str) -> dict[int, str]:
    """{2024: "1", …} from the Year dropdown."""
    sel = re.search(r'<select[^>]*name="(rptViewer\$ctl08\$ctl03\$ddValue)"[^>]*>(.*?)</select>', text, re.S)
    if not sel:
        raise RuntimeError("year dropdown not found on the report viewer")
    out = {}
    for v, y in re.findall(r'<option[^>]*value="(\d+)"[^>]*>\s*(\d{4})', sel.group(2)):
        out[int(y)] = v
    return out


class Viewer:
    def __init__(self):
        self.s = tlsextra.session()          # TWDB's www3 server leaves its intermediate out (tlsextra.py); verification stays on
        self.s.headers["User-Agent"] = "acre-ai water research (python-requests)"
        w = self.s.get(BASE + REPORT, timeout=60)
        w.raise_for_status()
        v = self.s.get(BASE + VIEW, headers={"Referer": w.url}, timeout=60)
        v.raise_for_status()
        self.text = v.text
        self.years = _year_options(v.text)
        self.dd = "rptViewer$ctl08$ctl03$ddValue"

    def export_csv(self, year: int) -> bytes:
        f = _hidden(self.text)
        f.update({"__EVENTTARGET": "", "__EVENTARGUMENT": "", self.dd: self.years[year], "rptViewer$ctl08$ctl00": "View Report"})
        p = self.s.post(BASE + VIEW, data=f, headers={"Referer": BASE + VIEW}, timeout=180)
        p.raise_for_status()
        self.text = p.text                                      # the viewstate moves on with each postback
        eb = re.findall(r'ExportUrlBase":"([^"]*)"', p.text)
        if not eb:
            raise RuntimeError(f"no export link after View Report for {year}")
        url = eb[0].encode().decode("unicode_escape") + "CSV"
        if url.startswith("/"):
            url = "https://www3.twdb.texas.gov" + url
        e = self.s.get(url, headers={"Referer": BASE + VIEW}, timeout=300)
        e.raise_for_status()
        if "csv" not in (e.headers.get("content-type") or "").lower():
            raise RuntimeError(f"export for {year} is {e.headers.get('content-type')}, not CSV")
        return e.content


def parse_csv(b: bytes) -> list[dict]:
    rows = list(csv.DictReader(io.StringIO(b.decode("utf-8-sig"))))
    need = {"ReportingYear", "County", "Aquifer", *CATS}
    if rows and not need <= set(rows[0]):
        raise RuntimeError(f"unexpected columns {sorted(rows[0])}")
    return rows


REUSE_DAYS = 3   # a year fetched (or found empty) within three days is reused, so a stopped run resumes; an older one is read again


def _due(todo, offered, m: dict) -> list:
    """The years to fetch: offered by the report, and not fetched or found empty within REUSE_DAYS (round 5, step 42: a
    year was kept for good, and a year found empty was never asked for again)."""
    since = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=REUSE_DAYS)).strftime("%Y-%m-%dT%H:%MZ")
    recent = lambda e: bool(e) and (e.get("fetched") or "") >= since                       # noqa: E731
    return [y for y in todo if y in offered and not recent(m["years"].get(str(y))) and not recent((m.get("empty") or {}).get(str(y)))]


def fetch(years=None, limit=None, pause=PAUSE_S) -> dict:
    m = _manifest()
    v = Viewer()
    todo = sorted((years or v.years), reverse=True)
    missing = _due(todo, v.years, m)
    print(f"report offers {min(v.years)}–{max(v.years)}; {len(m['years'])} cached; {len(missing)} to fetch", flush=True)
    n = 0
    for y in missing:
        if limit is not None and n >= limit:
            break
        b = v.export_csv(y)
        rows = parse_csv(b)
        if not rows:
            b = v.export_csv(y)                                 # once more before calling the year empty
            rows = parse_csv(b)
        if not rows:
            m.setdefault("empty", {})[str(y)] = {"fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "bytes": len(b),
                                                "note": "the report's export held the header and no rows for this year, twice"}
            _save_manifest(m)
            print(f"  {y}: no rows at the source (recorded, not stored)", flush=True)
            time.sleep(pause)
            continue
        if {r["ReportingYear"] for r in rows} != {str(y)}:
            raise RuntimeError(f"{y}: export holds years {sorted({r.get('ReportingYear') for r in rows}, key=str)[:3]}")
        os.makedirs(RAW, exist_ok=True)
        with open(os.path.join(RAW, f"{y}.csv"), "wb") as fh:
            fh.write(b)
        m["years"][str(y)] = {"bytes": len(b), "sha256": _sha(b), "rows": len(rows), "fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                              "report_executed": rows[0].get("ReportExecutionTime"), "counties": len({r["County"] for r in rows})}
        _save_manifest(m)
        n += 1
        print(f"  {y}: {len(rows)} rows, {m['years'][str(y)]['counties']} counties, {len(b):,} bytes", flush=True)
        time.sleep(pause)
    return m


COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")


def _canon() -> dict:
    """key → the boundary file's county spelling ('dewitt' → 'DeWitt'), empty without the file."""
    if not os.path.exists(COUNTIES):
        return {}
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    out = {}
    for f in feats:
        n = f["properties"].get("name") or f["properties"].get("NAME") or f["properties"].get("CNTY_NM")
        if n:
            out[re.sub(r"[^a-z0-9]", "", str(n).lower())] = str(n)
    return out


def _num(v) -> int:
    v = str(v or "").replace(",", "").strip()
    return int(float(v)) if v not in ("", "-") else 0


def build(out_path: str = OUT) -> dict:
    m = _manifest()
    counties: dict = {}
    aquifers, rows_n = set(), 0
    canon = _canon()
    for ys, info in sorted(m["years"].items()):
        p = os.path.join(RAW, f"{ys}.csv")
        with open(p, "rb") as fh:
            b = fh.read()
        if _sha(b) != info["sha256"]:
            raise RuntimeError(f"{p} does not match the manifest")
        for r in parse_csv(b):
            ck = re.sub(r"[^a-z0-9]", "", r["County"].lower())
            c = canon.get(ck) or r["County"].strip().title().replace("Mcm", "McM").replace("Mcc", "McC").replace("Mcl", "McL").replace("De Witt", "DeWitt")
            a = re.sub(r"\s+AQUIFER$", "", r["Aquifer"].strip().upper())
            aquifers.add(a)
            vals = [_num(r[k]) for k in CATS]
            if not any(vals):
                continue
            counties.setdefault(c, {}).setdefault(a, {})[ys] = vals
            rows_n += 1
    years = sorted(m["years"])
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "source": "Texas Water Development Board — Water Use Survey, Historical Groundwater Pumpage Estimates (report SumFinal_Groundwater_Pumpage)",
            "source_url": BASE + REPORT, "page": PAGE, "years": [int(y) for y in years], "fetched": {y: m["years"][y]["fetched"] for y in years},
            "report_executed": {y: m["years"][y].get("report_executed") for y in years}, "empty_years": sorted(int(y) for y in (m.get("empty") or {})), "counties": len(counties), "aquifers": sorted(aquifers), "rows": rows_n,
            "categories": list(LABELS), "units": "acre-feet per year", "layout": "counties → aquifer → year → [municipal, manufacturing, mining, steam-electric, irrigation, livestock]",
            "note": ("TWDB's estimate of groundwater pumped from each aquifer in each county, by category, produced from the annual Water Use Survey and the irrigation, livestock and mining estimates and refreshed periodically "
                     "(TWDB's page). Pumpage is located where water was pumped; water-use estimates are located where it was used, and the two differ where water is moved or sold. "
                     "Rows whose six categories are all zero are dropped. Not a permit, not what remains in the aquifer, not a parcel's entitlement.")}
    storeio.write_json(out_path, {"meta": meta, "counties": counties}, sort_keys=True)
    print(f"→ {out_path}: {len(counties)} counties, {len(aquifers)} aquifers, {rows_n} county-aquifer-years over {years[0] if years else '-'}–{years[-1] if years else '-'}")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--years", help="e.g. 2000-2024")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    if a.fetch:
        yrs = None
        if a.years:
            lo, hi = a.years.split("-")
            yrs = list(range(int(lo), int(hi) + 1))
        fetch(yrs, a.limit)
    if a.build:
        build()
    if not (a.fetch or a.build):
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
