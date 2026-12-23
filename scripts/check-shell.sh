#!/usr/bin/env bash
# Syntax-check every tracked shell script (bash -n). Runs in CI and before a release.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
fail=0 n=0
while IFS= read -r f; do
  [ -f "$f" ] || continue   # a tracked symlink to a directory
  head -c 128 "$f" | head -n1 | grep -qE '^#!.*(ba)?sh' || continue
  n=$((n + 1))
  bash -n "$f" || { echo "syntax error: $f" >&2; fail=1; }
done < <(git ls-files)
echo "checked $n shell scripts"
exit $fail
