"""Offline tests for the headset: mcp/headset.py, phone/headset/headset-link, headset-open and the WebUSB page."""
import importlib.machinery
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HEADSET = ROOT / "phone" / "headset"


def serve_info(tmp_path, **env):
    """headset.py in its own process, as it sets DROID_* for the server.py it imports."""
    code = ("import json, asyncio, os, headset, server;"
            "print(json.dumps([sorted(t.name for t in asyncio.run(headset.mcp.list_tools())),"
            " server.ADB_SERIAL, os.environ['DROID_REMOTE']]))")
    clean = {k: v for k, v in os.environ.items() if not k.startswith("DROID")}
    p = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "mcp", text=True, capture_output=True, timeout=60,
                       env={**clean, "ASSISTANT_STATE": str(tmp_path), "HEADSET_OUT": str(tmp_path / "out"), **env})
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_serves_only_tools_that_reach_the_headset(tmp_path):
    (tmp_path / "headset-serial").write_text("10.0.0.9:5555\n")
    assert serve_info(tmp_path, DROID_SERIAL="127.0.0.1:5555") == [
        ["act", "headset_status", "notify", "open", "screen", "scroll"], "10.0.0.9:5555", "1"]


def test_without_an_address_it_does_not_drive_the_phone(tmp_path):
    assert serve_info(tmp_path)[1] == "headset-not-linked"


@pytest.fixture
def link(monkeypatch, tmp_path):
    loader = importlib.machinery.SourceFileLoader("headset_link", str(HEADSET / "headset-link"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("headset_link", loader))
    loader.exec_module(mod)
    monkeypatch.setattr(mod, "STATE", tmp_path)
    monkeypatch.setattr(mod, "SAVED", tmp_path / "headset-serial")
    return mod


IFCONFIG = """ncm0: flags=4163<UP>  mtu 1500
        inet 192.168.42.16  netmask 255.255.255.0  broadcast 192.168.42.255

lo: flags=73<UP>  mtu 65536
        inet 127.0.0.1  netmask 255.0.0.0

rmnet1: flags=4305<UP>  mtu 1500
        inet 100.104.96.149  netmask 255.255.255.255

wlan1: flags=4163<UP>  mtu 1500
        inet 192.168.43.108  netmask 255.255.255.0  broadcast 192.168.43.255
"""


def test_link_scans_only_private_networks_and_the_cable_last(link):
    assert [(ip, str(net)) for ip, net in link.networks(IFCONFIG)] == [
        ("192.168.43.108", "192.168.43.0/24"), ("192.168.42.16", "192.168.42.0/24")]


@pytest.mark.parametrize("maker,ok", [("Pico\n", True), ("Google\n", False), ("", False)])
def test_link_keeps_only_a_pico(link, monkeypatch, maker, ok):
    calls = []
    monkeypatch.setattr(link, "out", lambda cmd, *a: calls.append(cmd) or (maker if "shell" in cmd else ""))
    assert link.connect("10.0.0.9:5555") is ok
    assert link.SAVED.exists() is ok
    assert (["adb", "disconnect", "10.0.0.9:5555"] in calls) is not ok


def test_link_waits_for_adbd_to_restart_after_the_usb_step(link, monkeypatch):
    tries = iter([False, False, True])
    monkeypatch.setattr(link.time, "sleep", lambda s: None)
    monkeypatch.setattr(link, "find", lambda: next(tries))
    assert link.find_after_restart() is True


@pytest.fixture
def opener(monkeypatch, tmp_path):
    loader = importlib.machinery.SourceFileLoader("headset_open", str(HEADSET / "headset-open"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("headset_open", loader))
    loader.exec_module(mod)
    (tmp_path / "headset-serial").write_text("10.0.0.9:5555\n")
    monkeypatch.setattr(mod, "SAVED", tmp_path / "headset-serial")
    mod.calls, mod.replies = [], {}
    monkeypatch.setattr(mod, "run", lambda cmd, timeout: mod.calls.append(cmd) or mod.replies.get(
        Path(cmd[0]).name, (0, "")))
    return mod


def test_open_relinks_and_quotes_the_url_for_the_headset_shell(opener):
    url = "https://claude.ai/code/artifact/x?a=1&b=$(reboot);'"
    assert opener.main([url]) is None
    assert Path(opener.calls[0][0]).name == "headset-link"
    assert opener.calls[1][:4] == ["adb", "-s", "10.0.0.9:5555", "shell"]
    assert shlex.split(opener.calls[1][4])[-2:] == ["-d", url]


@pytest.mark.parametrize("args", [[], ["file:///sdcard/x"], ["intent:#Intent;end"], ["https://a b"],
                                  ["https://a\nreboot"], ["https://a", "https://b"],
                                  ["httpſ://a"], ["https://ı.example"]])
def test_open_refuses_anything_but_one_web_url(opener, args):
    assert opener.main(args).startswith("usage:")
    assert opener.calls == []


def test_open_reports_a_dead_link_and_an_am_error(opener):
    opener.replies["headset-link"] = (1, "headset-link: no headset")
    assert opener.main(["https://a"]) == "headset-link: no headset"
    assert len(opener.calls) == 1
    opener.replies.update({"headset-link": (0, ""), "adb": (0, "Error: Activity not started")})
    assert "did not open" in opener.main(["https://a"])
    opener.replies["adb"] = (1, "adb: device offline")
    assert "device offline" in opener.main(["https://a"])


def test_open_succeeds_when_only_the_url_says_error(opener):
    opener.replies["adb"] = (0, "Starting: Intent { dat=https://a/ErrorPage }")
    assert opener.main(["https://a/ErrorPage"]) is None


@pytest.mark.skipif(not (shutil.which("node") and shutil.which("openssl")), reason="needs node and openssl")
def test_webusb_page_against_a_simulated_adbd(tmp_path):
    key = tmp_path / "adbkey"
    subprocess.run(["openssl", "genrsa", "-out", str(key), "2048"], check=True, capture_output=True)
    (tmp_path / "adbkey.pub").write_text("QUJD test@host\n")
    env = {**os.environ, "ADBKEY": str(key), "PORT": "18799"}
    srv = subprocess.Popen(["node", str(HEADSET / "server.mjs")], env=env, stdout=subprocess.PIPE, text=True)
    try:
        url = srv.stdout.readline().strip()
        p = subprocess.run(["node", str(HEADSET / "test.mjs"), url], env=env, capture_output=True, text=True, timeout=40)
        assert p.returncode == 0, p.stderr
        assert p.stdout.count("PASS") == 3
    finally:
        srv.terminate()
        srv.wait(10)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_webusb_page_releases_the_headset():
    p = subprocess.run(["node", str(HEADSET / "test-page.mjs")], capture_output=True, text=True, timeout=40)
    assert p.returncode == 0, p.stdout + p.stderr
    assert p.stdout.count("PASS") == 6


def test_skill_and_plugin_match_the_server(tmp_path):
    tools = serve_info(tmp_path)[0]
    skill = (ROOT / "skill/pico-headset/SKILL.md").read_text()
    assert [t for t in tools if f"| `{t}` |" not in skill] == []
    plugin = ROOT / "plugins/pico-headset"
    assert (plugin / "skills/pico-headset/SKILL.md").read_text() == skill
    manifest = json.loads((plugin / ".claude-plugin/plugin.json").read_text())
    assert manifest["mcpServers"]["android-assistant-pico"]["args"] == ["/root/android-assistant/mcp/headset.py"]
    market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    assert [(ROOT / p["source"]).resolve() for p in market["plugins"]] == [plugin]
