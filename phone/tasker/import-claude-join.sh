#!/bin/bash
# Import the Tasker project "Claude Join" (a Join push starts a phone agent, or Remote Control).
# Run phone/termux/setup-termux.sh first too: it installs the remote-control script.
# Run assistant/agents/install.sh first: it installs the Termux scripts the task calls.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=tasker-import.sh
. "$HERE/tasker-import.sh"
tmpd=$(mktemp -d)
trap 'rm -rf "$tmpd"; _tasker_adb shell "rm -f ${TASKER_IMPORT_DEST:-/nonexistent}" >/dev/null 2>&1 || true' EXIT
python3 -I "$HERE/build-claude-join.py" "$tmpd/ClaudeJoin.prj.xml"
tasker_import "$tmpd/ClaudeJoin.prj.xml" ClaudeJoin.prj.xml
echo "Now add the Join profile in project Claude Join (docs/join-agent.md)."
