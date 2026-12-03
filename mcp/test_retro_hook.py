"""The project hook that reminds the agent to run the mcp-prompts `sdlc-retro` prompt after a
merge or a live eval (AGENTS.md › Self-improvement). No phone, no model."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "scripts" / "hooks" / "retro-nudge.sh"


def run(command: str, stdout: str = "") -> str:
    event = {"hook_event_name": "PostToolUse", "tool_name": "Bash",
             "tool_input": {"command": command}, "tool_response": {"stdout": stdout, "stderr": ""}}
    p = subprocess.run([str(HOOK)], input=json.dumps(event), capture_output=True, text=True, timeout=10)
    assert p.returncode == 0, p.stderr
    return p.stdout


def context(out: str) -> str:
    h = json.loads(out)["hookSpecificOutput"]
    assert h["hookEventName"] == "PostToolUse"
    return h["additionalContext"]


def test_a_merge_asks_for_a_retro():
    ctx = context(run("gh pr merge 47 --squash --delete-branch"))
    assert "sdlc-retro" in ctx and "slice" in ctx and "friction" in ctx


def test_a_live_eval_asks_for_a_retro_on_its_results():
    ctx = context(run("agents/app-eval.sh --apps grok"))
    assert "sdlc-retro" in ctx and "eval" in ctx
    assert context(run("cd mcp && .venv/bin/python app_eval.py run --pr a/b#1"))


def test_other_commands_stay_silent():
    for cmd in ("ls", "gh pr view 47", "git merge origin/main", "pytest -q", "echo gh pr merge"):
        assert run(cmd) == "", cmd


def test_project_settings_register_the_hook():
    s = json.loads((ROOT / ".claude" / "settings.json").read_text())
    entries = s["hooks"]["PostToolUse"]
    assert any(e["matcher"] == "Bash" and any("retro-nudge.sh" in h["command"] for h in e["hooks"])
               for e in entries)
