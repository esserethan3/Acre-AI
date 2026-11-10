#!/bin/sh
# pyright.sh — the type check CI runs: Pyright 1.1.408 over every module of the program, with pyrightconfig.json's
# settings, held to platform/pyright_pending.txt, the files not yet clean, a list that may only shrink
# (platform/qa/type_ratchet.py has the rule and the scope). One check for every caller (oilfield round 10, step 87): the
# smoke job on each pull request into main whose diff touches code, the full job on each push to main,
# `sh platform/checks.sh --pyright`, and the launch check. A pull request of data and Markdown alone, as a refresh is,
# starts no run and so no type check.
#
#     python3 -m pip install pyright==1.1.408 && sh platform/pyright.sh
#     sh platform/pyright.sh --pythonpath PY     # imports resolved in PY's packages, as in CI's virtualenv
#     sh platform/pyright.sh --prune             # a file now clean comes off the list
#
# Until round 10 the type check ran only on pushes to main, so the lens's type error from dc2ab711 sat unseen until PR #2
# merged (round 9, run 3219; fixed in #34). Until 2026-11-10 it named 47 files, and an error in any other module reached
# main unseen; now a module is checked from its first commit.
set -e
cd "$(dirname "$0")/.."
exec python3 platform/qa/type_ratchet.py "$@"
