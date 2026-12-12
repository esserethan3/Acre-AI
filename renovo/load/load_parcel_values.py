# -*- coding: utf-8 -*-
"""Load surface values from a CAD certified real and personal property roll.

StratMap supplies the parcel geometry and the owner name, but 75 of 253 Texas
counties submit their value columns as zero -- including Martin, Irion and nine
other Permian counties. The county's own certified roll carries the values and
keys on the same Prop_ID the parcel shapefile does.

    python db/load/load_parcel_values.py 48317 \
        --roll "data/raw/martin_cad/2026_martin_cad_real_personal_roll.csv"

The layout is Pritchard & Abbott's 108-column real/personal export, byte
identical between Martin and Irion and therefore expected to hold for the other
eight P&A counties once their rolls are downloaded.

What the columns mean, because the obvious reading is wrong
-----------------------------------------------------------
Market_Value reconciles to Land_Hs + Land_Nhs + Land_Productivity_Market plus
the four improvement columns on 97.3% of Martin's rows. It does NOT reconcile
if you add Land_1d1: that is the agricultural PRODUCTIVITY value, the reduced
basis a 1-d-1 open-space appraisal is taxed on, not a component of market
value. Summing both double counts every D1 parcel in the county.

The roll also carries personal property and mineral accounts, which have no
parcel geometry and simply fail to match -- that is expected, not an error.
"""
import argparse, csv, os, re, sys, time, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect

LAND = ["Land_Hs", "Land_Nhs", "Land_Productivity_Market"]
AG = ["Land_1d1", "Land_1d"]
IMP = ["Improvement_Hs", "New_Improvement_Hs", "Improvement_Nhs", "New_Improvement_Nhs"]


def num(v):
    try:
        return int(round(float((v or "0").replace(",", "").strip() or 0)))
    except (ValueError, AttributeError):
        return 0


def read_roll(path):
    """(prop_id -> aggregated account) from the CAD roll.

    A parcel held in undivided interests is ONE account spread over several
    rows, one per Ownership_Sequence, each carrying that owner's share of the
    acreage and the value. Sterling parcel 1004 is five rows -- 224.3, 74.8,
    224.3, 74.8 and 74.8 acres -- summing to the whole 673-acre parcel and
    $175,518. The account's value is therefore the SUM of its sequences, not the
    largest of them.

    Martin's roll has no undivided interests, so every row is sequence 1 and
    this never shows up there. It is normal everywhere else: 1,243 of Sterling's
    parcels and 3,401 of Pecos's carry more than one.
    """
    acc, novalue, rows = {}, 0, 0
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        rdr = csv.DictReader(fh)
        missing = [c for c in ("Parcel_ID", "Market_Value") if c not in rdr.fieldnames]
        if missing:
            sys.exit("not a P&A real/personal roll -- missing %s" % ", ".join(missing))
        for r in rdr:
            pid = (r.get("Parcel_ID") or "").strip()
            if not pid:
                continue
            rows += 1
            mv = num(r.get("Market_Value"))
            land = sum(num(r.get(c)) for c in LAND)
            imp = sum(num(r.get(c)) for c in IMP)
            if not (mv or land or imp):
                novalue += 1
                continue
            a = acc.setdefault(pid, {"market": 0, "land": 0, "imp": 0, "net": 0,
                                     "ag": 0, "owners": 0, "category": None,
                                     "year": (r.get("Year") or "").strip()})
            a["market"] += mv
            a["land"] += land
            a["imp"] += imp
            a["net"] += num(r.get("Net_Taxable_Value"))
            a["ag"] += sum(num(r.get(c)) for c in AG)
            a["owners"] += 1
            if a["category"] is None:
                a["category"] = (r.get("Primary_Category_Code") or "").strip() or None
    seqs = sum(1 for a in acc.values() if a["owners"] > 1)
    return acc, rows, seqs, novalue


# --- PACS / True Automation ---------------------------------------------------
# Yoakum publishes a full PACS export rather than the P&A CSV. Record type sits
# at offset 12 ("R" real, "P" personal, "MH" mobile home, "MN" mineral) and the
# appraised value at 4213 -- the same offsets pacs_to_flat.py reads for the
# mineral roll. The parcel key is the PACS prop_id, the first twelve bytes of
# the record, which joins to StratMap's Prop_ID at 97.4% in Yoakum.
#
# Land and improvement are NOT split out here. PACS carries them in separate
# APPRAISAL_LAND_DETAIL and APPRAISAL_IMPROVEMENT_INFO files; until those are
# parsed this path fills market value only and leaves the components null,
# which is why the sheet shows a market value and no breakdown for this county.
PACS_TYPE = (12, 14)
PACS_PROP = (0, 12)
PACS_VALUE = (4213, 4227)
PACS_LEGAL = (1011, 1275)


def open_pacs(src):
    if src.lower().endswith(".zip"):
        z = zipfile.ZipFile(src)
        names = [n for n in z.namelist() if n.upper().endswith("APPRAISAL_INFO.TXT")]
        if not names:
            sys.exit("no APPRAISAL_INFO.TXT inside %s" % src)
        return z.open(names[0]), names[0]
    return open(src, "rb"), os.path.basename(src)


