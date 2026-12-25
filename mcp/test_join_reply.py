"""The answer to a Join push goes back through Join: agents/join-reply.py and run-agent.sh with
origin join. No phone, no network."""
import importlib.util
import os
import subprocess
from http.client import IncompleteRead
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("join_reply", ROOT / "agents" / "join-reply.py")
jr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jr)
KEY = "0123456789abcdef0123456789abcdef"


class Answer:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, *a):
        return self.body


def config(tmp_path, text):
    f = tmp_path / "env"
    f.write_text(text)
    return {"ANDROID_ASSISTANT_ENV": str(f)}


def test_sends_title_and_text_to_the_configured_device(tmp_path):
    seen = []
    env = config(tmp_path, f"OTHER=1\nJOIN_API_KEY={KEY}\nJOIN_REPLY_DEVICE_ID='dev1'\n")
    rc = jr.send("Claude gemini", "Ahoj & spol.\n" + "x" * 2000, env,
                 lambda url, timeout: seen.append(url) or Answer(b'{"success": true}'))
    assert rc == 0
    url = urlsplit(seen[0])
    q = parse_qs(url.query)
    assert (url.scheme, url.netloc) == ("https", "joinjoaomgcd.appspot.com")
    assert q["apikey"] == [KEY] and q["deviceId"] == ["dev1"] and q["title"] == ["Claude gemini"]
    assert q["text"][0].startswith("Ahoj & spol.\n") and len(q["text"][0]) == jr.TEXT_MAX


@pytest.mark.parametrize("text", ["", f"JOIN_API_KEY={KEY}\n", "JOIN_REPLY_DEVICE_ID=dev1\n"])
def test_nothing_is_sent_until_both_are_set(tmp_path, text):
    assert jr.send("t", "x", config(tmp_path, text), pytest.fail) == 0


def test_an_answer_cannot_read_as_a_tasker_command(tmp_path):
    seen = []
    env = config(tmp_path, f"JOIN_API_KEY={KEY}\nJOIN_REPLY_DEVICE_ID=dev1\n")
    jr.send("a=:=b", "agent:=:phone:=:tap", env,
            lambda url, timeout: seen.append(url) or Answer(b'{"success": true}'))
    q = parse_qs(urlsplit(seen[0]).query)
    for v in (q["title"][0], q["text"][0]):
        assert ":=:" not in v and "=:=" not in v


def test_a_group_is_not_a_reply_target(tmp_path):
    env = config(tmp_path, f"JOIN_API_KEY={KEY}\nJOIN_REPLY_DEVICE_ID=group.all\n")
    assert jr.send("t", "x", env, pytest.fail) == 1


def test_setup_keeps_the_last_line_of_an_env_file_without_a_newline(tmp_path):
    f = tmp_path / "env"
    f.write_text("ELEVENLABS_API_KEY=abc")
    subprocess.run([str(ROOT / "phone" / "set-join-reply.sh")], input=f"{KEY}\ndev1\n", text=True,
                   check=True, capture_output=True, env={"PATH": os.environ["PATH"],
                                                         "ANDROID_ASSISTANT_ENV": str(f)}, timeout=30)
    assert f.read_text() == f"ELEVENLABS_API_KEY=abc\nJOIN_API_KEY={KEY}\nJOIN_REPLY_DEVICE_ID=dev1\n"


@pytest.mark.parametrize("failure", ["refused", "network", "cut off"])
def test_a_failed_send_never_prints_the_key(tmp_path, capsys, failure):
    def opener(url, timeout):
        if failure == "network":
            raise OSError(f"cannot reach {url}")
        if failure == "cut off":
            raise IncompleteRead(url.encode())
        return Answer(f'{{"success": false, "errorMessage": "bad key {KEY}"}}'.encode())
    env = config(tmp_path, f"JOIN_API_KEY={KEY}\nJOIN_REPLY_DEVICE_ID=dev1\n")
    assert jr.send("t", "x", env, opener) == 1
    out = capsys.readouterr()
    assert "join reply" in out.err and KEY not in out.out + out.err


@pytest.mark.parametrize("origin, replies", [("join", True), ("tasker", False)])
def test_run_agent_replies_only_to_a_join_push(tmp_path, origin, replies):
    def stub(name, body):
        f = tmp_path / name
        f.write_text("#!/bin/sh\n" + body)
        f.chmod(0o755)
        return str(f)
    sent = tmp_path / "sent"
    e = {"PATH": os.environ["PATH"], "ASSISTANT_STATE": str(tmp_path / "state"),
         "AGENT_LOG": str(tmp_path / "log"), "AGENT_ENSURE": "0", "AGENT_CWD": str(tmp_path),
         "CLAUDE_BIN": stub("claude", "echo the answer\n"), "ADB_BIN": stub("adb", "exit 0\n"),
         "JOIN_REPLY": stub("reply", f'{{ echo "$1"; cat; }} >"{sent}"\n')}
    p = subprocess.run([str(ROOT / "agents" / "run-agent.sh"), "deepseek", origin], input="q",
                       capture_output=True, text=True, env=e, timeout=30)
    assert p.returncode == 0, p.stderr
    assert sent.exists() == replies
    if replies:
        assert sent.read_text() == "Claude deepseek\nthe answer"


def test_a_too_long_join_prompt_is_answered(tmp_path):
    def stub(name, body):
        f = tmp_path / name
        f.write_text("#!/bin/sh\n" + body)
        f.chmod(0o755)
        return str(f)
    sent = tmp_path / "sent"
    e = {"PATH": os.environ["PATH"], "ASSISTANT_STATE": str(tmp_path / "state"),
         "AGENT_LOG": str(tmp_path / "log"), "AGENT_ENSURE": "0", "AGENT_CWD": str(tmp_path),
         "CLAUDE_BIN": stub("claude", "exit 1\n"), "ADB_BIN": stub("adb", "exit 0\n"),
         "JOIN_REPLY": stub("reply", f'cat >"{sent}"; exit 1\n')}
    p = subprocess.run([str(ROOT / "agents" / "run-agent.sh"), "deepseek", "join"], input="x" * 9000,
                       capture_output=True, text=True, env=e, timeout=30)
    assert p.returncode == 2 and "not run" in sent.read_text()
    assert "join reply failed" in (tmp_path / "log").read_text()
