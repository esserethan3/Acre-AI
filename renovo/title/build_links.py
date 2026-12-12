"""Link appraisal-roll parcels to the clerk documents recorded on the same town lot.

    python3 -m title.build_links title_parcels.csv title_lots.csv OUT_DIR

Inputs are CSV exports of parcel (id, county_fips, legal_desc, ...) and instrument_lot (instrument_id, county_fips,
lot, block, subdivision ...). Writes parcel_lot.tsv (the parsed CAD lots) and parcel_instrument.tsv
(parcel_id, instrument_id, how, lot, block, sub_key) for schema/051_parcel_title.sql to load.
"""
import csv, collections, os, re, sys

from .lots import sub_key, cad_lots


def nb(b):
    b = re.sub(r"[^A-Z0-9]", "", (b or "").upper())
    return b.lstrip("0") or b


def main(parcels_csv, lots_csv, out):
    idx = collections.defaultdict(list)        # (county, key, block, lot) -> [(instrument_id, town)]
    blk = collections.defaultdict(list)        # (county, key, block) -> same, for "ALL BLK 21" parcels
    base = collections.defaultdict(list)       # key without its section number ("EL ALAMO 4" -> "EL ALAMO")
    basekey = lambda k: re.sub(r"(?:\s+\d+[A-Z]?)+$", "", k)
    for r in csv.DictReader(open(lots_csv, encoding="utf-8")):
        k, town = sub_key(r["subdivision"])
        if not k:
            continue
        idx[(r["county_fips"], k, nb(r["block"]), r["lot"].lstrip("0") or r["lot"])].append((r["instrument_id"], town))
        blk[(r["county_fips"], k, nb(r["block"]))].append((r["instrument_id"], town))
        if basekey(k) != k:
            base[(r["county_fips"], basekey(k), nb(r["block"]), r["lot"].lstrip("0") or r["lot"])].append((r["instrument_id"], town))
    os.makedirs(out, exist_ok=True)
    n_p = n_link = n_lot = 0
    with open(os.path.join(out, "parcel_lot.tsv"), "w") as pl, open(os.path.join(out, "parcel_instrument.tsv"), "w") as pi:
        for r in csv.DictReader(open(parcels_csv, encoding="utf-8")):
            got = cad_lots(r["legal_desc"])
            if not got:
                continue
            lots, block, sub = got
            k, town = sub_key(sub)
            if not k:
                continue
            n_p += 1
            seen = set()
            for lot in lots:
                n_lot += 1
                pl.write("%s\t%s\t%s\t%s\t%s\t%s\n" % (r["id"], lot, nb(block), sub.replace("\t", " "), k, town or "\\N"))
                hits = blk.get((r["county_fips"], k, nb(block)), []) if lot == "*" else idx.get((r["county_fips"], k, nb(block), lot), [])
                loose = False
                if not hits and lot != "*" and basekey(k) == k:
                    hits, loose = base.get((r["county_fips"], k, nb(block), lot), []), True
                for iid, itown in hits:
                    if town and itown and town != itown:
                        continue
                    if iid in seen:
                        continue
                    seen.add(iid)
                    how = ("block" if lot == "*" else "lot_section_unstated" if loose
                           else ("lot" if (town and itown) or k != "ORIGINAL" else "lot_town_unstated"))
                    pi.write("%s\t%s\t%s\t%s\t%s\t%s\n" % (r["id"], iid, how, lot, nb(block), k))
                    n_link += 1
    print("town-lot parcels %d, lots %d, parcel-document links %d" % (n_p, n_lot, n_link))


if __name__ == "__main__":
    main(*sys.argv[1:4])
