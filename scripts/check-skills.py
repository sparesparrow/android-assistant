#!/usr/bin/env python3
"""Check that the skills and agents match the MCP server they document.

- Every skill/<name>/SKILL.md has frontmatter whose name is <name> and whose description is
  at most 1024 characters (the Agent Skills limit; longer ones get cut when loaded).
- Every agents/<name>.md has a name equal to <name>, a description and a tools list.
- Every tool the android-assistant MCP server registers is documented in the android-assistant
  skill, and the skill and agents name no tool the server does not have.

Runs in CI with the standard library only. Exit 1 on any problem.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_DESCRIPTION = 1024
TOOL_REF = re.compile(r"mcp__android-assistant__([a-z_]+)")


def frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep and not line.startswith((" ", "\t")):
            out[key.strip()] = value.strip()
    return out


def server_tools() -> set[str]:
    src = (ROOT / "mcp/server.py").read_text(encoding="utf-8")
    return set(re.findall(r"^@mcp\.tool\b.*\n(?:@.*\n)*def (\w+)\(", src, re.M))


def main() -> int:
    problems: list[str] = []

    for skill in sorted((ROOT / "skill").glob("*/SKILL.md")):
        fm = frontmatter(skill)
        name = skill.parent.name
        if fm.get("name") != name:
            problems.append(f"{skill.relative_to(ROOT)}: name {fm.get('name')!r} != directory {name!r}")
        desc = fm.get("description", "")
        if not desc:
            problems.append(f"{skill.relative_to(ROOT)}: no description")
        elif len(desc) > MAX_DESCRIPTION:
            problems.append(f"{skill.relative_to(ROOT)}: description is {len(desc)} characters, "
                            f"limit {MAX_DESCRIPTION}")

    tools = server_tools()
    if len(tools) < 10:
        problems.append(f"mcp/server.py: found only {len(tools)} tools; has the @mcp.tool pattern changed?")

    for agent in sorted((ROOT / "agents").glob("*.md")):
        fm = frontmatter(agent)
        rel = agent.relative_to(ROOT)
        if fm.get("name") != agent.stem:
            problems.append(f"{rel}: name {fm.get('name')!r} != file name {agent.stem!r}")
        if not fm.get("description"):
            problems.append(f"{rel}: no description")
        if not fm.get("tools"):
            problems.append(f"{rel}: no tools list")
        for t in TOOL_REF.findall(fm.get("tools", "")):
            if t not in tools:
                problems.append(f"{rel}: tool {t!r} is not registered in mcp/server.py")

    skill_md = (ROOT / "skill/android-assistant/SKILL.md").read_text(encoding="utf-8")
    for t in sorted(tools):
        if f"`{t}" not in skill_md:
            problems.append(f"skill/android-assistant/SKILL.md: tool {t!r} is not documented")
    for t in sorted(set(TOOL_REF.findall(skill_md)) - tools):
        problems.append(f"skill/android-assistant/SKILL.md: names unknown tool {t!r}")

    for p in problems:
        print(p, file=sys.stderr)
    print(f"checked {len(list((ROOT / 'skill').glob('*/SKILL.md')))} skills, "
          f"{len(list((ROOT / 'agents').glob('*.md')))} agents, {len(tools)} tools: "
          f"{'OK' if not problems else f'{len(problems)} problem(s)'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
