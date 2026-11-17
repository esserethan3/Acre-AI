"""The four raw sources behind the oil and gas wells store (build_oil_wells.py), each read into memory and none kept whole.

    wellbores(path)       RRC's Full Wellbore file (dbf900.txt.gz, layout wba091): per well bore, its surface location,
                          total depth, completion dates (the current filing's, and every filing's where it has more
                          than one), the current completion's perforations and liners, every casing string and
                          formation top the filings record, its elevation, whether a directional survey or an
                          inclination report is on file, its plugging records, its drilling permit numbers, its Rule
                          14(b)(2) extension and its H-15 reports, and its production keys (held in memory only)
    leases(path)          RRC's Production Data Query dump (PDQ_DSV.zip): per oil lease or gas well, the monthly
                          production since January 1993 summed (to date, the first 6, 12 and 24 months, the best month,
                          the last twelve), its latest field, and the wells on it
    horizontal_permits()  RRC's horizontal drilling permits (DAF318): per API, the earliest permit's issue date,
                          permitted depth and field
    frac_jobs(path)       the FracFocus registry download (FracFocusCSV.zip): per Texas disclosure, its dates, base water,
                          proppant pounds (disclosed, else estimated from the percent of the job) and type, mesh sizes
                          and fluid system

NEVER KEPT, in memory or out. Operator names and numbers, lease names, well names and numbers, the survey's name in
WBNEWLOC (a grantee's name), the cementing company and the party a log was released to on a plugging record, the
operator, lease, well, application, surety and bond numbers on a 14(b)(2) or H-15 record, trade names, suppliers and the
FracFocus ingredient list. A lease or gas well number is read only to join a well bore to its production, and leaves
this module only as the join's key, never in a store.
"""
from __future__ import annotations

import csv
import gzip
import io
import re
import zipfile
from collections import Counter, defaultdict
from typing import Any, Iterator

OVER = {**{c: (str(i), 1) for i, c in enumerate("{ABCDEFGHI")}, **{c: (str(i), -1) for i, c in enumerate("}JKLMNOPQR")}}

# ---------------------------------------------------------------- Full Wellbore (wba091)


def _num(s: str):
    s = s.strip()
    return int(s) if s.isdigit() else None


def _date(s: str) -> str | None:
    s = s.strip()
    if len(s) != 8 or not s.isdigit() or s == "00000000":
        return None
    y, m, d = int(s[:4]), int(s[4:6]), int(s[6:8])
    if not (1900 <= y <= 2035 and 1 <= m <= 12):
        return None
    return f"{y:04d}-{m:02d}" + (f"-{d:02d}" if 1 <= d <= 31 else "")


def signed7(s: str) -> float | None:
    """S9(3)V9(7) with the sign over-punched in the last character: '031629901B' -> 31.6299012."""
    s = s.strip()
    if len(s) != 10 or not s[:9].isdigit():
        return None
    last = s[9]
    if last.isdigit():
        digit, sign = last, 1
    elif last in OVER:
        digit, sign = OVER[last]
    else:
        return None
    v = int(s[:9] + digit) / 1e7
    return sign * v if v else None


ELEV_REFS = ("GL", "DF", "KB", "RT", "GR")    # WB-ELEVATION-CODE: ground level, derrick floor, kelly bushing, rotary table, ground
PLUG_TYPES = "OGDS"                           # WB-PLUG-TYPE-WELL, the type of well at time of plugging: oil, gas, dry hole, service
EXT_STATUS = "ACDE"                           # WB14B2-EXT-STATUS-FLAG: approved, cancelled, denied, expired
# WB14B2-WELL-VIOLATIONS: one byte each from position 59, in the guide's order and under its names. A flag is set where
# its byte is not blank: the guide's letters for them differ between its layout and its text, and the positions do not.
EXT_FLAGS = ("MECH-INTEG-VIOL", "PLUG-ORDER-SF-HOLD", "POLLUTION-VIOL", "FIELD-OPS-HOLD", "H15-PROBLEM", "H15-NOT-FILED",
             "OPER-DELQ", "DISTRICT-HOLD-SFP", "DIST-SF-CLEAN-UP", "DIST-STATE-PLUG", "GOOD-FAITH-VIOL",
             "WELL-OTHER-VIOL", "W3C-SURF-EQP-VIOL", "W3X-VIOL")
