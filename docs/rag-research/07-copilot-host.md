# 07 - GitHub Copilot as an MCP host (research as of 2026-11-16)

Tags: **VERIFIED** = stated on a fetched official GitHub/Microsoft/VS Code page. **UNVERIFIED** = from search snippets, secondary sources, a 404'd page, or my inference. Anything tagged UNVERIFIED must be checked before we depend on it.

## Summary

- Copilot does support MCP across VS Code, Copilot CLI, Visual Studio, JetBrains, Xcode, and Eclipse, and it supports stdio and HTTP/SSE servers. Coverage of the coding agent (cloud) is MCP-capable but via repo settings, not per-user config. **VERIFIED** (docs.github.com, code.visualstudio.com).
- The strongest enforcement point is the **CLI permission model plus deny rules** and **enterprise MCP allowlists** (managed-settings `allowedMcpServers`/`deniedMcpServers`, GA, for Copilot app, CLI, and VS Code). Note the org policy "MCP servers in Copilot" is **off by default** and only governs Business/Enterprise. **VERIFIED**.
- **Preview PreToolUse hooks** exist in the Copilot harness and can return `permissionDecision: "deny"`. This is the closest thing to Claude Code's PreToolUse hook, but it is preview and its Claude-compat is "partial, not guaranteed." **VERIFIED** (preview status), **UNVERIFIED** for production reliability.
- Instruction files (`copilot-instructions.md`, `AGENTS.md`, `*.instructions.md`) are explicitly "guidance, not enforcement." Our human approval gate **cannot** rely on prompts alone. **VERIFIED**.
- Model choice: a multi-vendor picker with Claude/GPT/Gemini models. Availability is governed by plan and by an admin enabling each model. Exact model list is volatile; the page we fetched had no date. **VERIFIED** that the picker exists and admins gate models; **UNVERIFIED** for the specific model names.
- Data egress: Copilot routes to third-party model providers under zero-data-retention agreements per GitHub's model-hosting docs (snippet-level). Business/Enterprise retention figures are from secondary sources. **UNVERIFIED** for retention details; the official data-retention page returned 404.

**Biggest design implication:** we cannot make the human-approval gate a *prompt* alone. The gate must be enforced by (a) CLI `--deny-tool`/no `--allow-*` flags for write/shell, (b) read-only MCP servers that do not expose write tools at all, and (c) optionally a preview PreToolUse hook. Treat the agent's built-in shell as the main risk surface.

## Surface comparison

