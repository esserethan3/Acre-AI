"""The water gap inventory: what is held, what is rendered, and what a coverage
number that is not 254 actually MEANS.

WHY THIS EXISTS. The county matrix says about a third of the 254 counties have a
reservoir row. Read cold that looks like two thirds of the state missing. It is
not — most counties do not contain a major reservoir, so the count is the
complete answer. Elsewhere a number genuinely is a gap. The difference is a
judgement, and a judgement that is not written down gets re-made differently
every time somebody reads the table.

So every dataset in the matrix carries a declaration in data/water/gaps.yaml
saying which of these its absent counties are, and **this builder refuses to
write anything if one is missing**. A new layer cannot arrive without an
explanation of what its own blank cells mean.

    COMPLETE        every county that can have one, has one
    NOT_APPLICABLE  the absent counties have nothing to record
    PARTIAL         real work remains — gap type and next action are stated
    MEASURE         the number is a FINDING; counting it as coverage would
                    recast a result as a deficiency
    BLOCKED         the source refused, and we do not bypass access controls
    UNRESEARCHED    nobody has established what is available

WHAT IS MEASURED HERE RATHER THAN DECLARED: the record and county counts come
from the matrix, the freshness state from the freshness report, and whether a
store is RENDERED is established by looking for its filename in the render and
portal modules — not asserted. A store nothing reads is a store whose data
never reaches a reader, and that is the one gap type a coverage matrix cannot
show you.

A NOTE TAKES ITS COUNTS FROM ITS ROW (2026-12-15). A declaration used to open
with its count typed out: "95 counties spent a quarter of the record in severe
drought". The store is read again every week, the row moved to 97, and the note
went on saying 95 beside it. Three of the 34 notes that opened with a county
count disagreed with their rows that day, and ten more opened with a record
count a refresh or more behind. A declaration now writes {counties}, {records}
or {without} (254 less the counties) and fill() puts the row's own count there;
{counties:OTHER} and its kin take another row's, and {leaders:5} is the row's
five leading counties with their counts ("Pecos 867, Howard 519, ... and Ward
347"), which a typed list got wrong as soon as two counties changed places. The
builder refuses a note that opens with a county count typed by hand, a brace
that is no placeholder, and a placeholder naming a dataset the matrix does not
have. Other figures inside a note (a breakdown, a source's own total) are still
as the note was written, and the page says so.
"""
from __future__ import annotations
import argparse, datetime as dt, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WATER = os.path.join(ROOT, "data", "water")
DECL = os.path.join(WATER, "gaps.yaml")
COVERAGE = os.path.join(WATER, "county_coverage.json")
FRESHNESS = os.path.join(WATER, "freshness.json")
OUT_MD = os.path.join(ROOT, "platform", "docs", "water-gaps.md")
OUT_JSON = os.path.join(WATER, "gaps.json")
# Two ways a store reaches a reader, and they are different claims:
#   RENDER  a module under platform/etl or platform/portal reads the store at
#           render time and puts it on a line or a page.
#   STAMP   a pass under platform/bulk reads it and writes parcel fields, which
#           the render modules then read. The store is one step further back but
#           its numbers still reach a person.
# Only "neither" is a gap. The first cut of this scanned the render directories
# alone and reported gwdb_wells as read by nothing -- which is exactly the error
# this whole document exists to prevent, made by the document's own builder.
RENDER_DIRS = (os.path.join(ROOT, "platform", "etl"), os.path.join(ROOT, "platform", "portal"))
STAMP_DIRS = (os.path.join(ROOT, "platform", "bulk"),)
# WHAT COUNTS AS A WATER DATASET, and why the scope has to be enumerated rather
# than assumed. The datasets below come from the county coverage matrix, whose
# stores are data/water/*.json -- so scoping this page to the matrix scoped it to
# one directory. Water data does not all live there. The modeled available
# groundwater is a CSV under data/mag/, the GWDB observation store is parquet
# under data/gwdb/, the well inventory and the public-water-system store have
# directories of their own, and about twenty of the shared overlays are water
# layers. The first version of this page published "62 datasets" while the
# modeled available groundwater -- acquired, parsed, and rendered on the
# groundwater-planning line since before this page existed -- appeared nowhere in
# it, and nothing in the page disclosed that it could not see it. That is this
# page's own defect, of the same kind it exists to catch, so the estate is read
# off disk and every file in it has to be declared.
ESTATE_DIRS = ("mag", "gwdb", "pws", "wells")
OVERLAYS = os.path.join(ROOT, "data", "overlays")
VERSION = "water-gaps-2"

STATES = ("COMPLETE", "NOT_APPLICABLE", "PARTIAL", "MEASURE", "BLOCKED", "UNRESEARCHED")
GAP_KINDS = ("acquisition", "parsing", "linkage", "rendering", "source_absence", "access_restriction")
COUNTIES = 254
PLACEHOLDER = re.compile(r"\{(counties|records|without)(?::([A-Za-z0-9_]+))?\}|\{leaders:(\d+)\}")
TYPED_COUNTY_COUNT = re.compile(r"^\s*\d[\d,]*\s+count(?:y|ies)\b")
FILLED = ("why", "next")                              # the declared words a row carries, and so the words filled


