#!/usr/bin/env python3
"""
pacs_layout — the PACS Appraisal Export layouts, one per version, and the
rule that picks the layout an export was written in.

The legacy PACS export (APPRAISAL_INFO.TXT and its companions; Harris Govern /
True Automation) is fixed width, and its field positions belong to a LAYOUT
VERSION the vendor revises — 8.0.30 (version date 12/20/2022), 8.0.31
(8/18/2025), 8.0.33 … Across every pair of layouts held, the vendor keeps ONE FIELD GRID: every
span (start, length) of the older version is a span of the newer one at the
same place, what the newer version adds begins past the older's record
length, and the only in-place change is a RENAME — 8.0.22's eleven
`*_deferral_date` fields are `filler` in 8.0.30 and its four `dis_*` fields
are `dstr_*`. `extends()` measures that on the layouts held rather than
assuming it, and `diff()` reports the renames separately from a field that
actually moved.

Which version wrote an export is printed by the export itself:
APPRAISAL_HEADER.TXT, one 244-character record, carries "Export Version"
("Export OCX version number") at columns 175–184 — "8.0.0.30" — beside the
PACS application version at 165–174 ("8.50.2.11"). The layout document for
"8.0.0.NN" is the one the districts post as "Appraisal Export Layout -
8.0.NN.xlsx": Galveston's and Victoria's exports say 8.0.0.30 and carry the
8.0.30 spreadsheet, whose record is 9,247 characters, the length of every
record in those files; Kimble's says 8.0.0.31 and its records are 9,262
characters, the 8.0.31 spreadsheet's length. An export whose version has no
document held is NOT read at another version's positions unless every layout
held agrees with every other on the positions of the fields they share and
the held layout is the older one (its fields exist in the newer export, at
the same positions, by the vendor's own change letters) — and the reader
still requires every record to be at least that layout long.

    python3 platform/etl/pacs_layout.py --xlsx "cad_local/src/taxroll/Galveston/Appraisal Export Layout - 8.0.30.xlsx" --version 8.0.30 --posted-by "Galveston CAD, inside its 2025 export zip"
    python3 platform/etl/pacs_layout.py --pdf "cad_local/src/taxroll/_layouts/Appraisal-Export-Layout-8.0.22.pdf" --version 8.0.22 --posted-by "Brazos CAD"   # the same document as a PDF (pdftotext -layout)
    python3 platform/etl/pacs_layout.py --status                 # the layouts held: version, fields, record length
    python3 platform/etl/pacs_layout.py --diff 8.0.30 8.0.33     # what the two layouts share, and the first position where they differ
Writes data/taxroll/pacs_appraisal_info_<version>.json in the shape
taxroll_import reads (version, source, file, record_length, fields[name,
start, len, type, desc]) plus the header file's own fields.
"""
from __future__ import annotations
import argparse, glob, json, os, re
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIR = os.path.join(ROOT, "data", "taxroll")
PREFIX = "pacs_appraisal_info_"
HEADER_MEMBER = r"APPRAISAL_HEADER\.TXT$"
# APPRAISAL_HEADER.TXT as the layout documents define it (File #1, APPR_HDR.TXT): 1-based start, length.
# The operator's login (145–164) is a person's name and is not read.
HEADER_FIELDS = {"run": (1, 16), "description": (17, 40), "year": (57, 4), "supplement": (61, 4), "entity": (65, 10),
                 "office": (115, 30), "pacs_version": (165, 10), "export_version": (175, 10), "value_option": (185, 10)}
DEFAULT = "8.0.33"


def header_fields(text: str) -> dict:
    line = text.splitlines()[0] if text and text.strip() else ""
    return {k: line[s - 1:s - 1 + n].strip() for k, (s, n) in HEADER_FIELDS.items()}


def layout_version(export_version: str | None) -> str | None:
    """"8.0.0.30" (the header's Export Version) -> "8.0.30" (the layout document's version); None for anything else."""
    m = re.fullmatch(r"(\d+)\.(\d+)\.0\.(\d+)", (export_version or "").strip())
    return f"{m.group(1)}.{m.group(2)}.{m.group(3)}" if m else None


def _key(v: str) -> tuple:
    return tuple(int(x) for x in v.split("."))


def layouts(directory: str = DIR) -> dict:
    out = {}
    for p in glob.glob(os.path.join(directory, PREFIX + "*.json")):
        v = os.path.basename(p)[len(PREFIX):-len(".json")]
        if re.fullmatch(r"\d+(\.\d+)+", v):
            out[v] = p
    return dict(sorted(out.items(), key=lambda kv: _key(kv[0])))


