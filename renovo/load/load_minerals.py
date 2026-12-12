#!/usr/bin/env python3
"""
load_minerals.py -- load one county's CAD mineral roll at full grain.

    python db/load/load_minerals.py 48329 \
        --flat   "<3. MINERAL DATA FLAT TEXT FILE.TXT>" \
        --leases data/processed/midland_cad/6_yr_x_yr_appraisals_leases.csv \
        --years  data/processed/midland_cad/6_yr_x_yr_appraisals_lease_years.csv

Unlike the JSON pipeline, this keeps every interest record rather than a
per-tract rollup, so an owner's whole position is queryable. Placement onto
tracts and the value apportionment happen in schema/005_link.sql, in the
database.

Add --emit-dir DIR to write COPY .tsv files instead of connecting.
"""
import os, sys, csv, re, argparse, time, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import Sink, connect, norm_name

csv.field_size_limit(10 ** 7)
RECLEN = 2260
F = {"interest_type": (17, 17), "decimal": (34, 40), "lease_name": (41, 70),
     "operator": (71, 90), "desc1": (91, 120), "desc2": (121, 150),
     "owner_name": (151, 180), "in_care_of": (181, 210), "street": (211, 240),
     "city_state_zip": (241, 270), "rrc_number": (271, 282), "acres": (585, 593),
     "owner_number": (594, 600), "lease_number": (601, 607), "privacy": (696, 696)}
ENTITY = re.compile(r'\b(LLC|L L C|LP|L P|INC|CORP|COMPANY|CO|TRUST|LTD|PARTNERSHIP|'
                    r'ROYALT\w*|MINERALS?|OIL|GAS|ENERGY|RESOURCES|OPERATING|E&P|BANK|'
                    r'ESTATE|FOUNDATION|CHURCH|UNIVERSITY|ASSN|ASSOCIATION|PROPERTIES|'
                    r'INVESTMENT\w*|HOLDINGS|FUND|GP|LLP)\b')
# Abstract numbers, as the CADs actually write them. Measured over real rolls:
# Martin uses "A-542" 81% of the time, "A 883" 6%, "A101" 6%; Borden writes
# "A- 297" and "A -182". Requiring the dash cost Martin 11 points of coverage;
# allowing any separator reads "BLK A52" as abstract 52. So: accept all three
# spellings, then reject a match that sits directly after BLK or BLOCK.
# Coverage: Martin 92.2%, Borden 66.5% (against 92.3% / 37.6% before).
ABS = re.compile(r'\bA\s{0,3}-?\s{0,3}(\d{1,4}[A-Z]?)\b')
ABS_BLOCK = re.compile(r'BL(?:K|OCK)\s*$')


def abstract_of(desc):
    """The first abstract number in a description that is not a block letter."""
    for m in ABS.finditer(desc):
        if ABS_BLOCK.search(desc[:m.start()]):
            continue
        return m.group(1)
    return None
CSZ = re.compile(r'^(.*?)\s{2,}([A-Z]{2})\s*(\d{5})(?:-?(\d{4}))?')

SHEET_COLS = ["county_fips", "lease_number", "rrc_number", "rrc_county_code",
              "lease_name", "operator_name", "field_name", "well_count",
              "depth_ft", "ri_decimal", "wi_decimal", "ri_value", "wi_value",
              "value_88", "equipment_value", "oil_price", "gas_price",
              "discount_pct", "tax_year"]
YEAR_COLS = ["lease_sheet_id", "year_index", "oil_bbl", "gas_mcf", "oil_price",
             "gas_price", "wi_gross", "operating_exp", "wi_net", "pv_wi_net",
             "pv_ri_net"]
OWNER_COLS = ["county_fips", "owner_number", "name", "name_norm", "is_entity",
              "in_care_of", "street", "city", "state_abbr", "zip", "mail_line"]
INT_COLS = ["county_fips", "owner_number", "interest_type", "decimal_interest",
            "acres", "rrc_number", "lease_name", "operator", "abstract_label",
            "block", "section"]

# The survey grid stores a block together with its township -- "43 T2S", "B15"
# -- while a roll writes them apart: "T&P T1S BLK 43 SEC 11". Recombine so the
# two sides can be compared.
BLK = re.compile(r'\bBLK\s*([A-Z0-9][A-Z0-9-]*)')
SEC = re.compile(r'\bSEC\s*([A-Z0-9][A-Z0-9-]*)')
TWP = re.compile(r'\bT(\d+[NS])\b')


def block_section(desc):
    b = BLK.search(desc)
    if not b:
        return None, None
    blk = b.group(1)
    t = TWP.search(desc)
    if t and not re.search(r'\d+[NS]$', blk):
        blk = "%s T%s" % (blk, t.group(1))
    sec = SEC.search(desc)
    return blk, (sec.group(1) if sec else None)


def fld(line, name):
    b, e = F[name]
    return line[b - 1:e].strip()


def num(s, d=None):
    try:
        return float(s)
    except Exception:
        return d