def leaders(key: str, matrix: dict, n: int) -> str:
    """The `n` counties holding most of dataset `key`, each with its count, as words: "A 9, B 7 and C 4". Counties
    with none are left out, and a tie is broken by name, so the words are the same on every run."""
    top = sorted(((v.get(key) or 0, c) for c, v in (matrix or {}).items()), key=lambda x: (-x[0], x[1]))[:n]
    words = [f"{c} {v:,}" for v, c in top if v]
    return " and ".join(([", ".join(words[:-1])] if len(words) > 1 else []) + words[-1:])


def fill(text, key: str, per: dict, matrix: dict | None = None):
    """`text` with each placeholder replaced by a count from the county matrix: {counties}, {records} and {without}
    (254 less the counties) are the row's own (`key`), and {counties:OTHER} and its kin are another row's.
    {leaders:N} is the row's N leading counties with their counts. Anything that is not a string comes back as it
    was."""
    if not isinstance(text, str):
        return text

    def put(m):
        if m.group(3):
            return leaders(key, matrix or {}, int(m.group(3)))
        p = per.get(m.group(2) or key) or {}
        c = p.get("counties", 0)
        n = {"counties": c, "records": p.get("records", 0), "without": COUNTIES - c}[m.group(1)]
        return f"{n:,}"
    return PLACEHOLDER.sub(put, text)


def unfillable(datasets: dict, per: dict) -> dict:
    """What fill() cannot make right, by kind: notes that open with a county count typed by hand, declared words
    holding a brace that is no placeholder, and placeholders naming a dataset the matrix does not have."""
    typed = sorted(k for k, d in datasets.items() if TYPED_COUNTY_COUNT.match(str(d.get("why") or "")))
    stray = sorted({k for k, d in datasets.items() for f in FILLED
                    if re.search(r"[{}]", PLACEHOLDER.sub("", str(d.get(f) or "")))})
    unknown = sorted({f"{k} ({m.group(2)})" for k, d in datasets.items() for f in FILLED
                      for m in PLACEHOLDER.finditer(str(d.get(f) or "")) if m.group(2) and m.group(2) not in per})
    return {"typed": typed, "stray": stray, "unknown": unknown}


def _cell(s) -> str:
    """Free text safe to put in a markdown table cell.

    The declarations are YAML folded scalars, so most of them end in a newline
    and several wrap. A newline inside a cell ends the ROW, which put the closing
    pipe of fifteen rows on a line of its own and broke the table wherever the
    prose was longest -- the rows that had the most to say were the ones that
    rendered worst. A literal pipe would split a cell for the same reason."""
    return re.sub(r"\s+", " ", str(s or "")).replace("|", "\\|").strip()


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _sources(dirs, skip_builders: bool = False) -> list:
    """Python sources under dirs, excluding the two kinds that are not readers.

    A BUILDER names the file it writes, so without skip_builders every store
    would look read the moment it existed -- the opposite of what this is for.
    Under platform/bulk the convention is exact: build_*.py produce stores,
    *_bulk.py consume them.

    A TEST names the file it checks, and a test reading a store is not a reader
    putting a number in front of a person. Both were caught here by this
    builder's own unread-store guard rather than by reasoning about it: gaps.json
    first looked read because its builder mentions it, then because test_etl.py
    does.
    """
    out = []
    for d in dirs:
        for dirpath, _dirs, files in os.walk(d):
            for f in files:
                if not f.endswith(".py"):
                    continue
                if f.startswith("test_") or f.endswith("_test.py"):
                    continue
                if skip_builders and f.startswith("build_"):
                    continue
                fp = os.path.join(dirpath, f)
                with open(fp, encoding="utf-8", errors="replace") as fh:
                    out.append((os.path.relpath(fp, ROOT), fh.read()))
    return out


def _fstring_patterns(name: str):
    """Patterns that catch a file a module opens by BUILDING its name.

    waterplan.py opens data/water/swp_<cycle>.json as f"swp_{cycle}.json", so
    the literal "swp_2027.json" appears nowhere and a plain substring scan calls
    it unread. It is not — and the first version of this page published exactly
    that claim about swp_2022.json before the guard forced the question. So a
    store also counts as read where a module names its alphabetic stem beside
    a .json, which is what an f-stringed name looks like in source.

    Each pattern comes with the stem it begins with, which any text it matches
    holds.
    """
    stem = name[:-len(".json")] if name.endswith(".json") else name
    generic = re.sub(r"[0-9]+", "", stem).rstrip("_")
    out = []
    if generic and generic != stem and len(generic) >= 3:
        out.append((generic, re.compile(re.escape(generic) + r"_?\{[^}]*\}" + r"(\.json)?")))
    return out


