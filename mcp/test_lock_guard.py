"""The drivers name a locked phone or a dark screen instead of a misleading UI error."""
import pytest

import chatbots
import gemini
import notebook

pytestmark = pytest.mark.lockcheck

AWAKE = "  mWakefulness=Awake\n    isKeyguardShowing=false\n"
LOCKED = "  mWakefulness=Awake\n    isKeyguardShowing=true\n"


@pytest.mark.parametrize("state,want", [
    (AWAKE, ""),
    (LOCKED, "the phone is locked"),
    ("  mWakefulness=Asleep\n", "the screen is off"),
    ("  mWakefulness=Dozing\n", "the screen is off"),
    ("  mWakefulness=Awake\n    mShowingLockscreen=true\n", "the phone is locked"),
    ("", ""),
])
def test_lock_reason_parses_dumpsys(state, want):
    assert gemini.lock_reason(state) == want


def test_unreadable_state_does_not_block(monkeypatch):
    def broken(*a, **k):
        raise gemini.GeminiError("droid sh failed: device offline")
    monkeypatch.setattr(gemini, "_droid", broken)
    assert gemini.lock_reason() == ""


def _states(monkeypatch, *seq):
    it = iter(seq)
    monkeypatch.setattr(gemini, "lock_reason", lambda state=None: next(it))


def test_locked_before_the_run_does_nothing(monkeypatch):
    _states(monkeypatch, "the phone is locked")
    monkeypatch.setattr(chatbots, "open_chat", lambda *a, **k: pytest.fail("touched the phone"))
    with pytest.raises(chatbots.ChatbotError, match="the phone is locked: unlock it and try again; nothing was done"):
        chatbots.ask("chatgpt", "hello")


def test_lock_during_the_run_names_the_lock_and_keeps_the_step(monkeypatch):
    _states(monkeypatch, "", "the phone is locked")
    def fails(*a, **k):
        raise chatbots.ChatbotError("the share sheet showed no Copy button that could be tapped")
    monkeypatch.setattr(chatbots, "open_chat", fails)
    with pytest.raises(chatbots.ChatbotError) as e:
        chatbots.ask("chatgpt", "hello")
    assert "the phone is locked during the run" in str(e.value) and "no Copy button" in str(e.value)


def test_a_real_driver_error_on_an_unlocked_phone_is_unchanged(monkeypatch):
    _states(monkeypatch, "", "")
    def fails(*a, **k):
        raise chatbots.ChatbotError("pasting into the chatgpt composer gave no text")
    monkeypatch.setattr(chatbots, "open_chat", fails)
    with pytest.raises(chatbots.ChatbotError, match="^pasting into the chatgpt composer gave no text$"):
        chatbots.ask("chatgpt", "hello")


@pytest.mark.parametrize("call", [
    lambda: gemini.ask("q"),
    lambda: chatbots.reply("kimi"),
    lambda: notebook.ask("q"),
    lambda: notebook.add_source("text"),
    lambda: notebook.studio("report"),
    lambda: notebook.read(),
])
def test_every_entry_point_is_guarded(monkeypatch, call):
    _states(monkeypatch, "the screen is off")
    with pytest.raises(gemini.GeminiError, match="the screen is off: unlock it"):
        call()


def test_app_eval_tags_a_lock_as_environment_not_the_driver():
    import app_eval
    msg = "the phone is locked during the run (screen timeout?); the step that failed: no Copy button"
    assert app_eval.tag_for("read", msg) == "environment"
    assert app_eval.tag_for("open", "the screen is off: unlock it and try again; nothing was done") == "environment"
