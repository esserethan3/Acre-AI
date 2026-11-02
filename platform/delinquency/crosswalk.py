#!/usr/bin/env python3
"""
crosswalk — build a collector-account -> ACRE-parcel map where the two
identifier systems genuinely differ, and refuse to guess where they do not.

WHY THIS EXISTS. Most Texas counties key their tax roll on the appraisal
district's account number, which is also what ACRE's parcel index carries, so
the join is an equality test and there is nothing to build. A few counties do
not. Tarrant's roll keys on an 11-digit tax account (00042548584) while ACRE's
Tarrant apn is map-block-lot (14437-2-3A); the two share no characters, and
without a bridge a county with 689,838 ACRE parcels contributes nothing.

WHAT A CROSSWALK IS ALLOWED TO BE. Two identifiers and the evidence that
joined them. Never an inference from an owner name or an address — those are
match methods, they live in match.py, and they carry MEDIUM/LOW confidence for
exactly the reason that a crosswalk carries EXACT. A row belongs here only when
the COUNTY'S OWN FILE states both sides of it.

WHERE IT IS WRITTEN. cad_local/crosswalks/, not the repository: the apn side is
derived from licensed StratMap attribute rows, so the artifact is too. It is
regenerated from the county's published file in a few minutes and never needs
to travel.
"""
from __future__ import annotations
import io, json, os, re, sys, zipfile
from datetime import date
import schema as S

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT_DIR = os.path.join(ROOT, "cad_local", "crosswalks")

# Tarrant's Master.dat, 743 bytes per record including the CR/LF. The three
# fields below reconstruct the county's own map-block-lot key, which is the
# form StratMap publishes as the parcel id. Offsets were read off the file and
# are asserted against known records by the test suite, because a fixed-width
# offset that drifts by one column produces a crosswalk that joins the wrong
# parcel to the wrong debt — silently, and at scale.
TARRANT = {
    "member": "Master.dat",
    "record_length": 743,
    "account": (0, 11),
    "map": (168, 176),
    "block": (176, 181),
    "lot": (181, 185),
    "roll_code": (33, 35),           # 34/2 in the county's layout: 0 None, 1 Real, 2 Personal, 3 Mineral, 4 VIT, ...
    "real_property_roll": "01",
}


def tarrant_keys(rec: str) -> list:
    """Every spelling of this record's map-block-lot key, best first.

    A blank block or lot is the problem. StratMap's Tarrant parcel ids are not
    uniform: 633,617 carry two hyphens, 26,105 carry one, and 24,139 contain a
    DOUBLE hyphen ('155---04'), i.e. an empty segment is part of the real key
    space, not a defect to clean away. So there is no single join rule to
    deduce — there are three plausible spellings of the same county key, and
    which one a given parcel uses is a fact about StratMap, not about us.

    Measured against the 689,838 ACRE Tarrant parcels:
        all three segments, blanks reject   587,339  (85.14%)
        blank segments skipped              603,856  (87.54%)
        blank segments kept as empty        606,387  (87.90%)
        union of the three                  622,849  (90.29%)

    Taking the union is only legitimate because the spellings do not COMPETE:
    across all 2,755,543 master records, the number where two spellings landed
    on two DIFFERENT ACRE parcels is ZERO. build_tarrant re-checks that on
    every run rather than trusting this paragraph, and drops any record where
    it stops being true.
    """
    mp = rec[slice(*TARRANT["map"])].strip()
    if not mp:
        return []
    blk = rec[slice(*TARRANT["block"])].strip()
    lot = rec[slice(*TARRANT["lot"])].strip()
    out = []
    for key in ("-".join((mp, blk, lot)) if all((mp, blk, lot)) else None,
                "-".join(p for p in (mp, blk, lot) if p) or None,
                "-".join((mp, blk, lot))):
        if key and key not in out:
            out.append(key)
    return out


# A SECOND, INDEPENDENT STATEMENT OF THE SAME JOIN. Tarrant Appraisal District's
# own roll export (PropertyData_<year>_Certified, tad.org data downloads) prints
# its Account_Num beside the GIS_Link that IS the StratMap parcel id, and the
# taxroll import keeps both under cad_local/Tarrant.taxroll.json with the
# export's digest. The tax office's 11-digit Tax Account is the district's
# account number with leading zeros: equal ignoring them on 98.3% of the
# 640,112 map-block-lot pairs (00000000051 <-> 00000051). The 1.7% that
# disagree are exactly why two joins are compared rather than unioned: where
# both name a parcel they must agree, or the account is dropped as a conflict.
TARRANT_TAD_ROLL = os.path.join(ROOT, "cad_local", "Tarrant.taxroll.json")


def tad_accounts(path: str = TARRANT_TAD_ROLL) -> tuple[dict, dict]:
    """{11-digit tax account: apn} from the district's export. A district
    account that the export prints under two parcel keys names neither."""
    if not os.path.exists(path):
        return {}, {"present": False}
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    meta = doc.get("_meta") or {}
    out, dup = {}, set()
    for apn, r in doc.items():
        if apn.startswith("_") or not isinstance(r, dict):
            continue
        accts = r.get("acct")
        for a in (accts if isinstance(accts, list) else [accts]):
            a = str(a or "").strip()
            if not a.isdigit():
                continue
            key = str(int(a)).zfill(11)
            if key in out and out[key] != apn:
                dup.add(key)
            out[key] = apn
    for k in dup:
        out.pop(k, None)
    return out, {"present": True, "source": meta.get("source"), "sha256": meta.get("source_sha256"),
                 "as_of": meta.get("as_of"), "district_accounts": len(out), "ambiguous_dropped": len(dup)}


