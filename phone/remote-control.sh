#!/bin/bash
# Serve this checkout to Claude Code Remote Control. One server at a time.
#
#   remote-control.sh              in a terminal (Termux:Widget shortcut Remote-control)
#   remote-control.sh --headless   no terminal (Tasker over Join, termux/tasker/remote-control)
#
# The first run asks to trust the folder and to enable Remote Control, so run it once in a terminal.
set -uo pipefail
export PATH="/root/.local/bin:/usr/local/bin:$PATH"
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
STATE=${ASSISTANT_STATE:-/root/phone/state}
LOG=${REMOTE_CONTROL_LOG:-/root/phone/logs/remote-control.log}
CLAUDE_BIN=${CLAUDE_BIN:-claude}
export CLAUDE_BIN

mkdir -p "$STATE" "$(dirname "$LOG")"
exec 9>"$STATE/remote-control.lock"
flock -n 9 || { echo "remote control is already running"; exit 0; }
cd "$HERE/.." || exit 1

[ "${1:-}" = --headless ] || exec "$CLAUDE_BIN" remote-control
# Server mode wants a terminal: script(1) gives it one. It redraws its status all the time, so
# only the last output is kept, written when it ends.
echo "$(date '+%F %T') start" >>"$LOG"
# shellcheck disable=SC2016
script -qefc '"$CLAUDE_BIN" remote-control' /dev/null </dev/null 2>&1 | tail -c 4000 >"$LOG.last"
rc=${PIPESTATUS[0]}
echo "$(date '+%F %T') end rc=$rc (last output in $LOG.last)" >>"$LOG"
exit "$rc"
