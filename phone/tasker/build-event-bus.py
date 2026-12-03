#!/usr/bin/env python3
"""Build the Tasker project "Event Bus": task "EB Publish", which posts the notification that
fired its profile to voice/http_trigger.py (POST /event on 127.0.0.1:8780), which publishes it
on MQTT phone/events/notification for agents (`wait_event`; mcp-prompts#140).

  build-event-bus.py OUT.prj.xml [--token-file F] [--calibrate]   real build (holds the token)
  build-event-bus.py --dry-run [--calibrate]                        fake token, XML to stdout

The profile that calls the task (Event > UI > Notification, owner apps Gemini and NotebookLM)
is made in Tasker's UI, as the mcp-prompts prompt tasker-profile-builder says for notification
events: its XML is not hand-written here. --calibrate builds a task that sends every candidate
event variable in the event text, to find which one holds the title, text and app.

Like the Claude Panel (build-claude-panel.py), the request goes through Tasker's JavaScriptlet
shell() + toybox nc, and the body goes through a file, never through a shell command line.
Event text is untrusted data: the task only passes it on, and agents treat it as data.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("panel", HERE / "build-claude-panel.py")
panel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(panel)

PROJECT = "Event Bus"
TASK = "EB Publish"
TASK_ID = 9201
PORT = panel.PORT
BODY_FILE = "/sdcard/Tasker/.event-bus-body.json"
# Which local variable of the Notification event holds which field (calibrated 2026-12-02).
FIELDS = {"pkg": "evtprm1", "title": "evtprm2", "text": "evtprm3"}
CANDIDATES = ["evtprm1", "evtprm2", "evtprm3", "evtprm4", "evtprm5", "evtprm6",
              "nt_title", "nt_text", "nt_app", "nt_package", "an_package", "antitle", "antext"]

JS = r"""
var EB = {token: __TOKEN__, port: __PORT__, body: __BODY__};
function ebVar(name) {          // an unset local comes back undefined or as its own name
  var v; try { v = local(name); } catch (e) { v = ""; }
  v = (v === undefined || v === null) ? "" : String(v);
  return (v.charAt(0) === "%") ? "" : v;
}
var ev = {kind: "notification"};
__FILL__
var data = JSON.stringify(ev);
var len = unescape(encodeURIComponent(data)).length;
var head = "POST /event HTTP/1.0\\r\\nX-Token: " + EB.token +
           "\\r\\nContent-Type: application/json\\r\\nContent-Length: " + len + "\\r\\n\\r\\n";
writeFile(EB.body, data, false);
try { shell("{ printf '" + head + "'; cat '" + EB.body + "'; rm -f '" + EB.body + "'; } | nc -q 3 127.0.0.1 " + EB.port, false, 15); } catch (e) {}
"""


def js_for(token: str, calibrate: bool = False) -> str:
    if calibrate:
        fill = ('ev.title = "EB calibration";\n'
                "ev.text = " + " + \" | \" + ".join(f'"{c}=" + ebVar("{c}")' for c in CANDIDATES) + ";")
    else:
        fill = "\n".join(f'ev.{k} = ebVar("{v}");' for k, v in FIELDS.items())
    return (JS.replace("__TOKEN__", json.dumps(token)).replace("__PORT__", str(PORT))
            .replace("__BODY__", json.dumps(BODY_FILE)).replace("__FILL__", fill)).strip()


def build(token: str, calibrate: bool = False) -> ET.Element:
    if not panel.TOKEN_RE.match(token):
        raise ValueError("token has unexpected characters or length")
    sub = panel.sub
    root = ET.Element("TaskerData", sr="", dvi="1", tv="6.7.6-beta")
    proj = sub(root, "Project", sr="proj0", ve="2")
    sub(proj, "cdate", panel.TIME)
    sub(proj, "id", str(uuid.uuid5(uuid.NAMESPACE_URL, "event-bus-tasker-project")))
    sub(proj, "name", PROJECT)
    sub(proj, "tids", str(TASK_ID))
    t = sub(root, "Task", sr=f"task{TASK_ID}")
    for tag, val in (("cdate", panel.TIME), ("edate", panel.TIME), ("id", TASK_ID), ("nme", TASK),
                     ("pri", "100")):
        sub(t, tag, val)
    panel.javascriptlet(t, 0, js_for(token, calibrate), 20)
    return root


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", nargs="?", help="output .prj.xml (mode 600)")
    ap.add_argument("--token-file", type=Path, default=panel.DEFAULT_TOKEN_FILE)
    ap.add_argument("--calibrate", action="store_true", help="send every candidate variable")
    ap.add_argument("--dry-run", action="store_true", help="fake token, print the XML")
    a = ap.parse_args(argv)
    if a.dry_run:
        sys.stdout.write(panel.to_xml(build("DRY-RUN-TOKEN-0123456789", a.calibrate)))
        return 0
    if not a.out or not a.out.endswith(".prj.xml"):
        ap.error("need OUT ending in .prj.xml (Tasker's importer goes by the extension)")
    try:
        token = a.token_file.read_text().strip()
    except OSError as e:
        sys.exit(f"no token: {a.token_file}: {e.strerror} (start the trigger: phone-services va-restart)")
    out = Path(a.out)
    out.touch(mode=0o600)
    out.chmod(0o600)
    out.write_text(panel.to_xml(build(token, a.calibrate)))
    print(f"wrote {out} (project '{PROJECT}', task '{TASK}'{', calibration' if a.calibrate else ''})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
