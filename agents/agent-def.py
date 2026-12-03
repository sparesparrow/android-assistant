#!/usr/bin/env python3
"""Turn agents/<name>.md into what run-agent.sh passes to claude, so a headless run needs neither
~/.claude/agents nor user settings (--setting-sources project,local skips both).

  agent-def.py FILE NAME json    {"NAME": {"description", "prompt", "tools", "model"}} for --agents
  agent-def.py FILE NAME tools   the frontmatter tools, one per line, for --allowedTools
"""
import json
import re
import sys


def parse(text: str) -> dict:
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        raise SystemExit("no frontmatter")
    fm = dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)
    return {"description": fm["description"], "prompt": m.group(2).strip(),
            "tools": [t.strip() for t in fm["tools"].split(",")], "model": fm.get("model", "sonnet")}


def main(argv):
    path, name, what = argv
    a = parse(open(path, encoding="utf-8").read())
    print(json.dumps({name: a}) if what == "json" else "\n".join(a["tools"]))


if __name__ == "__main__":
    main(sys.argv[1:])