# WB14B2-HB2259-W3X-OPTIONS: one byte each from position 80, kept with the byte the file gives ('R' is the guide's
# "rejected" for four of them)
EXT_OPTIONS = ("PUB-ENT", "10PCT", "BONDING", "H13-EOR", "AOP", "MIT", "ESCROW")
H15_STATUS = "ACDNPWUEX"                      # WB-H15-STATUS, in the guide's words under the wells store's meta
H15_TESTS = "FM"                              # WB-H15-TYPE-TEST-FLAG: fluid level test, mechanical integrity test


def _flag(ch: str, among: str) -> str | None:
    return ch if ch.strip(" \x00") and ch in among else None


def _month(s: str) -> str | None:
    return f"{s[:4]}-{s[4:]}" if len(s) == 6 and s.isdigit() and 1900 <= int(s[:4]) <= 2100 and 1 <= int(s[4:]) <= 12 else None


def _h15(r: str) -> dict:
    """One H-15 record: its status, the date that status was assigned, the test's date and type, and the month the
    next is due. The operator, lease, well and gas well numbers on it are never read."""
    h = {"status": _flag(r[10], H15_STATUS), "status_date": _date(r[107:115]), "test": _date(r[61:69]),
         "type": _flag(r[75], H15_TESTS), "next_due": _month(r[17:23])}
    return {k: v for k, v in h.items() if v}


def _size(inch: str, num_: str, den: str) -> float | None:
    i, n, d = _num(inch), _num(num_), _num(den)
    if not i:
        return None
    return round(i + (n / d if n and d else 0), 3)


def _well(w: dict) -> dict:
    """A well bore's record from its segments: the current completion is the latest filing with perforations, else the
    latest filing; casing strings are every filing's, each kept once, oldest first; formation tops are every
    filing's, each [name, depth] kept once where its latest filing gives it, oldest first, so a formation's last pair
    is the depth its newest filing gives (a pair an older filing gave and a newer one gives again sits with the newer;
    kept where it first came, as until 2026-11-17, a formation's last pair could be an older filing's)."""
    fl = [f for c in w["completions"] for f in c["filings"]]
    order = lambda f: (f.get("w2g1") or f.get("compl") or f.get("filed") or "")      # noqa: E731
    perf_f = [f for f in fl if f.get("perfs")]
    cur = max(perf_f, key=order) if perf_f else (max(fl, key=order) if fl else None)
    cas, seen = [], set()
    for f in sorted(fl, key=order):
        for c in f.get("casing", []):
            if (c[0], c[2]) not in seen:
                seen.add((c[0], c[2]))
                cas.append(c)
    at: dict = {}
    for i, f in enumerate(sorted(fl, key=order)):
        for j, (nm, dp) in enumerate(f.get("forms", [])):
            at[(nm, dp)] = (i, j)             # the latest place a filing gives the pair
    forms = [[nm, dp] for (nm, dp), _where in sorted(at.items(), key=lambda kv: kv[1])]
    rec = {k: w[k] for k in ("api", "orig_compl", "td", "plugged", "shut_in", "loc", "ext") if w.get(k) is not None}
    rec["keys"] = [c["key"] for c in w["completions"] if c.get("key")]
    dated: list[list] = []
    for f in sorted(fl, key=order):
        d = [f.get("w2g1"), f.get("compl"), f.get("drl_compl")]
        if any(d) and d not in dated:
            dated.append(d)
    if len(dated) > 1:                        # one filing's dates are the record's own, below
        rec["filings"] = dated
    for k in ("dir_survey", "w12"):
        if any(f.get(k) for f in fl):
            rec[k] = True
    ev = next((f for f in sorted(fl, key=order, reverse=True) if f.get("elev")), None)
    if ev:
        rec["elev"] = [ev["elev"], ev.get("elev_ref")]
    if w.get("plugs"):
        rec["plugs"] = sorted(w["plugs"], key=lambda p: p[0] or p[1] or "")
    if w.get("permits"):
        rec["permits"] = sorted(set(w["permits"]))
    hs = w.get("h15") or []
    if hs:                                    # the file gives the most current first
        tested = next((h for h in hs if h.get("test")), None)
        rec["h15"] = {"reports": len(hs), **({"current": hs[0]} if hs[0] else {}),
                      **({"last_test": tested} if tested and tested is not hs[0] else {})}
    if cur:
        for k in ("w2g1", "compl", "drl_compl", "plugback", "psa", "allocation"):
            if cur.get(k) not in (None, "", False):
                rec[k] = cur[k]
        p = cur.get("perfs") or []
        tops, bots = [a for a, _b, _o in p if a], [b for _a, b, _o in p if b]
        if tops and bots:
            rec["perf_top"], rec["perf_bottom"] = min(tops), max(bots)
            rec["perf_intervals"] = len(p)
        if cur.get("liners"):
            rec["liners"] = cur["liners"]
    if cas:
        rec["casing"] = cas
    if forms:
        rec["forms"] = forms
    return rec


