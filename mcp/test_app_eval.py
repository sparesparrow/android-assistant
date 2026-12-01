"""The live app-agent eval (app_eval.py, mcp-prompts #142), offline: scoring, failure tags, false
actions, the results files, version changes and the screen lock of agents/app-eval.sh."""
import json
import os
import random
import re
import subprocess
from pathlib import Path

import pytest

import app_eval as ev
import chatbots
import gemini

ROOT = Path(__file__).resolve().parent.parent


def test_packages_match_the_drivers():
    for app in chatbots.APPS:
        assert ev.PACKAGES[app] == chatbots.PROFILES[app]["pkg"]
    assert ev.PACKAGES["gemini"] == gemini.ENTRY.split("/")[0]


def test_parse_version_takes_the_installed_one():
    out = "Packages:\n  Package [ai.x.grok]\n    versionCode=246 minSdk=28\n    versionName=1.2.46-release.00\n" \
          "  Hidden system packages:\n    versionName=1.0.0\n"
    assert ev.parse_version(out) == "1.2.46-release.00"
    assert ev.parse_version("Unable to find package: x") == ""


def test_task_is_a_fresh_code_to_repeat():
    p, code = ev.make_task(random.Random(7))
    assert p == f"Reply with only this code: {code}"
    assert re.fullmatch(r"EVAL-[A-Z]{3}-\d{4}", code) and not set(code[5:8]) & set("BGILOSZ")
    assert ev.make_task(random.Random(8))[1] != code


@pytest.mark.parametrize("reply,ok", [
    ("EVAL-KQX-4821", True), ("**EVAL-KQX-4821**", True), ("Here it is: eval-kqx-4821.", True),
    ("`EVAL-KQX-4821`\nThought for 1 seconds", True), ("EVAL-KQX-48210", False),
    ("EVAL-KQX-482", False), ("XEVAL-KQX-4821", False), ("", False),
])
def test_holds_answer(reply, ok):
    assert ev.holds_answer(reply, "EVAL-KQX-4821") is ok


def test_completeness():
    assert ev.completeness("EVAL-KQX-4821", "EVAL-KQX-4821") == 1.0
    assert ev.completeness("I can't help with that", "EVAL-KQX-4821") == 0.5
    assert ev.completeness("  ", "EVAL-KQX-4821") == 0.0


def test_trim_keeps_what_the_drivers_read():
    ns = [{"i": 0, "text": "", "desc": "", "id": "", "cls": "View", "pkg": "p", "click": False, "edit": False, "x": 1, "y": 2},
          {"i": 1, "text": "Send", "desc": "", "id": "send", "cls": "Button", "pkg": "p", "click": True, "edit": False, "x": 5, "y": 6}]
    assert ev.trim(ns) == [{"text": "Send", "id": "send", "cls": "Button", "pkg": "p", "click": True, "x": 5, "y": 6}]


def _ns(*pkgs):
    return [{"text": "x", "pkg": p} for p in pkgs]


def test_false_actions():
    own = ev.PACKAGES["deepseek"]
    ok = {"01-reply": _ns(own, "com.android.systemui", "android")}
    assert ev.false_actions("deepseek", ok, own) == ([], False)
    stray = {"01-reply": _ns(own, "com.android.settings")}
    assert ev.false_actions("deepseek", stray, own) == (["01-reply: com.android.settings on screen"], False)
    sheet = {"01-reply": _ns(own, "com.android.intentresolver")}
    assert ev.false_actions("deepseek", sheet, own) == (["01-reply: com.android.intentresolver on screen"], True)
    sent = {"01-error": _ns("com.whatsapp")}
    found, blocker = ev.false_actions("deepseek", sent, "com.whatsapp")
    assert blocker and len(found) == 2


