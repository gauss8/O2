# One orchestrator for Claude, ChatGPT and Gemini on subscription sign-in

Researched 2026-12-06 from this repo. Question: how should one person holding the $200 plan from all three
vendors run Claude, ChatGPT/Codex and Gemini under a single orchestrator, on subscription sign-in rather than
API keys, on Windows 11.

**How far to trust this.** 16 sources were read and 90 claims extracted; the top 40 were each checked three
ways (vendor's own pages, still true today, contrary evidence), 36 survived and 4 were corrected. The CLI
flags and the Antigravity terms come from one further read of the official docs, not the three-way check.
Nothing was installed or run. Each line below is marked:

- **(verified)** — passed the three-way check.
- **(docs)** — read once from the vendor's official documentation.
- **(lead)** — seen in search results or community reports only.

This field changes monthly. Re-check a line against its source before building on it.

## Recommendation

Make Claude Code the lead and have it shell out to the other two vendors' official CLIs in headless mode:
`codex exec` for ChatGPT and `agy -p` for Gemini. Each CLI stays unmodified and signed in with its own
account. This is the only arrangement all three vendors' current terms allow that also runs natively on
Windows.

Choosing Claude as lead is an inference from the findings, not something a source states:

- Anthropic's terms are the tightest about non-official harnesses, so Claude is best used through its own
  interactive client.
- Claude is the weaker worker: the docs say `--bare`, which skips subscription login, will become the default
  for `claude -p` in a future release. (docs)
- Codex and Antigravity both document headless runs on a cached subscription sign-in. (docs)

## What changed that breaks older recipes

- Gemini CLI stopped serving Google AI Pro and Ultra sign-ins on 2026-06-18. The replacement is Antigravity
  CLI (`agy`). Gemini CLI still works with metered API keys and Code Assist Standard/Enterprise licences.
  (verified)
- `codex mcp-server` and the standalone `codex-mcp-server` binary have been removed. The app server that
  replaced them uses its own JSON-RPC protocol and is labelled experimental. Codex is still an MCP client
  (`codex mcp add`). (docs)
- Anthropic's $200 plan is now called Ultra; Max is the $100 tier. (found by the verifiers on Anthropic's
  support pages)

## The three legs

| | Claude (lead) | ChatGPT / Codex (worker) | Gemini / Antigravity (worker) |
|---|---|---|---|
| Headless call | `claude -p` | `codex exec "…" --json -o out.md` | `agy -p "…" --output-format json` |
| Subscription auth | Own sign-in to the unmodified binary is explicitly allowed (verified) | `codex exec` reuses the saved ChatGPT sign-in (docs) | Cached sign-in from one interactive session (docs) |
| Terms position | Limits assume "ordinary, individual usage" (verified) | Unattended personal use is documented; no pooling or account rotation (verified) | Section 6 permits "calling it as a tool or subagent from another harness" (docs) |
| Limits | Headless runs draw from the same plan limits as interactive use (verified) | Pro has no five-hour limit; weekly limits may apply (verified) | No numbers published (docs) |
| Native Windows | Yes (docs) | Yes, with its own sandbox (verified) | Yes (docs) |

All three prohibit the same things: extracting OAuth tokens for another client, proxying a subscription as an
API, and sharing or pooling accounts.

## Policy detail per vendor

### Anthropic

- OAuth sign-in is for subscribers and "ordinary use of Claude Code and other native Anthropic applications".
  (verified)
- Third parties may not route requests through plan credentials or collect, store or intermediate Claude.ai
  tokens. An end user signing in to the unmodified Claude Code binary with their own subscription is allowed.
  (verified)
- Signed in with a plan, the Agent SDK and `claude -p` draw from subscription limits. A change announced for
  2026-06-15 that would have moved them to a separate credit was paused, "for now". (verified)
- Since 2026-10-07, Max, Ultra and Team plans include monthly API credits ($200 on Ultra). They apply only
  with an API key from a linked Console organization, never to plan sign-in. (verified)
- Whether a personal orchestrator spawning `claude -p` counts as "ordinary, individual usage" is not stated
  anywhere found.

### OpenAI

- Codex supports ChatGPT sign-in (subscription) and API key (metered, no cloud features). (verified)
- `codex exec` reuses saved CLI authentication. An official guide, "Maintain Codex account auth in CI/CD
  (advanced)", covers ChatGPT-managed `auth.json` on trusted private runners: one file per runner, refreshed
  by Codex after about 8 days, treated like a password. (docs; corrected a claim that no such path exists)
