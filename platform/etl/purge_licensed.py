#!/usr/bin/env python3
"""
Execute a data agreement's termination clause: destroy one vendor's licensed
attribute values, provably, without touching anything else.

    cd platform
    python3 etl/purge_licensed.py --report                    # what is in here, under what terms
    python3 etl/purge_licensed.py --vendor regrid --dry-run   # what WOULD go
    python3 etl/purge_licensed.py --vendor regrid --confirm   # do it

Why this exists as a tool rather than a runbook: both Regrid's and TexasFile's
standard terms require destroying licensed records on termination, and "we would
delete it" is not something you can show a vendor's counsel. This is. It reads
`parcels.license`, which the loader stamps from each county export's declared
terms (docs/data-licensing.md).

What it does NOT delete, deliberately:

  * The derived scores. `parcel_scores` is our own work product computed FROM
    the data, not a copy of it. A termination clause that reached our scores
    would also reach every scorecard already delivered to a client, which is
    not a commitment anyone can keep -- see the carve-out to negotiate in
    docs/regrid-call-playbook.md, step 3.
  * Public-record and public-domain rows. Those are not the vendor's to recall,
    and a purge that took them would quietly destroy the free inventory.

It NULLs the licensed attribute columns and marks the row 'purged:<vendor>'
rather than deleting rows outright, so the parcel's identity and geometry
survive for re-loading from a free source and the purge itself stays auditable.
"""

from __future__ import annotations
import os, sys, argparse

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from landingest import LICENSE_CODES, UNKNOWN_LICENSE            # noqa: E402

# The columns that hold a source's attribute VALUES. Identity (apn, county) and
# geometry stay: they are facts about the parcel obtainable from public records,
# not the vendor's property, and dropping them would orphan the score rows.
LICENSED_COLUMNS = ("owner_name", "owner_out_of_state", "owner_is_entity",
                    "owner_occupied", "tenure_years", "land_value", "gross_acres")


def license_code(vendor: str) -> str:
    return vendor if vendor.startswith("proprietary:") else f"proprietary:{vendor}"


def report(cur) -> list[tuple]:
    cur.execute("""SELECT license, COUNT(*), COUNT(DISTINCT county)
                   FROM parcels GROUP BY license ORDER BY COUNT(*) DESC""")
    return cur.fetchall()


def purge_sql() -> str:
    sets = ", ".join(f"{c} = NULL" for c in LICENSED_COLUMNS)
    return (f"UPDATE parcels SET {sets}, license = %s, updated_at = NOW() "
            f"WHERE license = %s")


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vendor", help="vendor to purge, e.g. regrid")
    ap.add_argument("--report", action="store_true", help="show licenses present, purge nothing")
    ap.add_argument("--dry-run", action="store_true", help="count affected rows, change nothing")
    ap.add_argument("--confirm", action="store_true", help="actually purge (required to write)")
    args = ap.parse_args()

    from load_cad_local import connect
    conn = connect(); cur = conn.cursor()

    if args.report or not args.vendor:
        rows = report(cur)
        print(f"{'license':<24} {'parcels':>12} {'counties':>9}")
        print("-" * 47)
        for lic, n, c in rows:
            restricted = not LICENSE_CODES.get(lic, UNKNOWN_LICENSE).redistributable
            print(f"{lic:<24} {n:>12,} {c:>9}{'   RESTRICTED' if restricted else ''}")
        if not args.vendor:
            print("\nNothing purged. Pass --vendor <name> --confirm to execute a termination clause.")
        conn.close()
        return

    code = license_code(args.vendor)
    cur.execute("SELECT COUNT(*) FROM parcels WHERE license = %s", (code,))
    row = cur.fetchone()
    n = row[0] if row else 0
    print(f"license '{code}': {n:,} parcel(s)")
    if n == 0:
        print("Nothing to purge.")
        conn.close()
        return
    print(f"would NULL: {', '.join(LICENSED_COLUMNS)}")
    print("would KEEP: apn, county, geom (public-record identity) and all parcel_scores")

    if not args.confirm:
        print("\nDry run. Re-run with --confirm to execute.")
        conn.close()
        return

    cur.execute(purge_sql(), (f"purged:{args.vendor}", code))
    conn.commit()
    print(f"\npurged {cur.rowcount:,} parcel(s); rows retained and marked 'purged:{args.vendor}'")
    cur.execute("SELECT COUNT(*) FROM parcels WHERE license = %s", (code,))
    left = cur.fetchone()
    print(f"remaining under '{code}': {(left[0] if left else 0):,}  (must be 0)")
    cur.close(); conn.close()


if __name__ == "__main__":
    main()