| Surface | MCP support | Config location (per docs) | Transports | Scope | Approval behavior | Notes |
|---|---|---|---|---|---|---|
| **VS Code (Copilot harness)** | Yes, GA (tools; prompts, resources, sampling documented in newer docs) | Copilot user file `$COPILOT_HOME/mcp-config.json` (default `~/.copilot/mcp-config.json`); workspace `.mcp.json` at root (behind experimental `chat.mcp.workspaceRootConfig.enabled`) | stdio, http, sse (`type` field) | Per-user (`~/.copilot`) and per-repo (`.mcp.json`) | Per-tool "Allow Once" confirmation; Start/Continue prompts for new servers; trust prompt for registry servers | Editor-managed `.vscode/mcp.json` and profile `mcp.json` are used only by the **deprecated Local harness** (removal planned Feb 2027). Copilot harness does not read them directly. **VERIFIED** |
| **VS Code (Local harness)** | Yes | `.vscode/mcp.json` (workspace, `servers` key) and profile `mcp.json` | stdio, http, sse | Per-user and per-repo | Confirmation; sandboxed MCP tools auto-approved (per page) | **Deprecated**, removal Feb 2027. Do not build on it. **VERIFIED** |
| **Copilot CLI** | Yes | `~/.copilot/mcp-config.json` (or `$COPILOT_HOME`); managed via `copilot mcp add --transport http NAME URL` or `/mcp add` in-session. GitHub MCP server preconfigured. | http, stdio | Per-user | Per-tool approval; `--allow-tool`, `--deny-tool`, `--allow-all`/`--yolo`, `/permissions assisted` | Best place for hard gates (see below). `--additional-mcp-config` not seen on the page we read. **VERIFIED** |
| **Visual Studio 17.14+** | Yes | `mcp.json` via "Configure MCP server" dialog; location not specified | HTTP/SSE and stdio | Not specified | OAuth via Auth CodeLens; no per-call approval flow described | Agent mode supports tools and prompts; resources/sampling support differs from VS Code. **VERIFIED** (docs), **UNVERIFIED** (exact support matrix) |
| **JetBrains** | Yes | `mcp.json` via tools icon > Add MCP Tools; path not specified | url (+headers) and command/args | Not specified | Not described | Admin allowlist public preview (Oct 2025 DevBlog). **VERIFIED** (docs), **UNVERIFIED** (allowlist status now) |
| **Xcode** | Yes | `mcp.json` via extension MCP tab > Edit Config | url and command/args | Not specified | Not described | **VERIFIED** (docs) |
| **Eclipse** | Yes | Entered in "Server Configurations" UI / GitHub Copilot > MCP prefs; no file | url and command/args | Not specified | Not described | **VERIFIED** (docs) |
| **github.com coding agent (cloud)** | Yes, but via **repository MCP settings** and personal MCP servers (cloud sandbox only) | Repo settings; personal MCP servers do **not** apply to GitHub Actions-based sessions | Not detailed on page | Per-repo | Human gate = PR review; no per-tool prompt described | One branch at a time, one PR per task; ruleset or branch protection can block PR creation; can be disabled per repo. Cloud sandboxes honor repo/org firewall allowlists. **VERIFIED** (page), **UNVERIFIED** for MCP transport details |

## Per-surface notes on approval controls

**VS Code, Copilot harness (VERIFIED from agent-tools page):**
- Confirmation prompts show tool inputs; "Allow Once" is the one-time option. Confirmation dialogs for generic and terminal tools are read-only: you can reject, not edit. Reject and tell the agent what to change.
- Tool enablement (Chat: Open Customizations > Tools) is **availability, not approval**. Disabling a tool is a real control; enabling does not bypass approvals. Selection persists across windows/profiles and can affect other sessions on the same harness/host.
- The built-in "Copilot" tool group is read-only in that editor, so it may not be disable-able there. **UNVERIFIED** whether the terminal tool itself can be fully disabled on the Copilot harness.

**VS Code auto-approve settings (UNVERIFIED):** The approvals page returned 404 in our fetch. Setting names `chat.tools.autoApprove`, `chat.tools.terminal.enableAutoApprove`, `chat.tools.terminal.autoApprove`, and an Autopilot/bypass mode came from prior knowledge and an older-style reference; a VS Code reference page we fetched did **not** mention `chat.tools.autoApprove` and said `chat.mcp.autostart` does not stop Copilot-harness sessions from starting servers they manage. Treat these names as needing confirmation in an app-level settings check on a real install.

**VS Code MCP trust (VERIFIED):** Trust prompts exist for local servers ("can run code on your machine"). "MCP: Reset Trust" resets editor trust decisions, not Workspace Trust or runtime tool approvals. The portable `tools` field does **not** bypass tool approvals.

