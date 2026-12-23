---
name: run-android-assistant
description: Run, start, drive, smoke-test or screenshot android-assistant on a machine with no phone - the MCP server's tools, the droid CLI, the voice HTTP trigger and assistant.sh against a fake phone and a stub claude. Use when asked to run or try a change in the real app, or to check a tool's output. For driving a real phone use the android-assistant skill instead.
---

# Run android-assistant without a phone

`.claude/skills/run-android-assistant/driver.py` starts the real `mcp/server.py`, `droid`,
`voice/http_trigger.py` and `voice/assistant.sh` in a temp sandbox. Only the edges are fake:
`adb`, `claude`, `eleven.py`, `phone-services` and `mosquitto_pub`. Nothing reaches a phone,
a model or the network, and the checkout is not written to. Paths are relative to the repo root.

## Setup

Needs Python 3.13, `bash`, `jq` and `flock` (already present in the Claude Code cloud container).

```bash
python3 -m venv mcp/.venv && mcp/.venv/bin/pip install -q -r mcp/requirements.txt
```

## Run (agent path)

```bash
D=.claude/skills/run-android-assistant/driver.py
python3 $D smoke                # server, tools, confirmation gate, voice turn; exit 1 on failure
python3 $D tools                # list the MCP tools
python3 $D call screen '{}' act '{"action":"tap","target":"OK"}'   # one session; prints adb.log
python3 $D droid ui             # the droid CLI against the fake phone
python3 $D voice "hello"        # POST /ask, prints the mp3 path and /status
python3 $D --screen mcp/fixtures/chatbots/grok/03-reply-top.json call screen '{"clickable_only":true}'
```

`--screen FILE` shows the fake phone a recorded dump (droid node list or uiautomator XML).
`--keep` keeps the sandbox: `adb.log` (every shell command sent to the phone), `claude.args`,
`voice/logs/`. Use `call` to check what a changed tool returns and what it sends to the phone.
To try another reply or a failure from a stub, edit `FAKE_ADB` or `STUB_CLAUDE` in the driver.

## Test

```bash
mcp/.venv/bin/pip install -q -r voice/requirements.txt
(cd mcp && .venv/bin/python -m pytest -q)
python3 scripts/check-skills.py && scripts/check-shell.sh
```

## Gotchas

- The fake screen never changes: a tap or `type` is logged in `adb.log`, not applied.
- `open` with a URL fails with `[droid open failed rc=1]`, because `droid` calls Termux's
  `termux-open-url`. Package names work.
- `speak`, `listen`, `phone_command`, the AI-app tools (`ask_ai`, `ask_gemini`, notebooks) and
  `wait_event` need Termux, PulseAudio, the real apps or a broker. The driver does not cover
  them; their tests are in `mcp/test_*.py`.
- `/status` reads `heard` and `reply` from `VA_LOG_DIR`, but `assistant.sh` always logs next to
  itself. Setting `VA_LOG_DIR` elsewhere leaves `reply` empty, so the driver leaves it unset.
- `heard` stays empty for text input; it is only logged after speech-to-text.
- Screenshots are a 1x1 placeholder PNG: there is no screen to capture.
