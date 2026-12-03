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


STUB = '#!/bin/sh\nfor a; do printf "%s\\0" "$a"; done >>"$STUB_LOG"\necho done\n'


def _run_agent(tmp_path, **env):
    import os
    import subprocess
    stub = tmp_path / "claude"
    stub.write_text(STUB)
    stub.chmod(0o755)
    e = {"PATH": os.environ["PATH"], "CLAUDE_BIN": str(stub), "STUB_LOG": str(tmp_path / "args"),
         "ASSISTANT_STATE": str(tmp_path / "state"), "AGENT_LOG": str(tmp_path / "agents.log"),
         "AGENT_ENSURE": "0", "AGENT_CWD": str(tmp_path), **env}
    p = subprocess.run([str(ROOT / "agents" / "run-agent.sh"), "deepseek"], input="2+2?",
                       capture_output=True, text=True, env=e, timeout=30)
    argv = (tmp_path / "args").read_text().split("\0")[:-1]
    return p, " ".join(argv), argv


def test_run_agent_caps_spend_per_run(tmp_path):
    p, args, _ = _run_agent(tmp_path)
    assert p.returncode == 0, p.stderr
    assert "--agent deepseek" in args and "--max-budget-usd 2.00" in args


def test_run_agent_budget_is_configurable(tmp_path):
    _, args, _ = _run_agent(tmp_path, AGENT_MAX_USD="0.50")
    assert "--max-budget-usd 0.50" in args


def test_run_agent_starts_only_the_servers_agents_use(tmp_path):
    # With every user MCP server (19 here, most of them claude.ai connectors) starting at once,
    # android-assistant missed the 30 s connect limit and headless agents ran with no phone tools.
    import json
    _, _, argv = _run_agent(tmp_path)
    assert "--strict-mcp-config" in argv
    cfg = json.loads(Path(argv[argv.index("--mcp-config") + 1]).read_text())["mcpServers"]
    assert set(cfg) == {"android-assistant", "mcp-prompts"}
    assert "--read-only" in cfg["mcp-prompts"]["args"]


def test_run_agent_gives_mcp_servers_time_to_start(tmp_path):
    import os
    import subprocess
    stub = tmp_path / "claude"
    stub.write_text('#!/bin/sh\necho "MCP_TIMEOUT=$MCP_TIMEOUT"\n')
    stub.chmod(0o755)
    e = {"PATH": os.environ["PATH"], "CLAUDE_BIN": str(stub), "ASSISTANT_STATE": str(tmp_path / "s"),
         "AGENT_LOG": str(tmp_path / "log"), "AGENT_ENSURE": "0", "AGENT_CWD": str(tmp_path)}
    p = subprocess.run([str(ROOT / "agents" / "run-agent.sh"), "deepseek"], input="q",
                       capture_output=True, text=True, env=e, timeout=30)
    assert "MCP_TIMEOUT=90000" in p.stdout


def test_run_agent_passes_the_agent_inline_with_its_own_tools_only(tmp_path):
    # User settings, hooks and plugins slow a headless start on the phone by tens of seconds, and
    # --setting-sources project,local also hides ~/.claude/agents: the runner passes the agent
    # from agents/<name>.md and allows exactly the tools its frontmatter lists.
    import json
    _, _, argv = _run_agent(tmp_path)
    val = lambda f: argv[argv.index(f) + 1]  # noqa: E731
    assert val("--setting-sources") == "project,local"
    assert val("--permission-mode") == "dontAsk"
    agents = json.loads(val("--agents"))
    a = agents[val("--agent")]
    assert val("--agent") == "deepseek" and a["model"] == "haiku"
    assert a["tools"] == frontmatter_tools("deepseek")
    assert a["prompt"].startswith("You hand questions to DeepSeek")
    allowed = argv[argv.index("--allowedTools") + 1:]
    allowed = allowed[:next((i for i, x in enumerate(allowed) if x.startswith("--")), len(allowed))]
    assert allowed == frontmatter_tools("deepseek")


def test_run_agent_runs_claude_in_agent_cwd(tmp_path):
    # CI runners have no /root: the working directory must be configurable (default /root).
    import os
    import subprocess
    stub = tmp_path / "claude"
    stub.write_text('#!/bin/sh\npwd\n')
    stub.chmod(0o755)
    work = tmp_path / "work"
    work.mkdir()
    e = {"PATH": os.environ["PATH"], "CLAUDE_BIN": str(stub), "ASSISTANT_STATE": str(tmp_path / "s"),
         "AGENT_LOG": str(tmp_path / "log"), "AGENT_ENSURE": "0", "AGENT_CWD": str(work)}
    p = subprocess.run([str(ROOT / "agents" / "run-agent.sh"), "deepseek"], input="q",
                       capture_output=True, text=True, env=e, timeout=30)
    assert p.stdout.strip() == str(work)


GUARD = ('If ask_ai (or ask_gemini) is not in your tools, reply "no phone tools" and stop; '
         'never answer from your own knowledge.')


@pytest.mark.parametrize("name", ADVISORS)
def test_advisors_stop_without_phone_tools(name):
    assert GUARD in (ROOT / "agents" / f"{name}.md").read_text()
