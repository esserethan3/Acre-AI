"""Monthly municipal water intake per entity → data/water/municipal_intake.json.

TWDB's "Historical Municipal Water Intake Report for Public Water Systems"
carries what the other water-use reports do not: TWELVE MONTHLY FIGURES per
entity per year, and a year the categorical report has not reached yet. Every
other use figure in this project is annual, so nothing here has been able to say
whether a utility's demand doubles in August — which is the number that decides
whether a system has room for a new load in the month it is tightest.

WHAT IT ADDS, precisely:

  SEASONALITY. Peak month over average month, per system. A utility running at
  1.1 through the summer and one running at 2.4 have very different spare
  capacity in July whatever their annual totals say, and an annual figure hides
  the difference completely.

  A NEWER YEAR. The categorical report stops at 2024; this one carries 2025.

  AND THE SOURCE SPLIT PER ENTITY: ground or surface water, self-supplied or
  purchased, with the seller named where the water is bought.

IT IS STILL INTAKE, NOT CAPACITY. What a system took in is what its customers
used plus its losses; it is not what the system could have taken, and a peak
month is a record of demand rather than a limit. The clause says so.

KEYED BY SURVEY NUMBER, JOINED THROUGH TWDB'S OWN CROSSWALK. This report carries
TWDB_Survey_No and no PWS code, so it reaches the site line only through the
survey-number-to-PWS pairs the categorical report publishes (build_pws_connections
.py). No name is matched. An entity the crosswalk does not carry keeps its
figures and reaches no parcel, which is the correct outcome for a wholesaler or
a system the categorical report does not cover.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_gw_pumpage as _pump                                     # noqa: E402
import tlsextra                                                      # noqa: E402

RAW = os.path.join(ROOT, "data", "water", "raw", "municipal_intake")
OUT = os.path.join(ROOT, "data", "water", "municipal_intake.json")
CROSSWALK = os.path.join(ROOT, "data", "water", "pws_connections.json")
VERSION = "municipal-intake-1"

REPORT = "WU_REP/HistoricalMunicipal"
PAGE = "https://www.twdb.texas.gov/waterplanning/waterusesurvey/estimates/index.asp"
DD = "rptViewer$ctl08$ctl03$ddValue"
GO = "rptViewer$ctl08$ctl00"
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
KEYS = ("Year", "TWDB_Survey_No", "Organization", "Population_Served", "Water_Type",
        "Purchasd___Self_Supplied", "County_Used", "Seller_Name", "Active_Wells",
        "Total_Intake__Gallons_") + MONTHS
TRIES = 6


class ReportNotAsDeclared(Exception):
    """The report did not arrive in the shape this parser requires."""


class Viewer:
    """The ReportViewer pointed at the municipal intake report, by REGION.

    The dropdown's option values are ordinals, not the labels beside them: region
    A is "1". Posting the label returns the parameter page unchanged, with no
    export link and no error, which is the report server's way of saying a
    parameter was not satisfied.
    """

    def __init__(self):
        self.s = tlsextra.session()          # TWDB's www3 server leaves its intermediate out (tlsextra.py); verification stays on
        self.s.headers["User-Agent"] = "acre-ai water research (python-requests)"
        w = self.s.get(_pump.BASE + REPORT, timeout=60)
        w.raise_for_status()
        v = self.s.get(_pump.BASE + _pump.VIEW, headers={"Referer": w.url}, timeout=60)
        v.raise_for_status()
        self.text = v.text
        self.regions = self._regions(v.text)

    @staticmethod
    def _regions(text: str) -> dict:
        sel = re.search(r'<select[^>]*name="' + re.escape(DD) + r'"[^>]*>(.*?)</select>', text, re.S)
        if not sel:
            raise ReportNotAsDeclared("the region dropdown is not on the report viewer")
        out = {}
        for value, label in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>\s*([^<]*)', sel.group(1)):
            label = label.replace("&nbsp;", " ").strip()
            if re.fullmatch(r"[A-P]", label):
                out[label] = value
        if len(out) != 16:
            raise ReportNotAsDeclared(f"expected Texas's 16 planning regions, the dropdown offers {len(out)}")
        return out

    def export_csv(self, region: str) -> bytes:
        f = _pump._hidden(self.text)
        f.update({"__EVENTTARGET": "", "__EVENTARGUMENT": "",
                  DD: self.regions[region], GO: "View Report"})
        p = self.s.post(_pump.BASE + _pump.VIEW, data=f,
                        headers={"Referer": _pump.BASE + _pump.VIEW}, timeout=300)
        p.raise_for_status()
        self.text = p.text
        eb = re.findall(r'ExportUrlBase":"([^"]*)"', p.text)
        if not eb:
            raise ReportNotAsDeclared(f"no export link after View Report for region {region}")
        url = eb[0].encode().decode("unicode_escape") + "CSV"
        if url.startswith("/"):
            url = "https://www3.twdb.texas.gov" + url
        e = self.s.get(url, headers={"Referer": _pump.BASE + _pump.VIEW}, timeout=900)
        e.raise_for_status()
        if "csv" not in (e.headers.get("content-type") or "").lower():
            raise ReportNotAsDeclared(f"export for region {region} is {e.headers.get('content-type')}")
        return e.content


def fetch(force: bool = False) -> dict:
    os.makedirs(RAW, exist_ok=True)
    v = Viewer()
    out = {}
    for region in sorted(v.regions):
        path = os.path.join(RAW, f"{region}.csv")
        if force or not os.path.exists(path) or os.path.getsize(path) == 0:
            for attempt in range(1, TRIES + 1):
                try:
                    # WRITTEN TO A TEMPORARY FILE AND RENAMED ONLY ON SUCCESS.
                    # Opening the destination first truncates it, so a failed
                    # attempt left a zero-byte cache entry that the next run
                    # would have accepted as a completed region. Region H --
                    # Houston, the largest -- is where that happened.
                    body = v.export_csv(region)
                    tmp = path + ".part"
                    with open(tmp, "wb") as fh:
                        fh.write(body)
                    os.replace(tmp, path)
                    break
                except Exception as exc:                             # noqa: BLE001
                    if attempt == TRIES:
                        raise
                    # The big regions time out at the gateway rather than
                    # failing fast, so the backoff is patient: this is one
                    # export of tens of thousands of rows, not a flaky ping.
                    wait = min(300.0, 15.0 * 2 ** (attempt - 1))
                    print(f"  region {region}: {type(exc).__name__} {str(exc)[:70]} — new session in "
                          f"{wait:.0f}s ({attempt + 1}/{TRIES})", flush=True)
                    time.sleep(wait)
                    v = Viewer()
        with open(path, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        if rows:
            missing = [c for c in KEYS if c not in rows[0]]
            if missing:
                raise ReportNotAsDeclared(f"region {region} is missing {missing}")
        out[region] = rows
        print(f"  region {region}: {len(rows):,} rows", flush=True)
    return out


def _num(v):
    t = str(v or "").strip().replace(",", "")
    if not t or t in ("-", "N/A"):
        return None
    try:
        return int(float(t))
    except ValueError:
        return None


def summarise(byregion: dict) -> tuple[dict, dict]:
    """Per entity: the latest year's monthly intake, and what it says about peak.

    An entity reports one row per source — ground and surface, self-supplied and
    purchased — so the months are SUMMED ACROSS ITS ROWS for the year before any
    ratio is taken. Taking a ratio per row would describe one source's season,
    not the system's.
    """
    per: collections.defaultdict = collections.defaultdict(lambda: collections.defaultdict(
        lambda: {"months": [0] * 12, "total": 0, "rows": 0, "sources": set(),
                 "purchase": set(), "sellers": set(), "county": None,
                 "population": None, "wells": 0}))
    for region, rows in byregion.items():
        for r in rows:
            sn = re.sub(r"\D", "", r.get("TWDB_Survey_No") or "")
            year = _num(r.get("Year"))
            if not sn or not year:
                continue
            e = per[sn][year]
            e["rows"] += 1
            for i, m in enumerate(MONTHS):
                v = _num(r.get(m))
                if v:
                    e["months"][i] += v
            t = _num(r.get("Total_Intake__Gallons_"))
            if t:
                e["total"] += t
            if r.get("Water_Type"):
                e["sources"].add(r["Water_Type"].strip())
            if r.get("Purchasd___Self_Supplied"):
                e["purchase"].add(r["Purchasd___Self_Supplied"].strip())
            if (r.get("Seller_Name") or "").strip() not in ("", "N/A"):
                e["sellers"].add(r["Seller_Name"].strip())
            e["county"] = e["county"] or (r.get("County_Used") or "").strip().title() or None
            e["population"] = e["population"] or _num(r.get("Population_Served"))
            e["wells"] += _num(r.get("Active_Wells")) or 0

    out = {}
    years = collections.Counter()
    for sn, byyear in per.items():
        year = max(byyear)
        e = byyear[year]
        months = e["months"]
        reported = [m for m in months if m]
        peak = max(months) if reported else None
        mean = (sum(months) / len(reported)) if reported else None
        out[sn] = {
            "year": year,
            "county": e["county"],
            "population_served": e["population"],
            "months_gallons": months,
            "months_reported": len(reported),
            "total_intake_gallons": e["total"] or (sum(months) or None),
            "peak_month": MONTHS[months.index(peak)] if peak else None,
            "peak_month_gallons": peak,
            # PEAK OVER MEAN OF THE MONTHS THAT REPORTED, never over a twelfth of
            # the year: a system that filed eight months would otherwise show a
            # peaking factor inflated by the four it did not file.
            "peaking_factor": round(peak / mean, 2) if peak and mean else None,
            "water_types": sorted(e["sources"]),
            "purchased_or_self_supplied": sorted(e["purchase"]),
            "sellers": sorted(e["sellers"]),
            "active_wells": e["wells"] or None,
            "years_reported": sorted(byyear),
        }
        years[year] += 1
    # A LATEST YEAR IS NOT A RECENT YEAR. Hundreds of entities in this report
    # last filed decades ago -- the earliest latest-year is 1955 -- and a peaking
    # factor from 1977 describes a system that may no longer exist. Each record
    # carries how far behind the report's own newest year it is, so a renderer
    # can refuse to speak for a stale one rather than presenting it as current.
    newest = max(years) if years else None
    for r in out.values():
        r["years_behind_the_newest_report"] = (newest - r["year"]) if newest else None
    return out, dict(sorted(years.items()))


def build(out_path: str = OUT, force: bool = False) -> dict:
    byregion = fetch(force)
    per, years = summarise(byregion)

    xw = {}
    if os.path.exists(CROSSWALK):
        with open(CROSSWALK, encoding="utf-8") as fh:
            xw = (json.load(fh).get("crosswalk") or {}).get("survey_no_to_pwsid") or {}
    joined = {sn: xw[sn] for sn in per if sn in xw}
    full = [r for r in per.values() if r["months_reported"] == 12]
    # `x or 99` IS WRONG HERE AND WAS WRONG ONCE. Zero years behind is the most
    # current a record can be, and `0 or 99` is 99, so the first version counted
    # 47 recent entities where there are 4,111 — it had silently excluded every
    # system that is bang up to date.
    def _recent(r) -> bool:
        b = r["years_behind_the_newest_report"]
        return b is not None and b <= 2

    recent = [r for r in per.values() if _recent(r)]
    peaks = sorted(r["peaking_factor"] for r in recent
                   if r["peaking_factor"] and r["months_reported"] == 12)

    rec = {
        "meta": {
            "version": VERSION,
            "built": dt.date.today().isoformat(),
            "source": "TWDB Historical Municipal Water Intake Report for Public Water Systems",
            "source_url": _pump.BASE + REPORT,
            "page": PAGE,
            "regions": sorted(byregion),
            "counts": {
                "rows": sum(len(v) for v in byregion.values()),
                "entities": len(per),
                "entities_reporting_all_twelve_months": len(full),
                "entities_joined_to_a_pws": len(joined),
                "entities_whose_latest_year_is_within_two_of_the_newest": len(recent),
                "entities_joined_and_recent": sum(
                    1 for sn, r in per.items() if sn in xw and _recent(r)),
                "latest_year_by_entity_count": years,
            },
            "units": {"months_gallons": "gallons taken in that month, as the report reports them"},
            "peaking_factor": (
                "the peak month divided by the mean of the months that REPORTED, not by a twelfth of "
                "the year. A system filing eight months would otherwise show a peaking factor inflated "
                "by the four it did not file, and this report is filed month by month."),
            "a_latest_year_is_not_a_recent_year": (
                "the earliest latest-year in this report is 1955. An entity that stopped filing decades "
                "ago keeps its record here, because the figures are real and dated, but every record "
                "carries how far behind the newest report it is and the site clause refuses to describe "
                "a system from a filing more than two years old."),
            "median_peaking_factor_of_recent_full_year_filers": (
                peaks[len(peaks) // 2] if peaks else None),
            "intake_is_not_capacity": (
                "what a system took in is what its customers used plus its losses. It is not what the "
                "system could have taken, and a peak month is a record of demand, not a limit. Nothing "
                "here says a utility has room for a new load in August; it says how hard August has "
                "been on it."),
            "joined_through_twdbs_own_crosswalk": (
                "this report carries TWDB_Survey_No and no PWS code, so it reaches a parcel only "
                "through the survey-number-to-PWS pairs TWDB itself publishes in the categorical "
                "report. No utility name is matched. An entity the crosswalk does not carry keeps its "
                "figures here and reaches no parcel."),
        },
        "survey_no_to_pwsid": joined,
        "entities": per,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    c = rec["meta"]["counts"]
    print(f"Municipal intake: {c['rows']:,} rows over 16 regions, {c['entities']:,} entities, "
          f"{c['entities_reporting_all_twelve_months']:,} filing all twelve months, "
          f"{c['entities_joined_to_a_pws']:,} joined to a PWS "
          f"({c['entities_joined_and_recent']:,} of them recent); median peaking factor "
          f"{rec['meta']['median_peaking_factor_of_recent_full_year_filers']} → {out_path}")
    return rec["meta"]


def main() -> None:
    ap = argparse.ArgumentParser(description="monthly municipal intake and how peaked each system is")
    ap.add_argument("--force", action="store_true", help="re-export every region")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    build(a.out, a.force)


if __name__ == "__main__":
    main()