def readers_of(names) -> dict:
    """Which modules read each named file, measured rather than claimed.

    'We built it' and 'a reader can see it' are different claims and only the
    second puts a number in front of a person. A store read by a bulk pass is
    counted too, because the pass stamps parcel fields the render modules then
    read -- it is one step further back, not unreachable.
    """
    rend = _sources(RENDER_DIRS)
    stamp = _sources(STAMP_DIRS, skip_builders=True)
    out = {}
    for name in names:
        pats = _fstring_patterns(name)
        # The name must START a filename, not sit inside a longer one. Plain
        # substring matching says disposal.py reads data/wells/wells.json,
        # because "wells.json" is inside "disposal_wells.json" -- a reader
        # invented out of a shared suffix, which is the same mistake as joining
        # two records because their names look alike. A left boundary of "not a
        # word character and not a hyphen" fixes it without loosening anything:
        # every real reference is preceded by a quote, a slash or a space.
        lit = re.compile(r"(?<![\w-])" + re.escape(name))

        # A match of either kind holds its own text, the name or the stem, so a source that does not hold it is
        # passed over unsearched: the same modules are found, in about a second for the 175 names where searching
        # every source for every name took 25 (2026-11-16).
        def hits(sources):
            found = []
            for path, text in sources:
                if (name in text and lit.search(text)) or any(stem in text and p.search(text) for stem, p in pats):
                    found.append(os.path.basename(path))
            return found

        out[name] = {"render": hits(rend), "stamp": hits(stamp)}
    return out


def water_store_names() -> list:
    return sorted(n for n in os.listdir(WATER) if n.endswith(".json"))


def estate_files() -> list:
    """Every data file in the water directories that are NOT data/water/.

    raw/ is the download cache, not a store -- what is parsed out of it is the
    store beside it. A *.meta.json is a store's provenance record rather than a
    store, so it is enumerated with its sibling and not on its own."""
    out = []
    for d in ESTATE_DIRS:
        base = os.path.join(ROOT, "data", d)
        if not os.path.isdir(base):
            continue
        for n in sorted(os.listdir(base)):
            if os.path.isdir(os.path.join(base, n)) or n.endswith(".meta.json"):
                continue
            out.append(f"{d}/{n}")
    return out


def overlay_names() -> list:
    if not os.path.isdir(OVERLAYS):
        return []
    return sorted(n[:-len(".geojson")] for n in os.listdir(OVERLAYS) if n.endswith(".geojson"))


