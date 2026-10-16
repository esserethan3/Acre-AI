#!/usr/bin/env bash
# One processing cycle over a county's delivered archive: one round of lgs_bigrun.sh with a single reader.
# The round claims its files first (lgs_claims.py), so it can run beside other machines reading the same
# archive; then it reads for HOURS, assembles and reconciles the instruments, links and scores them, and commits
# and pushes. Run it again to continue: finished files are not read again, a file cut off part way resumes at the
# page after the last one written to cad_local/ocr_work/<source_id>.partial.jsonl.
#     ACRE_LGS_LINK='<share link>' platform/etl/lgs_cycle.sh Martin 1.6 4
exec "$(dirname "$0")/lgs_bigrun.sh" "${1:-Martin}" "${2:-1.6}" 1 "${3:-4}" 1
