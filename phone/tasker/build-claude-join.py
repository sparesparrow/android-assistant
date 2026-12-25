#!/usr/bin/env python3
"""Build the Tasker project "Claude Join": task "Join Agent", which starts a phone agent from a
text pushed through Join, as one .prj.xml for Tasker's own importer (import-claude-join.sh).

  agent:=:<name>:=:<prompt>          e.g.  agent:=:gemini:=:What changed in Android 16? +Search

  build-claude-join.py OUT.prj.xml      real build
  build-claude-join.py --dry-run        XML to stdout

The profile that calls the task (Join's "received push" event) is made in Tasker's UI
(docs/join-agent.md): its XML is not hand-written here.

The task takes only the names in agents/*.md, and hands the prompt on stdin to the Termux
join-<name> script (agents/install.sh), which marks the run as started by Join. The pushed text never reaches a
command line. Whoever can push to this phone through Join can task an agent. No token or
secret is in this XML.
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
_spec = importlib.util.spec_from_file_location("agents_project", HERE / "build-claude-agents.py")
agents_project = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(agents_project)
agents, sub, to_xml = agents_project.agents, agents_project.sub, agents_project.to_xml
javascriptlet = agents_project.javascriptlet

PROJECT = "Claude Join"
TASK = "Join Agent"
TASK_ID = 9401
TIME = "1794800000000"
# Local variables that can hold the pushed text, without the %: Join's event variables, then
# %par1 (Perform Task). The first one that starts with "agent:=:" is used.
FIELDS = ("jointext", "joinmessage", "par1")


def js_dispatch(names: list[str]) -> str:
    paths = {n: f"{agents_project.TERMUX_TASKER}/join-{n}" for n in names}
    reads = "".join(f"  if (typeof {f} !== 'undefined') seen.push(String({f}));\n" for f in FIELDS)
    return (
        "(function () {\n"
        f"  var paths = {json.dumps(paths)}, seen = [];\n"
        f"{reads}"
        "  var text = seen.filter(function (s) { return s.indexOf('agent:=:') === 0; })[0];\n"
        "  if (!text) { flash('Join Agent: no agent:=: text'); return; }\n"
        "  var m = /^agent:=:([a-z0-9-]+):=:([\\s\\S]*)$/.exec(text);\n"
        "  if (!m || !Object.prototype.hasOwnProperty.call(paths, m[1])) {\n"
        "    flash('Join Agent: unknown agent or format'); return;\n"
        "  }\n"
        "  var p = m[2].trim();\n"
        "  if (!p) { flash('Join Agent: empty prompt'); return; }\n"
        "  sendIntent('com.termux.RUN_COMMAND', 'service', 'com.termux',\n"
        "    'com.termux.app.RunCommandService', 'none', '', '',\n"
        "    ['com.termux.RUN_COMMAND_PATH:' + paths[m[1]],\n"
        "     'com.termux.RUN_COMMAND_STDIN:' + p,\n"
        "     'com.termux.RUN_COMMAND_BACKGROUND:true']);\n"
        "  flash('Claude ' + m[1] + ': working…');\n"
        "})();\n")


def build(names: list[str]) -> ET.Element:
    root = ET.Element("TaskerData", sr="", dvi="1", tv="6.7.6-beta")
    proj = sub(root, "Project", sr="proj0", ve="2")
    sub(proj, "cdate", TIME)
    sub(proj, "id", str(uuid.uuid5(uuid.NAMESPACE_URL, "claude-join-tasker-project")))
    sub(proj, "name", PROJECT)
    sub(proj, "tids", str(TASK_ID))
    t = sub(root, "Task", sr=f"task{TASK_ID}")
    for tag, val in (("cdate", TIME), ("edate", TIME), ("id", TASK_ID), ("nme", TASK),
                     ("pri", "100")):
        sub(t, tag, val)
    javascriptlet(t, 0, js_dispatch(names), 15)
    return root


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", nargs="?")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    xml = to_xml(build(agents()))
    if a.dry_run:
        sys.stdout.write(xml)
        return 0
    if not a.out or not a.out.endswith(".prj.xml"):
        ap.error("need OUT ending in .prj.xml (Tasker's importer goes by the extension)")
    Path(a.out).write_text(xml)
    print(f"wrote {a.out}: task {TASK}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
