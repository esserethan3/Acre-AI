"""Re-read the oilfield demand row at each golden parcel from TWDB's own exports, apart from the builders (round 6,
step 54):

    WU_REP/SumFinal_Groundwater_Pumpage       every year the report offers: mining's pumpage by aquifer in 2024, its
                                              total in 2014, and the peak year
    WU_REP/SumFinal_CountyReportWithReuse     2024: mining's use, its share of the county's, and its groundwater,
                                              surface-water and reuse parts; and how many other counties' mining has
                                              the very same three shares, counted over the whole report. That they are
                                              one ratio a play is TWDB's own word (MiningSummary_Final.PDF, step 4)
    2027StateWaterPlanDataSummaryWorkbook_v1  sheets WUGPopulation&Demand and WUGSurplus&Need: the county's mining water
                                              user group's demand in 2030 and 2080, and any need

The two reports are TWDB's SSRS viewer (www3.twdb.texas.gov/apps/reports), exported to CSV a year at a time as its own
Export menu gives it. Writes the row's figures as the row phrases them and says which the row as rendered carries.

    python3 platform/qa/demand_check.py platform/etl/golden/oilfield_parcels.json OUT.json
"""
import csv
import html
import io
import os
import re
import sys
import time
import zipfile
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast

import qa_common as qa

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bulk"))
import tlsextra                                                      # noqa: E402

BASE = "https://www3.twdb.texas.gov/apps/reports/"
VIEW = "Views/Report/ViewReport.aspx"
WORKBOOK = "https://www.twdb.texas.gov/waterplanning/data/rwp-database/doc/2027StateWaterPlanDataSummaryWorkbook_v1.zip"
WUS_CATS = (("Municipal", "Muni"), ("Manufacturing", "MFG"), ("Mining", "Mining"), ("Power", "Power"), ("Irrigation", "Irrig"), ("LiveStock", "Livestock"))


class Viewer:
    def __init__(self, report: str):
        self.s = tlsextra.session()          # TWDB's www3 server leaves its intermediate out (tlsextra.py); verification stays on
        self.s.headers["User-Agent"] = qa.UA
        w = self._get(BASE + report)
        v = self._get(BASE + VIEW, headers={"Referer": w.url})
        self.text = v.text
        sel = cast(re.Match, re.search(r'<select[^>]*name="(rptViewer\$ctl08\$ctl03\$ddValue)"[^>]*>(.*?)</select>', v.text, re.S))
        self.years = {int(y): val for val, y in re.findall(r'<option[^>]*value="(\d+)"[^>]*>\s*(\d{4})', sel.group(2))}

    def _get(self, url, **kw) -> Any:
        import requests
        for attempt in range(qa.RETRIES + 1):
            try:
                r = cast(Any, self.s.get(url, timeout=300, **kw) if "data" not in kw else None)   # no caller passes data
            except requests.RequestException:
                if attempt == qa.RETRIES:
                    raise
                time.sleep(3 * 2 ** attempt)
                continue
            if r.status_code in (403, 407):
                raise qa.Refused(f"{url}: {r.status_code} (not retried)")
            r.raise_for_status()
            return r

    def export(self, year: int) -> list[dict]:
        f = {}
        for m in re.finditer(r'<input[^>]*type="hidden"[^>]*>', self.text):
            n, v = re.search(r'name="([^"]*)"', m.group(0)), re.search(r'value="([^"]*)"', m.group(0))
            if n:
                f[n.group(1)] = html.unescape(v.group(1)) if v else ""
        f.update({"__EVENTTARGET": "", "__EVENTARGUMENT": "", "rptViewer$ctl08$ctl03$ddValue": self.years[year], "rptViewer$ctl08$ctl00": "View Report"})
        p = self.s.post(BASE + VIEW, data=f, headers={"Referer": BASE + VIEW}, timeout=300)
        if p.status_code in (403, 407):
            raise qa.Refused(f"{BASE + VIEW}: {p.status_code} (not retried)")
        p.raise_for_status()
        self.text = p.text
        url = re.findall(r'ExportUrlBase":"([^"]*)"', p.text)[0].encode().decode("unicode_escape") + "CSV"
        e = self._get(("https://www3.twdb.texas.gov" + url) if url.startswith("/") else url, headers={"Referer": BASE + VIEW})
        return list(csv.DictReader(io.StringIO(e.content.decode("utf-8-sig"))))


