"""RRC drilling permits (Form W-1) -> COPY files for psql.

    python load/permit_extract.py [zip] [--test]

Reads the RRC "Drilling Permit Master and Trailer, end of month (includes
latitudes and longitudes)" monthly files (daf420.dat.MM-DD-YYYY), straight from
the zip, oldest month first, and keeps each permit's latest version.
Layout: RRC manual OGA049M. Record 01 (status root) matches the manual's
positions; record 02 (permit master) sits 2 bytes left of the printed
positions (the manual counts its record id at 3-4); 14/15 carry surface /
bottom-hole longitude and latitude as text ("14: -95.5090035  31.6754149").

Writes db/schema/_permit_load/{permit.tsv, permit_field.tsv, _load.sql}.
"""
import glob, os, re, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.dirname(HERE)
OUT = os.path.join(DB, "schema", "_permit_load")
DIST = dict(zip(["%02d" % i for i in range(1, 15)], "01 02 03 04 05 06 6E 7B 7C 08 8A 8B 09 10".split()))


def s(rec, a, b):            # 1-based inclusive, as in the manual
    return rec[a - 1:b].strip()


def d8(v):
    v = (v or "").strip()
    if len(v) == 8 and v.isdigit() and v != "00000000" and v[:2] in ("19", "20"):
        if 1 <= int(v[4:6]) <= 12 and 1 <= int(v[6:8]) <= 31:
            return "%s-%s-%s" % (v[:4], v[4:6], v[6:8])
    return r"\N"


def n(v, dec=0):
    v = (v or "").strip()
    if not v.isdigit():
        return r"\N"
    x = int(v)
    if x == 0:
        return r"\N"
    return str(x / 10 ** dec) if dec else str(x)


def t(v):
    v = (v or "").replace("\\", "/").replace("\t", " ").strip()
    return v if v else r"\N"


def p2(r, a, b):             # record 02: manual position minus 2
    return s(r, a - 2, b - 2)


def parse(text, month):
    """Yield (permit dict, [field numbers])."""
    cur = None
    for line in text.split("\r\n"):
        if len(line) < 2:
            continue
        k = line[:2]
        if k == "01":
            if cur:
                yield cur
            cur = dict(month=month, status_no=s(line, 3, 9), status_seq=s(line, 10, 11),
                       county_code=s(line, 12, 14), lease_name=s(line, 15, 46),
                       district=DIST.get(s(line, 47, 48), s(line, 47, 48)), operator_no=s(line, 49, 54),
                       app_received=d8(s(line, 59, 66)), operator_name=s(line, 67, 98),
                       status_flag=s(line, 101, 101), permit_no=s(line, 113, 119),
                       issued=d8(s(line, 120, 127)), withdrawn=d8(s(line, 128, 135)),
                       well_no=s(line, 157, 162), ecap=s(line, 183, 183), fields=[])
        elif cur is None:
            continue
        elif k == "02":
            cur.update(permit_no=cur["permit_no"] or p2(line, 5, 11),
                       total_depth=n(p2(line, 57, 61)), type_app=p2(line, 68, 69), other_expl=p2(line, 70, 99),
                       received=d8(p2(line, 124, 131)), pmt_issued=d8(p2(line, 132, 139)),
                       amended=d8(p2(line, 140, 147)), extended=d8(p2(line, 148, 155)),
                       spud=d8(p2(line, 156, 163)), surface_casing=d8(p2(line, 164, 171)),
                       well_status=p2(line, 172, 172), well_status_date=d8(p2(line, 173, 180)),
                       expired=d8(p2(line, 181, 188)), cancelled=d8(p2(line, 189, 196)),
                       cancel_reason=p2(line, 197, 226), substandard=p2(line, 228, 228),
                       rule37_case=n(p2(line, 231, 237)), section=p2(line, 246, 253), block=p2(line, 254, 263),
                       survey=p2(line, 264, 318), abstract=p2(line, 319, 324), acres=n(p2(line, 328, 335), 2),
                       miles=n(p2(line, 336, 341), 2), direction=p2(line, 342, 347), city=p2(line, 348, 360),
                       lease_ft1=n(p2(line, 361, 368), 2), lease_dir1=p2(line, 369, 381),
                       lease_ft2=n(p2(line, 382, 389), 2), lease_dir2=p2(line, 390, 402),
                       survey_ft1=n(p2(line, 403, 410), 2), survey_dir1=p2(line, 411, 423),
                       survey_ft2=n(p2(line, 424, 431), 2), survey_dir2=p2(line, 432, 444),
                       directional=p2(line, 484, 484), sidetrack=p2(line, 485, 485),
                       horizontal=p2(line, 496, 496), api=p2(line, 505, 512))
        elif k == "03":
            f = s(line, 3, 10)
            if f.isdigit() and f not in cur["fields"]:
                cur["fields"].append(f)
        elif k in ("14", "15"):
            m = re.findall(r"-?\d+\.\d+", line[3:])
            if len(m) >= 2:
                cur["surf" if k == "14" else "bhl"] = (m[0], m[1])
    if cur:
        yield cur


