#!/usr/bin/env python3
"""
taxroll_import — an appraisal district's own roll export into the tax-roll
file the taxroll pass stamps from: exemptions, the open-space (1-d-1)
appraisal and its two values, per account.
    python3 platform/etl/taxroll_import.py --district hcad --county Harris     <dir with Real_acct_owner.zip and Real_jur_exempt.zip>
    python3 platform/etl/taxroll_import.py --district dcad --county Dallas     <DCAD2025_CURRENT.ZIP>
    python3 platform/etl/taxroll_import.py --district wcad --county Williamson <dir with wcad_property.csv, wcad_land.csv, wcad_exemptions.csv>
    python3 platform/etl/taxroll_import.py --district hcad --county Harris --fetch   # download the district's files first
Writes cad_local/<County>.taxroll.json (gitignored with the rest of cad_local):
    {"_meta": {district, source, as_of, accounts, ...}, "<parcel key>": {...}}
keyed by the same key the county file uses (HCAD's 13-digit account, DCAD's
17-character account, WCAD's QuickRefID), one record per account:
    ex    exemption codes in one vocabulary (below); [] where the roll shows none
    sa    "open-space" where the account carries 1-d-1 / ag productivity
          appraisal (an ag-use value above zero or the district's ag flag),
          else "none"
    agu   the productivity (ag-use) value the account is taxed on
    agm   the market value of the land under that appraisal — what the
          district says the same land is worth at market, and the base of
          the rollback tax on a change of use
    mkt   the account's total market value
    tot   True where the account is totally exempt (public, charitable,
          religious, under the minimum taxable value)
    cls   the state property class the district files it under (A1, D1, X1 …)
Owner names, mailing addresses, situs and legal descriptions in the exports
are read past and never written.

The vocabulary (one code per exemption kind, whatever the district calls it):
    HS   residence homestead            OV65  over-65 (incl. surviving spouse)
    DP   disabled person                DV    disabled veteran, partial
    DVT  disabled veteran, total        SS    surviving spouse (armed forces / first responder)
    TOT  total exemption                ABT   abatement (Chapter 312)
    FP   freeport                       PC    pollution control
    SOL  solar / energy                 HIS   historic site
    CHAR charitable / low-income / community housing
    CBL  circuit-breaker limitation (Tax Code 23.231)
    BI   builders' inventory            AG    open-space / agricultural appraisal
    WSA  waiver of special appraisal    TIF   tax increment financing
    OTH  anything else the district lists
An appraisal district's roll is a public record (Tax Code 25.02 and 25.025)
published by the district itself; nothing here is licensed data.
"""
from __future__ import annotations
import argparse, csv, io, json, os, re, sys, time, zipfile
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
CAD = os.path.join(ROOT, "cad_local")

HCAD_FILES = {"Real_acct_owner.zip": "https://download.hcad.org/data/CAMA/{year}/Real_acct_owner.zip",
              "Real_jur_exempt.zip": "https://download.hcad.org/data/CAMA/{year}/Real_jur_exempt.zip"}
DCAD_URL = ("https://www.dallascad.org/ViewPDFs.aspx?type=3&id=%5C%5CDCAD.ORG%5CWEB%5CWEBDATA%5CWEBFORMS"
            "%5CDATA%20PRODUCTS%5CDCAD{year}_CURRENT.ZIP")
WCAD_SETS = {"wcad_property.csv": "ij43-xknu", "wcad_land.csv": "2ckt-cqwj", "wcad_exemptions.csv": "nbn7-h4pp"}
WCAD_URL = "https://data.wcad.org/api/views/{id}/rows.csv?accessType=DOWNLOAD"

# each district's codes into the one vocabulary
HCAD_CODES = {"RES": "HS", "PAR": "HS", "APR": "HS", "PRO": "HS", "OVR": "OV65", "POV": "OV65", "APO": "OV65", "SUR": "OV65",
              "DIS": "DP", "PDS": "DP", "APD": "DP", "VTX": "DVT", "STX": "DVT", "VCH": "DVT", "SSA": "SS", "SSD": "SS", "STT": "SS",
              "TOT": "TOT", "UND": "TOT", "SPE": "TOT", "SPX": "TOT", "PEX": "TOT", "ABT": "ABT", "POL": "PC", "SOL": "SOL",
              "HIS": "HIS", "LIH": "CHAR", "MCL": "OTH"}
DCAD_CODES = {"1": "HS", "2": "OV65", "5": "DP", "3": "DV", "15": "DV", "16": "DVT", "14": "TOT", "8": "ABT", "7": "AG",
              "10": "FP", "11": "PC", "9": "HIS"}