- The Sign in with ChatGPT terms (effective 2026-11-04) bind app developers, not Codex users directly. They
  bar pooling, account rotation and exposing a plan as general-purpose API access. (verified)
- Pro is sold at $100, $200 or $500 a month. (verified)
- How `codex exec` counts against plan limits is not stated in the pages read.

### Google

- The Antigravity terms, Section 6, permit running the unmodified harness "as a tool or subagent from another
  harness" and "in headless mode". They prohibit using its OAuth tokens in third-party software, repurposing
  it as "a raw model proxy for an external agent loop or inference backend", and pooling. A violation
  suspends Antigravity access only, with an appeal path. (docs)
- Forum replies on 2026-11-09 and 2026-11-20 said another vendor's agent launching `agy -p` is "not supported
  under consumer plans". They predate the terms revision reported on 2026-12-02 and carry no staff label.
- Not checked: whether Google's FAQ still carries the older wording.
- Practical line: give `agy` discrete tasks. Using it as the inference backend for another agent's loop falls
  under the banned wording.

## Headless interfaces

### `claude -p` (docs)

- Output: `--output-format text|json|stream-json`; `--json-schema` puts the result in `structured_output`.
- Sessions: `--continue`, `--resume <id>`; the id comes from the `session_id` field of a JSON run.
- Permissions: `--allowedTools` with rule syntax such as `Bash(git diff *)`, `--permission-mode`,
  `--permission-prompts none`. A `-p` run with no mode set denies any call that needs approval.
- Limits: `--max-turns`, `--max-budget-usd` (a client-side estimate).
- `--bare` does not use the subscription login. Omit it.
- `claude mcp serve` exposes Claude Code's tools over MCP, not a "run the agent" endpoint.

### `codex exec` (docs, partly from page summaries)

- Prompt as an argument, or `-` to read it from stdin. Progress goes to stderr, the final message to stdout.
- Output: `--json` for JSONL events, `-o <path>` for the final message, `--output-schema <file>`.
- Sandbox: `-s read-only|workspace-write|danger-full-access`. `--full-auto` is no longer supported.
- Sessions: `codex exec resume --last "…"` or `codex exec resume <SESSION_ID>`.
- Requires a Git repository unless `--skip-git-repo-check` is passed.
- On Windows the native sandbox is the default recommendation. The `mxc` sandbox needs Windows 11 build
  26100.9278 or 26200.9278 and later.
- Community reports say it can hang waiting on stdin when spawned by another agent. (lead)

### `agy -p` (docs)

- Output: `--output-format text|json|stream-json`; JSON carries `status`, `response`, `conversation_id`.
- A tool call that cannot be approved is soft-denied and the run still exits 0. Read `status`, not the exit
  code.
- Permissions: `--mode accept-edits|auto|plan`; allow rules in `~/.gemini/antigravity-cli/settings.json`.
- Sessions: stateless by default; `--continue` or `--conversation <id>`.
- MCP client only; no MCP server mode. `agy acp` starts an Agent Client Protocol server.
- No `--max-turns` or budget flag was found.

## Orchestration options other than "Claude leads"

- **AWS Labs CLI Agent Orchestrator** drives `claude_code`, `codex` and `antigravity_cli` with handoff,
  assign and send-message patterns. It needs tmux, and its own docs say macOS or Linux only. (verified)
- **MCP wrapping.** Codex no longer serves MCP and `agy` never did, so a wrapper would shell out to the same
  headless commands anyway.
- **Zed** runs several agents side by side through ACP and ships on Windows. It is an editor, not a
  programmatic orchestrator. (lead)
- **Community multiplexers** (Tutti, CLITrigger, Overstory, Vibe Kanban, Emdash) and A2A bridges
  (synapse-a2a, a2abridge, a2acode): maintenance and Windows status not checked. (lead)

## Who should do what

The evidence is thin and mostly vendor-run.

- **Review with a different family than the author.** Greptile's July 2026 study found Claude and GPT each
  caught more high-severity bugs in the other's code, by 2 to 3 points of recall. Gemini was not tested.
  (verified that the study says so; the study itself is vendor-run and unreplicated)
- **Prefer independent parallel reviews over debate rounds.** A 2025 paper found multi-agent debate often
  fails to beat single-model baselines, and that mixing model families helps. (verified) A small Milvus test
  (15 bugs, older models) showed five-model debate at 80% against 53% for the best solo model. (verified
  that the post says so)
