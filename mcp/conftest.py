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
