#!/usr/bin/env python3
"""TWDB's BRACS GIS point datasets (October 2026 release) → data/water/bracs_geology.json:
the aquifer geology under a location — formation tops and bottoms, lithologic
intervals, salinity interpreted from geophysical logs, and measured chemistry —
each kept as the different kind of evidence it is.

    python3 platform/bulk/build_bracs_gis.py --fetch      # download the six zips
    python3 platform/bulk/build_bracs_gis.py              # build from what is held

WHAT THIS ADDS OVER data/water/bracs.json. That store was read from the BRACS
Microsoft Access release of 2025-01-27 and carries 8,269 wells with a salinity
record. TWDB also publishes the database as six GIS point datasets, updated
quarterly, and the release dated 2026-10-28 carries far more of the geology:

    well locations                 89,121 rows   (88,978 in the 2026-07-29 release)
    stratigraphic interpretations 112,359 rows   formation top and bottom
    lithologic interpretations    459,050 rows   lithology top and bottom
    water quality calculations     49,206 rows   TDS INTERPRETED from a log
    measured water quality          4,183 rows   TDS MEASURED in a laboratory
    geophysical logs               68,768 rows   a reference to the log itself (104,569 in
                                                 July, when 35,399 wells' only "log" was TWDB's
                                                 no-log notice; a link to that notice is refused)

MEASURED, INTERPRETED AND MODELLED ARE THREE DIFFERENT CLAIMS and are never
mixed. A row of `measured` is a laboratory analysis of a water sample, with the
agency that ran it and TWDB's own reliability note. A row of `calc_tds` is a
number a hydrogeologist derived from a geophysical log by a stated method
(TDS_METHOD) — it is an interpretation of a physical measurement, not a sample.
Study surfaces, which are modelled, are not in this store at all.

THE SENTINELS. TWDB writes "no value" as a large negative number, and there are
two of them. Measured on the Texas rows of the July 2026 release:

    DEPTHTOTAL   14,346 rows carry -99,999          72,284 carry a real depth
    DEPTH_WELL   62,497 rows carry -999,999 or -99,999   24,150 carry a real depth
    ELEVATION        99 rows carry -99,999 or -9,999

Ingesting those as depths would put boreholes 99,999 feet down and poison every
average computed from them. Every numeric field is read through `_num`, which
refuses anything at or below -9,999 and returns None, and the meta records how
many it refused so the refusal is visible rather than silent.

TOTAL DEPTH IS NOT WELL DEPTH. DEPTHTOTAL is how deep the hole went (median
3,265 ft on the Texas rows) and DEPTH_WELL is the depth of the water well
(median 420 ft). They differ by an order of magnitude because most of these
boreholes are oil and gas holes whose logs TWDB read: 48,702 rows are well type
"Oil or Gas" against 35,835 "Withdrawal of Water". They are kept in separate
fields and the well type rides with them, so nothing downstream can quietly use
an oil hole's total depth as a water well's drilling depth.

COUNTY IS SPELT BOTH WAYS. 250 of the 255 Texas county strings appear in more
than one case ("WINKLER" and "Winkler"), which is why a naive distinct count
returns 508. Counties are title-cased on read and the count is asserted against
254 plus whatever TWDB records outside the state.

NOT EVERYTHING IS IN TEXAS. 2,276 rows are in New Mexico, Oklahoma, Louisiana
or Arkansas — BRACS follows aquifers across the state line. Only Texas rows are
kept, and the meta says how many were left behind.

IDENTIFIERS ARE NOT UNIQUE. 120 BRACS_IDs appear on more than one row of the
well file. The first is kept, the rest counted, and the count published.

WHAT IS NOT EXTRACTED. OWNER, REMARKS, INITIALS and COMMENTS are dropped — the
same rule the Access builder follows. Coordinates keep the decimals TWDB's files
give, up to eight (round 9, step 80; five, from round 7's step 62, until then).
A log's address is kept only where its file's name is numbers and codes for the
kind of log; one filed under other words, a lease's name among them, is counted
on the well and not kept (log_named, 2026-12-13).
"""
from __future__ import annotations
import argparse, json, os, re, sys, time, zipfile
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402
from positions import keep as keep_place  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "data", "water", "raw", "bracs_gis")
OUT = os.path.join(ROOT, "data", "water", "bracs_geology.json")
BASE = "https://www.twdb.texas.gov/groundwater/bracs/doc"
PAGE = "https://www.twdb.texas.gov/groundwater/bracs/GISdata.asp"

