#!/usr/bin/env python3
"""
load_county.py -- load one county's geometry and attributes into Postgres.

    python db/load/load_county.py 48329 --data output/permian_poc/data
    python db/load/load_county.py --all --data output/permian_poc/data

Reads the JSON that build_county_layers.py produced and writes county,
survey_tract, well, well_lateral and parcel. Tract, parcel and lease links are
NOT set here -- schema/005_link.sql resolves those in the database, where
PostGIS does the point-in-polygon properly.

Add --emit-dir DIR to write COPY .tsv files instead of connecting.
"""
import os, sys, json, argparse, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Sink, connect, multipolygon_wkt, point_wkt, line_wkt, norm_name, DROPPED

COUNTY_COLS = ["fips", "rrc", "name", "has_mineral_roll", "tracts", "wells",
               "parcels", "parcel_market_value", "well_in_tract_pct",
               "well_in_parcel_pct", "api_matched_pct", "datum_shift_lon",
               "datum_shift_lat", "built"]
TRACT_COLS = ["county_fips", "abstract_label", "survey_name", "block", "section",
              "acres", "wells", "wells_plugged", "vol12", "last_prod", "geom"]
WELL_COLS = ["api8", "county_fips", "operator", "lease_name", "field_name",
             "survey_name", "completion", "plug_date", "total_depth", "oil_gas",
             "horizontal", "abstract", "block", "section", "well_number",
             "on_schedule", "rrc_lease_id", "geom"]
LAT_COLS = ["county_fips", "geom"]
PARCEL_COLS = ["county_fips", "prop_id", "geo_id", "account", "owner_name",
               "owner_norm", "care_of", "mail_address", "legal_desc",
               "situs_address", "acres", "market_value", "land_value",
               "imp_value", "net_taxable", "category", "tax_agent",
               "deed_volume", "deed_page", "deed_date", "instrument",
               "exemption", "tax_year", "geom"]


def dict_get(arr, i):
    return arr[i] if isinstance(i, int) and 0 <= i < len(arr) else None


def api_lease_ids(path, rrc3):
    """api8 -> GAS_RRCID from rrc_api_master, the exact well-to-lease key."""
    import csv
    out = {}
    if not path or not os.path.exists(path):
        return out
    csv.field_size_limit(10 ** 7)
    with open(path, newline="", encoding="utf8", errors="replace") as fh:
        for row in csv.DictReader(fh):
            a = (row.get("APINUM") or "").strip()
            if not a.startswith(rrc3):
                continue
            k = (row.get("GAS_RRCID") or "").strip().lstrip("0")
            if k and a not in out:
                out[a] = k
    return out


