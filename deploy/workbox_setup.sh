#!/usr/bin/env bash
# The Acre AI work machine: an Ubuntu 24.04 VM (Google Cloud, acre-work; or any Ubuntu box) set up to run the
# repository's jobs and suites, with Claude Code installed so a Claude session can work on it through Remote Control.
# Run it from the cloned repository, as the VM's ordinary user:
#     gh repo clone esserethan3/Acre-AI -- --branch claude/real-estate-scoring-platform-ncahlg
#     bash ~/Acre-AI/deploy/workbox_setup.sh
# Safe to run again: it installs what is missing and leaves the rest. It asks for no secret and writes none — GitHub
# access is `gh auth login`'s, Google Cloud access is the VM's own service account (no key file), and the Claude
# sign-in is Claude Code's own. It starts no processing (in particular, never the paused Martin archive run).
# What it installs: tesseract and poppler (the archive suite), ffmpeg (the films), Google Chrome (the browser smoke
# tests look for google-chrome), tmux, a Python venv at ~/acre-venv with requirements.txt and the portal stack CI
# pins, and Claude Code through its official installer (claude.ai/install.sh) when it is not already here.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
VENV=${ACRE_VENV:-$HOME/acre-venv}
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO=sudo
APT="$SUDO env DEBIAN_FRONTEND=noninteractive apt-get"

echo "== system packages"
$APT update -qq
$APT install -y -qq git tmux curl unzip python3-venv tesseract-ocr tesseract-ocr-osd poppler-utils ffmpeg > /dev/null
if ! command -v google-chrome > /dev/null; then
  echo "== Google Chrome (for the browser smoke tests)"
  tmp=$(mktemp -d)
  curl -fsSL -o "$tmp/chrome.deb" https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
  $APT install -y -qq "$tmp/chrome.deb" > /dev/null
  rm -rf "$tmp"
fi

echo "== Python packages in $VENV"
[ -x "$VENV/bin/python3" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q -r "$REPO/requirements.txt"
"$VENV/bin/pip" install -q duckdb==1.5.5 pyarrow==25.0.1 fastapi==0.141.1 httpx2==2.12.0 uvicorn==0.52.4 \
  python-multipart==0.0.32 fiona pyshp
grep -q 'acre-venv/bin' "$HOME/.bashrc" 2> /dev/null || printf '\nexport PATH="%s/bin:$HOME/.local/bin:$PATH"\n' "$VENV" >> "$HOME/.bashrc"
export PATH="$VENV/bin:$HOME/.local/bin:$PATH"

git config --global user.name > /dev/null || git config --global user.name "Acre work machine"
git config --global user.email > /dev/null || git config --global user.email "workbox@users.noreply.github.com"

if ! command -v claude > /dev/null; then
  echo "== Claude Code (the official installer)"
  curl -fsSL https://claude.ai/install.sh | bash || echo "the Claude Code installer failed: install it by hand from Claude Code's setup page"
fi

echo "== checks"
( cd "$REPO" && python3 -m compileall -q platform industrialscore.py landspec.py landingest.py landtax.py landbacktest.py ) \
  && echo "every module compiles"
command -v gcloud > /dev/null && echo "gcloud: $(gcloud config get-value account 2> /dev/null || echo 'no account')"
echo "python $(python3 -V 2>&1 | cut -d' ' -f2) · tesseract $(tesseract --version 2>&1 | head -1 | cut -d' ' -f2) · $(nproc) processors · $(df -h "$REPO" | awk 'NR==2 {print $4}') free"
cat <<EOF

Set up. Next, in this window:
  cd $REPO && claude                      # sign in to your Claude account when it asks, then type /exit
  tmux new -s claude -c $REPO 'claude remote-control'
Then press Ctrl-b and then d to leave it running, and close the window. A Claude session can now ask to use the
folder "$(basename "$REPO")" on this machine (you approve each request in the Claude app). After a restart of the
VM, run the tmux line again.
EOF