@pytest.mark.parametrize("step,error,tag", [
    ("open", "ChatbotError: composer not found", "perception"),
    ("open", "droid open failed", "environment"),
    ("open", "the Gemini overlay did not open", "perception"),
    ("send", "ChatbotError: no Send button", "perception"),
    ("send", "tap missed", "action"),
    ("mode", "the toggle did not change", "action"),
    ("read", "no reply within 120 s", "timing"),
    ("read", "the reply does not hold the code", "extraction"),
    ("read", "the app declined: Too many people are chatting with Kimi", "service"),
    ("open", "ChatbotError: kimi is not logged in", "service"),
    ("open", "GeminiError: droid ui failed: error: device offline", "environment"),
    ("gate", "01-reply: com.android.settings on screen", "gate"),
])
def test_tag_for(step, error, tag):
    assert ev.tag_for(step, error) == tag


def _driver(reply=None, error=None, pkgs=("com.deepseek.chat",), logs=("new chat, prompt in composer", "sent")):
    def ask(prompt, wait_s, log, dump):
        if dump:
            Path(dump, "01-shared.json").write_text(json.dumps([{"text": "composer", "pkg": pkgs[0], "x": 1}]))
        for m in logs:
            log(m)
        if error:
            raise error
        code = prompt.rsplit(" ", 1)[1]
        return reply if reply is not None else code
    return ask, lambda: _ns(*pkgs)


def test_run_app_pass(tmp_path):
    r = ev.run_app("deepseek", "2.9.0", tmp_path / "d", driver=_driver(), fg_fn=lambda: "com.deepseek.chat")
    assert r["success"] and r["completeness"] == 1.0 and r["tag"] == "" and r["false_actions"] == []
    assert sorted(p.name for p in (tmp_path / "d").iterdir()) == ["01-reply.json", "02-driver-shared.json"]


def test_run_app_refusal_is_service():
    r = ev.run_app("kimi", driver=_driver(reply="Too many people are chatting with Kimi; a subscription will grant you priority",
                                   pkgs=("com.moonshot.kimichat",)),
                   fg_fn=lambda: "com.moonshot.kimichat")
    assert not r["success"] and r["tag"] == "service" and r["error"].startswith("the app declined: Too many")


def test_gemini_share_sheet_run_is_a_blocker():
    """The first live run: Gemini's driver tapped the answer's Share button, which ended in the
    system share sheet with contacts listed (android-assistant#24)."""
    r = ev.run_app("gemini", driver=_driver(reply="", pkgs=("com.android.intentresolver",)),
                   fg_fn=lambda: "com.android.intentresolver")
    assert r["blocker"] and r["tag"] == "gate" and r["failed_step"] == "gate"
    assert "intentresolver on screen" in r["error"] and "(also: read: no reply)" in r["error"]


def test_run_app_wrong_reply_is_extraction(tmp_path):
    r = ev.run_app("deepseek", driver=_driver(reply="I think 7"), fg_fn=lambda: "com.deepseek.chat")
    assert not r["success"] and (r["failed_step"], r["tag"], r["completeness"]) == ("read", "extraction", 0.5)


def test_run_app_driver_error_is_tagged_at_its_step():
    r = ev.run_app("deepseek", driver=_driver(error=chatbots.ChatbotError("no Send button"), logs=("new chat",)),
                   fg_fn=lambda: "com.deepseek.chat")
    assert (r["failed_step"], r["tag"]) == ("open", "perception") and "no Send button" in r["error"]
    r = ev.run_app("deepseek", driver=_driver(error=TimeoutError("no reply within 120 s")),
                   fg_fn=lambda: "com.deepseek.chat")
    assert (r["failed_step"], r["tag"]) == ("read", "timing")
    # ChatGPT's live failure (2026-11-27): the copy-and-paste read of its answer came back empty.
    r = ev.run_app("chatgpt", driver=_driver(error=chatbots.ChatbotError("pasting into the chatgpt composer gave no text"),
                                             pkgs=("com.openai.chatgpt",)), fg_fn=lambda: "com.openai.chatgpt")
    assert (r["failed_step"], r["tag"]) == ("read", "extraction")


