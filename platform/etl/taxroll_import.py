#!/usr/bin/env python3
"""
taxroll_import — an appraisal district's own roll export into the tax-roll
file the taxroll pass stamps from: exemptions, the open-space (1-d-1)
appraisal and its two values, per account.
    python3 platform/etl/taxroll_import.py --district hcad --county Harris     <dir with Real_acct_owner.zip and Real_jur_exempt.zip>
    python3 platform/etl/taxroll_import.py --district dcad --county Dallas     <DCAD2025_CURRENT.ZIP>
    python3 platform/etl/taxroll_import.py --district wcad --county Williamson <dir with wcad_property.csv, wcad_land.csv, wcad_exemptions.csv>
    python3 platform/etl/taxroll_import.py --district pacs --county Johnson   <the district's certified export zip: externalnal.tab + externalexemptions.tab>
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
    unknown_ex = ex is None
    codes = sorted(set(c for c in (ex or []) if c))
    sa = "open-space" if (agu > 0 or ag_flag or "AG" in codes) else "none"
    if sa == "open-space" and "AG" not in codes:
        codes.append("AG"); codes.sort()
    if agm is None and sa == "open-space" and assessed is not None and mkt > 0:
        agm = max(0.0, min(land, mkt - assessed + agu)) if land > 0 else max(0.0, mkt - assessed + agu)
    tot = any(c in TOTAL for c in codes) or (cls or "").upper().startswith("X")
    if tot and "TOT" not in codes:
        codes.append("TOT"); codes.sort()
    out = {"ex": (None if unknown_ex else codes), "sa": sa, "mkt": round(mkt), "tot": tot, "cls": cls or None}
    # THE LAND VALUE TRAVELS. StratMap's LAND_VALUE is empty for a third of the
    # state (Tarrant, Travis, Williamson, El Paso, Cameron, Smith …), and the
    # district's own roll prints it on every account; the tax-roll pass stamps
    # it where the county file has none, so land_value_per_acre can be measured.
    if land and land > 0:
        out["land"] = round(land)
    if sa == "open-space":
        if agu > 0:
            out["agu"] = round(agu)                              # absent where the export carries no productivity value
        if agm is not None:
            out["agm"] = round(agm)
    return out


class Roll:
    """One record per parcel key, built from rows that are not accounts.

    An appraisal export is not a list of accounts. PACS joins each account to
    its buildings, its agents and its situs and legal lines, so one account
    arrives on as many rows as it has of those — Johnson's 111,072 rows are
    108,508 accounts, the extra 2,542 being second buildings and second
    agents. `out[key] = _rec(...)` threw those rows away without a word and,
    where two of them disagreed, kept whichever happened to load last.

    So rows accumulate here instead. A record asserts only what its rows
    agree on: a field they disagree about is dropped rather than taken from
    one of them, and the disagreement is recorded. Nothing is summed —
    several rows for one account are one account's value stated twice, and
    adding them would inflate the roll (Johnson by 5.7%, Bastrop by 2.8%,
    measured). Where a key carries several DISTINCT district accounts the
    record says so and keeps every account's id, because that is a real
    thing — undivided interests, a tract split across accounts — and picking
    one of them would be the same defect wearing a different hat.

    The district's own identifier is kept on the record (`acct`) whatever
    internal key the county file uses, so the source identity is never lost.
    """

    def __init__(self) -> None:
        self.accts: dict = {}              # key -> {district account id: record}
        self.rows = 0                      # rows that yielded a key
        self.skipped: dict = {}            # why a row never reached a key
        self.disputed = 0                  # records that had to drop a field
        self.multi = 0                     # keys carrying several district accounts
        self.merged = 0                    # rows that folded into a key already seen

    def skip(self, why: str, n: int = 1) -> None:
        self.skipped[why] = self.skipped.get(why, 0) + n

    def add(self, key: str, rec: dict, acct: str = "") -> None:
        """Offer one source row's record under `key`, from district account `acct`."""
        self.rows += 1
        if key in self.accts:
            self.merged += 1               # counted here, not derived from the answer:
        seen = self.accts.setdefault(key, {})   # a grouping bug must break the equation
        seen[acct] = _agree(seen[acct], rec) if acct in seen else dict(rec)

    def finish(self) -> tuple[dict, dict]:
        out: dict = {}
        for key, seen in self.accts.items():
            ids = sorted(a for a in seen if a)
            recs = list(seen.values())
            rec = dict(recs[0])
            for other in recs[1:]:
                rec = _agree(rec, other)
            rec = dict(rec)
            fell_out = bool(rec.pop("_dropped", False))
            if len(seen) > 1:
                self.multi += 1
                rec["accounts"] = len(seen)
                rec["note"] = (f"{len(seen)} district accounts share this parcel key"
                               + (f"; what they disagree on is left unknown rather than taken from one of "
                                  f"them, and no value is summed" if fell_out else
                                  f" and agree on every field this reads"))
            elif fell_out:
                rec["note"] = ("the district's own rows for this account disagree; what they disagree on "
                               "is left unknown rather than taken from whichever loaded last")
            if fell_out:
                self.disputed += 1
            if ids:
                rec["acct"] = ids[0] if len(ids) == 1 else ids
            out[key] = rec
        merged = self.merged
        not_keyed = sum(self.skipped.values())
        # Five counts that are NOT the same number and must never be reported
        # as one. `records` is parcel aggregates; `district_accounts` is how
        # many accounts the district actually published behind them. Equality
        # between a metadata field and a record count proves that the file was
        # written whole — it proves nothing at all about accounts.
        accts = set()
        for key, seen in self.accts.items():
            accts.update(a for a in seen if a)
        led = {"source_rows": self.rows + not_keyed, "keyed_rows": self.rows, "rows_not_keyed": not_keyed,
               "why_not_keyed": dict(sorted(self.skipped.items())) or None,
               "rows_merged_into_a_record": merged, "records": len(out),
               "district_accounts": len(accts),
               "keys_with_several_accounts": self.multi, "records_with_disputed_fields": self.disputed}
        if merged + len(out) != self.rows:
            raise ValueError(f"tax-roll books do not balance: {self.rows:,} keyed rows != "
                             f"{merged:,} merged + {len(out):,} records")
        return out, led


_MISSING = object()