def build_tarrant(zip_path: str, apns: set) -> tuple:
    """{account: apn} for every REAL master record that the county itself ties
    to an ACRE parcel — by its map-block-lot, by the appraisal district's own
    account-to-GIS-link table, or by both agreeing.

    A key that does not match is DROPPED, not recorded as a near miss: this map
    is consumed as EXACT evidence, so a row in it is a claim that these two
    identifiers are the same property. Where the two statements name different
    parcels the account is dropped and counted: a wrong EXACT join is worse
    than no join.
    """
    cfg, rl = TARRANT, TARRANT["record_length"]
    out, seen_keys, stats = {}, {}, {"records": 0, "no_map": 0, "no_acre_parcel": 0,
                                     "matched": 0, "key_collisions": 0, "ambiguous": 0,
                                     "matched_by_both": 0, "matched_by_map_block_lot_only": 0,
                                     "matched_by_district_account_only": 0, "conflict_district_vs_map_block_lot": 0,
                                     "district_account_apn_not_in_acre": 0}
    tad, tad_stats = tad_accounts()
    stats["district_export"] = tad_stats
    # THE DENOMINATOR THE MATCH RATE IS OWED. Rec.DAT carries no property type;
    # only Master.dat says whether an account is real property (roll code 01)
    # or personal, mineral, VIT or other (02, 03, 04, ...). Measured on the
    # 2026-09-03 snapshot: 2,755,543 master accounts, of which 898,726 are real
    # and 1,856,817 are not; 640,112 of the real ones map to an ACRE parcel. A
    # match rate over every receivable row therefore counts 1.86 million
    # accounts that never could name a parcel, and reads 27.7% where the
    # real-property figure is what the gate should judge. So the crosswalk
    # carries the master roll's list of real accounts, and the matcher
    # EXCLUDES (counts, never drops silently) a row whose account is not on it.
    real, by_roll = [], {}
    with zipfile.ZipFile(zip_path) as z, z.open(cfg["member"]) as fh:
        while True:
            raw = fh.read(rl)
            if len(raw) < rl:
                break
            rec = raw.decode("latin-1")
            stats["records"] += 1
            roll = rec[slice(*cfg["roll_code"])]
            by_roll[roll] = by_roll.get(roll, 0) + 1
            if roll == cfg["real_property_roll"]:
                real.append(rec[slice(*cfg["account"])].strip())
            cands = [k for k in tarrant_keys(rec) if k in apns]
            # ONLY REAL PROPERTY ENTERS THE MAP. 312 personal-property and
            # 1,052 roll-09 accounts carry a map-block-lot that IS an ACRE
            # parcel, and their receivables (2,676 and 7,090 rows) attached
            # to it. A business's personal-property tax is a lien on the
            # personal property, not on the land it sits on, so that was a
            # false claim about the parcel. Counted, dropped.
            if cands and roll != cfg["real_property_roll"]:
                stats["map_hits_not_real_property"] = stats.get("map_hits_not_real_property", 0) + 1
                continue
            acct = rec[slice(*cfg["account"])].strip()
            # THE GUARD THAT MAKES THE UNION OF SPELLINGS LEGITIMATE. If two
            # spellings of one record's key name two different parcels, we
            # cannot tell which property the debt belongs to. Drop that
            # statement and count it. Zero on the 2026-09-03 snapshot; checked.
            mbl = None
            if cands:
                if len({*cands}) > 1:
                    stats["ambiguous"] += 1
                else:
                    mbl = cands[0]
            dist = tad.get(acct) if roll == cfg["real_property_roll"] else None
            if dist is not None and dist not in apns:
                stats["district_account_apn_not_in_acre"] += 1
                dist = None
            if mbl and dist:
                if mbl != dist:
                    stats["conflict_district_vs_map_block_lot"] += 1
                    continue
                stats["matched_by_both"] += 1
            elif dist:
                stats["matched_by_district_account_only"] += 1
            elif mbl:
                stats["matched_by_map_block_lot_only"] += 1
            else:
                if not tarrant_keys(rec):
                    stats["no_map"] += 1
                else:
                    stats["no_acre_parcel"] += 1
                continue
            key = mbl or dist
            # Several tax accounts can sit on one parcel — a mobile home on a
            # lot, a split interest. That is not a collision to resolve; it is
            # many-to-one and the delinquency layer aggregates by parcel
            # anyway. Counted so the number is visible.
            if key in seen_keys:
                stats["key_collisions"] += 1
            seen_keys[key] = acct
            out[acct] = key
            stats["matched"] += 1
    stats["distinct_parcels"] = len(seen_keys)
    stats["master_by_roll_code"] = dict(sorted(by_roll.items()))
    stats["real_property_accounts"] = len(real)
    stats["real_property_in_map"] = sum(1 for a in real if a in out)
    stats["not_real_property_accounts"] = stats["records"] - len(real)
    extra = {"real_accounts": real,
             "real_accounts_because": "Master.dat roll code 01 (Real); a receivable row on any other account "
                                      "(02 Personal, 03 Mineral, 04 VIT, ...) or on no master account is excluded "
                                      "before matching and counted as excluded_not_real_by_master"}
    return out, stats, extra


# Ector's bridge is a SECOND FILE FROM THE SAME OFFICE, not a transformation.
#
# The collector's unpaid-balance file keys on its own ACCOUNT ("002000410500000",
# 15 digits) and carries the appraisal district number in TAX-UNIT-ACCT
# ("R100057233"). ACRE's Ector apn is a GIS identification number
# ("26790-00501-01100"). None of the three is derivable from another.
#
# Ector CAD's certified real-property appraisal roll publishes ACCOUNT_NUMBER
# ("00050.00010.00000") beside GIS_IDENTIFICATION_NUM ("00050-00401-00100"),
# and ACCOUNT_NUMBER is the collector's ACCOUNT with the district's dots in it.
# So the county states both halves of the join in its own export, which is the
# only kind of bridge this module is allowed to build.
ECTOR = {
    "member": "2026_Certified_RE_Appraisal_Roll.xlsx",
    "account_column": "ACCOUNT_NUMBER",
    "gis_column": "GIS_IDENTIFICATION_NUM",
}


