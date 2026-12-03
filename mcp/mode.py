"""Rooted or unrooted: the user's setting ASSISTANT_ROOT=auto|yes|no.

Read from the environment first, then ~/.config/android-assistant/config.env (KEY=VALUE lines).
`auto` (the default) asks the phone whether a `su` binary exists (`command -v su`). It never runs
su: that would pop a Magisk prompt from a headless caller (mcp-prompts#143). The answer is cached
per process. Root-only features call require_root(feature) first and fail with a message that
names the setting. phone/mode.sh is the same thing for shell scripts.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

KEY = "ASSISTANT_ROOT"
CONFIG_HINT = "~/.config/android-assistant/config.env"
_cache: dict[str, bool] = {}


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


def _probe() -> bool:
    serial = os.environ.get("DROID_SERIAL", "127.0.0.1:5555")
    try:
        p = subprocess.run(["adb", "-s", serial, "shell", "command -v su"], capture_output=True, text=True,
                           timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return p.returncode == 0 and "/su" in p.stdout


def root_mode() -> bool:
    s = setting()
    if s != "auto":
        return s == "yes"
    if "auto" not in _cache:
        _cache["auto"] = _probe()
    return _cache["auto"]


def describe() -> str:
    """For phone_status: `yes`, `no` or `auto→yes` / `auto→no`."""
    s = setting()
    return s if s != "auto" else f"auto→{'yes' if root_mode() else 'no'}"


def message(feature: str) -> str:
    return f"{feature} needs root; this phone is set to unrooted (ASSISTANT_ROOT=no in {CONFIG_HINT})"


def require_root(feature: str) -> None:
    if not root_mode():
        raise RootRequired(message(feature))
