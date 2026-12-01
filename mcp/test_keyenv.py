"""ElevenLabs key lookup (issue #2): voice/keyenv.sh and eleven.load_key agree, prefer the
assistant's own env file, fall back to the old mia path with a warning, and never print the key."""
import importlib.util
import io
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

VOICE = Path(__file__).resolve().parent.parent / "voice"
KEY = "sk_test_0123456789abcdef0123456789abcdef"


@pytest.fixture
def eleven(monkeypatch):
    monkeypatch.setitem(sys.modules, "elevenlabs", types.SimpleNamespace(ElevenLabs=object))
    monkeypatch.setenv("ELEVENLABS_API_KEY", "x")  # import-time load_key is a no-op
    spec = importlib.util.spec_from_file_location("eleven_k", VOICE / "eleven.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def files(tmp_path):
    own, legacy = tmp_path / "cfg" / "env", tmp_path / "mia.env.local"
    own.parent.mkdir()
    base = {"HOME": str(tmp_path), "PATH": os.environ["PATH"], "ANDROID_ASSISTANT_ENV": str(own),
            "VA_LEGACY_ENV_FILE": str(legacy)}
    return types.SimpleNamespace(own=own, legacy=legacy, env=base)


def shell(env):
    p = subprocess.run(["bash", "-c", f'. {VOICE / "keyenv.sh"}; va_load_eleven_key; rc=$?; '
                       'printf "%s|%s|%s" "$rc" "$VA_KEY_SOURCE" "${#ELEVENLABS_API_KEY}"'],
                       capture_output=True, text=True, env=env, timeout=10)
    rc, src, n = p.stdout.split("|")
    return int(rc), src, int(n), p.stderr


def py(eleven, env):
    env, err = dict(env), io.StringIO()
    src = eleven.load_key(env, warn=err)
    return src, env.get("ELEVENLABS_API_KEY", ""), err.getvalue()


def test_own_file_wins_over_legacy(eleven, files):
    files.own.write_text(f"ELEVENLABS_API_KEY={KEY}\n")
    files.legacy.write_text("ELEVENLABS_API_KEY=legacy-key\n")
    rc, src, n, err = shell(files.env)
    assert (rc, src, n, err) == (0, str(files.own), len(KEY), "")
    assert py(eleven, files.env) == (str(files.own), KEY, "")


def test_legacy_still_works_and_warns_without_the_key(eleven, files):
    files.legacy.write_text(f'export ELEVENLABS_API_KEY="{KEY}"\r\n')
    rc, src, n, err = shell(files.env)
    assert (rc, src, n) == (0, str(files.legacy), len(KEY))
    assert "old mia location" in err and KEY not in err and KEY[:8] not in err
    src, key, warn = py(eleven, files.env)
    assert (src, key) == (str(files.legacy), KEY)
    assert "old mia location" in warn and KEY not in warn


def test_mia_file_absent_or_unreadable_is_fine(eleven, files):
    files.own.write_text(f"ELEVENLABS_API_KEY={KEY}\n")
    assert shell(files.env)[:2] == (0, str(files.own))
    files.legacy.write_text("ELEVENLABS_API_KEY=legacy\n")
    files.legacy.chmod(0)
    assert py(eleven, files.env)[:2] == (str(files.own), KEY)


def test_environment_and_explicit_file(eleven, files):
    assert shell({**files.env, "ELEVENLABS_API_KEY": KEY})[:3] == (0, "environment", len(KEY))
    explicit = files.own.parent / "explicit"
    explicit.write_text(f"ELEVENLABS_API_KEY={KEY}\n")
    files.own.write_text("ELEVENLABS_API_KEY=other\n")
    env = {**files.env, "ELEVENLABS_ENV_FILE": str(explicit)}
    assert shell(env)[:2] == (0, str(explicit))
    assert py(eleven, env)[:2] == (str(explicit), KEY)


def test_no_key_anywhere(eleven, files):
    files.own.write_text("OTHER=1\n")
    assert shell(files.env)[0] == 1
    assert py(eleven, files.env) == ("", "", "")


def test_set_key_script_writes_0600_outside_git(tmp_path):
    target = tmp_path / "conf" / "android-assistant" / "env"
    p = subprocess.run([str(Path(__file__).resolve().parent.parent / "phone/set-elevenlabs-key.sh")],
                       input=f"  {KEY} \n", capture_output=True, text=True, timeout=10,
                       env={"HOME": str(tmp_path), "PATH": os.environ["PATH"], "ANDROID_ASSISTANT_ENV": str(target)})
    assert p.returncode == 0, p.stderr
    assert KEY not in p.stdout + p.stderr
    assert target.read_text() == f"ELEVENLABS_API_KEY={KEY}\n"
    assert target.stat().st_mode & 0o777 == 0o600


def test_set_key_script_refuses_a_git_checkout():
    inside = Path(__file__).resolve().parent / "fixtures" / "env"
    p = subprocess.run([str(Path(__file__).resolve().parent.parent / "phone/set-elevenlabs-key.sh")],
                       input=f"{KEY}\n", capture_output=True, text=True, timeout=10,
                       env={**os.environ, "ANDROID_ASSISTANT_ENV": str(inside)})
    assert p.returncode == 1 and "inside a git checkout" in p.stderr and not inside.exists()