def norm_rrc(s):
    return (s or "").replace("RRC #", "").strip().lstrip("0") or None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fips")
    ap.add_argument("--flat", required=True)
    ap.add_argument("--leases", required=True)
    ap.add_argument("--years")
    ap.add_argument("--emit-dir")
    a = ap.parse_args()
    t0 = time.time()
    fips = a.fips

    with connect(a.emit_dir) as conn:
        if conn is not None:
            # A re-run replaces this county's mineral data outright. Deleting
            # the owners cascades their interests; deleting the sheets cascades
            # their projection years and nulls any well pointing at them.
            with conn.cursor() as cur:
                cur.execute("DELETE FROM mineral_owner    WHERE county_fips = %s", (fips,))
                cur.execute("DELETE FROM mineral_interest WHERE county_fips = %s", (fips,))
                cur.execute("DELETE FROM lease_sheet      WHERE county_fips = %s", (fips,))
                cur.execute("UPDATE county SET has_mineral_roll = false, "
                            "mineral_records_source = NULL, mineral_owners = 0, "
                            "mineral_interests = 0, val_ri = 0 WHERE fips = %s", (fips,))

        # ---- lease sheets
        sheets = Sink("lease_sheet", SHEET_COLS, a.emit_dir)
        seen, order = set(), []
        for r in csv.DictReader(open(a.leases, encoding="utf8")):
            ln = r["lease_number"].strip()
            if ln in seen:
                continue
            seen.add(ln)
            order.append(ln)
            sheets.add(fips, ln, norm_rrc(r.get("rrc_number")),
                       (r.get("rrc_county_code") or "").strip().lstrip("0") or None,
                       r.get("lease_name", "").strip(),
                       r.get("operator_name", "").strip().strip('"'),
                       r.get("field_name", "").strip(),
                       int(num(r.get("well_count"), 0)), int(num(r.get("depth_ft"), 0)),
                       num(r.get("full_ri_decimal")), num(r.get("full_wi_decimal")),
                       int(num(r.get("ri_total_value"), 0)), int(num(r.get("wi_total_value"), 0)),
                       int(num(r.get("eight_eighths_value"), 0)),
                       int(num(r.get("equipment_value"), 0)),
                       num(r.get("oil_wellhead_price")), num(r.get("gas_wi_gross_price")),
                       num(r.get("discount_rate_pct")), int(num(r.get("tax_year"), 0)) or None)
        n_sheet = sheets.flush(conn)

        # lease_year needs the surrogate ids, so it is loaded through a staging
        # table keyed on the natural key instead of guessing at sequence values
        n_year = 0
        if a.years and os.path.exists(a.years):
            if a.emit_dir:
                ys = Sink("lease_year_stage", ["county_fips", "lease_number"] + YEAR_COLS[1:],
                          a.emit_dir)
            else:
                with conn.cursor() as cur:
                    cur.execute("CREATE TEMP TABLE lease_year_stage ("
                                "county_fips char(5), lease_number text, year_index smallint,"
                                "oil_bbl bigint, gas_mcf bigint, oil_price numeric,"
                                "gas_price numeric, wi_gross bigint, operating_exp bigint,"
                                "wi_net bigint, pv_wi_net bigint, pv_ri_net bigint)")
                ys = Sink("lease_year_stage", ["county_fips", "lease_number"] + YEAR_COLS[1:],
                          None)
            for r in csv.DictReader(open(a.years, encoding="utf8")):
                ys.add(fips, r["lease_number"].strip(), int(num(r.get("year_index"), 0)),
                       int(num(r.get("oil_production_bbl"), 0)),
                       int(num(r.get("gas_production_mcf"), 0)),
                       num(r.get("oil_price")), num(r.get("wi_gas_price")),
                       int(num(r.get("wi_gross_revenue"), 0)),
                       int(num(r.get("operating_expenses"), 0)),
                       int(num(r.get("wi_net_revenue"), 0)),
                       int(num(r.get("pv_wi_net_revenue"), 0)),
                       int(num(r.get("pv_ri_net_revenue"), 0)))
            n_year = ys.flush(conn)
            if not a.emit_dir:
                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO lease_year (lease_sheet_id, year_index, oil_bbl,
                            gas_mcf, oil_price, gas_price, wi_gross, operating_exp,
                            wi_net, pv_wi_net, pv_ri_net)
                        SELECT l.id, s.year_index, s.oil_bbl, s.gas_mcf, s.oil_price,
                               s.gas_price, s.wi_gross, s.operating_exp, s.wi_net,
                               s.pv_wi_net, s.pv_ri_net
                        FROM lease_year_stage s
                        JOIN lease_sheet l ON l.county_fips = s.county_fips
                                          AND l.lease_number = s.lease_number
                        ON CONFLICT DO NOTHING""")

        # ---- owners and interests, streamed from the flat file
        owners = {}
        ints = Sink("mineral_interest_stage" if not a.emit_dir else "mineral_interest_stage",
                    INT_COLS, a.emit_dir)
        if not a.emit_dir:
            with conn.cursor() as cur:
                cur.execute("CREATE TEMP TABLE mineral_interest_stage ("
                            "county_fips char(5), owner_number text, interest_type char(1),"
                            "decimal_interest numeric, acres numeric, rrc_number text,"
                            "lease_name text, operator text, abstract_label text,"
                            "block text, section text)")
        stats = collections.Counter()
        for line in open(a.flat, encoding="cp1252", errors="replace"):
            l = line.rstrip("\r\n")
            if len(l) != RECLEN:
                stats["badlen"] += 1
                continue
            it = fld(l, "interest_type")
            if it not in ("1", "2"):
                stats["nonroyalty"] += 1
                continue
            if fld(l, "privacy").upper() == "Y":
                stats["confidential"] += 1
                continue
            stats["royalty"] += 1
            onum = fld(l, "owner_number")
            if onum not in owners:
                nm = fld(l, "owner_name")
                care = fld(l, "in_care_of") or None
                street = fld(l, "street") or None
                csz_raw = fld(l, "city_state_zip")
                city = st = zip_ = None
                m = CSZ.match(csz_raw)
                if m:
                    city = m.group(1).strip().title()
                    st = m.group(2)
                    zip_ = m.group(3) + ("-" + m.group(4) if m.group(4) else "")
                else:
                    city = csz_raw.strip().title() or None
                # one printable line, which is what anyone actually wants
                mail = ", ".join(x for x in [
                    street,
                    " ".join(y for y in [city, st] if y),
                ] if x)
                if zip_:
                    mail = (mail + " " + zip_).strip()
                owners[onum] = (nm, norm_name(nm),
                                "true" if ENTITY.search(nm) else "false",
                                care, street, city, st, zip_, mail or None)
            desc = fld(l, "desc1") + " " + fld(l, "desc2")
            m = abstract_of(desc)
            blk, sec = block_section(desc)
            ints.add(fips, onum, it, (num(fld(l, "decimal"), 0) or 0) / 1e6,
                     (num(fld(l, "acres"), 0) or 0) / 1000.0,
                     norm_rrc(fld(l, "rrc_number")), fld(l, "lease_name") or None,
                     fld(l, "operator") or None,
                     (m.lstrip("0") or "0") if m else None, blk, sec)
        n_int = ints.flush(conn)

        os_ = Sink("mineral_owner", OWNER_COLS, a.emit_dir)
        for onum, v in owners.items():
            os_.add(fips, onum, v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8])
        n_own = os_.flush(conn)

        if not a.emit_dir:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO mineral_interest (county_fips, owner_id, lease_sheet_id,
                        interest_type, decimal_interest, acres, rrc_number, lease_name,
                        operator, abstract_label, block, section)
                    SELECT s.county_fips, o.id, l.id, s.interest_type,
                           s.decimal_interest, s.acres, s.rrc_number, s.lease_name,
                           s.operator, s.abstract_label, s.block, s.section
                    FROM mineral_interest_stage s
                    JOIN mineral_owner o ON o.county_fips = s.county_fips
                                        AND o.owner_number = s.owner_number
                    LEFT JOIN (
                        -- an RRC lease number can appear on more than one sheet;
                        -- take the one carrying the most royalty value so the
                        -- join stays one-to-one and cannot fan rows out
                        SELECT DISTINCT ON (county_fips, rrc_number)
                               county_fips, rrc_number, id
                        FROM   lease_sheet
                        WHERE  rrc_number IS NOT NULL
                        ORDER  BY county_fips, rrc_number, ri_value DESC, id
                    ) l ON l.county_fips = s.county_fips
                       AND l.rrc_number  = s.rrc_number""")
            # The insert above must be strictly one row in, one row out. A
            # lease-sheet join that is not unique will quietly multiply rows,
            # and nothing downstream would ever notice.
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM mineral_interest WHERE county_fips = %s",
                            (fips,))
                got = cur.fetchone()[0]
            if got != n_int:
                raise SystemExit(
                    "\nABORTED: loaded %s interest rows for %s staged records.\n"
                    "A join fanned out. Nothing was committed; fix the loader and re-run."
                    % (format(got, ","), format(n_int, ",")))
            with conn.cursor() as cur:
                cur.execute("UPDATE county SET has_mineral_roll = true, "
                            "mineral_records_source = %s WHERE fips = %s", (n_int, fips))
            # Without statistics the planner treats these freshly COPYed tables
            # as empty and picks nested loops in 005_link.sql. Analyze here so
            # the link step starts from the truth.
            with conn.cursor() as cur:
                for t_ in ("lease_sheet", "lease_year", "mineral_owner", "mineral_interest"):
                    cur.execute("ANALYZE %s" % t_)

    print("%s  lease sheets %s  lease-years %s  owners %s  royalty interests %s  "
          "(dropped %d confidential, %d bad length)  %.0fs" % (
              fips, format(n_sheet, ","), format(n_year, ","), format(n_own, ","),
              format(n_int, ","), stats["confidential"], stats["badlen"],
              time.time() - t0))
    if a.emit_dir:
        print("  staged files written; run _load.sql then schema/005_link.sql")


if __name__ == "__main__":
    main()
