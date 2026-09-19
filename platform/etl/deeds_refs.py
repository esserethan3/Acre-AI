#!/usr/bin/env python3
"""
deeds_refs — the deed references the appraisal districts already publish,
gathered per parcel and labelled CAD-REPORTED until a county clerk's own
record checks them.
    python3 platform/etl/deeds_refs.py --county Harris [--fetch]      # HCAD's deeds.txt, parcel_tieback.txt and the legal/owner-date columns of real_acct.txt
    python3 platform/etl/deeds_refs.py --county Tarrant [--fetch]     # TAD's PropertyData export: Deed_Date, Deed_Book, Deed_Page per account
    python3 platform/etl/deeds_refs.py --county Bastrop --fetch       # a PACS tab export (externalsale.tab, externalnal.tab RECD DATE / INSTRUMENT NUM, externallegal.tab)
    python3 platform/etl/deeds_refs.py --county Kenedy --fetch        # a PACS fixed-width export (deed_book_id, deed_book_page, deed_dt, deed_num, legal_desc), cut at the positions of the layout version the export's own header names (pacs_layout.py)
    python3 platform/etl/deeds_refs.py --county "Fort Bend" --fetch   # a Property Data Export bundle (the Sales table: DeedDate, InstrumentNumber, Book, Page, InstrumentType, DeedType)
    python3 platform/etl/deeds_refs.py --county Hood --fetch          # a True Automation web export (export_websale.txt)
    python3 platform/etl/deeds_refs.py --sweep [--only A,B] [--formats pacs_fixed,pacs]   # every county whose imported export format carries deed fields, plus the counties data/deeds/sources.yaml gives a deed source of their own
    python3 platform/etl/deeds_refs.py --status
Writes cad_local/<County>.deeds.json — gitignored with the rest of cad_local
— one record per parcel key of the county file:
    {"acct": the district's account id(s), "refs": [ref, ...],
     "_legal": the district's legal description (private: never rendered),
     "owner_update_date": HCAD's new-owner date (a CAD update date, not a deed date),
     "links": HCAD parcel_tieback rows (parent/child/undivided-interest relations)}
A ref keeps the district's raw values and says what each one is:
    src        which district table it came from (hcad_deeds, tad, pacs_sale, pacs_nal, pacs_fixed, pde_sales, webprop_sale)
    id_raw     the identifier exactly as printed (leading zeros, punctuation kept)
    id_kind    instrument_number | film_code — ONLY under a county rule the
               clerk's own search form supports (Harris: RP-YYYY-NNNNNN file
               numbers; seven-character film codes); deed_number where the
               district calls it that; none where the field is blank or a zero
               placeholder; unverified otherwise (the shape is kept in id_form)
    instrument the identifier in the clerk's file-number form where a county
               rule gives one (Harris "2018-RP-276904" -> "RP-2018-276904",
               noted in id_note); otherwise absent
    book, page the volume and page where the district prints them (placeholder zeros -> none)
    date_raw   the date as printed; date its ISO form; date_kind what the
               district's column calls it: cad_sale_date (HCAD "dos", PACS
               sale_date), cad_deed_date (PACS deed_dt, TAD Deed_Date, PDE
               DeedDate, websale_deeddate), cad_recorded_date (PACS RECD DATE), cad_transfer_date (DCAD's
               DEED_TXFR_DATE, the district's own transfer date, read only
               where the district printed no deed date).
               None of these is the clerk's recording date until checked.
    clerk_year HCAD's clerk_yr column; seq HCAD's deed_id, the district's own
               sequence number — MEASURED NOT TO BE A CHRONOLOGY (29% of
               multi-deed accounts ascend with the sale date, 50% descend,
               22% neither), so nothing orders by it
    type_raw   the district's instrument/sale code as printed (PACS instr_cd, PDE InstrumentType/DeedType)
    _grantor/_grantee  party names the DISTRICT printed on its sale row —
               private, kept apart from the CAD owner and from the parties a
               recorded instrument names; never rendered
Nothing here is a recorded instrument. A ref is what the district typed
beside the account; the clerk's index (deeds_clerk.py) is where it is checked
and the match is made — by the county-scoped identifier, never by a name.
"""
from __future__ import annotations
import argparse, csv, glob, io, json, os, re, sys, time, urllib.request, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                   # noqa: E402
import taxroll_import as ti                                    # noqa: E402
import zipremote                                               # noqa: E402
import pacs_layout                                             # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
RAW = os.path.join(CAD, "raw", "deeds")
SOURCES = os.path.join(ROOT, "data", "taxroll", "sources.yaml")
LEDGER = os.path.join(CAD, ".deeds.json")
DEED_SOURCES = os.path.join(ROOT, "data", "deeds", "sources.yaml")
VERSION = "deeds-refs-1"
LICENCE = ("public record: the appraisal district's own export (Tax Code 25.02, 25.025); owner names and mailing "
           "addresses are not kept; the district's legal description and any party it printed on a sale row are held "
           "under private keys and never rendered")
HCAD_ZIP = "https://download.hcad.org/data/CAMA/{year}/Real_acct_owner.zip"
HCAD_CTX = ["acct", "yr", "state_class", "splt_dt", "dsc_cd", "new_own_dt", "lgl_1", "lgl_2", "lgl_3", "lgl_4"]
TAD_COLS = ["RP", "Appraisal_Year", "Account_Num", "Record_Type", "Sequence_No", "PIDN", "GIS_Link", "Property_Class", "State_Use_Code",
            "LegalDescription", "Deed_Date", "Deed_Book", "Deed_Page", "From_Accts"]
# The export formats taxroll_import knows, and which of them print a deed reference at all.
# "orion" is a district whose roll the importer read from the Orion export in
# its bundle; the same bundle carries the vendor's Property Data Export, whose
# Sales table this reads (Orange).
DEED_FORMATS = {"hcad": "hcad", "tad": "tad", "pacs": "pacs", "pacs_fixed": "pacs_fixed", "pde": "pde", "webprop": "webprop", "orion": "orion", "dcad": "dcad", "dbf": "dbf", "gis_parcels": "gis_parcels", "pde_socrata": "pde_socrata"}
NO_DEED_FORMATS = {"cert_csv": "the certified-roll CSV prints no deed column", "wcad": "the open-data Property export prints no deed column this reads",
                   "xlsx": "no deed column this reads", "swds": "no deed column this reads",
                   "pacs_report": "a printed report, no deed column", "pacs_csv": "no deed column this reads"}


# ---------------------------------------------------------------- values
def shape(v: str) -> str:
    return re.sub(r"[0-9]", "N", re.sub(r"[A-Za-z]", "A", v or ""))[:24]


def blank_id(v: str) -> bool:
    v = (v or "").strip()
    return not v or re.fullmatch(r"0+", v) is not None or v.upper() in ("N/A", "NA", "NONE", "NULL")


def harris_id(raw: str) -> tuple[str, str | None, str | None]:
    """(id_kind, instrument, note) under the Harris rule: the clerk's real-property
    search takes a File Number RP-YYYY-NNNNNN and a Film Code; HCAD prints the
    file number both ways round and the film code as seven characters."""
    v = raw.strip()
    m = re.fullmatch(r"RP-(\d{4})-(\d{1,7})", v)
    if m:
        return "instrument_number", v, None
    m = re.fullmatch(r"(\d{4})-RP-(\d{1,7})", v)
    if m:
        return "instrument_number", f"RP-{m.group(1)}-{m.group(2)}", "reordered from HCAD's YYYY-RP-N to the clerk's file-number form"
    if re.fullmatch(r"\d{7}|[A-Z]\d{6}", v):
        return "film_code", None, None
    return "unverified", None, None


COUNTY_ID_RULES = {"Harris": harris_id}


def classify_id(county: str, raw: str, district_word: str | None = None) -> dict:
    out = {}
    if blank_id(raw):
        out["id_kind"] = "none"
        if (raw or "").strip():
            out["id_raw"] = raw.strip()
        return out
    v = raw.strip()
    out["id_raw"] = v
    out["id_form"] = shape(v)
    rule = COUNTY_ID_RULES.get(county)
    if rule:
        kind, inst, note = rule(v)
        out["id_kind"] = kind
        if inst:
            out["instrument"] = inst
        if note:
            out["id_note"] = note
    else:
        out["id_kind"] = district_word or "unverified"
    return out


PLACEHOLDER_DATES = {"1900-01-01", "1900-12-31", "1899-12-31", "0001-01-01", "1800-01-01"}


def _ymd(y: str, mo: str, d: str) -> str | None:
    """The three digit runs as an ISO date, or None when the month or day is
    out of range. Day 31 of a 30-day month passes: the export prints what the
    district typed, and a day the calendar does not hold is that typing, not
    a failure to read the field."""
    if not (1 <= int(mo) <= 12 and 1 <= int(d) <= 31):
        return None
    return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"


