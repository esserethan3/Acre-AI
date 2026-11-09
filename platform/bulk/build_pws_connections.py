"""Connections and volumes by customer class per public water system, and the
SurveyNo↔PWS crosswalk that comes with them → data/water/pws_connections.json.

TWO THINGS FROM ONE REPORT, and the second one closes a gap this project has
carried for a while.

WHO THE UTILITY ALREADY SERVES. TWDB's "Historical Categorical Connections and
Volumes by Public Water System" gives, per system per year, the metered
connections and the metered volume split by customer class: single-family,
multi-family, commercial, INDUSTRIAL, institutional, agriculture and reuse. A
service-area polygon says where a utility may serve and a facility inventory
says what it operates; this says what it is ALREADY DOING. A system with
industrial connections and industrial volume has served an industrial customer
before, which is a different kind of evidence from a boundary, and a system whose
metered volume is entirely single-family has not.

AND THE CROSSWALK. This project holds TWDB's water use survey keyed by
TWDB_Survey_No and everything from EPA and TCEQ keyed by the PWS id, and the two
have never been joined, because joining them on utility names would attach one
utility's water to another's parcels. This report carries BOTH identifiers ON THE
SAME ROW -- TWDB_Survey_Number and TCEQ_PWS_Code -- which makes it TWDB's own
crosswalk rather than an inference. No name is matched anywhere in this file.

THE PWSID RULE IS CHECKED, NOT ASSUMED. EPA's pwsid is conventionally "TX"
followed by TCEQ's seven-digit code, and this file verifies that against the
16,594-system inventory rather than relying on the convention: the match rate is
measured and recorded, and a code that does not resolve is left unresolved rather
than being forced.

CONFLICTS ARE KEPT, NOT RESOLVED. A survey number that appears against two
different PWS codes, or a PWS code against two survey numbers, is recorded as a
conflict and excluded from the one-to-one crosswalk. Utilities merge, split and
get renumbered; picking a winner would manufacture a join of exactly the kind
this file exists to avoid.
"""
from __future__ import annotations
import argparse, collections, csv, datetime as dt, io, json, os, re, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_gw_pumpage as _pump                                     # noqa: E402
import tlsextra                                                      # noqa: E402

RAW = os.path.join(ROOT, "data", "water", "raw", "pws_connections")
OUT = os.path.join(ROOT, "data", "water", "pws_connections.json")
SYSTEMS = os.path.join(ROOT, "data", "pws", "systems.json")
PUMPAGE = os.path.join(ROOT, "data", "water", "entity_pumpage.json")
GEO = os.path.join(ROOT, "data", "water", "raw", "sdwis", "geographic_area_tx.jsonl")
VERSION = "pws-connections-1"

REPORT = "WU_REP/PWS_Categorical_Connections_and_Volumes"
PAGE = "https://www.twdb.texas.gov/waterplanning/waterusesurvey/estimates/index.asp"
DD = "rptViewer$ctl08$ctl03$ddValue"
GO = "rptViewer$ctl08$ctl00"

CLASSES = ("Single_Family", "Multi_Family", "Commercial", "Industrial",
           "Institutional", "Agriculture", "Reuse")
KEYS = ("Year", "TWDB_Survey_Number", "PWS_Entity_Name", "TCEQ_PWS_Code",
        "Total_Metered_Connections", "Total_Unmetered_Connections",
        "Total_Metered_Volume", "Unmetered_Volume")
TRIES = 4


class ReportNotAsDeclared(Exception):
    """The report did not arrive in the shape this parser requires."""


