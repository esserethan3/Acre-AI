"""The water gap inventory: what is held, what is rendered, and what a coverage
number that is not 254 actually MEANS.

WHY THIS EXISTS. The county matrix says 84 of 254 counties have a reservoir row.
Read cold that looks like 170 counties of missing work. It is not — Texas has
119 major reservoirs and most counties do not contain one, so 84 is the complete
answer. Elsewhere a number genuinely is a gap. The difference is a judgement,
and a judgement that is not written down gets re-made differently every time
somebody reads the table.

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
VERSION = "water-gaps-1"

STATES = ("COMPLETE", "NOT_APPLICABLE", "PARTIAL", "MEASURE", "BLOCKED", "UNRESEARCHED")
GAP_KINDS = ("acquisition", "parsing", "linkage", "rendering", "source_absence", "access_restriction")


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
    """
    stem = name[:-len(".json")] if name.endswith(".json") else name
    generic = re.sub(r"[0-9]+", "", stem).rstrip("_")
    out = []
    if generic and generic != stem and len(generic) >= 3:
        out.append(re.compile(re.escape(generic) + r"_?\{[^}]*\}" + r"(\.json)?"))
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

        def hits(sources):
            found = []
            for path, text in sources:
                if name in text or any(p.search(text) for p in pats):
                    found.append(os.path.basename(path))
            return found

        out[name] = {"render": hits(rend), "stamp": hits(stamp)}
    return out


def water_store_names() -> list:
    return sorted(n for n in os.listdir(WATER) if n.endswith(".json"))


def build(out_md: str = OUT_MD, out_json: str = OUT_JSON) -> dict:
    import yaml
    with open(DECL, encoding="utf-8") as fh:
        decl = yaml.safe_load(fh) or {}
    datasets = decl.get("datasets") or {}
    cov = _load(COVERAGE)
    meta = cov["meta"]
    per = meta["per_dataset"]
    rows = meta["datasets"]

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
            "state": d["state"], "gap": d.get("gap"), "why": d.get("why"),
            "next": d.get("next"),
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
        "the_builder_refuses": (
            "This builder writes nothing if a dataset in the county matrix has no declaration, if a "
            "declaration names a dataset the matrix no longer has, if a PARTIAL lacks a gap type or a next "
            "action, or if a store on disk is read by no module and is not declared as deliberately so."),
    }
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump({"meta": m, "datasets": out_rows,
                   "stores_without_a_coverage_row": declared_unread}, fh, indent=1)

    L = []
    L.append("# Water gaps: what each coverage number means\n")
    L.append(f"Generated by `platform/bulk/build_water_gaps.py` on {m['built']} from the county matrix, "
             f"the freshness report and `data/water/gaps.yaml`. **{m['datasets']} datasets** across "
             f"**{m['stores_on_disk']} stores**.\n")
    L.append("A coverage number below 254 is not automatically a gap. Texas has 119 major reservoirs, so "
             "84 counties holding a reservoir row is the *complete* answer and the other 170 are not "
             "missing anything. Every dataset therefore declares what its absent counties mean, and the "
             "builder refuses to write this page if one does not.\n")
    L.append("| state | datasets | meaning |")
    L.append("|---|---:|---|")
    for s, n in m["by_state"].items():
        L.append(f"| **{s}** | {n} | {m['what_a_state_means'][s]} |")
    L.append("")
    part = [r for r in out_rows if r["state"] == "PARTIAL"]
    L.append(f"## The {len(part)} datasets where work actually remains\n")
    L.append("| dataset | counties | records | gap | why | next executable action |")
    L.append("|---|---:|---:|---|---|---|")
    for r in sorted(part, key=lambda r: r["counties"]):
        L.append(f"| `{r['key']}` | {r['counties']}/254 | {r['records']:,} | **{r['gap']}** | {r['why']} | {r['next']} |")
    L.append("")
    L.append("## Every dataset\n")
    L.append("| dataset | store | counties | records | state | rendered by | what the absent counties mean |")
    L.append("|---|---|---:|---:|---|---|---|")
    for r in sorted(out_rows, key=lambda r: (r["state"], r["key"])):
        rb = ", ".join(f"`{x}`" for x in (r["rendered_by"] or []))
        if not rb:
            sb = ", ".join(f"`{x}`" for x in (r["stamped_by"] or []))
            rb = (f"{sb} (stamps the parcel)" if sb else "**nothing reads it**")
        L.append(f"| `{r['key']}` | `{r['store']}` | {r['counties']}/254 | {r['records']:,} | {r['state']} | {rb} | {r['why']} |")
    L.append("")
    L.append("## Stores no module reads\n")
    if not unread:
        L.append("None: every store under `data/water/` is read by at least one render or portal module.\n")
    else:
        L.append("| store | why that is right |")
        L.append("|---|---|")
        for n in sorted(unread):
            d = declared_unread.get(n, {})
            L.append(f"| `{n}` | {d.get('why', '')} |")
        L.append("")
    with open(out_md, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    print(f"→ {out_md} and {out_json}: {m['datasets']} datasets — "
          + ", ".join(f"{s} {n}" for s, n in m["by_state"].items()))
    print(f"  stores on disk {m['stores_on_disk']}; read by no module: {unread or 'none'}")
    return m


def main() -> None:
    ap = argparse.ArgumentParser(description="Water gap inventory → platform/docs/water-gaps.md")
    ap.add_argument("--out-md", default=OUT_MD)
    ap.add_argument("--out-json", default=OUT_JSON)
    a = ap.parse_args()
    build(a.out_md, a.out_json)


if __name__ == "__main__":
    main()