def n(v) -> float:
    try:
        return float(str(v or "").replace(",", ""))
    except ValueError:
        return 0.0


def hu(x: float) -> str:
    return f"{int(Decimal(str(x)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)):,}"


def pc(x: float) -> str:
    return f"{int(Decimal(str(x * 100)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))}%"


REPORTS = "https://services.twdb.texas.gov/arcgis/rest/services/Public/WellReports/MapServer/0/query"
NAMED = {"PECOS": "Pecos Valley", "EDWARDS-TRINITY-HIGH PLAINS": "Edwards-Trinity (High Plains)"}   # as MAG's vocabulary spells them
NOT_AN_AQUIFER = ("OTHER", "UNKNOWN")


def aquifer(name: str) -> str | None:
    """The report's aquifer as the row names it: 'PECOS AQUIFER' is the Pecos Valley; 'Other' and 'Unknown' are not aquifers."""
    a = re.sub(r"\s+AQUIFER$", "", name.strip().upper())
    return None if a in NOT_AN_AQUIFER else NAMED.get(a, a.title())


def one_ratio(rows: list[dict], county: str) -> str | None:
    """The row's clause on where the split comes from, by every county's shares in the report, or None where all but
    one share print as 0% (water from one source says nothing of a ratio)."""
    shares = {}
    for r in rows:
        m = n(r.get("Mining"))
        if m:
            of = (n(r.get(f"Mining_{k}")) / m for k in ("GW", "SW", "RU"))
            shares[(r.get("CountyName") or "").strip().lower()] = tuple(pc(x) for x in of)
    mine = shares.get(county.lower())
    if not mine or sum(s != "0%" for s in mine) < 2:
        return None
    same = sum(s == mine for c, s in shares.items() if c != county.lower())
    return ("TWDB splits the oil and gas part by one ratio for each play, not by a measurement in the county"
            + (f", and {same} other counties carry this same split" if same >= 3 else ""))


def rig_frac_reports(county: str) -> int:
    """TWDB's drillers' reports naming the county with a proposed use of Rig Supply or Fracking Supply (the row is silent
    in a county with none)."""
    import urllib.parse
    q = {"where": f"County='{county}' AND ProposedUse IN ('Rig Supply','Fracking Supply')", "returnCountOnly": "true", "f": "json"}
    return int(qa.get_json(REPORTS + "?" + urllib.parse.urlencode(q))["count"])


def workbook() -> dict:
    import openpyxl
    z = zipfile.ZipFile(io.BytesIO(qa.get(WORKBOOK, timeout=900)))
    name = next(x for x in z.namelist() if x.lower().endswith((".xlsx", ".xlsm")))
    wb = openpyxl.load_workbook(io.BytesIO(z.read(name)), read_only=True, data_only=True)
    out = {}
    for sheet in ("WUGPopulation&Demand", "WUGSurplus&Need"):
        it = wb[sheet].iter_rows(values_only=True)
        head = None
        rows = []
        for r in it:
            if head is None:
                if r and any(isinstance(c, str) and "WUG" in c.upper() for c in r if c):
                    head = [str(c or "").strip() for c in r]
                continue
            rows.append(dict(zip(head, r)))
        out[sheet] = rows
    return out