WCAD_CODES = {"Homestead": "HS", "Local Only Homestead": "HS", "Tax Code 11.13(c) Exemption": "OV65", "Tax Code 11.13(c) Exemption TD": "OV65",
              "Tax code 11.13C Exemption": "OV65", "Tax code 11.13C Exemption TD": "OV65", "Prorated Over 65": "OV65",
              "Disabled Person": "DP", "DP Tax Deferral": "DP", "Prorated Disabled Persons": "DP", "Disabled Veteran": "DV",
              "Disabled Veteran Tax Deferral": "DV", "Charity Donated DV Homestead": "DVT", "Frist Responder Surviving Spouse": "SS",
              "First Responder Surviving Spouse": "SS", "Exempt Property": "TOT", "Exempt - State Owned": "TOT", "Governmental": "TOT",
              "Prorated Full Exemption": "TOT", "House Bill 366": "TOT", "Abatement": "ABT", "Freeport": "FP", "Goods in Transit": "FP",
              "Pollution Control": "PC", "Solar": "SOL", "Energy": "SOL", "Energy Storage System": "SOL", "Historical": "HIS",
              "Primarily Charitable": "CHAR", "Community Housing Dev 2004": "CHAR", "Comm Housing Dev - 2004": "CHAR",
              "Community Housing Dev -HB 3191": "CHAR", "Circuit Breaker Limitation": "CBL", "Builders Inventory": "BI",
              "Agriculture Use": "AG", "Agriculture use": "AG", "Waiver of Special Appraisal": "WSA", "Waiver of Special Appr": "WSA",
              "Tax Increment Financing": "TIF"}
TOTAL = {"TOT"}


def _f(v) -> float:
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def _rec(cls: str, mkt: float, land: float, assessed: float | None, agu: float, ex: list, ag_flag: bool = False,
         agm: float | None = None) -> dict:
    """One normalised record. The ag market value is the district's where it
    gives one (Dallas's land segments); elsewhere it is what the special
    appraisal took off the assessment — market less assessed plus the
    productivity value — bounded by the land value, since only land is
    appraised at productivity."""
    codes = sorted(set(c for c in ex if c))
    sa = "open-space" if (agu > 0 or ag_flag or "AG" in codes) else "none"
    if sa == "open-space" and "AG" not in codes:
        codes.append("AG"); codes.sort()
    if agm is None and sa == "open-space" and assessed is not None and mkt > 0:
        agm = max(0.0, min(land, mkt - assessed + agu)) if land > 0 else max(0.0, mkt - assessed + agu)
    out = {"ex": codes, "sa": sa, "mkt": round(mkt), "tot": any(c in TOTAL for c in codes), "cls": cls or None}
    if sa == "open-space":
        out["agu"] = round(agu)
        if agm is not None:
            out["agm"] = round(agm)
    return out


def _hcad_code(c: str) -> str:
    """HCAD's partial veteran codes carry the rating band in the code (V11–V24)
    and the survivor's in VS1–VS4; the rest map one to one."""
    if c in HCAD_CODES:
        return HCAD_CODES[c]
    if c.startswith("VS"):
        return "SS"
    if c.startswith("V"):
        return "DV"
    return "OTH"


# ---------------------------------------------------------------- Harris (HCAD)
def read_hcad(src_dir: str) -> tuple[dict, dict]:
    """real_acct.txt for the values and the state class, jur_exempt_cd.txt for
    the exemption codes (one row per account, codes space-separated)."""
    acct_zip = os.path.join(src_dir, "Real_acct_owner.zip"); ex_zip = os.path.join(src_dir, "Real_jur_exempt.zip")
    codes = {}
    with zipfile.ZipFile(ex_zip) as z, io.TextIOWrapper(z.open("jur_exempt_cd.txt"), encoding="latin-1") as fh:
        next(fh)
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2:
                codes[parts[0].strip()] = [_hcad_code(c) for c in parts[1].split()]
    out, n, year, asof = {}, 0, None, None
    with zipfile.ZipFile(acct_zip) as z:
        asof = date(*z.getinfo("real_acct.txt").date_time[:3]).isoformat()
        with io.TextIOWrapper(z.open("real_acct.txt"), encoding="latin-1") as fh:
            hdr = fh.readline().rstrip("\n").split("\t"); ix = {h: i for i, h in enumerate(hdr)}
            for line in fh:
                f = line.rstrip("\n").split("\t")
                if len(f) < len(hdr):
                    continue
                acct = f[ix["acct"]].strip()
                if not acct:
                    continue
                n += 1; year = year or f[ix["yr"]].strip()
                cls = f[ix["state_class"]].strip()
                ex = list(codes.get(acct, []))
                if cls.startswith("X") and "TOT" not in ex:
                    ex.append("TOT")
                out[acct] = _rec(cls, _f(f[ix["tot_mkt_val"]]), _f(f[ix["land_val"]]), _f(f[ix["assessed_val"]]),
                                 _f(f[ix["ag_val"]]), ex)
    meta = {"district": "Harris Central Appraisal District (HCAD)", "source": "download.hcad.org/data/CAMA real_acct.txt + jur_exempt_cd.txt",
            "roll_year": year, "as_of": asof, "accounts": n}
    return out, meta