def iso_date(raw: str) -> tuple[str | None, str | None]:
    """(ISO date, why not) for the date forms the exports print: MM/DD/YYYY,
    M/D/YYYY 12:00:00 AM, MM-DD-YYYY, YYYY-MM-DD, YYYY-MM-DDTHH:MM:SS (what a
    Socrata portal serialises a date as), MMDDYYYY, YYYYMMDD. A 1900 date is
    the systems' placeholder and is not a date.

    Eight digits with nothing between them are read both ways, and the reading
    that lands on a real month and day in a year from 1800 on is the one
    taken. At most one can: MMDDYYYY opens with a month, 12 at most, while
    YYYYMMDD opens with a year of 1800 or more, so the two readings cannot
    both survive. Reading in a fixed order instead — which this did until the
    districts that write YYYYMMDD were reached — makes every date that opens
    with its year unreadable, because MMDDYYYY matches such a string by shape
    and only then fails on the month. When neither reading carries a year of
    1800 or more the digits are junk either way, and a pair that still reads
    two ways is returned as such rather than guessed at."""
    v = (raw or "").strip()
    if not v:
        return None, None
    v = re.split(r"[ T]", v)[0]     # "7/13/2005 12:00:00 AM", and a portal's ISO "2005-07-13T00:00:00.000"
    iso = None
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", v)
    if m:
        iso = _ymd(m.group(3), m.group(1), m.group(2))
    elif (m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", v)):
        iso = _ymd(*m.groups())
    elif re.fullmatch(r"\d{8}", v):
        read = [x for x in (_ymd(v[4:], v[:2], v[2:4]), _ymd(v[:4], v[4:6], v[6:])) if x]
        dated_read = [x for x in read if int(x[:4]) >= 1800]
        pick = dated_read or read
        if len(pick) > 1:
            return None, "eight digits that read as a date two ways"
        if pick:
            iso = pick[0]
    if iso is None:
        return None, "unreadable date"
    if iso in PLACEHOLDER_DATES or int(iso[:4]) < 1800:
        return None, "placeholder date"
    if int(iso[:4]) > int(time.strftime("%Y")) + 1:
        return None, "implausible year (after next year) — the district's typing, kept raw"
    return iso, None


def dated(ref: dict, raw: str, kind: str) -> dict:
    raw = (raw or "").strip()
    if raw:
        ref["date_raw"] = raw
        iso, why = iso_date(raw)
        if iso:
            ref["date"] = iso; ref["date_kind"] = kind
        elif why:
            ref["date_note"] = why
    return ref


# ---------------------------------------------------------------- one row's account, ids and ref
class Row:
    __slots__ = ("ids", "acct", "ref", "legal", "ctx")

    def __init__(self, ids: dict, acct: str, ref: dict | None, legal: str | None = None, ctx: dict | None = None):
        self.ids, self.acct, self.ref, self.legal, self.ctx = ids, acct, ref, legal, ctx


def _tsv(path: str):
    """A kept-columns file, plain or gzipped in place (the raw directory is compressed once read)."""
    import gzip
    with open(path, "rb") as probe:
        gz = probe.read(2) == b"\x1f\x8b"
    opener = (lambda: gzip.open(path, "rt", encoding="utf-8", newline="")) if gz else (lambda: open(path, encoding="utf-8", newline=""))
    with opener() as fh:
        yield from csv.DictReader(fh, delimiter="\t")


# ---------------------------------------------------------------- HCAD (Harris)
def fetch_hcad(raw_dir: str, year: int) -> dict:
    """deeds.txt and parcel_tieback.txt whole, real_acct.txt's context columns
    only, by range requests against HCAD's Real_acct_owner.zip."""
    os.makedirs(raw_dir, exist_ok=True)
    url = HCAD_ZIP.format(year=year)
    meta = {"archive": url, "retrieved": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "members": {}}
    for member in ("deeds.txt", "parcel_tieback.txt"):
        name, m = zipremote.pull(url, r"(^|/)" + re.escape(member) + "$", os.path.join(raw_dir, member))
        meta["members"][member] = m
    meta["members"]["real_acct.txt"] = zipremote.pull_columns(url, r"(^|/)real_acct\.txt$", os.path.join(raw_dir, "real_acct_ctx.txt"), "\t", HCAD_CTX)
    with open(os.path.join(raw_dir, "retrieval.meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    return meta


def read_hcad(raw_dir: str, county: str = "Harris"):
    """deeds.txt: acct, dos (HCAD's date of sale), clerk_yr, clerk_id, deed_id."""
    p = os.path.join(raw_dir, "deeds.txt")
    if not os.path.exists(p):
        raise ti.Unreachable(f"{p} is not on disk — run with --fetch")
    ctx: dict = {}
    cp = os.path.join(raw_dir, "real_acct_ctx.txt")
    if os.path.exists(cp):
        for r in _tsv(cp):
            a = r["acct"].strip()
            legal = " ".join(x for x in (r.get(f"lgl_{i}", "").strip() for i in range(1, 5)) if x)
            c = {}
            iso, _ = iso_date(r.get("new_own_dt", ""))
            if iso:
                c["owner_update_date"] = iso
            iso, _ = iso_date(r.get("splt_dt", ""))
            if iso:
                c["split_date"] = iso
            if r.get("state_class", "").strip():
                c["state_class"] = r["state_class"].strip()
            ctx[a] = (legal, c)
    links: dict = {}
    tp = os.path.join(raw_dir, "parcel_tieback.txt")
    if os.path.exists(tp):
        for r in _tsv(tp):
            a = r["acct"].strip()
            links.setdefault(a, []).append({"kind": r["tp"].strip().upper(), "desc": r["dscr"].strip(), "related": r["related_acct"].strip(), "pct": r["pct"].strip()})
    seen_ctx: set = set()
    for r in _tsv(p):
        a = r["acct"].strip()
        ref = {"src": "hcad_deeds"}
        ref.update(classify_id(county, r["clerk_id"]))
        dated(ref, r["dos"], "cad_sale_date")
        if r["clerk_yr"].strip():
            ref["clerk_year"] = r["clerk_yr"].strip()
        if r["deed_id"].strip():
            try:
                ref["seq"] = int(r["deed_id"])
            except ValueError:
                ref["seq_raw"] = r["deed_id"].strip()
        legal, c = ctx.get(a, (None, {}))
        c = dict(c)
        if a in links:
            c["links"] = links[a]
        first = a not in seen_ctx
        seen_ctx.add(a)
        yield Row({"acct": a}, a, ref, legal if first else None, c if first else None)


# ---------------------------------------------------------------- TAD (Tarrant)
def fetch_tad(raw_dir: str, url: str) -> dict:
    os.makedirs(raw_dir, exist_ok=True)
    m = zipremote.pull_columns(url, r"PropertyData_\d{4}\.txt$", os.path.join(raw_dir, "propertydata_ctx.txt"), "|", TAD_COLS)
    return m


def read_tad(raw_dir: str, county: str = "Tarrant"):
    p = os.path.join(raw_dir, "propertydata_ctx.txt")
    if not os.path.exists(p):
        raise ti.Unreachable(f"{p} is not on disk — run with --fetch")
    for r in _tsv(p):
        rp = r["RP"].strip()
        if rp not in ("R", "C"):            # M mineral and P personal accounts are not parcels
            continue
        a = r["Account_Num"].strip()
        book, page = r["Deed_Book"].strip(), r["Deed_Page"].strip()
        ref = {"src": "tad"}
        if not blank_id(book):
            ref["book"] = book; ref["id_kind"] = "book_page"
            if not blank_id(page):
                ref["page"] = page
        else:
            ref["id_kind"] = "none"
        dated(ref, r["Deed_Date"], "cad_deed_date")
        c = {}
        if r["From_Accts"].strip():
            c["from_accounts"] = r["From_Accts"].strip()
        if r["Property_Class"].strip():
            c["state_class"] = r["Property_Class"].strip()
        if "date" not in ref and "book" not in ref:
            ref = None                      # the account prints no deed reference at all: the record still says so
        # The county file keys Tarrant by TAD's GIS link (14437-2-1), the same column taxroll_import joins on
        yield Row({"GIS_Link": r.get("GIS_Link", "").strip(), "Account_Num": a, "PIDN": r["PIDN"].strip()}, a, ref, r["LegalDescription"].strip() or None, c)


# ---------------------------------------------------------------- the district zips (PACS tab, PACS fixed, PDE, webprop)
def _member_lines(z: zipfile.ZipFile, name: str, encoding: str = "latin-1"):
    with io.TextIOWrapper(z.open(name), encoding=encoding, newline="") as fh:
        yield from fh


csv.field_size_limit(1 << 28)      # Johnson's externalsale.tab carries a field past csv's 128 KB default


def _dict_rows(z: zipfile.ZipFile, name: str):
    head = next(_member_lines(z, name), "")
    delim = "\t" if "\t" in head else ","
    with io.TextIOWrapper(z.open(name), encoding="latin-1", newline="") as fh:
        yield from csv.DictReader(fh, delimiter=delim)


def read_pacs_tab(zip_path: str, county: str):
    """externalsale.tab: one row per sale the district recorded against the
    parcel (instr_cd, sale_date, or_book, or_page, instr_num, grantor,
    grantee); externalnal.tab: RECD DATE and INSTRUMENT NUM of the current
    deed; externallegal.tab: the legal lines."""
    z = zipfile.ZipFile(zip_path)
    sale, nal, lgl = ti._find(z, "externalsale.tab"), ti._find(z, "externalnal.tab"), ti._find(z, "externallegal.tab")
    if not nal:
        raise SystemExit(f"{os.path.basename(zip_path)}: no externalnal.tab inside — not a PACS export")
    legal: dict = {}
    if lgl:
        for r in _dict_rows(z, lgl):
            pid = (r.get("parcel_id") or r.get("PARCEL ID") or "").strip()
            legal.setdefault(pid, []).append((r.get("lgl_dscr") or r.get("LGL DSCR") or "").strip())
    seen: set = set()
    if sale:
        for r in _dict_rows(z, sale):
            pid, strap = (r.get("parcel_id") or "").strip(), (r.get("strap") or "").strip()
            ref = {"src": "pacs_sale"}
            ref.update(classify_id(county, r.get("instr_num") or ""))
            if not blank_id(r.get("or_book") or ""):
                ref["book"] = (r.get("or_book") or "").strip()
                if ref["id_kind"] == "none":
                    ref["id_kind"] = "book_page"
            if not blank_id(r.get("or_page") or ""):
                ref["page"] = (r.get("or_page") or "").strip()
            dated(ref, r.get("sale_date") or "", "cad_sale_date")
            if (r.get("instr_cd") or "").strip():
                ref["type_raw"] = r["instr_cd"].strip()
            for k, col in (("_grantor", "grantor"), ("_grantee", "grantee")):
                if (r.get(col) or "").strip():
                    ref[k] = r[col].strip()
            first = pid not in seen; seen.add(pid)
            yield Row({"parcel_id": pid, "strap": strap}, pid, ref, " ".join(legal.get(pid, [])) or None if first else None, None)
    for r in _dict_rows(z, nal):
        # Bastrop prints PARCEL ID / STRAP; Smith's Extract1.csv prints ACCOUNT NUM / GEO ACCOUNT NUM and its legal lines inline
        pid = (r.get("PARCEL ID") or r.get("parcel_id") or r.get("ACCOUNT NUM") or r.get("ACCOUNT") or "").strip()
        strap = (r.get("STRAP") or r.get("strap") or r.get("GEO ACCOUNT NUM") or r.get("GEO ACCOUNT") or "").strip()
        inst, recd = (r.get("INSTRUMENT NUM") or "").strip(), (r.get("RECD DATE") or "").strip()
        ref = None
        if not blank_id(inst) or recd:
            ref = {"src": "pacs_nal"}
            ref.update(classify_id(county, inst))
            dated(ref, recd, "cad_recorded_date")
        first = pid not in seen; seen.add(pid)
        lg = " ".join(legal.get(pid, [])) or " ".join(x for x in ((r.get(f"LEGAL_LINE{i}") or "").strip() for i in range(1, 6)) if x) or None
        yield Row({"parcel_id": pid, "strap": strap}, pid, ref, lg if first else None, None)
    z.close()


PACS_FIXED_MEMBER = r"APPRAISAL_INFO\.TXT$|(^|/)PROP\.TXT$"


def _remote_lines(url: str, pattern: str, encoding: str = "latin-1"):
    """The lines of one member of a zip on a web server, streamed through
    range requests — nothing lands on disk. zipremote.NoRanges where the host
    cannot, and the caller downloads whole."""
    buf = b""
    for piece in zipremote.stream(url, pattern):
        if isinstance(piece, tuple):
            break
        buf += piece
        *lines, buf = buf.split(b"\n")
        for ln in lines:
            yield ln.decode(encoding) + "\n"
    if buf:
        yield buf.decode(encoding)


def pacs_header(url: str | None = None, zip_path: str | None = None) -> dict | None:
    """APPRAISAL_HEADER.TXT's fields (year, supplement, office, PACS and export
    versions) read from the export's own header member — streamed, or from
    the zip on disk; None when the export carries no header member (Travis's
    does not)."""
    try:
        if zip_path:
            with zipfile.ZipFile(zip_path) as z:
                name = next((n for n in z.namelist() if re.search(pacs_layout.HEADER_MEMBER, n, re.I)), None)
                if not name:
                    return None
                text = z.read(name).decode("latin-1")
        else:
            text = "".join(_remote_lines(url, pacs_layout.HEADER_MEMBER))
    except (KeyError, OSError, zipfile.BadZipFile, zipremote.NoRanges):
        return None
    return pacs_layout.header_fields(text)


def pacs_layout_for(hdr: dict | None) -> tuple[dict | None, dict]:
    """The layout an export is cut at, chosen from its header by
    pacs_layout.pick, and the note the artifact and the ledger keep: what the
    header said, which layout was used and how it was chosen."""
    ver = pacs_layout.layout_version(hdr["export_version"]) if hdr else None
    layout, how = pacs_layout.pick(ver)
    note = {"export_header": {k: hdr.get(k) for k in ("year", "supplement", "office", "pacs_version", "export_version")} if hdr else None,
            "export_layout_version": ver, "layout": layout["version"] if layout else None,
            "layout_record_length": layout["record_length"] if layout else None, "layout_match": how}
    return layout, note


def _no_layout(fmt: str, inventory: int, note: dict) -> dict:
    ev = (note.get("export_header") or {}).get("export_version")
    return {"status": "no_layout_for_version", "format": fmt, "parcel_inventory": inventory, **note,
            "why": (f"the export's own header says export version {ev} (layout {note['export_layout_version']}); {note['layout_match']} — "
                    f"the district's 'Appraisal Export Layout - {note['export_layout_version']}.xlsx' beside the file would unblock it (pacs_layout.py --xlsx)")}


class _ChunkRaw(io.RawIOBase):
    """zipremote's decompressed chunks as a readable stream, so a reader that
    wants a file can be handed one. The caller wraps it in io.BufferedReader,
    which does the buffering; this hands out what is left of the chunk in
    hand. Forward only, which is all a DBF read front to back asks for."""

    def __init__(self, chunks):
        self._chunks, self._rest = chunks, b""

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        while not self._rest:
            piece = next(self._chunks, None)
            if piece is None or isinstance(piece, tuple):     # stream() ends with (None, member)
                return 0
            self._rest = piece
        n = min(len(b), len(self._rest))
        b[:n] = self._rest[:n]
        self._rest = self._rest[n:]
        return n


def _remote_file(url: str, pattern: str):
    """One member of a zip on a web server as a buffered binary stream —
    nothing lands on disk. zipremote.NoRanges where the host cannot."""
    return io.BufferedReader(_ChunkRaw(zipremote.stream(url, pattern)), buffer_size=1 << 20)


def read_pacs_fixed(zip_path: str, county: str, layout: dict | None = None, lines=None):
    """`lines` — an iterator of the export's records (from _remote_lines) —
    stands in for the zip on disk when the host streams. `layout` is the
    version the export's own header names (pacs_layout_for); a record
    shorter than that layout is not cut at all."""
    layout = layout or ti.load_layout()
    sl = ti._fixed_slices(layout)
    rl = layout["record_length"]
    z = None
    if lines is None:
        z = zipfile.ZipFile(zip_path)
        name = next((n for n in z.namelist() if re.search(PACS_FIXED_MEMBER, n, re.I)), None)
        if not name:
            raise SystemExit(f"{os.path.basename(zip_path)}: no APPRAISAL_INFO.TXT inside — not a PACS fixed-width export")
        lines = _member_lines(z, name)
    def g(line, f):
        a, b = sl[f]
        return line[a:b].strip()
    for line in lines:
        if len(line.rstrip("\r\n")) < rl:
            continue
        if g(line, "prop_type_cd") not in ("R", "MH", ""):
            continue
        pid, geo = g(line, "prop_id"), g(line, "geo_id")
        book, page, dt, num = g(line, "deed_book_id"), g(line, "deed_book_page"), g(line, "deed_dt"), g(line, "deed_num")
        ref = None
        if not (blank_id(book) and blank_id(num) and not dt):
            ref = {"src": "pacs_fixed"}
            ref.update(classify_id(county, num, "deed_number"))
            if not blank_id(book):
                ref["book"] = book
                if ref["id_kind"] == "none":
                    ref["id_kind"] = "book_page"
            if not blank_id(page):
                ref["page"] = page
            dated(ref, dt, "cad_deed_date")
        legal = " ".join(x for x in (g(line, "legal_desc"), g(line, "legal_desc2")) if x) or None
        yield Row({"prop_id": pid, "geo_id": geo}, pid, ref, legal, None)
    if z is not None:
        z.close()


# The Property Data Export's Sales table, by the columns it carries rather
# than by where the district filed it: Fort Bend posts it as
# Sales/PropertyDataExport<n>.txt, Orange wraps each table in its own zip
# inside the bundle ("Property Data Export - Sales.zip").
PDE_SALES_COLUMNS = ("PROPERTYID", "INSTRUMENTNUMBER", "DEEDDATE")


def _pde_sales(zip_path: str) -> tuple[zipfile.ZipFile, str, str]:
    """The bundle's Sales table: the zip that holds it, the member's name, and
    where it was found. Looks at the top level first, then one level down
    into any zip the bundle carries — nothing is guessed from a file name,
    the header has to carry the Sales columns."""
    def sales_member(z: zipfile.ZipFile) -> str | None:
        for n in z.namelist():
            if not re.search(r"\.(txt|csv|tab)$", n, re.I) or z.getinfo(n).file_size < 200:
                continue
            head = next(_member_lines(z, n), "").upper()
            if all(c in head for c in PDE_SALES_COLUMNS):
                return n
        return None
    z = zipfile.ZipFile(zip_path)
    name = sales_member(z)
    if name:
        return z, name, "the bundle"
    for n in z.namelist():                                       # one level down: a bundle of per-table zips
        if not n.lower().endswith(".zip"):
            continue
        inner = zipfile.ZipFile(io.BytesIO(z.read(n)))
        m = sales_member(inner)
        if m:
            z.close()
            return inner, m, f"the nested {os.path.basename(n)}"
        inner.close()
    z.close()
    raise SystemExit(f"{os.path.basename(zip_path)}: no table inside carries the Property Data Export Sales columns "
                     f"({', '.join(PDE_SALES_COLUMNS)}) — at the top level or one zip down")


def _pde_row(county: str, r: dict, src: str = "pde_sales") -> Row:
    """One row of a Property Data Export Sales table — from the bundle's own
    file or from the same table published on a district's open-data portal —
    as a Row. The vendor's column names are the same either way, which is why
    both readers share this."""
    ids = {"PropertyID": (r.get("PropertyID") or "").strip(), "QuickRefID": (r.get("QuickRefID") or "").strip(), "PropertyNumber": (r.get("PropertyNumber") or "").strip()}
    ref = {"src": src}
    ref.update(classify_id(county, r.get("InstrumentNumber") or ""))
    if not blank_id(r.get("Book") or ""):
        ref["book"] = r["Book"].strip()
        if ref["id_kind"] == "none":
            ref["id_kind"] = "book_page"
    if not blank_id(r.get("Page") or ""):
        ref["page"] = r["Page"].strip()
    dated(ref, r.get("DeedDate") or "", "cad_deed_date")
    if "date" not in ref and "date_raw" not in ref:
        # the district printed no deed date on this row; its sale date is what
        # it has, and it is recorded under the district's own word for it
        dated(ref, r.get("SaleDate") or "", "cad_sale_date")
    elif (r.get("SaleDate") or "").strip() and (r.get("SaleDate") or "").strip() != (r.get("DeedDate") or "").strip():
        other = {"date_raw": (r.get("SaleDate") or "").strip()}
        iso, why = iso_date(other["date_raw"])
        if iso:
            other.update(date=iso, date_kind="cad_sale_date")
        elif why:
            other["date_note"] = why
        ref["other_dates"] = [other]
    t = " / ".join(x for x in ((r.get("InstrumentType") or "").strip(), (r.get("DeedType") or "").strip()) if x)
    if t:
        ref["type_raw"] = t
    if (r.get("PrevOwnerName") or "").strip():
        ref["_grantor"] = r["PrevOwnerName"].strip()
    return Row(ids, ids["PropertyID"], ref, None, None)


def read_pde(zip_path: str, county: str):
    z, sales, where = _pde_sales(zip_path)
    print(f"    Sales table: {os.path.basename(sales)} in {where}", flush=True)
    for r in _dict_rows(z, sales):
        yield _pde_row(county, r)
    z.close()


# The same Sales table, published on a district's own open-data portal rather
# than inside a bundle: Williamson posts "Sale - PropertyDataExport" on
# data.wcad.org, with the vendor's column names intact. Socrata lowercases
# them in its JSON, so they are put back before the shared row builder reads
# them. The portal's robots.txt disallows only the faceted /browse forms and
# asks a one-second crawl delay, which PDE_SOCRATA_PAUSE honours; /resource/
# is the portal's own published API and nothing here signs in.
PDE_SOCRATA_COLUMNS = ("PropertyID", "QuickRefID", "PropertyNumber", "InstrumentNumber", "Book", "Page",
                       "DeedDate", "SaleDate", "InstrumentType", "DeedType", "PrevOwnerName", "RecordType", "OtherRef")
PDE_SOCRATA_PAGE = 10000        # 50,000 rows came back as a truncated chunked response; 10,000 arrives whole
PDE_SOCRATA_PAUSE = 1.0


def read_pde_socrata(url: str, county: str, page: int = PDE_SOCRATA_PAGE, opener=None):
    """The Sales table paged off a Socrata resource endpoint. Ordered by :id so
    the pages do not overlap or skip, and stopped by a short page rather than
    by a count the server might have moved under us."""
    back = {c.lower(): c for c in PDE_SOCRATA_COLUMNS}
    get = opener or _socrata_get
    off, seen = 0, 0
    while True:
        rows = _retried(get, f"{url}?$limit={page}&$offset={off}&$order=:id")
        if not rows:
            break
        for r in rows:
            yield _pde_row(county, {back[k]: str(v) for k, v in r.items() if k in back}, src="pde_sales_portal")
        seen += len(rows)
        off += page
        if len(rows) < page:
            break
        time.sleep(PDE_SOCRATA_PAUSE)
    print(f"    {seen:,} sale rows read from {url}", flush=True)


def _retried(get, u: str, tries: int = 4) -> list:
    """One page, retried on a cut-off transfer. A chunked response that ends
    early reads as an IncompleteRead, and a page half-read would silently drop
    sale rows, so it is retried rather than accepted — and a page that never
    arrives fails the county rather than shortening it."""
    for i in range(tries):
        try:
            return get(u)
        except Exception as e:                                # noqa: BLE001 — any transport failure is worth one more try
            if i == tries - 1:
                raise ti.Unreachable(f"{u}: {type(e).__name__}: {str(e)[:120]}") from e
            time.sleep(2 ** i)
    return []


def _socrata_get(u: str) -> list:
    req = urllib.request.Request(u, headers={"User-Agent": zipremote.UA})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode("utf-8"))


# ---------------------------------------------------------------- Dallas (DCAD's own ACCOUNT_INFO.CSV)
# The district prints a deed-transfer date in its own column and, inside the
# fourth legal line, the instrument number and deed date of the instrument it
# read: "INT202000287606 DD10192020 CO-DC". Measured on the 2026 file's
# 827,412 rows: the INT token is on 482,593 (58.3%) and 482,478 of those are in
# LEGAL4; the DD token on 569,930 (68.9%); both on 473,444 (57.2%); 450,969
# instrument numbers are twelve digits and 29,267 are eleven. The token is read
# where it matches that shape and is kept UNVERIFIED: Dallas County's clerk
# search has not been read here, so no county rule calls it a file number, and
# the legal line it came out of stays private like every other district legal.
DCAD_MEMBER = "ACCOUNT_INFO.CSV"
DCAD_INT = re.compile(r"\bINT(\d{6,20})\b")
DCAD_DD = re.compile(r"\bDD(\d{8})\b")
DCAD_DIVISIONS = ("RES", "COM")          # BPP is business personal property, not a parcel


def read_dcad(zip_path: str, county: str):
    """DCAD<year>_CURRENT.zip's ACCOUNT_INFO.CSV, streamed from the zip — the
    member is 337 MB and is never extracted. One record per account: the
    instrument number and deed date the district printed in its legal lines,
    with DEED_TXFR_DATE, the district's own transfer date, kept as a district
    update date and never read as the deed's date."""
    z = zipfile.ZipFile(zip_path)
    name = next((n for n in z.namelist() if os.path.basename(n).upper() == DCAD_MEMBER), None)
    if not name:
        z.close()
        raise SystemExit(f"{os.path.basename(zip_path)}: no {DCAD_MEMBER} inside — not a DCAD export")
    with io.TextIOWrapper(z.open(name), encoding="latin-1", newline="") as fh:
        for r in csv.DictReader(fh):
            if (r.get("DIVISION_CD") or "").strip().upper() not in DCAD_DIVISIONS:
                continue
            acct = (r.get("ACCOUNT_NUM") or "").strip()
            legals = [(r.get(f"LEGAL{i}") or "").strip() for i in range(1, 6)]
            joined = " ".join(x for x in legals if x)
            mi, md = DCAD_INT.search(joined), DCAD_DD.search(joined)
            txfr = (r.get("DEED_TXFR_DATE") or "").strip()
            ref = None
            if mi or md or txfr:
                ref = {"src": "dcad_account"}
                ref.update(classify_id(county, mi.group(1) if mi else ""))
                if md:
                    dated(ref, md.group(1), "cad_deed_date")
                elif txfr:
                    # the district's own transfer date, which its samples run a day
                    # or more after the deed date — never read as the deed's date
                    dated(ref, txfr, "cad_transfer_date")
            ctx = {"transfer_update_date": iso_date(txfr)[0]} if txfr else None
            yield Row({"ACCOUNT_NUM": acct, "GIS_PARCEL_ID": (r.get("GIS_PARCEL_ID") or "").strip()}, acct, ref, joined or None, ctx)
    z.close()


# Collin posts its roll as its parcel layer's attribute table, and that table
# is the PACS property table carrying ArcGIS's ten-character field names. The
# vendor's own layout document (data/taxroll/pacs_appraisal_info_8.0.33.json)
# names deed_book_id char(20), deed_book_page char(20) immediately after it,
# then deed_dt and deed_num char(50); the table carries deed_book_ char(20),
# deed_book1 char(20), deed_num char(50), deed_dt and deed_type_ in that same
# order, which is what those names become when one longer than ten characters
# is cut and the resulting collision is uniquified. The widths, the order and
# the one name that survives whole are the evidence for the mapping; the
# spelling on its own would not be.
DBF_MEMBER = r"\.dbf$"
DBF_BOOK, DBF_PAGE = "deed_book_", "deed_book1"
DBF_WANT = {"PROP_ID", "GEO_ID", "prop_type_", "legal_desc", "legal_de_1", DBF_BOOK, DBF_PAGE, "deed_num", "deed_dt", "deed_type_"}
DBF_TYPES = ("R", "MH", "M", "")                              # the account kinds taxroll_import's read_dbf keeps, so the two agree on the denominator


def read_dbf(zip_path: str, county: str, fh=None):
    """A district's parcel layer with the roll's appraisal columns on it
    (Collin's parcels_with_appraisal_data_R5): one record per account with the
    PACS deed book, page, number, date and type on it. `fh` — a binary stream
    from _remote_file — stands in for the zip on disk when the host streams,
    and neither the 169 MB archive nor the 1.5 GB table it holds is asked of
    the disk. The date column is a DBF date field, eight digits written
    YYYYMMDD, which is the district's own deed date and not a recording
    date."""
    z = None
    if fh is None:
        z = zipfile.ZipFile(zip_path)
        name = next((n for n in z.namelist() if re.search(DBF_MEMBER, n, re.I)), None)
        if not name:
            raise SystemExit(f"{os.path.basename(zip_path)}: no .dbf inside — not a parcel-layer export")
        fh = z.open(name)
    try:
        for r in ti.dbf_rows(fh, DBF_WANT):
            if r.get("prop_type_", "") not in DBF_TYPES:
                continue
            book, page = r.get(DBF_BOOK, ""), r.get(DBF_PAGE, "")
            num, dt, kind = r.get("deed_num", ""), r.get("deed_dt", ""), r.get("deed_type_", "")
            ref = None
            if not (blank_id(book) and blank_id(num) and not dt):
                ref = {"src": "dbf_parcel_layer"}
                ref.update(classify_id(county, num, "deed_number"))
                if not blank_id(book):
                    ref["book"] = book
                    if ref["id_kind"] == "none":
                        ref["id_kind"] = "book_page"
                if not blank_id(page):
                    ref["page"] = page
                dated(ref, dt, "cad_deed_date")
                if kind:
                    ref["type_raw"] = kind
            legal = " ".join(x for x in (r.get("legal_desc", ""), r.get("legal_de_1", "")) if x) or None
            yield Row({"PROP_ID": r.get("PROP_ID", ""), "GEO_ID": r.get("GEO_ID", "")}, r.get("PROP_ID", ""), ref, legal, None)
    finally:
        if z is not None:
            fh.close()
            z.close()


# ---------------------------------------------------------------- the district's GIS parcel layer
# A second kind of DBF: not the roll with a geometry column (Collin's, above)
# but a mapping department's parcel shapefile, whose attribute table some
# districts fill with the deed reference the mapper worked from. The column
# names are the mapper's, cut to ten characters by the shapefile format, so
# they are matched against a table of names SEEN IN A REAL EXPORT — never
# guessed, never matched loosely. Each alias below is followed by the district
# whose table carries it, which is the evidence for reading that column as
# that thing. A table with no name from the identifier or date rows is refused
# rather than read hopefully: three of the five districts that publish a
# parcel shapefile (Chambers, Dawson, Lynn) publish a cadastral layer with no
# deed column at all, and those must come back as "no deed fields", not as
# zero references.
GIS_ALIASES = {
    "prop_id":    ["PARCEL_NUM",  # DeWitt (the county file's key)
                   "PID", "Parcel_Id"],                     # Freestone
    "geo_id":     ["ACCT_NUM",                              # DeWitt
                   "Account"],                              # Freestone
    "book":       ["Volume"],                               # Freestone
    "page":       ["Page"],                                 # Freestone
    "book_page":  ["DEED"],                                 # DeWitt: "622/83", "75/344 OPR"
    "instrument": ["FILE_NUMBE"],                           # DeWitt: the clerk's file number, the district's word
    "deed_date":  ["DEED_DATE", "Deed_Date"],               # DeWitt (D8), Freestone (text)
    "sale_date":  ["Sale_Date"],                            # Freestone
}
# The legal-description lines are taken together rather than one of them: a
# district writes the abstract on one line and the tract on the next.
GIS_LEGAL = ["Legal1", "Legal2", "Legal3", "Legal4", "LEGAL1", "LEGAL2", "LEGAL3", "LEGAL4", "legal_desc"]
GIS_KEY_ROLES = ("prop_id", "geo_id")
GIS_DEED_ROLES = ("book", "page", "book_page", "instrument", "deed_date", "sale_date")
# Columns deliberately NOT read: Name, Careof, Street, City, State, Zip5 (the
# owner and the owner's mailing address, which this pipeline does not keep);
# Clerk_Chg and Map_Last_C (DeWitt's change dates — the column names do not
# say WHICH clerk changed what, so neither is labelled a recording date);
# Reason_Chg ("OWNER CHG" — why the district edited its own record, not an
# instrument type).
BOOK_PAGE = re.compile(r"(\d+)\s*/\s*(\d+)(?:\s*([A-Za-z]{2,5}))?$")


def gis_columns(names: list) -> dict:
    """{role: column} for the roles this table's own field names carry. Exact,
    case-sensitive first and case-insensitive second, against GIS_ALIASES —
    the first alias present wins, so the order above is the preference."""
    lower: dict = {}
    for n in names:                           # first occurrence wins, so the table's own order decides
        lower.setdefault(n.lower(), n)
    out: dict = {}
    for role, aliases in GIS_ALIASES.items():
        for a in aliases:
            c = a if a in names else lower.get(a.lower())
            if c:
                out[role] = c; break
    legal: list = []
    for a in GIS_LEGAL:                       # aliases differ only in case for some districts: one column, read once
        c = lower.get(a.lower())
        if c and c not in legal:
            legal.append(c)
    if legal:
        out["_legal"] = legal
    return out


def read_gis_parcels(zip_path: str, county: str, fh=None):
    """The deed reference a district's GIS parcel layer carries beside the
    account. One reference per feature: the district edits the row when the
    deed under the parcel changes, so the layer holds the CURRENT deed it
    worked from and not a chain. `fh` — a stream from _remote_file — stands in
    for the zip on disk where the host allows it.

    Neither date is a recording date. DEED_DATE / Deed_Date is what the
    district's own column calls the deed's date; Freestone prints a separate
    Sale_Date, kept beside it under other_dates rather than replacing it,
    because they differ on 13,791 of its 20,579 dated rows and neither can be
    dropped for the other."""
    z = None
    if fh is None:
        z = zipfile.ZipFile(zip_path)
        name = next((n for n in z.namelist() if re.search(DBF_MEMBER, n, re.I)), None)
        if not name:
            raise SystemExit(f"{os.path.basename(zip_path)}: no .dbf inside — not a shapefile parcel layer")
        fh = z.open(name)
    cols: dict = {}
    def choose(names: list) -> set:
        cols.update(gis_columns(names))
        # the deed columns first: a cadastral layer carries neither, and "no
        # deed column" is the true reason it is not a deed source
        if not any(r in cols for r in GIS_DEED_ROLES):
            raise SystemExit(f"{county}: the parcel layer's table carries no deed column ({', '.join(names[:12])})")
        if not any(r in cols for r in GIS_KEY_ROLES):
            raise SystemExit(f"{county}: the parcel layer's table names no account column this reads ({', '.join(names[:12])})")
        return set(cols.get("_legal") or []) | {c for r, c in cols.items() if r != "_legal"}
    try:
        for r in ti.dbf_rows(fh, choose):
            g = lambda role: (r.get(cols[role], "") if role in cols else "").strip()   # noqa: E731
            book, page, combined = g("book"), g("page"), g("book_page")
            inst, ddate, sdate = g("instrument"), g("deed_date"), g("sale_date")
            series = None
            if combined:
                m = BOOK_PAGE.fullmatch(combined)
                if m:
                    book, page = book or m.group(1), page or m.group(2)
                    series = m.group(3)
            ref = None
            if not (blank_id(book) and blank_id(inst) and not combined and not ddate and not sdate):
                ref = {"src": "gis_parcel_layer"}
                ref.update(classify_id(county, inst, "file_number"))
                if not blank_id(book):
                    ref["book"] = book
                    if ref["id_kind"] == "none":
                        ref["id_kind"] = "book_page"
                if not blank_id(page):
                    ref["page"] = page
                if series:
                    ref["series_raw"] = series
                if combined and not BOOK_PAGE.fullmatch(combined):
                    # the district's deed-book column with something else in it
                    # (a six-digit number, a name): kept as printed, unread
                    ref["book_page_raw"] = combined
                    ref["book_page_note"] = "not in volume/page form; kept as the district printed it"
                dated(ref, ddate, "cad_deed_date")
                if sdate:
                    if "date" not in ref and "date_raw" not in ref:
                        dated(ref, sdate, "cad_sale_date")
                    elif sdate != ddate:
                        other = dict(date_raw=sdate)
                        iso, why = iso_date(sdate)
                        if iso:
                            other.update(date=iso, date_kind="cad_sale_date")
                        elif why:
                            other["date_note"] = why
                        ref["other_dates"] = [other]
            legal = " ".join(x for x in (r.get(c, "").strip() for c in cols.get("_legal") or []) if x) or None
            yield Row({"prop_id": g("prop_id"), "geo_id": g("geo_id")}, g("prop_id") or g("geo_id"), ref, legal, None)
    finally:
        if z is not None:
            fh.close()
            z.close()


def read_webprop(zip_path: str, county: str):
    z = zipfile.ZipFile(zip_path)
    sale = next((n for n in z.namelist() if os.path.basename(n).lower() == "export_websale.txt"), None)
    prop = next((n for n in z.namelist() if os.path.basename(n).lower() == "export_webprop.txt"), None)
    if not sale:
        raise SystemExit(f"{os.path.basename(zip_path)}: no export_websale.txt inside")
    geo: dict = {}
    if prop:
        for r in _dict_rows(z, prop):
            geo[(r.get("webprop_id") or "").strip()] = ((r.get("webprop_geoid") or "").strip(), (r.get("webprop_desc") or "").strip())
    seen: set = set()
    for r in _dict_rows(z, sale):
        pid = (r.get("websale_id") or r.get("webprop_id") or "").strip()     # the sale table's own id column; export_webprop.txt keys the same value webprop_id
        g, legal = geo.get(pid, ("", ""))
        ref = {"src": "webprop_sale"}
        ref.update(classify_id(county, r.get("websale_instrument") or ""))
        if not blank_id(r.get("websale_deedvol") or ""):
            ref["book"] = r["websale_deedvol"].strip()
            if ref["id_kind"] == "none":
                ref["id_kind"] = "book_page"
        if not blank_id(r.get("websale_deedpage") or ""):
            ref["page"] = r["websale_deedpage"].strip()
        dated(ref, r.get("websale_deeddate") or "", "cad_deed_date")
        sd = (r.get("websale_dt") or "").strip()
        if sd and sd != (r.get("websale_deeddate") or "").strip():
            ref["sale_date_raw"] = sd
        if (r.get("websale_grantor") or "").strip():
            ref["_grantor"] = r["websale_grantor"].strip()
        first = pid not in seen; seen.add(pid)
        yield Row({"webprop_id": pid, "webprop_geoid": g}, pid, ref, legal or None if first else None, None)
    z.close()


READERS = {"pacs": read_pacs_tab, "pacs_fixed": read_pacs_fixed, "pde": read_pde, "webprop": read_webprop, "orion": read_pde, "dcad": read_dcad,
           "dbf": read_dbf, "gis_parcels": read_gis_parcels, "pde_socrata": read_pde_socrata}


# ---------------------------------------------------------------- assembly: the county file's keys, the refs under them
def county_size(county: str, cad_dir: str = CAD) -> int:
    p = os.path.join(cad_dir, f"{county}.json")
    if not os.path.exists(p):
        return 0
    return sum(1 for _ in cadio.iter_records(p))


def all_keys(county: str, cad_dir: str = CAD) -> set:
    p = os.path.join(cad_dir, f"{county}.json")
    if not os.path.exists(p):
        return set()
    return {str(k) for k, _ in cadio.iter_records(p)}


def legal_keys(county: str, rows: list, cad_dir: str = CAD) -> dict:
    """{district account: parcel key} for accounts whose legal description
    text is one-to-one with a county-file record's — the join taxroll_import
    uses for Bell, whose export carries no id the county file holds. Both
    texts come from the same district system; whitespace and case are the
    only normalisation. Recorded on the artifact as the key basis."""
    legals = ti.county_legals(county, cad_dir)
    if not legals:
        return {}
    seen: dict = {}
    for r in rows:
        if r.legal and r.acct:
            seen.setdefault(r.acct, ti.norm_legal(r.legal))
    count: dict = {}
    for a, lg in seen.items():
        count[lg] = count.get(lg, 0) + 1
    return {a: legals[lg] for a, lg in seen.items() if count[lg] == 1 and lg in legals}


MIN_SHARE = 0.02      # below this share of the county's parcels reached, the export's ids are not the county file's keys


def assemble(county: str, rows, keys: set, fixed_key: str | None = None, cad_dir: str = CAD) -> tuple[dict, dict]:
    """Group rows under the county file's parcel key. The id column and form
    are chosen the way taxroll_import chooses them — the one whose values the
    county's keys hold most often — or fixed (HCAD's acct IS the key). A
    district account the county file does not carry is kept under "~<acct>"
    so no reference is lost; the coverage counts read only the matched ones."""
    rows = list(rows)
    keycol, form = fixed_key, "raw"
    hits = 0
    if not fixed_key and keys:
        # spread across the file: Midland's sale table opens with thousands of business-personal accounts whose geo ids are not parcels
        step = max(1, len(rows) // 20000)
        sample = [{c: v for c, v in r.ids.items() if v} for r in rows[::step][:20000]]
        col, form, hits = ti.choose_key(sample, keys)
        if col and ti.enough(hits, len(sample)):
            keycol = col
    keyfn = ti.KEY_FORMS[form] if keycol else None
    by_legal: dict = {}
    basis = f"{keycol} ({form})" if keycol else None
    if keys and (not keycol or hits < MIN_SHARE * len(keys)):
        by_legal = legal_keys(county, rows, cad_dir)
        if len(by_legal) > (hits or 0):
            keycol, keyfn, basis = None, None, "legal description, one to one with the county file's (the export carries no id the county file holds)"
    out: dict = {}
    counts = {"source_rows": len(rows), "refs": 0, "refs_deduped": 0, "refs_by_source": {}, "id_kinds": {}, "id_forms": {}, "date_kinds": {},
              "date_notes": {}, "years": {}, "accounts": 0, "accounts_matched": 0, "accounts_unmatched": 0, "records_without_a_ref": 0}
    accts: dict = {}
    sigs: dict = {}
    for r in rows:
        a = r.acct
        if not a:
            counts["rows_without_an_id"] = counts.get("rows_without_an_id", 0) + 1
            continue
        key = None
        if keyfn and r.ids.get(keycol):
            k = keyfn(r.ids[keycol])
            if k in keys:
                key = k
        elif by_legal and a in by_legal:
            key = by_legal[a]
        if key is None:
            key = "~" + (a or "")
        rec = out.setdefault(key, {"acct": a, "refs": []})
        if rec["acct"] != a:
            if isinstance(rec["acct"], list):
                if a not in rec["acct"]:
                    rec["acct"].append(a)
            elif a and rec["acct"] != a:
                rec["acct"] = [rec["acct"], a]
        accts[a] = key
        if r.legal:
            rec.setdefault("_legal", r.legal)
        if r.ctx:
            for k, v in r.ctx.items():
                rec.setdefault(k, v)
        if r.ref:
            counts["refs"] += 1
            sig = (r.ref.get("src"), r.ref.get("id_raw"), r.ref.get("date_raw"), r.ref.get("book"), r.ref.get("page"), r.ref.get("type_raw"))
            seen_sigs = sigs.setdefault(key, set())
            if sig in seen_sigs:
                counts["refs_deduped"] += 1
                continue
            seen_sigs.add(sig)
            rec["refs"].append(r.ref)
            counts["refs_by_source"][r.ref["src"]] = counts["refs_by_source"].get(r.ref["src"], 0) + 1
            counts["id_kinds"][r.ref.get("id_kind", "none")] = counts["id_kinds"].get(r.ref.get("id_kind", "none"), 0) + 1
            f = r.ref.get("id_form")
            if f:
                counts["id_forms"][f] = counts["id_forms"].get(f, 0) + 1
            dk = r.ref.get("date_kind")
            if dk:
                counts["date_kinds"][dk] = counts["date_kinds"].get(dk, 0) + 1
                y = r.ref["date"][:4]
                counts["years"][y] = counts["years"].get(y, 0) + 1
            dn = r.ref.get("date_note")
            if dn:
                counts["date_notes"][dn] = counts["date_notes"].get(dn, 0) + 1
    for key, rec in out.items():
        rec["refs"].sort(key=lambda x: (x.get("date") or "", x.get("seq") or 0))
        if not rec["refs"]:
            counts["records_without_a_ref"] += 1
    counts["accounts"] = len(accts)
    counts["accounts_matched"] = sum(1 for k in accts.values() if not k.startswith("~"))
    counts["accounts_unmatched"] = counts["accounts"] - counts["accounts_matched"]
    counts["parcels_with_refs"] = sum(1 for k, rec in out.items() if not k.startswith("~") and rec["refs"])
    counts["id_forms"] = dict(sorted(counts["id_forms"].items(), key=lambda kv: -kv[1])[:12])
    ys = sorted(y for y in counts["years"] if y.isdigit())
    counts["years"] = {"first": ys[0] if ys else None, "last": ys[-1] if ys else None, "refs_dated": sum(counts["years"].values())} if ys else {}
    counts["key_column"] = basis
    counts["key_hits_in_sample"] = hits if not fixed_key else None
    counts["joined_by_legal"] = len(by_legal) if by_legal else 0
    return out, counts


def write(county: str, recs: dict, meta: dict, cad_dir: str = CAD) -> str:
    dest = os.path.join(cad_dir, f"{county}.deeds.json")
    body = dict(recs)
    body["_meta"] = dict(meta, county=county, version=VERSION, imported=time.strftime("%Y-%m-%d"), licence=LICENCE,
                         status_word="CAD-reported deed references, unchecked against the county clerk's record")
    os.makedirs(cad_dir, exist_ok=True)
    cadio.write(dest, body, None)
    cadio.compress(dest)
    return dest


def ledger_write(county: str, entry: dict, cad_dir: str = CAD) -> None:
    path = os.path.join(cad_dir, ".deeds.json")
    try:
        with open(path, encoding="utf-8") as fh:
            led = json.load(fh)
    except (OSError, ValueError):
        led = {}
    led[county] = dict(entry, at=time.strftime("%Y-%m-%d %H:%M"))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(led, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)


def sources() -> dict:
    import yaml
    with open(SOURCES, encoding="utf-8") as fh:
        return yaml.safe_load(fh)["counties"]


def deed_sources() -> dict:
    """Counties whose deed reference is published somewhere OTHER than the
    file the tax roll was imported from. DeWitt and Freestone are the case
    this exists for: the roll is a certified-roll CSV with no deed column,
    while the mapping department's parcel shapefile — a separate download on
    the same Data Records page — carries the deed the mapper worked from. An
    entry here overrides the format and the url for deeds only; the tax roll
    keeps reading its own source."""
    import yaml
    if not os.path.exists(DEED_SOURCES):
        return {}
    with open(DEED_SOURCES, encoding="utf-8") as fh:
        return (yaml.safe_load(fh) or {}).get("counties") or {}


def taxroll_format(county: str, cad_dir: str = CAD) -> str | None:
    try:
        with open(os.path.join(cad_dir, ".taxroll.json"), encoding="utf-8") as fh:
            return (json.load(fh).get(county) or {}).get("district")
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- one county
def one(county: str, fetch: bool = False, cad_dir: str = CAD, keep: bool = False, year: int | None = None) -> dict:
    t0 = time.time()
    dsrc = deed_sources().get(county) or {}
    fmt = dsrc.get("format") or ("hcad" if county == "Harris" else "tad" if county == "Tarrant" else taxroll_format(county, cad_dir))
    if fmt in NO_DEED_FORMATS:
        return {"status": "no_deed_fields", "format": fmt, "why": NO_DEED_FORMATS[fmt]}
    if fmt not in DEED_FORMATS:
        return {"status": "no_export", "format": fmt, "why": "no district export this reads was imported for the county (see the tax-roll sweep)"}
    src = dsrc or sources().get(county, {})
    raw_dir = os.path.join(RAW, county.lower().replace(" ", "_"))
    keys = all_keys(county, cad_dir)
    inventory = len(keys)
    meta = {"format": fmt, "source": None, "retrieved": None, "parcel_inventory": inventory}
    workdir = os.path.join(cad_dir, "src", "deeds", county.replace(" ", "_"))
    path = None
    try:
        if fmt == "hcad":
            y = year or int(time.strftime("%Y")) - 1
            if fetch or not os.path.exists(os.path.join(raw_dir, "deeds.txt")):
                fetch_hcad(raw_dir, y)
            with open(os.path.join(raw_dir, "retrieval.meta.json"), encoding="utf-8") as fh:
                rm = json.load(fh)
            meta.update(source=rm["archive"], retrieved=rm["retrieved"], members=rm["members"])
            recs, counts = assemble(county, read_hcad(raw_dir, county), keys, fixed_key="acct")
        elif fmt == "tad":
            if fetch or not os.path.exists(os.path.join(raw_dir, "propertydata_ctx.txt")):
                fetch_tad(raw_dir, src["url"])
            with open(os.path.join(raw_dir, "propertydata_ctx.txt.meta.json"), encoding="utf-8") as fh:
                rm = json.load(fh)
            meta.update(source=rm["source"], retrieved=rm["retrieved"], members={rm["member"]: rm})
            recs, counts = assemble(county, read_tad(raw_dir, county), keys)
        elif fmt == "pacs_fixed" and src.get("url") and not src.get("file") and not zipremote_off():
            # streamed: Travis's export is 3.6 GB inside its zip and the disk is not asked to hold either
            url = src["url"]
            try:
                m = zipremote.find(url, PACS_FIXED_MEMBER)
            except zipremote.NoRanges:
                m = None
            except Exception as e:                                # noqa: BLE001 — a listing that fails falls back to the download
                print(f"    remote listing failed ({type(e).__name__}); downloading whole", flush=True); m = None
            if m is None:
                return one_download(county, fmt, src, keys, inventory, meta, workdir, keep, t0)
            meta.update(source=url, retrieved=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), source_bytes=m["archive_bytes"],
                        member={"name": m["name"], "compressed_bytes": m["csize"], "bytes": m["usize"]}, streamed=True)
            layout, note = pacs_layout_for(pacs_header(url=url))
            meta.update(note)
            if layout is None:
                return _no_layout(fmt, inventory, note)
            recs, counts = assemble(county, read_pacs_fixed(None, county, layout=layout, lines=_remote_lines(url, PACS_FIXED_MEMBER)), keys)
        elif fmt == "pde_socrata":
            # no archive: the table is paged off the district's own portal
            url = src.get("url")
            if not url:
                return {"status": "no_export", "format": fmt, "why": "no url in data/deeds/sources.yaml"}
            meta.update(source=url, retrieved=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), streamed=True)
            recs, counts = assemble(county, read_pde_socrata(url, county), keys, cad_dir=cad_dir)
        elif fmt in ("dbf", "gis_parcels") and src.get("url") and not src.get("file") and not zipremote_off():
            # streamed: Collin's attribute table is 1.5 GB inside a 169 MB zip and the disk holds neither
            url = src["url"]
            try:
                m = zipremote.find(url, DBF_MEMBER)
            except zipremote.NoRanges:
                m = None
            except Exception as e:                                # noqa: BLE001 — a listing that fails falls back to the download
                print(f"    remote listing failed ({type(e).__name__}); downloading whole", flush=True); m = None
            if m is None:
                return one_download(county, fmt, src, keys, inventory, meta, workdir, keep, t0)
            meta.update(source=url, retrieved=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), source_bytes=m["archive_bytes"],
                        member={"name": m["name"], "compressed_bytes": m["csize"], "bytes": m["usize"]}, streamed=True)
            recs, counts = assemble(county, READERS[fmt](None, county, fh=_remote_file(url, DBF_MEMBER)), keys, cad_dir=cad_dir)
        else:
            return one_download(county, fmt, src, keys, inventory, meta, workdir, keep, t0)
        meta.update(counts)
        return finish(county, fmt, recs, counts, meta, inventory, cad_dir, t0)
    except ti.Unreachable as e:
        return {"status": "download_failed", "format": fmt, "why": str(e)[:300]}
    except SystemExit as e:
        return {"status": "failed", "format": fmt, "why": str(e)[:300]}


