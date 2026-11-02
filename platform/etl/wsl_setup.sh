#!/usr/bin/env bash
# The Martin archive read on a Windows computer (Ubuntu 24.04 under WSL: the same tesseract 5.3.4 as the other
# machines) or any Ubuntu machine, beside the others: its rounds claim their files (lgs_claims.py), so no file is
# read twice. The first time it asks for the GitHub token and the share link and keeps them in ~/.acre (readable
# by this user only, never in the repository); after that it asks nothing:
#     bash ~/acre/platform/etl/wsl_setup.sh
# It reads until the queue is empty, committing and pushing every hour, using all the processors but two (left
# for the computer's own use). Ctrl+C stops it; its claims lapse within the hour, for other machines to take.
#     ACRE_MACHINE=office-pc   its name in the claims (default: the computer's name)
#     ACRE_WORKERS=4           workers for each of the two readers (default: processors less two, halved)
set -u
BRANCH=claude/real-estate-scoring-platform-ncahlg
DIR=$HOME/acre; CONF=$HOME/.acre; VENV=$HOME/acre-venv
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO=sudo
mkdir -p "$CONF" && chmod 700 "$CONF"
if [ ! -s "$CONF/token" ]; then read -rsp "GitHub token: " T; echo; printf %s "$T" > "$CONF/token"; fi
if [ ! -s "$CONF/link" ]; then read -rsp "OneDrive share link: " L; echo; printf %s "$L" > "$CONF/link"; fi
chmod 600 "$CONF"/*
if ! command -v tesseract > /dev/null || ! command -v pdftoppm > /dev/null || ! python3 -c "import venv, ensurepip" 2> /dev/null; then
  echo "installing tesseract, poppler, git and Python's venv (asks for this computer's Ubuntu password)"
  $SUDO apt-get update -qq && $SUDO apt-get install -y -qq tesseract-ocr tesseract-ocr-osd poppler-utils git python3-venv curl > /dev/null \
    || { echo "the install failed"; exit 1; }
fi
git config --global credential.helper store
( umask 077; printf 'https://x-access-token:%s@github.com\n' "$(cat "$CONF/token")" > "$HOME/.git-credentials" )
git config --global user.name > /dev/null || git config --global user.name "Acre archive runner"
git config --global user.email > /dev/null || git config --global user.email "archive-runner@users.noreply.github.com"
if [ ! -d "$DIR/.git" ]; then
  echo "copying the code"
  git clone -q --branch "$BRANCH" --single-branch https://github.com/esserethan3/Acre-AI.git "$DIR" || { echo "the copy failed: check the token"; exit 1; }
fi
cd "$DIR" || exit 1
git pull -q --rebase --autostash origin "$BRANCH" || echo "could not update the code: running the copy here"
if [ ! -x "$VENV/bin/python3" ]; then
  echo "installing the Python packages"
  python3 -m venv "$VENV" && "$VENV/bin/pip" install -q numpy==2.4.6 scipy==1.17.1 pillow==12.3.0 openpyxl==3.1.5 \
    python-docx==1.2.0 pypdf==6.19.0 || { echo "the Python install failed"; exit 1; }
fi
N=$(nproc); W=${ACRE_WORKERS:-$(( (N - 2) / 2 ))}; [ "$W" -lt 1 ] && W=1
export PATH="$VENV/bin:$PATH" ACRE_LGS_LINK="$(cat "$CONF/link")" ACRE_MACHINE="${ACRE_MACHINE:-$(hostname -s)}" OMP_THREAD_LIMIT=1
echo "$(date) $ACRE_MACHINE: $N processors here; reading with 2 readers x $W workers. Leave this window open (minimized is fine)."
[ -n "${ACRE_SETUP_ONLY:-}" ] && { echo "set up; not reading (ACRE_SETUP_ONLY)"; exit 0; }
exec platform/etl/lgs_bigrun.sh Martin 1 2 "$W"