SETS = ("BRACS_well_locations", "BRACS_stratigraphic_picks", "BRACS_lithologic_picks",
        "BRACS_water_quality_calculations", "BRACS_measured_water_quality",
        "BRACS_geophysical_logs")

# TWDB's "no value". Two magnitudes appear; anything this negative is a marker,
# never a depth or an elevation.
SENTINEL = -9999.0
# TWDB writes "no value" as a large negative AND, in a handful of rows, as a
# large positive: 99,999 appears as both a hole depth and a well depth. Neither
# is a measurement.
POSITIVE_SENTINEL = 99999.0
# The deepest borehole ever drilled is about 40,000 ft. Three rows carry
# 128,500 and 167,112 ft, which are not depths in feet by any reading; they are
# refused and counted rather than averaged into a county's typical depth.
MAX_PLAUSIBLE_FT = 40000.0

TEXAS = ("TX", "TEXAS")

# The file TWDB links where a well has no log to show.
NO_LOG_NOTICE = "TWDB_NoLogMessage.pdf"

# A LOG'S ADDRESS, AND THE NAMES SOME CARRY (2026-12-13). TWDB files most logs under the well's API number or its own
# Q number, with a code for the kind of log. About one in fifteen is filed under other words instead, a lease's name
# among them, and a lease is often named for a person. OWNER is not extracted, and a file's name that says the same
# is not kept either: an address is kept only where every run of letters in its path below the folder of logs is a
# single letter or one of the codes here, each seen two hundred times or more in the release of 2026-10-28. Any
# other address is counted on its well (logs_not_listed). The store had kept every address until this day.
LOG_FOLDER = "/GeophysicalWellLogs/"
LOG_CODES = frozenset(("log", "res", "spr", "dil", "gam", "in", "gr", "ind", "inddn", "son", "nd", "part"))
LOG_EXT = re.compile(r"\.(?:tiff?|pdf|las|jpe?g|png|pds|wcl|pbmgz)$", re.I)


def log_named(link: str) -> bool:
    """True where a log's address carries a word that is no code for a kind of log: it is counted, not kept. A file
    type outside the known ones is read as a word, so an address ending in one is counted too."""
    path = urllib.parse.unquote(urllib.parse.urlparse(link or "").path)
    tail = LOG_EXT.sub("", path.split(LOG_FOLDER, 1)[-1])
    return any(len(run) > 1 and run.lower() not in LOG_CODES for run in re.findall(r"[A-Za-z]+", tail))

# The order the columnar `wells` rows are written in, and the contract the
# render-time reader rebuilds them with.
WELL_FIELDS = ("id", "lat", "lon", "county", "hole_depth_ft", "well_depth_ft",
               "elev_ft", "elev_method", "kb_ft", "drilled", "type", "use", "source")


class Refused:
    """Counts what was refused, so a silent drop is impossible."""

    def __init__(self):
        self.n = {}

    def bump(self, key):
        self.n[key] = self.n.get(key, 0) + 1


