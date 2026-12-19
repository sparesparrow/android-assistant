# Roadmap

For the owner and coding agents. Written 2026-12-19 against version 0.3.0. **Assume the phone is unrooted:** no `su` was found on it on that date.

Work top to bottom. Each item is one change, with the check that closes it.

## 1. Get the unrooted phone working

| # | Who | Task | Done when |
|---|---|---|---|
| 1.1 | owner | Pair over Wireless debugging (`adb pair`), connect, then `adb tcpip 5555`. Repeat after each reboot. | `phone-services status` shows `adb : OK`; `phone-services ensure` brings up mic, voice trigger and bus |
| 1.2 | agent | `phone-services` honours `DROID_SERIAL` (changed 2026-12-19). Left: `mcp/notebook_export.py` still fixes `127.0.0.1:5555`. | It reads `DROID_SERIAL`, with a test |
| 1.3 | agent | `skill/android-control/SKILL.md` leads with the Magisk boot script and names `~/droid/setup-root.sh`, which is not on the phone. Lead with the unrooted steps. | `python3 scripts/check-skills.py` passes; no reference to the missing script |
| 1.4 | agent | Document the after-reboot routine (1.1) in `phone/README.md`, including that port 5555 is then reachable from the Wi-Fi network by authorised keys. | The steps work from a fresh reboot |

## 2. Check what should already work without root

README says these need no root. None was tried on this phone since root was lost.

| # | Task | Done when |
|---|---|---|
| 2.1 | Mic server as a plain adb child | `phone-services test-mic 3` shows speech levels |
| 2.2 | Voice turn | `voice/assistant.sh --text "..."` returns a reply; one spoken turn works from the gesture |
| 2.3 | Czech text input through the share-sheet fallback in `droid` | `droid type "Příliš žluťoučký kůň"` puts the exact text in a field |
| 2.4 | Tasker: agent tasks and Claude Listen | Each runs once. Check by hand that no other profile uses Event 201 (Assistance Request): without root the Tasker config cannot be read by script |
| 2.5 | AI-app drivers | `agents/app-eval.sh run` passes, or each failure has a tag |

## 3. Improvements

| # | Task | Done when |
|---|---|---|
| 3.1 | Send heavy code work to a Linux machine over Tailscale (no sign of this in `router/` or `voice/route.py`). Needs a decision first: which machine. | A `/dispatch` task opens a draft PR from that machine, with the same blocked-path rules |
| 3.2 | Ask Gemini for a second opinion through its API instead of the app UI. Needs a decision first: an API key and its cost. | A question with no tool mode returns without bringing the app to the foreground |
| 3.3 | Confirm clipboard secret filtering end to end (`SecretRedactor` in cliphist-android; setup is optional, `voice/README.md`) | A test one-time code on the clipboard never reaches the voice turn |

## Not planned here

- Changes to `mia` (MQTT authentication and ACLs, secrets): a separate repository, not inspected.
- Anything that needs root, including `tasker-edit.py` and boot-time services.

## How to verify a change

`cd mcp && .venv/bin/python -m pytest -q`, `python3 scripts/check-skills.py`, `scripts/check-shell.sh`. Tests never reach a real phone. Live phone work holds `flock /root/phone/state/agent.lock`.

## Source

Based on a research report on Android natural-language automation that describes the older `cliphist-android/assistant/` layout and a rooted phone. Its `android-phone` prompt profile and separate ElevenLabs key file already exist, so they are not listed.
