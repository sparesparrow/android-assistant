#!/bin/bash
# Import the Tasker project "Event Bus" (task "EB Publish": app notifications -> POST /event -> MQTT phone/events).
# The notification profile that calls the task is made in Tasker's UI (docs/event-bus.md).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=tasker-import.sh
. "$HERE/tasker-import.sh"
tmpd=$(mktemp -d)
trap 'rm -rf "$tmpd"; _tasker_adb shell "rm -f ${TASKER_IMPORT_DEST:-/nonexistent}" >/dev/null 2>&1 || true' EXIT
python3 -I "$HERE/build-event-bus.py" "$tmpd/EventBus.prj.xml"
tasker_import "$tmpd/EventBus.prj.xml" EventBus.prj.xml
echo "Now add the Notification profile in project Event Bus (docs/event-bus.md)."
