"""ASSISTANT_ROOT=auto|yes|no: root-only features refuse clearly on an unrooted phone.
Stub adb on PATH, HOME in tmp. No phone needed."""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))
MSG = "needs root; this phone is set to unrooted (ASSISTANT_ROOT=no in ~/.config/android-assistant/config.env)"


@pytest.fixture()
def box(tmp_path, monkeypatch):
    """HOME and PATH in tmp; an adb stub that logs argv and prints $STUB_ADB_OUT."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    adb = bindir / "adb"
    adb.write_text('#!/bin/bash\necho "adb $*" >>"$STUB_LOG"\n'
                   '[ -n "${STUB_ADB_ERR-}" ] && { echo "$STUB_ADB_ERR" >&2; exit 1; }\n'
                   'printf "%s\\n" "${STUB_ADB_OUT-}"\nexit "${STUB_ADB_RC-0}"\n')
    adb.chmod(0o755)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", f"{bindir}:{os.environ['PATH']}")
    monkeypatch.setenv("STUB_LOG", str(tmp_path / "adb.log"))
    monkeypatch.delenv("ASSISTANT_ROOT", raising=False)
    monkeypatch.delenv("ASSISTANT_CONFIG", raising=False)
    import mode
    mode._cache.clear()
    log = tmp_path / "adb.log"
    box = type("Box", (), {})()
    box.home, box.mode = tmp_path, mode
    box.calls = lambda: log.read_text().splitlines() if log.exists() else []
    box.config = lambda text: (tmp_path / ".config" / "android-assistant").mkdir(parents=True, exist_ok=True) or \
        (tmp_path / ".config" / "android-assistant" / "config.env").write_text(text)
    return box


def test_env_beats_file(box, monkeypatch):
    box.config("ASSISTANT_ROOT=yes\n")
    assert box.mode.root_mode() is True
    monkeypatch.setenv("ASSISTANT_ROOT", "no")
    assert box.mode.root_mode() is False
    assert box.calls() == []


def test_file_value_is_read(box):
    box.config("# comment\nOTHER=1\nASSISTANT_ROOT='no'\n")
    assert box.mode.setting() == "no" and box.mode.root_mode() is False


def test_auto_detects_root(box, monkeypatch):
    monkeypatch.setenv("STUB_ADB_OUT", "/system/bin/su")
    assert box.mode.root_mode() is True and box.mode.describe() == "auto→yes"


def test_auto_detects_unrooted(box, monkeypatch):
    monkeypatch.setenv("STUB_ADB_OUT", "/system/bin/sh: su: not found")
    assert box.mode.root_mode() is False and box.mode.describe() == "auto→no"


def test_auto_never_runs_su(box, monkeypatch):
    monkeypatch.setenv("STUB_ADB_OUT", "/system/bin/su")
    box.mode.root_mode()
    assert box.calls() == ["adb -s 127.0.0.1:5555 shell command -v su"]   # looks for su, never runs it


def test_auto_runs_the_check_once(box, monkeypatch):
    monkeypatch.setenv("STUB_ADB_OUT", "/system/bin/su")
    for _ in range(3):
        box.mode.root_mode()
    assert len(box.calls()) == 1


def test_garbage_setting_means_auto(box, monkeypatch):
    monkeypatch.setenv("ASSISTANT_ROOT", "maybe")
    assert box.mode.setting() == "auto"


def test_require_root_message_names_the_setting(box, monkeypatch):
    monkeypatch.setenv("ASSISTANT_ROOT", "no")
    with pytest.raises(box.mode.RootRequired) as e:
        box.mode.require_root("Tasker editing")
    assert str(e.value) == f"Tasker editing {MSG}"
    monkeypatch.setenv("ASSISTANT_ROOT", "yes")
    box.mode.require_root("Tasker editing")


# --- the shell twin ---------------------------------------------------------------------------
def sh(box, script, **env):
    e = {**os.environ, **env}
    return subprocess.run(["bash", "-c", f'. "{ROOT}/phone/mode.sh"; {script}'], capture_output=True, text=True,
                          env=e, timeout=30)


def test_shell_env_beats_file_and_require_exits_3(box):
    box.config("ASSISTANT_ROOT=yes\n")
    assert sh(box, "aa_root_mode").returncode == 0
    p = sh(box, 'aa_require_root "Tasker import"', ASSISTANT_ROOT="no")
    assert p.returncode == 3 and p.stderr.strip() == f"Tasker import {MSG}"
    assert box.calls() == []


def test_shell_auto_checks_once(box):
    p = sh(box, "aa_root_mode; aa_root_mode; aa_root_mode; echo $?", STUB_ADB_OUT="/system/bin/su")
    assert p.stdout.strip() == "0" and len(box.calls()) == 1
    assert sh(box, "aa_root_mode", STUB_ADB_OUT="su: not found").returncode == 1


# --- every root-only entry point refuses fast when unrooted ------------------------------------
@pytest.fixture()
def unrooted(box, monkeypatch):
    monkeypatch.setenv("ASSISTANT_ROOT", "no")
    return box


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize("argv", [["pull"], ["ls"], ["push"], ["restore", "x.xml"], ["tile", "0", "T"],
                                  ["collisions"]])
def test_tasker_edit_refuses_unrooted(unrooted, argv, capsys):
    te = _load("tasker_edit", ROOT / "phone" / "tasker" / "tasker-edit.py")
    with pytest.raises(SystemExit) as e:
        te.main(argv)
    assert e.value.code not in (0, None)
    assert f"Tasker editing {MSG}" in (str(e.value.code) + capsys.readouterr().err)
    assert unrooted.calls() == []


def test_notebook_export_refuses_unrooted(unrooted):
    import notebook_export as ne
    with pytest.raises(unrooted.mode.RootRequired) as e:
        ne.read_tasker()
    assert MSG in str(e.value) and unrooted.calls() == []


def test_tasker_import_refuses_unrooted(unrooted):
    p = subprocess.run(["bash", "-c", f'. "{ROOT}/phone/tasker/tasker-import.sh"; tasker_import /x/A.prj.xml A.prj.xml'],
                       capture_output=True, text=True, env=os.environ, timeout=30)
    assert p.returncode == 3 and f"Tasker import {MSG}" in p.stderr and unrooted.calls() == []


def test_import_claude_listen_refuses_unrooted(unrooted):
    p = subprocess.run(["bash", str(ROOT / "phone" / "tasker" / "import-claude-listen.sh")], capture_output=True,
                       text=True, env=os.environ, timeout=30)
    assert p.returncode == 3 and f"Claude Listen import {MSG}" in p.stderr and unrooted.calls() == []


def test_setup_boot_refuses_unrooted(unrooted):
    p = subprocess.run(["sh", str(ROOT / "phone" / "root" / "setup-boot.sh")], capture_output=True, text=True,
                       env=os.environ, timeout=30)
    assert p.returncode == 3 and f"Boot script setup {MSG}" in p.stderr


def test_phone_status_shows_mode(unrooted):
    import server
    server = importlib.reload(server)
    server._run = lambda cmd, timeout=30, inp=None: (0, "ok")
    server._adb = lambda cmd, **k: (0, "")
    server._droid = lambda *a, **k: ""
    assert "root     : no" in server.phone_status().splitlines()


# --- an adb outage is not "this phone is set to unrooted" -------------------------------------
def test_adb_outage_is_not_blamed_on_the_setting_and_is_not_cached(box, monkeypatch):
    monkeypatch.setenv("STUB_ADB_ERR", "error: device offline")
    assert box.mode.root_mode() is False
    with pytest.raises(box.mode.RootRequired) as e:
        box.mode.require_root("Tasker editing")
    assert "adb" in str(e.value) and "set to unrooted" not in str(e.value)
    assert box.mode.describe() == "auto→unknown (adb unreachable)"
    monkeypatch.delenv("STUB_ADB_ERR")
    monkeypatch.setenv("STUB_ADB_OUT", "/system/bin/su")
    assert box.mode.root_mode() is True          # the outage was not remembered


def test_auto_without_su_says_so_instead_of_blaming_the_setting(box, monkeypatch):
    monkeypatch.setenv("STUB_ADB_RC", "1")
    with pytest.raises(box.mode.RootRequired) as e:
        box.mode.require_root("Tasker editing")
    assert "no su" in str(e.value) and "set to unrooted" not in str(e.value)


def test_shell_adb_outage_is_not_blamed_on_the_setting(box):
    p = sh(box, 'aa_require_root "Tasker import"', STUB_ADB_ERR="error: no devices/emulators found")
    assert p.returncode == 3 and "adb" in p.stderr and "set to unrooted" not in p.stderr
    p = sh(box, 'aa_require_root "Tasker import"', STUB_ADB_RC="1")
    assert p.returncode == 3 and "no su" in p.stderr and "set to unrooted" not in p.stderr


def test_setup_boot_without_root_says_run_as_root(box, tmp_path, monkeypatch):
    fake = tmp_path / "bin" / "id"
    fake.write_text("#!/bin/sh\necho 2000\n")
    fake.chmod(0o755)
    monkeypatch.delenv("ASSISTANT_ROOT", raising=False)
    p = subprocess.run(["sh", str(ROOT / "phone" / "root" / "setup-boot.sh")], capture_output=True, text=True,
                       env=os.environ, timeout=30)
    assert p.returncode == 3 and "as root" in p.stderr and "ASSISTANT_ROOT=no" not in p.stderr