**Copilot CLI (VERIFIED from allowing-tools and CLI pages):**
- Read-only shell commands are auto-allowed by default. Editing files and destructive shell commands require permission.
- Session choices: "Yes" (ask again next time), "Yes, and approve TOOL for the rest of the running session", or "No, and tell Copilot what to do differently (Esc)". Approving `rm` this way is explicitly warned against.
- First entry into a folder asks whether to trust its files (once, remember, or decline).
- Flags: `--allow-tool='shell(git:*)'`, `--deny-tool='shell(git push)'`, `--allow-tool='write'`. MCP tools: `--allow-tool='MyMCP(create_issue)'`, and an MCP-server-level allow `--allow-tool='My-MCP-Server'` with `--deny-tool='My-MCP-Server(tool_name)'`.
- **Deny rules always win**, including over `--allow-all`. Saved approvals live in `permissions-config.json`; command-line `--allow-tool`/`--deny-tool` are session-only and are **not** persisted.
- `--allow-all` / `--yolo` / `/permissions allow-all` skip per-call approvals. Never use in our setup.
- `--available-tools` / `--excluded-tools` is a separate filter layer that removes tools from the model's view; it is not the same as deny.
- Hooks exist: "custom shell commands automatically at key points" (format on the "Using hooks with GitHub Copilot CLI" page, not read).

**Copilot CLI MCP deny (VERIFIED, syntax from examples):** Server-level and per-tool allow/deny by `Server(tool)` syntax. The deny example for MCP tools was not in the fetched text; the allow example was. Confirm deny syntax with `copilot help permissions` before relying on it.

## Restricting built-in terminal/shell and write tools

- **CLI:** Achievable with deny rules and by simply not passing allow flags. Deny rules beat allow rules, so `--deny-tool='shell'` (or specific `shell(...)` patterns) plus no `--allow-tool` for write is the right baseline. **VERIFIED** semantics; **UNVERIFIED** that a bare `--deny-tool='shell'` blocks all shell (the page example used subcommand patterns; test it).
- **VS Code Copilot harness:** Tool picker can deselect tools, which is a real restriction, but whether the terminal tool is removable is not stated (UNVERIFIED). Approval prompts are the default gate.
- **Coding agent:** Controlled by repo/org settings, firewall allowlists, branch rulesets. The human gate is the PR.

## Instruction files and how reliably they steer behavior

| File | Surface support | Notes |
|---|---|---|
| `.github/copilot-instructions.md` | Copilot (all) | Repo-wide. **VERIFIED** |
| `AGENTS.md` | Copilot, Codex; cross-agent | Nested files loaded per working directory (Codex-described). **VERIFIED** (docs) |
| `CLAUDE.md` | Listed as Anthropic-harness file in the table | The Copilot docs table lists `CLAUDE.md` under the Anthropic Claude harness, not Copilot. Assume **not** read by Copilot (UNVERIFIED for `.claude/CLAUDE.md`). |
| `.github/instructions/*.instructions.md` with `applyTo` glob | Copilot | Path-scoped instructions. **VERIFIED** |
| `.claude/rules/*.md` with `paths:` | Copilot reads these per the page | **VERIFIED** (page says Copilot honors this layout) |
| `.prompt.md` (prompt files) | VS Code | Not documented on the page we read. **UNVERIFIED** |
| `.agent.md` (custom agents, formerly "chat modes") | VS Code, CLI | Custom agent can carry `hooks` frontmatter and tool restrictions. Exact tool-restriction key not verified. **UNVERIFIED** |

**Reliability:** The docs say instructions "guide the model. They don't guarantee compliance or replace tests, code review, or security controls." Inline suggestions ignore them. **VERIFIED.** Our design must not rely on instructions for the approval gate. Use them for workflow shape (e.g., "present checklist, then stop and wait for the user"), and enforce the gate in code/config.

Custom agents with restricted tool sets (if the tool-restriction key works as expected) are a stronger steer than instructions: they narrow what the model can call. **UNVERIFIED** on exact syntax.

## Hooks and policy mechanisms that can block tool calls