def wellbores(path: str, counts: Counter):
    """Each well bore of the Full Wellbore file as a dict (see _well), in file order. The production keys under "keys"
    are an oil lease (O-district-lease) or a gas well id (G-district-id), held for the join and never written."""
    from build_protection_depths import records                           # noqa: PLC0415 — the file's own reader
    cur: dict[str, Any] | None = None
    comp: dict[str, Any] | None = None
    filing: dict[str, Any] | None = None
    for r in records(path, counts):
        t = r[:2]
        if t == "01":
            if cur is not None:
                yield _well(cur)
            cur = {"api": r[2:10], "orig_compl": _date(r[20:28]), "td": _num(r[28:33]) or None,
                   "plugged": r[90] == "Y" or None, "completions": []}
            sh = r[145:151]
            if sh.isdigit() and sh != "000000":
                cur["shut_in"] = f"{sh[:4]}-{sh[4:6]}"
            comp = filing = None
        elif cur is None:
            counts["segment_before_any_well"] += 1
        elif t == "02":
            code = r[2]
            key = f"O-{r[3:5]}-{r[5:10]}" if code == "O" else (f"G-{r[16:18]}-{r[3:9]}" if code == "G" else None)
            comp = {"key": key, "filings": []}
            cur["completions"].append(comp)
            filing = None
        elif t == "03":
            if comp is None:
                comp = {"key": None, "filings": []}
                cur["completions"].append(comp)
            filing = {"filed": _date(r[10:18]), "w2g1": _date(r[31:39]), "compl": _date(r[39:47]),
                      "drl_compl": _date(r[47:55]), "plugback": _num(r[55:60]) or None,
                      "psa": r[109] == "Y" or None, "allocation": r[110] == "Y" or None,
                      "dir_survey": r[30] == "Y" or None, "w12": r[29] == "Y" or None,
                      "elev": _num(r[85:89]) or None, "elev_ref": r[89:91] if r[89:91] in ELEV_REFS else None}
            comp["filings"].append(filing)
        elif t in ("06", "07", "08", "09"):
            if filing is None:
                counts["segment_without_filing_" + t] += 1
            elif t == "06":                   # casing: size (in), weight (lb/ft), depth set, multistage tool, sacks, hole, top of cement
                wt, wt10 = _num(r[11:14]), _num(r[14])
                filing.setdefault("casing", []).append([
                    _size(r[5:7], r[7:9], r[9:11]), round(wt + (wt10 or 0) / 10, 1) if wt else None,
                    _num(r[19:24]) or None, _num(r[24:29]) or None, _num(r[29:34]) or None,
                    _size(r[35:37], r[37:39], r[39:41]), r[42:49].strip() or None])
            elif t == "07":
                filing.setdefault("perfs", []).append([_num(r[5:10]) or None, _num(r[10:15]) or None, r[15:17].strip() or None])
            elif t == "08":
                filing.setdefault("liners", []).append([_size(r[5:7], r[7:9], r[9:11]), _num(r[11:16]) or None,
                                                         _num(r[16:21]) or None, _num(r[21:26]) or None])
            elif t == "09":
                nm = " ".join(r[5:37].split())
                if nm:
                    filing.setdefault("forms", []).append([nm, _num(r[37:42]) or None])
        elif t == "14":                       # a plugging record: the date plugged as the W-3 reports it, the date the W-3
            p = [_date(r[10:18]), _date(r[2:10]), _flag(r[199], PLUG_TYPES)]         # reached RRC, the type of well then
            if any(p):
                cur.setdefault("plugs", []).append(p)
        elif t == "20":
            n = _num(r[2:8])
            if n:
                cur.setdefault("permits", []).append(n)
        elif t == "22":                       # the Rule 14(b)(2) extension on file for the bore (the segment does not recur)
            ext = {"status": _flag(r[24], EXT_STATUS), "approved": _date(r[26:34]), "expires": _date(r[34:42]),
                   "denied": _date(r[42:50]),
                   "flags": [n for n, ch in zip(EXT_FLAGS, r[58:72]) if ch.strip(" \x00")],
                   "options": {n: ch for n, ch in zip(EXT_OPTIONS, r[79:86]) if ch.strip(" \x00")}}
            cur["ext"] = {k: v for k, v in ext.items() if v}
        elif t == "23":
            cur.setdefault("h15", []).append(_h15(r))
        elif t == "13":                       # WGS84, the sign over-punched; the survey name (cols 12-66) is never read
            lat, lon = signed7(r[132:142]), signed7(r[142:152])
            if lat and lon:
                cur["loc"] = [round(lat, 7), round(-abs(lon), 7)]
    if cur is not None:
        yield _well(cur)


