#!/bin/bash
# Publish the CURRENT tree to the public artifact repo as ONE curated commit
# (child of the public main), without exposing the dev history.
#   ./scripts/publish-public.sh "Public artifact v1.1: camera-ready"
#   ROOT=1 ./scripts/publish-public.sh "Public artifact v1.0"   # parentless root (force-push)
#   DRY_RUN=1 ./scripts/publish-public.sh check                 # build + check the tree, push nothing
# Remotes: origin = Haoyu2/paoi-scheduled-dtn-dev (private, full history)
#          public = UNO-Networks-Lab/paoi-scheduled-dtn (curated)
# PRIVATE_PATHS may be tracked in dev but are stripped from the public tree.
# The internal notes (CLAUDE.md, RESEARCH_NOTES.md) ARE tracked in dev, so this
# list -- not .gitignore -- is what keeps them out of the public repo.
# The script also refuses to publish a tree that contains an absolute home
# directory, or a word from the private list scripts/private-words.txt
# (machine and account names; one per line, never published itself).
set -euo pipefail
MSG="${1:?usage: publish-public.sh \"commit message\"}"
PRIVATE_PATHS=(
  CLAUDE.md AGENTS.md RESEARCH_NOTES.md .claude
  paper/cover-letter.md paper/reviews
  paper/REVIEW_RESPONSE.md paper/FUTURE-THESIS-RESTRUCTURE.md
  slides upload-r1 upload-r2
  scripts/private-words.txt
)
# File names that must never be published, wherever they appear in the tree.
PRIVATE_NAMES=(CLAUDE.md AGENTS.md RESEARCH_NOTES.md REVIEW_RESPONSE.md
               FUTURE-THESIS-RESTRUCTURE.md cover-letter.md private-words.txt)

# Build the public tree = HEAD tree minus PRIVATE_PATHS, via a temp index.
TMPIDX=$(mktemp)
trap 'rm -f "$TMPIDX"' EXIT
GIT_INDEX_FILE="$TMPIDX" git read-tree HEAD
GIT_INDEX_FILE="$TMPIDX" git rm -q -r --cached --ignore-unmatch -- "${PRIVATE_PATHS[@]}"
TREE=$(GIT_INDEX_FILE="$TMPIDX" git write-tree)

# Hard guard: refuse to publish if anything private survived into the tree.
LEAKS=""
while IFS= read -r f; do
  for p in "${PRIVATE_PATHS[@]}"; do
    case "$f" in "$p"|"$p"/*) LEAKS+="$f"$'\n' ;; esac
  done
  for n in "${PRIVATE_NAMES[@]}"; do
    [ "${f##*/}" = "$n" ] && LEAKS+="$f"$'\n'
  done
done < <(git ls-tree -r --name-only "$TREE")
if [ -n "$LEAKS" ]; then
  echo "REFUSING TO PUBLISH: private files would be public:" >&2
  printf '%s' "$LEAKS" | sort -u >&2
  exit 1
fi

# Second hard guard: no machine identifiers in the public tree.
#  (a) an absolute home directory, in any file (binary files included);
#  (b) a word from the private list, as a case-sensitive whole word in a
#      text file. A missing list is an error, so the check cannot be skipped.
HOME_RE='/(home|Users)/[A-Za-z0-9_.-]+'
WORDS_FILE="$(git rev-parse --show-toplevel)/scripts/private-words.txt"
if [ ! -f "$WORDS_FILE" ]; then
  echo "REFUSING TO PUBLISH: the private word list scripts/private-words.txt is missing" >&2
  exit 1
fi
WORD_ARGS=()
while IFS= read -r w || [ -n "$w" ]; do
  w="${w%%#*}"
  w="$(printf '%s' "$w" | tr -d '[:space:]')"
  [ -n "$w" ] && WORD_ARGS+=(-e "$w")
done < "$WORDS_FILE"
PATH_FILES=$(git grep -l -a -E -e "$HOME_RE" "$TREE" | sed "s/^${TREE}://" || true)
PATH_LINES=$(git grep -n -I -E -e "$HOME_RE" "$TREE" | sed "s/^${TREE}://" || true)
WORD_LINES=""
if [ "${#WORD_ARGS[@]}" -gt 0 ]; then
  WORD_LINES=$(git grep -n -I -w -F "${WORD_ARGS[@]}" "$TREE" | sed "s/^${TREE}://" || true)
fi
if [ -n "${PATH_FILES}${WORD_LINES}" ]; then
  echo "REFUSING TO PUBLISH: machine identifiers would be public." >&2
  if [ -n "$PATH_FILES" ]; then
    echo "Files that contain an absolute home directory:" >&2
    printf '%s\n' "$PATH_FILES" >&2
    [ -n "$PATH_LINES" ] && { echo "Matching lines (text files):" >&2; printf '%s\n' "$PATH_LINES" | cut -c1-200 >&2; }
  fi
  if [ -n "$WORD_LINES" ]; then
    echo "Lines that contain a word from scripts/private-words.txt:" >&2
    printf '%s\n' "$WORD_LINES" | cut -c1-200 >&2
  fi
  exit 1
fi

if [ "${DRY_RUN:-0}" = "1" ]; then
  echo "dry run OK: public tree ${TREE} ($(git ls-tree -r --name-only "$TREE" | wc -l | tr -d ' ') files), no private files, no home paths or private words; nothing pushed"
  exit 0
fi

if [ "${ROOT:-0}" = "1" ]; then
  NEW=$(git commit-tree "$TREE" -m "$MSG")
  git push --force public "${NEW}:refs/heads/main"
  echo "published ROOT ${NEW} -> public/main (force)"
else
  git fetch public
  PARENT=$(git rev-parse public/main)
  NEW=$(git commit-tree "$TREE" -p "$PARENT" -m "$MSG")
  git push public "${NEW}:refs/heads/main"
  echo "published ${NEW} -> public/main (parent ${PARENT})"
fi
echo "tag it with: git push public ${NEW}:refs/tags/<vX.Y-...>"