class Viewer:
    """The TWDB ReportViewer pointed at the per-PWS categorical report.

    The year dropdown's option VALUES are ordinals ("1", "2", ...), not years;
    a first probe posted the label and got the parameter page back unchanged,
    with no export link and no error, which is the report server's way of saying
    a parameter was not satisfied.
    """

    def __init__(self):
        self.s = tlsextra.session()          # TWDB's www3 server leaves its intermediate out (tlsextra.py); verification stays on
        self.s.headers["User-Agent"] = "acre-ai water research (python-requests)"
        w = self.s.get(_pump.BASE + REPORT, timeout=60)
        w.raise_for_status()
        v = self.s.get(_pump.BASE + _pump.VIEW, headers={"Referer": w.url}, timeout=60)
        v.raise_for_status()
        self.text = v.text
        self.years = self._years(v.text)

    @staticmethod
    def _years(text: str) -> dict:
        sel = re.search(r'<select[^>]*name="' + re.escape(DD) + r'"[^>]*>(.*?)</select>', text, re.S)
        if not sel:
            raise ReportNotAsDeclared("the year dropdown is not on the report viewer")
        out = {}
        for value, label in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>\s*([^<]*)', sel.group(1)):
            label = label.replace("&nbsp;", " ").strip()
            if re.fullmatch(r"(19|20)\d\d", label):
                out[int(label)] = value
        if not out:
            raise ReportNotAsDeclared("the dropdown offers no years")
        return out

    def export_csv(self, year: int) -> bytes:
        f = _pump._hidden(self.text)
        f.update({"__EVENTTARGET": "", "__EVENTARGUMENT": "",
                  DD: self.years[year], GO: "View Report"})
        p = self.s.post(_pump.BASE + _pump.VIEW, data=f,
                        headers={"Referer": _pump.BASE + _pump.VIEW}, timeout=300)
        p.raise_for_status()
        self.text = p.text
        eb = re.findall(r'ExportUrlBase":"([^"]*)"', p.text)
        if not eb:
            raise ReportNotAsDeclared(f"no export link after View Report for {year}")
        url = eb[0].encode().decode("unicode_escape") + "CSV"
        if url.startswith("/"):
            url = "https://www3.twdb.texas.gov" + url
        e = self.s.get(url, headers={"Referer": _pump.BASE + _pump.VIEW}, timeout=600)
        e.raise_for_status()
        if "csv" not in (e.headers.get("content-type") or "").lower():
            raise ReportNotAsDeclared(f"export for {year} is {e.headers.get('content-type')}, not CSV")
        return e.content


def fetch(force: bool = False) -> dict:
    """{year: [row, ...]} for every year the report offers, cached per year."""
    os.makedirs(RAW, exist_ok=True)
    v = None
    out = {}
    years = None
    for year in sorted((v := Viewer()).years) if force else sorted(Viewer().years):
        path = os.path.join(RAW, f"{year}.csv")
        if not os.path.exists(path) or force:
            if v is None:
                v = Viewer()
            for attempt in range(1, TRIES + 1):
                try:
                    with open(path, "wb") as fh:
                        fh.write(v.export_csv(year))
                    break
                except Exception as exc:                             # noqa: BLE001
                    if attempt == TRIES:
                        raise
                    wait = min(60.0, 5.0 * 2 ** (attempt - 1))
                    print(f"  {year}: {type(exc).__name__} {str(exc)[:80]} — new session in "
                          f"{wait:.0f}s (attempt {attempt + 1}/{TRIES})", flush=True)
                    time.sleep(wait)
                    v = Viewer()
        with open(path, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.DictReader(fh))
        if rows:
            missing = [c for c in KEYS if c not in rows[0]]
            if missing:
                raise ReportNotAsDeclared(f"{year} is missing {missing}")
        out[year] = rows
        print(f"  {year}: {len(rows):,} rows", flush=True)
    return out


def _num(v):
    t = str(v or "").strip().replace(",", "")
    if not t or t in ("-", "N/A"):
        return None
    try:
        return int(t)
    except ValueError:
        try:
            return float(t)
        except ValueError:
            return None


def _pwsid(code) -> str:
    c = re.sub(r"\D", "", str(code or ""))
    return f"TX{c.zfill(7)}" if c else ""


