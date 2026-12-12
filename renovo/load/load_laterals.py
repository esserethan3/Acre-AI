"""Horizontal laterals, whole and with their API number, for every county.

    python load/load_laterals.py --bundle path\\to\\documents_YYYYMMDD.zip
    python load/load_laterals.py --atlas  "C:\\...\\Atlas\\RRC - All Layers"

The statewide loader stored laterals as anonymous two-point segments for the
map. Splitting a horizontal well's production across the tracts its lateral
crosses needs the opposite: one row per lateral, carrying the well's API. This
reads well###l (lateral path, with API) and well###s (for the NAD27 -> NAD83
shift, the same median shift load_statewide applies to everything else) out of
each county's RRC Shp###.zip, either inside the RRC's all-counties download or
from a folder of the per-county zips, and writes COPY files plus _load.sql to
db/schema/_lateral_load/. Then:

    docker exec permian-db psql -U permian -d permian -f /schema/_lateral_load/_load.sql

which loads well_lateral_path and splits each well across tracts by footage
(schema/026_lateral_allocation.sql).
"""
import argparse, glob, io, os, re, shutil, sys, tempfile, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(os.path.dirname(DB), "scripts"))
import shapelib as S                                  # noqa: E402
from load_statewide import datum_shift, txt           # noqa: E402

OUT = os.path.join(DB, "schema", "_lateral_load")


def county_zips(a):
    """Yield (rrc3, zipfile.ZipFile) for every county bundle."""
    if a.bundle:
        outer = zipfile.ZipFile(a.bundle)
        for n in sorted(outer.namelist()):
            m = re.match(r"(?:.*/)?Shp(\d{3})\.zip$", n)
            if m:
                yield m.group(1), zipfile.ZipFile(io.BytesIO(outer.read(n)))
    else:
        for p in sorted(glob.glob(os.path.join(a.atlas, "Shp[0-9][0-9][0-9].zip"))):
            yield re.search(r"Shp(\d{3})", p).group(1), zipfile.ZipFile(p)


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--bundle", help="RRC all-counties zip holding Shp###.zip files")
    g.add_argument("--atlas", help="folder of Shp###.zip files")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--only", help="comma list of 3-digit county codes, for a test")
    a = ap.parse_args()
    only = set(a.only.split(",")) if a.only else None
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    n_cty = n_lat = 0
    with open(os.path.join(a.out, "stage_lateral_path.tsv"), "w", encoding="utf8", newline="\n") as fo:
        for rrc3, z in county_zips(a):
            if only and rrc3 not in only:
                continue
            want = {"well%sl.shp" % rrc3, "well%sl.shx" % rrc3, "well%sl.dbf" % rrc3, "well%ss.dbf" % rrc3}
            names = {os.path.basename(n).lower(): n for n in z.namelist()}
            if "well%sl.shp" % rrc3 not in names:
                continue
            tmp = tempfile.mkdtemp(prefix="lat_%s_" % rrc3)
            try:
                for w in want:
                    if w in names:
                        with z.open(names[w]) as src, open(os.path.join(tmp, w), "wb") as dst:
                            shutil.copyfileobj(src, dst)
                ws = os.path.join(tmp, "well%ss.dbf" % rrc3)
                dlon, dlat = datum_shift(S.read_dbf(ws)) if os.path.exists(ws) else (0.0, 0.0)
                recs = S.read_dbf(os.path.join(tmp, "well%sl.dbf" % rrc3))
                fips = "48" + rrc3
                for i, geom in S.read_shapes(os.path.join(tmp, "well%sl.shp" % rrc3)):
                    if not geom or i >= len(recs):
                        continue
                    r = recs[i]
                    api = re.sub(r"\D", "", txt(r, "API"))[-8:]
                    if len(api) != 8:
                        continue
                    parts = ["(" + ",".join("%.7f %.7f" % (x + dlon, y + dlat) for x, y in p) + ")"
                             for p in geom if len(p) >= 2]
                    if not parts:
                        continue
                    fo.write("\t".join([fips, api, txt(r, "API10"), txt(r, "STCODE"),
                                        txt(r, "SURFACE_ID"), txt(r, "BOTTOM_ID"),
                                        "SRID=4326;MULTILINESTRING(%s)" % ",".join(parts)]) + "\n")
                    n_lat += 1
                n_cty += 1
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    base = "/schema/" + os.path.basename(a.out.rstrip("/\\"))
    with open(os.path.join(a.out, "_load.sql"), "w", encoding="utf8", newline="\n") as fo:
        fo.write("\\set ON_ERROR_STOP on\n\\i '/schema/024_production_pdq.sql'\n\\i '/schema/026_lateral_allocation.sql'\n"
                 "TRUNCATE stage_lateral_path;\n"
                 "\\copy stage_lateral_path (county_fips, api8, api10, stcode, surface_id, bottom_id, wkt) FROM '%s/stage_lateral_path.tsv'\n"
                 "\\i '/schema/026b_lateral_split.sql'\n"
                 "\\i '/schema/025_link_production_pdq.sql'\n" % base)
    print("%d counties, %d laterals in %ds -> %s\nload with:\n    docker exec permian-db psql -U permian -d permian -f %s/_load.sql"
          % (n_cty, n_lat, time.time() - t0, a.out, base))


if __name__ == "__main__":
    main()
