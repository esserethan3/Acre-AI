#!/bin/sh
# merge_refresh.sh "LABEL" SOURCE:PR:HEAD [SOURCE:PR:HEAD ...]
#
# The weekly merge's first step (README, "The weekly merge"): each refresh/SOURCE branch into the current branch as a
# merge commit, in the order given (oldest first). HEAD is the pull request's head commit, in full, as its stores were
# compared with main's (round 5, step 41); a branch that has moved since is refused.
# - The four generated files are the current branch's own, outright: no merge takes them from a pull request, and they
#   are regenerated after the last merge (the county coverage, the gap inventory, then the freshness page).
# - A merge is refused, and aborted, unless what it stages is among the files the pull request changed, and each of
#   those files is then byte for byte the pull request's.
# - Nothing is pushed. A merge whose rows then differ at their source is undone by hand, nothing having been pushed
#   (git reset --hard to the commit before it), and the batch's record says so.
# MERGE_TRAILER, if set, is added to each merge commit's message as its last paragraph.
set -eu
if [ $# -lt 2 ]; then sed -n '2,13p' "$0"; exit 2; fi
LABEL="$1"; shift
GEN="data/water/county_coverage.json data/water/freshness.json"
GEN="$GEN platform/docs/water-county-coverage.md platform/docs/water-freshness.md"
cd "$(git rev-parse --show-toplevel)"
if [ -n "$(git status --porcelain)" ]; then echo "REFUSED: the tree is not clean"; exit 1; fi
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
for g in $GEN; do printf '%s\n' "$g"; done | LC_ALL=C sort > "$TMP/gen"
for item in "$@"; do
  src=${item%%:*}; rest=${item#*:}; pr=${rest%%:*}; want=${rest#*:}
  have=$(git rev-parse "origin/refresh/$src")
  if [ "$want" != "$have" ]; then echo "REFUSED #$pr: origin/refresh/$src is $have, compared at $want"; exit 1; fi
  base=$(git merge-base HEAD "origin/refresh/$src")
  if [ "$base" = "$have" ]; then echo "REFUSED #$pr: refresh/$src is merged already"; exit 1; fi
  git diff --name-only "$base" "origin/refresh/$src" | LC_ALL=C sort > "$TMP/changed"
  LC_ALL=C comm -23 "$TMP/changed" "$TMP/gen" > "$TMP/expect"
  git merge --no-ff --no-commit "origin/refresh/$src" > "$TMP/merge.out" 2>&1 || true
  for g in $GEN; do
    if git cat-file -e "HEAD:$g" 2>/dev/null; then git checkout HEAD -- "$g"; fi
  done
  if [ -n "$(git diff --name-only --diff-filter=U)" ]; then
    echo "REFUSED #$pr: conflicts outside the four generated files:"; git diff --name-only --diff-filter=U
    git merge --abort; exit 1
  fi
  git diff --cached --name-only | LC_ALL=C sort > "$TMP/staged"
  extra=$(LC_ALL=C comm -23 "$TMP/staged" "$TMP/expect")
  if [ -n "$extra" ]; then
    echo "REFUSED #$pr: staged outside the pull request's files:"; echo "$extra"
    git merge --abort; exit 1
  fi
  while IFS= read -r f; do
    if ! git cat-file -e "origin/refresh/$src:$f" 2>/dev/null; then
      if git cat-file -e ":$f" 2>/dev/null; then
        echo "REFUSED #$pr: $f is deleted on the pull request and still here"; git merge --abort; exit 1
      fi
      continue
    fi
    a=$(git rev-parse ":$f" 2>/dev/null || echo none); b=$(git rev-parse "origin/refresh/$src:$f")
    if [ "$a" != "$b" ]; then echo "REFUSED #$pr: $f is not the pull request's"; git merge --abort; exit 1; fi
  done < "$TMP/expect"
  if [ -n "${MERGE_TRAILER:-}" ]; then
    git commit -q -m "Merge refresh/$src into main ($LABEL, #$pr)" -m "$MERGE_TRAILER"
  else
    git commit -q -m "Merge refresh/$src into main ($LABEL, #$pr)"
  fi
  echo "merged #$pr refresh/$src as $(git rev-parse --short=8 HEAD):" \
       "$(wc -l < "$TMP/staged") files staged of $(wc -l < "$TMP/expect")"
done
