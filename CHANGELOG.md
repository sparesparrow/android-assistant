# Changelog

All notable changes to android-assistant. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/). A release is cut by pushing a tag `vX.Y.Z` that matches
`VERSION`; `.github/workflows/release.yml` runs CI and publishes the GitHub release with the source
tarball, the two skill bundles and `SHA256SUMS`.

## [Unreleased]

### Fixed
- `headset-link --usb`: the page does both steps with one button, and starts by itself for a headset
  Chrome already allowed.
- `droid open` (the `open` tool) no longer passes a target such as `a:;command` unquoted to the
  device shell, and `tel:` and `geo:` links now open instead of being treated as package names.
- `phone-services` honours `DROID_SERIAL`: it probes and connects to that address instead of always
  `127.0.0.1:5555`, so an unrooted phone on Wireless debugging is no longer reported as down.
- The Tasker export in `notebook_export.py` honours `DROID_SERIAL` too.
- The `android-assistant` skill and the `phone` agent no longer say the phone is rooted; they point to the actual state.

### Changed
- The `android-control` skill and `phone/README.md` describe the unrooted adb steps first, and no
  longer name a setup script that is not part of this repository.

### Added
- Task "Join Remote Control": a Join push `rc:=:start` starts Claude Code Remote Control on the phone
  (`phone/remote-control.sh`, `docs/join-agent.md`).
- Termux:Widget shortcut `Remote-control`: one tap starts `claude remote-control` in
  `/root/android-assistant`.
