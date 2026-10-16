#!/usr/bin/env bash
# Google Cloud startup script for the Martin archive run (Ubuntu 24.04: the same tesseract 5.3.4 as the runs so far).
# Give it to a VM as its startup-script, with these instance metadata keys (they stay in your project's
# metadata, never in the repository):
#     acre-lgs-link        the OneDrive share link of the delivery
#     github-token         a GitHub token that may push to the repository (fine-grained: this repository only,
#                          Contents: read and write)
#     readers              readers splitting the queue (default 4)
#     workers              workers per reader (default: vCPUs / readers, less one)
#     hours                length of a round between commits (default 1)
#     shutdown-when-done   "yes" (default) powers the VM off when the run ends, so it stops costing compute
#     machine              its name in the claims other machines see (default: the instance name)
# It runs at every boot; a VM stopped part way (a Spot VM preempted, say) continues where its last round
# committed. The run itself is a systemd service, acre-archive: `journalctl -u acre-archive -f` follows it.
set -u
export HOME=/root
MD=http://metadata.google.internal/computeMetadata/v1/instance/attributes
md() { curl -fs -H "Metadata-Flavor: Google" "$MD/$1" || echo "${2:-}"; }
REPO_URL=$(md repo-url https://github.com/esserethan3/Acre-AI.git)
BRANCH=$(md branch claude/real-estate-scoring-platform-ncahlg)
READERS=$(md readers 4)
NCPU=$(nproc)
WORKERS=$(md workers $(( NCPU / READERS > 1 ? NCPU / READERS - 1 : 1 )))
HOURS=$(md hours 1)
SHUTDOWN=$(md shutdown-when-done yes)
MACHINE=$(md machine "$(hostname -s)")
LINK=$(md acre-lgs-link)
TOKEN=$(md github-token)
exec >> /var/log/acre-archive.log 2>&1
echo "$(date -u +%FT%TZ) boot: $NCPU vCPUs, $READERS readers x $WORKERS workers, rounds of $HOURS h"
[ -z "$LINK" ] && { echo "no acre-lgs-link in the instance metadata: nothing to read"; exit 1; }
systemctl is-active --quiet acre-archive && { echo "the run is already going"; exit 0; }

if ! command -v tesseract > /dev/null || ! command -v pdftoppm > /dev/null; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq && apt-get install -y -qq tesseract-ocr tesseract-ocr-osd poppler-utils git python3-venv > /dev/null
fi
if [ -n "$TOKEN" ]; then          # kept in git's credential store (root only), never printed or written to the repository
  git config --global credential.helper store
  ( umask 077; printf 'https://x-access-token:%s@github.com\n' "$TOKEN" > /root/.git-credentials )
fi
git config --global user.name "Acre archive runner"
git config --global user.email "archive-runner@users.noreply.github.com"
if [ ! -d /opt/acre/.git ]; then
  git clone -q --branch "$BRANCH" --single-branch "$REPO_URL" /opt/acre || { echo "clone failed"; exit 1; }
fi
cd /opt/acre || exit 1
git pull -q --rebase --autostash origin "$BRANCH" || echo "pull failed: running on the copy here"
if [ ! -x /opt/venv/bin/python3 ]; then           # what the archive pipeline imports, at the repository's pins
  python3 -m venv /opt/venv && /opt/venv/bin/pip install -q numpy==2.4.6 scipy==1.17.1 pillow==12.3.0 openpyxl==3.1.5 \
    python-docx==1.2.0 pypdf==6.19.0 || { echo "pip install failed"; exit 1; }
fi
( umask 077; printf 'ACRE_LGS_LINK=%s\n' "$LINK" > /root/acre.env )
DONE_CMD=true
[ "$SHUTDOWN" = "yes" ] && DONE_CMD="shutdown -h +2"
systemd-run --unit=acre-archive --property=EnvironmentFile=/root/acre.env --property=WorkingDirectory=/opt/acre \
  --setenv=HOME=/root --setenv=PATH=/opt/venv/bin:/usr/local/bin:/usr/bin:/bin --setenv=OMP_THREAD_LIMIT=1 --setenv=ACRE_MACHINE="$MACHINE" \
  /bin/bash -c "platform/etl/lgs_bigrun.sh Martin $HOURS $READERS $WORKERS >> /var/log/acre-archive.log 2>&1; \
                echo \"\$(date -u +%FT%TZ) run ended\" >> /var/log/acre-archive.log; $DONE_CMD"
echo "$(date -u +%FT%TZ) started the acre-archive service"