def load(fips, data_dir, conn, emit_dir, context, api_master=None):
    t0 = time.time()
    base = json.load(open(os.path.join(data_dir, "%s_base.json" % fips), encoding="utf8"))
    meta, T, W = base["meta"], base["tracts"], base["wells"]
    ds = meta.get("datum_shift") or [None, None]

    if conn is not None:
        # a re-run replaces the county cleanly; every child table cascades
        with conn.cursor() as cur:
            cur.execute("DELETE FROM county WHERE fips = %s", (fips,))

    before = dict(DROPPED)
    cs = Sink("county", COUNTY_COLS, emit_dir)
    cs.add(meta["fips"], meta["rrc"], meta["name"],
           "true" if meta.get("has_mineral_roll") else "false",
           meta.get("tracts", 0), meta.get("wells", 0), meta.get("parcels", 0),
           meta.get("parcel_market_value", 0), meta.get("well_in_tract_pct"),
           meta.get("well_in_parcel_pct"), meta.get("api_matched_pct"),
           ds[0], ds[1], meta.get("built"))
    cs.flush(conn)

    ts = Sink("survey_tract", TRACT_COLS, emit_dir)
    for t in T:
        p = t["p"]
        g = multipolygon_wkt(t["g"])
        if not g:
            continue
        ts.add(fips, p.get("abs") or "-", p.get("survey"), p.get("block"),
               p.get("section"), p.get("acres"), p.get("wells", 0),
               p.get("plugged", 0), p.get("vol12") or None,
               p.get("last_prod") or None, g)
    n_t = ts.flush(conn)

    leaseid = api_lease_ids(api_master, meta["rrc"])
    OPS, LSE, FLD, SUR = W.get("ops", []), W.get("lse", []), W.get("fld", []), W.get("sur", [])
    ws = Sink("well", WELL_COLS, emit_dir)
    for w in W["w"]:
        ws.add(w[2], fips, dict_get(OPS, w[3]), dict_get(LSE, w[4]),
               dict_get(FLD, w[5]), dict_get(SUR, w[6]), w[7] or None,
               w[8] or None, w[9], w[10] or None,
               "true" if w[11] else "false", w[12] or None, w[13] or None,
               w[14] or None, w[15] or None, w[16] or None,
               leaseid.get(w[2]), point_wkt(w[0], w[1]))
    n_w = ws.flush(conn)

    ls = Sink("well_lateral", LAT_COLS, emit_dir)
    for L in W.get("lat", []):
        ls.add(fips, line_wkt(L[0], L[1], L[2], L[3]))
    n_l = ls.flush(conn)

    n_p = 0
    ppath = os.path.join(data_dir, "%s_parcels.json" % fips)
    if os.path.exists(ppath):
        ps = Sink("parcel", PARCEL_COLS, emit_dir)
        for q in json.load(open(ppath, encoding="utf8")):
            g = multipolygon_wkt(q.get("g"))
            if not g:
                continue
            ps.add(fips, q.get("pid") or None, q.get("geo") or None,
                   q.get("acct") or None, q.get("o") or None,
                   norm_name(q.get("o")) or None, q.get("care") or None,
                   q.get("ma") or None, q.get("leg") or q.get("ld") or None,
                   q.get("sa") or None, q.get("acr") or None,
                   q.get("mv") or None, q.get("lv") or None, q.get("iv") or None,
                   q.get("nt") or None, q.get("cat") or None, q.get("agt") or None,
                   q.get("dv") or None, q.get("dp") or None, q.get("dd") or None,
                   q.get("inst") or None, q.get("exm") or None,
                   q.get("yr") or None, g)
        n_p = ps.flush(conn)

    dr = DROPPED["rings"] - before["rings"]
    df = DROPPED["features"] - before["features"]
    note = ""
    if dr or df:
        note = "  (dropped %s degenerate ring%s%s)" % (
            format(dr, ","), "" if dr == 1 else "s",
            ", %s feature%s with nothing left" % (format(df, ","), "" if df == 1 else "s")
            if df else "")
    print("%-8s tracts %-6s wells %-7s laterals %-6s parcels %-7s  %.0fs%s" % (
        meta["name"], format(n_t, ","), format(n_w, ","),
        format(n_l, ","), format(n_p, ","), time.time() - t0, note))
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fips", nargs="*")
    ap.add_argument("--data", default="output/permian_poc/data")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--emit-dir")
    ap.add_argument("--api-master", default="rrc_api_master.csv",
                    help="rrc_api_master.csv, for the well-to-lease RRC id")
    a = ap.parse_args()

    reg = json.load(open(os.path.join(a.data, "index.json"), encoding="utf8"))
    want = [c["fips"] for c in reg["counties"]] if a.all else a.fips
    if not want:
        sys.exit("name at least one FIPS, or pass --all")

    ctx = None
    cpath = os.path.join(a.data, "context.json")
    if os.path.exists(cpath):
        ctx = json.load(open(cpath, encoding="utf8"))

    with connect(a.emit_dir) as conn:
        for f in want:
            load(f, a.data, conn, a.emit_dir, ctx, a.api_master)
        if ctx and not a.emit_dir:
            # county outlines, for the context layer and for bbox lookups
            with conn.cursor() as cur:
                for c in ctx["counties"]:
                    g = multipolygon_wkt(c["g"])
                    if g:
                        cur.execute("UPDATE county SET geom = %s::geometry "
                                    "WHERE fips = %s", (g, c["f"]))
    if a.emit_dir:
        print("COPY files written to %s -- run: psql -f %s/_load.sql"
              % (a.emit_dir, a.emit_dir))


if __name__ == "__main__":
    main()