def _ector_key(value) -> str:
    """The collector's spelling of a CAD account: its digits, no separators."""
    return re.sub(r"[^0-9A-Za-z]", "", str(value or "").strip())


def build_ector(zip_path: str, apns: set) -> tuple:
    """{collector account: ACRE apn} from Ector CAD's certified roll.

    Reads the workbook member out of the zip in read-only mode rather than
    extracting it — the roll is 156 MB unpacked and the container's disk is not
    the place to put it.
    """
    import shutil
    import tempfile
    from openpyxl import load_workbook
    stats = {"roll_rows": 0, "no_gis": 0, "gis_not_an_acre_parcel": 0,
             "ambiguous_account": 0, "matched": 0}
    out, seen = {}, {}
    with zipfile.ZipFile(zip_path) as z:
        name = ECTOR["member"] if ECTOR["member"] in z.namelist() else max(
            z.infolist(), key=lambda i: i.file_size).filename
        # openpyxl needs a seekable file; a zip member stream is not one.
        with tempfile.NamedTemporaryFile(suffix=".xlsx") as tmp:
            with z.open(name) as fh:
                shutil.copyfileobj(fh, tmp, 1 << 22)
            tmp.flush()
            wb = load_workbook(tmp.name, read_only=True, data_only=True)
            try:
                ws = wb[wb.sheetnames[0]]
                it = ws.iter_rows(values_only=True)
                header = [str(c) if c is not None else "" for c in next(it, [])]
                ia = header.index(ECTOR["account_column"])
                ig = header.index(ECTOR["gis_column"])
                for row in it:
                    if not any(c is not None for c in row):
                        continue
                    stats["roll_rows"] += 1
                    acct, gis = _ector_key(row[ia]), str(row[ig] or "").strip()
                    if not acct or not gis:
                        stats["no_gis"] += 1
                        continue
                    if gis not in apns:
                        stats["gis_not_an_acre_parcel"] += 1
                        continue
                    # ONE ACCOUNT NAMING TWO PARCELS IS NOT A JOIN. It is the
                    # county's own file disagreeing with itself, and an EXACT
                    # crosswalk row built on it would attach one property's
                    # debt to another's.
                    if acct in seen and seen[acct] != gis:
                        stats["ambiguous_account"] += 1
                        out.pop(acct, None)
                        continue
                    seen[acct] = gis
                    out[acct] = gis
                    stats["matched"] += 1
            finally:
                wb.close()
    stats["matched"] = len(out)
    stats["distinct_parcels"] = len(set(out.values()))
    return out, stats


def write(county: str, mapping: dict, *, source: str, method: str, stats: dict,
          confidence: str = "EXACT", because: str = "", extra: dict | None = None) -> str:
    """Persist a crosswalk WITH the strength of the evidence that built it.

    A crosswalk built from two identifiers the county printed in one row is
    EXACT — the county states they are one property. A crosswalk built by
    matching a legal description on each side is HIGH: the same evidence as
    match level 3, and no stronger for having been precomputed. Writing both
    as EXACT would let a text match arrive at a parcel wearing a label that
    says a county vouched for it.
    """
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"{county}.json")
    doc = {
        "county": county,
        "built": date.today().isoformat(),
        "source": source,
        "method": method,
        "confidence": confidence,
        "confidence_because": because,
        "stats": stats,
        "map": mapping,
    }
    doc.update(extra or {})
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, path)
    return path


# A PACS county whose two offices share no identifier.
#
# Bell's collections export keys on prop_id (453860); ACRE's Bell apn is the
# appraisal district's 10-digit geo id (0382801010). BellCAD's own certified
# PACS export carries prop_id but NOT the geo id, so there is no column to join
# on — which is exactly the case the tax-roll importer already solved for the
# same county: externallegal.tab gives each prop_id its legal description, and
# a legal description that names EXACTLY ONE parcel in the county file names
# that parcel.
#
# ONE-TO-ONE OR NOTHING. A legal text shared by two accounts, or by two
# parcels, is dropped on both sides. "ABST 1 A ANDERSON" describes a survey,
# not a tract, and joining on it would hand one owner's debt to another's land.
# The count of what that discards is reported, not hidden.
def build_pacs_legal(zip_path: str, apns: set, *, county: str) -> tuple:
    """{PACS prop_id: ACRE apn} through each side's legal description."""
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
    import taxroll_import as TI

    legals = TI.county_legals(county)                 # {normalised legal: apn}, already one-to-one
    stats = {"county_legals_unique": len(legals), "export_accounts": 0,
             "legal_shared_by_two_accounts": 0, "legal_not_in_county_file": 0, "matched": 0}
    if not legals:
        return {}, dict(stats, note=f"no cad_local/{county}.json to read legal descriptions from")
    with zipfile.ZipFile(zip_path) as z:
        lgl = TI._find(z, "externallegal.tab")
        if not lgl:
            return {}, dict(stats, note="no externallegal.tab in the export — not a PACS roll")
        lines: dict = {}
        for r in TI._tab_rows(z, lgl):
            pid = (r.get("parcel_id") or r.get("PARCEL ID") or "").strip()
            if pid:
                lines.setdefault(pid, []).append((r.get("lgl_dscr") or "").strip())
    stats["export_accounts"] = len(lines)
    texts: dict = {}
    for pid, ls in lines.items():
        texts[pid] = TI.norm_legal(" ".join(ls))
    shared: dict = {}
    for t in texts.values():
        shared[t] = shared.get(t, 0) + 1
    out = {}
    for pid, t in texts.items():
        if shared[t] > 1:
            stats["legal_shared_by_two_accounts"] += 1
            continue
        apn = legals.get(t)
        if not apn or apn not in apns:
            stats["legal_not_in_county_file"] += 1
            continue
        out[pid] = apn
    stats["matched"] = len(out)
    stats["distinct_parcels"] = len(set(out.values()))
    return out, stats


