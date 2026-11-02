"""Which Stanton test the row and the export disagree on: per tracking number, the shard's tests against WellTest.txt.
Reads only WellTest.txt (no names)."""
import csv, io, json, os, sys, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "etl"))
import oilfieldsupply, sdrwell
from pointgrid import within
lat, lon = 32.13, -101.79
m, rows, g = oilfieldsupply._load()
near = [rows[i] for i, d in within(rows, g, lat, lon, 5 * 1609.344)]
tns = {w["tn"]: w for w in near}
print("reports within 5 mi:", len(tns), "JOIN_CAP", oilfieldsupply.JOIN_CAP)
shard = {}
for tn, w in tns.items():
    rec = sdrwell.record(w.get("county"), tn) if w.get("county") else None
    shard[tn] = [(t.get("type") or "Unknown", t.get("form"), t.get("gpm"), t.get("raw") or t.get("yield")) for t in (rec or {}).get("tests") or []]
z = zipfile.ZipFile(sys.argv[1])
src = {}
with z.open("SDRDownload/WellTest.txt") as fh:
    for r in csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1", newline=""), delimiter="|"):
        tn = (r.get("WellReportTrackingNumber") or "").strip()
        if tn in tns:
            src.setdefault(tn, []).append(((r.get("TestType") or "").strip() or "Unknown", (r.get("Yield") or "").strip(),
                                           {k: v for k, v in r.items() if k in ("WellTestID", "TestType", "Yield", "Drawdown", "Hours")}))
for tn in sorted(tns):
    a = [x for x in src.get(tn, []) if x[1]]
    b = shard.get(tn, [])
    if len(a) != len(b):
        print(tn, "| export (with a yield):", [(k, y) for k, y, _r in a], "| all export rows:", [r for _k, _y, r in src.get(tn, [])], "| shard:", b,
              "| county:", tns[tn].get("county"), "| completed:", tns[tn].get("completed"))
