#!/bin/bash
# Run a Claude Code agent from ~/.claude/agents headless, prompt on stdin, and post the result
# as a phone notification. Entry point for Tasker (via termux/claude-agent) and for the shell.
#
#   echo "question +Deep Research" | run-agent.sh gemini [tasker|join]
# Origin join (a Join push): the notification is also sent back through Join (join-reply.py).
#   run-agent.sh --ssh        forced command of the PRoot sshd: agent from $SSH_ORIGINAL_COMMAND
#
# Phone-driving agents share one screen, so runs are serialized with a lock.
set -uo pipefail
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
AGENTS_DIR=${AGENTS_DIR:-$HERE}
STATE=${ASSISTANT_STATE:-/root/phone/state}
LOG=${AGENT_LOG:-/root/phone/logs/agents.log}
PROMPT_MAX=8000
# Spend cap per run (client-side estimate, counts subagents); a runaway loop stops here.
MAX_USD=${AGENT_MAX_USD:-2.00}
CLAUDE_BIN=${CLAUDE_BIN:-claude}
ADB_BIN=${ADB_BIN:-adb}
JOIN_REPLY=${JOIN_REPLY:-$HERE/join-reply.py}
# Only the two servers agents use (agents/mcp.json): with every user MCP server starting at once
# (most of them claude.ai connectors) android-assistant missed the 30 s connect limit and the
# agent ran without phone tools. MCP_TIMEOUT gives slow starts on the phone more room.
export MCP_TIMEOUT=${MCP_TIMEOUT:-90000}
export PATH="/root/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH" HOME=/root

if [ "${1:-}" = --ssh ]; then
  read -r agent origin _ <<<"${SSH_ORIGINAL_COMMAND:-}"
else
  agent=${1:-}; origin=${2:-shell}
fi
case $agent in ''|*[!a-z0-9-]*) echo "usage: run-agent.sh <agent> [origin] < prompt" >&2; exit 2 ;; esac
[ -f "$AGENTS_DIR/$agent.md" ] || { echo "no agent '$agent' in $AGENTS_DIR" >&2; exit 2; }
case $origin in tasker|join|shell|ssh) ;; *) origin=ssh ;; esac

mkdir -p "$STATE" "$(dirname "$LOG")"
log() { printf '%s [%s/%s] %s\n' "$(date '+%F %T')" "$agent" "$origin" "$*" >>"$LOG"; }
notify() {  # title, text: phone notification over the adb loopback (as the MCP notify tool)
  local q t
  q=$(printf '%s' "${2:0:1000}" | sed "s/'/'\\\\''/g"); t=$(printf '%s' "${1:0:80}" | sed "s/'/'\\\\''/g")
  timeout 15 "$ADB_BIN" -s 127.0.0.1:5555 shell "cmd notification post -S bigtext -t '$t' claude-agent-$agent '$q'" >/dev/null 2>&1
  if [ "$origin" = join ]; then printf '%s' "$2" | timeout 30 "$JOIN_REPLY" "$1" >>"$LOG" 2>&1 || log "join reply failed rc=$?"; fi
}

prompt=$(head -c $((PROMPT_MAX + 1)) | tr -d '\r')
[ -n "${prompt//[[:space:]]/}" ] || { echo "empty prompt" >&2; exit 2; }
if [ ${#prompt} -gt $PROMPT_MAX ]; then
  log "refused: prompt longer than $PROMPT_MAX characters"
  # whoever pushed is elsewhere and saw "working...": tell them
  [ "$origin" != join ] || notify "Claude $agent" "not run: prompt longer than $PROMPT_MAX characters"
  echo "prompt longer than $PROMPT_MAX characters" >&2; exit 2
fi
if [ "$origin" = tasker ]; then
  prompt+=$'\n\n(Started from a Tasker task on the phone. Nobody can answer questions during this run; finish on your own and end with the report.)'
fi
if [ "$origin" = join ]; then
  prompt+=$'\n\n(Started by a Join push from another device. Nobody can answer questions during this run; finish on your own and end with a short report: it is sent back through Join.)'
fi

# ensure never runs su (mic down -> plain adb child + note in ensure.log); root is pa-restart at a tty
if [ "${AGENT_ENSURE:-1}" = 1 ]; then
  command -v phone-services >/dev/null 2>&1 && phone-services ensure >/dev/null 2>&1
  [ -x /root/phone/phone-services ] && /root/phone/phone-services ensure >/dev/null 2>&1
fi

exec 9>"$STATE/agent.lock"
flock -w 600 9 || { log "busy: another agent kept the phone for 10 min"; notify "Claude $agent" "busy: another agent is using the phone"; exit 75; }
# child agents must not take the lock again (they would wait on this runner)
export PHONE_SCREEN_LOCK=held
log "start (${#prompt} chars)"
start=$(date +%s)
# The agent comes inline from agents/<name>.md: --setting-sources project,local skips the user's
# hooks, plugins and ~/.claude/agents (tens of seconds of startup on the phone), so the runner
# allows exactly the tools the agent's frontmatter lists.
def=$(python3 -I "$HERE/agent-def.py" "$AGENTS_DIR/$agent.md" "$agent" json) &&
  mapfile -t tools < <(python3 -I "$HERE/agent-def.py" "$AGENTS_DIR/$agent.md" "$agent" tools) ||
  { log "bad agent file"; echo "agents/$agent.md has no valid frontmatter" >&2; exit 2; }
out=$(cd "${AGENT_CWD:-/root}" && timeout 1800 "$CLAUDE_BIN" --agents "$def" --agent "$agent" -p "$prompt" \
  --setting-sources project,local --strict-mcp-config --mcp-config "$HERE/mcp.json" \
  --permission-mode dontAsk --max-budget-usd "$MAX_USD" --allowedTools "${tools[@]}" \
  </dev/null 2>>"$LOG"); rc=$?
log "end rc=$rc $(( $(date +%s) - start ))s"
[ $rc -eq 0 ] && [ -n "$out" ] || out="agent $agent failed (rc=$rc); see $LOG"
[ "$origin" = shell ] || notify "Claude $agent" "$out"
printf '%s\n' "$out"
exit $rc