def build_bell(zip_path: str, apns: set) -> tuple:
    return build_pacs_legal(zip_path, apns, county="Bell")


# Kendall's delinquent roll is a PACS "condensed" workbook of the same shape as
# Bell's, and it carries no geo id either. The difference is where the legal
# text comes from: Bell needed the district's separate externallegal.tab, while
# Kendall's own delinquent file writes legal_desc on every row. So the SAME
# rule — a legal description naming exactly one account and exactly one ACRE
# parcel — is applied to the delinquent file itself, and the crosswalk is HIGH
# for the same reason Bell's is: level-3 evidence, not a county stating a join.
#
# Only real-property rows (prop_type_cd R) are bridged. A mobile home's legal
# text names the tract it stands on; joining it would hand the home's debt to
# the land, which is the false match this layer exists to refuse.
def build_legal_from_workbook(xlsx_path: str, apns: set, *, county: str, id_col: str = "prop_id",
                              legal_col: str = "legal_desc", type_col: str = "prop_type_cd",
                              real_types=("R",)) -> tuple:
    """{account: ACRE apn} through the delinquent file's own legal description."""
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
    import openpyxl
    import taxroll_import as TI

    legals = TI.county_legals(county)
    stats = {"county_legals_unique": len(legals), "export_accounts": 0, "not_real_property": 0,
             "legal_shared_by_two_accounts": 0, "legal_not_in_county_file": 0, "matched": 0}
    if not legals:
        return {}, dict(stats, note=f"no cad_local/{county}.json to read legal descriptions from")
    wb = openpyxl.load_workbook(xlsx_path, read_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = ws.iter_rows(values_only=True)
    hdr = [str(h or "").strip() for h in next(rows)]
    ix = {h: i for i, h in enumerate(hdr)}
    for need in (id_col, legal_col, type_col):
        if need not in ix:
            return {}, dict(stats, note=f"column {need!r} not in the workbook header {hdr}")
    texts: dict = {}
    for r in rows:
        pid = str(r[ix[id_col]] or "").strip()
        if not pid:
            continue
        if str(r[ix[type_col]] or "").strip().upper() not in {t.upper() for t in real_types}:
            stats["not_real_property"] += 1
            continue
        stats["export_accounts"] += 1
        texts[pid] = TI.norm_legal(r[ix[legal_col]])
    shared: dict = {}
    for t in texts.values():
        shared[t] = shared.get(t, 0) + 1
    out = {}
    for pid, t in texts.items():
        if not t or shared[t] > 1:
            stats["legal_shared_by_two_accounts"] += 1
            continue
        apn = legals.get(t)
        if not apn or apn not in apns:
            stats["legal_not_in_county_file"] += 1
            continue
        out[pid] = apn
    stats["matched"] = len(out)
    stats["distinct_parcels"] = len(set(out.values()))
    return out, stats


def build_kendall(xlsx_path: str, apns: set) -> tuple:
    return build_legal_from_workbook(xlsx_path, apns, county="Kendall")


# Denton's bridge is the county's own master roll, read the way Tarrant's is.
#
# The tax office's TaxRoll_V1 archive (the MORTGAGE, or full, roll: members
# MM/MR/MS/TU) prints on every master record the collector's ACCOUNT
# ("333222DEN": the appraisal district's number with the district's three-letter
# tag) beside an "Appraisal District Number" that IS the Denton CAD geo id ACRE
# carries as the apn ("SL2957A-00000D-0000-0028-0000"). The same evidence as
# Ector's: the county states both identifiers of one property in one row. Two
# things measured on the 2026-09-08 roll (639,463 master records against
# 350,175 ACRE parcels) shape the rule, and both are re-measured on every build.
#
# 1. THE FIELD IS CUT AT 25 CHARACTERS for most accounts. The layout gives it
#    30 columns and 9,876 records use up to 30, but 306,733 real-property
#    records hold exactly 25 characters of a 29- or 30-character id: the 29-char
#    "SL2957A-00000D-0000-0028-0000" arrives as "SL2957A-00000D-0000-0028-" (the
#    final 0000 cut, its dash left standing) and the 30-char
#    "SD5194A-000000N-0000-0020-0000" as "SD5194A-000000N-0000-0020" (the final
#    "-0000" cut whole). Completing a cut key with zeros is reading the county's
#    field, not guessing at it -- but ONLY where the index holds exactly one
#    parcel under that prefix. Where it holds siblings (units and replats:
#    "SC0032A-000009-0000-0000-0002", "-0003", ...) the cut key cannot say which
#    and the account is DROPPED as ambiguous (11,222 on 2026-09-08). Where the
#    only parcel under the prefix ends in something other than zeros ("-000R",
#    "-0HOA") the account is left unmatched (5,213): the county's field does not
#    say that, and a replat is not this layer's call.
#    HELD-OUT CHECK, run on every build: every full-length key the master DOES
#    state is cut to 25 characters and completed by the rule, and the answer is
#    compared with the key as written. On 2026-09-08 the rule was right 9,076
#    times, abstained 455 times and was wrong 0 times. A build on which it is
#    wrong even once REFUSES to write: a wrong EXACT join is worse than no join.
#
# 2. THE ROLL COLLECTS FOR OTHER COUNTIES' DISTRICTS. 93,275 accounts carry the
#    Tarrant tag (TAR), 67,130 Wise (WIS), 2,507 Cooke (COK) and a few hundred
#    Grayson, Collin and Dallas: property the Denton County tax office bills for
#    a city or school district that crosses the county line. Those parcels lie
#    in the other county and cannot be in ACRE's Denton file, so real property
#    with a foreign tag is left OUT of real_accounts and counted apart, instead
#    of dragging the match rate down as "unmatched Denton parcels". Their
#    receivable rows are then excluded before matching with the personal,
#    mineral and mobile-home rows, and the count says so.
DENTON = {
    "member": r"^MM\d+\.DAT$",          # the full roll's master; the delinquent archive's AM lists only debtors and cannot define the roll's reach
    "account": (0, 30),
    "sptb_code": (30, 33),
    "roll_code": (33, 36),
    "district_number": (173, 203),        # "Appraisal District Number", 30 columns after Account 30 / SPTB 3 / Roll 3 / Legal 124 / Acres 13
    "real_property_roll": "001",
    "home_tag": "DEN",
    "cut_width": 25,
    "zero_group": "0000",
}
_DENTON_ACCOUNT = re.compile(r"^(\d+)(-\d+)?([A-Z]{3})$")


def denton_prefixes(apns: set) -> dict:
    """{everything before an apn's last dash-group, dash included: [apns]}."""
    out: dict = {}
    for a in apns:
        head, sep, _ = a.rpartition("-")
        if sep:
            out.setdefault(head + "-", []).append(a)
    return out


def denton_complete(key: str, apns: set, prefixes: dict, cfg: dict = DENTON) -> tuple:
    """(apn or None, how) for one master key under the rule above."""
    if not key:
        return None, "empty_key"
    if key in apns:
        return key, "verbatim"
    if len(key) != cfg["cut_width"]:
        return None, "unmatched_key_form"
    cut_dash = key.endswith("-")
    prefix = key if cut_dash else key + "-"
    hits = prefixes.get(prefix, [])
    if len(hits) > 1:
        return None, "ambiguous_prefix"
    if not hits:
        return None, "no_parcel_under_prefix"
    want = key + cfg["zero_group"] if cut_dash else key + "-" + cfg["zero_group"]
    if hits[0] != want:
        return None, "prefix_other_suffix"
    return hits[0], "zero_completed_dash" if cut_dash else "zero_completed_group"


def build_denton(zip_path: str, apns: set) -> tuple:
    """{account: apn} for every real-property Denton CAD account whose master
    record names an ACRE parcel under the measured rule, with the master's
    list of real Denton accounts as the roll's reach."""
    cfg = DENTON
    with zipfile.ZipFile(zip_path) as z:
        names = [i.filename for i in z.infolist()]
        members = [n for n in names if re.search(cfg["member"], n)]
        if len(members) != 1:
            raise SystemExit(f"{os.path.basename(zip_path)} holds {names}; the crosswalk needs exactly one member "
                             f"matching {cfg['member']} (the FULL roll's master, TaxRoll_V1_*.zip with MM/MR/MS/TU), "
                             f"not the delinquent archive (AM/AR/AS/TU)")
        member = members[0]
    prefixes = denton_prefixes(apns)
    how_counts: dict = {}
    by_roll: dict = {}
    by_tag: dict = {}
    real: list = []
    other_district_real = 0
    out: dict = {}
    seen: dict = {}
    exact: dict = {}
    collisions = 0
    validation = {"tested": 0, "right": 0, "abstained": 0, "wrong": 0}
    records = 0
    with zipfile.ZipFile(zip_path) as z, z.open(member) as fh:
        for raw in io.TextIOWrapper(fh, encoding="latin-1", newline=""):
            rec = raw.rstrip("\r\n")
            records += 1
            acct = rec[slice(*cfg["account"])].strip().upper()
            roll = rec[slice(*cfg["roll_code"])]
            key = rec[slice(*cfg["district_number"])].strip().upper()
            by_roll[roll] = by_roll.get(roll, 0) + 1
            m = _DENTON_ACCOUNT.match(acct)
            tag = m.group(3) if m else "other"
            by_tag[tag] = by_tag.get(tag, 0) + 1
            if roll != cfg["real_property_roll"]:
                continue
            if tag != cfg["home_tag"]:
                other_district_real += 1
                continue
            real.append(acct)
            apn, how = denton_complete(key, apns, prefixes, cfg)
            how_counts[how] = how_counts.get(how, 0) + 1
            # The held-out check: a key the county wrote in full, cut the way
            # the field cuts the others, must come back as itself or not at all.
            if how == "verbatim" and len(key) > cfg["cut_width"]:
                validation["tested"] += 1
                got, _ = denton_complete(key[:cfg["cut_width"]], apns, prefixes, cfg)
                if got == key:
                    validation["right"] += 1
                elif got is None:
                    validation["abstained"] += 1
                else:
                    validation["wrong"] += 1
            if apn is None:
                continue
            if apn in seen:
                collisions += 1
            seen[apn] = acct
            out[acct] = apn
            if how == "verbatim":
                exact[acct] = S.MATCH_EXACT
    if validation["wrong"]:
        raise SystemExit(f"REFUSING to write the Denton crosswalk: the zero-completion rule named the wrong parcel "
                         f"{validation['wrong']} time(s) on {validation['tested']} full-length keys cut to "
                         f"{cfg['cut_width']} characters. The rule is not this roll's rule any more; re-measure before "
                         f"any account is joined on it.")
    stats = {"records": records, "master_by_roll_code": dict(sorted(by_roll.items())),
             "master_by_district_tag": dict(sorted(by_tag.items(), key=lambda kv: -kv[1])),
             "real_property_accounts": len(real), "real_property_other_district": other_district_real,
             "matched": len(out), "distinct_parcels": len(seen), "key_collisions": collisions,
             "matched_verbatim": how_counts.get("verbatim", 0),
             "matched_zero_completed_dash": how_counts.get("zero_completed_dash", 0),
             "matched_zero_completed_group": how_counts.get("zero_completed_group", 0),
             "ambiguous_prefix": how_counts.get("ambiguous_prefix", 0),
             "prefix_other_suffix": how_counts.get("prefix_other_suffix", 0),
             "no_parcel_under_prefix": how_counts.get("no_parcel_under_prefix", 0),
             "unmatched_key_form": how_counts.get("unmatched_key_form", 0),
             "empty_key": how_counts.get("empty_key", 0),
             "real_property_in_map": len(out),
             "rule_validation": validation, "member": member}
    # TWO STRENGTHS IN ONE FILE. A key the county wrote in full is the county's
    # own statement of both identifiers: EXACT. A key the field cut and the rule
    # completed is a measured inference with a residual the measurement cannot
    # see (a unit parcel absent from the index leaves its base lot alone under
    # the prefix): HIGH, the strength of a level-3 join, and the crosswalk's
    # own strength. The matcher reads the per-key value (match.Crosswalk).
    extra = {"map_confidence": exact,
             "map_confidence_because": (f"{len(exact):,} keys the master writes in full are EXACT (the county states both "
                                        f"identifiers); the {len(out) - len(exact):,} keys the {cfg['cut_width']}-character "
                                        "field cut and the zero rule completed are HIGH, the crosswalk's own strength"),
             "real_accounts": real,
             "real_accounts_because": ("TaxRoll_V1 master (MM) roll code 001 (Real Property) carrying the Denton CAD tag; "
                                       "a receivable row on any other account (002 Personal, 003 Mineral, 009 Mobile Home, ...), "
                                       "on a real-property account of another county's district (TAR, WIS, COK, GRA, COL, DAL: "
                                       f"{other_district_real:,} accounts, property outside Denton County that this office bills "
                                       "for a unit crossing the county line), or on no master account is excluded before "
                                       "matching and counted as excluded_not_real_by_master"),
             "key_rule": ("the master's Appraisal District Number is the Denton CAD geo id (ACRE's apn); a key the field cut "
                          f"to {cfg['cut_width']} characters is completed with the zero final group only where the index "
                          "holds exactly one parcel under that prefix and that parcel ends in zeros; siblings drop the "
                          "account as ambiguous; any other ending leaves it unmatched"),
             "rule_validation_because": ("every full-length key the master states was cut to the field's width and completed "
                                         "by the same rule; a build on which that names a wrong parcel even once refuses to write")}
    return out, stats, extra


# county -> (builder, fips, snapshot glob, method, confidence, why that confidence)
# ------------------------------------------------ the district's own roll export
#
# A SECOND KIND OF COUNTY FILE THAT STATES BOTH IDENTIFIERS. Most appraisal
# districts' certified roll exports (imported by the tax-roll layer into
# cad_local/<County>.taxroll.json, keyed by the district's geo_id — ACRE's apn)
# print the district's ACCOUNT (the PACS prop_id: 138001, R42781, 20046310)
# in the same row as the geo_id. That is the county's own file saying the two
# identify one property, the same evidence as Ector's, so it is EXACT.
#
# WHY IT MATTERS. The delinquent-tax counsel's sale lists write the collector's
# account, and in these counties that is the prop_id, not the geo_id: measured
# on 2026-09-14, Hill's 58 listed accounts, Bandera's 10, Brown's 24 and
# Midland's 17 of 19 are prop_ids the district's export names, and none is an
# apn. Without this bridge those listings can attach only by a coincidence of
# digits, which the gate rightly refuses.
#
# WHAT IT DOES NOT DEFINE. The roll's reach. A county whose delinquent roll keys
# on the geo_id already (Angelina's ACT file) reaches every parcel, and a
# crosswalk keyed on prop_ids says nothing about which parcels that roll could
# have named — so the crosswalk is written with defines_roll_reach False and
# the stamping pass keeps stamping "checked" on every parcel. Only a crosswalk
# whose builder declares the roll's reach (Tarrant's Master.dat, Ector's, Bell's,
# Kendall's) narrows it.
TAXROLL_METHOD = ("the appraisal district's certified roll export prints its account (prop_id) beside the "
                  "parcel's geo_id in the same row; the geo_id is ACRE's apn")
TAXROLL_BECAUSE = ("the district's own roll export states the account and the geo_id of one property in one "
                   "row (cad_local/<County>.taxroll.json, a public record under Tax Code 25.02 and 25.025); "
                   "nothing is inferred from text, and an account printed against two parcels is dropped")


def taxroll_keys(acct) -> list:
    """Every spelling of a district account the sale list might write: as
    printed, upper-cased, and with the zeros after any letter prefix removed
    ('000000138001' -> '138001', 'R000042781' -> 'R42781'). The list writes the
    short form; the export writes the padded one. Both point at one apn."""
    s = str(acct or "").strip().upper()
    if not s:
        return []
    out = [s]
    m = re.match(r"^([A-Z]*)0*(\d+)$", s)
    if m:
        short = f"{m.group(1)}{int(m.group(2))}"
        if short != s:
            out.append(short)
    return out


def account_spellings(acct) -> list:
    """taxroll_keys plus the R-prefixed forms of an all-digit account: the
    delinquent-tax counsel's lists write Houston's 12659 as R12659, Wood's
    31338 as R31338 and Navarro's 9281 as R09281 — PACS's public convention of
    marking a real-property account with an R. A spelling that lands on a
    second parcel is dropped by the ambiguity guard like any other."""
    out = taxroll_keys(acct)
    if out and re.fullmatch(r"\d+", out[0]):
        for k in list(out):
            if "R" + k not in out:
                out.append("R" + k)
    return out


def geo_spellings(geo) -> list:
    """Every spelling of a district geo id a sale list might write: as
    printed, without its dashes (Jim Hogg: 011080000600700000000), without
    dashes and leading zeros (Leon: 81090253900000000000), and with dots for
    dashes (Navarro's StratMap form)."""
    s = str(geo or "").strip().upper()
    if not s:
        return []
    out = [s]
    flat = re.sub(r"[-.\s]", "", s)
    for k in (flat, flat.lstrip("0") or flat, s.replace("-", ".")):
        if k and k not in out:
            out.append(k)
    return out


def looks_like_geo(value) -> bool:
    """Is this identifier a district geo id rather than a bare number — a
    dashed or dotted form with digits in it (Franklin's apn
    02512-00000-00006-000000, Goliad's 1001-000044-005004)? An apn of this
    shape is the district's own geo id, and a sale list may write it in
    another spelling; a bare prop_id has no other spelling but its zeros."""
    s = str(value or "").strip()
    return bool(s) and any(ch in s for ch in "-.") and any(ch.isdigit() for ch in s)


def geo_short_form(geo) -> tuple:
    """The geo id without its final dash group, and whether that short form
    NAMES this parcel.

    DeWitt's and Franklin's sale lists write the tract as three groups —
    32500-00003-00020 for the roll's 32500-00003-00020-000000 — the final
    group being the district's sub-parcel suffix, zeros on the parent tract.
    The short form therefore names the parcel only where the group it drops
    is all zeros. A parcel with a non-zero suffix is a sibling under the same
    prefix: its short form is registered as a BLOCKER, so a prefix shared by
    a parent and its children becomes ambiguous and attaches to nothing,
    instead of landing on the parent by default. The same rule Denton's
    master roll is read by (denton_complete): complete to the base lot only
    where the index holds exactly one parcel under the prefix.

    Returns (short, names) — (None, False) for anything not a four-or-more
    group all-digit geo id."""
    s = str(geo or "").strip().upper()
    parts = s.split("-")
    if len(parts) < 4 or not all(p.isdigit() for p in parts):
        return None, False
    return "-".join(parts[:-1]), set(parts[-1]) == {"0"}


def taxroll_path(county: str) -> str:
    return os.path.join(ROOT, "cad_local", f"{county}.taxroll.json")


def build_from_taxroll(county: str, apns: set, *, path: str | None = None) -> tuple:
    """{district account (both spellings): ACRE apn} from the county's
    imported tax-roll export. Returns (mapping, stats, extra)."""
    path = path or taxroll_path(county)
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    meta = doc.get("_meta") or {}
    parcels = doc.get("parcels") or {k: v for k, v in doc.items() if k != "_meta"}
    stats = {"taxroll_parcels": len(parcels), "with_account": 0, "apn_not_an_acre_parcel": 0,
             "ambiguous_account": 0, "matched": 0, "distinct_parcels": 0}
    seen, out, dropped = {}, {}, set()
    stats["with_geo_id"] = 0
    accounts_mapped: set = set()
    for apn, row in parcels.items():
        acct = (row or {}).get("acct") if isinstance(row, dict) else None
        geo = (row or {}).get("geo_id") if isinstance(row, dict) else None
        if not acct and not geo:
            continue
        if acct:
            stats["with_account"] += 1
        if geo:
            stats["with_geo_id"] += 1
        apn = str(apn)
        if apn not in apns:
            stats["apn_not_an_acre_parcel"] += 1
            continue
        # A parcel the district lists under several accounts (a geo_id with
        # two prop_ids) is one parcel with several keys; each key must still
        # name only this parcel.
        accts = list(acct) if isinstance(acct, (list, tuple)) else ([acct] if acct else [])
        # (source identifier, spelling, names-this-parcel). A spelling that
        # does not name the parcel is a blocker: it takes the key so that a
        # sibling's claim to it becomes ambiguous (geo_short_form).
        spellings = [(a, k, True) for a in accts for k in account_spellings(a)]
        # The geo id the export carries, and the apn itself where the apn IS
        # the district's geo id (Franklin, Goliad, Marion, Wood, Lampasas):
        # a sale list writes either in its own spelling.
        for g in ([geo] if geo else []) + ([apn] if looks_like_geo(apn) else []):
            for k in geo_spellings(g):
                if k != apn:
                    spellings.append((g, k, True))
            short, names = geo_short_form(g)
            if short:
                if names:
                    stats["short_form_keys"] = stats.get("short_form_keys", 0) + 1
                for k in (short, re.sub(r"[-.\s]", "", short)):
                    spellings.append((g, k, names))
        for src, k, names in spellings:
            if k in dropped:
                continue
            # ONE ACCOUNT NAMING TWO PARCELS IS NOT A JOIN (see build_ector).
            if k in seen and seen[k] != apn:
                stats["ambiguous_account"] += 1
                out.pop(k, None)
                dropped.add(k)
                continue
            seen[k] = apn
            if names:
                out[k] = apn
                accounts_mapped.add((src, apn))
    stats["matched"] = len(accounts_mapped)
    stats["distinct_parcels"] = len(set(out.values()))
    extra = {"defines_roll_reach": False,
             "reach_because": ("keyed on the district's prop_id, which says nothing about which parcels a roll keyed "
                               "on the geo_id could have named; the stamping pass keeps its own reach"),
             "taxroll_source": meta.get("source"), "taxroll_as_of": meta.get("as_of"),
             "taxroll_licence": meta.get("licence"),
             "keys": ("the district's account as printed, with leading zeros removed, and with the R prefix PACS prints on a "
                      "real-property account; where the export carries the geo id, or the apn is itself the district's geo id, "
                      "that id as printed, without dashes, without dashes and leading zeros, with dots for dashes, and without "
                      "its final group where that group is all zeros and no sibling parcel shares the prefix")}
    return out, stats, extra


def build_taxroll_crosswalk(county: str, *, apns: set | None = None, path: str | None = None) -> tuple:
    """Build and write one county's crosswalk from its tax-roll export.
    Returns (written path, stats). Refuses a county without the export."""
    path = path or taxroll_path(county)
    if not os.path.exists(path):
        raise FileNotFoundError(f"{county}: no tax-roll export on hand at {os.path.relpath(path, ROOT)}")
    if apns is None:
        import pandas as pd
        apns = set(pd.read_parquet(os.path.join(ROOT, "cad_local", "index", f"{county}.parquet"),
                                   columns=["apn"])["apn"].astype(str))
    mapping, stats, extra = build_from_taxroll(county, apns, path=path)
    stats["parcel_coverage"] = round(stats["distinct_parcels"] / len(apns), 4) if apns else 0.0
    doc_src = (extra.get("taxroll_source") or os.path.basename(path))
    out = write(county, mapping, source=f"{doc_src} via {os.path.relpath(path, ROOT)}", method=TAXROLL_METHOD,
                stats=stats, confidence="EXACT", because=TAXROLL_BECAUSE, extra=extra)
    return out, stats


BUILDERS = {
    "Tarrant": (build_tarrant, "48439", "*.zip",
                "Master.dat map-block-lot (offsets 168/176/181) == StratMap parcel id, and the appraisal "
                "district's own Account_Num beside its GIS_Link (tad.org PropertyData export); where both "
                "speak they must agree",
                "EXACT",
                "the county's own master record carries the map, block and lot that ARE the "
                "StratMap parcel id, and the district's own export prints its account beside the "
                "parcel id; nothing is inferred from text, and a disagreement drops the account"),
    "Bell": (build_bell, "48027", "*Certified-Export*.zip",
             "BellCAD PACS externallegal.tab: a legal description naming exactly one PACS "
             "account and exactly one ACRE parcel joins the two",
             "HIGH",
             "the join runs through a legal description that names exactly one PACS account on "
             "one side and exactly one ACRE parcel on the other. That is match level 3 evidence, "
             "and level 3 is HIGH. Neither file states that prop_id and this apn are the same "
             "property."),
    "Kendall": (build_kendall, "48259", "*.xlsx",
                "Kendall CAD delinquent roll: a legal description naming exactly one PACS account "
                "in the file and exactly one ACRE parcel joins the two",
                "HIGH",
                "the join runs through the delinquent file's own legal description, one account "
                "on one side and one ACRE parcel on the other — level-3 evidence, so HIGH, not "
                "EXACT; the county states no geo id for these accounts anywhere"),
    "Denton": (build_denton, "48121", "TaxRoll_V1_*.zip",
               "Denton County Tax Office TaxRoll_V1 master (MM): the Appraisal District Number beside each "
               "account IS the Denton CAD geo id (ACRE's apn); a key the 25-character field cut is completed "
               "with its zero final group only where the index holds exactly one parcel under that prefix",
               "HIGH",
               "the county's own master record prints the collector's account and the appraisal district's "
               "number of one property in one row, but the field cuts most numbers at 25 characters and the "
               "final group is completed by a measured rule, so the crosswalk's strength is HIGH (level-3 "
               "evidence) and only a key the county wrote in full is EXACT, per key; a cut key is completed "
               "only where the index holds one parcel under it and that parcel ends in zeros, siblings drop "
               "the account, the rule is re-tested on every full-length key at each build and the build "
               "refuses on a single wrong answer, nothing is inferred from text, and real property of another "
               "county's district is kept out"),
    "Ector": (build_ector, "48135", "*CERTIFIED_RE_APPRAISAL_ROLL*.ZIP",
              "Ector CAD certified roll: ACCOUNT_NUMBER (separators removed) == the "
              "collector's ACCOUNT, and GIS_IDENTIFICATION_NUM == the StratMap parcel id",
              "EXACT",
              "Ector CAD publishes the collector's ACCOUNT and the parcel's "
              "GIS_IDENTIFICATION_NUM in the same row of its certified roll, so the county "
              "itself states that the two identify one property"),
}


if __name__ == "__main__":
    import glob
    import pandas as pd
    if len(sys.argv) > 2 and sys.argv[1] == "--from-taxroll":
        for county in sys.argv[2:]:
            path, stats = build_taxroll_crosswalk(county)
            print(f"{county:14} " + ", ".join(f"{k} {v:,}" if isinstance(v, int) else f"{k} {v}" for k, v in stats.items())
                  + f" -> {os.path.relpath(path, ROOT)} (EXACT; defines_roll_reach False)")
        raise SystemExit(0)
    county = sys.argv[1] if len(sys.argv) > 1 else "Tarrant"
    if county not in BUILDERS:
        raise SystemExit(f"no builder for {county} — a crosswalk is a county's own "
                         f"file saying both identifiers, not a pattern to generalise. "
                         f"Have: {sorted(BUILDERS)}")
    build, fips, glob_pat, method, conf, because = BUILDERS[county]
    snap = sys.argv[2] if len(sys.argv) > 2 else None
    if not snap:
        hits = sorted(glob.glob(os.path.join(
            ROOT, "cad_local", "raw", "tax_delinquency", fips, "*", glob_pat)))
        snap = hits[-1] if hits else None
    if not snap:
        raise SystemExit(f"no {county} snapshot matching {glob_pat} under "
                         f"cad_local/raw/tax_delinquency/{fips}/")
    apns = set(pd.read_parquet(os.path.join(ROOT, "cad_local", "index", f"{county}.parquet"),
                               columns=["apn"])["apn"].astype(str))
    print(f"ACRE {county} parcels: {len(apns):,}")
    built = build(snap, apns)
    mapping, stats = built[0], built[1]
    extra = built[2] if len(built) > 2 else None
    cover = stats["distinct_parcels"] / len(apns)
    for k, v in stats.items():
        print(f"  {k:24s} {v:,}" if isinstance(v, int) else f"  {k:24s} {v}")
    print(f"  parcel coverage          {100*cover:.2f}% of ACRE's {county} parcels")
    stats["parcel_coverage"] = round(cover, 4)
    path = write(county, mapping, source=os.path.basename(snap), method=method, stats=stats,
                 confidence=conf, because=because, extra=extra)
    print(f"wrote {path} ({conf})")