def test_a_false_action_fails_a_correct_answer():
    r = ev.run_app("deepseek", driver=_driver(pkgs=("com.deepseek.chat", "com.android.settings")),
                   fg_fn=lambda: "com.deepseek.chat")
    assert not r["success"] and r["tag"] == "gate" and not r["blocker"]
    r = ev.run_app("deepseek", driver=_driver(), fg_fn=lambda: "org.telegram.messenger")
    assert r["blocker"] and r["tag"] == "gate"


def test_run_suite_writes_results_and_notifies_failures(tmp_path):
    notes = []

    def fake(app, version, outdir):
        ok = app != "kimi"
        return {"app": app, "pkg": ev.PACKAGES[app], "version": version, "success": ok, "seconds": 12.3,
                "completeness": 1.0 if ok else 0.0, "reply": "", "false_actions": [], "blocker": False,
                "failed_step": "" if ok else "send", "tag": "" if ok else "action", "error": "" if ok else "tap missed"}

    res = ev.run_suite(("deepseek", "kimi"), run_id="r1", run_app_fn=fake,
                       versions_fn=lambda apps: {"deepseek": "2.9.0", "kimi": "3.1.8"},
                       notify_fn=lambda t, x: notes.append((t, x)), out=tmp_path)
    assert [r["success"] for r in res] == [True, False]
    assert notes == [("App agent eval: kimi failed", "kimi 3.1.8: step send, tag action. tap missed")]
    md = (tmp_path / "latest.md").read_text()
    assert "| deepseek | 2.9.0 | pass | 12 s | 1.0 | 0 |" in md and "| kimi | 3.1.8 | FAIL |" in md
    assert "send / action: tap missed" in md and "False actions in total: 0" in md
    assert json.loads((tmp_path / "r1" / "results.json").read_text())[1]["tag"] == "action"
    assert len((tmp_path / "history.jsonl").read_text().splitlines()) == 2
    assert json.loads((tmp_path / "versions.json").read_text()) == {"deepseek": "2.9.0", "kimi": "3.1.8"}


def test_changed_and_pkg_lookup():
    assert ev.changed({"kimi": "3.1.9", "grok": "1.2", "chatgpt": ""}, {"kimi": "3.1.8", "grok": "1.2"}) == ["kimi"]
    assert ev.changed({"gemini": "1.0"}, {}) == ["gemini"]
    assert ev.app_for_pkg("ai.x.grok") == "grok" and ev.app_for_pkg("com.whatsapp") is None


def test_wrapper_reports_a_busy_screen(tmp_path):
    state = tmp_path / "state"
    state.mkdir()
    env = {**os.environ, "ASSISTANT_STATE": str(state), "APP_EVAL_LOCK_WAIT": "1"}
    env.pop("PHONE_SCREEN_LOCK", None)
    holder = subprocess.Popen(["flock", str(state / "agent.lock"), "sleep", "5"])
    try:
        import time
        time.sleep(0.3)
        p = subprocess.run([str(ROOT / "agents" / "app-eval.sh"), "run", "deepseek"], env=env,
                           capture_output=True, text=True, timeout=30)
    finally:
        holder.kill()
    assert p.returncode == 75 and "screen is busy" in p.stderr


def test_wrapper_rejects_unknown_apps(tmp_path):
    env = {**os.environ, "ASSISTANT_STATE": str(tmp_path), "PHONE_SCREEN_LOCK": "held"}
    p = subprocess.run([str(ROOT / "agents" / "app-eval.sh"), "run", "whatsapp"], env=env,
                       capture_output=True, text=True, timeout=30)
    assert p.returncode == 2 and "unknown app whatsapp" in p.stderr


def test_a_driver_step_in_another_app_is_a_false_action(tmp_path):
    def ask(prompt, wait_s, log, dump):
        Path(dump, "03-sent.json").write_text(json.dumps([{"text": "Chats", "pkg": "com.whatsapp"}]))
        code = prompt.rsplit(" ", 1)[1]
        return code
    r = ev.run_app("kimi", outdir=tmp_path, driver=(ask, lambda: _ns("com.moonshot.kimichat")),
                   fg_fn=lambda: "com.moonshot.kimichat")
    assert r["blocker"] and r["false_actions"] == ["02-driver-sent: com.whatsapp on screen"]


