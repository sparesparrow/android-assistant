# CLAUDE.md

@AGENTS.md

## Claude Code setup

- **Skills:** link both into `~/.claude/skills` (README › Install):
  `ln -sfn /root/android-assistant/skill/android-assistant ~/.claude/skills/android-assistant` and the same for `android-control`. Use `android-assistant` for phone tasks; `android-control` only when its tools do not cover a step.
- **Agents:** `agents/install.sh` links the seven agents into `~/.claude/agents`. The six AI-app advisors run on Haiku, the phone agent (it taps and types for the user) on Sonnet. `agents/run-agent.sh` caps each run at `AGENT_MAX_USD` (default 2.00).
- **Hook:** `.claude/settings.json` registers `scripts/hooks/retro-nudge.sh` (PostToolUse, Bash). After `gh pr merge` or a live app eval it reminds you to run `sdlc-retro` (AGENTS.md › Prompts and the self-improvement loop). Do not remove it to save a step.
- **Cost:** keep system prompts stable between turns (no clock or per-turn data in `--append-system-prompt`; put it in the message) so the prompt cache holds. `voice/assistant.sh` does this.
