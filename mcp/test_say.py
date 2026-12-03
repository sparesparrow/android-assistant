"""VOICE_TTS=android|elevenlabs: free Android TTS by default, ElevenLabs when chosen.
Stubs only: no phone, no Tasker, no network, no key."""
import importlib
import importlib.util
import io
import sys
import threading
import time
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "voice"))
import stream_speak as ss  # noqa: E402

ELEVEN = Path(__file__).resolve().parent.parent / "voice" / "eleven.py"
MISSING = ("android-say: Tasker did not start speaking (is the task 'Claude Say' imported and external "
           "access on?)")


@pytest.fixture()
def srv(tmp_path, monkeypatch):
    monkeypatch.setenv("ASSISTANT_STATE", str(tmp_path))
    monkeypatch.setenv("VA_LOCK_FILE", str(tmp_path / "turn.lock"))
    monkeypatch.delenv("VOICE_TTS", raising=False)
    import server
    server = importlib.reload(server)
    calls, script = [], {}

    def fake(cmd, timeout=60, inp=None):
        calls.append((cmd, timeout, inp))
        return script.get(Path(cmd[0]).name, (0, "", ""))

    monkeypatch.setattr(server, "_run_split", fake)
    server.calls, server.script = calls, script
    return server


def test_speak_defaults_to_android_tts(srv):
    out = srv.speak("Testing the free voice")
    assert out == "spoke 22 characters (Android TTS)"
    [(cmd, _, inp)] = srv.calls
    assert cmd[0].endswith("voice/android-say.sh") and cmd[1:] == ["--wait"] and inp == "Testing the free voice"
    assert not any("eleven.py" in c[0][0] or c[0][0] == "play" for c in srv.calls)


def test_speak_elevenlabs_when_chosen(srv, monkeypatch):
    monkeypatch.setenv("VOICE_TTS", "elevenlabs")
    assert srv.speak("Hello there") == "spoke 11 characters"
    assert [Path(c[0][0]).name for c in srv.calls] == ["eleven.py", "play"]


def test_speak_reports_missing_say_task_and_never_falls_back_silently(srv):
    srv.script["android-say.sh"] = (3, "", MISSING)
    out = srv.speak("Hello")
    assert "import Claude Say: phone/tasker/build-claude-say.py" in out and "Allow External Access" in out
    assert [Path(c[0][0]).name for c in srv.calls] == ["android-say.sh"]      # no ElevenLabs, no play


def test_speak_reports_other_android_failures(srv):
    srv.script["android-say.sh"] = (1, "", "adb: device offline")
    assert srv.speak("Hello") == "tts failed: adb: device offline"


def test_speak_rejects_an_unknown_backend(srv, monkeypatch):
    monkeypatch.setenv("VOICE_TTS", "festival")
    assert srv.speak("Hello").startswith("VOICE_TTS must be android or elevenlabs") and not srv.calls


# --- stream_speak: each sentence once, in order, one at a time on the phone's engine ------------
class Slow:
    def __init__(self):
        self.log, self.lock = [], threading.Lock()

    def tts(self, text, mp3):
        with self.lock:
            self.log.append(("start", text))
        time.sleep(0.2 if text == "Hi!" else 0)
        with self.lock:
            self.log.append(("end", text))
        return None

    def play(self, mp3, started):
        started()
        return True


def _run(monkeypatch, tmp_path, backend):
    monkeypatch.setenv("VOICE_TTS", backend)
    fake = Slow()
    sp = ss.Speaker(str(tmp_path), 0, tts=fake.tts, play=fake.play)
    sp.first("Hi! ")
    time.sleep(0.05)
    sp.rest("Hi! What can I help you with today?")
    return fake.log, sp


def test_stream_speak_android_backend_sends_each_sentence_once(monkeypatch, tmp_path):
    log, sp = _run(monkeypatch, tmp_path, "android")
    assert log == [("start", "Hi!"), ("end", "Hi!"), ("start", "What can I help you with today?"),
                   ("end", "What can I help you with today?")]
    assert sp.unspoken == ""


def test_stream_speak_elevenlabs_backend_still_overlaps(monkeypatch, tmp_path):
    log, _ = _run(monkeypatch, tmp_path, "elevenlabs")
    assert log.index(("start", "What can I help you with today?")) < log.index(("end", "Hi!"))


# --- eleven.py: TTS needs no ElevenLabs key in android mode -------------------------------------
@pytest.fixture
def eleven(monkeypatch, tmp_path):
    monkeypatch.setenv("VA_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.delenv("VOICE_TTS", raising=False)
    monkeypatch.setitem(sys.modules, "elevenlabs", types.SimpleNamespace(ElevenLabs=object))
    spec = importlib.util.spec_from_file_location("eleven", ELEVEN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("ANDROID_TTS_LANG", "en")
    monkeypatch.setattr(mod, "eleven_tts", lambda *a: pytest.fail("ElevenLabs must not be called"))
    return mod


class NoClient:
    def __getattr__(self, name):
        pytest.fail("the ElevenLabs client must not be touched")


def test_voice_runs_without_elevenlabs_key_when_tts_is_android(eleven, monkeypatch, tmp_path):
    spoke = []
    monkeypatch.setattr(eleven, "android_tts", lambda text, out: spoke.append(text))
    monkeypatch.setattr(sys, "stdin", io.StringIO("Hello"))
    eleven.tts(NoClient(), str(tmp_path / "a.mp3"))
    assert spoke == ["Hello"]


def test_android_backend_never_falls_back_to_elevenlabs(eleven, monkeypatch, tmp_path, capsys):
    def broken(*a):
        raise RuntimeError("no phone in tests")
    monkeypatch.setattr(eleven, "android_tts", broken)
    monkeypatch.setattr(eleven, "edge_tts", lambda text, out: Path(out).write_bytes(b"edge"))
    monkeypatch.setattr(sys, "stdin", io.StringIO("Hello"))
    eleven.tts(NoClient(), str(tmp_path / "a.mp3"))
    assert "spoke with edge-tts" in capsys.readouterr().err


def test_elevenlabs_backend_is_still_first_when_chosen(eleven, monkeypatch, tmp_path):
    monkeypatch.setenv("VOICE_TTS", "elevenlabs")
    got = []
    monkeypatch.setattr(eleven, "eleven_tts", lambda c, text, out: got.append(text))
    monkeypatch.setattr(sys, "stdin", io.StringIO("Hello"))
    eleven.tts(object(), str(tmp_path / "a.mp3"))
    assert got == ["Hello"]