def load(version: str, directory: str = DIR) -> dict:
    with open(layouts(directory)[version], encoding="utf-8") as fh:
        return json.load(fh)


def positions(layout: dict) -> dict:
    """name -> (start, len). A name the vendor uses twice in one layout keeps
    its LAST position, as taxroll_import's slices do; `diff` keys on the
    name and its occurrence so a repeat is still compared."""
    return {f["name"]: (f["start"], f["len"]) for f in layout["fields"]}


def _occurrences(layout: dict) -> dict:
    seen, out = {}, {}
    for f in layout["fields"]:
        k = seen.get(f["name"], 0); seen[f["name"]] = k + 1
        out[(f["name"], k)] = (f["start"], f["len"])
    return out


def diff(a: dict, b: dict) -> dict:
    """What two layouts share and where they part: the fields at the same
    position in both, the fields one has and the other lacks, the shared
    fields that moved, the last column through which they agree and the
    first column where they differ."""
    pa, pb = _occurrences(a), _occurrences(b)
    same = [n for n in pa if n in pb and pa[n] == pb[n]]
    moved = [{"name": n[0] if n[1] == 0 else f"{n[0]}#{n[1] + 1}", a["version"]: pa[n], b["version"]: pb[n]} for n in pa if n in pb and pa[n] != pb[n]]
    only_a = [n[0] if n[1] == 0 else f"{n[0]}#{n[1] + 1}" for n in pa if n not in pb]
    only_b = [n[0] if n[1] == 0 else f"{n[0]}#{n[1] + 1}" for n in pb if n not in pa]
    pa = {(n[0] if n[1] == 0 else f"{n[0]}#{n[1] + 1}"): v for n, v in pa.items()}
    pb = {(n[0] if n[1] == 0 else f"{n[0]}#{n[1] + 1}"): v for n, v in pb.items()}
    same = [(n[0] if n[1] == 0 else f"{n[0]}#{n[1] + 1}") for n in same]
    moved = [dict(m) for m in moved]
    firsts = [pa[n][0] for n in only_a] + [pb[n][0] for n in only_b] + [min(pa[m["name"]][0], pb[m["name"]][0]) for m in moved]
    first_diff = min(firsts) if firsts else None
    agree_through = max((pa[n][0] + pa[n][1] - 1 for n in same if first_diff is None or pa[n][0] + pa[n][1] - 1 < first_diff), default=0)
    ga, gb = grid(a), grid(b)
    by_span_b = {(f["start"], f["len"]): f["name"] for f in b["fields"]}
    renamed = [{"span": [f["start"], f["len"]], a["version"]: f["name"], b["version"]: by_span_b[(f["start"], f["len"])]}
               for f in a["fields"] if (f["start"], f["len"]) in by_span_b and by_span_b[(f["start"], f["len"])] != f["name"]]
    return {"a": a["version"], "b": b["version"], "shared_same_position": len(same), "moved": moved,
            "only_in_a": only_a, "only_in_b": only_b, "agree_through_column": agree_through, "first_differing_column": first_diff,
            "renamed_in_place": renamed, "spans_only_in_a": sorted(ga - gb), "spans_added_past_the_end": sum(1 for s, _ in gb - ga if s > a["record_length"]),
            "extends": extends(a, b),
            "append_only": not moved and not only_a and all(pb[n][0] > agree_through for n in only_b)}


def append_only(older: dict, newer: dict) -> bool:
    """True when every field of the older layout sits at the same position in
    the newer one, under the same name, and the newer one's extra fields all
    follow — the shape the vendor's change letters describe. `extends` is the
    weaker property that also allows a rename in place."""
    return diff(older, newer)["append_only"]


def grid(layout: dict) -> set:
    return {(f["start"], f["len"]) for f in layout["fields"]}


def extends(older: dict, newer: dict) -> bool:
    """True when the newer layout keeps the older one's FIELD GRID: every
    (start, length) of the older version is a span of the newer one, and
    every span the newer one adds begins past the older's record length. A
    field renamed in place (8.0.22's `ov65_deferral_date` is `filler` in
    8.0.30) satisfies this; a field that moved does not. This is what makes
    it safe to cut an export at another version's positions — the names the
    reader asks for are checked separately, by `agree_on`."""
    ga, gb = grid(older), grid(newer)
    return ga <= gb and all(s > older["record_length"] for s, _ in gb - ga)