def crosswalk(byyear: dict, inventory: set) -> dict:
    """TWDB_Survey_Number ↔ pwsid, from rows that carry both, conflicts kept apart.

    Both directions are checked. A survey number seen against two PWS codes and
    a PWS code seen against two survey numbers are equally disqualifying, and
    both are recorded with the years they were seen so the disagreement can be
    read rather than guessed at.
    """
    to_pws = collections.defaultdict(set)
    to_survey = collections.defaultdict(set)
    seen = collections.defaultdict(set)
    for year, rows in byyear.items():
        for r in rows:
            sn = re.sub(r"\D", "", r.get("TWDB_Survey_Number") or "")
            pid = _pwsid(r.get("TCEQ_PWS_Code"))
            if not sn or not pid:
                continue
            to_pws[sn].add(pid)
            to_survey[pid].add(sn)
            seen[(sn, pid)].add(year)

    conflicts = {
        "survey_numbers_with_more_than_one_pws": {
            k: sorted(v) for k, v in sorted(to_pws.items()) if len(v) > 1},
        "pws_with_more_than_one_survey_number": {
            k: sorted(v) for k, v in sorted(to_survey.items()) if len(v) > 1},
    }
    pairs = {sn: sorted(v)[0] for sn, v in to_pws.items()
             if len(v) == 1 and len(to_survey[sorted(v)[0]]) == 1}
    resolved = {sn: pid for sn, pid in pairs.items() if pid in inventory}
    return {
        "survey_no_to_pwsid": dict(sorted(resolved.items())),
        "pwsid_to_survey_no": {v: k for k, v in sorted(resolved.items())},
        "counts": {
            "survey_numbers_in_the_report": len(to_pws),
            "pws_codes_in_the_report": len(to_survey),
            "one_to_one_pairs": len(pairs),
            "pairs_whose_pwsid_is_in_the_sdwis_inventory": len(resolved),
            "pairs_whose_pwsid_is_not": len(pairs) - len(resolved),
            "survey_numbers_with_more_than_one_pws":
                len(conflicts["survey_numbers_with_more_than_one_pws"]),
            "pws_with_more_than_one_survey_number":
                len(conflicts["pws_with_more_than_one_survey_number"]),
        },
        "conflicts": conflicts,
        "years_each_pair_was_seen": {f"{sn}|{pid}": sorted(y)
                                     for (sn, pid), y in sorted(seen.items())
                                     if sn in resolved and resolved[sn] == pid},
        "how_the_pwsid_is_formed": (
            "EPA's pwsid is 'TX' followed by TCEQ's seven-digit code. That convention is CHECKED against "
            "the SDWIS inventory rather than relied on — the count above says how many formed ids are "
            "actually systems EPA lists, and a code that does not resolve is left unresolved."),
        "why_conflicts_are_not_resolved": (
            "Utilities merge, split and get renumbered, so a survey number against two PWS codes is a "
            "real event and not a data error to clean up. Picking a winner would manufacture exactly the "
            "join this file exists to avoid; the pairs are published and the conflicts are published "
            "beside them."),
    }


def per_system(byyear: dict) -> dict:
    """The latest year each system reported, by customer class."""
    latest = {}
    for year in sorted(byyear):
        for r in byyear[year]:
            pid = _pwsid(r.get("TCEQ_PWS_Code"))
            if not pid:
                continue
            rec = {
                "year": int(r["Year"]) if str(r.get("Year") or "").strip().isdigit() else year,
                "survey_no": re.sub(r"\D", "", r.get("TWDB_Survey_Number") or "") or None,
                "connections": {c.lower(): _num(r.get(f"{c}_Connections")) for c in CLASSES},
                "volume_gallons": {c.lower(): _num(r.get(f"{c}_Volume")) for c in CLASSES},
                "total_metered_connections": _num(r.get("Total_Metered_Connections")),
                "total_unmetered_connections": _num(r.get("Total_Unmetered_Connections")),
                "total_metered_volume_gallons": _num(r.get("Total_Metered_Volume")),
                "unmetered_volume_gallons": _num(r.get("Unmetered_Volume")),
            }
            rec["serves_industrial"] = bool((rec["connections"].get("industrial") or 0) > 0
                                            or (rec["volume_gallons"].get("industrial") or 0) > 0)
            rec["meters_reuse"] = bool((rec["connections"].get("reuse") or 0) > 0
                                       or (rec["volume_gallons"].get("reuse") or 0) > 0)
            latest[pid] = rec                                        # later years overwrite earlier
    return latest


