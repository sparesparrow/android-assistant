#!/usr/bin/env bash
# Build the release assets for TAG into OUT (default dist/):
#   android-assistant-<ver>.tar.gz   the tracked source at TAG (git archive; no state, logs or keys)
#   skill-android-assistant-<ver>.zip, skill-android-control-<ver>.zip
#                                    Agent Skills bundles: unzip into ~/.claude/skills/
#   SHA256SUMS                       checksums of the above
#   NOTES.md                         the CHANGELOG section for <ver> (release notes)
set -euo pipefail
tag=${1:?usage: build-release.sh vX.Y.Z [OUT]}
out=${2:-dist}
ver=${tag#v}
cd "$(git rev-parse --show-toplevel)"
git rev-parse -q --verify "$tag^{commit}" >/dev/null || { echo "no such tag or commit: $tag" >&2; exit 1; }
rm -rf "$out" && mkdir -p "$out"
out=$(cd "$out" && pwd)

git archive --format=tar.gz --prefix="android-assistant-$ver/" -o "$out/android-assistant-$ver.tar.gz" "$tag"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git archive "$tag" skill | tar -x -C "$tmp"
for s in "$tmp"/skill/*/; do
  name=$(basename "$s")
  python3 - "$tmp/skill" "$name" "$out/skill-$name-$ver.zip" <<'PY'
import sys, zipfile
from pathlib import Path
base, name, dest = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted((base / name).rglob("*")):
        if f.is_file():
            info = zipfile.ZipInfo(str(f.relative_to(base)), date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = (0o755 if f.stat().st_mode & 0o111 else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, f.read_bytes())
PY
done

awk -v v="$ver" '
  $0 ~ "^## \\[" v "\\]" {on=1; next}
  on && /^## \[/ {exit}
  on {print}
' <(git show "$tag:CHANGELOG.md") > "$out/NOTES.md"
[ -s "$out/NOTES.md" ] || { echo "CHANGELOG.md at $tag has no [$ver] section" >&2; exit 1; }
cat >> "$out/NOTES.md" <<NOTES

### Install

\`\`\`bash
git clone --branch $tag https://github.com/sparesparrow/android-assistant /root/android-assistant
# or: curl -L https://github.com/sparesparrow/android-assistant/releases/download/$tag/android-assistant-$ver.tar.gz | tar -xz
\`\`\`

The skill zips unpack into \`~/.claude/skills/\` on their own. Setup on the phone is in the README.
NOTES

(cd "$out" && sha256sum ./*.tar.gz ./*.zip | sed 's# \./# #' > SHA256SUMS)
ls -l "$out"
