#!/bin/sh
# as_of.sh DATE COMMAND... — run COMMAND with the calendar moved to DATE (YYYY-MM-DD), keeping the time of day, so the
# checks that read the date can be run as of a later one (oilfield-water round 5, step 43). clock/sitecustomize.py shifts
# time.time(), which date.today() and datetime.today() read; datetime.now() reads the C clock and stays unshifted.
#
#     sh platform/qa/as_of.sh 2026-12-31 python3 platform/etl/test_etl.py     # the ETL suite as of 2026-12-31
#     sh platform/qa/as_of.sh 2027-06-30 python3 platform/etl/goldenparcels.py --check
#
# For the freshness statuses themselves, water_freshness.py --as-of DATE says the same without moving any clock, and
# writes nothing. A command run here under python3 -I ignores PYTHONPATH, and so the shim.
set -eu
DATE="${1:?a date, YYYY-MM-DD}"
shift
HERE=$(cd "$(dirname "$0")" && pwd)
PYTHONPATH="$HERE/clock${PYTHONPATH:+:$PYTHONPATH}" FAKE_TODAY="$DATE" exec "$@"
