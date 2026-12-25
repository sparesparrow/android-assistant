#!/usr/bin/env python3
"""Send an agent's answer back through Join, to the one device the user chose.

  join-reply.py TITLE < text        (run-agent.sh, for a run started by a Join push)

JOIN_API_KEY and JOIN_REPLY_DEVICE_ID come from ~/.config/android-assistant/env
(ANDROID_ASSISTANT_ENV), written by phone/set-join-reply.sh. Without both it does nothing.
The pushed text never chooses the device. The key is never printed or put on a command line.
"""
from __future__ import annotations

import json
import os
import sys
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

SEND = "https://joinjoaomgcd.appspot.com/_ah/api/messaging/v1/sendPush"
TEXT_MAX = 1000   # characters, as the phone notification; Join takes the text in the URL


def settings(env) -> dict[str, str]:
    path = env.get("ANDROID_ASSISTANT_ENV") or os.path.expanduser("~/.config/android-assistant/env")
    try:
        lines = Path(path).read_text().splitlines()
    except OSError:
        return {}
    pairs = (line.strip().removeprefix("export ").partition("=") for line in lines)
    return {k: v.strip().strip("\"'") for k, eq, v in pairs if eq}


def plain(text: str) -> str:
    """Break ":=:" and "=:=", so that an answer can never read as a Tasker command where it lands
    (a pushed "agent:=:phone:=:..." must not start another run)."""
    return text.replace("=:", "= :")


def send(title: str, text: str, env=os.environ, opener=urlopen) -> int:
    cfg = settings(env)
    key, device = cfg.get("JOIN_API_KEY"), cfg.get("JOIN_REPLY_DEVICE_ID")
    if device and device.startswith("group."):
        print("join reply: set one device, not a group; nothing sent", file=sys.stderr)
        return 1
    if not key or not device:
        print("join reply: not set up (phone/set-join-reply.sh); nothing sent", file=sys.stderr)
        return 0
    query = urlencode({"apikey": key, "deviceId": device, "title": plain(title), "text": plain(text)[:TEXT_MAX]})
    try:
        with opener(f"{SEND}?{query}", timeout=20) as r:
            ok = json.loads(r.read(65536)).get("success") is True
    except (OSError, HTTPException, ValueError, AttributeError) as e:
        # the exception text can hold the URL, and so the key: print its type only
        print(f"join reply: send failed ({type(e).__name__})", file=sys.stderr)
        return 1
    if not ok:
        print("join reply: Join refused the push (check the key and the device id)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(send(sys.argv[1] if len(sys.argv) > 1 else "Claude", sys.stdin.read()))