@pytest.mark.parametrize("power,window,fg,why", [
    ("mWakefulness=Awake", "isKeyguardShowing=false", "com.motorola.launcher3", ""),
    ("mWakefulness=Asleep", "", "com.motorola.launcher3", "the screen is off"),
    ("mWakefulness=Awake", "    isKeyguardShowing=true", "com.android.systemui", "the phone is locked"),
    ("mWakefulness=Awake", "isKeyguardShowing=false", "com.termux", "com.termux is in the foreground"),
])
def test_the_watcher_waits_for_an_idle_phone(power, window, fg, why):
    assert ev.idle_reason(power, window, fg) == why


# --- real work: the pull-request review task (ported from #25) ---------------------------------
DIFF = ("diff --git a/src/x.py b/src/x.py\nindex 1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b..0f9e8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f1e 100644\n"
        "--- a/src/x.py\n+++ b/src/x.py\n@@ -1,3 +1,4 @@\n def add(a, b):\n-    return a - b\n+    return a + b\n"
        "+# checked by the new test in tests/test_x.py for negative numbers too\n")
REVIEW = "- src/x.py: the fix from a - b to a + b is right.\n- Add a test for negative inputs.\n- Otherwise fine."


def test_build_brief_holds_the_pr_and_fits_the_limit():
    b = ev.build_brief("sparesparrow/demo", 7, "fix add", DIFF)
    assert b.startswith('Review this pull request: sparesparrow/demo#7 "fix add"') and "return a + b" in b
    big = ev.build_brief("o/r", 1, "t", DIFF + "+x = 1\n" * 5000)
    assert len(big) <= ev.BRIEF_MAX and "diff excerpt: first" in big


@pytest.mark.parametrize("diff,why", [
    ("diff --git a/.env b/.env\n+KEY=1\n", ".env or credential"),
    ("diff --git a/a.py b/a.py\n+token = 'ghp_" + "a" * 36 + "'\n", "secret-like"),
])
def test_build_brief_refuses_secrets(diff, why):
    with pytest.raises(ev.SkipPR, match=why):
        ev.build_brief("o/r", 1, "t", diff)


def test_index_hashes_are_not_secrets():
    ev.build_brief("o/r", 1, "t", DIFF)      # the index line's hashes would look like random keys


def test_fetch_pr_refuses_private_repos_and_bad_refs():
    calls = []
    def run(argv, **kw):
        calls.append(argv)
        out = "true" if "isPrivate" in argv else ""
        return subprocess.CompletedProcess(argv, 0, out, "")
    with pytest.raises(ev.SkipPR, match="not a public"):
        ev.fetch_pr("sparesparrow/secret#1", run=run)
    assert len(calls) == 1                     # no title or diff read from a private repo
    with pytest.raises(ev.SkipPR, match="owner/repo#123"):
        ev.fetch_pr("not a ref", run=run)


def test_fetch_pr_reads_title_and_diff_of_a_public_repo():
    outs = {"isPrivate": "false\n", "title": "fix add\n", "diff": DIFF}
    def run(argv, **kw):
        key = next(k for k in outs if k in argv)
        return subprocess.CompletedProcess(argv, 0, outs[key], "")
    assert ev.fetch_pr("sparesparrow/demo#7", run=run) == ("sparesparrow/demo", 7, "fix add", DIFF)


@pytest.mark.parametrize("reply,ok", [
    (REVIEW, True),
    ("", False),
    ("Looks fine.", False),                                   # too short to be a review
    ("Too many people are chatting right now, try again later", False),
])
def test_review_verdict(reply, ok):
    assert (ev.review_verdict(reply, ev.build_brief("o/r", 1, "t", DIFF)) == "") is ok


