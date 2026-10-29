#!/usr/bin/env python3
"""
field_dictionary — every parcel.* field the intake passes stamp, from the
passes' own docstrings, and every site line computed when a site is rendered,
from the line functions' own docstrings, as one reference page:

    python3 platform/bulk/field_dictionary.py            # writes platform/docs/site-fields.md

Each pass documents its fields at the top of its module as
    parcel.field_name      what it is
lines (continuations indented deeper). This script collects them, notes
which fields travel with the site document (sitelines.SITE_FIELDS — the vet
files, the lead exports and the parcels.site JSONB column) and writes the
table. The site lines (sitelines.LINES) are not stamped on the record: each
is written at render time from the fields and from the stores its reader
opens, and the page lists them after the fields with the first paragraph of
each function's docstring. Run it after adding a pass or a line; the page is
generated, not hand-edited.
"""
from __future__ import annotations
import glob, inspect, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BULK = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "platform", "etl")); sys.path.insert(0, BULK)
DEST = os.path.join(ROOT, "platform", "docs", "site-fields.md")
# A field line is `parcel.name` (or a / -joined group of them) at exactly four
# spaces, with its description on the same line or on the continuations below.
# The separator was two spaces, which sounds harmless and silently dropped 21
# fields: these blocks align descriptions in a column, so the LONGEST name in
# any block necessarily leaves one space, and a name too long for the column
# leaves none at all. Both are the format working as intended, not sloppiness.
# One space is enough because the four-space indent already separates a field
# line from prose; test_etl asserts no `parcel.` line goes unparsed and that
# no field arrives without a description, which is what the strict rule was
# really guarding against.
FIELD_RE = re.compile(r"^\s{4}(parcel\.[A-Za-z0-9_]+(?:\s*/\s*parcel\.[A-Za-z0-9_]+)*)(?:\s+(\S.*?))?\s*$")
CONT_RE = re.compile(r"^\s{20,}(\S.*\S)\s*$")


def fields_of(path: str) -> list:
    """[(field, description)] from the module docstring's field lines."""
    with open(path, encoding="utf-8") as fh:
        src = fh.read()
    m = re.match(r'(?s)^(?:#[^\n]*\n)*\s*(?:"""|\'\'\')(.*?)(?:"""|\'\'\')', src)
    if not m:
        return []
    out, cur = [], None
    for line in m.group(1).splitlines():
        fm = FIELD_RE.match(line)
        if fm:
            names = [n.strip() for n in fm.group(1).split("/")]
            cur = [names, fm.group(2) or ""]
            out.append(cur)
            continue
        cm = CONT_RE.match(line)
        if cm and cur is not None:
            cur[1] = (cur[1] + " " + cm.group(1)).strip()
        elif line.strip() == "" or not line.startswith(" " * 8):
            cur = None
    return [(n, d) for names, d in out for n in names]


def site_lines() -> list:
    """[(key, function name, the first paragraph of its docstring)] for every
    row of sitelines.LINES, in the registry's order; [] if it cannot load."""
    try:
        from sitelines import LINES
    except Exception:
        return []
    out = []
    for key, fn in LINES.items():
        doc = inspect.cleandoc(fn.__doc__ or "")
        out.append((key, fn.__name__, re.sub(r"\s+", " ", doc.split("\n\n")[0]).strip()))
    return out


def render() -> tuple[str, int, int, int]:
    """(page text, fields, modules, fields in the site document) — no write, so
    a test can compare the committed page against what this would produce."""
    try:
        from sitelines import SITE_FIELDS
    except Exception:
        SITE_FIELDS = ()
    try:
        from intake_chain import PASSES, ORDER
    except Exception:
        PASSES, ORDER = {}, []
    module_of = {p: PASSES[p][0] for p in ORDER if p in PASSES}
    seen, sections = set(), []
    for p in ORDER:
        path = os.path.join(BULK, module_of.get(p, ""))
        if not os.path.exists(path):
            continue
        rows = [(f, d) for f, d in fields_of(path) if f not in seen]
        seen.update(f for f, _ in rows)
        if rows:
            sections.append((p, os.path.basename(path), rows))
    # Modules that stamp a parcel.* field without being an intake pass. The
    # sweep below finds every *_bulk.py; a repair is not a pass and does not
    # carry that suffix, and its fields are no less real for it —
    # county_repair writes the county-geometry verdict onto records already
    # loaded, and the launch gate reads it out of the index.
    EXTRA = ("county_repair.py", os.path.join(ROOT, "platform", "etl", "stratmap_convert.py"),
             # the acquisition acreage the inventory stamps (--stamp-cad)
             os.path.join(ROOT, "platform", "etl", "county_inventory.py"),
             # the statewide large-tract pull (identity, measured acreage, land-use class)
             "large_tracts.py")
    others = []
    for path in [e if os.path.isabs(e) else os.path.join(BULK, e) for e in EXTRA] \
            + sorted(glob.glob(os.path.join(BULK, "*_bulk.py"))):
        if os.path.basename(path) in module_of.values() or not os.path.exists(path):
            continue
        rows = [(f, d) for f, d in fields_of(path) if f not in seen]
        seen.update(f for f, _ in rows)
        if rows:
            others.append((os.path.basename(path)[:-3], os.path.basename(path), rows))
    total = sum(len(r) for _, _, r in sections + others)
    lines_ = site_lines()
    lines = ["# Site fields", "",
             "Every `parcel.*` field the intake passes stamp onto a county record in `cad_local/`, "
             "in the order the chain runs the passes, with the sentence each pass's own docstring gives it. "
             "**site** marks a field that travels with the site document (`sitelines.SITE_FIELDS`): into the "
             "vet files, the lead exports and the `parcels.site` JSONB column. Generated by "
             "`platform/bulk/field_dictionary.py` — re-run it after adding a pass.", "",
             f"{total} fields across {len(sections) + len(others)} modules, and {len(lines_)} site lines.", ""]
    for name, module, rows in sections + others:
        lines += [f"## {name} — `{module}`", "", "| field | site | what it is |", "|---|:---:|---|"]
        for f, d in rows:
            lines.append(f"| `{f}` | {'✓' if f in SITE_FIELDS else ''} | {d.replace('|', '/')} |")
        lines.append("")
    lines += ["## Site lines — `platform/etl/sitelines.py`", "",
              "Every row of `sitelines.LINES`, in the registry's order. A site line is not stamped on the record: it is "
              "written when a site is rendered (the map popup, the leads export, the portal's sections) from the fields "
              "above and from the stores its reader opens, so it is always as current as those stores. The sentence is "
              "the first paragraph of the line function's own docstring.", "",
              "| line | function | what it says |", "|---|---|---|"]
    for key, fn, doc in lines_:
        lines.append(f"| `{key}` | `{fn}` | {doc.replace('|', '/')} |")
    lines.append("")
    in_site = sum(1 for _, _, r in sections + others for f, _ in r if f in SITE_FIELDS)
    return "\n".join(lines), total, len(sections) + len(others), in_site


def main() -> None:
    text, total, modules, in_site = render()
    with open(DEST, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"{DEST}: {total} fields, {modules} modules, {in_site} in the site document")


if __name__ == "__main__":
    main()
