#!/bin/bash
# PostToolUse hook (Bash): after a PR merge or a live app eval, remind the agent to run the
# mcp-prompts `sdlc-retro` prompt and apply at most three concrete edits (AGENTS.md › Self-improvement).
# Silent for every other command. Reads the hook event JSON on stdin.
set -uo pipefail
cmd=$(jq -r '.tool_input.command // empty' 2>/dev/null) || exit 0
start='(^|&&|;|\|\|)[[:space:]]*'
if [[ $cmd =~ ${start}gh[[:space:]]+pr[[:space:]]+merge([[:space:]]|$) ]]; then
  ctx="A pull request was just merged (if the command succeeded). Before the next task, run the slice retro: mcp-prompts get_prompt sdlc-retro, then apply_template with slice (what the PR did), test_results (the suite and CI result), review_findings (review comments or 'none') and friction (where tools, tests or the phone got in the way this slice). Apply at most three of its edits that would have prevented a finding or a friction; if nothing is worth changing, say so in one line."
elif [[ $cmd =~ ${start}[^[:space:]]*app-eval\.sh([[:space:]]|$) || $cmd =~ ${start}[^[:space:]]*python[^[:space:]]*[[:space:]]+[^[:space:]]*app_eval\.py[[:space:]]+run ]]; then
  ctx="A live app eval just ran. Run the retro on its results: mcp-prompts get_prompt sdlc-retro, then apply_template with slice ('live app eval'), test_results (pass/fail per app and the failure tags), review_findings ('none' unless a reply was reviewed) and friction (environment failures, retries, slow steps). A driver failure gets a fixture and a test before any profile change (CLAUDE.md › When an app's UI changes)."
else
  exit 0
fi
jq -n --arg c "$ctx" '{hookSpecificOutput: {hookEventName: "PostToolUse", additionalContext: $c}}'
