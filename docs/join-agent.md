# Task a phone agent through Join

A text pushed through [Join](https://joaoapps.com/join/) starts one of the agents in `agents/`.
The answer comes as a notification on the phone; nothing is sent back to the device that pushed.

```
Join push "agent:=:<name>:=:<prompt>" -> Tasker profile (Join received push) -> task "Join Agent"
  -> Termux ~/.termux/tasker/agent-<name> (prompt on stdin) -> agents/run-agent.sh -> notification
```

Names: `gemini`, `deepseek`, `kimi`, `grok`, `chatgpt`, `perplexity`, `phone`.
Example: `agent:=:gemini:=:What changed in Android 16? +Search`

## Set up

1. `agents/install.sh` installs the Termux `agent-<name>` scripts (skip if the "Agent <name>"
   tasks already work).
2. Give Tasker the permission to run Termux commands (Android settings, Apps, Tasker,
   Permissions).
3. `phone/tasker/import-claude-join.sh` imports the project **Claude Join**; tap YES in Tasker.
   It needs root. Without root, run `phone/tasker/build-claude-join.py ClaudeJoin.prj.xml`,
   `adb push` the file to the phone and open it in Tasker's importer.
4. In Tasker, inside project Claude Join, add the profile by hand: Event > Plugin > Join >
   received push, task = **Join Agent**. Set the text filter to `agent:=:*`.
5. Exclude Join and Tasker from battery optimisation.

## Check

Push `agent:=:gemini:=:What is the newest Pico 4 Ultra system update?` from another device. The
phone shows "Claude gemini: working…", then the answer as a notification.

If it shows `Join Agent: no agent:=: text`, your Join version puts the text in another variable.
Look it up in the event's variable list, add it to `FIELDS` in `phone/tasker/build-claude-join.py`
and import again. The variable names in `FIELDS` have not been verified on this phone.

## Start Remote Control through Join

`rc:=:start` pushed through Join starts `claude remote-control` in `/root/android-assistant`, so a
session on claude.ai or in the Claude app can work on the phone. It needs the phone online, not a
VPN or an open port. It runs until the phone restarts or the process is stopped.

```
Join push "rc:=:start" -> Tasker profile -> task "Join Remote Control"
  -> Termux ~/.termux/tasker/remote-control -> phone/remote-control.sh --headless
```

Set up once, with the phone in hand:

1. `git pull`, then `phone/termux/setup-termux.sh` (installs the script and the widget shortcut).
2. Tap the Termux:Widget shortcut **Remote-control** once: answer the trust and enable questions,
   then close it. Without this the headless start stops at the question.
3. Import the project as above, and add a second Join profile: received push, text filter exactly
   `rc:=:start`, task = **Join Remote Control**.
4. Test it with a push while you still have the phone. If nothing appears on claude.ai, read
   `/root/phone/logs/remote-control.log` and `remote-control.log.last` beside it.

## Safety

- Anyone who can push to this phone through Join (your account, or your Join API key) can task
  any of these agents, including `phone`, which taps and types. Keep the API key private.
- The task accepts only those agent names, and the pushed text reaches the agent on stdin, never
  on a command line. `run-agent.sh` applies the same limits as for other runs (8000 characters,
  `AGENT_MAX_USD`, one agent at a time).