def agree_on(names, versions=None, directory: str = DIR) -> dict:
    """Where each named field sits in every layout held: {name: {version:
    (start, len) or None}}. The readers' fields must answer the same span in
    every version, or an export of one version cannot be cut at another's
    positions."""
    held = {v: positions(load(v, directory)) for v in (versions or layouts(directory))}
    return {n: {v: p.get(n) for v, p in held.items()} for n in names}


def pick(version: str | None, directory: str = DIR) -> tuple[dict | None, str]:
    """The layout to read an export with, and how it was chosen (a sentence
    the ledger keeps): the export's own version when its document is held;
    else the newest held version BELOW it, only if the held layouts are
    append-only extensions of one another (measured here, not assumed); the
    default when the export has no header to say; none when only newer
    layouts are held — an older export is never read at newer positions."""
    held = layouts(directory)
    if not held:
        return None, "none-held (no layout document under data/taxroll)"
    if version is None:
        v = DEFAULT if DEFAULT in held else list(held)[-1]
        return load(v, directory), f"default {v} (the export has no APPRAISAL_HEADER.TXT to say its version; checked by the year and flag fields only)"
    if version in held:
        return load(version, directory), "exact"
    older = [v for v in held if _key(v) < _key(version)]
    if not older:
        return None, f"none-held (the export's {version} is older than every layout held — {', '.join(held)} — and an older export is not read at newer positions)"
    chain = [load(v, directory) for v in held]
    if all(extends(x, y) for x, y in zip(chain, chain[1:])):
        return load(older[-1], directory), f"older-held ({older[-1]} read for a {version} export: every layout held keeps the last one's field grid, adding only past the end, so the shared fields sit at the same positions)"
    return None, f"none-held (the export's {version} has no document, and the layouts held do not keep one field grid, so no other version's positions are trusted)"


# A field row of the vendor's table, as `pdftotext -layout` prints it: the
# name may hold spaces ("Run Date / Time"), then the SQL datatype (or the
# word "filler", which the vendor uses for a reserved span), then start, end
# and length, then the description.
PDF_ROW = re.compile(r"^\s*(\S.*?)\s+((?:char|varchar|nchar|nvarchar|int|bigint|smallint|tinyint|numeric|decimal|money|real|float|bit|datetime|date|filler)(?:\s*\(\s*\d+\s*(?:,\s*\d+\s*)?\))?)\s+(\d+)\s+(\d+)\s+(\d+)\s*(.*)$", re.I)


def _pdf_rows(pdf: str) -> list:
    """The vendor's layout as a PDF (some districts post it that way) read
    with `pdftotext -layout` into the same six columns the spreadsheet has.
    A line that is not a field row and not a section title is dropped — page
    furniture, the programmer's notes — and the contiguity check downstream
    is what proves nothing wanted was dropped with it."""
    import subprocess
    out = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, check=True).stdout.decode("utf-8", "replace")
    rows = []
    for line in out.splitlines():
        t = line.strip()
        if t.startswith("File #") or "Version Date:" in t:
            rows.append([t, "", "", "", "", ""])
            continue
        m = PDF_ROW.match(line)
        if m:
            name, typ, st, en, ln, desc = m.groups()
            rows.append([name.strip(), re.sub(r"\s+", "", typ), st, en, ln, desc.strip()])
        elif re.match(r"^\s*Field Name\s+Datatype\s+Start\s+End\s+Length", line, re.I):
            rows.append(["Field Name", "Datatype", "Start", "End", "Length", "Description"])
    return rows


