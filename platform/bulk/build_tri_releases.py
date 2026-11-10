#!/usr/bin/env python3
"""
build_tri_releases — the Texas facilities that reported to EPA's Toxics Release Inventory (TRI) releasing a listed
chemical to water or injecting one underground, in every reporting year EPA publishes:

    python3 platform/bulk/build_tri_releases.py

    data/water/tri_releases.json   one record per facility that reported either in any year: EPA's TRI facility id
                                   and FRS id, the facility's name, county, sector and point as its newest report gives
                                   them, its pounds to water and underground by year and kind of well, the chemicals of
                                   its newest year of each, and the water bodies its newest releases to water entered

WHAT TRI IS. In EPA's words (Factors to Consider When Using TRI Data, revised 2025), TRI "contains data on certain toxic
chemicals that are manufactured, processed, otherwise used, and/or managed at thousands of facilities". A facility
reports when it is in a covered industry sector or federal, has 10 or more full-time employee equivalents, and passes a
chemical's threshold; "If a facility does not meet all three of these criteria, it is not required to file a TRI
reporting form." The quantities are the facility's own: "the data facilities submit are usually annual estimates and
do not reflect the duration or frequency of releases". Form R section 5.3, surface water discharges, "Includes
discharges to streams, rivers, lakes, oceans and other bodies of water", and "Facilities must identify the name of each
water body into which the TRI chemical is being discharged" (EPA's Common TRI Terms). Section 5.4 is underground
injection on site, in one total from 1987 through 1995 and, from 1996, split into Class I wells and Class II-V wells
(the basic files' guide).

WHAT IS READ. EPA's TRI Basic Data Files for Texas, one per reporting year the files' page lists
(data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/<year>_TX/csv). The files arrive chunked with no stated
length, so each year's rows are held to Envirofacts' own count of Texas reporting forms for the year (netrule.counted).
Each row is projected as it arrives to the fields in KEEP: the street address, city, ZIP and parent companies are never
kept, and nothing raw is written. The page's "Includes reporting forms processed as of" date is read and kept. The
water bodies come from Envirofacts' TRI_WATER_STREAM table by document control number, read alone: never joined to the
facility or form tables, whose rows carry the names, telephone numbers and e-mail addresses of a facility's contacts
and certifying official.

THE ZEROES. The basic files put a zero wherever a form gave "NA", left a quantity blank, or was a Form A, which reports
no quantities at all (the basic files' guide). So a zero is never read as a reported zero: a facility is held only for
a positive quantity on a Form R, and a Form A is counted, not read.

THE UNITS. "Quantities of dioxin and dioxin-like compounds are reported in grams, while all other chemicals are
reported in pounds" (the files' page): grams are kept apart and never added to pounds.

STOPS THE BUILD. A header without a KEEP field; a year whose rows are not Envirofacts' count; a form type other than R
or A, a unit other than Pounds or Grams, grams for any chemical but dioxin, a quantity on a Form A, a quantity that is
negative or not a number; a TRI facility id not in EPA's form; a year the page lists that the download does not serve;
fewer than MIN facilities; a 403 or 407, never retried.
"""
from __future__ import annotations

import csv
import datetime as _dt
import html
import io
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from typing import cast

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import countyplace                                                 # noqa: E402
from netrule import Refused, counted, retry                        # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "tri_releases.json")
PAGE_URL = "https://www.epa.gov/toxics-release-inventory-tri-program/tri-basic-data-files-calendar-years-1987-present"
FILE_URL = "https://data.epa.gov/efservice/downloads/tri/mv_tri_basic_download/{year}_TX/csv"
COUNT_URL = ("https://data.epa.gov/efservice/TRI_FACILITY/STATE_ABBR/TX/TRI_REPORTING_FORM/REPORTING_YEAR/{year}/"
             "COUNT/JSON")