**Agent hooks (preview, VERIFIED from the hooks page):**
- Copilot harness events: `sessionStart`, `userPromptSubmitted`, `preToolUse`, `postToolUse`, `preCompact`, `subagentStart`, `subagentStop`, `agentStop`, `sessionEnd`.
- Locations: `.github/hooks/*.json` (repo), `~/.copilot/hooks/` or `$COPILOT_HOME/hooks/` (user), inline `hooks` map in `.github/copilot/settings.json`, `.github/copilot/settings.local.json`, `~/.copilot/settings.json`, custom-agent frontmatter, and plugins. Multiple sources run together, so watch duplicates.
- `preToolUse` can return top-level `permissionDecision: "deny"` with `permissionDecisionReason`. `ask` needs an interactive flow and may not pause unattended sessions. **Errors in preToolUse deny; timeouts fall through to normal permissions.** That fail-open-on-timeout behavior is a real risk for us; the hook must be fast and deterministic.
- Applies to the **Copilot harness** (shared by VS Code, the Copilot app, and Copilot CLI). Claude and Codex session targets use their own formats. Cloud sessions are experimental and local hook files are not copied to them.
- Claude-compat: the Copilot harness reads `.claude/settings.json` and `.claude/settings.local.json`, and its `preToolUse` alias accepts snake_case and Claude-style tool names (`Read`, `Write`, `Edit`). The docs say "sharing a file location doesn't establish runtime compatibility." **VERIFIED**.

**Enterprise managed settings (GA, VERIFIED):** `allowedMcpServers` / `deniedMcpServers` in `copilot/managed-settings.json` in the org's `.github-private` repo (committed to default branch). Matchers: `serverUrl` (wildcards; canonicalized), `serverCommand` (exact command+args for stdio), `serverName` (convenience only, users can rename, not a security control). Fails closed on malformed config. Supported clients: Copilot app, Copilot CLI, VS Code. **VERIFIED** (changelog 2026-08-07, per fetched text).

**Custom MCP registry (public preview, VERIFIED):** "Allow all" (discovery) or "Registry only" (hard allowlist, blocks anything not in registry; no URL set = blocks all). Matches by name or ID, so users can bypass by editing config files. Not recommended over managed settings. Don't append `/v0.1/servers` to the URL.

**Org-level "MCP servers in Copilot" policy (VERIFIED):** Master switch; off by default; applies only to Business/Enterprise. Recommended on, with an approved list if needed. Connectors additionally require the "Editor preview features" policy. "Restrict MCP access to registry servers" setting has a "Registry only" option.

**Not found:** A hook or policy that makes Copilot pause for human approval of *our* specific read-only-vs-write classification. The only real pause is the built-in per-tool prompt, which a user can dismiss with session-wide approval.

## Organization/enterprise policy summary

- Scope: enforcement follows the org or enterprise that assigns the seat. Recommend setting registry/allowlist at enterprise level to avoid conflicts. **VERIFIED** (search snippet, UNVERIFIED that it was fetched directly).
- Models: admins must enable each model before users can access it. Some models (per page) need additional data-retention terms and separate enablement. **VERIFIED** (models page, as fetched).
- Coding agent: repo owners can disable Copilot per repo; ruleset/branch protection can block PRs; Copilot can be given a ruleset bypass. **VERIFIED**.

## Models

- The Copilot model picker is multi-vendor. The fetched page listed in Copilot Chat: Claude (Haiku 4.5, Opus 4.8, Opus 5, Opus 5.5, Sonnet 5, Sonnet 5.5, Fable variants per another section), GPT (5.6 and 6 family), Gemini, MAI, and others. **The page we fetched was very new and could not be dated.** Treat the exact model names as **UNVERIFIED** and re-check the live page before any model decision.
- Frontier model choice: yes, a user can pick a frontier model where the admin has enabled it and the plan allows it. Larger context windows and higher reasoning levels cost more AI credits. **VERIFIED** for picker/credits; **UNVERIFIED** for which specific model is available to us.
- Model choice is per-session/per-request in VS Code and CLI; cloud agent reasoning level is also selectable. **VERIFIED** (page states it for VS Code, CLI, cloud agent reasoning).

## MCP primitives: tools, prompts, resources, sampling

