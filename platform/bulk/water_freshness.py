#!/usr/bin/env python3
"""
water_freshness — how old every water store is, when its source last published,
and which ones are due to be looked at again:

    python3 platform/bulk/water_freshness.py            # writes both outputs
    python3 platform/bulk/water_freshness.py --check    # exit 1 if anything is STALE

Reads the declarations in `data/water/freshness.yaml` and every store's own
`meta` block, and writes `data/water/freshness.json` and
`platform/docs/water-freshness.md`.

Three dates are kept apart and never merged:

  published   what the SOURCE says about its own vintage — the report's own run
              time, a survey year, a dataset's stated as-of. Blank where the
              source states none, which is common and is not a defect.
  retrieved   when this platform last pulled it.
  refreshed   when this platform last rebuilt the store from what it pulled.

A store can be retrieved recently and still hold old data, and a source can
publish daily while we recheck quarterly on purpose. Saying "refreshed today"
about a dataset whose newest record is from 2024 would be a lie of exactly the
kind this file exists to prevent, so the table prints all three.

Statuses:

  FRESH     rechecked inside its declared interval
  DUE       past the interval, under twice it
  STALE     past twice the interval
  ONE_OFF   a closed archive — a finished monitoring cycle, a completed
            planning round. Never stale; `superseded_by` names what would
            replace it
  DERIVED   built here from the other stores, so it is as fresh as they are
  NO_DATE   the store records no retrieval or build date to measure from
  UNDECLARED  no cadence has been established for the source yet — the recheck
            interval is a default, not a finding, and these are the backlog.
            The label holds only inside that interval: past it an undeclared
            store goes DUE and then STALE like any other, because its age is a
            fact whatever its source's cadence, and a store that could never come
            due would never be looked at again

Failures are recorded, not hidden. Where a fetcher keeps a manifest, the
counties or years it could not retrieve are counted here, so a store that is
current but incomplete says so.
"""
from __future__ import annotations
import argparse
import datetime as _dt
import glob
import gzip
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storeio                                                      # noqa: E402
try:
    import yaml
except ImportError:
    raise SystemExit("PyYAML missing — pip install PyYAML")

WATER = os.path.join(ROOT, "data", "water")
DECL = os.path.join(WATER, "freshness.yaml")
OUT = os.path.join(WATER, "freshness.json")
DOC = os.path.join(ROOT, "platform", "docs", "water-freshness.md")
RAW = os.path.join(WATER, "raw")


def store_path(name: str) -> str:
    """Where a declared store lives. A bare name is a data/water store; a name carrying a directory is resolved under
    data/, because the water estate is not one directory: the modelled available groundwater is under data/mag/, the
    observation database under data/gwdb/ and the public water systems under data/pws/. refresh.sh's freshness check
    finds a job's own rows by the same rule (2026-11-10)."""
    return os.path.join(ROOT, "data", name) if "/" in name else os.path.join(WATER, name)


# an `as_of` is the SOURCE's vintage, never our retrieval — it belongs on the
# published side of the table, and putting it on the other would let an old
# dataset stamped with a recent vintage read as recently fetched.
# A store that says when it was pulled is dated by that: a rebuild from held pulls is a refresh, and `built` dates the
# retrieval only where the store states nothing else.
DATE_KEYS = ("retrieved", "fetched", "built")
PUB_KEYS = ("published", "source_date", "vintage", "report_executed", "source_as_of", "as_of")
ORDER = ("STALE", "DUE", "NO_DATE", "UNDECLARED", "FRESH", "ONE_OFF", "DERIVED")


def _day(v) -> str:
    """The date part of whatever shape a store stamped, or ''."""
    if isinstance(v, dict):
        vals = [x for x in (_day(x) for x in v.values()) if x]
        return max(vals) if vals else ""
    if isinstance(v, (list, tuple)):
        vals = [x for x in (_day(x) for x in v) if x]
        return max(vals) if vals else ""
    s = str(v or "").strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    if len(s) >= 8 and "/" in s:                                    # 9/16/2026 12:18:34 PM
        p = s.split()[0].split("/")
        if len(p) == 3 and len(p[2]) == 4:
            return f"{p[2]}-{int(p[0]):02d}-{int(p[1]):02d}"
    return ""