# ---------------------------------------------------------------- Production Data Query dump

LC = "OG_LEASE_CYCLE_DATA_TABLE.dsv"
WC = "OG_WELL_COMPLETION_DATA_TABLE.dsv"
FD = "OG_FIELD_DW_DATA_TABLE.dsv"


def _lines(z: zipfile.ZipFile, member: str) -> Iterator[Any]:
    """The member's header split into its names, then its lines as they stand."""
    raw: Any                                  # a zip member's stream, which BufferedReader reads as a raw one
    with z.open(member) as raw:
        fh = io.TextIOWrapper(io.BufferedReader(raw, 1 << 22), encoding="latin-1", newline="")
        yield fh.readline().rstrip("\r\n").split("}")
        yield from fh


def lease_key(code: str, dist: str, lease: str) -> str | None:
    """The join key, six-digit for both oil leases and gas well ids (the Full Wellbore file writes an oil lease in five)."""
    lease = lease.strip()
    return f"{code}-{dist}-{int(lease):06d}" if lease.isdigit() else None


def norm(key: str) -> str:
    c, d, n = key.split("-")
    return f"{c}-{d}-{int(n):06d}" if n.isdigit() else key


def _months(a: str, b: str) -> int:
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[4:]) - int(a[4:])


def leases(path: str, log=print, windows_of=None) -> tuple[dict, dict]:
    """({lease key: production}, meta). Two passes over OG_LEASE_CYCLE (the windows count from each lease's first month
    with production), then OG_WELL_COMPLETION for the wells on each lease and OG_FIELD_DW for field names. Volumes are
    [oil bbl, gas mcf, condensate bbl, casinghead gas mcf]; Texas reports no water on these reports.

    A month is summed only where the table flags its report as filed (PROD_REPORT_FILED_FLAG "Y"). A month not filed is
    not a zero, and a figure the table holds for one is left out and counted (meta "months_not_filed_with_a_figure"),
    as the production store's reader leaves it out of every sum. "y12" is [months filed, months with production]
    among the lease's first twelve, counted up to the dump's latest month: a first year on file as a year is [12, 12]
    or near it, and a reader says the months where they are fewer.

    `windows_of`, given {lease key: the wells the completion table puts on it}, returns {lease key: (API, from, gone)}:
    the bore whose own a lease's months are from a month on, and its own first month gone or None
    (build_oil_production.sole_window, "YYYY-MM"). A window is kept where it falls after the lease's first month with
    production and not after its last, and the bore is not gone by that last month; the lease's record then holds
    "own_from": {"bore", "from", "cum", "months" [filed, with production], "last12" [oil+condensate, gas+casinghead] of
    those of the last twelve}."""
    z = zipfile.ZipFile(path)
    first, last, field, nrows = {}, {}, {}, 0
    it = _lines(z, LC)
    hdr = next(it)
    ix = {h: i for i, h in enumerate(hdr)}
    io_, ig, ic, ih = ix["LEASE_OIL_PROD_VOL"], ix["LEASE_GAS_PROD_VOL"], ix["LEASE_COND_PROD_VOL"], ix["LEASE_CSGD_PROD_VOL"]
    iym, ifl, ifd = ix["CYCLE_YEAR_MONTH"], ix["FIELD_NO"], ix["PROD_REPORT_FILED_FLAG"]
    cut = max(io_, ig, ic, ih, iym, ifl, ifd) + 1                # nothing past the volumes is split out: no names
    unfiled = 0

    def vol(f, i):
        s = f[i]
        return int(s) if s and s.lstrip("-").isdigit() else 0

    for line in it:
        f = line.split("}", cut)
        nrows += 1
        k = lease_key(f[0], f[1], f[2])
        if k is None:
            continue
        ym = f[iym]
        if vol(f, io_) or vol(f, ig) or vol(f, ic) or vol(f, ih):
            if f[ifd].strip() != "Y":
                unfiled += 1                                     # a figure for a month not flagged filed: never summed
            else:
                if k not in first or ym < first[k]:
                    first[k] = ym
                if k not in last or ym > last[k]:
                    last[k] = ym
        fl = f[ifl].strip()
        if fl and (k not in field or ym >= field[k][0]):
            field[k] = (ym, fl)
    latest = max(last.values()) if last else None
    log(f"  production: {nrows:,} monthly rows, {len(first):,} leases with production, latest month {latest}")
    l12 = None
    if latest:
        y, m = int(latest[:4]), int(latest[4:]) - 11
        while m <= 0:
            m, y = m + 12, y - 1
        l12 = f"{y:04d}{m:02d}"
    wells = defaultdict(set)
    it = _lines(z, WC)
    ix = {h: i for i, h in enumerate(next(it))}
    for line in it:
        f = line.rstrip("\r\n").split("}")
        k = lease_key(f[ix["OIL_GAS_CODE"]], f[ix["DISTRICT_NO"]], f[ix["LEASE_NO"]])
        cc, un = f[ix["API_COUNTY_CODE"]].strip(), f[ix["API_UNIQUE_NO"]].strip()
        if k and cc.isdigit() and un.isdigit():
            wells[k].add(f"{int(cc):03d}{int(un):05d}")
    win: dict = {}
    for k, (bore, f0, g0) in ((windows_of(wells) if windows_of else {}) or {}).items():
        f0, g0 = f0.replace("-", ""), (g0 or "").replace("-", "")
        if k in first and first[k] < f0 <= last[k] and not (g0 and g0 <= last[k]):
            win[k] = (bore, f0)
    own: dict = defaultdict(lambda: [0] * 8)
    agg: dict = defaultdict(lambda: [0] * 23)
    it = _lines(z, LC)
    next(it)
    for line in it:
        f = line.split("}", cut)
        k = lease_key(f[0], f[1], f[2])
        if k is None or k not in first or f[ifd].strip() != "Y":
            continue                                             # a month not flagged filed is never summed
        ym = f[iym]
        if latest and ym > latest:
            continue                                             # the cycle's coming months, not reports
        age = _months(first[k], ym)
        a = agg[k]
        if 0 <= age < 12:
            a[21] += 1                                           # a month of the first twelve that is filed
        w = win.get(k)
        mine = w is not None and w[1] <= ym
        if mine:
            own[k][4] += 1                                       # a month of the bore's own that is filed
        o, g, c, h = vol(f, io_), vol(f, ig), vol(f, ic), vol(f, ih)
        if not (o or g or c or h):
            continue
        if 0 <= age < 12:
            a[22] += 1                                           # and one of them with production
        a[0] += o; a[1] += g; a[2] += c; a[3] += h                          # noqa: E702
        for base, lim in ((4, 6), (8, 12), (12, 24)):
            if 0 <= age < lim:
                a[base] += o; a[base + 1] += g; a[base + 2] += c; a[base + 3] += h      # noqa: E702
        if o + c > a[16]:
            a[16], a[17] = o + c, int(ym)
        a[18] += 1
        if l12 and ym >= l12:
            a[19] += o + c; a[20] += g + h                                  # noqa: E702
        if mine:
            b = own[k]
            b[0] += o; b[1] += g; b[2] += c; b[3] += h; b[5] += 1          # noqa: E702
            if l12 and ym >= l12:
                b[6] += o + c; b[7] += g + h                                # noqa: E702
    names = {}
    it = _lines(z, FD)
    ix = {h: i for i, h in enumerate(next(it))}
    for line in it:
        f = line.rstrip("\r\n").split("}")
        names[f[ix["FIELD_NO"]].strip()] = " ".join(f[ix["FIELD_NAME"]].split())
    out = {}
    for k in set(first) | set(wells):
        rec: dict[str, Any] = {"wells": sorted(wells.get(k, ()))}
        if k in first:
            rec["first"], rec["last"] = f"{first[k][:4]}-{first[k][4:]}", f"{last[k][:4]}-{last[k][4:]}"
        a = agg.get(k)
        if a:
            rec.update(cum=a[0:4], m6=a[4:8], m12=a[8:12], m24=a[12:16], months=a[18], last12=a[19:21], y12=a[21:23],
                       peak=[a[16], f"{str(a[17])[:4]}-{str(a[17])[4:]}" if a[17] else None])
        if k in field:
            rec["field"] = names.get(field[k][1]) or None
        if k in own:
            bore, f0 = win[k]
            rec["own_from"] = {"bore": bore, "from": f"{f0[:4]}-{f0[4:]}", "cum": own[k][0:4], "months": own[k][4:6],
                               "last12": own[k][6:8]}
        out[k] = rec
    earliest = min(first.values()) if first else None
    meta = {"rows_read": nrows, "first_month": earliest and f"{earliest[:4]}-{earliest[4:]}",
            "latest_month": latest and f"{latest[:4]}-{latest[4:]}",
            "last12_from": l12 and f"{l12[:4]}-{l12[4:]}", "leases": len(out), "producing_leases": len(first),
            "months_not_filed_with_a_figure": unfiled}
    return out, meta