def _num(v, refused: Refused | None = None, key: str = "") -> float | None:
    """A number, or None for a sentinel. Zero is kept: a KB height of zero is a
    real statement (49,406 rows carry it), while -99,999 is TWDB saying nothing."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f <= SENTINEL or f == POSITIVE_SENTINEL:
        if refused is not None:
            refused.bump(key)
        return None
    return f


def _depth(v, refused: Refused | None = None, key: str = "") -> float | None:
    """A depth, refusing the sentinels and anything past the deepest hole ever
    drilled. A refused depth is None and counted, never carried as a number."""
    f = _num(v, refused, key)
    if f is not None and abs(f) > MAX_PLAUSIBLE_FT:
        if refused is not None:
            refused.bump(key + ".implausible")
        return None
    return f


def _txt(v) -> str | None:
    s = str(v or "").strip()
    return s or None


def _county(v) -> str | None:
    s = _txt(v)
    return s.title() if s else None


def fetch() -> None:
    os.makedirs(RAW, exist_ok=True)
    for name in SETS:
        dest = os.path.join(RAW, name + ".zip")
        url = f"{BASE}/{name}.zip"
        # Under the network rule, and moved into place only when whole: a cut download never replaces the zip held.
        netrule.download(url, dest, f"TWDB's BRACS layer {name}", headers={"User-Agent": "acre-ai/1.0 (+water research)"},
                         timeout=300)
        print(f"  {name:<36} {os.path.getsize(dest):>12,} bytes")


# THE ENCODING IS MOSTLY, BUT NOT ENTIRELY, WHAT THE .cpg SAYS. Every shapefile
# here ships a .cpg declaring UTF-8, and nearly every byte is UTF-8 — but a few
# values are not, and GDAL dies on the first of them with UnicodeDecodeError
# whatever encoding is requested, because the .cpg has already told it what to
# believe. Decoding everything as Latin-1 instead is the opposite error: it
# turns the correctly-encoded "Los Meda\u00f1os Limestone" into mojibake.
#
# So each value is decoded as UTF-8 and only the ones that fail fall back to
# Latin-1. Both counts are published, so the claim "this is what the file says"
# stays measured rather than assumed. The attribute table is read here rather
# than by GDAL because that per-value decision is not one GDAL will make, and
# because the geometry is not needed: LATDD and LONGDD are columns.
HIGH_BYTES = {"utf8": 0, "latin1_fallback": 0}


def _decode(raw: bytes) -> str:
    if not any(b > 127 for b in raw):
        return raw.decode("ascii")
    try:
        out = raw.decode("utf-8")
        HIGH_BYTES["utf8"] += 1
        return out
    except UnicodeDecodeError:
        HIGH_BYTES["latin1_fallback"] += 1
        return raw.decode("latin-1")


def _dbf(path: str, member: str, columns: list[str]):
    """{column: [values]} read straight from the .dbf inside the zip.

    Streams the member rather than extracting it: the lithologic table is 620 MB
    uncompressed and the disk has less than that free.
    """
    import struct
    out: dict[str, list] = {c: [] for c in columns}
    with zipfile.ZipFile(path) as z, z.open(member) as fh:
        head = fh.read(32)
        n_rec, head_len, rec_len = struct.unpack("<I", head[4:8])[0], \
            struct.unpack("<H", head[8:10])[0], struct.unpack("<H", head[10:12])[0]
        fields, pos = [], 32
        while pos < head_len - 1:
            d = fh.read(32)
            pos += 32
            if not d or d[0] == 0x0D:
                break
            name = d[:11].split(b"\x00")[0].decode("ascii", "replace")
            fields.append((name, chr(d[11]), d[16]))
        # THE HEADER ENDS WITH A 0x0D TERMINATOR AND IT MUST BE CONSUMED. The
        # descriptor loop stops when `pos` reaches the end without reading that
        # byte, so the stream is left one short of the first record; leaving it
        # shifts every field by one and quietly turns "  7.75100000000e+03"
        # (7,751 ft) into "   7.75100000000e+0" (7.751 ft), a thousandfold error
        # that parses cleanly and looks like a shallow well.
        if pos < head_len:
            fh.read(head_len - pos)
        want = {}
        off = 1                                     # the deletion flag
        for name, typ, size in fields:
            if name in out:
                want[name] = (off, size, typ)
            off += size
        missing = [c for c in columns if c not in want]
        if missing:
            raise SystemExit(f"{member}: no such field(s): {missing}")
        read = fh.read
        for _ in range(n_rec):
            rec = read(rec_len)
            if len(rec) < rec_len:
                break
            if rec[:1] == b"*":                     # a deleted record
                continue
            for name, (o, size, typ) in want.items():
                raw = rec[o:o + size]
                if typ in "NF":
                    t = raw.strip()
                    try:
                        out[name].append(float(t) if t else None)
                    except ValueError:
                        out[name].append(None)
                else:
                    out[name].append(_decode(raw).strip() or None)
    return out


def _read(name: str, columns: list[str]):
    """Columns from the shapefile's attribute table inside its zip."""
    path = os.path.join(RAW, name + ".zip")
    if not os.path.exists(path):
        raise SystemExit(f"missing {path}; run with --fetch")
    inner = [n.filename for n in zipfile.ZipFile(path).infolist()
             if n.filename.lower().endswith(".dbf")]
    if not inner:
        raise SystemExit(f"{name}: no .dbf inside the zip")
    return _dbf(path, inner[0], columns)