- **VS Code:** Full MCP spec per the MCP developer guide. Tools in agent mode; prompts as slash commands; resources as context or direct use; sampling lets a server make model requests using the user's configured models, with a user confirmation step (one release summary; **UNVERIFIED** exact UX). Elicitation, roots, server instructions and MCP Apps are listed in the newer docs. **VERIFIED** (docs.microsoft/VS Code), with the caveat that older docs said tools-only.
- **Visual Studio:** Tools and prompts in agent mode; resources and sampling covered in blog posts with a different support level. **UNVERIFIED** exact matrix.
- **CLI:** Tool approvals documented; prompts/resources/sampling not confirmed in what we read. **UNVERIFIED**.
- **Implication:** Tools are the reliable path across surfaces. Do not depend on MCP sampling for our workflow. Do not depend on resources or prompts being available in every surface.

## Data egress

- **To GitHub:** prompts, context, tool results and file snippets go to GitHub's Copilot service and are routed to model providers. Model-hosting docs say GitHub holds zero-data-retention (ZDR) agreements with OpenAI and Anthropic for GA features. **VERIFIED** (search snippet of model-hosting docs; **UNVERIFIED** at the full-page level).
- **Exceptions:** Some Anthropic beta/preview features (e.g. tool search via Messages API) are not covered by ZDR. Claude Fable 5 / 5.1 retention is reported by secondary sources only (safety-classifier retention). **UNVERIFIED** and must be checked on the official page before any sensitive use.
- **Business/Enterprise retention:** Secondary sources (Microsoft Tech Community post, third-party guide) say prompts and suggestions are kept for 28 days and not used for training. **UNVERIFIED** (official data-retention page returned 404).
- **Data residency:** Enterprise option routes to regional endpoints with a 10% AI-credit uplift. **UNVERIFIED** detail, one source.
- **MCP data:** whatever an MCP tool returns is sent to the model provider as context. Our read-only infra MCP server output (logs, config, possibly secrets) therefore egresses. Redaction must happen in our server before returning results. This is our responsibility; Copilot does not redact.
- **Local-only parts:** the MCP servers themselves run locally (stdio) and hit infra with the engineer's credentials. Copilot does not proxy those calls.

## What Claude Code features have NO Copilot equivalent (or only partial)

| Claude Code feature | Copilot equivalent | Status |
|---|---|---|
| `CLAUDE.md` memory file (auto-loaded) | `copilot-instructions.md`, `AGENTS.md`, `.instructions.md` | Equivalent-ish, but `CLAUDE.md` not read by Copilot (UNVERIFIED for `.claude/CLAUDE.md`) |
| `settings.json` `permissions` allow/deny/ask with per-tool patterns | CLI `--allow-tool`/`--deny-tool` (session-only flags; `permissions-config.json` for persisted approvals). VS Code: tool picker + approvals (settings names UNVERIFIED) | Partial. No single project-committed permissions file documented for the VS Code harness. |
| `PreToolUse`/`PostToolUse` hooks | Preview agent hooks (`preToolUse` can deny) | Partial. Preview, fail-open on timeout, compat not guaranteed. |
| Subagents with scoped tools and prompts | Custom agents (`.agent.md`) and `subagentStart`/`subagentStop` hooks | Partial. Tool restriction syntax UNVERIFIED. |
| Slash commands / skills | Prompt files (`.prompt.md`), agent skills | Partial; `.prompt.md` UNVERIFIED on the page we read |
| Per-user `settings.json` hooks that always run | Copilot user hooks `~/.copilot/hooks/` (preview) | Partial, preview |
| Plan mode with explicit approval | No direct equivalent; approximated by instructions + tool gating | Gap for hard guarantees |
| Permission modes (auto, bypass) | `--allow-all`, `/permissions assisted`, `/yolo` | Equivalent exists but easy to misuse; we must not enable |