COLS = ["permit_no", "status_no", "status_seq", "month", "county_code", "district", "lease_name", "well_no",
        "operator_no", "operator_name", "type_app", "other_expl", "total_depth", "app_received", "received",
        "issued", "pmt_issued", "amended", "extended", "spud", "surface_casing", "well_status",
        "well_status_date", "expired", "cancelled", "cancel_reason", "withdrawn", "status_flag", "substandard",
        "rule37_case", "section", "block", "survey", "abstract", "acres", "miles", "direction", "city",
        "lease_ft1", "lease_dir1", "lease_ft2", "lease_dir2", "survey_ft1", "survey_dir1", "survey_ft2",
        "survey_dir2", "directional", "sidetrack", "horizontal", "api", "surf_lon", "surf_lat", "bhl_lon",
        "bhl_lat", "ecap"]


def row(p):
    p = dict(p)
    p["surf_lon"], p["surf_lat"] = p.get("surf", (r"\N", r"\N"))
    p["bhl_lon"], p["bhl_lat"] = p.get("bhl", (r"\N", r"\N"))
    api = re.sub(r"\D", "", p.get("api") or "")
    p["api"] = api if len(api) == 8 and api != "00000000" else r"\N"
    out = []
    for c in COLS:
        v = p.get(c)
        out.append(v if isinstance(v, str) and v.startswith("\\N") else t(v))
    return "\t".join(out)


def month_key(name, info=None):
    m = re.search(r"(\d\d)-(\d\d)-(\d{4})$", name)
    if m:
        return (m.group(3), m.group(1), m.group(2), "0000")
    if info is not None:   # an undated daily file: use the time the RRC wrote it
        y, mo, d, hh, mi, _ = info.date_time
        return ("%04d" % y, "%02d" % mo, "%02d" % d, "%02d%02d" % (hh, mi))
    return ("0", "0", "0", "0000")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    zpath = args[0] if args else sorted(glob.glob(os.path.join(os.path.expanduser("~"), "mnt", "Downloads", "RRC_drilling_permits*.zip")) +
                                        glob.glob(os.path.join(os.path.expanduser("~"), "Downloads", "RRC_drilling_permits*.zip")))[-1]
    # extra zips (the nightly "Master and Trailer, Daily File") are layered on top: --add=path[,path]
    adds = [a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--add=")]
    if "--auto-daily" in sys.argv:   # every other zip in Downloads holding daf420 files (the nightly downloads)
        for d in (os.path.join(os.path.expanduser("~"), "Downloads"), os.path.join(os.path.expanduser("~"), "mnt", "Downloads")):
            for f in sorted(glob.glob(os.path.join(d, "*.zip")), key=os.path.getmtime):
                if os.path.abspath(f) == os.path.abspath(zpath) or os.path.getsize(f) > 100e6:
                    continue
                try:
                    if any(os.path.basename(n).startswith("daf420") for n in zipfile.ZipFile(f).namelist()):
                        adds.append(f)
                except zipfile.BadZipFile:
                    pass
    files = []
    for zp in [zpath] + [x for a in adds for x in a.split(",")]:
        z = zipfile.ZipFile(zp)
        for info in z.infolist():
            if os.path.basename(info.filename).startswith("daf420"):
                files.append((month_key(info.filename, info), z, info.filename))
    files.sort(key=lambda f: f[0])
    names = [f[2] for f in files]
    if "--test" in sys.argv:
        files = files[-1:]
    latest = {}
    for (y, mo, d, hm), z, nm in files:
        for p in parse(z.read(nm).decode("latin-1"), "%s-%s-%s" % (y, mo, d)):
            key = p.get("permit_no") or ("S" + p["status_no"])
            prev = latest.get(key)
            if prev:   # keep coordinates seen in an earlier month if the newer copy has none
                for c in ("surf", "bhl"):
                    if c not in p and c in prev:
                        p[c] = prev[c]
            latest[key] = p
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "permit.tsv"), "w", encoding="utf8", newline="\n") as fo, \
         open(os.path.join(OUT, "permit_field.tsv"), "w", encoding="utf8", newline="\n") as ff:
        for key, p in latest.items():
            fo.write(row(p) + "\n")
            for f in p["fields"]:
                ff.write("%s\t%s\n" % (t(p.get("permit_no") or ("S" + p["status_no"])), f))
    with open(os.path.join(OUT, "_load.sql"), "w", encoding="utf8", newline="\n") as fo:
        fo.write("\\set ON_ERROR_STOP on\n\\i '/schema/033_permits.sql'\nTRUNCATE stage_permit, stage_permit_field;\n"
                 "\\copy stage_permit FROM '/schema/_permit_load/permit.tsv'\n"
                 "\\copy stage_permit_field FROM '/schema/_permit_load/permit_field.tsv'\n"
                 "\\i '/schema/033b_permit_merge.sql'\n")
    print("%d monthly files, %d permits, %d with surface coordinates" %
          (len(names), len(latest), sum(1 for p in latest.values() if "surf" in p)))
    if "--test" in sys.argv:
        for p in list(latest.values())[:3]:
            print({k: v for k, v in p.items() if v not in ("", r"\N", [], None)})


if __name__ == "__main__":
    main()