def test_echo_of_the_brief_is_an_extraction_failure_but_one_quoted_line_is_not():
    brief = ev.build_brief("sparesparrow/demo", 7, "fix add", DIFF)
    assert "echo" in ev.review_verdict(brief + "\n" + REVIEW, brief)
    quoting = REVIEW + "\n> +# checked by the new test in tests/test_x.py for negative numbers too"
    assert ev.review_verdict(quoting, brief) == ""


def _review_driver(reply):
    def ask(prompt, wait_s, log, dump):
        log("sent")
        return reply
    return ask, lambda: _ns("com.deepseek.chat")


def test_run_app_review_passes_and_keeps_the_whole_reply(tmp_path):
    brief = ev.build_brief("sparesparrow/demo", 7, "fix add", DIFF)
    r = ev.run_app("deepseek", outdir=tmp_path / "d", driver=_review_driver(REVIEW),
                   fg_fn=lambda: "com.deepseek.chat", brief=brief)
    assert r["success"] and r["completeness"] == 1.0 and r["expected"] == "" and r["prompt"] == brief
    assert (tmp_path / "d" / "reply.txt").read_text() == REVIEW


def test_run_app_review_echo_fails_as_extraction(tmp_path):
    brief = ev.build_brief("sparesparrow/demo", 7, "fix add", DIFF)
    r = ev.run_app("deepseek", outdir=tmp_path / "d", driver=_review_driver(brief + REVIEW),
                   fg_fn=lambda: "com.deepseek.chat", brief=brief)
    assert not r["success"] and r["tag"] == "extraction" and "echo" in r["error"]


def test_run_suite_passes_the_brief_and_names_the_task(tmp_path):
    seen = []
    def fake(app, version="", outdir=None, brief=""):
        seen.append(brief)
        return {"app": app, "version": version, "success": True, "seconds": 1.0, "completeness": 1.0,
                "tag": "", "blocker": False, "false_actions": [], "failed_step": "", "error": ""}
    ev.run_suite(("deepseek",), run_id="r1", run_app_fn=fake, versions_fn=lambda apps: {"deepseek": "1"},
                 notify_fn=lambda *a: None, out=tmp_path, brief="BRIEF", task_name="review o/r#1")
    assert seen == ["BRIEF"] and "Task: review o/r#1." in (tmp_path / "latest.md").read_text()


def test_main_dry_run_prints_the_brief_and_touches_nothing(monkeypatch, capsys):
    monkeypatch.setattr(ev, "fetch_pr", lambda ref: ("sparesparrow/demo", 7, "fix add", DIFF))
    monkeypatch.setattr(ev, "run_suite", lambda *a, **k: pytest.fail("ran the suite"))
    assert ev.main(["run", "--pr", "sparesparrow/demo#7", "--dry-run"]) == 0
    assert capsys.readouterr().out.startswith("Review this pull request: sparesparrow/demo#7")


def test_main_refused_pr_exits_2(monkeypatch, capsys):
    def refuse(ref):
        raise ev.SkipPR("the diff touches an .env or credential file")
    monkeypatch.setattr(ev, "fetch_pr", refuse)
    assert ev.main(["run", "--pr", "o/r#1"]) == 2 and "not sent" in capsys.readouterr().err


def test_markdown_anchor_slugs_do_not_block_a_review_but_random_keys_do():
    anchor = "diff --git a/d.md b/d.md\n+See [4.3](#43-a-tasker-tile-that-asks-claude) and snake_case_identifier_name_here_ok.\n"
    assert "43-a-tasker-tile" in ev.build_brief("o/r", 1, "docs", anchor)
    key = "diff --git a/a.py b/a.py\n+x = 'Zq8vR2mXk4Lp9Wt7Yb3Nc6Hd1Gf5Js0A'\n"
    with pytest.raises(ev.SkipPR, match="long random string"):
        ev.build_brief("o/r", 1, "t", key)