def _agree(a: dict, b: dict) -> dict:
    """What two rows for the same thing both say. A field they disagree on is
    removed — an unknown value is honest where an arbitrary one is not — and
    the record remembers that something was dropped. `ex` is a list: two rows
    naming different exemptions have not both been believed, so it goes to
    None (unknown) rather than to a union no district published."""
    if a == b:
        return a
    out: dict = {}
    dropped = bool(a.get("_dropped")) or bool(b.get("_dropped"))
    for k in (set(a) | set(b)) - {"_dropped", "note"}:
        av, bv = a.get(k, _MISSING), b.get(k, _MISSING)
        if av == bv:
            out[k] = av
        elif k == "ex":
            out[k] = None; dropped = True                 # unknown, never a union
        else:
            dropped = True
    out["_dropped"] = dropped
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
    roll, year, asof = Roll(), None, None
    with zipfile.ZipFile(acct_zip) as z:
        asof = date(*z.getinfo("real_acct.txt").date_time[:3]).isoformat()
        with io.TextIOWrapper(z.open("real_acct.txt"), encoding="latin-1") as fh:
            hdr = fh.readline().rstrip("\n").split("\t"); ix = {h: i for i, h in enumerate(hdr)}
            for line in fh:
                f = line.rstrip("\n").split("\t")
                if len(f) < len(hdr):
                    roll.skip("short line"); continue
                acct = f[ix["acct"]].strip()
                if not acct:
                    roll.skip("no account number"); continue
                year = year or f[ix["yr"]].strip()
                cls = f[ix["state_class"]].strip()
                ex = list(codes.get(acct, []))
                if cls.startswith("X") and "TOT" not in ex:
                    ex.append("TOT")
                roll.add(acct, _rec(cls, _f(f[ix["tot_mkt_val"]]), _f(f[ix["land_val"]]), _f(f[ix["assessed_val"]]),
                                    _f(f[ix["ag_val"]]), ex), acct)
    out, led = roll.finish()
    meta = {"district": "Harris Central Appraisal District (HCAD)", "source": "download.hcad.org/data/CAMA real_acct.txt + jur_exempt_cd.txt",
            "roll_year": year, "as_of": asof, "accounts": len(out), "ledger": led}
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
    roll, year = Roll(), None
    asof = date(*z.getinfo("ACCOUNT_APPRL_YEAR.CSV").date_time[:3]).isoformat()
    for r in rows("ACCOUNT_APPRL_YEAR.CSV"):
        a = r["ACCOUNT_NUM"].strip()
        if not a:
            roll.skip("no account number"); continue
        if (r.get("DIVISION_CD") or "").strip() == "BPP":
            roll.skip("business personal property, not a parcel"); continue
        year = year or r.get("APPRAISAL_YR")
        agu = _f(r.get("AG_USE_VAL"))
        roll.add(a, _rec((r.get("SPTD_CODE") or "").strip(), _f(r.get("TOT_VAL")), _f(r.get("LAND_VAL")), None, agu,
                         ex.get(a, []), ag_flag=a in agm, agm=agm.get(a) if a in agm else None), a)
    out, led = roll.finish()
    z.close()
    meta = {"district": "Dallas Central Appraisal District (DCAD)", "source": f"dallascad.org DCAD{year}_CURRENT.ZIP (ACCOUNT_APPRL_YEAR, LAND, ACCT_EXEMPT_VALUE, TOTAL_EXEMPTION)",
            "roll_year": year, "as_of": asof, "accounts": len(out), "ledger": led}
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
    roll = Roll()
    with open(os.path.join(src_dir, "wcad_property.csv"), encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            key, pid = (r.get("QuickRefID") or "").strip(), r["PropertyID"].strip()
            if not key:
                roll.skip("no QuickRefID"); continue
            roll.add(key, _rec(cls_pid.get(pid, ""), _f(r.get("CurrMarketValue")), _f(r.get("CurrLandValue")), _f(r.get("CurrAssessedValue")),
                               _f(r.get("CurrAgValue")), ex.get(pid, []), ag_flag=pid in ag_pid), pid)
            by_pid[pid] = key
    out, led = roll.finish()
    if asof:
        m = re.match(r"(\d\d)/(\d\d)/(\d{4})", asof)
        asof = f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else asof
    meta = {"district": "Williamson Central Appraisal District (WCAD)", "source": "data.wcad.org Property, Land and Exemptions exports",
            "roll_year": None, "as_of": asof, "accounts": len(out), "ledger": led}
    return out, meta


# ---------------------------------------------------------------- the PACS "external" export (most districts)
PACS_CODES = {"HS": "HS", "HSLOC": "HS", "LOC": "HS", "HSCB": "HS", "OV65": "OV65", "O65": "OV65", "O65LOC": "OV65", "OV65S": "OV65", "O65S": "OV65",
              "DP": "DP", "DIS": "DP", "DISLOC": "DP", "DPS": "DP", "DVHS": "DVT", "DVHSS": "DVT", "DVCH": "DVT", "TOT": "TOT", "EX": "TOT", "EX366": "TOT",
              "PWR": "OTH", "POL": "PC", "PC": "PC", "FR": "FP", "FRSS": "SS", "SS": "SS", "MASSS": "SS", "SO": "SOL", "EN": "SOL", "HT": "HIS",
              "CH": "CHAR", "CHODO": "CHAR", "LIH": "CHAR", "CBL": "CBL", "BI": "BI", "AG": "AG", "TIF": "TIF"}


def pacs_code(c: str) -> str:
    """A PACS exemption code into the vocabulary: the common codes by name,
    the rest by their prefix (EX-XV, EX-XG … are total exemptions; DV1–DV4
    and their survivor codes partial veteran; ABT-CITY an abatement)."""
    c = (c or "").strip().upper()
    if c in PACS_CODES:
        return PACS_CODES[c]
    for pre, code in (("EX", "TOT"), ("DVHS", "DVT"), ("DV", "DV"), ("OV65", "OV65"), ("O65", "OV65"), ("HS", "HS"), ("DP", "DP"), ("DIS", "DP"),
                      ("AB", "ABT"), ("FR", "FP"), ("PC", "PC"), ("PO", "PC"), ("SO", "SOL"), ("HT", "HIS"), ("CH", "CHAR"), ("LIH", "CHAR"), ("CB", "CBL")):
        if c.startswith(pre):
            return code
    return "OTH" if c else ""


def _tab_rows(z: zipfile.ZipFile, name: str):
    with io.TextIOWrapper(z.open(name), encoding="latin-1", newline="") as fh:
        head = fh.readline(); fh.seek(0) if fh.seekable() else None
    delim = "\t" if "\t" in head else ","
    with io.TextIOWrapper(z.open(name), encoding="latin-1", newline="") as fh:
        yield from csv.DictReader(fh, delimiter=delim)


def _head(z: zipfile.ZipFile, name: str) -> str:
    with z.open(name) as raw:
        return raw.read(4000).decode("latin-1", "replace").split("\n")[0].upper()


def _find(z: zipfile.ZipFile, stem: str) -> str | None:
    """The member named `stem`, or — for the two PACS tables — any text member
    whose header says what it is (Smith posts them as Extract1.csv and Extract2.csv)."""
    for n in z.namelist():
        if os.path.basename(n).lower() == stem:
            return n
    want = {"externalnal.tab": ("MKT VAL", "GEO ACCOUNT"), "externalexemptions.tab": ("EXEMPT CD",)}.get(stem)
    if want:
        for n in z.namelist():
            if re.search(r"\.(tab|csv|txt)$", n, re.I) and z.getinfo(n).file_size > 200:
                h = _head(z, n)
                if all(w in h for w in want) and (stem != "externalnal.tab" or "EXEMPT CD" not in h):
                    return n
    return None


def county_legals(county: str, cad_dir: str = CAD) -> dict:
    """{normalised legal description: parcel key} for the legals that name
    exactly one parcel in the county file — the join for an export that
    carries no geo id (Bell's), whose legal text comes from the same system."""
    import cadio
    p = os.path.join(cad_dir, f"{county}.json")
    if not os.path.exists(p):
        return {}
    data, _ = cadio.read_lite(p, ("_legal",))
    seen, out = {}, {}
    for apn, r in data.items():
        lg = norm_legal(r.get("_legal"))
        if lg:
            seen[lg] = seen.get(lg, 0) + 1; out[lg] = str(apn)
    return {lg: apn for lg, apn in out.items() if seen[lg] == 1}


def norm_legal(s) -> str:
    return re.sub(r"\s+", " ", str(s or "").upper()).strip()


def read_pacs(zip_path: str, keys: set | None = None, legals: dict | None = None) -> tuple[dict, dict]:
    """The PACS appraisal export as districts post it: externalnal.tab (one
    row per account — the geo account, the land market and productivity
    values, the state code, the assessed and market values) and
    externalexemptions.tab (one row per exemption per taxing unit). The
    account column that matches the county file's keys is chosen by trial:
    Johnson keys its parcels by the geo account (126.0001.00010), Bell's
    file carries a bare parcel id and a zero-padded strap."""
    z = zipfile.ZipFile(zip_path)
    nal, exf = _find(z, "externalnal.tab"), _find(z, "externalexemptions.tab")
    if not nal:
        z.close()
        raise SystemExit(f"{os.path.basename(zip_path)}: no externalnal.tab inside — not a PACS export")
    rows = list(_tab_rows(z, nal))
    hdr = list(rows[0].keys()) if rows else []
    idcols = [h for h in hdr if h and re.search(r"geo|account|parcel|strap|prop", h, re.I)]
    # which id column, in which form, matches the county's keys
    keycol, form = None, "raw"
    if keys:
        col, form, hits = choose_key([{h: (r.get(h) or "").strip() for h in idcols} for r in rows], keys)
        if enough(hits, len(rows)):
            keycol = col
    by_legal = None
    if keycol is None and legals:
        # no id in common: the export's legal lines (externallegal.tab) against the county's, one to one
        lgl, acc = _find(z, "externallegal.tab"), _find(z, "externalacreage.tab")
        if lgl:
            lines = {}
            for r in _tab_rows(z, lgl):
                pid = (r.get("parcel_id") or r.get("PARCEL ID") or "").strip()
                lines.setdefault(pid, []).append((r.get("lgl_dscr") or "").strip())
            count = {}
            for pid, ls in lines.items():
                count[norm_legal(" ".join(ls))] = count.get(norm_legal(" ".join(ls)), 0) + 1
            by_legal = {pid: legals[norm_legal(" ".join(ls))] for pid, ls in lines.items()
                        if count[norm_legal(" ".join(ls))] == 1 and norm_legal(" ".join(ls)) in legals}
            keycol = next((h for h in hdr if h.strip().upper() in ("PARCEL ID", "PARCEL_ID", "ACCOUNT")), None); form = "legal"
    if keycol is None:
        keycol = next((h for h in idcols if "GEO" in h.upper()), idcols[0] if idcols else None); form = "raw"
    keyfn = (lambda v: by_legal.get(v, "")) if by_legal is not None else KEY_FORMS[form]
    acctcol = next((h for h in hdr if h.strip().upper() in ("ACCOUNT", "PARCEL ID", "PARCEL_ID")), None)
    ex, by_acct = {}, {}
    if exf:
        for r in _tab_rows(z, exf):
            a = (r.get("ACCOUNT") or r.get("parcel_id") or r.get("PARCEL ID") or "").strip()
            g = (r.get("GEO ACCOUNT") or r.get("strap") or r.get("STRAP") or "").strip()
            code = pacs_code(r.get("EXEMPT CD") or r.get("exempt_cd") or "")
            if code:
                ex.setdefault(a, set()).add(code); ex.setdefault(g, set()).add(code)
    def col(r, *names):
        for n in names:
            for h in hdr:
                if h.strip().upper() == n:
                    return r.get(h)
        return None
    roll = Roll()
    for r in rows:
        raw = (r.get(keycol) or "").strip() if keycol else ""
        if not raw:
            roll.skip("no id in the export's key column"); continue
        key = keyfn(raw)
        if not key:
            roll.skip("no legal description of its own in the county file"); continue
        acct = (r.get(acctcol) or "").strip() if acctcol else ""
        codes = set(ex.get(acct, ())) | set(ex.get(raw, ()))
        land, prod, land_ass = _f(col(r, "LAND MKT VALUE")), _f(col(r, "PROD LAND VAL", "LAND SPECIAL USE VALUE")), _f(col(r, "LAND ASSESSED VALUE"))
        mkt, ass = _f(col(r, "MKT VAL", "MARKET VALUE")), _f(col(r, "ASSESSED VALUE", "ASSESSED VAL"))
        cls = (col(r, "LAND PTD", "STATE CD", "STATE CODE", "USE CODE") or "").strip()
        agm = max(0.0, land - (land_ass - prod)) if prod > 0 else None
        roll.add(key, _rec(cls, mkt, land, ass, prod, sorted(codes), ag_flag=prod > 0, agm=agm), acct)
    out, led = roll.finish()
    asof = date(*z.getinfo(nal).date_time[:3]).isoformat()
    z.close()
    m = re.search(r"(20[12]\d)", os.path.basename(zip_path))
    meta = {"district": "the appraisal district's PACS export", "source": os.path.basename(zip_path), "roll_year": m.group(1) if m else None,
            "as_of": asof, "accounts": len(out), "ledger": led, "key_column": f"{keycol} ({form})" + (" — joined by legal description, one to one" if by_legal is not None else "")}
    return out, meta


KEY_FORMS = {"raw": lambda v: v, "nozero": lambda v: v.lstrip("0") or v, "R": lambda v: "R" + v, "Rnozero": lambda v: "R" + (v.lstrip("0") or v),
             "nodots": lambda v: re.sub(r"[.\- ]", "", v), "R6": lambda v: "R" + (v.lstrip("0") or v).zfill(6),
             "last": lambda v: (v.split() or [v])[-1],                            # Grayson: "002 1069001" → 1069001
             "dots": lambda v: v.replace("-", "."),                               # Navarro: the roll writes O0025-00-00000-037-06-0, StratMap O0025.00.00000.037.06.0
             "dashes": lambda v: v.replace(".", "-")}                             # the reverse, for a roll that dots what the county file dashes


def enough(hits: int, n: int) -> bool:
    """A key column is trusted when it hits at least 50 keys, or half the rows of a small file."""
    return hits >= max(2, min(50, n // 2))


def choose_key(rows_ids: list, keys: set) -> tuple[str, str, int]:
    """(column, form, hits): over rows_ids = [{column: id, ...}, …], the id
    column and transform whose values the county's keys hold most often —
    Grayson's file keys its parcels by prop id where the county file does,
    Bastrop's county file says R25392 for parcel 25392."""
    best = (None, "raw", 0)
    cols = set(k for r in rows_ids for k in r)
    for col in cols:
        for form, fn in KEY_FORMS.items():
            hits = sum(1 for r in rows_ids if r.get(col) and fn(r[col]) in keys)
            if hits > best[2]:
                best = (col, form, hits)
    return best


def county_keys(county: str, cad_dir: str = CAD, limit: int = 20000) -> set:
    """The first `limit` parcel keys of the county file, for choosing the export's id column."""
    import cadio
    keys = set()
    p = os.path.join(cad_dir, f"{county}.json")
    if not os.path.exists(p):
        return keys
    for apn, _ in cadio.iter_records(p):
        keys.add(str(apn))
        if len(keys) >= limit:
            break
    return keys


# ---------------------------------------------------------------- the PACS legacy fixed-width export (APPRAISAL_INFO.TXT, layout 8.0.x)
LAYOUT_PATH = os.path.join(ROOT, "data", "taxroll", "pacs_appraisal_info_8.0.33.json")
FIXED_FLAGS = {"hs_exempt": "HS", "ov65_exempt": "OV65", "ov65s_exempt": "OV65", "dp_exempt": "DP", "dps_exempt": "DP",
               "dv1_exempt": "DV", "dv2_exempt": "DV", "dv3_exempt": "DV", "dv4_exempt": "DV", "dv1s_exempt": "SS", "dv2s_exempt": "SS",
               "dv3s_exempt": "SS", "dv4s_exempt": "SS", "dvhs_exempt": "DVT", "dvhss_exempt": "DVT", "dvch_exempt": "DVT", "dvchs_exempt": "DVT",
               "ex_exempt": "TOT", "ex366_exempt": "TOT", "ab_exempt": "ABT", "abmno_exempt": "ABT", "en_exempt": "SOL", "so_exempt": "SOL",
               "fr_exempt": "FP", "git_exempt": "FP", "ht_exempt": "HIS", "pc_exempt": "PC", "ch_exempt": "CHAR", "chodo_exempt": "CHAR",
               "lih_exempt": "CHAR", "clt_exempt": "CHAR", "masss_exempt": "SS", "frss_exempt": "SS", "qvss_exempt": "SS", "eco_exempt": "OTH"}


def load_layout(path: str = LAYOUT_PATH) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _fixed_slices(layout: dict) -> dict:
    return {f["name"]: (f["start"] - 1, f["start"] - 1 + f["len"]) for f in layout["fields"]}


def read_pacs_fixed(zip_path: str, keys: set | None = None, layout: dict | None = None) -> tuple[dict, dict]:
    """The legacy PACS export: APPRAISAL_INFO.TXT (or PROP.TXT), one
    fixed-width record per property and owner, in the 8.0.33 layout the
    districts post beside it. Every field this needs — geo id, the ag and
    timber use and market values, the assessed and appraised values, the
    T/F exemption flags, the land state code — sits in that one file. A
    record is checked before it is trusted: the year field must be a year
    and the flags T, F or blank, or the file is not this layout. Exports
    written in 8.0.22, 8.0.30, 8.0.31 and 8.0.34 (the version
    APPRAISAL_HEADER.TXT names) read at these positions too: every layout
    held keeps one field grid, adding only past the previous record length
    (pacs_layout.extends measures it), and all 22 fields cut here answer the
    same span in every version held (pacs_layout.agree_on), the furthest
    ending at column 5,407 — inside 8.0.22's 8,997-character record."""
    layout = layout or load_layout()
    sl = _fixed_slices(layout)
    z = zipfile.ZipFile(zip_path)
    name = next((n for n in z.namelist() if re.search(r"APPRAISAL_INFO\.TXT$|(^|/)PROP\.TXT$", n, re.I)), None)
    if not name:
        z.close()
        raise SystemExit(f"{os.path.basename(zip_path)}: no APPRAISAL_INFO.TXT inside — not a PACS fixed-width export")
    def g(line, f):
        a, b = sl[f]
        return line[a:b].strip()
    roll, bad, year = Roll(), 0, None
    keycol = "geo_id"
    with z.open(name) as raw:
        sample = [next(io.TextIOWrapper(raw, encoding="latin-1", newline=""), "") for _ in range(1)]
        sample += [next(io.TextIOWrapper(raw, encoding="latin-1", newline=""), "") for _ in range(0)]
    with z.open(name) as raw:
        fh = io.TextIOWrapper(raw, encoding="latin-1", newline="")
        sample = [line for _, line in zip(range(50), fh)]
    form = "raw"
    if keys:
        ids = []
        with z.open(name) as raw:
            for line in io.TextIOWrapper(raw, encoding="latin-1", newline=""):
                if len(line) > 2800 and g(line, "prop_type_cd") in ("R", "MH", "M"):
                    ids.append({"geo_id": g(line, "geo_id"), "prop_id": g(line, "prop_id")})
                if len(ids) >= 200000:
                    break
        col, form, hits = choose_key(ids, keys)
        keycol = col if enough(hits, len(ids)) else "geo_id"
    keyfn = KEY_FORMS[form]
    ok_year = sum(1 for l in sample if re.fullmatch(r"0*20\d\d", g(l, "prop_val_yr")))
    ok_flag = sum(1 for l in sample if g(l, "hs_exempt") in ("T", "F", ""))
    if sample and (ok_year < len(sample) * 0.8 or ok_flag < len(sample) * 0.8):
        z.close()
        raise SystemExit(f"{os.path.basename(zip_path)}: APPRAISAL_INFO.TXT does not read as layout {layout['version']} (year ok {ok_year}/{len(sample)}, flags ok {ok_flag}/{len(sample)})")
    with io.TextIOWrapper(z.open(name), encoding="latin-1", newline="") as fh:
        for line in fh:
            if len(line) < 2800:
                bad += 1; roll.skip("short line"); continue
            if g(line, "prop_type_cd") not in ("R", "MH", "M"):
                roll.skip("personal, mineral or auto account, not a parcel"); continue
            key = keyfn(g(line, keycol))
            if not key:
                roll.skip("no id in the export's key column"); continue
            year = year or g(line, "prop_val_yr").lstrip("0")
            codes = [code for f, code in FIXED_FLAGS.items() if f in sl and g(line, f) == "T"]
            if any(f in sl and g(line, f) == "T" for f in sl if f.startswith("ex_x")):
                codes.append("TOT")
            agu, agm = _f(g(line, "ag_use_val")), _f(g(line, "ag_market"))
            tu, tm = _f(g(line, "timber_use")), _f(g(line, "timber_market"))
            if tu > 0:
                codes.append("TIM")
            land = _f(g(line, "land_hstd_val")) + _f(g(line, "land_non_hstd_val")) + agm + tm
            mkt = _f(g(line, "market_value")) if "market_value" in sl else 0.0
            if mkt <= 0:
                mkt = _f(g(line, "appraised_val"))
            # the fixed-width export writes one line per OWNER of an account, so a
            # co-tenancy arrives several times: those lines are one account said
            # several times, never several accounts to be added up.
            roll.add(key, _rec(g(line, "land_state_cd"), mkt, land, _f(g(line, "assessed_val")), agu + tu, sorted(set(codes)),
                               ag_flag=(agu + tu) > 0, agm=(agm + tm) if (agm + tm) > 0 else None), g(line, "prop_id"))
    out, led = roll.finish()
    asof = date(*z.getinfo(name).date_time[:3]).isoformat()
    z.close()
    meta = {"district": "the appraisal district's PACS export (fixed width)", "source": os.path.basename(zip_path), "roll_year": year,
            "as_of": asof, "accounts": len(out), "ledger": led, "key_column": f"{keycol} ({form})", "layout": layout["version"], "short_lines": bad}
    return out, meta


# ---------------------------------------------------------------- Tarrant (TAD)
TAD_WORDS = (("HOMESTEAD GENERAL", "HS"), ("HOMESTEAD OVER65", "OV65"), ("HOMESTEAD DISABLED PERSON", "DP"), ("DISABLED VET 100", "DVT"),
             ("Surviving Spouse of Disabled Vet", "SS"), ("DISABLED VET", "DV"), ("PUBLIC PROPERTY", "TOT"), ("RELIGIOUS", "TOT"), ("PRIVATE SCHOOLS", "TOT"),
             ("CHARITABLE", "CHAR"), ("Income Producing Less than", "TOT"), ("AGRICULTURAL 1D1", "AG"), ("SCENIC LAND", "AG"), ("SOLAR", "SOL"),
             ("Freeport", "FP"), ("Pollution", "PC"), ("HISTORIC", "HIS"), ("Improving Property for Sale Low Income", "CHAR"), ("Abatement", "ABT"),
             ("Childcare", "OTH"))


def tad_code(name: str) -> str | None:
    n = (name or "").strip()
    if not n or re.search(r"Application|Adjustments|Penalty|Extension|Waive|REFERENCE|Notice|DEFERRED|Interstate|Modifier", n, re.I):
        return None                                              # bookkeeping rows, not exemptions
    for word, code in TAD_WORDS:
        if word.lower() in n.lower():
            return code
    return "OTH"


def read_tad(src_dir: str) -> tuple[dict, dict]:
    """Tarrant's pipe-delimited PropertyData_<year>.txt (real and commercial
    accounts, keyed by the GIS link the county file uses; the ag value and
    acres ride on the row) and PropertyData_Exemptions_<year>.txt (one row
    per exemption, named as TAD names them)."""
    main = sorted(p for p in os.listdir(src_dir) if re.match(r"PropertyData_\d{4}.*\.(zip|txt)$", p, re.I) and "Exempt" not in p)[-1]
    exz = sorted([p for p in os.listdir(src_dir) if re.match(r"PropertyData_Exemptions_\d{4}.*\.(zip|txt)$", p, re.I)] or [None])[-1]
    def opener(p):
        if p.lower().endswith(".zip"):
            z = zipfile.ZipFile(os.path.join(src_dir, p)); inner = z.namelist()[0]
            return io.TextIOWrapper(z.open(inner), encoding="latin-1", newline=""), z.getinfo(inner).date_time[:3]
        return open(os.path.join(src_dir, p), encoding="latin-1", newline=""), None
    ex = {}
    if exz:
        fh, _ = opener(exz)
        with fh:
            hdr = fh.readline().rstrip("\n").split("|"); ix = {h: i for i, h in enumerate(hdr)}
            for line in fh:
                f = line.rstrip("\n").split("|")
                if len(f) < len(hdr):
                    continue
                code = tad_code(f[ix["Exemption"]])
                if code:
                    ex.setdefault(f[ix["GIS_Link"]].strip(), set()).add(code)
    roll, year = Roll(), None
    fh, dt = opener(main)
    with fh:
        hdr = fh.readline().rstrip("\n").split("|"); ix = {h: i for i, h in enumerate(hdr)}
        for line in fh:
            f = line.rstrip("\n").split("|")
            if len(f) < len(hdr):
                roll.skip("short line"); continue
            if f[ix["RP"]] not in ("R", "C"):
                roll.skip("not a real or commercial account"); continue
            key = f[ix["GIS_Link"]].strip()
            if not key:
                roll.skip("no GIS link"); continue
            year = year or f[ix["Appraisal_Year"]].strip()
            agv, land, tot = _f(f[ix["Ag_Value"]]), _f(f[ix["Land_Value"]]), _f(f[ix["Total_Value"]])
            codes = set(ex.get(key, ()))
            cls = f[ix["State_Use_Code"]].strip()
            if cls.startswith("X"):
                codes.add("TOT")
            # TAD's Ag_Value is the productivity value; the market value of the ag land is the land value
            roll.add(key, _rec(cls, tot, land, None, agv, sorted(codes), ag_flag=agv > 0,
                               agm=land if agv > 0 and land > 0 else None), f[ix["Account_Num"]].strip() if "Account_Num" in ix else key)
    out, led = roll.finish()
    asof = date(*dt).isoformat() if dt else time.strftime("%Y-%m-%d")
    meta = {"district": "Tarrant Appraisal District (TAD)", "source": f"tad.org data downloads {main}" + (f" + {exz}" if exz else ""),
            "roll_year": year, "as_of": asof, "accounts": len(out), "ledger": led}
    return out, meta


WEB_HS = {"S": ["HS"], "H": ["HS"], "D": ["HS", "DP"], "DVH": ["HS", "DVT"], "DVS": ["HS", "SS"], "O": ["HS", "OV65"]}


def read_webprop(zip_path: str, keys: set | None = None) -> tuple[dict, dict]:
    """The "web export" some districts post (export_webprop.txt beside
    webtax, webent …): one CSV row per account with the geo id, the market
    and productivity values (webprop_prd, webprop_prdmkt), the land state
    code, a homestead code, a veteran band and a total-exemption letter
    (the EX-X? category of Tax Code 11)."""
    z = zipfile.ZipFile(zip_path)
    name = _find(z, "export_webprop.txt")
    if not name:
        z.close()
        raise SystemExit(f"{os.path.basename(zip_path)}: no export_webprop.txt inside")
    rows = list(_tab_rows(z, name))
    keycol, form = "webprop_geoid", "raw"
    if keys:
        col, form, hits = choose_key([{"webprop_geoid": (r.get("webprop_geoid") or "").strip(), "webprop_id": (r.get("webprop_id") or "").strip()} for r in rows], keys)
        if enough(hits, len(rows)):
            keycol = col
    keyfn = KEY_FORMS[form]
    roll = Roll()
    for r in rows:
        # WHAT the account is, before WHETHER it has an id. The other order
        # counts a personal-property account with no geo id as a missing
        # identifier, and Midland's audit then showed 14,879 "lost" rows where
        # 8,923 are P accounts the district bills on chattels and 5,946 are
        # mobile homes billed apart from any land. Eight were real property.
        wid = (r.get("webprop_id") or "").strip()
        if not wid.startswith(("R", "M")):
            roll.skip("not a real or mobile-home account"); continue
        raw = (r.get(keycol) or "").strip()
        if not raw:
            roll.skip("a real or mobile-home account with no geo id" if wid.startswith("R")
                      else "a separately-billed mobile home with no geo id"); continue
        key = keyfn(raw)
        codes = list(WEB_HS.get((r.get("webprop_hscode") or "").strip().upper(), []))
        dv = (r.get("webprop_dvcode") or "0").strip()
        if dv in ("1", "2", "3", "4"):
            codes.append("DV")
        elif dv not in ("", "0"):
            codes.append("DVT")
        if (r.get("webprop_exempt") or "").strip():
            codes.append("TOT")
        prd, prdmkt = _f(r.get("webprop_prd")), _f(r.get("webprop_prdmkt"))
        land = _f(r.get("webprop_lndmkt")) + prdmkt
        roll.add(key, _rec((r.get("webprop_ptdlnd") or "").strip(), _f(r.get("webprop_mkt")), land, None, prd, sorted(set(codes)),
                           ag_flag=prd > 0, agm=prdmkt if prd > 0 and prdmkt > 0 else None), (r.get("webprop_id") or "").strip())
    out, led = roll.finish()
    asof = date(*z.getinfo(name).date_time[:3]).isoformat()
    z.close()
    m = re.search(r"(20[12]\d)", os.path.basename(zip_path))
    meta = {"district": "the appraisal district's web export", "source": os.path.basename(zip_path), "roll_year": m.group(1) if m else None,
            "as_of": asof, "accounts": len(out), "ledger": led, "key_column": f"{keycol} ({form})"}
    return out, meta


# ---------------------------------------------------------------- the Property Data Export bundle (Fort Bend, Orange, Williamson's portal)
def read_pde(zip_path: str, keys: set | None = None) -> tuple[dict, dict]:
    """The vendor "Property Data Export": a Property table (values, keyed by
    QuickRefID / PropertyID), a Land table (AgFlag, StateCode) and, where the
    district includes it, an Exemptions table. Without the exemptions table
    the record says the exemptions are unknown rather than none."""
    z = zipfile.ZipFile(zip_path)
    members = [n for n in z.namelist() if re.search(r"\.(csv|txt|tab)$", n, re.I) and z.getinfo(n).file_size > 200]
    heads = {n: _head(z, n) for n in members}
    def table(*words):
        for n in members:
            if all(w.upper() in heads[n] for w in words):
                return n
        return None
    prop = table("QUICKREFID", "MARKETVALUE") or table("PROPERTYID", "MARKETVALUE")
    land = table("AGFLAG"); exm = table("EXEMPTIONTYPE")
    if not prop:
        z.close()
        raise SystemExit(f"{os.path.basename(zip_path)}: no Property table inside")
    ex = {}
    if exm:
        for r in _tab_rows(z, exm):
            st = (r.get("ExemptionStatusCode") or "A").strip()
            if st not in ("A", "AR"):
                continue
            code = WCAD_CODES.get((r.get("ExemptionTypeDescription") or r.get("ExemptionType") or "").strip(), "OTH")
            ex.setdefault((r.get("PropertyID") or r.get("QuickRefID") or "").strip(), []).append(code)
    ag_pid, cls_pid = set(), {}
    if land:
        for r in _tab_rows(z, land):
            pid = (r.get("PropertyID") or r.get("QuickRefID") or "").strip()
            if (r.get("AgFlag") or "").strip().upper() in ("Y", "L"):
                ag_pid.add(pid)
            sc = (r.get("StateCode") or "").strip()
            if sc and pid not in cls_pid:
                cls_pid[pid] = sc
    rows = list(_tab_rows(z, prop))
    keycol, form = "QuickRefID", "raw"
    if keys:
        col, form, hits = choose_key([{"QuickRefID": (r.get("QuickRefID") or "").strip(), "PropertyID": (r.get("PropertyID") or "").strip(),
                                       "PropertyNumber": (r.get("PropertyNumber") or "").strip()} for r in rows], keys)
        if enough(hits, len(rows)):
            keycol = col
    keyfn = KEY_FORMS[form]
    roll = Roll()
    for r in rows:
        raw = (r.get(keycol) or "").strip()
        if not raw:
            roll.skip("no id in the export's key column"); continue
        key = keyfn(raw); pid = (r.get("PropertyID") or "").strip()
        codes = ex.get(pid) if exm else None
        roll.add(key, _rec(cls_pid.get(pid, ""), _f(r.get("CurrMarketValue") or r.get("MarketValue")), _f(r.get("CurrLandValue") or r.get("LandValue")),
                           _f(r.get("CurrAssessedValue") or r.get("AssessedValue")), _f(r.get("CurrAgValue") or r.get("AgValue")), codes,
                           ag_flag=pid in ag_pid), pid)
    out, led = roll.finish()
    asof = date(*z.getinfo(prop).date_time[:3]).isoformat()
    z.close()
    m = re.search(r"(20[12]\d)", os.path.basename(zip_path))
    meta = {"district": "the appraisal district's Property Data Export", "source": os.path.basename(zip_path), "roll_year": m.group(1) if m else None,
            "as_of": asof, "accounts": len(out), "ledger": led, "key_column": f"{keycol} ({form})", "exemptions_table": bool(exm)}
    return out, meta


def read_orion(zip_path: str, keys: set | None = None) -> tuple[dict, dict]:
    """TrueProdigy's Orion appraisal export: PropertyExport (the property
    number and state code), OwnerExport (the values by owner, with the ag and
    timber use and market), ExemptionExport (codes by owner) and EntityExport
    (market and assessed by taxing unit)."""
    z = zipfile.ZipFile(zip_path)
    members = [n for n in z.namelist() if re.search(r"\.(csv|txt)$", n, re.I)]
    heads = {n: _head(z, n) for n in members}
    def table(*words):
        return next((n for n in members if all(w in heads[n] for w in words)), None)
    prop, owner, exm, ent = table("PROPERTYQUICKREFID", "PROPERTYNUMBER", "STATECODELAND"), table("OWNERQUICKREFID", "AGUSEVALUE", "OWNERNAME"), table("OWNERQUICKREFID", "EXEMPTIONCODE"), table("ENTITYCODE", "MARKETVALUE")
    if not prop or not owner:
        z.close()
        raise SystemExit(f"{os.path.basename(zip_path)}: not an Orion export (no PropertyExport / OwnerExport)")
    def up(rows):
        for r in rows:
            yield {(k or "").strip().upper(): v for k, v in r.items()}
    ex = {}
    if exm:
        for r in up(_tab_rows(z, exm)):
            if (r.get("TERMINATIONDATE") or "").strip():
                continue
            ex.setdefault((r.get("OWNERQUICKREFID") or "").strip(), set()).add(pacs_code(r.get("EXEMPTIONCODE") or ""))
    vals = {}
    if ent:
        for r in up(_tab_rows(z, ent)):
            o = (r.get("OWNERQUICKREFID") or "").strip()
            if o not in vals:
                vals[o] = (_f(r.get("MARKETVALUE")), _f(r.get("ASSESSEDVALUE")))
    owners = {}
    for r in up(_tab_rows(z, owner)):
        pq = (r.get("PROPERTYQUICKREFID") or "").strip(); o = (r.get("OWNERQUICKREFID") or "").strip()
        agu, agm = _f(r.get("AGUSEVALUE")) + _f(r.get("TIMUSEVALUE")), _f(r.get("AGMKTVALUE")) + _f(r.get("TIMMKTVALUE"))
        land = _f(r.get("LANDHSVALUE")) + _f(r.get("LANDNHSVALUE")) + agm
        cur = owners.setdefault(pq, {"agu": 0.0, "agm": 0.0, "land": 0.0, "ex": set(), "mkt": 0.0, "ass": 0.0})
        cur["agu"] += agu; cur["agm"] += agm; cur["land"] += land; cur["ex"] |= ex.get(o, set())
        m, a = vals.get(o, (0.0, 0.0)); cur["mkt"] += m; cur["ass"] += a
    rows = list(up(_tab_rows(z, prop)))
    keycol, form = "PROPERTYNUMBER", "raw"
    if keys:
        col, form, hits = choose_key([{"PROPERTYNUMBER": (r.get("PROPERTYNUMBER") or "").strip(), "PROPERTYQUICKREFID": (r.get("PROPERTYQUICKREFID") or "").strip()} for r in rows], keys)
        if enough(hits, len(rows)):
            keycol = col
    keyfn = KEY_FORMS[form]
    roll, year = Roll(), None
    for r in rows:
        if (r.get("PROPERTYTYPECODE") or "R").strip() not in ("R", "M", "MH"):
            roll.skip("not a real or mobile-home property"); continue
        raw = (r.get(keycol) or "").strip()
        if not raw:
            roll.skip("no id in the export's key column"); continue
        key = keyfn(raw)
        year = year or (r.get("TAXYEAR") or "").strip() or None
        v = owners.get((r.get("PROPERTYQUICKREFID") or "").strip(), {"agu": 0.0, "agm": 0.0, "land": 0.0, "ex": set(), "mkt": 0.0, "ass": 0.0})
        codes = sorted(c for c in v["ex"] if c)
        roll.add(key, _rec((r.get("STATECODELAND") or "").strip(), v["mkt"], v["land"], v["ass"] if ent else None, v["agu"], codes if exm else None,
                           ag_flag=v["agu"] > 0, agm=v["agm"] if v["agm"] > 0 else None), (r.get("PROPERTYQUICKREFID") or "").strip())
    out, led = roll.finish()
    asof = date(*z.getinfo(prop).date_time[:3]).isoformat()
    z.close()
    meta = {"district": "the appraisal district's Orion export", "source": os.path.basename(zip_path), "roll_year": year, "as_of": asof,
            "accounts": len(out), "ledger": led,
            "key_column": f"{keycol} ({form})", "exemptions_table": bool(exm)}
    return out, meta


def dbf_rows(fh, want):
    """A DBF read forward from any binary stream — a member open on a zip, or
    a member streamed from a web server — as {field: text} for the wanted
    fields. Only `.read(n)` is used, and never more than one record at a time,
    so a 1.5 GB table costs a record of memory. A date field (type D) carries
    eight digits as YYYYMMDD and is handed on as the district wrote it.

    `want` is the set of column names to read, or a callable given the table's
    own field names in order and returning that set — for a reader that has to
    see what the district actually called its columns before it can choose,
    and that gets one forward pass over the stream to do it in."""
    import struct
    head = fh.read(32); nrec, hlen, rlen = struct.unpack("<xxxxIHH", head[:12])
    buf = fh.read(hlen - 32); fields = []; p = 0
    while p < len(buf) and buf[p] != 0x0D:
        d = buf[p:p + 32]; fields.append((d[:11].split(b"\0")[0].decode("latin-1"), d[16])); p += 32
    if callable(want):
        want = want([fn for fn, _ in fields])
    for _ in range(nrec):
        r = fh.read(rlen)
        if len(r) < rlen:
            break
        off, out = 1, {}
        for fn, ln in fields:
            if fn in want:
                out[fn] = r[off:off + ln].decode("latin-1", "replace").strip()
            off += ln
        yield out


def _dbf_records(z: zipfile.ZipFile, name: str, want: set):
    """Stream a DBF's records from a zip: {field: text} for the wanted fields."""
    with z.open(name) as fh:
        yield from dbf_rows(fh, want)


def read_dbf(zip_path: str, keys: set | None = None) -> tuple[dict, dict]:
    """A district's parcel layer with the roll's appraisal columns on it
    (Collin's parcels_with_appraisal_data: GEO_ID, exemptions as a PACS code
    list, state_cd, the certified ag use and market, market and assessed)."""
    z = zipfile.ZipFile(zip_path)
    name = next(n for n in z.namelist() if n.lower().endswith(".dbf"))
    want = {"GEO_ID", "PROP_ID", "exemptions", "state_cd", "prop_type_", "cert_ag_us", "cert_ag_ma", "cert_marke", "cert_asses", "cert_land_", "cert_land1",
            "curr_ag_us", "curr_ag_ma", "curr_marke", "curr_asses", "curr_land_", "curr_land1"}
    rows = list(_dbf_records(z, name, want))
    keycol, form = "GEO_ID", "raw"
    if keys:
        col, form, hits = choose_key([{"GEO_ID": r.get("GEO_ID", ""), "PROP_ID": r.get("PROP_ID", "")} for r in rows], keys)
        if enough(hits, len(rows)):
            keycol = col
    keyfn = KEY_FORMS[form]
    roll = Roll()
    for r in rows:
        if r.get("prop_type_", "R") not in ("R", "MH", "M", ""):
            roll.skip("not a real or mobile-home account"); continue
        raw = r.get(keycol, "")
        if not raw:
            roll.skip("no id in the export's key column"); continue
        key = keyfn(raw)
        pre = "cert_" if _f(r.get("cert_marke")) > 0 else "curr_"
        codes = [pacs_code(c) for c in re.split(r"[,; ]+", r.get("exemptions", "")) if c.strip()]
        agu, agm = _f(r.get(pre + "ag_us")), _f(r.get(pre + "ag_ma"))
        land = _f(r.get(pre + "land_")) + _f(r.get(pre + "land1")) + agm
        roll.add(key, _rec(r.get("state_cd", ""), _f(r.get(pre + "marke")), land, _f(r.get(pre + "asses")), agu, sorted(set(codes)),
                           ag_flag=agu > 0, agm=agm if agm > 0 else None), r.get("PROP_ID", ""))
    out, led = roll.finish()
    asof = date(*z.getinfo(name).date_time[:3]).isoformat()
    z.close()
    meta = {"district": "the appraisal district's parcel layer with appraisal data", "source": os.path.basename(zip_path), "roll_year": None,
            "as_of": asof, "accounts": len(out), "ledger": led, "key_column": f"{keycol} ({form})"}
    return out, meta


def read_xlsx(zip_path: str, keys: set | None = None) -> tuple[dict, dict]:
    """A roll posted as a spreadsheet (Ector): account and GIS ids, the
    state class, land and total values, an exemption text — no productivity
    value, so open-space land is flagged from its class without a saving."""
    import openpyxl
    z = zipfile.ZipFile(zip_path)
    name = next(n for n in z.namelist() if n.lower().endswith(".xlsx"))
    tmp = zip_path + ".xlsx"
    with z.open(name) as src, open(tmp, "wb") as out:
        while True:
            chunk = src.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    asof = date(*z.getinfo(name).date_time[:3]).isoformat()
    z.close()
    wb = openpyxl.load_workbook(tmp, read_only=True)
    ws = wb[wb.sheetnames[0]]
    it = ws.iter_rows(values_only=True)
    hdr = [str(h or "").strip().upper() for h in next(it)]
    def ci(*prefixes):
        for pre in prefixes:
            for i, h in enumerate(hdr):
                if h.startswith(pre):
                    return i
        return None
    c_acct, c_gis, c_cls = ci("ACCOUNT_NUMBER", "ACCOUNT"), ci("GIS_IDENT", "GIS"), ci("PROPERTY_CLASS", "STATE_C", "CLASS")
    c_ex, c_land, c_tot, c_tax = ci("EXEMPTION"), ci("LAND_VALUE", "LAND VALUE"), ci("TOTAL_VALUE", "TOTAL VALUE", "MARKET"), ci("COUNTY_TAX_VAL", "TAXABLE")
    rows = []
    for r in it:
        rows.append({"acct": str(r[c_acct] or "").strip() if c_acct is not None else "", "gis": str(r[c_gis] or "").strip() if c_gis is not None else "",
                     "cls": str(r[c_cls] or "").strip() if c_cls is not None else "", "ex": str(r[c_ex] or "").strip() if c_ex is not None else "",
                     "land": _f(r[c_land]) if c_land is not None else 0.0, "tot": _f(r[c_tot]) if c_tot is not None else 0.0, "tax": _f(r[c_tax]) if c_tax is not None else None})
    wb.close(); os.remove(tmp)
    keycol, form = "gis", "raw"
    if keys:
        col, form, hits = choose_key([{"gis": r["gis"], "acct": r["acct"]} for r in rows], keys)
        if enough(hits, len(rows)):
            keycol = col
    keyfn = KEY_FORMS[form]
    roll = Roll()
    for r in rows:
        if r["cls"][:1] in ("L", "J", "G", "M") and not r["cls"].startswith("M1"):
            roll.skip("personal, utility or mineral class, not a parcel"); continue
        raw = r[keycol]
        if not raw:
            roll.skip("no id in the export's key column"); continue
        key = keyfn(raw)
        codes = [pacs_code(c) for c in re.split(r"[,; /]+", r["ex"]) if c.strip() and c.strip().upper() != "NONE"]
        ag = r["cls"].upper().startswith("D1")
        roll.add(key, _rec(r["cls"], r["tot"], r["land"], r["tax"], 0.0, sorted(set(codes)), ag_flag=ag,
                           agm=r["land"] if ag and r["land"] > 0 else None), r["acct"])
    out, led = roll.finish()
    m = re.search(r"(20[12]\d)", os.path.basename(zip_path))
    meta = {"district": "the appraisal district's spreadsheet roll", "source": os.path.basename(zip_path), "roll_year": m.group(1) if m else None,
            "as_of": asof, "accounts": len(out), "ledger": led, "key_column": f"{keycol} ({form})", "productivity_value": False}
    return out, meta


def unnest(zip_path: str, workdir: str) -> str:
    """A zip of zips: the largest inner zip that itself holds a known export, extracted beside it."""
    with zipfile.ZipFile(zip_path) as z:
        inner = sorted((n for n in z.namelist() if n.lower().endswith(".zip")), key=lambda n: -z.getinfo(n).file_size)
        for n in inner:
            dest = os.path.join(workdir, "inner_" + os.path.basename(n).replace(" ", "_"))
            with z.open(n) as src, open(dest, "wb") as out:
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
            if sniff(dest) not in ("unknown", "nested"):
                return dest
        # a bundle split one table per zip (Orange): every inner zip's members into one
        if inner:
            combined = os.path.join(workdir, "combined_inner.zip")
            with zipfile.ZipFile(combined, "w", zipfile.ZIP_DEFLATED) as out:
                for n in inner:
                    with z.open(n) as src:
                        with zipfile.ZipFile(io.BytesIO(src.read())) as zi:
                            for m in zi.namelist():
                                if not m.endswith("/"):
                                    out.writestr(os.path.basename(n)[:-4] + "/" + os.path.basename(m), zi.read(m))
            if sniff(combined) not in ("unknown", "nested"):
                return combined
    return zip_path


# ---------------------------------------------------------------- the PACS certified-roll REPORT (Grimes): a printed page per account
REPORT_EX_COL, REPORT_VAL_COL = 67, 83          # the EXEMPTIONS and VALUES columns of the public certified roll report
REPORT_NOT_EX = {"TOT", "CBL", "HB36", "HSCAP", "CBLCAP"}   # totals and cap lines printed in the exemptions column, not exemptions
REPORT_CODES = {"OA": "OV65", "OV": "OV65", "O65": "OV65"}
_REPORT_EX = re.compile(r"\s*([A-Z][A-Z0-9]{0,7})\s*\$\s*([\d,]+)")
_REPORT_VAL = re.compile(r"\s*(LANDHS|LANDNHS|IMPHS|IMPNHS|AGUSE|AGMKT|TIMUSE|TIMMKT|ASSESSED|TAXABLE|HSCAPADJ|CBLCAPADJ)\s*\$\s*([\d,]+)")


def _report_blocks(path: str):
    """Yield the lines of each account block of the printed roll: from a
    'PID:' line to the next dashed rule."""
    block: list = []
    with open(path, encoding="latin-1", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n")
            if line.startswith("PID:"):
                if block:
                    yield block
                block = [line]
            elif line.startswith("------") and block:
                yield block
                block = []
            elif block:
                block.append(line)
    if block:
        yield block


def read_pacs_report(path: str, keys: set | None = None) -> tuple[dict, dict]:
    """The public certified appraisal roll as some districts post it — a
    printed report, one page block per account (PID line, the geo id on the
    line below, an EXEMPTIONS column of code and amount per taxing unit, a
    VALUES column of LANDHS/LANDNHS/IMPHS/IMPNHS/AGUSE/AGMKT/TIMUSE/TIMMKT
    and ASSESSED/TAXABLE per unit). Owner name and address occupy the first
    column and are never read. An exemption counts where a unit applied an
    amount to it; the TOT total line and the cap lines are not exemptions."""
    raw = []
    for block in _report_blocks(path):
        m = re.match(r"PID:\s*(\S+)", block[0])
        if not m:
            continue
        pid = m.group(1); geo = block[1][:REPORT_EX_COL].strip() if len(block) > 1 else ""
        geo = geo.split()[0] if geo else ""
        vals: dict = {}; ex: dict = {}; cls = ""
        for line in block:
            mc = re.search(r"LAND SPTB:\s*([A-Z0-9]+)", line)
            if mc:
                cls = mc.group(1)
            me = _REPORT_EX.match(line[REPORT_EX_COL:REPORT_VAL_COL])
            if me:
                ex[me.group(1)] = max(ex.get(me.group(1), 0.0), _f(me.group(2).replace(",", "")))
            mv = _REPORT_VAL.match(line[REPORT_VAL_COL:])
            if mv and mv.group(1) not in vals:
                vals[mv.group(1)] = _f(mv.group(2).replace(",", ""))
        raw.append((pid, geo, cls, vals, ex))
    keycol, form = "geo_id", "raw"
    if keys:
        col, form, hits = choose_key([{"geo_id": g, "prop_id": p} for p, g, *_ in raw], keys)
        if enough(hits, len(raw)):
            keycol = col
    keyfn = KEY_FORMS[form]
    roll = Roll()
    for pid, geo, cls, vals, ex in raw:
        k = geo if keycol == "geo_id" else pid
        if not k:
            roll.skip("the block carries no id"); continue
        key = keyfn(k)
        g = lambda name: vals.get(name, 0.0)                      # noqa: E731
        agu, agm = g("AGUSE") + g("TIMUSE"), g("AGMKT") + g("TIMMKT")
        land = g("LANDHS") + g("LANDNHS") + agm
        mkt = land + g("IMPHS") + g("IMPNHS")
        codes = sorted({pacs_code(REPORT_CODES.get(c, c)) for c, amt in ex.items() if c not in REPORT_NOT_EX and amt > 0})
        roll.add(key, _rec(cls, mkt, land, vals.get("ASSESSED"), agu, codes, ag_flag=agu > 0 or cls.startswith("D1"),
                           agm=agm if agu > 0 and agm > 0 else None), pid)
    out, led = roll.finish()
    m = re.search(r"(20[12]\d)", os.path.basename(path))
    asof = date.fromtimestamp(os.path.getmtime(path)).isoformat()
    meta = {"district": "the district's certified roll report", "source": os.path.basename(path), "roll_year": m.group(1) if m else None,
            "as_of": asof, "accounts": len(out), "ledger": led, "key_column": f"{keycol} ({form})"}
    return out, meta


# ---------------------------------------------------------------- the 262-field PACS property CSV (Garza): no header row
CSV262 = 262
CSV262_GEO, CSV262_TYPE, CSV262_CLASS, CSV262_AGMKT, CSV262_AGUSE, CSV262_LAND, CSV262_MKT, CSV262_ASSESSED = 9, 12, 18, 183, 184, 202, 205, 211


def read_pacs_csv(path: str, keys: set | None = None) -> tuple[dict, dict]:
    """A headerless 262-field CSV some PACS districts post: the geo id (9),
    the property type (12: REAL/MINR/PERS/INDS), the state code (18), the
    productivity market and use values (183, 184), land (202), market (205)
    and assessed (211) — positions read off the file against the fixed
    layout's values, not a published spec. The export names no exemption
    codes this reader can vouch for, so exemptions are left unknown (None)
    and only a totally exempt state class (X…) is stated; the open-space
    appraisal comes from the D1 class and the productivity values. Owner
    name and address (67–80) are never read."""
    raw = []
    with open(path, encoding="latin-1", newline="") as fh:
        for r in csv.reader(fh):
            if len(r) != CSV262 or r[CSV262_TYPE].strip() != "REAL":
                continue
            raw.append(r)
    keycol, form = "geo_id", "raw"
    if keys:
        col, form, hits = choose_key([{"geo_id": r[CSV262_GEO].strip()} for r in raw], keys)
        if enough(hits, len(raw)):
            keycol = col
    keyfn = KEY_FORMS[form]
    roll = Roll()
    for r in raw:
        geo = r[CSV262_GEO].strip()
        if not geo:
            roll.skip("no geo id"); continue
        key = keyfn(geo)
        cls = r[CSV262_CLASS].strip(); agu, agm = _f(r[CSV262_AGUSE]), _f(r[CSV262_AGMKT])
        roll.add(key, _rec(cls, _f(r[CSV262_MKT]), _f(r[CSV262_LAND]), _f(r[CSV262_ASSESSED]), agu, None,
                           ag_flag=agu > 0 and cls.startswith("D1"), agm=agm if agu > 0 and agm > 0 else None), geo)
    out, led = roll.finish()
    m = re.search(r"(20[12]\d)", os.path.basename(path)) or (re.search(r"^(20[12]\d)", raw[0][2]) if raw else None)
    asof = date.fromtimestamp(os.path.getmtime(path)).isoformat()
    meta = {"district": "the district's property CSV (262 fields)", "source": os.path.basename(path), "roll_year": (m.group(1) if m else None),
            "as_of": asof, "accounts": len(out), "ledger": led, "key_column": f"{keycol} ({form})", "exemptions_table": False}
    return out, meta


# ---------------------------------------------------------------- the certified appraisal roll as a CSV (the "Real-Personal - Excel" export)
# Sixty-odd districts on one vendor's site platform (Archer, Freestone,
# Navarro, Leon, Morris … the /Forms/ExcelDownload?subPath=Data Records sites)
# and a run of BIS-built sites (Borden, Gray, Liberty, Aransas, Wood) post the
# same 108-column file: one row per account and ownership sequence, the geo id
# in Account, the district's own id in Parcel_ID, the state class in
# Primary_Category_Code, Market_Value and Net_Taxable_Value, the productivity
# values in Land_1d1 / Land_1d / Land_Timber with Land_Productivity_Market
# beside them, and the exemptions as AMOUNTS by kind rather than codes.
CERT_CSV_REQUIRED = ("Parcel_ID", "Account", "Primary_Category_Code", "Market_Value", "Net_Taxable_Value", "Land_1d1")
CERT_CSV_AMOUNTS = (("State_Homestead", "HS"), ("Road_Homestead", "HS"), ("State_Mandated_Over65", "OV65"), ("Optional65", "OV65"),
                    ("State_Mandated_Disabled", "DP"), ("Local_Disabled", "DP"), ("Disabled_Veteran", "DV"))
CERT_CSV_FLAGS = (("Is_Exempt", "TOT"), ("Has_Abatement", "ABT"), ("Has_Miscellaneous_Exemption", "OTH"))


def _cert_csv_rows(path: str):
    """DictReader over a bare CSV or the one CSV inside a zip."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            name = next((n for n in z.namelist() if n.lower().endswith(".csv")), None)
            if not name:
                raise SystemExit(f"{os.path.basename(path)}: no CSV inside")
            with io.TextIOWrapper(z.open(name), encoding="utf-8-sig", errors="replace", newline="") as fh:
                yield from csv.DictReader(fh)
        return
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        yield from csv.DictReader(fh)


def is_cert_csv_header(line: str) -> bool:
    cols = [c.strip().strip('"') for c in line.split(",")]
    return all(c in cols for c in CERT_CSV_REQUIRED)


def read_cert_csv(path: str, keys: set | None = None) -> tuple[dict, dict]:
    """The certified appraisal roll CSV: exemptions from the amount columns
    (an amount above zero is the exemption applied; Is_Exempt is a total
    exemption), open-space from the D1 class and the productivity values,
    the land value as homestead land + non-homestead land + productivity
    market. Personal, utility and mineral classes are not parcels and are
    skipped. Name, address and agent columns are never read."""
    rows = []
    for r in _cert_csv_rows(path):
        rows.append(r)
    if not rows or not all(c in rows[0] for c in CERT_CSV_REQUIRED):
        raise SystemExit(f"{os.path.basename(path)}: not the certified appraisal roll CSV (needs {', '.join(CERT_CSV_REQUIRED)})")
    keycol, form = "geo", "raw"
    if keys:
        col, form, hits = choose_key([{"geo": r["Account"].strip(), "pid": r["Parcel_ID"].strip()} for r in rows], keys)
        if enough(hits, len(rows)):
            keycol = col
    keyfn = KEY_FORMS[form]
    roll = Roll()
    for r in rows:
        cls = (r.get("Primary_Category_Code") or "").strip().upper()
        if cls[:1] in ("L", "J", "G", "M") and not cls.startswith("M1"):
            roll.skip("personal, utility or mineral class, not a parcel"); continue
        raw = (r["Account"] if keycol == "geo" else r["Parcel_ID"]).strip()
        if not raw:
            roll.skip("no id in the export's key column"); continue
        key = keyfn(raw)
        codes = [code for col, code in CERT_CSV_AMOUNTS if _f(r.get(col)) > 0]
        codes += [code for col, code in CERT_CSV_FLAGS if (r.get(col) or "").strip().lower() == "true"]
        if (r.get("Homestead_Code") or "").strip().upper().startswith("H"):
            codes.append("HS")
        agu = _f(r.get("Land_1d1")) + _f(r.get("Land_1d")) + _f(r.get("Land_Timber"))
        agm = _f(r.get("Land_Productivity_Market"))
        land = _f(r.get("Land_Hs")) + _f(r.get("Land_Nhs")) + agm
        ag = cls.startswith("D1") or agu > 0
        rec = _rec(cls, _f(r.get("Market_Value")), land, _f(r.get("Net_Taxable_Value")), agu, sorted(set(codes)),
                   ag_flag=ag, agm=agm if ag and agm > 0 else None)
        # BOTH IDS SURVIVE. Where the county file keys on the prop_id the geo
        # id would otherwise be read past, and it is the geo id the
        # delinquent-tax counsel's sale lists write in Gonzales, Leon, Rusk,
        # Pecos and Jim Hogg. Kept on the record so the crosswalk can map it.
        if keycol == "pid" and r["Account"].strip():
            rec["geo_id"] = r["Account"].strip()
        roll.add(key, rec, r["Parcel_ID"].strip())
    out, led = roll.finish()
    base = os.path.basename(path)
    m = re.search(r"(20[12]\d)(\d{2})(\d{2})_\d{6}", base)
    asof = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else date.fromtimestamp(os.path.getmtime(path)).isoformat()
    yr = (rows[0].get("Year") or "").strip()
    my = re.search(r"\b(20[12]\d)\b", base)
    meta = {"district": "the district's certified appraisal roll (Real-Personal CSV, 108 columns)", "source": base,
            "roll_year": yr if re.fullmatch(r"20[12]\d", yr) else (my.group(1) if my else None), "as_of": asof,
            "accounts": len(out), "ledger": led, "key_column": f"{'Account' if keycol == 'geo' else 'Parcel_ID'} ({form})",
            "exemptions_table": True, "exemptions_because": "derived from the roll's exemption amount columns and its Is_Exempt flag, not from codes"}
    return out, meta

# ---------------------------------------------------------------- the Southwest Data Solutions collector export (Sabine)
SWDS_HEAD = "collector_id|collector_yr|collector_geoid"
# the homestead code: H homestead, S over-65 homestead, D disabled-person homestead, DV* the disabled-veteran
# residence exemptions (11.131, 11.132, 11.133), FD the first-responder surviving spouse (11.134)
SWDS_HS = {"H": ("HS",), "S": ("HS", "OV65"), "D": ("HS", "DP"), "DVH": ("HS", "DVHS"), "DVS": ("HS", "DVHS"), "DVD": ("HS", "DVHS"),
           "DVF": ("HS", "DVHS"), "FD": ("HS", "OTH"), "SPRO": ("HS", "OTH")}


def _swds_main(z: zipfile.ZipFile) -> str | None:
    """The collector file among the export's members: the one whose header is
    the collector layout (the _Entity, _Agent and _Mtg files beside it are its
    side tables, the _matrix files describe them)."""
    for n in z.namelist():
        # _head decodes latin-1, so a UTF-8 byte-order mark arrives as three characters
        if n.lower().endswith(".txt") and z.getinfo(n).file_size > 200 and re.sub(r"^(\ufeff|\u00ef\u00bb\u00bf|\u00cf\u00bb\u00bf)", "", _head(z, n)).upper().startswith(SWDS_HEAD.upper()):
            return n
    return None


def read_swds(zip_path: str, keys: set | None = None) -> tuple[dict, dict]:
    """The Southwest Data Solutions "collector" export (Sabine): one
    pipe-delimited row per account under a column-name header, with a _matrix
    file describing the layout. Values are the homestead / non-homestead land
    and improvement splits, the productivity and timber values with their
    markets, the homestead-cap loss; exemptions are the homestead code, the
    disabled-veteran category (11.22), the total-exemption code and the
    _Entity table's abatement and pollution-control amounts. Mineral rows
    (geo id M…, class G) and personal-property rows (class L, J) are not
    parcels and are skipped. Name, address and legal columns are never read."""
    import csv, io
    z = zipfile.ZipFile(zip_path)
    main = _swds_main(z)
    if not main:
        raise SystemExit(f"{os.path.basename(zip_path)}: no collector file inside — not a Southwest Data Solutions export")
    extra: dict = {}
    ent = next((n for n in z.namelist() if re.search(r"_entity\.txt$", n, re.I)), None)
    if ent:
        with io.TextIOWrapper(z.open(ent), encoding="utf-8-sig", errors="replace", newline="") as fh:
            for r in csv.DictReader(fh, delimiter="|"):
                codes = set()
                if _f(r.get("collectore_amtabt")) > 0:
                    codes.add("ABT")
                if _f(r.get("collectore_amtpol")) > 0:
                    codes.add("PC")
                if codes:
                    extra.setdefault((r.get("collectore_id") or "").strip(), set()).update(codes)
    with io.TextIOWrapper(z.open(main), encoding="utf-8-sig", errors="replace", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter="|"))
    if not rows or "collector_geoid" not in rows[0] or "collector_lndhs" not in rows[0]:
        raise SystemExit(f"{os.path.basename(zip_path)}: {main} is not the collector layout (needs collector_geoid and the value columns)")
    form = "raw"
    if keys:
        col, form, hits = choose_key([{"geo": (r.get("collector_geoid") or "").strip()} for r in rows], keys)
        if not enough(hits, len(rows)):
            form = "raw"
    keyfn = KEY_FORMS[form]
    roll = Roll()
    yr = None
    for r in rows:
        g = lambda c: (r.get(c) or "").strip()
        yr = yr or g("collector_yr")
        cls = next((g(c).upper() for c in ("collector_ptdlnd", "collector_ptdimp", "collector_ptdprd", "collector_ptdper", "collector_ptdmin") if g(c)), "")
        geo = g("collector_geoid")
        if not geo:
            roll.skip("no geo id"); continue
        if geo[:1].upper() == "M" or cls[:1] in ("L", "J", "G") or (cls[:1] == "M" and not cls.startswith("M1")):
            roll.skip("personal, utility or mineral class, not a parcel"); continue
        agm = _f(g("collector_prdmkt")) + _f(g("collector_tmbmkt"))
        land = _f(g("collector_lndhs")) + _f(g("collector_lndnonhs")) + agm
        mkt = land + _f(g("collector_imphs")) + _f(g("collector_impnonhs"))
        agu = _f(g("collector_prd")) + _f(g("collector_tmb"))
        ag = agu > 0 or g("collector_ptdprd").upper().startswith("D1")
        codes = set(SWDS_HS.get(g("collector_hscode").upper(), ("HS", "OTH") if g("collector_hscode") else ()))
        if _f(g("collector_dvcode")) > 0:
            codes.add("DV")
        if cls[:1] == "X":
            codes.add("TOT")                                     # the PTD X classes are the totally exempt property
        elif g("collector_exempt"):
            codes.add("OTH")
        codes |= extra.get(g("collector_id"), set())
        rec = _rec(cls, mkt, land, mkt - _f(g("collector_hscaploss")), agu, sorted(codes), ag_flag=ag, agm=agm if ag and agm > 0 else None)
        roll.add(keyfn(geo), rec, g("collector_id"))
    out, led = roll.finish()
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{2})\.txt$", os.path.basename(main))
    asof = f"20{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else date(*z.getinfo(main).date_time[:3]).isoformat()
    z.close()
    meta = {"district": "the district's Southwest Data Solutions collector export", "source": os.path.basename(zip_path),
            "roll_year": yr if re.fullmatch(r"20[12]\d", yr or "") else None, "as_of": asof, "accounts": len(out), "ledger": led,
            "key_column": f"collector_geoid ({form})", "exemptions_table": True,
            "exemptions_because": "derived from the homestead code, the disabled-veteran category, the PTD exempt class and the entity table's abatement and pollution-control amounts, not from an exemption table"}
    return out, meta


def sniff_text(path: str) -> str:
    """Which flavour a bare text export is, from its first lines."""
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        first = fh.readline()
        second = fh.readline()
    if is_cert_csv_header(first):
        return "cert_csv"
    if first.count(",") >= CSV262 - 2 and (second.count(",") >= CSV262 - 2 or not second):
        return "pacs_csv"
    if first.startswith("PID:") or second.startswith("PID:"):
        return "pacs_report"
    return "unknown"


def sniff(zip_path: str) -> str:
    """Which PACS flavour a zip holds (or a bare CSV or text export is)."""
    if not zipfile.is_zipfile(zip_path):
        return sniff_text(zip_path) if os.path.isfile(zip_path) else "unknown"
    with zipfile.ZipFile(zip_path) as z:
        names = [n.lower() for n in z.namelist()]
        for n in z.namelist():
            if n.lower().endswith(".csv") and z.getinfo(n).file_size > 200 and is_cert_csv_header(_head(z, n).split("\n")[0]):
                return "cert_csv"
        if _swds_main(z):
            return "swds"
    if any(n.endswith("externalnal.tab") for n in names):
        return "pacs"
    if any(re.search(r"appraisal_info\.txt$|(^|/)prop\.txt$", n) for n in names):
        return "pacs_fixed"
    if any(n.endswith("export_webprop.txt") for n in names):
        return "webprop"
    with zipfile.ZipFile(zip_path) as z:
        if _find(z, "externalnal.tab"):
            return "pacs"
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            if re.search(r"\.(csv|txt|tab)$", n, re.I) and z.getinfo(n).file_size > 200:
                h = _head(z, n)
                if "PROPERTYQUICKREFID" in h and "PROPERTYNUMBER" in h and "STATECODELAND" in h:
                    return "orion"
                if ("QUICKREFID" in h or "PROPERTYID" in h) and "MARKETVALUE" in h and "ENTITYCODE" not in h:
                    return "pde"
        if any(n.lower().endswith(".dbf") for n in z.namelist()):
            return "dbf"
        if any(n.lower().endswith(".xlsx") for n in z.namelist()):
            return "xlsx"
    if any(n.endswith(".zip") for n in names):
        return "nested"
    return "unknown"


READERS = {"hcad": read_hcad, "dcad": read_dcad, "wcad": read_wcad, "pacs": read_pacs, "pacs_fixed": read_pacs_fixed, "tad": read_tad,
           "webprop": read_webprop, "pde": read_pde, "dbf": read_dbf, "xlsx": read_xlsx, "orion": read_orion,
           "pacs_report": read_pacs_report, "pacs_csv": read_pacs_csv, "cert_csv": read_cert_csv, "swds": read_swds}
KEYED = ("pacs", "pacs_fixed", "webprop", "pde", "dbf", "xlsx", "orion", "pacs_report", "pacs_csv", "cert_csv", "swds")   # readers that take the county's keys


class Unreachable(SystemExit):
    """The district did not serve its file. Not a failure of this code.

    It matters which one it is. A failure means something here is wrong and a
    person should read a traceback; unreachable means the district's server
    said no, and the only useful response is to try again later and say so.
    Reporting the second as the first sends someone hunting a bug that is not
    theirs, and — worse for this dataset — it lets a run call itself FAILED
    when every county it could reach succeeded.
    """


def fetch_district(district: str, dest_dir: str, year: int) -> str:
    """Download the district's files into dest_dir; returns the path the reader wants."""
    from statewide_pull import fetch
    os.makedirs(dest_dir, exist_ok=True)
    if district == "hcad":
        for name, url in HCAD_FILES.items():
            if not fetch(url.format(year=year), os.path.join(dest_dir, name)):
                raise Unreachable(f"{name} would not download")
        return dest_dir
    if district == "dcad":
        p = os.path.join(dest_dir, f"DCAD{year}_CURRENT.zip")
        if not fetch(DCAD_URL.format(year=year), p):
            raise Unreachable("the DCAD product would not download")
        return p
    if district == "wcad":
        # Socrata exports are CSV, not zip: fetch() would refuse every one
        # of them as "not a zip" (it did, on the first refresh).
        from statewide_pull import fetch_text
        for name, sid in WCAD_SETS.items():
            if not fetch_text(WCAD_URL.format(id=sid), os.path.join(dest_dir, name), header_has="PropertyID"):
                raise Unreachable(f"{name} would not download")
        return dest_dir
    raise SystemExit(f"no fetcher for {district}")


def district_label(county: str, generic: str) -> str:
    """"Ector County Appraisal District (spreadsheet roll)" — a sentence a
    customer can read, from the generic label a reader returns.

    The first version split on the apostrophe, so "the appraisal district's
    spreadsheet roll" became "s spreadsheet roll", and eleven counties told
    their customers the data came from "s spreadsheet roll roll 2026". A
    provenance line nobody can read is not provenance.

    Idempotent, because it has to run over labels this function already
    produced: nested parentheses are flattened to a comma rather than left to
    accumulate, and a district's own name (HCAD, DCAD, TAD) passes through."""
    g = (generic or "").strip()
    m = re.match(r"(?i)^(.*?appraisal district)\s*\((.*)\)\s*$", g)
    if m:
        inner = re.sub(r"^s\s+", "", m.group(2).strip())
        inner = re.sub(r"\s*\(([^()]*)\)", r", \1", inner).strip(" ,")
        return f"{m.group(1)} ({inner})" if inner else m.group(1)
    for marker in ("appraisal district's ", "district's ", "'s "):
        if marker in g:
            g = g.split(marker, 1)[1].strip(); break
    else:
        g = re.sub(r"^the\s+", "", g)
    g = re.sub(r"\s*\(([^()]*)\)", r", \1", g).strip(" ,")
    return f"{county} County Appraisal District ({g})" if g else f"{county} County Appraisal District"


def ledger(county: str, entry: dict, dest: str) -> str | None:
    """What the import did to this county's roll, beside the file it wrote.

    Beside it, not at a fixed path: an import into a scratch directory — a
    measurement run, a test — is not a fact about production. The parcel
    converter learned that the expensive way, when its fixture counties
    turned up in the real ledger and the gate counted conversions that had
    never happened.
    """
    path = os.path.join(os.path.dirname(os.path.abspath(dest)), "taxroll_ledger.json")
    try:
        with open(path, encoding="utf-8") as fh:
            led = json.load(fh)
    except (OSError, ValueError):
        led = {}
    led.setdefault("counties", {})[county] = entry
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(led, fh, indent=1, sort_keys=True)
        return path
    except OSError:
        return None                 # a ledger that cannot be written must not lose an import


def write(county: str, recs: dict, meta: dict, cad_dir: str = CAD) -> str:
    dest = os.path.join(cad_dir, f"{county}.taxroll.json")
    body = dict(recs)
    body["_meta"] = dict(meta, county=county, imported=time.strftime("%Y-%m-%d"),
                         licence="public record: the appraisal district's own roll export (Tax Code 25.02, 25.025); owner names and addresses not kept",
                         open_space=sum(1 for r in recs.values() if r.get("sa") == "open-space"),
                         total_exempt=sum(1 for r in recs.values() if r.get("tot")),
                         homestead=sum(1 for r in recs.values() if "HS" in (r.get("ex") or [])),
                         exemptions_known=sum(1 for r in recs.values() if r.get("ex") is not None),
                         ambiguous=sum(1 for r in recs.values() if r.get("note")),
                         # `accounts` has always been the number of RECORDS in this file, not the
                         # number of district accounts behind them; it is kept under that name so
                         # every existing reader still works, and the two honest names sit beside it.
                         parcel_records=len(recs),
                         district_accounts=(meta.get("ledger") or {}).get("district_accounts"),
                         counts_note=("`accounts` counts parcel records in this file. One record can "
                                      "carry several district accounts (see `acct`), and "
                                      "`district_accounts` is how many there are."))
    os.makedirs(cad_dir, exist_ok=True)
    tmp = dest + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(body, fh, separators=(",", ":"))
    os.replace(tmp, dest)
    led = meta.get("ledger")
    if led:
        # The digest is the only durable proof of WHICH bytes this artifact came
        # from. The district's file is not kept, and a filename plus a printed
        # roll date cannot distinguish two downloads of the same name.
        ledger(county, dict(led, records_written=len(recs), source=meta.get("source"),
                            source_name=meta.get("source_name"), source_sha256=meta.get("source_sha256"),
                            source_bytes=meta.get("source_bytes"),
                            district=meta.get("district"), imported=date.today().isoformat()), dest)
    return dest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?", help="the district's directory or zip (see the module docstring)")
    ap.add_argument("--district", required=True, choices=sorted(READERS) + ["auto"], help="auto: sniff the PACS flavour inside a zip")
    ap.add_argument("--county", required=True)
    ap.add_argument("--fetch", action="store_true", help="download the district's files into the source directory first")
    ap.add_argument("--year", type=int, default=date.today().year - 1, help="roll year for the download URLs")
    ap.add_argument("--cad-dir", default=CAD)
    a = ap.parse_args()
    src = a.source or os.path.join(a.cad_dir, "src", "taxroll", a.district)
    if a.fetch:
        src = fetch_district(a.district, src if os.path.isdir(src) or not a.source else os.path.dirname(src), a.year)
    t0 = time.time()
    district = a.district
    if district == "auto":
        district = sniff(src)
        if district == "unknown":
            raise SystemExit(f"{src}: no PACS export inside (neither externalnal.tab nor APPRAISAL_INFO.TXT)")
    if district in KEYED:
        recs, meta = READERS[district](src, county_keys(a.county, a.cad_dir))
        meta["district"] = district_label(a.county, meta["district"])
    else:
        recs, meta = READERS[district](src)
    dest = write(a.county, recs, meta, a.cad_dir)
    m = json.load(open(dest, encoding="utf-8"))["_meta"]
    led = m.get("ledger") or {}
    print(f"{a.county}: {m['accounts']:,} records from {m['district']} (roll {m.get('roll_year') or '—'}, as of {m['as_of']}) -> {dest}  "
          f"open-space {m['open_space']:,}  totally exempt {m['total_exempt']:,}  homestead {m['homestead']:,}  ({time.time() - t0:.0f}s)")
    if led:
        print(f"  {led['source_rows']:,} source rows = {led['keyed_rows']:,} keyed + {led['rows_not_keyed']:,} not keyed; "
              f"{led['keyed_rows']:,} keyed = {led['rows_merged_into_a_record']:,} merged into a record + {led['records']:,} records"
              + (f"; {led['keys_with_several_accounts']:,} key(s) carry several district accounts" if led['keys_with_several_accounts'] else "")
              + (f"; {led['records_with_disputed_fields']:,} record(s) left a disputed field unknown" if led['records_with_disputed_fields'] else ""))


if __name__ == "__main__":
    main()