# ---------------------------------------------------------------- horizontal drilling permits (DAF318)


def horizontal_permits(path: str) -> dict:
    """API (8 digits) -> (earliest permit issue date, permitted total depth, field) from DAF318's 360-byte records."""
    out: dict = {}
    with open(path, "rb") as fh:
        for raw in fh:
            r = raw.decode("latin-1").rstrip("\r\n").ljust(360)
            cc, un = r[24:27], r[27:32]
            if not (cc.isdigit() and un.isdigit()) or int(un) == 0:
                continue
            api = cc + un
            d = r[102:110]
            issued = f"{d[:4]}-{d[4:6]}-{d[6:8]}" if d.isdigit() and d != "00000000" else None
            td = int(r[110:115]) if r[110:115].isdigit() else None
            fld = " ".join((r[232:264].strip() or r[200:232].strip()).split()) or None
            prev = out.get(api)
            if prev is None or (issued and (prev[0] is None or issued < prev[0])):
                out[api] = (issued, td or None, fld)
    return out


# ---------------------------------------------------------------- FracFocus

WATER_LB_PER_GAL = 8.33
SAND_CAS = {"14808-60-7", "7631-86-9", "14464-46-1", "15468-32-3"}          # quartz, silica, cristobalite, tridymite
CERAMIC_CAS = {"1344-28-1", "66402-68-4", "1302-93-8", "12068-56-0", "1302-74-5", "65997-17-3"}
RESIN_WORDS = ("resin", "phenol", "curable", "rcs", "coated")
MESH = re.compile(r"\b(\d{2,3})\s*/\s*(\d{2,3})\b|\b(\d{2,3})\s*(?:-\s*)?mesh\b", re.I)


