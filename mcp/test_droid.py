"""Offline tests for the android-control `droid` script: non-ASCII typing without Termux:API."""
import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

DROID = Path(__file__).resolve().parent.parent / "skill" / "android-control" / "scripts" / "droid"


@pytest.fixture
def d(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_loader("droid", importlib.machinery.SourceFileLoader("droid", str(DROID)))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "TERMUX_BIN", str(tmp_path))          # no termux-clipboard-set
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    return mod


def node(**kw):
    base = {"text": "", "desc": "", "id": "", "cls": "", "pkg": "app", "click": False, "edit": False}
    return {**base, **kw}


COPY = node(id="copy", pkg="com.android.intentresolver", click=True, x=970, y=1442)
FIELD_UP = node(id="input", edit=True, focused=True, x=540, y=760)       # keyboard shown
FIELD_DOWN = node(id="input", edit=True, x=540, y=1162)                  # keyboard dropped


def run_type(d, monkeypatch, screens, fg="app/.Main"):
    cmds = []
    monkeypatch.setattr(d, "sh", lambda c, *a, **k: cmds.append(c) or "")
    screens = iter(screens)
    monkeypatch.setattr(d, "dump_nodes", lambda: next(screens))
    monkeypatch.setattr(d, "foreground", lambda: fg if isinstance(fg, str) else fg.pop(0))
    d.cmd_type(["Příliš", "žluťoučký", "kůň"])
    return cmds


def test_non_ascii_without_termux_api_copies_via_share_sheet_and_refocuses(d, monkeypatch):
    cmds = run_type(d, monkeypatch, [[FIELD_UP], [COPY], [COPY], [FIELD_DOWN]])
    chooser = [c for c in cmds if "CHOOSER" in c]
    assert len(chooser) == 1 and "P%C5%99%C3%ADli%C5%A1%20" in chooser[0]
    assert "'" not in chooser[0].split("INTENT '")[1][:-1]                # text cannot break the quoting
    taps = [c for c in cmds if c.startswith("input tap")]
    assert taps == ["input tap 970 1442", "input tap 540 1162"]          # Copy, then the field where it is now
    assert cmds[-1] == "input keyevent 279"
    assert "input keyevent 4" not in cmds


def test_copy_is_tapped_only_once_it_stops_moving(d, monkeypatch):
    moving = dict(COPY, y=1700)
    cmds = run_type(d, monkeypatch, [[FIELD_UP], [moving], [COPY], [COPY], [FIELD_DOWN]])
    assert "input tap 970 1700" not in cmds and "input tap 970 1442" in cmds


def test_quick_share_is_backed_out_of_and_retried(d, monkeypatch):
    fg = ["com.google.android.gms/.nearby.sharing.main.MainActivity", "app/.Main"]
    cmds = run_type(d, monkeypatch, [[FIELD_UP], [COPY], [COPY], [COPY], [COPY], [FIELD_DOWN]], fg=fg)
    assert sum("CHOOSER" in c for c in cmds) == 2
    assert cmds.count("input keyevent 4") == 1


def test_never_taps_anything_but_copy(d, monkeypatch):
    person = node(id="item", pkg="com.android.intentresolver", click=True, x=108, y=1858)
    monkeypatch.setattr(d.time, "time", iter(range(0, 1000, 5)).__next__)  # each read: 5 s later
    with pytest.raises(SystemExit, match="share sheet"):
        run_type(d, monkeypatch, [[FIELD_UP]] + [[person]] * 20)


def test_refind_field_does_not_guess_between_several(d):
    a, b = node(edit=True, x=1, y=1), node(edit=True, x=2, y=2)
    assert d.refind_field(node(edit=True), [a, b]) is None
    assert d.refind_field(node(edit=True, id="x"), [dict(a, id="x"), b]) == dict(a, id="x")


def test_ascii_still_uses_input_text(d, monkeypatch):
    cmds = []
    monkeypatch.setattr(d, "sh", lambda c, *a, **k: cmds.append(c) or "")
    d.cmd_type(["it's", "fine"])
    assert cmds == ["input text 'it'\\''s%sfine'"]


# ---------- DROID_REMOTE: another device over adb (a Pico headset), not the phone we run on ----------
DUMPS = {
    "dumpsys input": "  FocusedDisplayId: 23\n  FocusedApplications:\n    displayId=23, name='x'\n",
    "dumpsys display": 'mBaseDisplayInfo=DisplayInfo{"NS_APP[a]", displayId 23, displayGroupId 0, real 2400 x 1430, largest\n'
                       'mBaseDisplayInfo=DisplayInfo{"b", displayId 2, real 10 x 20, largest\n',
    "dumpsys window": "  mCurrentFocus=null  mFocusedApp=ActivityRecord{d9 u0 com.picovr.settings/.UnityActivity t210}\n"
                      "  mCurrentFocus=Window{f5 u0 com.pico.browser.overseas/com.pico.browser.WebappActivity}\n",
}


