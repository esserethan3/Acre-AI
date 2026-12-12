#!/usr/bin/env python3
"""
load_statewide.py -- load every Texas county straight from source into Postgres.

    python db\\load\\load_statewide.py --atlas "C:\\Users\\<you>\\OneDrive\\Desktop\\Atlas\\RRC - All Layers"

Reads the RRC county bundles and the TxGIO parcel shapefiles directly -- no
intermediate JSON -- and COPYs wells, laterals, survey tracts and parcels into
the database one county at a time.

Counties already loaded are skipped by default, so a county carrying a mineral
roll is never deleted out from under its owners. Progress is written to a state
file after every county, so an interrupted run resumes where it stopped.

Before a full run:   psql -f schema/009_bulk_prep.sql      (drops heavy indexes)
After:               psql -f schema/010_bulk_done.sql
                     psql -f schema/003_indexes.sql
                     psql -f schema/005_link.sql
"""
import os, sys, csv, json, math, time, glob, zipfile, shutil, argparse, tempfile, re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                       # db/
PROJ = os.path.dirname(ROOT)                       # project root
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(PROJ, "scripts"))
from common import Sink, env_dsn, multipolygon_wkt, point_wkt, line_wkt, norm_name, DROPPED
import shapelib as S

csv.field_size_limit(10 ** 7)
R_MERC = 20037508.342789244
STATE_FILE = os.path.join(ROOT, ".statewide_progress.json")

TRACT_COLS = ["county_fips", "abstract_label", "survey_name", "block", "section",
              "acres", "geom"]
WELL_COLS = ["api8", "county_fips", "operator", "lease_name", "field_name",
             "survey_name", "completion", "plug_date", "total_depth", "oil_gas",
             "horizontal", "abstract", "block", "section", "well_number",
             "on_schedule", "rrc_lease_id", "geom"]
LAT_COLS = ["county_fips", "geom"]
PARCEL_COLS = ["county_fips", "prop_id", "geo_id", "owner_name", "owner_norm",
               "care_of", "mail_address", "legal_desc", "situs_address", "acres",
               "market_value", "land_value", "imp_value", "tax_year", "geom"]


def txt(rec, k):
    v = rec.get(k)
    if v is None:
        return ""
    if isinstance(v, bytes):
        v = v.decode("utf8", "replace")
    return str(v).strip()


def num(s, d=0.0):
    try:
        return float(s)
    except Exception:
        return d


def unmerc(x, y):
    return (x / R_MERC * 180.0,
            math.degrees(2.0 * math.atan(math.exp(y / R_MERC * math.pi)) - math.pi / 2.0))


def ring_acres(ring, latref):
    kx = math.cos(math.radians(latref)) * 111320.0
    a = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        a += (x1 * kx) * (y2 * 110540.0) - (x2 * kx) * (y1 * 110540.0)
    return abs(a) / 2.0 / 4046.8564224