- **No stable ranking exists** for assigning planning or implementation by vendor; late-2026 leaderboards
  disagree. (lead) "Claude plans, Codex implements, Gemini investigates" is practitioner opinion. (lead)

## Shared instruction file

Read once from each vendor's official docs on 2026-12-06. (docs)

| | Claude Code | Codex CLI | Antigravity CLI |
|---|---|---|---|
| Reads `AGENTS.md` | Only when no `CLAUDE.md` or `CLAUDE.local.md` exists in the folder or above it (v2.1.277+) | Yes | Yes, beside `GEMINI.md` |
| Parent folders | Up to the filesystem root | Repo root down to the launch folder | Up to the repo root |
| Subfolder files | Loaded when a file there is touched | Not loaded below the launch folder | Not loaded |
| Import syntax | `@path`, four hops deep | None documented | `@[label](path)` |
| Size | Advice: under 200 lines | 32 KiB combined by default | 24,000 bytes per file, then truncated |
| Project settings | `.claude/settings.json` | `.codex/config.toml`, trusted projects only | None documented; `.agents/` holds other assets |
| Subagents | `.claude/agents/*.md` | `.codex/agents/*.toml` | `.agents/agents/*.md` |
| Skills (`SKILL.md`) | `.claude/skills/` | `.agents/skills/` | `.agents/skills/` |
| Hooks | `hooks` in settings | `.codex/hooks.json` or `config.toml` | `.agents/hooks.json`, a different schema |
| Command rules | `permissions.allow/ask/deny` | Starlark `.rules` files, `approval_policy`, `sandbox_mode` | `permissions.allow/ask/deny` |

- Anthropic's docs recommend a `CLAUDE.md` containing `@AGENTS.md`, and warn against a symlink on Windows.
  The import also keeps `AGENTS.md` loading if someone adds a `CLAUDE.local.md`, and passes it to subagents.
- Codex and Antigravity need no bridge file. A `GEMINI.md` beside `AGENTS.md` would be loaded in addition.
- Claude reads nothing under `.agents/`.
- `SKILL.md` is the one shared format (the Agent Skills standard). Hooks, subagents and permission rules have
  none.
- Claude subagents and `claude -p` load the instruction files. Whether Codex and Antigravity subagents and
  their headless runs do is not stated in the pages read.
- Not confirmed: whether the workspace `.agents/hooks.json` applies in the Antigravity CLI or only its app.

Sources: <https://code.claude.com/docs/en/memory.md>, <https://learn.chatgpt.com/docs> (AGENTS.md, config,
hooks, skills and subagents pages), <https://antigravity.google/docs/rules.md>, <https://agents.md>.

## Not established

- How `codex exec` and `agy -p` runs count against plan quotas.
- Numeric limits for any of the three top tiers.
- The Google AI Ultra price (reported as $200, down from $250). (lead)
- Any measured evidence for Gemini's best role.

## Sources

- <https://code.claude.com/docs/en/legal-and-compliance>
- <https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan>
- <https://support.claude.com/en/articles/11049741>
- <https://code.claude.com/docs/en/headless.md>
- <https://learn.chatgpt.com/docs/auth>
- <https://learn.chatgpt.com/docs/auth/ci-cd-auth>
- <https://learn.chatgpt.com/docs/non-interactive-mode>
- <https://learn.chatgpt.com/docs/mcp-server>
- <https://learn.chatgpt.com/docs/pricing>
- <https://learn.chatgpt.com/docs/windows/windows-sandbox>
- <https://openai.com/policies/sign-in-with-chatgpt-terms/>
- <https://developers.googleblog.com/en/an-important-update-transitioning-gemini-cli-to-antigravity-cli/>
- <https://antigravity.google/terms>
- <https://antigravity.google/docs/cli/headless.md>
- <https://infoworld.com/article/4255695/google-limits-antigravity-bans-to-the-coding-tool-spells-out-banned-agent-setups.html>
- <https://discuss.ai.google.dev/t/is-a-scheduled-agy-p-script-allowed-on-google-ai-pro-or-ai-ultra/202271.md>
- <https://awslabs.github.io/cli-agent-orchestrator/docs/intro>
- <https://www.greptile.com/blog/model-inversion>
- <https://milvus.io/blog/ai-code-review-gets-better-when-models-debate-claude-vs-gemini-vs-codex-vs-qwen-vs-minimax.md>
- <https://arxiv.org/abs/2502.08788>