# ---------------------------------------------------------------- Dallas (DCAD)
def read_dcad(zip_path: str) -> tuple[dict, dict]:
    """ACCOUNT_APPRL_YEAR.CSV for market, land, ag-use value and the state
    code; LAND.CSV for the market value of the ag-flagged land segments;
    ACCT_EXEMPT_VALUE.CSV for the exemptions actually applied (a code with
    nothing applied to any unit — the child-care placeholder on every
    account — is not an exemption)."""
    z = zipfile.ZipFile(zip_path)

    def rows(name):
        with io.TextIOWrapper(z.open(name), encoding="latin-1", newline="") as fh:
            yield from csv.DictReader(fh)

    ex, agm = {}, {}
    for r in rows("ACCT_EXEMPT_VALUE.CSV"):
        applied = sum(_f(r.get(k)) for k in ("CITY_APPLD_VAL", "CNTY_APPLD_VAL", "ISD_APPLD_VAL", "HOSPITAL_APPLD_VAL", "COLLEGE_APPLD_VAL", "SPCL_APPLIED_VAL"))
        code = DCAD_CODES.get((r.get("EXEMPTION_CD") or "").strip())
        if code and (applied > 0 or code in ("AG", "TOT")):
            ex.setdefault(r["ACCOUNT_NUM"].strip(), []).append(code)
    for r in rows("TOTAL_EXEMPTION.CSV"):
        ex.setdefault(r["ACCOUNT_NUM"].strip(), []).append("TOT")
    for r in rows("LAND.CSV"):
        if (r.get("AG_USE_IND") or "").strip().upper() == "Y":
            a = r["ACCOUNT_NUM"].strip(); agm[a] = agm.get(a, 0.0) + _f(r.get("VAL_AMT"))
    out, n, year = {}, 0, None
    asof = date(*z.getinfo("ACCOUNT_APPRL_YEAR.CSV").date_time[:3]).isoformat()
    for r in rows("ACCOUNT_APPRL_YEAR.CSV"):
        a = r["ACCOUNT_NUM"].strip()
        if not a or (r.get("DIVISION_CD") or "").strip() == "BPP":
            continue                                             # business personal property is not a parcel
        n += 1; year = year or r.get("APPRAISAL_YR")
        agu = _f(r.get("AG_USE_VAL"))
        out[a] = _rec((r.get("SPTD_CODE") or "").strip(), _f(r.get("TOT_VAL")), _f(r.get("LAND_VAL")), None, agu,
                      ex.get(a, []), ag_flag=a in agm, agm=agm.get(a) if a in agm else None)
    z.close()
    meta = {"district": "Dallas Central Appraisal District (DCAD)", "source": f"dallascad.org DCAD{year}_CURRENT.ZIP (ACCOUNT_APPRL_YEAR, LAND, ACCT_EXEMPT_VALUE, TOTAL_EXEMPTION)",
            "roll_year": year, "as_of": asof, "accounts": n}
    return out, meta


