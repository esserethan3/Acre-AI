#!/usr/bin/env python3
"""The tenth business day after a Public Information Act request is sent: by then the Act expects the records, or a
written date for them (Gov't Code § 552.221(d)), and a ruling request for anything withheld (§ 552.301(b)).

    python3 records_requests/water/pia_due.py 2026-11-02        # → 2026-11-17
    python3 records_requests/water/pia_due.py --log             # fills reply_due in oil_set_reply_log.csv from sent
    python3 records_requests/water/pia_due.py --log CSV         # ...or in another request log with sent and reply_due
                                                                # columns (tceq_reclaimed_request_log.csv, round 6)

Business days as § 552.0031 counts them: not a Saturday or Sunday, a national holiday under § 662.003(a) or a state
holiday under § 662.003(b). The count starts the day after the request is received: an e-mail sent on a business day is
taken as received that day, and one sent on a weekend or holiday as received on the next business day, the later and
safer date to wait for (the oil set and TCEQ's request went on Saturday, 2026-10-31).
A district may also close on an optional holiday (§ 662.003(c)) or on a day it designates under § 552.0031(d), which
moves its date later; the district's own written date, if it gives one, is the one kept.
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import sys

# § 662.003(a) national and § 662.003(b) state holidays, November 2026 to December 2027. Texas does not move a holiday
# that falls on a weekend.
HOLIDAYS = {dt.date.fromisoformat(d) for d in (
    "2026-11-11", "2026-11-26", "2026-11-27", "2026-12-24", "2026-12-25", "2026-12-26",
    "2027-01-01", "2027-01-18", "2027-01-19", "2027-02-15", "2027-03-02", "2027-04-21", "2027-05-31", "2027-06-19",
    "2027-07-04", "2027-08-27", "2027-09-06", "2027-11-11", "2027-11-25", "2027-11-26", "2027-12-24", "2027-12-25",
    "2027-12-26")}
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "oil_set_reply_log.csv")


def business(d: dt.date) -> bool:
    return d.weekday() < 5 and d not in HOLIDAYS


def due(sent: dt.date, days: int = 10) -> dt.date:
    # every day counted is 2026-11-01 or later, so a request sent on 2026-10-31 is inside the holiday list
    if not (dt.date(2026, 10, 31) <= sent <= dt.date(2027, 12, 1)):
        raise SystemExit(f"{sent}: the holiday list covers November 2026 to December 2027; extend it first")
    d, n = sent, 0
    while not business(d):          # sent on a weekend or holiday: received on the next business day
        d += dt.timedelta(days=1)
    while n < days:
        d += dt.timedelta(days=1)
        if business(d):
            n += 1
    return d


def fill_log(path: str = LOG) -> int:
    """Set reply_due from sent on every row that has a sent date; return how many rows changed."""
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys()) if rows else []
    changed = 0
    for r in rows:
        if r.get("sent"):
            d = due(dt.date.fromisoformat(r["sent"])).isoformat()
            if r.get("reply_due") != d:
                r["reply_due"], changed = d, changed + 1
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return changed


if __name__ == "__main__":
    if sys.argv[1:2] == ["--log"] and len(sys.argv) <= 3:
        path = sys.argv[2] if len(sys.argv) == 3 else LOG
        print(f"{fill_log(path)} row(s) given a reply date in {path}")
    elif len(sys.argv) == 2:
        print(due(dt.date.fromisoformat(sys.argv[1])).isoformat())
    else:
        raise SystemExit(__doc__)
