#!/usr/bin/env python3
"""
The deed-records import suite.

    python3 platform/deeds/test_import.py

Every "drive" is built here in a temporary directory: a few stand-in TIFFs and
an index file, never a county's real delivery.
"""
import json, os, shutil, sys, tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import import_drive as I      # noqa: E402

FAILED = 0


def check(cond, label):
    global FAILED
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}")
    if not cond:
        FAILED += 1


tmp = tempfile.mkdtemp()
try:
    drive = os.path.join(tmp, "drive")
    store = os.path.join(tmp, "store")
    os.makedirs(os.path.join(drive, "Images", "1901"))
    os.makedirs(os.path.join(drive, "System Volume Information"))
    for i in range(3):
        with open(os.path.join(drive, "Images", "1901", f"RP-{i}.tif"), "wb") as fh:
            fh.write(b"II*\x00" + bytes(1000 * (i + 1)))
    with open(os.path.join(drive, "index.csv"), "w") as fh:
        fh.write("instrument,grantor,grantee\n1901-1,A,B\n")
    with open(os.path.join(drive, "System Volume Information", "junk"), "w") as fh:
        fh.write("x")
    quiet = lambda *a, **k: None

    print("county names")
    check(I.slug("San Patricio") == "san_patricio" and I.slug("Loving") == "loving" and I.slug(" Fort Bend ") == "fort_bend", "a county name becomes its directory")
    bad = []
    for name in ("", "../etc", "Loving/../../x", "Harris; rm -rf /"):
        try:
            I.slug(name)
        except ValueError:
            bad.append(name)
    check(len(bad) == 4, "a name that is not a county is refused, so nothing is written outside the store")

    print("plan")
    r = I.run("Loving", drive, store, dry=True, log=quiet)
    check(r["copied"] == 0 and not os.path.exists(r["dest"]), "--plan sizes the copy and writes nothing")
    check(r["need"] == 1000 + 2000 + 3000 + 12 + len("instrument,grantor,grantee\n1901-1,A,B\n"), f"the plan counts every file but the OS's own folders ({r['need']} bytes)")

    print("copy")
    r = I.run("Loving", drive, store, log=quiet)
    dest = r["dest"]
    check(dest == os.path.join(store, "loving", "backfile"), "the delivery lands under <store>/<county>/backfile")
    check(os.path.exists(os.path.join(dest, "Images", "1901", "RP-2.tif")) and os.path.exists(os.path.join(dest, "index.csv")), "the drive's own folders and names are kept")
    check(not os.path.exists(os.path.join(dest, "System Volume Information")), "the OS's own folders are not copied")
    src_m = int(os.stat(os.path.join(drive, "index.csv")).st_mtime)
    check(int(os.stat(os.path.join(dest, "index.csv")).st_mtime) == src_m, "the copy keeps each file's date")
    s = json.load(open(os.path.join(dest, "summary.json")))
    check(s["kinds"] == {"image": 3, "index": 1, "other": 0} and s["index_files"][0]["path"] == "index.csv", f"summary.json counts the images and names the index file ({s['kinds']})")
    rows = open(os.path.join(dest, "manifest.csv")).read().splitlines()
    check(rows[0] == "path,bytes,mtime" and len(rows) == 5, "manifest.csv lists every file copied")
    check(not any(f.endswith(".part") for _, _, fs in os.walk(dest) for f in fs), "no half-written .part file is left behind")

    print("resume")
    r2 = I.run("Loving", drive, store, log=quiet)
    check(r2["copied"] == 0, "a second run copies nothing already in place")
    os.remove(os.path.join(dest, "Images", "1901", "RP-1.tif"))
    with open(os.path.join(dest, "Images", "1901", "RP-0.tif"), "wb") as fh:
        fh.write(b"short")
    r3 = I.run("Loving", drive, store, log=quiet)
    check(r3["copied"] == 2004 + 1004, f"a re-run copies only the missing file and the one that came out short ({r3['copied']} bytes)")
    check(os.path.getsize(os.path.join(dest, "Images", "1901", "RP-0.tif")) == 1004, "the short file is replaced in full")

    print("labels")
    r4 = I.run("Loving", drive, store, label="2026-11-update", log=quiet)
    check(r4["dest"].endswith(os.path.join("loving", "2026-11-update")) and r4["copied"] > 0, "a later delivery goes in its own folder")
    try:
        I.run("Loving", drive, store, label="../x", log=quiet)
        check(False, "a label with a path in it is refused")
    except SystemExit:
        check(True, "a label with a path in it is refused")

    print("space")
    with mock.patch.object(I, "free_bytes", return_value=100):
        try:
            I.run("Harris", drive, store, log=quiet)
            check(False, "a delivery bigger than the free space is refused before anything is copied")
        except SystemExit as e:
            check("not enough space" in str(e) and not os.path.exists(os.path.join(store, "harris")),
                  "a delivery bigger than the free space is refused before anything is copied")
    need = r["need"]
    with mock.patch.object(I, "free_bytes", return_value=int(need * 1.01)):
        try:
            I.run("Kenedy", drive, store, log=quiet)
            check(False, "the 2% margin is kept free")
        except SystemExit:
            check(True, "the 2% margin is kept free")
    check(I.free_bytes(os.path.join(store, "not", "made", "yet")) > 0, "free space is read from the nearest folder that exists")
    try:
        I.run("Loving", os.path.join(tmp, "no-drive"), store, log=quiet)
        check(False, "a missing drive is an error")
    except SystemExit:
        check(True, "a missing drive is an error")

    print("deploy")
    dc = open(os.path.join(ROOT, "deploy", "docker-compose.yml"), encoding="utf-8").read()
    svc = dc.split("deeds-import:", 1)[1].split("\n\n", 1)[0] if "deeds-import:" in dc else ""
    check('profiles: ["tools"]' in svc and "/drive:ro" in svc and ":/deeds" in svc and "ACRE_DEEDS: /deeds" in svc,
          "compose runs the import on demand only, with the drive read-only and the store at /deeds")
    env = open(os.path.join(ROOT, "deploy", ".env.example"), encoding="utf-8").read()
    check("ACRE_DEEDS=" in env and "DEED_DRIVE=" in env, "deploy/.env.example names the store and the drive")
    ign = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()
    check("cad_local/*" in ign, "the default store (cad_local/deeds) stays out of git")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{'all passed' if not FAILED else f'{FAILED} FAILED'}")
sys.exit(1 if FAILED else 0)
