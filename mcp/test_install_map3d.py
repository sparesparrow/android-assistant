"""install.sh --map3d: the PRoot stage registers map3d so that it works next to android-assistant."""
import os
import re
import subprocess
from pathlib import Path

import pytest

import remote

ROOT = Path(__file__).resolve().parent.parent


def stage() -> str:
    return subprocess.run(["bash", str(ROOT / "install.sh"), "--print-stage"],
                          capture_output=True, text=True, check=True).stdout


def function(name: str) -> str:
    return re.search(rf"^{name}\(\) \{{\n.*?^\}}\n", stage(), re.S | re.M).group(0)


def run_setup(tmp_path: Path, mia_python: bool) -> list[str]:
    """Run setup_map3d with every outside command stubbed; return the `claude mcp add` arguments."""
    bin_, home, calls = tmp_path / "bin", tmp_path / "home", tmp_path / "calls"
    for d in (bin_, home):
        d.mkdir()
    stubs = {
        "claude": f'[ "$2" = get ] && exit 1\nprintf "%s\\n" "$@" >>"{calls}"',
        # python3 -m venv DIR: leave a pip that does nothing
        "python3": 'mkdir -p "$3/bin"; printf "#!/bin/sh\\n" >"$3/bin/pip"; chmod +x "$3/bin/pip"',
        "apt-get": "",
    }
    for name, body in stubs.items():
        (bin_ / name).write_text(f"#!/bin/sh\n{body}\n")
        (bin_ / name).chmod(0o755)
    mia = tmp_path / "mia-python"
    if mia_python:
        mia.write_text("")
        mia.chmod(0o755)
    script = ("set -euo pipefail\nsay() { :; }\nwarn() { echo \"$*\" >&2; }\n"
              f"sync_repo() {{ mkdir -p \"$2/skill/map3d\"; }}\nAA={tmp_path}/aa\n"
              + function("setup_map3d") + "setup_map3d\n")
    env = {"PATH": f"{bin_}:{os.environ['PATH']}", "HOME": str(home), "AA_REPO_MAP3D": "unused",
           "AA_MAP3D_DIR": str(tmp_path / "map3d"), "AA_MIA_PYTHON": str(mia)}
    subprocess.run(["bash", "-c", script], env=env, check=True)
    assert (home / ".claude/skills/map3d").is_symlink()
    return calls.read_text().splitlines()


def test_map3d_http_port_does_not_collide_with_remote_server(tmp_path):
    args = run_setup(tmp_path, mia_python=False)
    port = next(a for a in args if a.startswith("MAP3D_HTTP_PORT=")).split("=")[1]
    assert int(port) != remote.DEFAULT_PORT
    assert f"export MAP3D_HTTP_PORT={port}" in stage()  # the CLI (map3d.serve) needs it too


@pytest.mark.parametrize("mia_python", [False, True])
def test_voice_python_is_set_only_without_the_mia_venv(tmp_path, mia_python):
    args = run_setup(tmp_path, mia_python)
    expected = f"MAP3D_ELEVEN_PY={tmp_path}/aa/mcp/.venv/bin/python"
    assert (expected in args) is (not mia_python)


def test_map3d_is_opt_in():
    text = (ROOT / "install.sh").read_text()
    assert "WITH_MAP3D=0" in text and "--map3d)" in text