- `install.sh --map3d` installs [map3d](https://github.com/sparesparrow/map3d) next to android-assistant, with
  its headset server on port 8793 so it no longer collides with `mcp/remote.py` on 8791.
- Skill `adb-restore`: get the adb link on port 5555 back, rooted or not.
- Tasker project "Claude Join": a Join push `agent:=:<name>:=:<prompt>` starts that phone agent
  (`phone/tasker/import-claude-join.sh`, `docs/join-agent.md`).
- The answer to a Join push can come back through Join: `phone/set-join-reply.sh` stores your Join API key
  and the device to answer to (`agents/join-reply.py`). Without them the answer stays on the phone.
- Pico headset as a second device: `mcp/headset.py` (MCP server `android-assistant-pico`),
  `phone/headset/headset-link` to find it on the hotspot, and a WebUSB page that turns on
  `adb tcpip 5555` over the cable from an unrooted phone. `droid` has `DROID_REMOTE=1` for it.
- `phone/headset/headset-open URL`: relinks the headset and opens a web page on it, for scripts.
- Skill `pico-headset`, and a plugin marketplace (`.claude-plugin/`) with the plugin `pico-headset`: that
  skill plus the MCP server.
- `install.sh`: one-shot installer for a fresh Termux. Updates Termux, installs dependencies and
  `proot-distro` Debian, then in the PRoot installs apt packages and Claude Code, clones
  android-assistant and vrassist, builds the MCP venv, registers the MCP server and skills, and runs
  `setup-termux.sh`, `phone-services ssh-key`, `agents/install.sh` and `phone-services ensure`.
  Idempotent, no prompts, `--dry-run`, `--root yes|no|auto`, `--ref`.

## [0.3.0] - 2026-12-03

The phone event bus and what grew around it: Android's own TTS by default, a rooted/unrooted setting,
helper subagents, and a broker whose log can no longer fill the disk.

### Added
- `AGENTS.md` holds the repo instructions for any coding agent, including when to use which
  mcp-prompts prompt; `CLAUDE.md` imports it and adds the Claude Code setup.
- A project hook (`.claude/settings.json`, `scripts/hooks/retro-nudge.sh`): after `gh pr merge` or
  a live app eval it reminds the agent to run the `sdlc-retro` prompt.
- Phone event bus (mcp-prompts#140): a loopback-only broker on 127.0.0.1:1884 (`phone-services`
  starts it), `POST /event` on the voice trigger, and the Tasker project Event Bus
  (`phone/tasker/import-event-bus.sh`). See `docs/event-bus.md`.
- Four Haiku helper subagents in `.claude/agents/` (`aa-test-runner`, `aa-ci-watch`, `aa-doc-sync`,
  `aa-retro`); the advisor agents stop with "no phone tools" when their tools are missing.
- `agents/run-agent.sh` caps each run with `--max-budget-usd` (`AGENT_MAX_USD`, default 2.00).
- `phone/termux/setup-termux.sh`: idempotent setup of native Termux (preferences, Termux:Widget shortcuts,
  a Termux:Boot script, `~/android-assistant` and `~/debian-rootfs` links visible in Android's Files app).
  The README there explains why the Termux plugin apps must come from the same source as Termux.

### Changed
- The six AI-app advisor agents run on Haiku; the phone agent stays on Sonnet.
- The voice pipeline passes the time in the message instead of the system prompt, so the system
  prompt stays the same between turns and the prompt cache holds.
- Rooted or unrooted is a user setting, `ASSISTANT_ROOT=auto|yes|no` (`mcp/mode.py`, `phone/mode.sh`); root-only entry points refuse at once on an unrooted phone, and `phone_status` shows the mode.
- Text-to-speech defaults to Android's own engine (`VOICE_TTS=android`, free, through the Tasker task Claude Say); `VOICE_TTS=elevenlabs` keeps ElevenLabs first. `speak` says how to import the task when it is missing, and never falls back to ElevenLabs silently.
- `wait_event` and `event-pub.py` use the bus port (`BUS_HOST`/`BUS_PORT`), not the MIA broker.

### Fixed
- The event-bus broker also runs under a kernel file-size cap (`ulimit -f`, `BUS_FSIZE_KB`, default 10 MB), so
  a broker orphaned when PRoot dies is killed at the cap even when no `ensure` is alive to run `bus_guard`.
- With `ASSISTANT_ROOT=auto`, an adb outage is no longer reported as "this phone is set to unrooted": the
  message says adb is unreachable (and the answer is not remembered), or that no su binary was found, and
  `setup-boot.sh` run without root says to run it as root.
- The test suite pins `ASSISTANT_ROOT`, so `phone_status` tests never ask a real phone.
- The event-bus broker's log can no longer fill the disk: a broker whose `epoll_wait` fails under PRoot
  spun and logged 142 GB. `phone-services ensure` now stops it once `logs/mosquitto-bus.log` passes 5 MB,
  keeps the head and tail in `mosquitto-bus.log.tripped`, and holds the broker back for 10 minutes.
- ChatGPT: wait out Android's clipboard preview before pasting the copied answer (#26, #45).
- Drivers never tap the system navigation bar; they fling when a jump button sits under it (#46).

## [0.2.0] - 2026-12-01

Closes every open android-assistant issue except the ChatGPT driver recalibration (#26), and the
security backlog mcp-prompts#143.

### Added
- `tasker-edit.py collisions`: other enabled profiles on the assistant gesture (Event 201); the
  import scripts report them (#4).
- Claude Panel: a picked template decides the route without the 30–95 s router call; jobs record
  `route_by` (#5).
- `docs/security.md`: the decisions for mcp-prompts#143; `mcp/test_injection.py`; Dependabot for
  the MCP SDK and the voice dependencies.
- Live app-agent eval: `app-eval.sh run --pr OWNER/REPO#N` gives every app real work, a review of a
  public pull request; private repos, credential files and secret-like strings are refused before
  anything is sent, and each whole reply is kept for the caller to post (#42, supersedes #25).

### Changed
- The ElevenLabs key lives in `~/.config/android-assistant/env` (0600); the old mia `.env.local`
  still works with a warning (#2).
- The voice turn's mcp-prompts runs with `--profile android-automation,voice-home --read-only` (#3).
- Screen dumps (`screen`, `act`, `scroll`, `open`) start with a line saying their text is untrusted data.
- The voice scripts pick their Python with `voice/pyenv.sh` (`VA_PYTHON`) instead of a hard-coded
  mia virtualenv; `VA_CLAUDE_CWD` sets where `claude -p` starts.

### Fixed
- Voice latency times are clamped at 0 when the wall clock steps back.
- The AI-app drivers name a locked phone or a dark screen instead of a misleading UI error, refuse
  to start on one, and the eval tags it as environment (#41).

## [0.1.0] - 2026-12-01

The first release since the project left cliphist-android (`assistant/`) for its own repository.

### Added
- **MCP server `android-assistant`** (`mcp/server.py`), 20 tools: `phone_status`, `screen`, `act`,
  `scroll`, `open`, `notify`, `run_tasker_task`, `mqtt_publish`, `wait_event`, `speak`, `listen`,
  `phone_command`, `ask_gemini`, `gemini_reply`, `ask_ai`, `ai_reply`, `notebook_ask`,
  `notebook_add_source`, `notebook_studio`, `notebook_read`. Sending, Tasker and MQTT writes
  outside the light topics need a confirmation token.
- **AI-app drivers** for Gemini, Gemini Notebooks (NotebookLM), DeepSeek, Kimi, Grok, ChatGPT and
  Perplexity, tested offline against recorded UI dumps in `mcp/fixtures/`.
- **Claude Code agents** `phone`, `gemini`, `deepseek`, `kimi`, `grok`, `chatgpt`, `perplexity`,
  with `run-agent.sh` (one-screen lock) and Tasker "Agent <name>" tasks over a forced-command sshd.
- **Voice pipeline**: assistant gesture → Tasker → HTTP trigger → ElevenLabs STT → `claude -p` →
  ElevenLabs TTS, with fallbacks (Edge neural voices, Android TTS, espeak-ng, offline whisper) and
  a cooldown for remote engines that fail; clipboard history in voice turns once cliphist is set up.
- **Phone event bus**: `wait_event` and `phone/event-pub.py` on MQTT `phone/events/<kind>`
  (mcp-prompts#140).
- **Remote access**: `mcp/remote.py` serves `phone_status`, `screen` and `notify` over MCP
  Streamable HTTP on the tailnet, behind a bearer token and a Host allowlist (mcp-prompts#141).
- **Agent browser**: Chromium in the PRoot on the VNC desktop with its own profile, and an
  injection eval (mcp-prompts#144).
- **Live app-agent eval** (`agents/app-eval.sh`, `mcp/app_eval.py`) that re-runs the drivers after
  app updates (mcp-prompts#142).
- **Claude Panel** Tasker scene and router that turns a spoken request into a Claude Code job.
- `scripts/register-cliphist-mcp.sh` registers the cliphist MCP server for normal sessions.
- CI on every push and pull request: ruff (syntax and pyflakes), `bash -n` on every shell script,
  a skill and agent consistency check (`scripts/check-skills.py`), and the offline test suite.
- Release workflow and `scripts/build-release.sh`; MIT license.

### Changed
- The `android-assistant` skill: description cut to the 1024-character Agent Skills limit, paths
  point at `/root/android-assistant/` instead of the old `assistant/` location, it covers all seven
  agents, the event bus, agent browser, remote access and app eval, and says when to use
  `android-control` instead.
- The `android-control` skill is the low-level fallback; its stale Tasker advice
  (`claude-task.sh`, tasker-mcp, Android-MCP) is replaced by the tools this repo ships.

### Fixed
- `droid type` and `act(type)` type diacritics and emoji without Termux:API (#1).
- Advisor agents read replies with `scroll`, never `act`; drivers never tap an answer's Share
  button as the share consent; notebook waits until the answer stops generating.
- No `su` in agent paths; `tasker-edit.py` root writes need a typed yes.
- Redaction covers more token formats before exports reach the notebook.
- MQTT direct publishing only for the contract's four light topics.

[Unreleased]: https://github.com/sparesparrow/android-assistant/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/sparesparrow/android-assistant/releases/tag/v0.2.0
[0.1.0]: https://github.com/sparesparrow/android-assistant/releases/tag/v0.1.0