STREAM_URL = "https://data.epa.gov/dmapservice/tri.tri_water_stream/doc_ctrl_num/in/{docs}/json"
FIRST = 1987
SPLIT = 1996          # the year section 5.4 was split into Class I and Class II-V wells
KEEP = ("YEAR", "TRIFD", "FRS ID", "FACILITY NAME", "COUNTY", "ST", "LATITUDE", "LONGITUDE", "FEDERAL FACILITY",
        "INDUSTRY SECTOR", "DOC_CTRL_NUM", "CHEMICAL", "CLASSIFICATION", "CARCINOGEN", "PBT", "PFAS", "FORM TYPE",
        "UNIT OF MEASURE", "5.3 - WATER", "5.4 - UNDERGROUND", "5.4.1 - UNDERGROUND CL I", "5.4.2 - UNDERGROUND C II-V")
NEVER = ("STREET ADDRESS", "CITY", "ZIP", "PARENT CO NAME", "PARENT CO DB NUM", "STANDARD PARENT CO NAME",
         "FOREIGN PARENT CO NAME", "FOREIGN PARENT CO DB NUM", "STANDARD FOREIGN PARENT CO NAME")
KINDS = (("water", "5.3 - WATER"), ("underground", "5.4 - UNDERGROUND"), ("class_i", "5.4.1 - UNDERGROUND CL I"),
         ("class_ii_v", "5.4.2 - UNDERGROUND C II-V"))
UNITS = {"Pounds": "lb", "Grams": "g"}
FORMS = ("R", "A")
DIOXIN = "Dioxin"
MIN = 1000
TOP = 3                # chemicals kept per kind for the newest year
BATCH = 100            # document numbers per receiving-water query
UA = "Mozilla/5.0 (ACRE AI; water layers)"
_CA = "/root/.ccr/ca-bundle.crt"
_ID = re.compile(r"^[0-9]{4}[0-9W][0-9A-Z]{10}$")
_DOC = re.compile(r"^[0-9]{13}$")
_YEAR = re.compile(r'<select[^>]*id="select_year"[^>]*>(.*?)</select>', re.S)
_OPTION = re.compile(r'<option value="(\d{4})">')
_ASOF = re.compile(r"processed as of:\s*(?:<[^>]+>\s*)*([A-Z][a-z]+ \d{1,2}, \d{4})")
ESTIMATES = ("the data facilities submit are usually annual estimates and do not reflect the duration or frequency of "
             "releases")


def _ctx():
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get(url: str, *, absent_ok: bool = False) -> bytes | None:
    """One answer under the network rule: a 403 or 407 is refused at once, never retried; a body with a stated length
    must be that length. A 404 is None where absent_ok, raised otherwise."""
    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=300, context=_ctx()) as resp:
                body = resp.read()
                n = resp.headers.get("Content-Length")
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise Refused(f"{url}: refused ({e.code}), not retried") from e
            if e.code == 404 and absent_ok:
                return None
            raise
        if n is not None and int(n) != len(body):
            raise ValueError(f"{len(body):,} bytes against a stated {int(n):,}")
        return body
    return retry(once, url)


def page() -> dict:
    """The years the basic files' page lists and the date its files' forms are processed to."""
    t = (_get(PAGE_URL) or b"").decode("utf-8", "replace")
    sel = _YEAR.search(t)
    years = sorted({int(y) for y in _OPTION.findall(sel.group(1))}) if sel else []
    m = _ASOF.search(t)
    if not years or not m:
        raise RuntimeError("the TRI basic data files page no longer lists its years or its processed-as-of date; "
                           "nothing is written")
    asof = _dt.datetime.strptime(m.group(1), "%B %d, %Y").date().isoformat()
    if years[0] != FIRST or years != list(range(FIRST, years[-1] + 1)):
        raise RuntimeError(f"the page lists the years {years[0]}–{years[-1]} with gaps or a new first year; nothing is "
                           "written")
    return {"years": years, "processed_as_of": asof}