def _f(s):
    try:
        v = float(str(s).replace(",", "").strip())
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def _mdy(s: str | None) -> str | None:
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", s or "")
    return f"{int(m.group(3)):04d}-{int(m.group(1)):02d}-{int(m.group(2)):02d}" if m else None


def _design(job: dict, rows: list) -> dict:
    """One disclosure's design from its ingredient rows: proppant pounds and type, mesh, fluid system, acid."""
    water_pct, prop, fr, gel, acid = 0.0, [], False, False, False
    for purpose, trade, ing, cas, pct, mass, hi in rows:
        if cas == "7732-18-5" and ("carrier" in purpose or "base" in purpose or "water" in trade):
            water_pct = max(water_pct, pct or 0)
        if "proppant" in purpose or "propping" in purpose or ((cas in SAND_CAS or cas in CERAMIC_CAS) and (
                "sand" in purpose or "sand" in trade or "proppant" in trade or "mesh" in trade)):
            prop.append((trade, ing, cas, pct, mass, hi))
        if "friction reduc" in purpose:
            fr = True
        if ("gelling" in purpose or "gellant" in purpose or "gel agent" in purpose or "crosslink" in purpose
                or "viscosifier" in purpose) and "breaker" not in purpose:
            gel = True
        if "acid" in purpose and "non-acid" not in purpose:
            acid = True
    rec = {k: v for k, v in job.items() if v not in (None, "")}
    if prop:
        main: dict = {}                     # each product is typed by its main ingredient, so a sand's trace alumina is not ceramic
        for trade, ing, cas, pct, mass, hi in prop:
            if trade not in main or (hi or 0) > (main[trade][3] or 0):
                main[trade] = (ing, cas, pct, hi)
        types, meshes = set(), set()
        for trade, (ing, cas, _pct, _hi) in main.items():
            if cas in CERAMIC_CAS or "ceramic" in trade or "ceramic" in ing or "bauxite" in trade or "bauxite" in ing:
                types.add("ceramic")
            elif cas in SAND_CAS or "sand" in trade or "silica" in ing or "quartz" in ing:
                types.add("sand")
            for m in MESH.finditer(trade):
                meshes.add(f"{m.group(1)}/{m.group(2)}" if m.group(1) else m.group(3))
        for trade, ing, cas, _pct, _mass, hi in prop:
            if any(w in trade for w in RESIN_WORDS) or ("resin" in ing and (hi or 0) >= 1) or (cas == "9003-35-4" and (hi or 0) >= 1):
                types.add("resin-coated")
        rec["proppant_types"] = sorted(types) or ["unknown"]
        if meshes:
            rec["mesh"] = sorted(meshes)
        by_trade: dict = defaultdict(float)  # one trade name's components counted once, at its largest percent
        for trade, _ing, _cas, pct, _mass, _hi in prop:
            by_trade[trade] = max(by_trade[trade], pct or 0)
        prop_pct = sum(by_trade.values())
        if all(p[4] and p[4] > 0 for p in prop):
            by_mass: dict = defaultdict(float)
            for trade, _ing, _cas, _pct, mass, _hi in prop:
                by_mass[trade] = max(by_mass[trade], mass)
            rec["proppant_lb"], rec["proppant_method"] = round(sum(by_mass.values())), "disclosed"
        elif rec.get("water_gal") and 50 <= water_pct <= 100 and 0.5 <= prop_pct <= 60:
            rec["proppant_lb"] = round(rec["water_gal"] * WATER_LB_PER_GAL / (water_pct / 100) * prop_pct / 100)
            rec["proppant_method"] = "estimated"
    rec["fluid"] = "gel or hybrid" if gel else ("slickwater" if fr else "unknown")
    if acid:
        rec["acid"] = True
    return rec


