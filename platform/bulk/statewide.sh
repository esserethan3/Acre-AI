#!/usr/bin/env bash
# The whole statewide run as one command: the intake chain, then post_chain
# the moment the driver says CHAIN DONE — no watcher matching log lines (the
# first one missed the timestamp prefix and post_chain waited for a human).
#
#     nohup bash platform/bulk/statewide.sh > statewide.log 2>&1 &
#
# Idempotent: every step reads the ledger, so after a crash or a container
# restart the same command resumes where it stopped. post_chain's own first
# step is a driver round, so a chain that ended with failures is retried
# there before anything is exported.
set -u
cd "$(dirname "$0")/../.."
python3 platform/bulk/intake_chain.py --workers "${WORKERS:-3}"
echo "== chain driver exited $(date -u +%H:%M) — post_chain"
bash platform/bulk/post_chain.sh