def read_pacs(path, want=("R",)):
    fh, name = open_pacs(path)
    head = fh.read(65536)
    i = head.find(b"\r\n")
    reclen = i + 2 if i > 0 else 9716
    m = re.search(r"(20\d\d)", name)
    year = m.group(1) if m else None
    acc, rows, novalue = {}, 0, 0
    buf = head
    while True:
        while len(buf) >= reclen:
            raw, buf = buf[:reclen], buf[reclen:]
            rec = raw.decode("latin-1")
            if rec[PACS_TYPE[0]:PACS_TYPE[1]].strip() not in want:
                continue
            rows += 1
            pid = rec[PACS_PROP[0]:PACS_PROP[1]].strip().lstrip("0")
            if not pid:
                continue
            mv = num(rec[PACS_VALUE[0]:PACS_VALUE[1]])
            if not mv:
                novalue += 1
                continue
            a = acc.setdefault(pid, {"market": 0, "land": 0, "imp": 0, "net": 0,
                                     "ag": 0, "owners": 0, "category": None,
                                     "year": year})
            a["market"] += mv
            a["owners"] += 1
        chunk = fh.read(1 << 22)
        if not chunk:
            break
        buf += chunk
    fh.close()
    seqs = sum(1 for a in acc.values() if a["owners"] > 1)
    return acc, rows, seqs, novalue


def looks_pacs(path):
    return path.lower().endswith((".zip", ".txt"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fips")
    ap.add_argument("--roll", required=True)
    ap.add_argument("--source", help='label stored on each row; defaults to the file name')
    ap.add_argument("--year", help="tax year; defaults to the roll's own Year column")
    ap.add_argument("--pacs", action="store_true",
                    help="force the PACS reader; otherwise .zip and .txt pick it")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    t0 = time.time()
    reader = read_pacs if (a.pacs or looks_pacs(a.roll)) else read_roll
    acc, rows, seqs, novalue = reader(a.roll)
    year = a.year or next((v["year"] for v in acc.values() if v["year"]), None)
    source = a.source or os.path.basename(a.roll)
    print("roll    %s accounts from %s rows  (%s held in undivided interests, "
          "%s zero-value rows skipped)"
          % (format(len(acc), ","), format(rows, ","), format(seqs, ","), format(novalue, ",")))

    with connect() as conn:
        cur = conn.cursor()
        cur.execute("SELECT count(*), count(*) FILTER (WHERE market_value > 0) "
                    "FROM parcel WHERE county_fips = %s", (a.fips,))
        total, before = cur.fetchone()
        if not total:
            sys.exit("no parcels loaded for %s" % a.fips)

        cur.execute("SELECT id, prop_id, coalesce(acres, 0) FROM parcel WHERE county_fips = %s",
                    (a.fips,))
        parcels = cur.fetchall()

        # StratMap splits one account's land into as many polygons as it has
        # pieces. Group them so the account's value can be shared out by acreage
        # instead of written whole onto each piece.
        groups = {}
        for pid_db, prop, ac in parcels:
            groups.setdefault((prop or "").strip(), []).append((pid_db, float(ac or 0)))

        updates, unmatched, split = [], 0, 0
        for prop, members in groups.items():
            v = acc.get(prop)
            if v is None:
                unmatched += len(members)
                continue
            if len(members) > 1:
                split += len(members)
            area = sum(m[1] for m in members)
            for pid_db, ac in members:
                share = (ac / area) if area > 0 else (1.0 / len(members))
                updates.append((
                    int(round(v["market"] * share)), int(round(v["land"] * share)),
                    int(round(v["imp"] * share)), int(round(v["net"] * share)),
                    int(round(v["ag"] * share)) or None,
                    v["market"], len(members), v["owners"], v["category"],
                    source, year, pid_db))

        print("parcel  %s in county %s, %s already valued"
              % (format(total, ","), a.fips, format(before, ",")))
        print("match   %s of %s parcels (%.1f%%), %s unmatched, %s share an account "
              "with another parcel"
              % (format(len(updates), ","), format(len(parcels), ","),
                 100.0 * len(updates) / max(len(parcels), 1), format(unmatched, ","),
                 format(split, ",")))
        if a.dry_run:
            print("dry run -- nothing written")
            return

        cur.executemany(
            "UPDATE parcel SET market_value=%s, land_value=%s, imp_value=%s, net_taxable=%s, "
            "ag_value=%s, account_value=%s, prop_polygons=%s, owner_count=%s, category=%s, "
            "value_source=%s, value_year=%s WHERE id=%s", updates)

        cur.execute("""
            UPDATE county c SET parcels_valued = s.n, parcel_val_total = s.v
            FROM (SELECT county_fips, count(*) FILTER (WHERE market_value > 0) AS n,
                         sum(market_value) AS v
                  FROM parcel WHERE county_fips = %s GROUP BY 1) s
            WHERE c.fips = s.county_fips""", (a.fips,))
        conn.commit()

        cur.execute("SELECT count(*) FILTER (WHERE market_value > 0), sum(market_value) "
                    "FROM parcel WHERE county_fips = %s", (a.fips,))
        after, tot = cur.fetchone()
        print("done    %s valued (was %s), $%s of surface value, %.0fs"
              % (format(after, ","), format(before, ","), format(int(tot or 0), ","),
                 time.time() - t0))


if __name__ == "__main__":
    main()
