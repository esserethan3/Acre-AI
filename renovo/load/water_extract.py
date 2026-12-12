"""TWDB water wells -> COPY files for psql.

    python load/water_extract.py [stage ...]      stages: sdr plug gwdb levels wq  (default: all)

Reads straight from the TWDB downloads in ~/Downloads (no unzipping):

    SDRDownload.zip     Submitted Drillers Reports: every water-well and plugging
                        report filed since ~2001 (TDLR / TWDB TWRSRS)
    GWDBDownload.zip    Groundwater Database: wells the state monitors, with water
                        levels and water quality

and writes tab-separated files plus _load.sql into db/schema/_water_load/, which
the Docker container sees as /schema/_water_load. Then:

    docker exec permian-db psql -U permian -d permian -f /schema/_water_load/_load.sql

Water quality is reduced to the latest total dissolved solids, chloride, sulfate
and nitrate result per well (the full table is ~1.2 GB of every parameter).
"""
import csv, glob, io, os, sys, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.dirname(HERE)
OUT = os.path.join(DB, "schema", "_water_load")
DL = os.path.join(os.path.expanduser("~"), "Downloads")
csv.field_size_limit(1 << 30)


def find(pattern):
    for d in (DL, os.path.join(os.path.expanduser("~"), "mnt", "Downloads")):
        c = sorted(glob.glob(os.path.join(d, pattern)), key=os.path.getmtime)
        if c:
            return c[-1]
    sys.exit("not found: " + pattern)


def rows(z, name):
    with z.open(name) as fh:
        t = io.TextIOWrapper(fh, encoding="latin-1", newline="")
        head = t.readline().rstrip("\r\n").split("|")
        for line in t:
            f = line.rstrip("\r\n").split("|")
            if len(f) < len(head):
                f += [""] * (len(head) - len(f))
            yield dict(zip(head, f))


def clean(v):
    v = (v or "").replace("\\", "/").replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()
    return v if v else r"\N"


def num(v):
    try:
        float(v); return v.strip()
    except (TypeError, ValueError):
        return r"\N"


def date(v):
    v = (v or "").strip()[:10]
    return v if len(v) == 10 and v[4] == "-" else r"\N"


def writer(name):
    return open(os.path.join(OUT, name), "w", encoding="utf8", newline="\n")


def stage_sdr():
    z = zipfile.ZipFile(find("SDRDownload*.zip"))
    depth, level, comp = {}, {}, {}
    for r in rows(z, "SDRDownload/WellBoreHole.txt"):
        k = r["WellReportTrackingNumber"]
        try:
            b = float(r["BottomDepth"])
        except ValueError:
            continue
        if b > depth.get(k, -1):
            depth[k] = b
    for r in rows(z, "SDRDownload/WellLevels.txt"):
        k = r["WellReportTrackingNumber"]
        if num(r["Measurement"]) != r"\N" and k not in level:
            level[k] = (r["Measurement"], date(r["MeasurementDate"]), r["ArtesianFlow"])
    for r in rows(z, "SDRDownload/WellCompletion.txt"):
        comp.setdefault(r["WellReportTrackingNumber"], r["BoreholeCompletion"])
    n = 0
    with writer("sdr_well.tsv") as fo:
        for r in rows(z, "SDRDownload/WellData.txt"):
            k = r["WellReportTrackingNumber"]
            lv = level.get(k, ("", "", ""))
            fo.write("\t".join([
                clean(k), date(r["DateSubmitted"]), clean(r["OwnerName"]), clean(r["OwnerCity"]),
                clean(r["OwnerState"]), clean(r["OwnerWellNumber"]), clean(r["County"]),
                clean(r["WellAddress1"]), clean(r["WellLocationDescription"]), num(r["Elevation"]),
                num(r["CoordDDLat"]), num(r["CoordDDLong"]), clean(r["HorizontalDatumType"]),
                clean(r["LocationVerifiedByDriller"]), clean(r["KnownLocationError"]), clean(r["GridNumber"]),
                clean(r["TypeOfWork"]), clean(r["OriginalWellReportTrackingNumber"]),
                clean(r["ProposedUse"] + (" - " + r["ProposedUseOtherDesc"] if r["ProposedUseOtherDesc"] else "")),
                clean(r["PWSNo"]), date(r["DrillingStartDate"]), date(r["DrillingEndDate"]),
                num(str(depth[k])) if k in depth else r"\N", num(lv[0]), lv[1] or r"\N", num(lv[2]),
                clean(comp.get(k)), clean(r["PumpType"]), num(r["PumpDepth"]), clean(r["InjuriousWater"]),
                clean(r["CompanyName"]), clean(r["DrillerName"]), clean(r["LicenseNumber"]),
                clean(r["PluggingReportTrackingNumber"]), clean(r["Comments"])[:500]]) + "\n")
            n += 1
    print("sdr wells", n)


def stage_plug():
    z = zipfile.ZipFile(find("SDRDownload*.zip"))
    n = 0
    with writer("sdr_plug.tsv") as fo:
        for r in rows(z, "SDRDownload/PlugData.txt"):
            fo.write("\t".join([
                clean(r["PluggingReportTrackingNumber"]), date(r["DateSubmitted"]), clean(r["OwnerName"]),
                clean(r["OwnerWellNumber"]), clean(r["County"]), clean(r["WellLocationDescription"]),
                num(r["CoordDDLat"]), num(r["CoordDDLong"]), clean(r["HorizontalDatumType"]),
                clean(r["OriginalWellUse"] + (" - " + r["OriginalWellUseOtherDesc"] if r["OriginalWellUseOtherDesc"] else "")),
                clean(r["OriginalDrillDate"])[:10], clean(r["PluggingMethod"])[:300], date(r["PluggingDate"]),
                clean(r["CompanyName"]), clean(r["PluggerName"]), clean(r["LicenseNumber"]),
                clean(r["WellReportTrackingNumber"]), clean(r["Comments"])[:500]]) + "\n")
            n += 1
    print("sdr plugging reports", n)


