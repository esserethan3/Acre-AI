# Renovo, as brought into Acre-AI

This folder is a copy of the Renovo (Texas Mineral Desk) repository: the Permian mineral platform, with its
PostGIS schema, loaders, API, county clerk adapters, title pipeline and web apps. It was copied on 2026-12-12
from the archive of the repository's `main` branch at commit `56ca3f3d3f0120e7d601b5ac373e4a1dff66364d`.

It is kept whole under `renovo/`, with its own README, ONBOARDING guide, requirements and compose files. Nothing
in Acre's platform, suites or CI reads it yet.

## What was left out

Ninety files stay out of this copy until Ethan says they come in. Their content is about named parties in deed
records, and Acre's repository has kept people's names out so far.

- `title/report/v3_readings/` (58 deed readings) and `title/report/_preview/` (14 images of report pages).
- Nine more files of `title/report/`: `tract_facts.py`, `v3_findings.py`, `v3_findings_r2.py`, `v3_patch.py`,
  `v3_patch2.py`, `v3_digest.txt`, `v3_read_log.txt`, `v3_dryrun.txt` and `v3_targets.json`.
- Four schema files whose rows name parties: `046_tract_availability.sql`, `058_title_requirement.sql`,
  `060_blk35_p0_review.sql` and `062_dr17_137_not_a776.sql`.
- `clerk/tests/fixtures/` (4 files) and `clerk/tests/test_opr_index.py`, which hold rows of real clerk indexes.

Two things do not work from this copy while they are out:

- The schema does not build end to end: `058_title_requirement.sql` also creates the `title_requirement` table.
- `title/report/title_report_v2.py` and `title_report_v3.py` import the fact and finding files listed above.

## What was changed

Comments and usage text that used a real name as an example now use a stand-in (`DOE JOHN`, `ACME MINERALS
LTD`), and the Windows profile name in usage paths reads `<you>`. That is 26 lines in 14 files, all of them
comments, docstrings, guides or a log; no line of code changed:

`README.md`, `ONBOARDING.md`, `backup_to_drive.ps1`, `load/load_statewide.py`,
`pipeline/logs/run_all_status.txt`, `api/clerk_api.py`, `api/subscriber_api.py`, `api/title_api.py`,
`clerk/README.md`, `clerk/kofile_xml.py`, `clerk/normalize.py`, `clerk/reagan_idx.py`,
`clerk/adapters/ocr_index.py` and `title/chain_sweep.py`.

The names were found by pattern sweeps, which can miss one. Every other file is byte for byte the archive's.

## Putting the rest back

Unpack the same archive and copy the files listed above into place; nothing else needs to change.