# ---------------------------------------------------------------- Williamson (WCAD)
def read_wcad(src_dir: str) -> tuple[dict, dict]:
    """The open-data portal's Property export (values, keyed by QuickRefID),
    Land export (the ag flag and state code per land segment) and Exemptions
    (active exemptions per PropertyID, named as the district names them)."""
    by_pid, ex = {}, {}
    asof = None
    with open(os.path.join(src_dir, "wcad_exemptions.csv"), encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if (r.get("ExemptionStatusCode") or "").strip() not in ("A", "AR"):
                continue                                         # only active ones; Q/R/I are queued, removed, inactive
            code = WCAD_CODES.get((r.get("ExemptionTypeDescription") or "").strip(), "OTH")
            ex.setdefault(r["PropertyID"].strip(), []).append(code)
            asof = asof or (r.get("DataDate") or "")[:10]
    ag_pid, cls_pid = set(), {}
    with open(os.path.join(src_dir, "wcad_land.csv"), encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            pid = r["PropertyID"].strip()
            if (r.get("AgFlag") or "").strip().upper() in ("Y", "L"):
                ag_pid.add(pid)
            sc = (r.get("StateCode") or "").strip()
            if sc and pid not in cls_pid:
                cls_pid[pid] = sc
    out, n = {}, 0
    with open(os.path.join(src_dir, "wcad_property.csv"), encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            key, pid = (r.get("QuickRefID") or "").strip(), r["PropertyID"].strip()
            if not key:
                continue
            n += 1
            out[key] = _rec(cls_pid.get(pid, ""), _f(r.get("CurrMarketValue")), _f(r.get("CurrLandValue")), _f(r.get("CurrAssessedValue")),
                            _f(r.get("CurrAgValue")), ex.get(pid, []), ag_flag=pid in ag_pid)
            by_pid[pid] = key
    if asof:
        m = re.match(r"(\d\d)/(\d\d)/(\d{4})", asof)
        asof = f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else asof
    meta = {"district": "Williamson Central Appraisal District (WCAD)", "source": "data.wcad.org Property, Land and Exemptions exports",
            "roll_year": None, "as_of": asof, "accounts": n}
    return out, meta


READERS = {"hcad": read_hcad, "dcad": read_dcad, "wcad": read_wcad}


def fetch_district(district: str, dest_dir: str, year: int) -> str:
    """Download the district's files into dest_dir; returns the path the reader wants."""
    from statewide_pull import fetch
    os.makedirs(dest_dir, exist_ok=True)
    if district == "hcad":
        for name, url in HCAD_FILES.items():
            if not fetch(url.format(year=year), os.path.join(dest_dir, name)):
                raise SystemExit(f"{name} would not download")
        return dest_dir
    if district == "dcad":
        p = os.path.join(dest_dir, f"DCAD{year}_CURRENT.zip")
        if not fetch(DCAD_URL.format(year=year), p):
            raise SystemExit("the DCAD product would not download")
        return p
    if district == "wcad":
        for name, sid in WCAD_SETS.items():
            if not fetch(WCAD_URL.format(id=sid), os.path.join(dest_dir, name)):
                raise SystemExit(f"{name} would not download")
        return dest_dir
    raise SystemExit(f"no fetcher for {district}")


def write(county: str, recs: dict, meta: dict, cad_dir: str = CAD) -> str:
    dest = os.path.join(cad_dir, f"{county}.taxroll.json")
    body = dict(recs)
    body["_meta"] = dict(meta, county=county, imported=time.strftime("%Y-%m-%d"),
                         licence="public record: the appraisal district's own roll export (Tax Code 25.02, 25.025); owner names and addresses not kept",
                         open_space=sum(1 for r in recs.values() if r.get("sa") == "open-space"),
                         total_exempt=sum(1 for r in recs.values() if r.get("tot")),
                         homestead=sum(1 for r in recs.values() if "HS" in r.get("ex", [])))
    os.makedirs(cad_dir, exist_ok=True)
    tmp = dest + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(body, fh, separators=(",", ":"))
    os.replace(tmp, dest)
    return dest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?", help="the district's directory or zip (see the module docstring)")
    ap.add_argument("--district", required=True, choices=sorted(READERS))
    ap.add_argument("--county", required=True)
    ap.add_argument("--fetch", action="store_true", help="download the district's files into the source directory first")
    ap.add_argument("--year", type=int, default=date.today().year - 1, help="roll year for the download URLs")
    ap.add_argument("--cad-dir", default=CAD)
    a = ap.parse_args()
    src = a.source or os.path.join(a.cad_dir, "src", "taxroll", a.district)
    if a.fetch:
        src = fetch_district(a.district, src if os.path.isdir(src) or not a.source else os.path.dirname(src), a.year)
    t0 = time.time()
    recs, meta = READERS[a.district](src)
    dest = write(a.county, recs, meta, a.cad_dir)
    m = json.load(open(dest, encoding="utf-8"))["_meta"]
    print(f"{a.county}: {m['accounts']:,} accounts from {m['district']} (roll {m.get('roll_year') or '—'}, as of {m['as_of']}) -> {dest}  "
          f"open-space {m['open_space']:,}  totally exempt {m['total_exempt']:,}  homestead {m['homestead']:,}  ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