Net: our human-approval gate needs to be built from **MCP server design (read-only tools only)**, **CLI deny rules**, and **managed-settings allowlists**, with hooks as an optional extra layer.

## What we can enforce vs. only request

**Enforce (code or config, not model-dependent):**
1. **No write tools exist** in our read-only infra MCP server. The model cannot call what is not exposed. Strongest control.
2. **Allowlist our MCP servers** via enterprise managed settings (`allowedMcpServers` by `serverCommand`/`serverUrl`) so the engineer cannot run arbitrary servers. Only works in an org that has Business/Enterprise and the policy on.
3. **CLI deny rules**: `--deny-tool='shell'` (or specific shell patterns), no write allows. Deny beats allow and `--allow-all`.
4. **Disable built-in shell/write tools** where the surface allows (VS Code tool picker; CLI deny). Verify on each surface.
5. **Preview PreToolUse hook** can deny deterministically if it is fast and fails closed. Preview: do not make it the only gate.
6. **Model allowlist** by admin policy (what models are offered).

**Request only (cannot be enforced by Copilot):**
1. "Present the checklist and wait for approval before diagnosing." Instructions and custom-agent prompts only. The model can ignore this. Mitigate by making the diagnosis tools (read-only) safe regardless of whether the human approved.
2. "Cite sources and state confidence." Instructions only.
3. "Use the runbook server before infra." Instructions only.
4. "Don't read secrets." Instructions only; must be enforced in our MCP server output filtering.
5. Limiting which files/paths the model reads (not via our MCP server) is not enforceable by Copilot.

**Gap to flag:** The approval gate for "present checklist, pause for human" cannot be a hard tool-level block in Copilot. Options are (a) design the MCP server so a diagnosis tool requires an explicit approval token that our runbook server issues only after the human replies (a server-side gate), or (b) accept that the gate is soft and log compliance. Option (a) is the only enforceable pattern we identified; **UNVERIFIED** that this is a common pattern on Copilot surfaces, but it works with any MCP host because it is server-side.

## Risks

1. **Built-in shell as escape hatch.** If the surface allows shell and the user has approved it for the session, the model can run arbitrary commands with the engineer's credentials. Mitigation: deny shell, and document it.
2. **Session-wide approvals.** Users can click "approve TOOL for the rest of the session". Mitigation: policy/training; can't block via client alone.
3. **`--allow-all` / `/yolo` / bypass.** One flag disables gates. Mitigation: enforce via managed settings if possible (UNVERIFIED whether managed settings can block these flags); at least document and audit.
4. **Preview hooks** can change; fail-open on timeout. Do not rely on them alone.
5. **Instructions are soft.** Inline suggestions ignore them; the model may ignore them in agent mode.
6. **Egress of infra data** through the model provider. Our MCP servers must redact secrets, tokens, and PII before returning.
7. **Local harness deprecation** (Feb 2027) breaks anything we build on `.vscode/mcp.json` / profile `mcp.json`. Build on `~/.copilot/mcp-config.json` and `.mcp.json`.
8. **Model churn.** Model names and availability change; our model pinning and quality testing must be recurring.
9. **Policy is per-seat-org.** If the engineer's Copilot seat is on a personal plan, the managed-settings allowlist does not apply. Our macOS/Windows/Linux rollout must assume some users have no org policy.
10. **Cloud coding agent** cannot use personal MCP servers, and our local-only infra servers do not reach it. It is not a substitute for the local copilot.
11. **Preview/GA drift.** Several governing features (registry, connectors, hooks, managed-settings per surface) are preview or have differing support per surface. Pin our assumptions to dated checks.

## Open questions (to resolve before committing to Copilot as host)

