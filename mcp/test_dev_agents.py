"""The repo's Haiku helper subagents (.claude/agents/aa-*.md) stay narrow: read-only where they
should be, no merging. No phone needed."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HELPERS = sorted((ROOT / ".claude" / "agents").glob("aa-*.md"))
NAMES = ["aa-test-runner", "aa-ci-watch", "aa-doc-sync", "aa-retro"]


def parse(name: str):
    text = (ROOT / ".claude" / "agents" / f"{name}.md").read_text()
    fm, body = text.split("---\n", 2)[1:3]
    fields = dict(re.findall(r"^(\w+):\s*(.*)$", fm, re.M))
    return fields, body


def tools(name: str) -> list[str]:
    return [t.strip() for t in parse(name)[0]["tools"].split(",")]


def test_all_four_helpers_exist():
    assert sorted(p.stem for p in HELPERS) == sorted(NAMES)


@pytest.mark.parametrize("name", NAMES)
def test_helpers_run_on_haiku(name):
    fields, _ = parse(name)
    assert fields["model"] == "haiku"
    assert fields["description"].strip()
    assert fields["tools"].strip()


@pytest.mark.parametrize("name", ["aa-test-runner", "aa-ci-watch", "aa-retro"])
def test_readonly_helpers_cannot_edit(name):
    assert not {"Edit", "Write", "NotebookEdit"} & set(tools(name))


def test_doc_sync_cannot_run_shell():
    assert tools("aa-doc-sync") == ["Read", "Edit", "Grep", "Glob"]


def test_ci_watch_never_merges():
    _, body = parse("aa-ci-watch")
    assert "Never merge" in body
    assert not re.search(r"^\s*(`)?gh pr merge", body, re.M)