def build(out_md: str = OUT_MD, out_json: str = OUT_JSON, carry_from: str | None = None) -> dict:
    import yaml
    with open(DECL, encoding="utf-8") as fh:
        decl = yaml.safe_load(fh) or {}
    datasets = decl.get("datasets") or {}
    cov = _load(COVERAGE)
    meta = cov["meta"]
    per = meta["per_dataset"]
    rows = meta["datasets"]
    matrix = cov.get("counties") or {}

    # THE REFUSAL. A dataset with no declaration means somebody added a layer
    # and left its blank cells to be interpreted by whoever reads the table.
    undeclared = [r["key"] for r in rows if r["key"] not in datasets]
    if undeclared:
        raise SystemExit(
            "REFUSING to write the gap inventory: these datasets are in the county matrix and "
            "carry no declaration in data/water/gaps.yaml, so nothing says what their absent "
            f"counties mean — {', '.join(undeclared)}")
    stale = [k for k in datasets if k not in {r["key"] for r in rows}]
    if stale:
        raise SystemExit(
            "REFUSING to write the gap inventory: these are declared in data/water/gaps.yaml but "
            f"no longer exist in the county matrix — {', '.join(stale)}")
    for k, d in datasets.items():
        if d.get("state") not in STATES:
            raise SystemExit(f"{k}: state {d.get('state')!r} is not one of {STATES}")
        if d["state"] == "PARTIAL":
            if d.get("gap") not in GAP_KINDS:
                raise SystemExit(f"{k}: PARTIAL needs a gap of {GAP_KINDS}, got {d.get('gap')!r}")
            if not (d.get("next") or "").strip():
                raise SystemExit(f"{k}: PARTIAL needs a next executable action")
    # A NOTE TAKES ITS COUNTS FROM ITS ROW, and one that types its own cannot be held to it.
    bad = unfillable(datasets, per)
    if bad["typed"]:
        raise SystemExit(
            "REFUSING to write the gap inventory: these notes open with a county count typed by hand, and nothing "
            "holds a typed count to its row once the store is read again. Write {counties} (or {records}, "
            f"{{without}}) and the row's own count is put there — {', '.join(bad['typed'])}")
    if bad["stray"]:
        raise SystemExit(
            "REFUSING to write the gap inventory: these declarations hold a brace that is no placeholder. The "
            "placeholders are {counties}, {records} and {without}, each of which may name another dataset after a "
            f"colon — {', '.join(bad['stray'])}")
    if bad["unknown"]:
        raise SystemExit(
            "REFUSING to write the gap inventory: these declarations take a count from a dataset the county matrix "
            f"does not have — {', '.join(bad['unknown'])}")

    # THE SECOND REFUSAL: the water estate outside data/water/. A file here is
    # either already a store the matrix points at (gwdb/wells.parquet is), or it
    # carries its own declaration. Nothing is allowed to sit in a water directory
    # unaccounted for, because that is precisely how the modeled available
    # groundwater came to be missing from a page that called itself the water gap
    # inventory.
    estate = decl.get("stores_outside_data_water") or {}
    matrix_stores = {(r.get("store") or "").split(" via ")[0] for r in rows}
    on_disk = estate_files()
    undeclared_estate = [f for f in on_disk if f not in estate and f not in matrix_stores]
    if undeclared_estate:
        raise SystemExit(
            "REFUSING to write the gap inventory: these files sit in a water directory outside "
            "data/water/ and nothing says what they are. Declare each under gaps.yaml's "
            "stores_outside_data_water, or point a county-matrix dataset at it — "
            f"{', '.join(undeclared_estate)}")
    # DECLARED AND NOT PRESENT IS NOT A DEFECT, and making it one broke the
    # build everywhere the data does not live. Most of this estate is gitignored
    # on purpose -- the GWDB parquet, the 191 MB well register, three of the
    # overlays -- so a fresh checkout legitimately has four of these ten files
    # and thirty of the thirty-three overlays. Refusing on absence made this
    # builder unrunnable in CI, and took three tests with it. The direction that
    # actually protects anything is the other one: a file PRESENT and undeclared
    # can be silently omitted, and that still refuses above. Absence is recorded
    # instead, and the committed gaps.json -- built where the data does live --
    # is what carries the empty list that proves nothing has rotted.
    estate_absent = sorted(k for k in estate if k not in set(on_disk))
    # A PARTIAL CHECKOUT CAN STILL WRITE THE FULL INVENTORY'S ROWS. An estate row is built from the file's
    # declaration and from the code that reads it — never from the file's contents — so a machine that lacks a
    # gitignored file can write the row a full build would. --carry-absent-from names the last inventory built where
    # the whole estate WAS on disk; a file it held and this machine lacks is written as a full build would write it,
    # and the meta says which files were carried and from which build, instead of listing them as missing. A prior
    # inventory that was itself built on a partial estate is refused, so absence cannot launder itself forward.
    carried_paths, carried_from_built = [], None
    if carry_from:
        prior = _load(carry_from)
        pdna = (prior.get("meta") or {}).get("declared_but_not_on_disk") or {}
        if pdna.get("stores") or pdna.get("overlays"):
            raise SystemExit(f"{carry_from} was itself built without the whole estate ({pdna}); carry only from a full build")
        prior_paths = {e["path"] for e in prior.get("water_data_outside_data_water") or []}
        carried_paths = [k for k in estate_absent if "data/" + k in prior_paths]
        estate_absent = [k for k in estate_absent if k not in carried_paths]
        # A prior that was itself carried wrote its absent rows as a full build would, so it may be carried again;
        # the date that goes forward is the full build it carried from, not its own, which was no full build
        # (2026-11-13: the inventory of 11-12, carried from 11-10's, would otherwise have named itself).
        pm = prior.get("meta") or {}
        carried_from_built = (pm.get("carried_from_a_full_build") or {}).get("inventory_built") or pm.get("built")
    for k, d in estate.items():
        if d.get("state") not in STATES:
            raise SystemExit(f"{k}: state {d.get('state')!r} is not one of {STATES}")
        if d["state"] == "PARTIAL" and d.get("gap") not in GAP_KINDS:
            raise SystemExit(f"{k}: PARTIAL needs a gap of {GAP_KINDS}, got {d.get('gap')!r}")
        if d["state"] == "PARTIAL" and not (d.get("next") or "").strip():
            raise SystemExit(f"{k}: PARTIAL needs a next executable action")

    # THE THIRD REFUSAL: the shared overlay directory holds both water layers and
    # layers that have nothing to do with water, and only a person can say which
    # is which. Every overlay is classified, so adding one forces that decision
    # instead of letting a new water layer disappear the way MAG did.
    ov = decl.get("overlays") or {}
    ov_water = ov.get("water") or {}
    ov_not = ov.get("not_water") or []
    ov_disk = overlay_names()
    unclassified = [n for n in ov_disk if n not in ov_water and n not in ov_not]
    if unclassified:
        raise SystemExit(
            "REFUSING to write the gap inventory: these overlays are on disk and gaps.yaml does "
            "not say whether they are water layers. Put each under overlays.water with a state, "
            f"or name it under overlays.not_water — {', '.join(unclassified)}")
    overlays_absent = sorted(n for n in list(ov_water) + list(ov_not) if n not in ov_disk)
    carried_overlays = overlays_absent if carry_from else []      # a full build held every one; their rows are declarations
    overlays_absent = [] if carry_from else overlays_absent
    for k, d in ov_water.items():
        if d.get("state") not in STATES:
            raise SystemExit(f"overlay {k}: state {d.get('state')!r} is not one of {STATES}")
        if d["state"] == "PARTIAL" and d.get("gap") not in GAP_KINDS:
            raise SystemExit(f"overlay {k}: PARTIAL needs a gap of {GAP_KINDS}")
        if d["state"] == "PARTIAL" and not (d.get("next") or "").strip():
            raise SystemExit(f"overlay {k}: PARTIAL needs a next executable action")

    fresh = {}
    if os.path.exists(FRESHNESS):
        f = _load(FRESHNESS)
        for r in (f.get("stores") or []):
            fresh[r.get("store") or r.get("name")] = r.get("state") or r.get("status")

    # Every file the matrix points at, whatever its extension or directory, plus
    # every water store on disk. Looking only at data/water/*.json is what made
    # the first cut report gwdb_wells as unread.
    declared_unread = decl.get("stores_without_a_coverage_row") or {}
    names = set(water_store_names())
    for r in rows:
        names.add((r.get("store") or "").split(" via ")[0].split("/")[-1])
    for f in list(on_disk) + carried_paths:
        names.add(f.split("/")[-1])              # modules name the file, not its directory
    names.discard("")
    rend = readers_of(sorted(names))

    by_state = {}
    out_rows = []
    for r in rows:
        k = r["key"]
        d = datasets[k]
        p = per.get(k, {})
        store = (r.get("store") or "").split(" via ")[0].split("/")[-1]
        rd = rend.get(store, {"render": [], "stamp": []})
        # An INTERMEDIATE reaches readers through the store it was rolled up
        # into. The declaration has to name that roll-up and the roll-up has to
        # be read itself, so this is a verified link rather than a claim: a
        # chain of intermediates pointing at each other cannot launder an
        # unread store into a read one.
        via = ((declared_unread.get(store) or {}).get("reaches_readers_through"))
        via_ok = bool(via) and bool((rend.get(via) or {}).get("render")
                                    or (rend.get(via) or {}).get("stamp"))
        if via and not via_ok:
            raise SystemExit(
                f"REFUSING to write the gap inventory: {store} is declared as reaching readers through "
                f"{via}, but {via} is itself read by no render or portal module, so the chain ends nowhere")
        out_rows.append({
            "key": k, "label": r.get("label"), "store": r.get("store"),
            "counties": p.get("counties", 0), "records": p.get("records", 0),
            "state": d["state"], "gap": d.get("gap"), "why": fill(d.get("why"), k, per, matrix),
            "next": fill(d.get("next"), k, per, matrix),
            "rendered_by": sorted(rd["render"]) or None,
            "stamped_by": sorted(rd["stamp"]) or None,
            "reaches_a_reader": bool(rd["render"] or rd["stamp"] or via_ok),
            "reaches_readers_through": via if via_ok else None,
            "freshness": fresh.get(store),
        })
        by_state[d["state"]] = by_state.get(d["state"], 0) + 1

    # A store under data/water/ that NOTHING reads, by either road.
    unread = {n: [] for n in water_store_names()
              if not (rend[n]["render"] or rend[n]["stamp"])}
    # A store nothing reads is explained one of two ways, and BOTH are explicit:
    # it is declared in stores_without_a_coverage_row (a report, a documented
    # refusal — something that should not be rendered), or every dataset the
    # matrix points at it is declared PARTIAL with gap "rendering", which
    # records it as a gap rather than excusing it. Nothing else counts, so an
    # unread store cannot pass by being ignored.
    as_rendering_gap = set()
    for r in rows:
        st = (r.get("store") or "").split(" via ")[0].split("/")[-1]
        d = datasets[r["key"]]
        if d["state"] == "PARTIAL" and d.get("gap") == "rendering":
            as_rendering_gap.add(st)
    for st in sorted(set(unread)):
        pointed_at = [r["key"] for r in rows
                      if (r.get("store") or "").split(" via ")[0].split("/")[-1] == st]
        if pointed_at and not all(
                datasets[k]["state"] == "PARTIAL" and datasets[k].get("gap") == "rendering"
                for k in pointed_at):
            as_rendering_gap.discard(st)
    unexplained = sorted(set(unread) - set(declared_unread) - as_rendering_gap)
    if unexplained:
        raise SystemExit(
            "REFUSING to write the gap inventory: these stores exist under data/water/ and NO "
            "render or portal module reads them. Declare each in gaps.yaml's "
            "stores_without_a_coverage_row, or mark every dataset that points at it PARTIAL with "
            f"gap: rendering so the gap is recorded rather than excused — {', '.join(unexplained)}")

    # The estate outside data/water/, measured the same way as everything else:
    # reach by filename, state by declaration.
    estate_rows = []
    for f in sorted(set(on_disk) | set(carried_paths)):
        base = f.split("/")[-1]
        rd = rend.get(base, {"render": [], "stamp": []})
        d = estate.get(f)
        pointed = sorted(r["key"] for r in rows
                         if (r.get("store") or "").split(" via ")[0] == f)
        estate_rows.append({
            "path": "data/" + f,
            "in_the_county_matrix_as": pointed or None,
            "state": (d or {}).get("state") or (datasets[pointed[0]]["state"] if pointed else None),
            "gap": (d or {}).get("gap"),
            "why": ((d or {}).get("why")
                    or (fill(datasets[pointed[0]]["why"], pointed[0], per, matrix) if pointed else None)),
            "next": (d or {}).get("next"),
            "rendered_by": sorted(rd["render"]) or None,
            "stamped_by": sorted(rd["stamp"]) or None,
            "reaches_a_reader": bool(rd["render"] or rd["stamp"]),
        })

    # The overlays. Reach is NOT measured here and the reason is not a shrug:
    # Overlays.where(lat, lon) returns a hit from EVERY layer in the directory
    # without naming one, so a module can read a layer whose name appears nowhere
    # in its source; and the layer names are ordinary words -- "aquifers",
    # "districts", "cities" -- so scanning for the name produces matches that are
    # not reads. Either error would be manufactured, so the column is absent
    # rather than wrong.
    overlay_rows = [{
        "layer": n, "state": ov_water[n]["state"], "gap": ov_water[n].get("gap"),
        "why": ov_water[n].get("why"), "next": ov_water[n].get("next"),
    } for n in sorted(ov_water)]

    m = {
        "version": VERSION,
        "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "datasets": len(out_rows),
        "by_state": dict(sorted(by_state.items(), key=lambda kv: -kv[1])),
        "stores_on_disk": len(rend),
        "stores_no_module_reads": sorted(unread),
        "stores_unread_and_recorded_as_a_rendering_gap": sorted(set(unread) & as_rendering_gap),
        "what_a_state_means": {
            "COMPLETE": "every county that can have a record, has one",
            "NOT_APPLICABLE": "the counties without a record have nothing to record — the thing is not there",
            "PARTIAL": "real work remains; gap names where it sits and next names the action",
            "MEASURE": "the number is a finding, not coverage; counting it as coverage would recast a result as a deficiency",
            "BLOCKED": "the source refused or would require bypassing an access control, which is not done",
            "UNRESEARCHED": "nobody has established what is available",
        },
        "rendered_is_measured_not_claimed": (
            "A store reaches a reader when its filename appears in a module: under platform/etl or "
            "platform/portal it is read at RENDER time and put on a line; under platform/bulk it is read "
            "by a pass that STAMPS parcel fields the render modules then read, which is one step further "
            "back but still reaches a person. Only neither is a gap. 'We built it' and 'a reader can see "
            "it' are different claims and only the second puts a number in front of somebody. The first "
            "cut of this scanned the render directories alone and reported gwdb_wells — the spine of the "
            "groundwater layer — as read by nothing, which is the very error this page exists to prevent, "
            "made by this page's own builder."),
        "datasets_reaching_no_reader": sorted(r["key"] for r in out_rows if not r["reaches_a_reader"]),
        "water_data_outside_data_water": len(estate_rows),
        "declared_but_not_on_disk": {"stores": estate_absent, "overlays": overlays_absent},
        **({"carried_from_a_full_build": {
            "inventory_built": carried_from_built, "stores": carried_paths, "overlays": carried_overlays,
            "how": ("built on a checkout that lacks these gitignored files; each estate row was written from its "
                    "declaration and from the code that reads it, as a full build writes it, and the last full "
                    "build listed every one as present")}} if carry_from else {}),
        "absence_here_is_not_rot": (
            "Most of this estate is gitignored on purpose — the GWDB parquet, the 191 MB well register and "
            "three of the overlays (districts, protected_areas and zoning) — so a checkout without the data "
            "legitimately lacks those files and those three overlays. A declaration whose file is not present is therefore "
            "recorded rather than refused; refusing on it made this builder unrunnable wherever the data does "
            "not live. What still refuses is the direction that can hide something: a file PRESENT with no "
            "declaration, and an overlay PRESENT that is classified neither way. This list is empty in the "
            "committed gaps.json, which is built where the whole estate is on disk, and that is what shows "
            "nothing has rotted."),
        "water_overlays": len(overlay_rows),
        "overlays_not_water": len(ov_not),
        "the_scope_of_this_page": (
            "Every water dataset held, wherever it lives. The datasets table is the county coverage "
            "matrix, whose stores are data/water/*.json. Water data also sits in data/mag/ (the modeled "
            "available groundwater, a CSV), data/gwdb/ (the observation store, parquet), data/wells/, "
            "data/pws/ and the shared overlay directory, and those are enumerated separately below. The "
            "first version of this page had only the matrix and so published a dataset count that "
            "silently excluded the modeled available groundwater — acquired, parsed and rendered on the "
            "groundwater-planning line the whole time. Nothing in the page disclosed the limit, which is "
            "what made it a defect rather than a scope. Each of those directories is now read off disk "
            "and every file in it must be declared."),
        "overlay_reach_is_not_measured": (
            "Overlays.where(lat, lon) returns hits from every layer in the directory without naming any "
            "of them, so a layer can be read by a module whose source never mentions it; and the layer "
            "names are ordinary words, so searching for the name finds text that is not a read. Both "
            "errors point the same way — towards claiming reach that was not established — so overlay "
            "reach is left unmeasured and said to be, rather than guessed."),
        "the_builder_refuses": (
            "This builder writes nothing if a dataset in the county matrix has no declaration, if a "
            "declaration names a dataset the matrix no longer has, if a PARTIAL lacks a gap type or a next "
            "action, if a store on disk is read by no module and is not declared as deliberately so, or if a note "
            "opens with a county count typed by hand."),
        "a_note_takes_its_counts_from_its_row": (
            "A note's count of its own counties or records is the row's: the declaration writes a placeholder and "
            "the builder puts the count there, so the two cannot disagree after the store is read again. The "
            "counties a note says lead its row are put there from the matrix in the same way. Other figures inside "
            "a note (a breakdown, a source's own total) are as the note was written, and can be a refresh or more "
            "behind the row."),
    }
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump({"meta": m, "datasets": out_rows,
                   "stores_without_a_coverage_row": declared_unread,
                   "water_data_outside_data_water": estate_rows,
                   "water_overlays": overlay_rows,
                   "overlays_that_are_not_water": sorted(ov_not)}, fh, indent=1)

    L = []
    L.append("# Water gaps: what each coverage number means\n")
    L.append(f"Generated by `platform/bulk/build_water_gaps.py` on {m['built']} from the county matrix, "
             f"the freshness report and `data/water/gaps.yaml`. **{m['datasets']} datasets** across "
             f"**{m['stores_on_disk']} stores**.\n")
    n_res = (per.get("reservoirs") or {}).get("counties", 0)
    L.append("A coverage number below 254 is not automatically a gap. Most counties hold no major reservoir, so "
             f"{n_res} counties holding a reservoir row is the *complete* answer and the other {COUNTIES - n_res} "
             "are not missing anything. Every dataset therefore declares what its absent counties mean, and the "
             "builder refuses to write this page if one does not.\n")
    L.append("**A note takes its counts from its row.** " + _cell(m["a_note_takes_its_counts_from_its_row"]) + "\n")
    L.append("| state | datasets | meaning |")
    L.append("|---|---:|---|")
    for s, n in m["by_state"].items():
        L.append(f"| **{s}** | {n} | {_cell(m['what_a_state_means'][s])} |")
    L.append("")
    part = [r for r in out_rows if r["state"] == "PARTIAL"]
    L.append(f"## The {len(part)} datasets where work actually remains\n")
    L.append("| dataset | counties | records | gap | why | next executable action |")
    L.append("|---|---:|---:|---|---|---|")
    for r in sorted(part, key=lambda r: r["counties"]):
        L.append(f"| `{r['key']}` | {r['counties']}/254 | {r['records']:,} | **{r['gap']}** | {_cell(r['why'])} | {_cell(r['next'])} |")
    L.append("")
    L.append("## Every dataset\n")
    L.append("| dataset | store | counties | records | state | rendered by | what the absent counties mean |")
    L.append("|---|---|---:|---:|---|---|---|")
    for r in sorted(out_rows, key=lambda r: (r["state"], r["key"])):
        rb = ", ".join(f"`{x}`" for x in (r["rendered_by"] or []))
        if not rb:
            sb = ", ".join(f"`{x}`" for x in (r["stamped_by"] or []))
            rb = (f"{sb} (stamps the parcel)" if sb else "**nothing reads it**")
        L.append(f"| `{r['key']}` | `{r['store']}` | {r['counties']}/254 | {r['records']:,} | {r['state']} | {rb} | {_cell(r['why'])} |")
    L.append("")
    L.append("## Stores no module reads\n")
    if not unread:
        L.append("None: every store under `data/water/` is read by at least one render or portal module.\n")
    else:
        L.append("| store | why that is right |")
        L.append("|---|---|")
        for n in sorted(unread):
            d = declared_unread.get(n, {})
            L.append(f"| `{n}` | {_cell(d.get('why', ''))} |")
        L.append("")
    L.append("## Water data that does not live under `data/water/`\n")
    L.append(_cell(m["the_scope_of_this_page"]) + "\n")
    L.append("| file | state | in the county matrix as | reaches a reader | what it is |")
    L.append("|---|---|---|---|---|")
    for e in estate_rows:
        via = ", ".join(f"`{k}`" for k in (e["in_the_county_matrix_as"] or [])) or "—"
        rb = ", ".join(f"`{x}`" for x in (e["rendered_by"] or []))
        sb = ", ".join(f"`{x}`" for x in (e["stamped_by"] or []))
        reach = rb or (f"{sb} (stamps the parcel)" if sb else "**nothing reads it**")
        L.append(f"| `{e['path']}` | {e['state']} | {via} | {reach} | {_cell(e['why'])} |")
    L.append("")
    cf = m.get("carried_from_a_full_build")
    if cf:
        L.append(f"Built on a checkout without {', '.join(f'`{x}`' for x in cf['stores'] + cf['overlays'])}: "
                 f"{_cell(cf['how'])} (the last full build: {cf['inventory_built']}).\n")
    L.append("## The water overlays\n")
    L.append(_cell(m["overlay_reach_is_not_measured"]) + "\n")
    L.append("| layer | state | what it is |")
    L.append("|---|---|---|")
    for o in overlay_rows:
        L.append(f"| `{o['layer']}` | {o['state']} | {_cell(o['why'])} |")
    L.append("")
    L.append(f"The other {len(ov_not)} layers in `data/overlays/` are not water layers and are named in "
             "`gaps.yaml` under `overlays.not_water` so that adding one forces the question: "
             + ", ".join(f"`{n}`" for n in sorted(ov_not)) + ".\n")
    with open(out_md, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    print(f"→ {out_md} and {out_json}: {m['datasets']} datasets — "
          + ", ".join(f"{s} {n}" for s, n in m["by_state"].items()))
    print(f"  stores on disk {m['stores_on_disk']}; read by no module: {unread or 'none'}")
    print(f"  outside data/water/: {len(estate_rows)} files; water overlays {len(overlay_rows)}, "
          f"not water {len(ov_not)}")
    return m


def amend_overlay(name: str, out_md: str = OUT_MD, out_json: str = OUT_JSON) -> dict:
    """Add ONE overlay's row to the committed inventory from its gaps.yaml
    declaration, without rebuilding the inventory.

    WHY THIS EXISTS. The committed gaps.json must be built where the whole
    estate is on disk (its meta says declared_but_not_on_disk is empty, and
    the suite checks that), and it must classify every overlay a checkout
    holds (the suite checks that too). A machine that adds a water layer but
    lacks the gitignored GWDB parquet and well register cannot rebuild the
    inventory without dropping those rows, and cannot commit the new layer
    without classifying it. This writes the one row the builder would have
    written for the layer, records the amendment in meta with the date, and
    leaves every other row and the inventory's build date alone. A full
    rebuild on a complete estate supersedes it."""
    import yaml
    with open(DECL, encoding="utf-8") as fh:
        decl = yaml.safe_load(fh) or {}
    ov_water = (decl.get("overlays") or {}).get("water") or {}
    if name not in ov_water:
        raise SystemExit(f"{name} is not declared under overlays.water in gaps.yaml")
    if name not in overlay_names():
        raise SystemExit(f"{name}.geojson is not on disk")
    d = ov_water[name]
    if d.get("state") not in STATES:
        raise SystemExit(f"overlay {name}: state {d.get('state')!r} is not one of {STATES}")
    if d["state"] == "PARTIAL" and (d.get("gap") not in GAP_KINDS or not (d.get("next") or "").strip()):
        raise SystemExit(f"overlay {name}: PARTIAL needs a gap of {GAP_KINDS} and a next executable action")
    row = {"layer": name, "state": d["state"], "gap": d.get("gap"), "why": d.get("why"), "next": d.get("next")}
    with open(out_json, encoding="utf-8") as fh:
        gj = json.load(fh)
    rows = [o for o in gj["water_overlays"] if o["layer"] != name] + [row]
    rows.sort(key=lambda o: o["layer"])
    gj["water_overlays"] = rows
    gj["overlays_that_are_not_water"] = sorted(set(gj.get("overlays_that_are_not_water") or []) - {name})
    gj["meta"]["water_overlays"] = len(rows)
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    note = (f"{today}: overlay `{name}` row added from gaps.yaml without a rebuild — the machine that added the layer did not "
            f"hold the whole estate, and a rebuild there would have dropped the rows for the stores it lacks; the rest of "
            f"the inventory is as built on {gj['meta'].get('built')}")
    gj["meta"].setdefault("amendments", []).append(note)
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(gj, fh, indent=1)
    with open(out_md, encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    line = f"| `{name}` | {row['state']} | {_cell(row['why'])} |"
    try:
        start = lines.index("| layer | state | what it is |")
    except ValueError:
        raise SystemExit(f"{out_md}: the overlay table was not found")
    i = start + 2
    while i < len(lines) and lines[i].startswith("| `"):
        i += 1
    table = [x for x in lines[start + 2:i] if not x.startswith(f"| `{name}` |")] + [line]
    table.sort(key=lambda x: x.split("`")[1])
    rest = lines[i:]
    rest = [x for x in rest if not x.startswith("Amended ")]
    lines = lines[:start + 2] + table + ["", "Amended " + note + "."] + rest[1:] if rest and rest[0] == "" else lines[:start + 2] + table + rest
    with open(out_md, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return row


def main() -> None:
    ap = argparse.ArgumentParser(description="Water gap inventory → platform/docs/water-gaps.md")
    ap.add_argument("--out-md", default=OUT_MD)
    ap.add_argument("--out-json", default=OUT_JSON)
    ap.add_argument("--amend-overlay", metavar="LAYER", help="add one declared overlay's row to the committed inventory without rebuilding it")
    ap.add_argument("--carry-absent-from", metavar="GAPS_JSON",
                    help="the last gaps.json built on the whole estate: rows for declared files this checkout lacks are written as a full build would")
    a = ap.parse_args()
    if a.amend_overlay:
        r = amend_overlay(a.amend_overlay, a.out_md, a.out_json)
        print(f"amended {a.out_json} and {a.out_md}: overlay {r['layer']} {r['state']}")
        return
    build(a.out_md, a.out_json, carry_from=a.carry_absent_from)


if __name__ == "__main__":
    main()