def _release_dates() -> dict:
    """The date TWDB stamped on the files inside each zip — the release vintage,
    read from the archive rather than assumed."""
    out = {}
    for name in SETS:
        p = os.path.join(RAW, name + ".zip")
        if not os.path.exists(p):
            continue
        dates = {f"{i.date_time[0]}-{i.date_time[1]:02d}-{i.date_time[2]:02d}"
                 for i in zipfile.ZipFile(p).infolist() if i.filename.lower().endswith(".shp")}
        out[name] = sorted(dates)[-1] if dates else None
    return out


class Intern:
    """Formation, lithology, source and study strings repeat across hundreds of
    thousands of rows; storing an index into a table rather than the string
    keeps the published store a quarter of the size."""

    def __init__(self):
        self.items: list[str] = []
        self.idx: dict[str, int] = {}

    def __call__(self, s) -> int | None:
        s = _txt(s)
        if s is None:
            return None
        if s not in self.idx:
            self.idx[s] = len(self.items)
            self.items.append(s)
        return self.idx[s]


def build() -> dict:
    ref = Refused()
    t0 = time.time()

    # ---- wells: the spine every other file joins to, on BRACS_ID ------------
    w = _read("BRACS_well_locations",
              ["BRACS_ID", "STATE", "COUNTY", "DEPTHTOTAL", "DEPTH_WELL", "DRILL_DATE",
               "KB_HEIGHT", "WELL_TYPE", "WELL_USE", "LATDD", "LONGDD", "ELEVATION",
               "ELV_METHOD", "SOURCE"])
    src = Intern()
    wells: dict[int, dict] = {}
    non_tx = dup = 0
    for i in range(len(w["BRACS_ID"])):
        if (w["STATE"][i] or "").strip().upper() not in TEXAS:
            non_tx += 1
            continue
        if w["BRACS_ID"][i] is None:
            ref.bump("well.no_id")
            continue
        bid = int(w["BRACS_ID"][i])
        if bid in wells:
            dup += 1
            continue
        lat, lon = _num(w["LATDD"][i]), w["LONGDD"][i]
        lon = None if lon is None else float(lon)
        wells[bid] = {
            "id": bid,
            "lat": keep_place(lat),
            "lon": keep_place(lon) if lon is not None and lon > -180 else None,
            "county": _county(w["COUNTY"][i]),
            # Two different depths, never merged: see the module docstring.
            "hole_depth_ft": _depth(w["DEPTHTOTAL"][i], ref, "DEPTHTOTAL"),
            "well_depth_ft": _depth(w["DEPTH_WELL"][i], ref, "DEPTH_WELL"),
            "elev_ft": _num(w["ELEVATION"][i], ref, "ELEVATION"),
            "elev_method": _txt(w["ELV_METHOD"][i]),
            "kb_ft": _num(w["KB_HEIGHT"][i], ref, "KB_HEIGHT"),
            "drilled": _txt(w["DRILL_DATE"][i]),
            "type": _txt(w["WELL_TYPE"][i]),
            "use": _txt(w["WELL_USE"][i]),
            "source": src(w["SOURCE"][i]),
        }
    del w

    known = set(wells)
    fmt, lith, study = Intern(), Intern(), Intern()

    def picks(name, value_col, interner, orphan_key):
        """One pick per row: what the unit is, and the depths it was picked at.

        A BOTTOM OF EXACTLY ZERO UNDER A REAL TOP IS "NOT PICKED", NOT A DEPTH.
        24,692 of the 24,696 stratigraphic picks whose top exceeds their bottom
        have a bottom of exactly 0.0 — "Dockum Group, 210 ft to 0 ft" beneath
        "Pecos Valley Alluvium, 0 ft to 210 ft" is the Dockum starting at 210
        with no bottom picked, not a 210-foot inversion. The same holds for
        1,799 of the 1,814 inverted lithologic picks. Read literally those rows
        would put a formation's base above its top on a fifth of the state's
        stratigraphic evidence. The zero becomes None, and the count is
        published.

        A row where BOTH are zero (5,970 strat picks) has no depth at all and
        both ends are None.

        The handful that remain genuinely inverted — 4 stratigraphic and 15
        lithologic — are kept exactly as TWDB published them and counted. They
        are not silently swapped: an inverted pick is a fact about the source,
        and a reader who sees the count can ask TWDB about it.
        """
        rows, orphans = [], 0
        d = _read(name, ["BRACS_ID", value_col, "DEPTH_TOP", "DEPTH_BOT", "SOURCE", "STUDY"])
        for i in range(len(d["BRACS_ID"])):
            raw_id = d["BRACS_ID"][i]
            if raw_id is None:
                orphans += 1
                continue
            bid = int(raw_id)
            if bid not in known:          # a pick on a well outside Texas, or on no well
                orphans += 1
                continue
            top = _depth(d["DEPTH_TOP"][i], ref, name + ".top")
            bot = _depth(d["DEPTH_BOT"][i], ref, name + ".bot")
            if bot == 0.0 and (top or 0.0) > 0.0:
                bot = None
                ref.bump(name + ".bottom_not_picked")
            elif bot == 0.0 and top == 0.0:
                top = bot = None
                ref.bump(name + ".no_depth_picked")
            elif top is not None and bot is not None and top > bot:
                ref.bump(name + ".inverted_kept")
            rows.append([bid, interner(d[value_col][i]), top, bot,
                         src(d["SOURCE"][i]), study(d["STUDY"][i])])
        ref.n[orphan_key] = orphans
        return rows

    strat = picks("BRACS_stratigraphic_picks", "FORMATION", fmt, "strat_orphans")
    litho = picks("BRACS_lithologic_picks", "LITHOLOGY", lith, "litho_orphans")

    # ---- TDS interpreted from a geophysical log ----------------------------
    c = _read("BRACS_water_quality_calculations",
              ["BRACS_ID", "GL_NUMBER", "FORMATION", "DEPTH_FT", "TDS_METHOD", "TDS"])
    method = Intern()
    calc, calc_orphans = [], 0
    for i in range(len(c["BRACS_ID"])):
        if c["BRACS_ID"][i] is None:
            calc_orphans += 1
            continue
        bid = int(c["BRACS_ID"][i])
        if bid not in known:
            calc_orphans += 1
            continue
        tds = _num(c["TDS"][i], ref, "calc.TDS")
        calc.append([bid, fmt(c["FORMATION"][i]), _num(c["DEPTH_FT"][i], ref, "calc.depth"),
                     method(c["TDS_METHOD"][i]), None if tds is None else round(tds, 1),
                     int(c["GL_NUMBER"][i]) if c["GL_NUMBER"][i] is not None else None])
    ref.n["calc_orphans"] = calc_orphans
    del c

    # ---- measured chemistry, with the identifiers that join it elsewhere ----
    m = _read("BRACS_measured_water_quality",
              ["BRACS_ID", "mm_date", "dd_date", "yy_date", "SAMPLE_NUM", "SWN", "SOURCE",
               "SCREEN_TOP", "SCREEN_BOT", "AQ_CODE", "RELIABILIT", "AGENCY", "TDS_mgL",
               "Cl_mgL", "SO4_mgL", "NO3_mgL", "Na_mgL", "Ca_mgL", "Mg_mgL", "pH",
               "HARDNESS", "SPEC_COND", "USGS_ID"])
    measured, meas_orphans = [], 0
    for i in range(len(m["BRACS_ID"])):
        if m["BRACS_ID"][i] is None:
            meas_orphans += 1
            continue
        bid = int(m["BRACS_ID"][i])
        if bid not in known:
            meas_orphans += 1
            continue
        y, mo, d_ = m["yy_date"][i], m["mm_date"][i], m["dd_date"][i]
        date = f"{int(y):04d}-{int(mo):02d}-{int(d_):02d}" if all(
            v not in (None, 0) for v in (y, mo, d_)) and 1800 < int(y) < 2100 else None
        swn = _num(m["SWN"][i])
        rec = {
            "id": bid, "date": date,
            # The identifiers that let a reader find the same sample elsewhere —
            # and let this store avoid counting it twice.
            "swn": None if swn is None else str(int(swn)),
            "usgs_id": str(m["USGS_ID"][i]) if m["USGS_ID"][i] not in (None, 0) else None,
            "screen_top_ft": _num(m["SCREEN_TOP"][i], ref, "meas.screen_top"),
            "screen_bot_ft": _num(m["SCREEN_BOT"][i], ref, "meas.screen_bot"),
            "aquifer_code": _txt(m["AQ_CODE"][i]),
            "reliability": _txt(m["RELIABILIT"][i]),
            "agency": _txt(m["AGENCY"][i]),
            "source": src(m["SOURCE"][i]),
        }
        for key, col in (("tds", "TDS_mgL"), ("chloride", "Cl_mgL"), ("sulfate", "SO4_mgL"),
                         ("nitrate_n", "NO3_mgL"), ("sodium", "Na_mgL"), ("calcium", "Ca_mgL"),
                         ("magnesium", "Mg_mgL"), ("ph", "pH"), ("hardness", "HARDNESS"),
                         ("spec_cond", "SPEC_COND")):
            v = _num(m[col][i], ref, "meas." + col)
            rec[key] = None if v is None else round(v, 2)
        measured.append(rec)
    ref.n["measured_orphans"] = meas_orphans
    del m

    # ---- geophysical log references ----------------------------------------
    # A link to TWDB's "no log" notice is not a log. The July 2026 release
    # carried one for 35,399 wells, mostly water wells, and this store counted
    # them as wells with a log; the October release drops all but one.
    g = _read("BRACS_geophysical_logs", ["WELL_ID", "WEBLINK", "COUNTY", "DEPTHTOTAL"])
    logs, log_orphans, no_log_notices = {}, 0, 0
    logs_named: dict = {}                       # well → addresses counted and not kept (log_named)
    for i in range(len(g["WELL_ID"])):
        if g["WELL_ID"][i] is None:
            log_orphans += 1
            continue
        bid = int(g["WELL_ID"][i])
        if bid not in known:
            log_orphans += 1
            continue
        link = _txt(g["WEBLINK"][i])
        if link and NO_LOG_NOTICE in link:
            no_log_notices += 1
        elif link and log_named(link):
            logs_named[bid] = logs_named.get(bid, 0) + 1
        elif link:
            logs.setdefault(bid, []).append(link)
    ref.n["log_orphans"] = log_orphans
    ref.n["no_log_notices"] = no_log_notices
    del g

    counties = sorted({w_["county"] for w_ in wells.values() if w_["county"]})
    with_strat = len({r[0] for r in strat})
    with_litho = len({r[0] for r in litho})
    with_calc = len({r[0] for r in calc})
    with_meas = len({r["id"] for r in measured})

    return {
        "meta": {
            "version": "bracs-geology-1",
            # the day the six zips were downloaded, not the day of a rebuild from them
            "retrieved": time.strftime("%Y-%m-%d", time.localtime(max(os.path.getmtime(os.path.join(RAW, n + ".zip")) for n in SETS))),
            "release": _release_dates(),
            "page": PAGE,
            "source_urls": {n: f"{BASE}/{n}.zip" for n in SETS},
            "crs": "EPSG:4269 (NAD83); coordinates kept as TWDB's files give them, to eight decimals (round 9, step 80)",
            "units": "depths in feet below land surface; TDS and ions in mg/L; elevation in feet",
            "wells": len(wells),
            "non_texas_rows_dropped": non_tx,
            "duplicate_ids_dropped": dup,
            "counties": len(counties),
            "strat_picks": len(strat), "wells_with_strat": with_strat,
            "litho_picks": len(litho), "wells_with_litho": with_litho,
            "calc_tds": len(calc), "wells_with_calc_tds": with_calc,
            "measured": len(measured), "wells_with_measured": with_meas,
            "wells_with_logs": len(set(logs) | set(logs_named)),
            "log_addresses": {"kept": sum(len(v) for v in logs.values()),
                              "counted_and_not_kept": sum(logs_named.values()),
                              "wells_with_one_not_kept": len(logs_named),
                              "wells_with_none_kept": len(set(logs_named) - set(logs))},
            "refused_sentinels": dict(sorted(ref.n.items())),
            "high_byte_values": dict(HIGH_BYTES),
            "sentinel_rule": f"any numeric at or below {SENTINEL:,.0f} is TWDB's no-value marker and is read as None",
            "depth_note": ("hole_depth_ft is the total depth drilled and well_depth_ft is the depth of "
                           "the water well; most BRACS boreholes are oil and gas holes whose logs TWDB "
                           "read, so the two differ by an order of magnitude and are never merged"),
            "evidence_note": ("measured = a laboratory analysis of a water sample; calc_tds = a TDS "
                              "interpreted from a geophysical log by the stated method; neither is a "
                              "modelled surface and no modelled value is in this store"),
            "withheld": ("OWNER, REMARKS, INITIALS and COMMENTS are not extracted. A log's address is kept only "
                         "where its file's name is numbers and codes for the kind of log; an address filed under "
                         "other words, a lease's name among them, is counted on the well under logs_not_listed and "
                         "not kept (from 2026-12-13; the store kept every address before)"),
            "encoding_note": ("every .cpg in this release declares UTF-8 and every .dbf holds Latin-1; "
                              "read at the declared encoding the files raise UnicodeDecodeError, and read "
                              "with replacement they corrupt accented formation names such as "
                              "Los Meda\u00f1os Limestone, so they are read as Latin-1"),
            "seconds": round(time.time() - t0, 1),
        },
        "tables": {"formation": fmt.items, "lithology": lith.items,
                   "source": src.items, "study": study.items, "tds_method": method.items},
        # COLUMNAR, NOT A LIST OF DICTS. 86,724 wells with fourteen named keys
        # each repeats those names 1.2 million times and costs 25 MB of the
        # store; the same values under one declared field order cost a third of
        # that. `well_fields` is the contract the reader rebuilds them with.
        "well_fields": WELL_FIELDS,
        "wells": [[w[f] for f in WELL_FIELDS] for w in wells.values()],
        "strat": strat,
        "litho": litho,
        "calc_tds": calc,
        "measured": measured,
        "logs": {str(k): v for k, v in logs.items()},
        "logs_not_listed": {str(k): v for k, v in sorted(logs_named.items())},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="download the six zips first")
    a = ap.parse_args()
    if a.fetch:
        fetch()
    out = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    m = out["meta"]
    print(f"wrote {OUT} ({os.path.getsize(OUT):,} bytes)")
    print(f"  wells {m['wells']:,} in {m['counties']} counties "
          f"(dropped {m['non_texas_rows_dropped']:,} non-Texas, {m['duplicate_ids_dropped']} duplicate ids)")
    print(f"  strat {m['strat_picks']:,} on {m['wells_with_strat']:,} wells · "
          f"litho {m['litho_picks']:,} on {m['wells_with_litho']:,} · "
          f"calc TDS {m['calc_tds']:,} on {m['wells_with_calc_tds']:,} · "
          f"measured {m['measured']:,} on {m['wells_with_measured']:,}")
    print(f"  refused sentinels: {m['refused_sentinels']}")


if __name__ == "__main__":
    main()