def stage_gwdb():
    z = zipfile.ZipFile(find("GWDBDownload*.zip"))
    n = 0
    with writer("gwdb_well.tsv") as fo:
        for r in rows(z, "GWDBDownload/WellMain.txt"):
            fo.write("\t".join([
                clean(r["StateWellNumber"]), clean(r["County"]), clean(r["GCD"]), clean(r["AquiferCode"]),
                clean(r["AquiferCodeDescription"]), clean(r["Aquifer"]), clean(r["Classification"]),
                num(r["LatitudeDD"]), num(r["LongitudeDD"]), clean(r["CoordinateSource"]), clean(r["Owner"]),
                clean(r["Driller"]), num(r["WellDepth"]), num(r["LandSurfaceElevation"]),
                date(r["DrillingEndDate"]), clean(r["DrillingYear"]), clean(r["WellType"]), clean(r["WellUse"]),
                clean(r["WaterLevelStatus"]), clean(r["CurrentWaterLevelWell"]), clean(r["WaterQualityAvailable"]),
                clean(r["ReportingAgency"]), clean(r["WellReportTrackingNumber"]),
                clean(r["PluggingReportTrackingNumber"]), clean(r["USGSSiteNumber"]),
                clean(r["Remarks"])[:500]]) + "\n")
            n += 1
    print("gwdb wells", n)


def stage_levels():
    z = zipfile.ZipFile(find("GWDBDownload*.zip"))
    n = 0
    with writer("gwdb_level.tsv") as fo:
        for part in ("Major", "Minor", "Combination", "OtherUnassigned"):
            for r in rows(z, "GWDBDownload/WaterLevels%s.txt" % part):
                d = date(r["MeasurementDate"])
                if d == r"\N" and r["MeasurementYear"].isdigit():
                    d = "%s-%02d-%02d" % (r["MeasurementYear"], int(r["MeasurementMonth"] or 1) or 1,
                                          int(r["MeasurementDay"] or 1) or 1)
                fo.write("\t".join([clean(r["StateWellNumber"]), d, num(r["DepthFromLSD"]),
                                    num(r["WaterElevation"]), clean(r["Status"]), clean(part)]) + "\n")
                n += 1
    print("gwdb water levels", n)


WQ = {"70300": "tds", "70301": "tds", "00940": "chloride", "00941": "chloride",
      "00945": "sulfate", "00946": "sulfate", "71851": "nitrate", "71852": "nitrate"}
WQ_PARTS = ("Major", "Minor", "Combination", "OtherUnassigned")


def stage_wq():
    """Latest TDS / chloride / sulfate / nitrate per well. One water-quality file per
    call when WQ_PART is set (the files are large); results accumulate in a json."""
    import json
    z = zipfile.ZipFile(find("GWDBDownload*.zip"))
    acc_path = os.path.join(OUT, "_wq_acc.json")
    best = {tuple(k.split("|")): tuple(v) for k, v in json.load(open(acc_path)).items()} if os.path.exists(acc_path) else {}
    parts = [os.environ["WQ_PART"]] if os.environ.get("WQ_PART") else list(WQ_PARTS)
    for part in parts:
        for r in rows(z, "GWDBDownload/WaterQuality%s.txt" % part):
            p = WQ.get(r["ParameterCode"].strip().zfill(5))
            if not p or num(r["ParameterValue"]) == r"\N":
                continue
            k = (r["StateWellNumber"], p)
            d = date(r["SampleDate"])
            if k not in best or d > best[k][0]:
                best[k] = (d, r["ParameterValue"].strip(), r["ParameterFlag"].strip())
        print("  read", part)
    json.dump({"|".join(k): v for k, v in best.items()}, open(acc_path, "w"))
    with writer("gwdb_wq_latest.tsv") as fo:
        for (w, p), (d, v, fl) in best.items():
            fo.write("\t".join([clean(w), p, d, num(v), clean(fl)]) + "\n")
    print("gwdb latest water-quality results", len(best))


def write_load():
    with writer("_load.sql") as fo:
        fo.write("\\set ON_ERROR_STOP on\n\\i '/schema/032_water_wells.sql'\n"
                 "TRUNCATE stage_sdr_well, stage_sdr_plug, stage_gwdb_well, stage_gwdb_level, stage_gwdb_wq;\n")
        for t, f in (("stage_sdr_well", "sdr_well"), ("stage_sdr_plug", "sdr_plug"), ("stage_gwdb_well", "gwdb_well"),
                     ("stage_gwdb_level", "gwdb_level"), ("stage_gwdb_wq", "gwdb_wq_latest")):
            if os.path.exists(os.path.join(OUT, f + ".tsv")):
                fo.write("\\copy %s FROM '/schema/_water_load/%s.tsv'\n" % (t, f))
        fo.write("\\i '/schema/032b_water_merge.sql'\n")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    stages = sys.argv[1:] or ["sdr", "plug", "gwdb", "levels", "wq"]
    for s in stages:
        t0 = time.time(); globals()["stage_" + s](); print("  %s: %ds" % (s, time.time() - t0))
    write_load()