def zipremote_off() -> bool:
    return bool(os.environ.get("DEEDS_NO_STREAM"))


def finish(county: str, fmt: str, recs: dict, counts: dict, meta: dict, inventory: int, cad_dir: str, t0: float) -> dict:
    if not counts["accounts"]:
        return {"status": "no_rows_read", "format": fmt, "parcel_inventory": inventory,
                "why": ("no account row was read from the export" + (f" — no record was at least {meta.get('layout_record_length') or 0:,} characters, the length of layout {meta.get('layout')} ({meta.get('layout_match')})" if fmt == "pacs_fixed" else "")
                        + f"; rows without an id: {counts.get('rows_without_an_id', 0):,}")}
    if inventory and counts["accounts"] and counts["parcels_with_refs"] < MIN_SHARE * inventory:
        return {"status": "keys_do_not_match", "format": fmt, "parcel_inventory": inventory, "parcels_with_refs": counts["parcels_with_refs"],
                "why": f"the export's ids reach {counts['parcels_with_refs']:,} of the county's {inventory:,} parcels (key {counts['key_column']}) — under the {MIN_SHARE:.0%} floor, so nothing is written",
                **{k: counts[k] for k in ("accounts", "refs")}}
    dest = write(county, recs, meta, cad_dir)
    return {"status": "ok", "format": fmt, "parcel_inventory": inventory, "parcels_with_refs": counts["parcels_with_refs"],
            "share": round(counts["parcels_with_refs"] / inventory, 4) if inventory else None, "refs": counts["refs"],
            "accounts": counts["accounts"], "accounts_unmatched": counts["accounts_unmatched"], "id_kinds": counts["id_kinds"],
            "date_kinds": counts["date_kinds"], "years": counts["years"], "key_column": counts["key_column"], "source": meta["source"],
            "streamed": bool(meta.get("streamed")), "bytes": os.path.getsize(dest), "secs": round(time.time() - t0)}