_META_READ: dict = {}


def _meta(path: str) -> dict:
    """The store's own metadata block, or the whole file where it IS one.

    Most stores carry their provenance under a "meta" key. The four estate
    directories -- data/gwdb/, data/mag/, data/pws/, data/wells/ -- instead put
    it in a sibling `<name>.meta.json` whose top level is the metadata, and
    reading those for a "meta" key found nothing and reported four acquisitions
    as NO_DATE while their retrieval dates were sitting in the file.

    A store is parsed once per version of its file (its inode, size and
    modification time), and only the metadata is kept. rows() reads every
    store, and a process can call it many times -- the ETL suite's freshness
    checks call it, main() and render() six times and more -- so each call used
    to parse every store again: about 3 GB of JSON for a few kilobytes of
    dates, each time. The copy returned is the caller's own.
    """
    try:
        st = os.stat(path)
    except OSError:
        return {}
    key = (os.path.abspath(path), st.st_ino, st.st_size, st.st_mtime_ns)
    if key not in _META_READ:
        _META_READ[key] = _read_meta(path)
    return dict(_META_READ[key])


def _read_meta(path: str) -> dict:
    """_meta's read: the whole file parsed, its metadata block kept."""
    try:
        if path.endswith(".gz"):
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                d = json.load(fh)
        else:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(d, dict):
        return {}
    if path.endswith(".meta.json"):
        return d
    if "meta" in d:
        return d.get("meta") or {}
    # A store written before the meta convention keeps its dates at its top level (ccn_release.json's built): those
    # are its metadata. Only the date keys are taken, so no data field can pass for a date (2026-11-10).
    return {k: d[k] for k in DATE_KEYS + PUB_KEYS if isinstance(d.get(k), str)}


def _failures() -> dict:
    """{manifest directory: {failed: n, empty: n}} from the fetchers' own manifests."""
    out = {}
    for p in sorted(glob.glob(os.path.join(RAW, "*", "manifest.json"))):
        try:
            with open(p, encoding="utf-8") as fh:
                m = json.load(fh)
        except (OSError, ValueError):
            continue
        rec: dict = {k: len(m[k]) for k in ("failed", "empty") if isinstance(m.get(k), dict) and m[k]}
        if rec:
            rec["names"] = {k: sorted(m[k])[:6] for k in rec if k in m}
            out[os.path.basename(os.path.dirname(p))] = rec
    return out


def _failures_last_recorded() -> dict:
    """The failures this file recorded the last time it was built.

    The fetchers' manifests live under data/water/raw/, which is not in git, so
    a fresh checkout — CI's, or anyone else's — cannot see them and would
    render a document with the failures silently dropped. freshness.json is
    committed and already carries each store's failures, so they are carried
    forward from there. Dropping a record of an incomplete retrieval because
    the machine reading it never ran the fetcher would turn a known gap into
    no gap at all.
    """
    try:
        with open(OUT, encoding="utf-8") as fh:
            prev = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for r in prev.get("stores") or []:
        if isinstance(r, dict) and r.get("failures"):
            out[str(r.get("store", "")).replace(".json", "").replace(".meta", "")] = r["failures"]
    return out


# The estate is not one directory. data/water/ holds most of it; the observation
# database is parquet under data/gwdb/, the modelled available groundwater a CSV
# under data/mag/, the public water systems under data/pws/ and the driller's
# reports under data/wells/. The gap inventory already reads the whole of it and
# has done since it caught itself publishing "62 datasets" while the modelled
# available groundwater appeared nowhere in the page.
ESTATE_DIRS = ("gwdb", "mag", "pws", "wells")
ESTATE_EXT = (".json", ".csv", ".parquet")
# Written BY this page, so not a store it tracks.
ITS_OWN = ("freshness.json",)
# Not stores: raw/ is the fetchers' download cache, and inputs/ holds each refresh's record of what its builders read
# (platform/bulk/refresh_inputs.py; round 8, step 75), dated by the refresh that wrote it.
NOT_STORES = ("raw", "inputs")