def plan(wb: dict, county: str) -> str | None:
    def pick(rows):
        return [r for r in rows if re.sub(r"\s+", " ", str(r.get("WugName") or r.get("WUG Name") or r.get("EntityName") or "")).strip().lower() == f"mining, {county.lower()}"]
    dem = pick(wb["WUGPopulation&Demand"])
    if not dem:
        return None
    col = lambda r, y: n(next((v for k, v in r.items() if k and re.search(rf"(?<!\d){y}(?!\d)", k) and "DEMAND" in k.upper()), 0))
    d30, d80 = sum(col(r, 2030) for r in dem), sum(col(r, 2080) for r in dem)
    need = pick(wb["WUGSurplus&Need"])
    vals = [sum(n(next((v for k, v in r.items() if k and re.search(rf"(?<!\d){y}(?!\d)", k)), 0)) for r in need) for y in (2030, 2040, 2050, 2060, 2070, 2080)]
    s = f"the 2027 plan's mining water user group (Mining, {county}) projects demand of {hu(d30)} acre-ft/yr in 2030 and {hu(d80)} acre-ft/yr in 2080, "
    negs = [-v for v in vals if v < 0]
    return s + ("with no identified need" if not negs else f"with an identified need of {hu(negs[0])} acre-ft and {hu(negs[-1])} acre-ft")


def main() -> int:
    golden = qa.parcels(sys.argv[1])
    counties = sorted({p["record"]["parcel.county"] for p in golden.values()})
    pv = Viewer("WU_REP/SumFinal_Groundwater_Pumpage")
    pump = {y: [r for r in pv.export(y) if (r.get("County") or "").strip().lower() in {c.lower() for c in counties}] for y in sorted(pv.years)}
    wv = Viewer("WU_REP/SumFinal_CountyReportWithReuse")
    all_wus = wv.export(2024)
    wus = [r for r in all_wus if (r.get("CountyName") or "").strip().lower() in {c.lower() for c in counties}]
    wb = workbook()
    results = []
    for name, p in golden.items():
        cty = p["record"]["parcel.county"]
        line = p["lines"].get("oilfield_demand")
        out = []
        tot = {y: sum(n(r.get("Mining")) for r in rows if r["County"].strip().lower() == cty.lower()) for y, rows in pump.items()}
        by_aq = sorted(((aquifer(r["Aquifer"]), n(r.get("Mining"))) for r in pump.get(2024, []) if r["County"].strip().lower() == cty.lower() and n(r.get("Mining")) > 0
                        and aquifer(r["Aquifer"])), key=lambda t: -t[1])
        k = rig_frac_reports(cty)
        if not k:
            results.append(qa.compare(name, "oilfield_demand", line, [], silent=True))
            continue
        out.append(f"oilfield demand, {cty} County ({k:,} driller's report{'s' if k != 1 else ''} filed for rig or fracking supply name{'s' if k == 1 else ''} the county")
        if tot.get(2024):
            s = f"TWDB estimates mining pumped {hu(tot[2024])} acre-ft of groundwater in 2024 ({', '.join(f'{a} {hu(v)} acre-ft' for a, v in by_aq)}), against {hu(tot.get(2014, 0))} acre-ft in 2014"
            peak = max(tot, key=lambda y: (tot[y], y))
            if tot[peak] > tot[2024]:
                s += f"; the peak was {hu(tot[peak])} acre-ft in {peak}"
            out.append(s)
        w = next((r for r in wus if r["CountyName"].strip().lower() == cty.lower()), None)
        if w and n(w.get("Mining")):
            m = n(w["Mining"])
            allu = sum(n(w.get(c)) for c, _ in WUS_CATS)
            out.append(f"the water use survey puts mining's 2024 use at {hu(m)} acre-ft, {pc(m / allu)} of the county's water use that year: "
                       f"{pc(n(w.get('Mining_GW')) / m)} groundwater, {pc(n(w.get('Mining_SW')) / m)} surface water, {pc(n(w.get('Mining_RU')) / m)} reuse ({hu(n(w.get('Mining_RU')))} acre-ft")
            ratio = one_ratio(all_wus, cty)
            if ratio:
                out.append(ratio)
        pl = plan(wb, cty)
        if pl:
            out.append(pl)
        results.append(qa.compare(name, "oilfield_demand", line, out, silent=not out))
    return qa.report(results, sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