1. Exact VS Code auto-approve setting names and whether a workspace setting can force "always ask" for MCP tools on the Copilot harness. (Approvals page 404'd.)
2. Whether `--deny-tool='shell'` alone blocks all shell in Copilot CLI, and whether managed settings can block `--allow-all`/`--yolo`.
3. Whether the VS Code Copilot harness lets us disable the built-in terminal tool entirely, and whether a repo can ship that tool setting.
4. Whether custom agent (`.agent.md`) tool-restriction key works on VS Code and CLI, and whether it is honored under the Copilot harness.
5. Whether `.claude/CLAUDE.md` is read; whether `.prompt.md` is supported on the Copilot harness.
6. Data-retention specifics for Business/Enterprise from an official GitHub page (the data-retention URL 404'd). Whether Claude Fable retention claims are accurate.
7. Current model list and which models our org would have enabled. The fetched models page was undated and listed model names we could not independently verify.
8. Whether MCP sampling is actually available on the Copilot CLI and VS Code Copilot harness, and whether it needs user confirmation.
9. Whether Copilot Business/Enterprise MCP allowlist (managed-settings) works on Windows/macOS/Linux identically; the page did not list per-OS file locations.
10. JetBrains and Xcode allowlist status now that the public-preview dates are 2025.
11. Whether the PreToolUse hook fires for MCP tools, not just built-in tools, on the Copilot harness.

## Sources

Official (VERIFIED fetched content):
- https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp/extend-copilot-chat-with-mcp (surfaces, org policy default-off)
- https://code.visualstudio.com/docs/copilot/reference/mcp-configuration (config files, Copilot harness vs Local harness, deprecation Feb 2027, `chat.mcp.access`)
- https://code.visualstudio.com/docs/copilot/customization/hooks (agent hooks, preview, events, deny semantics, Claude-compat)
- https://code.visualstudio.com/docs/copilot/customization/custom-instructions (instruction file table, "guidance not enforcement")
- https://docs.github.com/en/copilot/how-tos/copilot-cli/use-copilot-cli/allowing-tools (CLI allow/deny syntax, deny precedence, session-only flags)
- https://docs.github.com/en/copilot/how-tos/use-copilot-agents/use-copilot-cli (mcp-config.json location, /mcp add, permission options, hooks mention)
- https://docs.github.com/en/copilot/concepts/enterprise/mcp-management (policy names, registry modes, managed-settings allowlist)
- https://github.blog/changelog/2026-08-07-mcp-allowlists-in-enterprise-managed-settings (allowedMcpServers/deniedMcpServers, fail-closed, GA)
- https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-coding-agent (cloud agent MCP, firewall, PR gating)
- https://code.visualstudio.com/docs/copilot/agents/agent-tools (tool approval UX, tool picker)
- https://docs.github.com/en/copilot/reference/ai-models/supported-models (model picker, admin enablement; undated, partly unverified model names)

Search snippets / secondary (UNVERIFIED):
- https://docs.github.com/en/copilot/reference/ai-models/model-hosting (ZDR statements; snippet only)
- https://learn.microsoft.com/en-gb/training/modules/introduction-prompt-engineering-with-github-copilot/4-github-copilot-data (28-day retention claim, secondary)
- https://docs.github.com/en/copilot/reference/copilot-trust-center/data-retention (404 on fetch)
- https://code.visualstudio.com/docs/copilot/agents/approvals (404 on fetch)
- https://devblogs.microsoft.com/java/mcp-registry-and-allowlist-controls-for-copilot-in-jetbrains-and-eclipse-now-in-public-preview/ (JetBrains/Eclipse allowlist preview, snippet)
- https://github.blog/changelog/2025-11-18-internal-mcp-registry-and-allowlist-controls-for-vs-code-stable-in-public-preview/ (registry preview, snippet)
- https://code.visualstudio.com/docs/copilot/guides/mcp-developer-guide (MCP primitives, snippet)
- https://devblogs.microsoft.com/visualstudio/mcp-prompts-resources-sampling/ (Visual Studio primitives, snippet)
- https://www.devleader.ca/2026/07/21/the-github-copilot-cli-permission-model-what-it-can-and-cant-touch (third-party, not used for claims)
