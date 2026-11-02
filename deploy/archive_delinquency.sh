#!/bin/bash
# The delinquency layer's evidence, bundled: raw county snapshots and read manifests, the fetch
# ledger, the per-county artifacts, the crosswalks and the QA reports — everything a re-run cannot
# recreate and git does not hold (cad_local/ is licensed-derived and gitignored). Verify a bundle
# with `python3 platform/delinquency/archive.py verify --root <unpacked>`; the checksum manifest it
# checks against is committed at reports/tax_delinquency/ARCHIVE_MANIFEST.json.
#     bash deploy/archive_delinquency.sh /srv/acre/backups        # after cli.py update / sales runs
set -eu
dest="${1:-./backups}"; stamp=$(date -u +%Y%m%d-%H%M)
root="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$dest"
python3 "$root/platform/delinquency/archive.py" manifest
tar czf "$dest/delinquency-$stamp.tgz" -C "$root" \
    reports/tax_delinquency/ARCHIVE_MANIFEST.json \
    $(cd "$root" && python3 -c "import json; print('\n'.join(json.load(open('reports/tax_delinquency/ARCHIVE_MANIFEST.json'))['files']))")
sha256sum "$dest/delinquency-$stamp.tgz" > "$dest/delinquency-$stamp.sha256"
ls -t "$dest"/delinquency-*.tgz | tail -n +8 | xargs -r rm --        # keep seven bundles
ls -t "$dest"/delinquency-*.sha256 | tail -n +8 | xargs -r rm --
echo "$stamp  $(du -h "$dest/delinquency-$stamp.tgz" | cut -f1)  $dest/delinquency-$stamp.tgz"