def on_disk() -> list[str]:
    """Every store file in the water estate, named as a declaration would name it."""
    out = []
    for dirpath, dirs, files in os.walk(WATER):
        if set(NOT_STORES) & set(os.path.relpath(dirpath, WATER).split(os.sep)):
            continue
        for f in files:
            if f.endswith(ESTATE_EXT):
                out.append(os.path.relpath(os.path.join(dirpath, f), WATER))
    data = os.path.join(ROOT, "data")
    for d in ESTATE_DIRS:
        for dirpath, dirs, files in os.walk(os.path.join(data, d)):
            for f in files:
                if f.endswith(ESTATE_EXT):
                    out.append(os.path.relpath(os.path.join(dirpath, f), data))
    return sorted(set(out) - set(ITS_OWN))


def undeclared(decl: dict) -> list[str]:
    """Stores on disk that no declaration accounts for.

    A declaration covers its own name and everything in its `also_files`: one
    acquisition often lands as several files -- the GWDB download is seven --
    and declaring each separately would say seven sources exist where one does.

    This exists because "78 stores tracked" said nothing about how many were on
    disk, and for a long time the two numbers differed by fifteen files in four
    directories with nothing anywhere recording the difference. A count that
    cannot be reconciled against the thing it counts is not a measurement.
    """
    covered = set()
    for name, d in decl.items():
        covered.add(name)
        covered.add(os.path.basename(name))
        for extra in (d or {}).get("also_files") or ():
            covered.add(extra)
            covered.add(os.path.basename(extra))
    return [f for f in on_disk() if f not in covered and os.path.basename(f) not in covered]


def rows(today: _dt.date | None = None) -> tuple[list[dict], dict]:
    today = today or _dt.date.today()
    with open(DECL, encoding="utf-8") as fh:
        decl = yaml.safe_load(fh)
    default_days = (decl.get("defaults") or {}).get("recheck_days", 180)
    fails = _failures() or _failures_last_recorded()
    out = []
    for name, d in sorted(decl["stores"].items()):
        path = store_path(name)
        present = os.path.exists(path)
        m = _meta(path) if present else {}
        retrieved = (max((_day(m.get(k)) for k in DATE_KEYS[:-1]), default="") or _day(m.get(DATE_KEYS[-1])) or "")
        published = max((_day(m.get(k)) for k in PUB_KEYS), default="") or ""
        refreshed = _day(m.get("built")) or retrieved
        days = None
        if retrieved:
            try:
                days = (today - _dt.date.fromisoformat(retrieved)).days
            except ValueError:
                days = None
        recheck = d.get("recheck_days", default_days)
        if not present:
            status = "MISSING"
        elif d.get("derived"):
            status = "DERIVED"
        elif d.get("one_off"):
            status = "ONE_OFF"
        elif days is None:
            status = "NO_DATE"
        elif days > 2 * recheck:
            status = "STALE"
        elif days > recheck:
            status = "DUE"
        elif d.get("basis") == "undeclared":
            # Inside the default interval an undeclared source is never called FRESH: nobody knows what it does.
            # Past the interval its age decides, as above, so it comes due like any other store.
            status = "UNDECLARED"
        else:
            status = "FRESH"
        key = name.replace(".json", "").replace(".meta", "")
        out.append({"store": name, "present": present, "source": d.get("source", ""),
                    "source_cadence": d.get("source_cadence", ""), "basis": d.get("basis", ""),
                    "basis_note": d.get("basis_note", ""), "one_off": bool(d.get("one_off")),
                    "superseded_by": d.get("superseded_by", ""), "derived": bool(d.get("derived")),
                    "recheck_days": None if d.get("one_off") or d.get("derived") else recheck,
                    "published": published, "retrieved": retrieved, "refreshed": refreshed,
                    "age_days": days, "status": status, "builder": d.get("builder", ""),
                    "note": d.get("note", ""),
                    "also_files": list(d.get("also_files") or ()),
                    "bytes": os.path.getsize(path) if present else 0,
                    "version": m.get("version", ""),
                    "failures": fails.get(key) or fails.get(key.replace("_", "")) or {}})
    out.sort(key=lambda r: (ORDER.index(r["status"]) if r["status"] in ORDER else 0, r["store"]))
    # DETERMINISTIC NUMBERS ONLY IN THIS PAGE. An earlier version printed how
    # many store files were on disk, and that is a property of the machine: six
    # of the estate's files are gitignored, so CI counts 83 where this container
    # counts 89, and the doc-drift check -- which exists precisely to stop a page
    # CI cannot reproduce -- went red. What the declarations NAME is the same
    # everywhere, because the declarations are committed. The disk is still
    # walked, but only to refuse the build; it never reaches the page.
    named = len({f for name, d in decl["stores"].items()
                 for f in [name] + list((d or {}).get("also_files") or ())})
    meta = {"built": today.isoformat(), "declarations": DECL.replace(ROOT + os.sep, ""),
            "stores": len(out),
            "files_the_declarations_name": named,
            "why_the_two_counts_differ": (
                "a declaration is an ACQUISITION and a file is a file. One pull often lands as "
                "several: the GWDB download is seven files under data/gwdb/, and declaring each "
                "would report seven sources where there is one. Every store file the estate holds is "
                "accounted for either by its own declaration or by another declaration's also_files, "
                "and the builder walks the disk and refuses to write this page while any file is "
                "not. How many of those files a given checkout actually has varies -- several are "
                "gitignored -- so this page counts what the declarations name, which does not."), "by_status": dict(Counter(r["status"] for r in out)),
            "failures_read_from": (
                "the fetchers' own manifests under data/water/raw/, which are not in git; where they are "
                "absent the failures recorded in this file at the last build are carried forward, so a "
                "checkout that never ran the fetchers reports the known gaps rather than none"),
            "note": ("published, retrieved and refreshed are three different dates and are never merged. "
                     "A recheck interval is this platform's decision, not the source's promise.")}
    return out, meta