def _name(h: str) -> str:
    return re.sub(r"^\d+\.\s*", "", h).strip()


def _q(v: str, what: str) -> float:
    try:
        q = float(v)
    except (TypeError, ValueError):
        raise RuntimeError(f"{what}: a quantity {v!r} that is not a number; nothing is written") from None
    if q < 0 or q != q:
        raise RuntimeError(f"{what}: a quantity {v!r}; nothing is written")
    return q


def year_rows(year: int) -> list[dict]:
    """One year's Texas forms, projected to KEEP as they arrive and held to Envirofacts' count of them."""
    body = _get(FILE_URL.format(year=year), absent_ok=True)
    if body is None:
        raise RuntimeError(f"the page lists {year} but the download serves no Texas file for it; nothing is written")
    rd = csv.reader(io.StringIO(body.decode("utf-8-sig")))
    head = [_name(h) for h in next(rd)]
    missing = [k for k in KEEP if k not in head]
    if missing:
        raise RuntimeError(f"{year}: the basic file has no {', '.join(missing)}; nothing is written")
    idx = [(k, head.index(k)) for k in KEEP]
    rows = [{k: (r[i].strip() if i < len(r) else "") for k, i in idx} for r in rd if r]
    del body
    n = json.loads(cast(bytes, _get(COUNT_URL.format(year=year))).decode("utf-8"))[0]["TOTALQUERYRESULTS"]   # None only where absent_ok
    counted(len(rows), int(n), f"TRI {year}, Texas")
    return rows


def _flags(r: dict) -> str:
    """C for a chemical the file flags as an OSHA carcinogen, P a PBT chemical, F a PFAS."""
    return "".join(c for c, k in (("C", "CARCINOGEN"), ("P", "PBT"), ("F", "PFAS")) if r.get(k) == "YES")


def _chem(s: str) -> str:
    return " ".join(str(s or "").split())


def _num(v):
    try:
        return round(float(v), 6)
    except (TypeError, ValueError):
        return None


def read_years(years: list[int], log=print) -> tuple[dict, dict, dict]:
    """(facilities, forms per year, Form A per year): each facility that reported a positive quantity to water or
    underground on a Form R in any year, with its quantities by year, kind and unit and its chemicals by year and kind."""
    fac: dict[str, dict] = {}
    forms, form_a = {}, {}
    for y in years:
        rows = year_rows(y)
        forms[y], form_a[y] = len(rows), 0
        for r in rows:
            what = f"TRI {y}, {r['TRIFD']}"
            if not _ID.match(r["TRIFD"]):
                raise RuntimeError(f"{what}: a TRI facility id not in EPA's form; nothing is written")
            ft, unit = r["FORM TYPE"], r["UNIT OF MEASURE"]
            if ft not in FORMS:
                raise RuntimeError(f"{what}: form type {ft!r}; nothing is written")
            if unit not in UNITS:
                raise RuntimeError(f"{what}: unit {unit!r}; nothing is written")
            if unit == "Grams" and r["CLASSIFICATION"] != DIOXIN:
                raise RuntimeError(f"{what}: grams for {r['CHEMICAL']!r}, which is not dioxin; nothing is written")
            q = {k: _q(r[col], what) for k, col in KINDS}
            # the facility as its newest report of either form gives it (the years arrive oldest first)
            f = fac.setdefault(r["TRIFD"], {"q": {}, "chems": {}, "docs": {}})
            f.update({"frs": r["FRS ID"] or None, "name": " ".join(r["FACILITY NAME"].split()) or None,
                      "county": " ".join(r["COUNTY"].split()).title() or None, "sector": r["INDUSTRY SECTOR"] or None,
                      "federal": r["FEDERAL FACILITY"] == "YES"})
            la, lo = _num(r["LATITUDE"]), _num(r["LONGITUDE"])
            if la and lo:
                f["lat"], f["lon"] = la, lo
            if ft == "A":
                form_a[y] += 1
                if any(q.values()):
                    raise RuntimeError(f"{what}: a Form A with a quantity; nothing is written")
                continue
            u = UNITS[unit]
            for k, v in q.items():
                if v <= 0:
                    continue
                yk = f["q"].setdefault(str(y), {})
                yk[f"{k}_{u}"] = yk.get(f"{k}_{u}", 0.0) + v
                cs = f["chems"].setdefault(str(y), {}).setdefault(f"{k}_{u}", {})
                name = _chem(r["CHEMICAL"])
                c = cs.setdefault(name, [0.0, _flags(r)])
                c[0] += v
                if k == "water" and _DOC.match(r["DOC_CTRL_NUM"]):
                    f["docs"].setdefault(str(y), []).append((v if u == "lb" else 0.0, r["DOC_CTRL_NUM"]))
        log(f"  {y}: {len(rows):,} forms ({form_a[y]:,} Form A), {len(fac):,} facilities so far")
    return {t: f for t, f in fac.items() if f["q"]}, forms, form_a


