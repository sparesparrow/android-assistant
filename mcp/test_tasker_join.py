"""phone/tasker/build-claude-join.py: XML wiring, and the JavaScript that turns a Join push
into a Termux RUN_COMMAND."""
import importlib.util
import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "phone" / "tasker" / "build-claude-join.py"
spec = importlib.util.spec_from_file_location("build_claude_join", SRC)
bj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bj)
node = pytest.mark.skipif(not shutil.which("node"), reason="node not installed")


def run(**variables):
    """Run the task's JavaScript with Tasker's locals; returns (intents, flashes)."""
    stubs = ("var intents = [], flashes = [];\n"
             "function sendIntent() { intents.push([].slice.call(arguments)); }\n"
             "function flash(s) { flashes.push(s); }\n")
    decls = "".join(f"var {k} = {json.dumps(v)};\n" for k, v in variables.items())
    code = stubs + decls + bj.js_dispatch(bj.agents()) + "console.log(JSON.stringify([intents, flashes]));"
    p = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_project_holds_one_task():
    r = ET.fromstring(bj.to_xml(bj.build(bj.agents())))
    assert r.find("Project").findtext("name") == "Claude Join"
    assert [t.findtext("nme") for t in r.iter("Task")] == ["Join Agent"]
    assert r.find("Project").findtext("tids") == r.find("Task").findtext("id")


@node
@pytest.mark.parametrize("field", bj.FIELDS)
def test_push_starts_the_named_agent_with_the_prompt_on_stdin(field):
    prompt = "Shrň 'tohle'; $(reboot)\ndruhý řádek :=: konec"
    intents, _ = run(**{field: "agent:=:gemini:=:" + prompt})
    extras = intents[0][7]
    assert extras[0].endswith("/.termux/tasker/agent-gemini")
    assert extras[1] == "com.termux.RUN_COMMAND_STDIN:" + prompt


@node
@pytest.mark.parametrize("text", [
    "lights:=:off", "agent:=:nobody:=:hi", "agent:=:../x:=:hi", "agent:=:constructor:=:hi",
    "agent:=:gemini:=:   ", "agent:=:gemini", " x agent:=:gemini:=:hi"])
def test_anything_else_starts_nothing(text):
    intents, flashes = run(jointext=text)
    assert intents == [] and len(flashes) == 1


def test_cli_writes_the_file(tmp_path):
    dest = tmp_path / "x.prj.xml"
    p = subprocess.run(["python3", "-I", str(SRC), str(dest)], capture_output=True, text=True)
    assert p.returncode == 0 and dest.read_text().startswith("<TaskerData")
    bad = subprocess.run(["python3", "-I", str(SRC), str(tmp_path / "x.xml")],
                         capture_output=True, text=True)
    assert bad.returncode != 0