def render(rs: list[dict], meta: dict) -> str:
    by = Counter(r["status"] for r in rs)
    L, A = [], None
    A = L.append
    A("# Water data freshness")
    A("")
    A(f"Generated by `platform/bulk/water_freshness.py` on {meta['built']} from "
      "`data/water/freshness.yaml` and each store's own metadata. Do not edit by hand.")
    A("")
    A("Three dates, kept apart:")
    A("")
    A("- **published** — what the source says about its own vintage. Blank where the source states none.")
    A("- **retrieved** — when this platform last pulled it.")
    A("- **refreshed** — when this platform last rebuilt the store from what it pulled.")
    A("")
    A("A store can be retrieved today and still hold data that ends in 2024. A recheck interval is this "
      "platform's decision about how often to look; it is not a promise by the source, and for several "
      "sources it is deliberately far longer than the source's own cadence.\n\n"
      f"**Every store file in the estate is accounted for.** {meta['stores']} declarations naming "
      f"{meta['files_the_declarations_name']} files — {meta['why_the_two_counts_differ']} "
      f"An undeclared file stops this page being written rather than being left out of it.")
    A("")
    A("| Status | Stores | Meaning |")
    A("|---|---:|---|")
    for s, mean in (("STALE", "past twice its recheck interval"),
                    ("DUE", "past its recheck interval, under twice it"),
                    ("NO_DATE", "the store records no date to measure from"),
                    ("UNDECLARED", "no cadence established for the source yet, inside the default interval; past it, "
                                   "such a store goes DUE and STALE like any other"),
                    ("FRESH", "rechecked inside its interval"),
                    ("ONE_OFF", "a closed archive; never stale, only superseded"),
                    ("DERIVED", "built here from the other stores"),
                    ("MISSING", "declared but not on disk")):
        if by.get(s):
            A(f"| {s} | {by[s]} | {mean} |")
    A("")
    A("## Every store")
    A("")
    A("| Store | Status | Source cadence | Basis | Published | Retrieved | Age (d) | Recheck (d) |")
    A("|---|---|---|---|---|---|---:|---:|")
    for r in rs:
        A(f"| `{r['store']}` | {r['status']} | {r['source_cadence'] or '—'} | {r['basis'] or '—'} | "
          f"{r['published'] or '—'} | {r['retrieved'] or '—'} | "
          f"{'—' if r['age_days'] is None else r['age_days']} | {r['recheck_days'] or '—'} |")
    A("")
    one = [r for r in rs if r["one_off"]]
    if one:
        A("## Closed archives, and what would supersede them")
        A("")
        for r in one:
            A(f"- `{r['store']}` — {r['superseded_by'] or 'nothing named'}")
        A("")
    und = [r for r in rs if r["basis"] == "undeclared"]
    if und:
        A("## Cadences still to establish")
        A("")
        A(f"{len(und)} of {len(rs)}. These carry the default recheck interval because nobody here has "
          "established what the source actually does. Each is a small research task — read the source's own "
          "page or metadata for a stated update schedule — and until then the interval is an assumption "
          "and is labelled one.")
        A("")
        for r in und:
            A(f"- `{r['store']}` — {r['source'] or 'source unrecorded'}")
        A("")
    bad = [r for r in rs if r["failures"]]
    if bad:
        A("## Retrievals that failed")
        A("")
        A("A store can be current and still incomplete. These are the parts the fetcher could not get, "
          "recorded by its own manifest. The last valid dataset was kept in every case — every store here "
          "is published by atomic replace, so a failed build leaves the previous file untouched.")
        A("")
        A("The manifests these come from are not in git. Where they are absent — a fresh checkout, CI — the "
          "failures recorded in `data/water/freshness.json` at the last build are carried forward, so this "
          "section never shrinks to nothing merely because the machine reading it never ran the fetcher.")
        A("")
        for r in bad:
            f = r["failures"]
            bits = ", ".join(f"{n} {k}" for k, n in f.items() if k != "names")
            names = "; ".join(f"{k}: {', '.join(v)}" for k, v in (f.get("names") or {}).items())
            A(f"- `{r['store']}` — {bits}" + (f" ({names})" if names else ""))
        A("")
    A("## Refreshing")
    A("")
    A("| Store | Command |")
    A("|---|---|")
    for r in rs:
        if r["builder"]:
            A(f"| `{r['store']}` | `{r['builder']}` |")
    A("")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 if any store is STALE")
    ap.add_argument("--as-of", metavar="YYYY-MM-DD", type=_dt.date.fromisoformat,
                    help="the statuses as they will stand on that date, with the stores as they are now; writes "
                         "nothing, since both outputs describe today")
    a = ap.parse_args(argv)
    with open(DECL, encoding="utf-8") as fh:
        loose = undeclared((yaml.safe_load(fh) or {}).get("stores") or {})
    if loose:
        print("REFUSING to write the freshness page: these store files are on disk and no declaration "
              "in data/water/freshness.yaml accounts for them, so nothing says when they were last "
              "looked at — " + ", ".join(loose))
        return 1
    if a.as_of:
        # A look ahead, for setting deadlines: which stores pass twice their recheck by then unless refreshed.
        rs, _ = rows(today=a.as_of)
        by = Counter(r["status"] for r in rs)
        print(f"as of {a.as_of}, with no store refreshed before then: {len(rs)} stores — "
              + ", ".join(f"{by[s]} {s}" for s in ORDER + ("MISSING",) if by.get(s)))
        stale = sorted((r for r in rs if r["status"] == "STALE"), key=lambda r: (r["retrieved"] or "", r["store"]))
        for r in stale:
            print(f"  STALE: {r['store']} (retrieved {r['retrieved']}, rechecked every {r['recheck_days']} days)")
        return 1 if (a.check and stale) else 0
    rs, meta = rows()
    storeio.write_json(OUT, {"meta": meta, "stores": rs}, indent=1, sort_keys=True)
    storeio.write_text(DOC, render(rs, meta))
    by = Counter(r["status"] for r in rs)
    print(f"→ {OUT} and {DOC}: {len(rs)} stores — "
          + ", ".join(f"{by[s]} {s}" for s in ORDER + ("MISSING",) if by.get(s)))
    stale = [r["store"] for r in rs if r["status"] == "STALE"]
    if stale:
        print("  STALE: " + ", ".join(stale))
    return 1 if (a.check and stale) else 0


if __name__ == "__main__":
    raise SystemExit(main())
