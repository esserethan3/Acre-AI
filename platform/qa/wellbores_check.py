"""Re-read the oil and gas wellbores row at each golden parcel from the Railroad Commission's tables on the Texas Open
Data Portal, apart from the builder (round 6, step 54): the bottom spots within ½ and 1 mi, the W-3, casing and
top-of-cement counts of the 1-mi ones, and the nearest with its total depth and records (qa_wells.py says how each is
read). Writes the row's figures as the row phrases them and says which the row as rendered carries.

    python3 platform/qa/wellbores_check.py platform/etl/golden/oilfield_parcels.json OUT.json
"""
import sys

import qa_common as qa
import qa_wells as qw


def phrases(found: list, recs: dict) -> list[str]:
    """The row's three statements as the tables give them, then the clause whole up to its source note; [] with no
    bottom spot within 1 mi, where the row is silent (2026-12-13: the count takes the spots mapped with no API number
    as the row does)."""
    if not found:
        return []
    half = [x for x in found if x[0] <= 0.5 * qa.MILE]
    t = qw.tally(found, recs)
    count = (f"{qw.num(len(half))} of the Railroad Commission's mapped bottom spots lie within ½ mi of the centroid "
             f"and {qw.num(t['n'])} within 1 mi")
    if t["no_api"]:
        count += f" ({t['no_api']:,} mapped with no API number)"
    toc = f" ({qw.num(t['toc'])} with a top of cement)" if t["casing"] else ""
    held = (f"of the 1-mi ones, {qw.num(t['w3'])} with a W-3 plugging record, {qw.num(t['casing'])} with casing on "
            f"file{toc}, {qw.num(t['neither'])} with neither")
    d, k = found[0]
    if k.startswith("-"):
        nearest = f"the nearest {d / qa.MILE:.2f} mi away, mapped with no API number"
    else:
        r = recs.get(k, {})
        bits = ([f"total depth {r['td']:,} ft"] if r.get("td") else []) + (["with a W-3"] if r.get("w3") else []) \
            + (["with casing on file"] if r.get("casing") else [])
        nearest = "the nearest " + f"{d / qa.MILE:.2f} mi away" + (", " + ", ".join(bits) if bits else "")
    return [count, held, nearest, f"oil and gas wellbores: {count}; {held}; {nearest} (RRC well bottom locations"]


def main() -> int:
    results = []
    for name, p in qa.parcels(sys.argv[1]).items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        found = qw.spots(lat, lon, 1.0)
        recs = qw.records([k for _, k in found])
        line = p["lines"].get("oil_gas_wellbores")
        results.append({**qa.compare(name, "oil_gas_wellbores", line, phrases(found, recs)),
                        "spots_within_1_mi": len(found)})
    return qa.report(results, sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
