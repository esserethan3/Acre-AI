#!/bin/sh
# checks.sh — every suite CI runs, in CI's order, from the repo root:
#
#     sh platform/checks.sh            # the eight that need no extra install
#     sh platform/checks.sh --pyright  # ...and the type check, which installs pyright
#
# WHY THIS EXISTS. On 2026-09-10 three commits went in green on the ETL, portal
# and engine suites and red in CI, because all three added a row to
# sitelines.LINES and none of them ran the MAP BUILD suite — the one that owns
# the popup contract saying every LINES row must reach the map. Running "the
# suites" from memory means running the ones you remember. This file is the
# list, and it is derived from .github/workflows/tests.yml so the two cannot
# drift apart silently: test_tx_map.py checks that every `run: python ...` step
# in the workflow appears here.
#
# It stops at the first failure, like CI, and prints which step failed.
set -e
cd "$(dirname "$0")/.."

run() {
    printf '\n=== %s\n' "$1"
    shift
    if ! "$@"; then
        printf '\nFAILED: %s\n' "$*" >&2
        exit 1
    fi
}

run "syntax of every module" \
    python3 -m compileall -q platform industrialscore.py landspec.py landingest.py \
        landtax.py landbacktest.py
run "ETL transform suite"     python3 platform/etl/test_etl.py
run "golden parcels (CI's smoke job; the ETL suite runs the same check)" \
    python3 platform/etl/goldenparcels.py --check
# Not in CI's workflow: the refresh driver's eleven cases on a stand-in repository, its input audit and inputs check among
# them (round 8, step 75). A refresh job's own failures reach only its own run, so the driver is tested here.
run "refresh driver cases"    sh platform/qa/driver_cases.sh
run "runner parity mapping"   python3 platform/qa/parity_changed.py --self-test
# Round 10, step 85: the earthquake reader reads ComCat as of the store's read time; its split, on made-up events.
run "earthquake reader, as of the read" python3 platform/qa/seismicity_check.py --self-test
# Round 9, step 82: the sources a change reaches since the last push, run as GitHub's runner runs them. A change that
# reaches no builder, builder module, refresh driver or requirements.txt returns at once.
run "runner parity for the sources a change reaches" python3 platform/qa/parity_changed.py
run "map build suite"         python3 platform/bulk/test_tx_map.py
# 2026-11-09: TWDB's www3 server leaves its intermediate certificate out; tlsextra.py supplies it from
# platform/certs/missing_intermediates.pem with verification on. This checks the file, that nothing loosens, and that
# every caller of that server goes through it.
run "missing intermediates suite" python3 platform/bulk/test_tlsextra.py
run "presentation suite"      python3 platform/portal/test_present.py
run "app smoke"               python3 platform/bulk/smoke_app.py
run "engine regression suite" python3 landbacktest.py
run "develop-score dsl-2 suite" python3 platform/etl/test_dsl2.py
run "deed-records import suite" python3 platform/deeds/test_import.py
run "deed-drive inspector suite" python3 platform/deeds/test_inspect.py
run "deed-index format suite" python3 platform/deeds/test_index_format.py
run "tax-delinquency suite"   python3 platform/delinquency/test_delinquency.py
run "portal suite"            python3 platform/portal/test_portal.py
run "tenancy suite"           python3 platform/portal/test_tenancy.py
run "land records suite"      python3 platform/portal/test_records.py
run "integration suite"       python3 platform/integration/test_integration.py
run "subsurface suite"        python3 platform/subsurface/test_subsurface.py
run "portal browser smoke"    python3 platform/portal/smoke_portal.py

if [ "$1" = "--pyright" ]; then
    run "pyright" sh -c 'python3 -m pip install -q pyright==1.1.408 && sh platform/pyright.sh'
fi

printf '\nall checks passed\n'
