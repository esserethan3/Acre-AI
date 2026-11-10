#!/bin/sh
# pyright.sh — the type check CI runs: Pyright 1.1.408 over the portal and the engines, with pyrightconfig.json's
# settings. One list for every caller (oilfield round 10, step 87): the smoke job on each pull request into main whose
# diff touches code, the full job on each push to main, `sh platform/checks.sh --pyright`, and the launch check. A
# pull request of data and Markdown alone, as a refresh is, starts no run and so no type check.
#
#     python3 -m pip install pyright==1.1.408 && sh platform/pyright.sh
#
# Until round 10 the type check ran only on pushes to main, so the lens's type error from dc2ab711 sat unseen until PR #2
# merged (round 9, run 3219; fixed in #34).
set -e
cd "$(dirname "$0")/.."
exec pyright \
    platform/portal/app.py \
    platform/portal/db.py \
    platform/portal/memo.py \
    platform/portal/monitor.py \
    platform/portal/outcomes.py \
    platform/portal/aerial.py \
    platform/portal/outline.py \
    platform/portal/verify.py \
    platform/portal/geometry.py \
    platform/portal/pads.py \
    platform/portal/concept.py \
    platform/portal/diligence.py \
    platform/portal/encumbrances.py \
    platform/portal/changes.py \
    platform/portal/offers.py \
    platform/portal/research.py \
    platform/portal/knowledge.py \
    platform/portal/hooks.py \
    platform/portal/digest.py \
    platform/portal/wsexport.py \
    platform/portal/totp.py \
    platform/portal/locate.py \
    platform/portal/landrecords.py \
    platform/portal/instruments.py \
    platform/portal/records_sample.py \
    platform/portal/waterdesk.py \
    platform/portal/docarchive.py \
    platform/portal/dossier.py \
    platform/etl/lgs_ocr.py \
    platform/etl/lgs_extract.py \
    platform/etl/lgs_reconcile.py \
    platform/etl/lgs_links.py \
    platform/etl/lgs_causes.py \
    platform/etl/lgs_verify.py \
    platform/etl/lgs_volumes.py \
    platform/etl/lgs_claims.py \
    platform/etl/assembly.py \
    platform/etl/costs.py \
    platform/etl/underwrite.py \
    platform/etl/timeline.py \
    platform/etl/values.py \
    platform/etl/incentives.py \
    platform/etl/power_econ.py \
    platform/etl/sitelines.py \
    platform/portal/present.py \
    readiness.py \
    criteria.py