def one_download(county: str, fmt: str, src: dict, keys: set, inventory: int, meta: dict, workdir: str, keep: bool, t0: float, cad_dir: str = CAD) -> dict:
    """The district's zip downloaded whole (its host answers no range request, or the format needs several members), read, and dropped."""
    path = None
    try:
        from taxroll_sweep import curl_download
        os.makedirs(workdir, exist_ok=True)
        url = src.get("url")
        if True:
            if src.get("file") and os.path.exists(src["file"]):
                path = src["file"]; keep = True
            else:
                if not url:
                    return {"status": "no_export", "format": fmt, "why": "no url in data/taxroll/sources.yaml"}
                import urllib.parse as up
                from taxroll_sweep import is_pcloud_share, pcloud_resolve
                if is_pcloud_share(url):
                    # Brazoria keeps its roll on a pCloud share: the sweep's resolver lists it and names the newest file the registry's pick pattern matches
                    url, picked = pcloud_resolve(url, src.get("pick"))
                    if not url:
                        return {"status": "download_failed", "why": f"{src['url']} — {picked}"}
                name = up.unquote(url.split("/")[-1].split("?")[0]) or "export.zip"
                path = os.path.join(workdir, re.sub(r"[^A-Za-z0-9_.-]", "_", name))
                if not path.lower().endswith(".zip"):
                    path += ".zip"
                import shutil
                free = shutil.disk_usage(workdir).free
                try:
                    remote = zipremote.size(url)
                except Exception:                                 # noqa: BLE001 — no HEAD answer: the download decides
                    remote = 0
                if remote and remote > free - (150 << 20):
                    return {"status": "too_big_for_disk", "format": fmt, "why": f"{remote / 1e6:.0f} MB export against {free / 1e6:.0f} MB free; the host answers no range request, so it cannot be streamed"}
                if not curl_download(up.quote(url, safe=":/?=&%+,()"), path):
                    return {"status": "download_failed", "why": url}
                if not zipfile.is_zipfile(path):
                    return {"status": "download_failed", "why": f"{url} — not a zip (a challenge page, or the file moved)"}
        # A bundle of per-table zips is NOT unnested for the Property Data Export
        # readers: unnest keeps one inner zip, and Orange's Sales table is in a
        # different one from the Orion export the tax roll was read from.
        if fmt not in ("pde", "orion") and ti.sniff(path) == "nested":
            path = ti.unnest(path, workdir)
        meta.update(source=url, retrieved=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), source_bytes=os.path.getsize(path))
        if fmt == "pacs_fixed":
            layout, note = pacs_layout_for(pacs_header(zip_path=path))
            meta.update(note)
            if layout is None:
                return _no_layout(fmt, inventory, note)
            rows = read_pacs_fixed(path, county, layout=layout)
        else:
            rows = READERS[fmt](path, county)
        recs, counts = assemble(county, rows, keys, cad_dir=cad_dir)
        meta.update(counts)
        return finish(county, fmt, recs, counts, meta, inventory, cad_dir, t0)
    except ti.Unreachable as e:
        return {"status": "download_failed", "format": fmt, "why": str(e)[:300]}
    except SystemExit as e:
        return {"status": "failed", "format": fmt, "why": str(e)[:300]}
    finally:
        if path and not keep and os.path.exists(workdir):
            for f in os.listdir(workdir):
                try:
                    os.remove(os.path.join(workdir, f))
                except OSError:
                    pass