def datum_shift(wdbf):
    dl, da = [], []
    for r in wdbf:
        a, b = num(txt(r, "LONG83")), num(txt(r, "LONG27"))
        c, d = num(txt(r, "LAT83")), num(txt(r, "LAT27"))
        if a and b and c and d:
            dl.append(a - b); da.append(c - d)
    if not dl:
        return 0.0, 0.0
    dl.sort(); da.sort()
    return dl[len(dl) // 2], da[len(da) // 2]


def load_api_master(path):
    """api8 -> (attrs tuple). One pass over the whole file, kept in memory.

    The per-county loader read this 224 MB file once per county; at 254
    counties that is most of a day of pure CSV parsing."""
    out = {}
    if not path or not os.path.exists(path):
        print("  ! no rrc_api_master.csv -- wells will carry no attributes")
        return out
    t0 = time.time()
    with open(path, newline="", encoding="utf8", errors="replace") as f:
        for row in csv.DictReader(f):
            a = (row.get("APINUM") or "").strip()
            if not a or a in out:
                continue
            out[a] = (
                (row.get("OPERATOR") or "").strip() or None,
                (row.get("LEASE_NAME") or "").strip() or None,
                (row.get("FIELD_NAME") or "").strip() or None,
                (row.get("SURVEY") or "").strip() or None,
                (row.get("COMPLETION") or "").strip() or None,
                (row.get("PLUG_DATE") or "").strip() or None,
                int(num(row.get("TOTAL_DEPT"))) or None,
                ((row.get("OIL_GAS_CO") or "").strip()[:1]) or None,
                (row.get("ABSTRACT") or "").strip() or None,
                (row.get("BLOCK") or "").strip() or None,
                (row.get("SECTION") or "").strip() or None,
                (row.get("WELLID") or "").strip() or None,
                ((row.get("ON_OFF_SCH") or "").strip()[:1]) or None,
                ((row.get("GAS_RRCID") or "").strip().lstrip("0")) or None,
            )
    print("  api master: %s wells in %.0fs" % (format(len(out), ","), time.time() - t0))
    return out


def extract_layers(atlas, rrc3, dest):
    """Pull just the five layers we need out of Shp###.zip."""
    zp = os.path.join(atlas, "Shp%s.zip" % rrc3)
    if not os.path.exists(zp):
        return False
    want = re.compile(r'^(well%ss|well%sb|well%sl|surv%sp|cty%sg)\.(shp|shx|dbf|prj|cpg)$'
                      % (rrc3, rrc3, rrc3, rrc3, rrc3))
    try:
        z = zipfile.ZipFile(zp)
    except Exception as e:
        print("  ! %s unreadable: %s" % (os.path.basename(zp), e))
        return False
    n = 0
    for m in z.namelist():
        b = os.path.basename(m)
        if want.match(b):
            with z.open(m) as src, open(os.path.join(dest, b), "wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
            n += 1
    return n > 0


def county_rows(fips, rrc3, tmp, parcel_dir, api):
    """Yield the four sinks' worth of rows for one county."""
    d = tmp
    wdbf_p = os.path.join(d, "well%ss.dbf" % rrc3)
    if not os.path.exists(wdbf_p):
        return None
    wdbf = S.read_dbf(wdbf_p)
    dlon, dlat = datum_shift(wdbf)

    horiz = set()
    bp = os.path.join(d, "well%sb.dbf" % rrc3)
    if os.path.exists(bp):
        for r in S.read_dbf(bp):
            if txt(r, "STCODE").upper().startswith("H"):
                horiz.add(txt(r, "API"))

    wells = []
    for r in wdbf:
        lon, lat = num(txt(r, "LONG83")), num(txt(r, "LAT83"))
        if not lon or not lat:
            continue
        a = txt(r, "API")
        m = api.get(a) or (None,) * 14
        wells.append([a, fips, m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7],
                      "true" if a in horiz else "false", m[8], m[9], m[10],
                      m[11] or txt(r, "WELLID") or None, m[12], m[13],
                      point_wkt(lon, lat)])

    lats = []
    lp = os.path.join(d, "well%sl.shp" % rrc3)
    if os.path.exists(lp):
        for _, g in S.read_shapes(lp):
            if not g:
                continue
            for part in g:
                for j in range(len(part) - 1):
                    x1, y1 = part[j]; x2, y2 = part[j + 1]
                    lats.append([fips, line_wkt(x1 + dlon, y1 + dlat,
                                                x2 + dlon, y2 + dlat)])

    tracts = []
    sp = os.path.join(d, "surv%sp.shp" % rrc3)
    if os.path.exists(sp):
        sdbf = S.read_dbf(sp.replace(".shp", ".dbf"))
        for i, g in S.read_shapes(sp):
            if not g:
                continue
            rec = sdbf[i] if i < len(sdbf) else {}
            gs = [S.simplify([(x + dlon, y + dlat) for x, y in ring], 0.00012) for ring in g]
            gs = [r for r in gs if len(r) >= 3]
            wkt = multipolygon_wkt(gs)
            if not wkt:
                continue
            ys = [p[1] for r in gs for p in r]
            acres = ring_acres(gs[0], (min(ys) + max(ys)) / 2.0)
            tracts.append([fips, txt(rec, "ABSTRACT_L") or "-", txt(rec, "LEVEL1_SUR") or None,
                           txt(rec, "LEVEL2_BLO") or None, txt(rec, "LEVEL3_SUR") or None,
                           round(acres, 1), wkt])

    parcels = []
    pat = glob.glob(os.path.join(parcel_dir, "stratmap25-landparcels_%s_lp" % fips,
                                 "shp", "*.shp"))
    if pat:
        pshp = pat[0]
        pdbf = S.read_dbf(pshp.replace(".shp", ".dbf"))
        prj = ""
        pp = pshp.replace(".shp", ".prj")
        if os.path.exists(pp):
            prj = open(pp, encoding="utf8", errors="replace").read()
        merc = "PROJCS" in prj.upper() and "MERCATOR" in prj.upper()
        first = True
        for i, g in S.read_shapes(pshp):
            if not g:
                continue
            if first:
                first = False
                mag = abs(g[0][0][0])
                merc = mag > 180                      # the .prj lies often enough
            rec = pdbf[i] if i < len(pdbf) else {}
            gs = [[(unmerc(x, y) if merc else (x, y)) for x, y in ring] for ring in g]
            wkt = multipolygon_wkt(gs)
            if not wkt:
                continue
            acr = num(txt(rec, "LEGAL_AREA")) or num(txt(rec, "GIS_AREA"))
            own = txt(rec, "OWNER_NAME")
            parcels.append([fips, txt(rec, "Prop_ID") or None, txt(rec, "GEO_ID") or None,
                            own or None, norm_name(own) or None,
                            txt(rec, "NAME_CARE") or None,
                            " ".join(x for x in [txt(rec, "MAIL_ADDR"), txt(rec, "MAIL_CITY"),
                                                 txt(rec, "MAIL_STAT"), txt(rec, "MAIL_ZIP")] if x) or None,
                            txt(rec, "LEGAL_DESC") or None, txt(rec, "SITUS_ADDR") or None,
                            round(acr, 3) or None,
                            int(num(txt(rec, "MKT_VALUE"))) or None,
                            int(num(txt(rec, "LAND_VALUE"))) or None,
                            int(num(txt(rec, "IMP_VALUE"))) or None,
                            txt(rec, "TAX_YEAR") or None, wkt])
    return tracts, wells, lats, parcels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--atlas", required=True, help='the "RRC - All Layers" folder')
    ap.add_argument("--parcels", default=os.path.join(PROJ, "data", "parcels_temp"))
    ap.add_argument("--api-master", default=os.path.join(PROJ, "rrc_api_master.csv"))
    ap.add_argument("--only", help="comma-separated FIPS to load, instead of all")
    ap.add_argument("--limit", type=int, help="stop after N counties (for a trial run)")
    ap.add_argument("--reload", action="store_true",
                    help="reload counties already loaded -- DELETES their mineral data")
    ap.add_argument("--restart", action="store_true", help="ignore the progress file")
    a = ap.parse_args()

    try:
        import psycopg
    except ImportError:
        sys.exit('psycopg 3 is not installed: python -m pip install -r requirements.txt')

    done = {}
    if os.path.exists(STATE_FILE) and not a.restart:
        done = json.load(open(STATE_FILE))
    t_start = time.time()

    with psycopg.connect(env_dsn()) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT fips, name, is_loaded FROM county ORDER BY fips")
            counties = cur.fetchall()
        if not counties:
            sys.exit("county table is empty -- run load_context.py first")

        if a.only:
            want = {x.strip() for x in a.only.split(",")}
            counties = [c for c in counties if c[0] in want]
        todo = [c for c in counties
                if (a.reload or not c[2]) and c[0] not in done]
        print("%d counties in the register, %d to load, %d already done"
              % (len(counties), len(todo), len(done)))
        if a.limit:
            todo = todo[:a.limit]
        if not todo:
            print("nothing to do")
            return

        api = load_api_master(a.api_master)
        tot = {"t": 0, "w": 0, "l": 0, "p": 0}

        for idx, (fips, name, is_loaded) in enumerate(todo, 1):
            t0 = time.time()
            rrc3 = fips[2:]
            tmp = tempfile.mkdtemp(prefix="permian_%s_" % fips)
            try:
                if not extract_layers(a.atlas, rrc3, tmp):
                    print("%3d/%d  %-14s no RRC bundle -- skipped" % (idx, len(todo), name))
                    done[fips] = {"skipped": "no rrc bundle"}
                    continue
                got = county_rows(fips, rrc3, tmp, a.parcels, api)
                if got is None:
                    print("%3d/%d  %-14s no well layer -- skipped" % (idx, len(todo), name))
                    done[fips] = {"skipped": "no well layer"}
                    continue
                tracts, wells, lats, parcels = got

                if a.reload and is_loaded:
                    with conn.cursor() as cur:
                        cur.execute("DELETE FROM survey_tract WHERE county_fips=%s", (fips,))
                        cur.execute("DELETE FROM well         WHERE county_fips=%s", (fips,))
                        cur.execute("DELETE FROM well_lateral WHERE county_fips=%s", (fips,))
                        cur.execute("DELETE FROM parcel       WHERE county_fips=%s", (fips,))

                for rows, cols, table in ((tracts, TRACT_COLS, "survey_tract"),
                                          (wells, WELL_COLS, "well"),
                                          (lats, LAT_COLS, "well_lateral"),
                                          (parcels, PARCEL_COLS, "parcel")):
                    if not rows:
                        continue
                    sink = Sink(table, cols, None)
                    for r in rows:
                        sink.add(*r)
                    sink.flush(conn)

                with conn.cursor() as cur:
                    cur.execute("UPDATE county SET is_loaded = true, tracts=%s, wells=%s, "
                                "parcels=%s WHERE fips=%s",
                                (len(tracts), len(wells), len(parcels), fips))
                conn.commit()
                tot["t"] += len(tracts); tot["w"] += len(wells)
                tot["l"] += len(lats); tot["p"] += len(parcels)
                done[fips] = {"tracts": len(tracts), "wells": len(wells),
                              "laterals": len(lats), "parcels": len(parcels),
                              "secs": round(time.time() - t0, 1)}
                el = time.time() - t_start
                eta = el / idx * (len(todo) - idx)
                print("%3d/%d  %-14s tracts %-6s wells %-7s lat %-7s parcels %-8s  %4.0fs   eta %.0fm"
                      % (idx, len(todo), name, format(len(tracts), ","), format(len(wells), ","),
                         format(len(lats), ","), format(len(parcels), ","),
                         time.time() - t0, eta / 60))
            except Exception as e:
                conn.rollback()
                print("%3d/%d  %-14s FAILED: %s" % (idx, len(todo), name, str(e)[:120]))
                done[fips] = {"failed": str(e)[:200]}
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
                json.dump(done, open(STATE_FILE, "w"), indent=0)

    fails = [k for k, v in done.items() if "failed" in v]
    print("\n%s tracts, %s wells, %s laterals, %s parcels in %.0f min"
          % (format(tot["t"], ","), format(tot["w"], ","), format(tot["l"], ","),
             format(tot["p"], ","), (time.time() - t_start) / 60))
    print("dropped %s degenerate rings across %s features"
          % (format(DROPPED["rings"], ","), format(DROPPED["features"], ",")))
    if fails:
        print("%d counties failed: %s" % (len(fails), ", ".join(fails[:12])))
        print("re-run to retry them; the progress file skips what succeeded")
    print("\nnext: 010_bulk_done.sql, 003_indexes.sql, 005_link.sql, then verify.py")


if __name__ == "__main__":
    main()