@pytest.fixture
def remote(d, monkeypatch, tmp_path):
    cmds = []
    monkeypatch.setattr(d, "OUT", str(tmp_path))
    (tmp_path / "last_display").write_text("23")

    def sh(c, *a, **k):
        cmds.append(c)
        return next((out for key, out in DUMPS.items() if c.startswith(key)), "")
    monkeypatch.setattr(d, "REMOTE", True)
    monkeypatch.setattr(d, "sh", sh)
    monkeypatch.setattr(d, "run", lambda *a, **k: pytest.fail("ran a command on the phone itself"))
    return d, cmds


def test_remote_input_goes_to_the_focused_display(remote):
    d, cmds = remote
    d.cmd_tap(["60", "40"])
    d.cmd_key(["back"])
    d.cmd_type(["it's", "ok"])
    assert [c for c in cmds if c.startswith("input")] == [
        "input -d 23 tap 60 40", "input -d 23 keyevent 4", "input -d 23 text 'it'\\''s%sok'"]


def test_remote_tap_stays_in_the_window_that_was_read(remote, tmp_path):
    d, cmds = remote
    (tmp_path / "last_display").write_text("30")          # read there, then the wearer focused 23
    d.cmd_tap(["60", "40"])
    d.cmd_longtap(["60", "40"])
    assert cmds == ["input -d 30 tap 60 40", "input -d 30 swipe 60 40 60 40 800"]


def test_remote_text_and_keys_are_refused_when_the_wearer_changed_window(remote, tmp_path):
    d, cmds = remote
    (tmp_path / "last_display").write_text("30")
    for step in (lambda: d.cmd_type(["hello"]), lambda: d.cmd_key(["enter"])):
        with pytest.raises(SystemExit, match="focus moved"):
            step()
    assert not [c for c in cmds if c.startswith("input")]


def test_remote_swipe_stays_in_the_window_that_was_read(remote, tmp_path):
    d, cmds = remote
    (tmp_path / "last_display").write_text("2")
    d.cmd_swipe(["up"])
    assert cmds[-1] == "input -d 2 swipe 5 14 5 6 300"


def test_remote_tap_needs_a_read_first(remote, tmp_path):
    (tmp_path / "last_display").unlink()
    with pytest.raises(SystemExit, match="read the screen first"):
        remote[0].cmd_tap(["60", "40"])


def test_remote_swipe_is_scaled_to_the_window(remote):
    d, cmds = remote
    d.cmd_swipe(["up"])
    assert cmds[-1] == "input -d 23 swipe 1200 1001 1200 429 300"


def test_remote_foreground_is_the_window_with_focus(remote):
    assert remote[0].foreground() == "com.pico.browser.overseas/com.pico.browser.WebappActivity"


def test_remote_opens_urls_on_the_device_and_quotes_them(remote):
    d, cmds = remote
    d.cmd_open(["https://example.com/?a=1&b='x'"])
    assert cmds == ["am start -a android.intent.action.VIEW -d 'https://example.com/?a=1&b='\\''x'\\'''"]


def test_remote_refuses_non_ascii_instead_of_using_the_phone_clipboard(remote):
    with pytest.raises(SystemExit, match="non-ASCII"):
        remote[0].cmd_type(["kůň"])


def test_remote_never_falls_back_to_a_backend_on_the_phone(d, monkeypatch):
    monkeypatch.setattr(d, "REMOTE", True)
    monkeypatch.setattr(d, "PROBES", {"adb": lambda: None, "root": lambda: pytest.fail("root"), "rish": lambda: pytest.fail("rish")})
    with pytest.raises(SystemExit, match="no shell backend"):
        d.sh_prefix()


def test_local_input_has_no_display_argument(d, monkeypatch):
    cmds = []
    monkeypatch.setattr(d, "sh", lambda c, *a, **k: cmds.append(c) or "")
    d.cmd_tap(["1", "2"])
    d.cmd_swipe(["up"])
    assert cmds == ["input tap 1 2", "input swipe 540 1600 540 600 300"]


@pytest.mark.parametrize("target", ["a:;reboot${IFS};#", "tel:+420123456789", "geo:0,0?q=x", "com.x;reboot"])
def test_open_never_hands_the_shell_an_unquoted_target(d, monkeypatch, target):
    cmds = []
    monkeypatch.setattr(d, "sh_prefix", lambda: ("adb", lambda c: cmds.append(c) or ["true"]))
    monkeypatch.setattr(d, "sh", lambda c, *a, **k: cmds.append(c) or "")
    d.cmd_open([target])
    (cmd,) = cmds
    assert d.quote(target) in cmd
    assert cmd.startswith("am start " if ":" in target else "monkey -p ")
