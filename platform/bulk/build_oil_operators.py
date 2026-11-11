"""RRC's operators by organization (P-5) number, statewide: each organization's P-5 standing as RRC's production dump
carries it, and what it reported in the last twelve months, from the production store.

    python3 platform/bulk/build_oil_operators.py        # from the held dump, after build_oil_production.py

WHAT AN OPERATOR IS HERE. A number. RRC assigns every organization that files Form P-5 a six-digit number, and each
month of production is reported under one (the production store keeps it with the month it took over). This store
keeps, by that number: the P-5 status code, the date of the last P-5 filed, the tax certificate flag, the SB 639 flag
and the financial assurance option code, as the dump's operator table holds them. The organization's name is never
kept: Ethan, 2026-11-10, lease and operator numbers kept, names never. A number is not a person, and nothing here says
who is behind one.

WHAT THE CODES MEAN. Only what an RRC document says, quoted in meta.json with the document it came from; a code no
document read defines is kept as the code it is and said to be undefined. None is supplied from memory.

WHAT IT REPORTED. From the production store's recent window, by the operator each month is under: the oil leases and
gas wells whose latest month on RRC's cycle in the twelve months to the latest month is under this number (the operator
of record, whether or not that month's report was filed), the counties they are filed in, and the oil, gas, condensate
and casinghead gas of the months it filed. A lease that changed hands inside the twelve months gives each operator the
months it filed, so nothing is counted twice and the operators' totals add up to the state's. An operator of record
that filed no month in them is kept with zero months, which is not a report of zero production.

HELD TO RRC'S OWN TABLE. The dump also carries RRC's production by operator and month (OG_OPERATOR_CYCLE). Each build
reads its twelve months and counts the operators whose four totals there equal the ones summed here from the leases
and gas wells; the count, and the numbers of any that differ, are in meta.json. The two are RRC's own tables, so a
difference is a question about the dump or this builder and never settled by taking one.

Nothing here goes to the network.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import zipfile
from collections import Counter
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import storeio                                                              # noqa: E402
from build_oil_production import PDQ, ROOT, _members, _note, _read, _write, month_index, month_str  # noqa: E402

PRODUCTION = os.path.join(ROOT, "data", "oil", "production")
OUT = os.path.join(ROOT, "data", "oil", "operators.json.gz")
META = os.path.join(ROOT, "data", "oil", "operators.meta.json")
VERSION = "oil-operators-1"
OT = "OG_OPERATOR_DW_DATA_TABLE.dsv"
OC = "OG_OPERATOR_CYCLE_DATA_TABLE.dsv"
OC_COLUMNS = ["OPERATOR_NO", "CYCLE_YEAR", "CYCLE_MONTH", "CYCLE_YEAR_MONTH", "OPERATOR_NAME", "OPER_OIL_PROD_VOL",
              "OPER_GAS_PROD_VOL", "OPER_COND_PROD_VOL", "OPER_CSGD_PROD_VOL"]
STREAMS = ("oil", "gas", "cnd", "csg")
KEPT = ("P5_STATUS_CODE", "P5_LAST_FILED_DT", "OPERATOR_TAX_CERT_FLAG", "OPERATOR_SB639_FLAG", "FA_OPTION_CODE")
P5_MANUAL = "RRC's P-5 Organization data set manual (ora001, October 2014), on its Data Sets Available for Download page"
DUMP_MANUAL = "RRC's Production Data Query Dump user manual, on its Data Sets Available for Download page"
SUMMARY = "RRC's Summary of Requirements and Responsibilities page (Organization Reports, Form P-5), read 2026-11-11"
CODES: dict[str, Any] = {
    "p5_status": {
        "what": "the status of the organization (dump manual); the status of Form P-5 annual refiling (P-5 manual)",
        "from": P5_MANUAL,
        "values": {"A": "active (required to refile Form P-5 annually)",
                   "I": "inactive (required to refile, but did not file)",
                   "D": "delinquent (required to refile, but did not file)",
                   "S": "see remarks (not required to file)"},
        "note": ("the P-5 manual tells I from D by whether the organization holds specialty codes or activity indicators; "
                 "a status the manual does not list is kept as its letter and is undefined here. RRC's organization query "
                 "form (read 2026-11-11) lists the statuses in words, Active, Active-Ext, Conditional, Delinquent, Division, "
                 "Hearing, Inactive, Injunction and Revoked, and no RRC document read ties a letter of the dump to one of "
                 "them, so none is tied here")},
    "tax_certificate": {
        "what": "whether the tax certificate for the operator has been received from the comptroller (dump manual)",
        "from": P5_MANUAL,
        "values": {"Y": "certificate on file", "N": "certificate not on file", "X": "certificate not required",
                   "": "not requested"}},
    "sb639": {"what": "the SB639 status of the Operator (dump manual)", "from": DUMP_MANUAL, "values": {},
              "note": "no RRC document read says what Y and N mean; kept as the flag it is"},
    "financial_assurance_option": {
        "what": "the Financial Assurance option code (dump manual)", "from": DUMP_MANUAL + "; " + SUMMARY,
        "values": {"01": ("Option 1, by the code's number: the individual performance bond or letter of credit based on "
                          "the total aggregate well depth of all the wells the organization operates, available only to "
                          "organizations that are oil or gas operators only (the dump manual's example)"),
                   "02": ("Option 2, by the code's number: financial assurance in an amount set by the number of wells the "
                          "organization operates (RRC's summary of requirements for Form P-5)")},
        "note": ("the dump manual calls the column the Financial Assurance option code and describes option 1 as its "
                 "example; it lists no code, so 01 and 02 are read as options 1 and 2 by their numbers, and every other "
                 "value (03, 41, 42, 99, NS among them) is kept as its code, undefined")},
}


def read_table(z: zipfile.ZipFile, counts: Counter) -> dict[str, list]:
    """{operator number: [status, last P-5 filed as YYYY-MM-DD or None, tax flag, SB 639 flag, FA option]}. The name is
    the second column and may hold the separator, so a line is cut once from the left for the number and from the right
    for the columns after the name; the name is never kept."""
    it = _members(z, OT)
    hdr = next(it)
    if hdr[:2] != ["OPERATOR_NO", "OPERATOR_NAME"] or any(k not in hdr for k in KEPT):
        raise SystemExit(f"REFUSING: {OT}: its columns are not the ones this builder reads: {hdr}")
    n = len(hdr)
    ix = [hdr.index(k) - 2 for k in KEPT]
    out: dict[str, list] = {}
    for line in it:
        line = line.rstrip("\r\n")
        if not line:
            continue
        counts["rows"] += 1
        left, _, rest = line.partition("}")
        right = rest.rsplit("}", n - 2)
        no = left.strip()
        if len(right) != n - 1 or not (no.isdigit() and len(no) == 6):
            counts["rows_not_read"] += 1
            continue
        st, dt, tax, sb, fa = (right[1:][i].strip() for i in ix)
        if len(st) > 1 or not (len(dt) == 8 and dt.isdigit()) or len(tax) > 1 or len(sb) > 1 or len(fa) > 2:
            counts["rows_not_read"] += 1                    # a column out of place: the row is not guessed at
            continue
        if no in out:
            counts["numbers_twice"] += 1
        filed = f"{dt[:4]}-{dt[4:6]}-{dt[6:]}" if dt != "00000000" else None
        out[no] = [st, filed, tax, sb, fa]
        for name, v in (("status", st), ("tax", tax), ("sb639", sb), ("fa", fa)):
            counts[f"{name}_{v or 'blank'}"] += 1
    return out


def rrc_by_operator(z: zipfile.ZipFile, lo: str, hi: str, counts: Counter) -> dict[str, list[int]]:
    """{operator number: [oil, gas, condensate, casinghead gas]} over the months lo to hi (YYYYMM) of RRC's own table by
    operator and month. The name is the fifth column and may hold the separator: a line is cut four times from the left
    and four from the right, and the name between them is never kept."""
    it = _members(z, OC)
    hdr = next(it)
    if hdr != OC_COLUMNS:
        raise SystemExit(f"REFUSING: {OC}: its columns are not the ones this builder reads: {hdr}")
    out: dict[str, list[int]] = {}
    for line in it:
        line = line.rstrip("\r\n")
        if not line:
            continue
        counts["rows_of_rrc_table_by_operator"] += 1
        left = line.split("}", 4)
        right = left[4].rsplit("}", 4) if len(left) == 5 else []
        if len(right) != 5:
            counts["rows_of_rrc_table_by_operator_not_read"] += 1
            continue
        if not (lo <= left[3] <= hi):
            continue
        try:
            v = [int(x or 0) for x in right[1:]]
        except ValueError:
            counts["rows_of_rrc_table_by_operator_not_read"] += 1
            continue
        s = out.setdefault(left[0].strip(), [0, 0, 0, 0])
        for i in range(4):
            s[i] += v[i]
    return out


def reported(production: str, counts: Counter) -> tuple[dict[str, dict], dict]:
    """({operator number: what it reported in the twelve months to the latest month}, the state's totals), from the
    production store's recent window, each month under the operator that reported it."""
    pm = json.load(open(os.path.join(production, "meta.json"), encoding="utf-8"))
    last = month_index(pm["latest_month"].replace("-", ""))
    lo = last - 11
    if month_index(pm["recent_from"].replace("-", "")) > lo:
        raise SystemExit("REFUSING: the production store's recent window is shorter than twelve months")
    home = {k: v["cc"] for k, v in _read(os.path.join(production, "index.json.gz"))["entities"].items()}
    ops: dict[str, dict] = {}
    state = {s: 0 for s in STREAMS}
    for k, rec in _read(os.path.join(production, "recent.json.gz"))["entities"].items():
        m0 = month_index(rec["s"].replace("-", ""))
        changes = [(month_index(m.replace("-", "")), o) for m, o in rec.get("op") or []]
        j, op, latest_op = 0, None, None
        for i, fl in enumerate(rec["f"]):
            m = m0 + i
            while j < len(changes) and changes[j][0] <= m:
                op = changes[j][1]
                j += 1
            if fl == "-" or m < lo or m > last:
                continue
            if not op:
                counts["months_under_no_operator" if fl != "Y" else "filed_months_under_no_operator"] += 1
                continue
            latest_op = op
            if fl != "Y":
                continue
            o = ops.setdefault(op, {"last12": [0, 0, 0, 0], "months": 0, "O": set(), "G": set(), "cc": set(), "latest": None})
            o["months"] += 1
            o["latest"] = m if o["latest"] is None else max(o["latest"], m)
            for n, s in enumerate(STREAMS):
                v = (rec.get(s) or [None] * len(rec["f"]))[i] or 0
                o["last12"][n] += v
                state[s] += v
        if latest_op:
            o = ops.setdefault(latest_op, {"last12": [0, 0, 0, 0], "months": 0, "O": set(), "G": set(), "cc": set(), "latest": None})
            o[k[0]].add(k)
            o["cc"].add(home.get(k, "000"))
            counts["entities_in_the_twelve_months"] += 1
    out = {no: {"oil_leases": len(o["O"]), "gas_wells": len(o["G"]), "counties": len(o["cc"] - {"000"}),
                "last12": o["last12"], "months_filed": o["months"],
                "latest": month_str(o["latest"]) if o["latest"] is not None else None}
           for no, o in ops.items()}
    return out, {"from": month_str(lo), "to": pm["latest_month"], **state, "production_store": pm.get("version"),
                 "published": pm.get("published")}


def build(pdq: str = PDQ, out: str = OUT, meta_path: str = META, production: str = PRODUCTION, log=print) -> dict:
    note = _note(pdq)
    listed = (note.get("listed_modified") or "")[:10] or None
    counts: Counter = Counter()
    rep, window = reported(production, counts)
    if window["published"] != listed:
        raise SystemExit(f"REFUSING: the production store is of the dump listed {window['published']}, this dump {listed}; "
                         "build_oil_production.py first")
    z = zipfile.ZipFile(pdq)
    table = read_table(z, counts)
    if counts["rows_not_read"] > 0.001 * max(counts["rows"], 1):
        raise SystemExit(f"REFUSING: {counts['rows_not_read']:,} of {counts['rows']:,} rows could not be read")
    ops: dict[str, dict] = {}
    for no in sorted(set(table) | set(rep)):
        rec: dict[str, Any] = {}
        if no in table:
            rec["p5"] = table[no]
        else:
            counts["reporting_numbers_not_in_the_operator_table"] += 1
        if no in rep:
            rec["reported"] = rep[no]
        ops[no] = rec
    theirs = rrc_by_operator(z, window["from"].replace("-", ""), window["to"].replace("-", ""), counts) if OC in z.namelist() else None
    differ: list[str] = []
    if theirs is not None:
        for no in sorted(set(theirs) | set(rep)):
            a, b = theirs.get(no, [0, 0, 0, 0]), (rep.get(no) or {}).get("last12", [0, 0, 0, 0])
            if not any(a) and not any(b):
                continue
            if a == b:
                counts["operators_equal_to_rrc_table_by_operator"] += 1
            else:
                differ.append(no)
        counts["operators_differing_from_rrc_table_by_operator"] = len(differ)
    counts["operators"] = len(table)
    counts["operators_of_record_in_the_twelve_months"] = len(rep)
    counts["operators_that_filed_a_month_in_them"] = sum(1 for v in rep.values() if v["months_filed"])
    if counts["filed_months_under_no_operator"]:
        raise SystemExit(f"REFUSING: {counts['filed_months_under_no_operator']:,} filed months are under no operator, so "
                         "the operators' totals would fall short of the state's")
    _write(out, {"operators": ops})
    meta = {
        "version": VERSION, "built": _dt.date.today().isoformat(),
        "retrieved": (note.get("downloaded") or note.get("retrieved") or "")[:10] or None, "published": listed,
        "source": "RRC Production Data Query dump (PDQ_DSV.zip), its operator table; the production store for what each reported",
        "source_link": note.get("link"), "counts": dict(sorted(counts.items())), "window": window, "codes": CODES,
        "held_to": (None if theirs is None else {
            "table": "OG_OPERATOR_CYCLE, RRC's production by operator and month, in the same dump",
            "state": dict(zip(STREAMS, (sum(v[i] for v in theirs.values()) for i in range(4)))),
            "differing": differ[:200]}),
        "a_record": ("p5 = [P-5 status code, date of the last P-5 filed or null, tax certificate flag, SB 639 flag, "
                     "financial assurance option code], as the dump holds them. reported = the oil leases and gas wells "
                     "whose latest month on RRC's cycle in the window is under this number, filed or not, the counties "
                     "they are filed in, last12 = [oil bbl, gas mcf, condensate bbl, casinghead gas mcf] of the months it "
                     "filed in the window, months_filed = the entity-months behind them, latest = the latest month it "
                     "filed, null where it filed none"),
        "kept": "the organization (P-5) number and the five coded columns (Ethan, 2026-11-10: operator numbers kept, names never)",
        "not_kept": "the organization's name, and the table's record, e-file, creation and modification columns",
        "is_not": ("a finding about any operator. A status code is RRC's on the dump's date and changes; financial "
                   "assurance on file is not a statement of an operator's means; a number is not a person"),
    }
    storeio.write_json(meta_path, meta, indent=1, sort_keys=True)
    log(f"  {len(table):,} operators in the table; {len(rep):,} of record in {window['from']} to {window['to']}, "
        f"{counts['operators_that_filed_a_month_in_them']:,} of them filing a month")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--pdq", default=PDQ)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--meta", default=META)
    ap.add_argument("--production", default=PRODUCTION)
    a = ap.parse_args(argv)
    build(a.pdq, a.out, a.meta, a.production)
    return 0


if __name__ == "__main__":
    sys.exit(main())
