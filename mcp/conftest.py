import pytest


@pytest.fixture(autouse=True)
def _private_phase_file(tmp_path, monkeypatch):
    """Turn stages (state/phase) written during tests go to tmp, never the live state dir."""
    monkeypatch.setenv("VA_PHASE_FILE", str(tmp_path / "phase"))


@pytest.fixture(autouse=True)
def _phone_unlocked(request, monkeypatch):
    """Driver tests stub droid with recorded screens; the lock check (gemini.lock_reason) would
    add a dumpsys call they don't expect. Tests marked `lockcheck` keep the real one."""
    if request.node.get_closest_marker("lockcheck"):
        return
    try:
        import gemini
    except Exception:
        return
    monkeypatch.setattr(gemini, "lock_reason", lambda state=None: "")
    monkeypatch.setattr(gemini, "nav_bar", lambda: None)     # no dumpsys call in recorded-screen tests


def pytest_configure(config):
    config.addinivalue_line("markers", "lockcheck: keep the real gemini.lock_reason in this test")


@pytest.fixture(autouse=True)
def _pinned_root_setting(monkeypatch):
    """Tests never ask a real phone whether it is rooted (`adb shell command -v su`) or read the real
    ~/.config/android-assistant/config.env: the setting is pinned. test_mode.py clears it on purpose."""
    monkeypatch.setenv("ASSISTANT_ROOT", "yes")
    try:
        import mode
        mode._cache.clear()
        mode._unknown.clear()
    except ImportError:
        pass