def frac_jobs(path: str, counts: Counter) -> dict:
    """{API (8 digits): [design, ...]} for the Texas disclosures of the FracFocus registry download, oldest first."""
    z = zipfile.ZipFile(path)
    jobs, rows = {}, defaultdict(list)
    for name in sorted(n for n in z.namelist() if n.lower().startswith("fracfocusregistry")):
        with z.open(name) as raw:
            for row in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace")):
                api = re.sub(r"\D", "", row.get("APINumber") or "")
                if not api.startswith("42") or len(api) < 10:
                    continue
                counts["frac_rows"] += 1
                did = row["DisclosureId"]
                if did not in jobs:
                    jobs[did] = {"api": api[2:10], "start": _mdy(row.get("JobStartDate")), "end": _mdy(row.get("JobEndDate")),
                                 "tvd": _f(row.get("TVD")), "water_gal": _f(row.get("TotalBaseWaterVolume"))}
                rows[did].append(((row.get("Purpose") or "").lower(), (row.get("TradeName") or "").lower(),
                                  (row.get("IngredientName") or "").lower(), (row.get("CASNumber") or "").strip(),
                                  _f(row.get("PercentHFJob")), _f(row.get("MassIngredient")), _f(row.get("PercentHighAdditive"))))
    by_api: dict = defaultdict(list)
    for did, j in jobs.items():
        d = _design(j, rows[did])
        api = d.pop("api")
        by_api[api].append(d)
        counts["frac_disclosures"] += 1
        counts["frac_proppant_" + d.get("proppant_method", "unknown")] += 1
    for v in by_api.values():
        v.sort(key=lambda d: d.get("end") or d.get("start") or "")
    return dict(by_api)
