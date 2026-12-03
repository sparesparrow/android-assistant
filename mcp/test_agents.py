"""The advisor agents read untrusted app answers, so they must not be able to act on them
(mcp-prompts#143: separate reading untrusted text from acting). No phone needed."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
ADVISORS = ["gemini", "deepseek", "kimi", "grok", "chatgpt", "perplexity"]
# Tools that tap, type, open, publish or run something on the user's behalf.
ACTING = {"act", "open", "run_tasker_task", "mqtt_publish", "phone_command", "notify", "speak", "listen"}


def frontmatter_tools(name: str) -> list[str]:
    text = (ROOT / "agents" / f"{name}.md").read_text()
    m = re.search(r"^tools:\s*(.+)$", text, re.M)
    assert m, f"agents/{name}.md has no tools line"
    return [t.strip() for t in m.group(1).split(",")]


def server_tools() -> set[str]:
    src = (ROOT / "mcp" / "server.py").read_text()
    return set(re.findall(r"@mcp\.tool\([^\n]*\)\ndef (\w+)\(", src))


@pytest.mark.parametrize("name", ADVISORS)
def test_advisors_cannot_act(name):
    tools = {t.split("__")[-1] for t in frontmatter_tools(name) if t.startswith("mcp__android-assistant__")}
    assert not tools & ACTING, f"{name} can act: {sorted(tools & ACTING)}"
    assert "scroll" in tools, f"{name} needs scroll to read long answers"


@pytest.mark.parametrize("name", ADVISORS)
def test_advisor_instructions_do_not_use_act(name):
    body = (ROOT / "agents" / f"{name}.md").read_text()
    assert "act(" not in body, f"agents/{name}.md still tells the agent to call act()"


@pytest.mark.parametrize("name", ADVISORS + ["phone"])
def test_every_listed_tool_exists(name):
    have = server_tools()
    for t in frontmatter_tools(name):
        if t.startswith("mcp__android-assistant__"):
            assert t.split("__")[-1] in have, f"agents/{name}.md lists unknown tool {t}"


def test_phone_agent_keeps_act():
    assert "mcp__android-assistant__act" in frontmatter_tools("phone")


def frontmatter_model(name: str) -> str:
    m = re.search(r"^model:\s*(\S+)$", (ROOT / "agents" / f"{name}.md").read_text(), re.M)
    assert m, f"agents/{name}.md has no model line"
    return m.group(1)


@pytest.mark.parametrize("name", ADVISORS)
def test_advisors_run_on_haiku(name):
    # An advisor writes a brief, waits for the app and relays the answer: Haiku's job, at a
    # fraction of Sonnet's cost. The live app eval (app-eval.sh) is the check that it still passes.
    assert frontmatter_model(name) == "haiku"


def test_phone_agent_stays_on_sonnet():
    # The phone agent taps and types on the user's behalf and must stop before sends and
    # payments; it keeps the stronger model.
    assert frontmatter_model("phone") == "sonnet"


STUB = '#!/bin/sh\nprintf "%s\\n" "$*" >>"$STUB_LOG"\necho done\n'


def _run_agent(tmp_path, **env):
    import os
    import subprocess
    stub = tmp_path / "claude"
    stub.write_text(STUB)
    stub.chmod(0o755)
    e = {"PATH": os.environ["PATH"], "CLAUDE_BIN": str(stub), "STUB_LOG": str(tmp_path / "args"),
         "ASSISTANT_STATE": str(tmp_path / "state"), "AGENT_LOG": str(tmp_path / "agents.log"),
         "AGENT_ENSURE": "0", **env}
    p = subprocess.run([str(ROOT / "agents" / "run-agent.sh"), "deepseek"], input="2+2?",
                       capture_output=True, text=True, env=e, timeout=30)
    return p, (tmp_path / "args").read_text()


def test_run_agent_caps_spend_per_run(tmp_path):
    p, args = _run_agent(tmp_path)
    assert p.returncode == 0, p.stderr
    assert "--agent deepseek" in args and "--max-budget-usd 2.00" in args


def test_run_agent_budget_is_configurable(tmp_path):
    _, args = _run_agent(tmp_path, AGENT_MAX_USD="0.50")
    assert "--max-budget-usd 0.50" in args