def status(cad_dir: str = CAD) -> dict:
    try:
        with open(os.path.join(cad_dir, ".deeds.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county")
    ap.add_argument("--fetch", action="store_true", help="retrieve the district's export again even if the raw files are on disk")
    ap.add_argument("--keep", action="store_true", help="keep a downloaded district zip under cad_local/src/deeds/")
    ap.add_argument("--year", type=int, help="HCAD CAMA year (default: last year)")
    ap.add_argument("--sweep", action="store_true", help="every county whose imported export format carries deed fields")
    ap.add_argument("--only", help="comma-separated counties for --sweep")
    ap.add_argument("--formats", help="comma-separated formats for --sweep (pacs_fixed,pacs,pde,webprop,hcad,tad)")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    if a.status:
        led = status()
        for c, e in sorted(led.items()):
            print(f"{c:14s} {e.get('status'):18s} {e.get('format') or '':10s} {e.get('parcels_with_refs') or '':>8} of {e.get('parcel_inventory') or '':>8}  refs {e.get('refs') or '':>9}  {e.get('why') or ''}")
        print(f"{len(led)} counties in the ledger; {sum(1 for e in led.values() if e.get('status') == 'ok')} with references written")
        return
    counties = []
    if a.sweep:
        led = {}
        try:
            with open(os.path.join(CAD, ".taxroll.json"), encoding="utf-8") as fh:
                led = json.load(fh)
        except (OSError, ValueError):
            pass
        fmts = set(a.formats.split(",")) if a.formats else set(DEED_FORMATS)
        for c, e in sorted(led.items()):
            if e.get("status") == "ok" and e.get("district") in fmts:
                counties.append(c)
        for c in ("Harris", "Tarrant"):
            if ("hcad" in fmts or "tad" in fmts) and c not in counties and os.path.exists(os.path.join(CAD, f"{c}.json")):
                counties.append(c)
        # a county whose deed source is not the file its roll came from: the
        # ledger records the roll's format (cert_csv), which carries no deed
        # column, so the sweep would pass it over
        for c, e in sorted(deed_sources().items()):
            if e.get("format") in fmts and c not in counties and os.path.exists(os.path.join(CAD, f"{c}.json")):
                counties.append(c)
        if a.only:
            want = {x.strip() for x in a.only.split(",")}
            counties = [c for c in counties if c in want]
    elif a.county:
        counties = [a.county]
    else:
        ap.error("--county or --sweep")
    for c in counties:
        print(f"{c}:", flush=True)
        r = one(c, fetch=a.fetch, keep=a.keep, year=a.year)
        ledger_write(c, r)
        print("  " + json.dumps(r, sort_keys=True)[:600], flush=True)


if __name__ == "__main__":
    main()
