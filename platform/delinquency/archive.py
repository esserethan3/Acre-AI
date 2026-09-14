#!/usr/bin/env python3
"""
archive — the delinquency layer's evidence as something that can be bundled,
verified and stood up again somewhere else.

    python3 platform/delinquency/archive.py manifest              # write reports/tax_delinquency/ARCHIVE_MANIFEST.json
    python3 platform/delinquency/archive.py verify [--root DIR]   # every file in the manifest present with its checksum
    python3 platform/delinquency/archive.py staging DIR           # stand the layer up under DIR and reproduce the counts

WHAT IS PROTECTED, AND WHY GIT IS NOT ENOUGH. The registry, the QA reports,
the parsers and the tests are in git. The things a re-run cannot recreate are
not: the raw snapshots (a county's file as it was on a date — the county
overwrites its own URL weekly), the manifests that say what was read and
whether the read was complete, the crosswalks (rebuildable only while the
district's export is on hand), the per-county artifacts and the fetch ledger.
All of that lives under cad_local/, gitignored because the parcel side is
licensed, and a pushed commit does nothing for it. deploy/archive_delinquency.sh
bundles it; this module writes the checksum manifest the bundle is verified
against and proves a restored tree serves the same counts.

THE MANIFEST CARRIES PATHS AND CHECKSUMS, NEVER CONTENT. It is committed, so
it names no owner, no legal description, no account; a person with the bundle
and the manifest can prove the bundle is whole.

THE STAGING CHECK IS THE COUNTS, RECOMPUTED. `staging DIR` hard-links (or
copies) the artifacts, QA reports, crosswalks, ledger and index into a clean
tree, runs registry.pipeline_counts against that tree alone, and compares the
seven counts, the sale-list signal and every county's stage with the
production tree's. Equal means a restore serves what production serves; a
difference is printed by county.
"""
from __future__ import annotations
import argparse, glob, hashlib, json, os, shutil, sys
from datetime import date, datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(HERE))
CAD = os.path.join(ROOT, "cad_local")
REPORTS = os.path.join(ROOT, "reports", "tax_delinquency")
MANIFEST = os.path.join(REPORTS, "ARCHIVE_MANIFEST.json")

# What the bundle holds, relative to the repository root. The index is not in
# the bundle (it is rebuilt from the county files) but the staging check needs
# it, so it is linked in, not archived.
GROUPS = {
    "raw_snapshots": ["cad_local/raw/tax_delinquency/**/*"],
    "artifacts": ["cad_local/*.delinquency.json", "cad_local/*.delinquency.*.json",
                  "cad_local/*.delinquency.records.json", "cad_local/*.delinquency.records.jsonl",
                  "cad_local/*.delinquency.*.records.json"],
    "crosswalks": ["cad_local/crosswalks/*.json"],
    "ledger": ["cad_local/.delinquency.json"],
    "qa_reports": ["reports/tax_delinquency/*_qa.json"],
}


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def files(root: str = ROOT) -> dict:
    out = {}
    for group, pats in GROUPS.items():
        seen = set()
        for pat in pats:
            for p in glob.glob(os.path.join(root, pat), recursive=True):
                if os.path.isfile(p) and not p.endswith(".tmp"):
                    seen.add(os.path.relpath(p, root))
        out[group] = sorted(seen)
    return out


def manifest(root: str = ROOT, out: str = MANIFEST) -> dict:
    """Paths, sizes and checksums of everything the bundle must hold."""
    doc = {"written": datetime.now(timezone.utc).isoformat(timespec="seconds"), "root": "the repository root",
           "means": ("every file the delinquency layer cannot recreate from git, with its size and sha256; "
                     "no content, no account, no owner — verify a restored tree with archive.py verify"),
           "groups": {}, "files": {}}
    total = 0
    for group, paths in files(root).items():
        doc["groups"][group] = {"files": len(paths), "bytes": 0}
        for rel in paths:
            p = os.path.join(root, rel)
            size = os.path.getsize(p)
            doc["files"][rel] = {"group": group, "bytes": size, "sha256": _sha(p)}
            doc["groups"][group]["bytes"] += size
            total += size
    doc["files_total"], doc["bytes_total"] = len(doc["files"]), total
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    os.replace(out + ".tmp", out)
    return doc


