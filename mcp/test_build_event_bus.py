"""phone/tasker/build-event-bus.py: the Tasker project "Event Bus" (task "EB Publish") that posts
notifications to /event. No phone, no real token."""
import importlib.util
import re
import stat
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "phone" / "tasker" / "build-event-bus.py"
spec = importlib.util.spec_from_file_location("build_event_bus", SRC)
eb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eb)


def dry(*args):
    return subprocess.run([sys.executable, str(SRC), "--dry-run", *args], capture_output=True, text=True,
                          check=True).stdout


def test_dry_run_has_task_and_no_real_token():
    xml = dry()
    assert "<nme>EB Publish</nme>" in xml and "DRY-RUN-TOKEN" in xml
    state = Path(__file__).resolve().parents[1] / "voice" / "state" / "http-token"
    if state.exists():
        assert state.read_text().strip() not in xml


def test_calibrate_sends_every_candidate():
    xml = dry("--calibrate")
    for name in eb.CANDIDATES:
        assert name in xml


def test_body_goes_through_a_file():
    js = eb.js_for("TestToken_0123456789abcdef")
    (call,) = re.findall(r"shell\((.*)\);", js)
    assert "EB.body" in call
    assert not re.search(r"\bev\b|\bdata\b|ebVar|JSON", call)  # event text never reaches the shell string
    assert js.index("writeFile(EB.body, data") < js.index("shell(")


def test_out_file_is_private(tmp_path):
    tok = tmp_path / "tok"
    tok.write_text("TestToken_0123456789abcdef\n")
    out = tmp_path / "x.prj.xml"
    assert eb.main([str(out), "--token-file", str(tok)]) == 0
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