def streams(docs: list[str], log=print) -> dict[str, list[str]]:
    """doc number -> the water bodies its form names, in the form's own order, from TRI_WATER_STREAM read alone."""
    out: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for i in range(0, len(docs), BATCH):
        part = docs[i:i + BATCH]
        url = STREAM_URL.format(docs=",".join(part))
        rows = json.loads(cast(bytes, _get(url)).decode("utf-8"))
        if not isinstance(rows, list):
            raise RuntimeError(f"Envirofacts answered the receiving-water query with {str(rows)[:200]}; nothing is "
                               "written")
        for r in rows:
            if set(r) - {"doc_ctrl_num", "water_sequence_num", "stream_name", "storm_water_na", "storm_water_percent",
                         "reach_code"}:
                raise RuntimeError("Envirofacts' TRI_WATER_STREAM answered with fields it did not have on 2026-11-07; "
                                   "nothing is written")
            name = " ".join(str(r.get("stream_name") or "").split())
            if name and name.upper() not in ("NA", "N/A", "NONE"):
                try:
                    seq = int(r.get("water_sequence_num") or 0)
                except ValueError:
                    seq = 0
                out[str(r.get("doc_ctrl_num"))].append((seq, name))
        if (i // BATCH) % 10 == 9:
            log(f"  receiving waters: {min(i + BATCH, len(docs)):,} of {len(docs):,} forms asked")
    return {d: [n for _s, n in sorted(v)] for d, v in out.items()}


def _round(v: float) -> float:
    return round(v, 3)


def record(t: str, f: dict, waters: dict[str, list[str]], off) -> dict:
    """The stored record: the newest report's identity and point, quantities by year and kind, the newest year's
    chemicals of each kind (TOP, largest first), and the water bodies of the newest year's releases to water."""
    q = {y: {k: _round(v) for k, v in sorted(d.items())} for y, d in sorted(f["q"].items(), key=lambda kv: int(kv[0]))}
    top: dict[str, dict] = {}
    for ku in sorted({ku for d in f["q"].values() for ku in d}):
        y = max((yy for yy, d in f["q"].items() if ku in d), key=int)
        cs = sorted(f["chems"][y][ku].items(), key=lambda kv: (-kv[1][0], kv[0]))
        top[ku] = {"year": int(y), "chems": [[n, _round(v), fl] for n, (v, fl) in cs[:TOP]], "of": len(cs)}
    rec = {"id": t, "frs": f.get("frs"), "name": f.get("name"), "county": f.get("county"), "sector": f.get("sector"),
           "federal": f.get("federal") or False, "lat": f.get("lat"), "lon": f.get("lon"), "q": q, "top": top}
    wy = max((y for y, d in f["q"].items() if "water_lb" in d or "water_g" in d), key=int, default=None)
    if wy is not None:
        names: list[str] = []
        for _v, d in sorted(f["docs"].get(wy, []), key=lambda t: -t[0]):
            for n in waters.get(d, []):
                if n not in names:
                    names.append(n)
        rec["waters"] = {"year": int(wy), "names": names}
    rec["off_county_mi"] = (off(rec["county"], rec["lat"], rec["lon"])
                            if rec["lat"] is not None and rec["lon"] is not None and rec["county"] else None)
    if rec["off_county_mi"] is not None:
        rec["off_county_mi"] = round(rec["off_county_mi"], 2)
    return rec


def build(log=print) -> dict:
    pg = page()
    years = pg["years"]
    log(f"EPA's TRI basic data files, Texas, {years[0]}–{years[-1]}, forms processed as of {pg['processed_as_of']}")
    fac, forms, form_a = read_years(years, log)
    if len(fac) < MIN:
        raise RuntimeError(f"{len(fac):,} Texas facilities reported a release to water or underground, fewer than {MIN}; "
                           "nothing is written")
    docs = sorted({d for f in fac.values()
                   for y in [max((y for y, dd in f["q"].items() if "water_lb" in dd or "water_g" in dd), key=int,
                                 default=None)] if y
                   for _v, d in f["docs"].get(y, [])})
    log(f"receiving waters: {len(docs):,} forms, each facility's newest year of releases to water")
    waters = streams(docs, log)
    off = countyplace.miles_outside()
    recs = sorted((record(t, f, waters, off) for t, f in fac.items()), key=lambda r: r["id"])
    newest = years[-1]
    kinds = {k: sum(1 for r in recs if any(f"{k}_lb" in d or f"{k}_g" in d for d in r["q"].values()))
             for k, _c in KINDS}
    in_newest = {k: sum(1 for r in recs if any(ku.startswith(k + "_") for ku in r["q"].get(str(newest), {})))
                 for k, _c in KINDS}
    unplaced = sum(1 for r in recs if r["off_county_mi"] is None or r["off_county_mi"] > countyplace.CONFLICT_MI)
    meta = {
        "source": f"U.S. EPA, Toxics Release Inventory basic data files, Texas, reporting years {years[0]}–{newest}",
        "page": PAGE_URL,
        "files": FILE_URL.format(year="<year>"),
        "receiving_waters": "Envirofacts TRI_WATER_STREAM, read alone by document control number",
        "processed_as_of": pg["processed_as_of"],
        "retrieved": _dt.date.today().isoformat(),
        "years": [years[0], newest],
        "forms": {str(y): n for y, n in forms.items()},
        "form_a": sum(form_a.values()),
        "facilities": len(recs),
        "by_kind": kinds,
        "in_newest_year": in_newest,
        "unplaced": unplaced,
        "waters": {"forms_asked": len(docs), "forms_naming_a_water_body": sum(1 for d in docs if waters.get(d)),
                   "facilities_with_one": sum(1 for r in recs if (r.get("waters") or {}).get("names"))},
        "estimates": ESTIMATES,
        "units": "pounds, except dioxin and dioxin-like compounds in grams (the _g quantities), never added together",
        "kinds": {"water": "5.3, surface water discharges", "underground": "5.4, underground injection on site, "
                  f"1987–{SPLIT - 1}, before the split by class", "class_i": "5.4.1, Class I wells",
                  "class_ii_v": "5.4.2, Class II-V wells"},
        "flags": {"C": "an OSHA carcinogen (CARCINOGEN)", "P": "a PBT chemical (PBT)", "F": "a PFAS (PFAS)"},
        "never_kept": list(NEVER),
    }
    return {"meta": meta, "facilities": recs}


def main() -> int:
    d = build()
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, separators=(",", ":"), ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, OUT)
    m = d["meta"]
    print(f"wrote {OUT}: {m['facilities']:,} facilities, {m['by_kind']}, {m['unplaced']:,} with no usable point; "
          f"receiving waters for {m['waters']['facilities_with_one']:,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