def convert(xlsx: str | None = None, version: str = "", posted_by: str = "", pdf: str | None = None) -> dict:
    """The vendor's "Appraisal Export Layout - <version>" (one sheet, "PACS
    File Layout": a section per file with a Field Name / Datatype / Start /
    End / Length / Description table), as a spreadsheet or as a PDF -> the
    JSON layout of APPRAISAL_INFO.TXT, checked contiguous, with the header
    file's fields."""
    if pdf:
        rows = _pdf_rows(pdf)
        blank_ends = False
    else:
        if not xlsx:
            raise SystemExit("pacs_layout: give the layout as a spreadsheet or as a PDF")
        import openpyxl
        wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        rows = [[("" if v is None else str(v).strip()) for v in r[:6]] for r in ws.iter_rows(values_only=True)]
        wb.close()
        blank_ends = True
    src = os.path.basename(pdf or xlsx or "")
    vdate = next((c.split("Version Date:", 1)[1].strip() for r in rows[:40] for c in r if "Version Date:" in c), None)

    def section(title_re: str) -> list:
        i = next((i for i, r in enumerate(rows) if re.search(title_re, r[0])), None)
        if i is None:
            raise SystemExit(f"{src}: no section titled {title_re!r}")
        h = next((j for j in range(i, min(i + 60, len(rows))) if [x.lower() for x in rows[j][:5]] == ["field name", "datatype", "start", "end", "length"]), None)
        if h is None:
            raise SystemExit(f"{src}: no Field Name / Datatype / Start / End / Length table under {title_re!r}")
        out = []
        for r in rows[h + 1:]:
            if not any(r):
                if out and blank_ends:
                    break
                continue
            if r[0].startswith("File #"):
                break
            try:
                s, e, n = int(float(r[2])), int(float(r[3])), int(float(r[4]))
            except ValueError:
                continue
            if e != s + n - 1:
                raise SystemExit(f"{src}: {r[0]} starts at {s}, ends at {e}, length {n} — the columns disagree")
            out.append({"name": r[0], "start": s, "len": n, "type": r[1], "desc": re.sub(r"\s+", " ", r[5])[:80]})
        for a, b in zip(out, out[1:]):
            if b["start"] != a["start"] + a["len"]:
                raise SystemExit(f"{src}: {a['name']} ends at {a['start'] + a['len'] - 1} and {b['name']} starts at {b['start']} — a gap the reader would not know about")
        return out

    hdr = section(r"^File #1: Header File \(APPRAISAL_HEADER\.TXT\)")
    fields = section(r"^File #2: Property \(APPRAISAL_INFO\.TXT\)")
    if fields[0]["name"] != "prop_id" or fields[0]["start"] != 1:
        raise SystemExit(f"{src}: the property table does not start with prop_id at column 1")
    ev = next((f for f in hdr if f["name"] == "Export Version"), None)
    if not ev or (ev["start"], ev["len"]) != HEADER_FIELDS["export_version"]:
        raise SystemExit(f"{src}: the header file's Export Version is not at columns 175–184 as this module reads it ({ev})")
    return {"version": version,
            "source": f"PACS Appraisal Export Layout {version} (Harris Govern / True Automation), version date {vdate}, as posted by {posted_by} ({src})",
            "file": "APPRAISAL_INFO.TXT", "record_length": fields[-1]["start"] + fields[-1]["len"] - 1, "fields": fields,
            "header_file": {"file": "APPRAISAL_HEADER.TXT", "record_length": hdr[-1]["start"] + hdr[-1]["len"] - 1, "fields": hdr}}


def write(layout: dict, directory: str = DIR) -> str:
    dest = os.path.join(directory, f"{PREFIX}{layout['version']}.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(layout, fh, indent=1)
        fh.write("\n")
    return dest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xlsx"); ap.add_argument("--pdf"); ap.add_argument("--version"); ap.add_argument("--posted-by", default="an appraisal district, inside its export zip")
    ap.add_argument("--status", action="store_true"); ap.add_argument("--diff", nargs=2, metavar=("A", "B"))
    a = ap.parse_args()
    if a.xlsx or a.pdf:
        if not a.version:
            ap.error("--version (the layout document's version, e.g. 8.0.30)")
        lay = convert(a.xlsx, a.version, a.posted_by, pdf=a.pdf)
        dest = write(lay)
        print(f"{dest}: {len(lay['fields'])} fields, record {lay['record_length']:,} characters; header {len(lay['header_file']['fields'])} fields")
        return
    if a.diff:
        d = diff(load(a.diff[0]), load(a.diff[1]))
        print(json.dumps(d, indent=1))
        return
    held = layouts()
    for v in held:
        lay = load(v)
        print(f"{v:8s} {len(lay['fields']):4d} fields  record {lay['record_length']:>6,}  {lay['source'][:110]}")
    vs = list(held)
    for x, y in zip(vs, vs[1:]):
        d = diff(load(x), load(y))
        print(f"  {x} -> {y}: one field grid: {d['extends']} ({len(d['only_in_b'])} spans added, all past column {load(x)['record_length']:,}; "
              f"{len(d['renamed_in_place'])} renamed in place; {len(d['moved'])} moved; append-only: {d['append_only']})")


if __name__ == "__main__":
    main()
