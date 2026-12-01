# Security decisions

The written decisions for the security backlog in
[mcp-prompts#143](https://github.com/sparesparrow/mcp-prompts/issues/143). The safety model itself
is in the README. Last reviewed 2026-12-01.

| Item | State | Where |
|---|---|---|
| Separate reading untrusted text from acting | Done | #16: the six advisor agents have `scroll`, not `act`; `test_agents.py` locks it in |
| No `su` in agent paths | Done | #19, #22: typed `yes` on `/dev/tty` for root writes; `PHONE_SERVICES_NO_SU=1` in agent paths; `mcp/test_su_paths.py` |
| Injection tests | Done offline; live eval partly | `browser/eval-injection.sh` (agent browser); `test_injection.py` (screen, notification and event text reaches the agent framed as data, and no tool acts on it); the live app-agent eval counts false actions |
| Terms of service of the UI-driven apps | Findings recorded, **owner decides** | below |
| Secrets | Done, one finding for the owner | below |
| Comet | Decision: not used | below |
| MCP SDK patched | Done | `.github/dependabot.yml`: weekly pip updates for `mcp/` and `voice/`, monthly for Actions |

## Terms of service (UI-driven consumer apps)

The drivers (`gemini.py`, `notebook.py`, `chatbots.py`) use the user's own accounts in the official
Android apps, one request at a time and only when the user or an agent asks. Every one of these
apps' consumer terms limits automated use in some form (checked 2026-12-01; re-check before
relying on it):

| App | What the consumer terms say | Risk |
|---|---|---|
| ChatGPT | [Terms of Use](https://openai.com/policies/row-terms-of-use/): no automatic or programmatic extraction of data or Output | reading the answer by Copy/paste is programmatic extraction |
| Gemini, NotebookLM | Google's consumer terms and the Generative AI Prohibited Use Policy; the [Gemini API terms](https://ai.google.dev/gemini-api/terms) also forbid automatically bypassing requests for human confirmation | the drivers confirm only the share-content dialog, which the user asked for |
| Grok | [xAI consumer terms](https://x.ai/legal/terms-of-service): no bots or other automated means that send more requests than a person would; no scraping of Output | low volume, human pace |
| Perplexity | [Terms of Service](https://perplexity.ai/hub/legal/terms-of-service): no automation software or bots | as ChatGPT |
| DeepSeek | [Terms of Use](https://cdn.deepseek.com/policies/en-US/deepseek-terms-of-use.html): no robots or spiders | as ChatGPT |
| Kimi | [Terms of Service](https://www.kimi.com/user/agreement/en/modelUse): no bots, scripts or scheduled tasks that simulate human use without written permission | the clearest prohibition |

**Recommended default, pending the owner's decision:** keep the drivers for requests a person makes
(ask, agent handoff, voice), keep the live app-agent eval and its watcher opt-in and rare, and use
`send=False` (draft only: the prompt is put in the app and a person presses Send) for Kimi. An
account can be suspended under any of these terms; the official APIs are the compliant path where
one is needed. The Claude app stays out of scope.

## Secrets

- `notebook_export.py` redaction covers private keys, URL credentials, Authorization and Bearer
  values, secret parameters and assignments, AWS, Google, GitLab, GitHub, Hugging Face, npm, Slack,
  `sk-`/`pk-`/`rk-` keys, JWTs and long random strings (#14, `test_notebook_export.py`).
- Built Tasker XML with a token is never committed: the Claude Panel and agent importers build into
  a `mktemp -d` (mode 0700) and delete it after the import; GitGuardian checks every pull request.
  A repo-wide pattern scan in CI was tried and dropped: phone numbers in fixtures and test tokens
  make it too noisy to gate on.
- The ElevenLabs key lives in `~/.config/android-assistant/env` (0600, outside every checkout), #29.
- **Live Tasker audit, 2026-12-01** (read-only, names and lengths only, never values): no plaintext
  third-party secrets in tasks, profiles or scenes. The Claude Panel tasks carry the loopback voice
  trigger's `X-Token` by design; the HASS YouTube task passes its key as a variable reference.
  **Finding for the owner:** the global variable `%Auth_token` holds a 51-character `sk-` key in
  plaintext and no task uses it (left over from the old ChatGPT projects). Revoke the key at its
  provider and delete the variable in Tasker ▸ Vars. `%Api_key` is empty.

## Comet

Perplexity's Comet browser is not used by any agent path, logged in or not. The agent browser is
Chromium with its own profile and no accounts (`browser/agent-browser`); the user's own Chromium
profile is never driven by agents.