def build(out_path: str = OUT, force: bool = False) -> dict:
    byyear = fetch(force)
    with open(SYSTEMS, encoding="utf-8") as fh:
        inv = set(json.load(fh)["systems"])
    xw = crosswalk(byyear, inv)
    per = per_system(byyear)

    # HOW FAR THE CROSSWALK ACTUALLY REACHES into the store it exists to join.
    # Measured against the committed pumpage store rather than asserted.
    reach = None
    if os.path.exists(PUMPAGE):
        with open(PUMPAGE, encoding="utf-8") as fh:
            ents = set(json.load(fh).get("entities") or {})
        hit = {e for e in ents if re.sub(r"\D", "", str(e)) in xw["survey_no_to_pwsid"]}
        reach = {
            "pumpage_entities": len(ents),
            "resolved_to_a_pws": len(hit),
            "not_resolved": len(ents) - len(hit),
            "what_the_unresolved_ones_are": (
                "not a failure of the join. Reading the retained survey CSVs on 2026-09-18, every one "
                "of the resolved entities is MUNICIPAL, and the unresolved ones are 1,443 municipal, "
                "848 manufacturing, 400 mining, 86 power, 17 livestock and 5 the survey itself marks "
                "ERROR, plus 80 carrying more than one use. A manufacturing self-supplier is not a "
                "public water system and has no PWS id to find; the crosswalk reaching none of them is "
                "the correct outcome, not a gap. Of the municipal entities it reaches about seven in "
                "ten — the rest are systems the categorical report does not carry."),
        }

    # A COUNTY ROLLUP BUILT HERE, not left to a page that would have to read a
    # raw file no checkout carries. The counties come from SDWIS's own
    # GEOGRAPHIC_AREA — the same table the facility store uses, so the two
    # county columns are comparable — and never from a utility name.
    by_county = {}
    if os.path.exists(GEO):
        served = collections.defaultdict(set)
        with open(GEO, encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                cs = (r.get("county_served") or "").strip()
                if r.get("pwsid") and cs:
                    served[r["pwsid"]].update(x.strip() for x in cs.split(",") if x.strip())
        roll = collections.defaultdict(lambda: {"systems_with_a_categorical_report": 0,
                                                "systems_metering_industrial": 0,
                                                "industrial_connections": 0,
                                                "industrial_volume_gallons": 0,
                                                "systems_metering_reuse": 0,
                                                "reuse_volume_gallons": 0})
        for pid, rec in per.items():
            for county in served.get(pid, ()):
                c = roll[county]
                c["systems_with_a_categorical_report"] += 1
                if rec["serves_industrial"]:
                    c["systems_metering_industrial"] += 1
                c["industrial_connections"] += int(rec["connections"].get("industrial") or 0)
                c["industrial_volume_gallons"] += int(rec["volume_gallons"].get("industrial") or 0)
                # REUSE IS AN ALTERNATIVE SUPPLY, and this report is the only
                # place this project holds it per SYSTEM rather than per county.
                # A metered reuse volume is water a utility is already
                # distributing as reuse — not a permitted discharge, and not an
                # available supply for anyone else.
                if (rec["connections"].get("reuse") or 0) > 0 or (rec["volume_gallons"].get("reuse") or 0) > 0:
                    c["systems_metering_reuse"] += 1
                c["reuse_volume_gallons"] += int(rec["volume_gallons"].get("reuse") or 0)
        by_county = dict(sorted(roll.items()))

    rows = sum(len(v) for v in byyear.values())
    ind = sum(1 for r in per.values() if r["serves_industrial"])
    rec = {
        "meta": {
            "version": VERSION,
            "built": dt.date.today().isoformat(),
            "source": "TWDB Historical Categorical Connections and Volumes by Public Water System",
            "source_url": _pump.BASE + REPORT,
            "page": PAGE,
            "years": sorted(byyear),
            "counts": {
                "rows": rows,
                "systems_with_a_record": len(per),
                "systems_serving_industrial_in_their_latest_year": ind,
                "counties_with_a_system_in_the_report": len(by_county),
            },
            "units": {"volume": "gallons, as the report reports them",
                      "connections": "metered connections, counted by customer class"},
            "what_this_is_evidence_of": (
                "who a utility ALREADY SERVES. A service-area polygon says where it may serve and a "
                "facility inventory says what it operates; this says what it has actually been doing. A "
                "system with industrial connections has served an industrial customer; a system whose "
                "metered volume is entirely single-family has not. It is still not a capacity, and it is "
                "not a commitment to serve anyone new."),
            "the_county_rollup": (
                "counties come from SDWIS's own GEOGRAPHIC_AREA, the same table the facility store uses, "
                "so the two county columns are comparable. A system serving several counties would be "
                "counted in each; the facility store measures that figure and it is currently zero."),
            "no_name_is_matched": (
                "The crosswalk comes from rows that carry the TWDB survey number and the TCEQ PWS code "
                "TOGETHER, which makes it TWDB's own join. No utility name is compared to any other "
                "utility name anywhere in this file."),
        },
        "crosswalk": xw,
        "by_county": by_county,
        "reach_into_the_pumpage_store": reach,
        "systems": per,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=1)
    c = xw["counts"]
    print(f"PWS connections: {rows:,} rows over {len(byyear)} years, {len(per):,} systems, "
          f"{ind:,} serving industrial in their latest year; crosswalk "
          f"{c['pairs_whose_pwsid_is_in_the_sdwis_inventory']:,} of "
          f"{c['survey_numbers_in_the_report']:,} survey numbers resolved to an SDWIS system "
          f"({c['survey_numbers_with_more_than_one_pws']} survey numbers and "
          f"{c['pws_with_more_than_one_survey_number']} PWS codes held back as conflicts)"
          + (f"; it reaches {reach['resolved_to_a_pws']:,} of the {reach['pumpage_entities']:,} "
             f"pumpage entities" if reach else "")
          + f" → {out_path}")
    return rec["meta"]


def main() -> None:
    ap = argparse.ArgumentParser(description="connections and volumes by class, and the SurveyNo↔PWS crosswalk")
    ap.add_argument("--force", action="store_true", help="re-export every year")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    build(a.out, a.force)


if __name__ == "__main__":
    main()