def verify(root: str = ROOT, man: str = MANIFEST) -> dict:
    """Every manifest file present under `root` with its checksum. Returns
    {ok, missing, changed, checked}."""
    with open(man, encoding="utf-8") as fh:
        doc = json.load(fh)
    missing, changed = [], []
    for rel, info in doc["files"].items():
        p = os.path.join(root, rel)
        if not os.path.exists(p):
            missing.append(rel)
        elif os.path.getsize(p) != info["bytes"] or _sha(p) != info["sha256"]:
            changed.append(rel)
    return {"ok": not missing and not changed, "checked": len(doc["files"]), "missing": missing, "changed": changed}


def _link(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def staging(directory: str, root: str = ROOT) -> dict:
    """Stand the layer up under `directory` from the manifest's files plus the
    index, recompute the counts there, and compare with production's."""
    import registry as R
    with open(MANIFEST, encoding="utf-8") as fh:
        doc = json.load(fh)
    n = 0
    for rel in doc["files"]:
        src = os.path.join(root, rel)
        if os.path.exists(src):
            _link(src, os.path.join(directory, rel))
            n += 1
    for p in glob.glob(os.path.join(root, "cad_local", "index", "*.parquet")) + glob.glob(os.path.join(root, "cad_local", "index", ".meta.json")):
        _link(p, os.path.join(directory, "cad_local", "index", os.path.basename(p)))
    for p in glob.glob(os.path.join(root, "cad_local", "*.json")) + glob.glob(os.path.join(root, "cad_local", "*.json.gz")):
        # the county files themselves, for the artifact -> county file -> index age chain
        b = os.path.basename(p)
        if ".delinquency" in b:
            continue
        _link(p, os.path.join(directory, "cad_local", b))
    counties = R.load()
    prod = R.pipeline_counts(counties)
    stage = R.pipeline_counts(counties, cad_dir=os.path.join(directory, "cad_local"),
                              reports_dir=os.path.join(directory, "reports", "tax_delinquency"),
                              index_dir=os.path.join(directory, "cad_local", "index"))
    diffs = []
    for k in R.STAGES:
        if prod["counts"][k] != stage["counts"][k]:
            diffs.append(f"{k}: production {prod['counts'][k]}, staging {stage['counts'][k]}")
    for k in ("counties", "parcels_named", "in_acre"):
        if prod["sale_list"][k] != stage["sale_list"][k]:
            diffs.append(f"sale_list.{k}: production {prod['sale_list'][k]}, staging {stage['sale_list'][k]}")
    for name in counties:
        a, b = prod["by_county"][name], stage["by_county"][name]
        for k in list(R.STAGES) + [R.SALE_STAGE, R.SALE_IN_ACRE]:
            if a.get(k) != b.get(k):
                diffs.append(f"{name} {k}: production {a.get(k)}, staging {b.get(k)}")
    return {"ok": not diffs, "linked": n, "directory": directory, "production": prod["counts"], "staging": stage["counts"],
            "sale_list_production": {k: prod["sale_list"][k] for k in ("counties", "parcels_named", "in_acre")},
            "sale_list_staging": {k: stage["sale_list"][k] for k in ("counties", "parcels_named", "in_acre")},
            "differences": diffs}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("manifest")
    v = sub.add_parser("verify"); v.add_argument("--root", default=ROOT)
    s = sub.add_parser("staging"); s.add_argument("directory")
    a = ap.parse_args(argv)
    if a.cmd == "manifest":
        doc = manifest()
        for g, v in doc["groups"].items():
            print(f"  {g:14} {v['files']:>6,} files  {v['bytes'] / 1e6:>10,.1f} MB")
        print(f"wrote {os.path.relpath(MANIFEST, ROOT)}: {doc['files_total']:,} files, {doc['bytes_total'] / 1e9:.2f} GB")
        return 0
    if a.cmd == "verify":
        r = verify(a.root)
        print(f"{'VERIFIED' if r['ok'] else 'NOT VERIFIED'}: {r['checked']:,} files checked, {len(r['missing'])} missing, {len(r['changed'])} changed")
        for x in r["missing"][:20]:
            print(f"  missing  {x}")
        for x in r["changed"][:20]:
            print(f"  changed  {x}")
        return 0 if r["ok"] else 1
    r = staging(a.directory)
    print(f"staging under {a.directory}: {r['linked']:,} files linked")
    for k in r["production"]:
        print(f"  {k:26} production {r['production'][k]:>4}   staging {r['staging'][k]:>4}")
    print(f"  {'sale list':26} production {r['sale_list_production']}   staging {r['sale_list_staging']}")
    print("STAGING REPRODUCES PRODUCTION" if r["ok"] else "STAGING DIFFERS:")
    for d in r["differences"][:40]:
        print(f"  {d}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
