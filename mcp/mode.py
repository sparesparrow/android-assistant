"""Rooted or unrooted: the user's setting ASSISTANT_ROOT=auto|yes|no.

Read from the environment first, then ~/.config/android-assistant/config.env (KEY=VALUE lines).
`auto` (the default) asks the phone whether a `su` binary exists (`command -v su`). It never runs
su: that would pop a Magisk prompt from a headless caller (mcp-prompts#143). The answer is cached
per process. Root-only features call require_root(feature) first and fail with a message that
names the setting. phone/mode.sh is the same thing for shell scripts.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

KEY = "ASSISTANT_ROOT"
CONFIG_HINT = "~/.config/android-assistant/config.env"
_cache: dict[str, bool] = {}
_unknown: list[bool] = []   # [True] when the last auto check could not reach adb


class RootRequired(RuntimeError):
    pass


def _config_file() -> Path:
    return Path(os.environ.get("ASSISTANT_CONFIG") or Path.home() / ".config" / "android-assistant" / "config.env")


def setting() -> str:
    """The configured value: yes, no or auto (anything else counts as auto)."""
    v = os.environ.get(KEY)
    if v is None:
        try:
            for line in _config_file().read_text().splitlines():
                k, _, val = line.partition("=")
                if k.strip() == KEY:
                    v = val.strip().strip("\"'")
        except OSError:
            pass
    v = (v or "auto").strip().lower()
    return v if v in ("yes", "no") else "auto"


def _serial() -> str:
    return os.environ.get("DROID_SERIAL", "127.0.0.1:5555")


def _probe() -> bool | None:
    """True: a su binary exists. False: none. None: adb could not answer (offline, no device, timeout)."""
    try:
        p = subprocess.run(["adb", "-s", _serial(), "shell", "command -v su"], capture_output=True, text=True,
                           timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode == 0 and "/su" in p.stdout:
        return True
    if re.search(r"^(error|adb): |no devices|device .*(offline|not found|unauthorized)", p.stderr + p.stdout,
                 re.I | re.M):
        return None
    return False


def root_mode() -> bool:
    s = setting()
    if s != "auto":
        return s == "yes"
    if "auto" not in _cache:
        r = _probe()
        _unknown.clear()
        if r is None:           # an adb outage is not an answer: do not remember it
            _unknown.append(True)
            return False
        _cache["auto"] = r
    return _cache["auto"]


def describe() -> str:
    """For phone_status: `yes`, `no`, `auto→yes`, `auto→no` or `auto→unknown (adb unreachable)`."""
    s = setting()
    if s != "auto":
        return s
    r = root_mode()
    return "auto→unknown (adb unreachable)" if _unknown else f"auto→{'yes' if r else 'no'}"


def message(feature: str) -> str:
    if setting() == "no":
        return f"{feature} needs root; this phone is set to unrooted (ASSISTANT_ROOT=no in {CONFIG_HINT})"
    if _unknown:
        return (f"{feature} needs root; cannot tell whether this phone is rooted because adb is unreachable "
                f"on {_serial()} (ASSISTANT_ROOT=yes or no in {CONFIG_HINT} skips the check)")
    return (f"{feature} needs root; no su binary was found on this phone (ASSISTANT_ROOT=auto; "
            f"ASSISTANT_ROOT=yes in {CONFIG_HINT} overrides the check)")


def require_root(feature: str) -> None:
    if not root_mode():
        raise RootRequired(message(feature))
