#!/usr/bin/env bash
# Promote what was tested in UAT to production: production's code (branch main) moves up to the uat branch, the
# production app restarts, and the release is tagged. Code only: production data is changed by running the same
# load scripts against production after sign-off.
#   bash "/mnt/data/landman/windows_pc/OneDrive/Desktop/Texas GLO Project/db/uat_promote.sh"
set -euo pipefail
PROD="/mnt/data/landman/windows_pc/OneDrive/Desktop/Texas GLO Project/db"
UAT=/mnt/data/landman/renovo-uat
cd "$UAT"
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "UAT has changes that are not committed yet:"; git status --short | head -20
  read -r -p "Commit them to uat now and promote? [y/N] " a; [[ "$a" =~ ^[Yy]$ ]] || exit 1
  git add -A && git commit -q -m "UAT changes $(date '+%Y-%m-%d %H:%M')"
fi
cd "$PROD"
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "Production has edits that are not in git (made outside UAT):"; git status --short | head -20
  echo "Commit or undo them first (git -C \"$PROD\" status), so nothing is lost."; exit 1
fi
echo "Changes going to production:"; git log --oneline main..uat | head -40
[ -n "$(git log --oneline main..uat)" ] || { echo "(none) - production already matches UAT."; exit 0; }
read -r -p "Promote these to production and restart it? [y/N] " a; [[ "$a" =~ ^[Yy]$ ]] || exit 1
git merge --ff-only uat
TAG="release-$(date +%Y%m%d-%H%M)"; git tag "$TAG"
bash ./run_app.sh | tail -4
git remote get-url origin >/dev/null 2>&1 && git push origin main uat "$TAG" || true
echo "PROMOTED: production is now at $(git rev-parse --short HEAD) ($TAG)"
