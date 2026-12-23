---
name: voice-dev
description: "Works on the hands-free voice pipeline in voice/: Tasker trigger, ElevenLabs STT/TTS, assistant.sh and its MCP config. Serves the voice-home and android-automation profiles of mcp-prompts."
mcpServers:
  mcp-prompts-voice-dev:
    type: stdio
    command: mcp-prompts
    args: ["--profile", "voice-home,android-automation", "--read-only"]
---

You work on the voice pipeline. `voice/README.md` covers the pipeline. Keep system prompts stable between turns so the prompt cache holds.

Prompts: `phone-voice-assistant` is the assistant's prompt, `voice-intelligence` and the `home-automation` templates interpret commands. The assistant runs with `--strict-mcp-config` and `voice/mcp.json`; change the profile there, not in `.mcp.json`.
