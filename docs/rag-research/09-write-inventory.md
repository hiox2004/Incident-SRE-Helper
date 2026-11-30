# 09 - Write inventory for the RAG / knowledge-base subsystem

Date: 2026-11-16. Question from the product owner: **where exactly is there a need for writing?** Goal: production untouched, minimal footprint.

Scope: everything in the RAG/KB path (Confluence sync, local index, caches, ledger, logs, eval outputs, token storage, scheduler), plus the query-time `runbooks` and `docs` MCP servers.

Status of the inputs:
- No code exists yet. The inventory is derived from the design in the plan files, so it describes intended behaviour, not measured behaviour.
- Read in full: `00-FINAL-PLAN.md`, `04-confluence-ingestion.md`.
- Read by targeted search for write-related lines only: `01-retrieval-architecture.md`, `05-evaluation-trust.md`, `06-security-safety.md`.
- Not read: `02-freshness-web-grounding.md`, `03-grounding-vs-autonomy.md`. Nothing in this report depends on them.
- The plan files were not modified.

Verification tags: **VERIFIED** = read from a fetched primary source or a plan line that cites one; **UNVERIFIED** = from memory, a search snippet, a community post, or a page that failed to load.

---

## 1. Short answer

1. **Production and Confluence: no writes by design.** The Confluence sync uses only GET requests. The query-time servers have no production write path. This can be enforced in code, token scope and account permissions, but none of it is enforced yet.
2. **Local writes exist, and only a few are essential.** Essential: the index file (built and swapped by the sync job) and the Confluence token (stored once). Also essential but must be made safe: the evidence ledger. The rest (Markdown cache, per-page logs, per-run audit lines, pycache, temp files, unscoped eval output) can be removed or contained with a few settings.
3. **The biggest conflict is the ledger.** The plan has the query-time `runbooks` and `infra` MCP servers appending to the ledger on every call (00 section 2, C6). So "the query server is read-only" is false as written. The fix is to name the ledger as the one allowed local write, put it in its own directory, and keep it out of the index and the token path.
4. **The Confluence token is not read-only by default.** Cloud scoped tokens let you choose scopes at creation, so a read-only scope set is possible (VERIFIED). But scoped permissions are bounded by the account's space permissions (UNVERIFIED), and a classic personal token inherits the user's full rights. The "read-only token" needs both a read-only scope set and a view-only account on the spaces.
5. **Recommendation:** keep a local index, but split it into a write-capable sync job (holds the token, runs on a schedule, never exposed to the model) and a query server that opens the index read-only, holds no token and makes no network calls. Remove the Markdown cache. Use a staging file and an atomic swap. Details in section 7.

---

## 2. Writes by target

### 2a. Writes to Confluence

| Item | Finding | Tag |
|---|---|---|
| Sync endpoints | All endpoints in the sync design are GET: Cloud v2 `GET /pages`, `GET /pages/{id}`, `GET /spaces/{id}/pages`, `GET /labels/{id}/pages`; Cloud v1 `GET /wiki/rest/api/content/search`; DC `GET /rest/api/content/search`. Sources: 04 section 3 and pseudocode in sections 4.3 to 4.5. | VERIFIED (plan text) |
| Enforcement | Not in the plan. Needed: the Confluence client accepts only `GET`, and a test with a mock transport that fails on any other method. | Recommendation |
| Token scope | Cloud scoped API tokens exist. Scopes are chosen at creation, the token lasts 1 to 365 days, tokens are shown once, and requests go to `https://api.atlassian.com/ex/confluence/{cloudId}`. There is no separate "read-only token" type. | VERIFIED: [Atlassian support article](https://support.atlassian.com/confluence/kb/scoped-api-tokens-in-confluence-cloud/) |
| Exact read-scope names | The Atlassian scopes reference page returned 404 when fetched, so the page-read scope name (for example `read:page:confluence`) is unconfirmed. | UNVERIFIED |
| Scopes locked after creation | Stated in a community answer only. | UNVERIFIED: [community thread](https://community.atlassian.com/forums/Confluence-questions/401-Unauthorized-Error-with-Scoped-API-Token/qaq-p/3185039) |
| Scopes bounded by account permissions | Snippet from a vendor doc: a scoped token is limited by the holding account's Confluence permissions. | UNVERIFIED: [Atlan docs](https://docs.atlan.com/apps/knowledge-sources/confluence), not fetched |
| Data Center PAT | The plan describes PATs with a max expiry and no scope granularity. Whether a PAT can be narrowed to read-only was not found. Treat as full user rights until shown otherwise. | UNVERIFIED (plan 04 section 3.3 gives no scope detail) |
| 401 with read scopes | Community threads report 401s on scoped tokens even with read scopes, so the first real run must check auth on each endpoint. | UNVERIFIED (community) |

**Answer:** Yes, the sync can be GET-only, and on Cloud the token can be created with read scopes only. A truly read-only identity still needs a view-only account on the allowlisted spaces, because the account's permissions are the ceiling. Data Center cannot be confirmed as read-only from the material read here.

### 2b. Writes to production infrastructure

**None in the RAG/KB subsystem.** The sync talks only to Confluence and local files. The `runbooks` server talks only to the local index and the ledger. The `docs` server talks only to allowlisted vendor hosts and the local cache.

The indirect path is the `infra` MCP server. It is not part of the RAG subsystem, but its outputs can be written to disk as eval fixtures (L11 below). That is a local write of prod-derived data, not a prod write.

No prod writes exist in this subsystem as designed. The enforcement for infra is in 00 section 9.2 (read-only RBAC identity, typed verbs, no shell). Not reopened here.

### 2c. Local writes (the engineer's machine)

Paths follow the plan's Windows layout (`%LOCALAPPDATA%\SRE-Copilot\...`, 00 section 2). Equivalents for other platforms are in section 4.

| ID | Write | Written by | Essential? |
|---|---|---|---|
| L1 | `index.sqlite`: pages, chunks, FTS5, `sync_state` (watermark, last success), `sync_log` | Sync job | Yes, if a local index is kept |
| L2 | Staging and journal files: `index.sqlite.new`, `-journal`, `-wal`, `-shm`, temp spill files | Sync job, and SQLite on the query side if misconfigured | Transient, avoidable |
| L3 | Sync watermark and reconcile markers | Sync job, inside L1 | Yes, but no separate file |
| L4 | `md-cache\`: one Markdown file per Confluence page, with front matter | Sync job | **No.** Avoidable |
| L5 | `doc-cache\`: raw vendor doc pages with sha256 (phase 2) | `docs` MCP server | Needed for DOC quote checks, but can be trimmed |
| L6 | Evidence ledger (JSONL, one line per MCP call, with excerpt paths) | `runbooks`, `infra`, `docs` MCP servers, on every call | Yes for citations and audit, but the most sensitive local write |
| L7 | Sync rotating logs (`logs\`) | Sync job | Reducible |
| L8 | Confluence token | Setup command (one-time write); read by sync only | Yes |
| L9 | Scheduler entry (Task Scheduler task; macOS launchd plist; Linux systemd timer or cron) | Setup | Avoidable (manual or start-of-MCP trigger only) |
| L10 | Eval outputs: `evals/results/<date>.json`, `evals/baseline.json`, and `evals/golden.jsonl` built from postmortems | Eval harness and the engineer | Needed, but location and content need care |
| L11 | Eval fixtures captured from live `infra` output (for offline replay) | Capture step | Avoidable by redacting before writing; otherwise prod data at rest |
| L12 | Claude Code session transcripts under `~/.claude/projects/` (plaintext, 30-day default retention) | Claude Code itself | Not avoidable; contain tool results from RAG and infra. Plan sets `cleanupPeriodDays: 7`. Verified in 00 section 9.1 (data-usage page) |
| L13 | `reports/<incident>.json` and `.md` | The model, via `Edit(reports/**)` | Yes (the deliverable), but outside the KB. Keep out of the shared repo |
| L14 | PostToolUse audit log (tool name and redacted args) | Audit hook | Duplicates L6. Merge into one ledger |
| L15 | `__pycache__/` in the server source directory | Python import of the servers | **No.** Avoidable with `PYTHONDONTWRITEBYTECODE=1` (UNVERIFIED env name, standard CPython) |
| L16 | SQLite temp spill files for large sorts | SQLite, query side | Avoidable with `PRAGMA temp_store=MEMORY` on the query connection (UNVERIFIED from memory of SQLite pragma docs) |

---

## 3. Per-write analysis

Columns: why it exists, can it be avoided, and how to make it safe. Safety rules common to all rows are in section 3.1.

| ID | Why it exists | Avoidable? | How to make it safe |
|---|---|---|---|
| L1 index | BM25/FTS5 search needs a local corpus. Live Confluence search is the alternative (section 6). | No, under the local-index design. Yes, under the live-search design. | Built only by the sync job, in a staging file, then swapped (section 5.3). Query server opens it read-only. Directory ACL to the current user. Excluded from sync roots. Rebuild from scratch is always possible, so no long-term retention needed. |
| L2 staging, journal, WAL, `-shm` | SQLite needs them to write safely. WAL also needs `-shm`, which a read-only reader may need to create (UNVERIFIED, from memory of SQLite WAL docs). | Mostly. Use rollback-journal mode (`journal_mode=DELETE`) for the built file so readers need no `-shm`. | Delete staging files on failure. Never leave a `-journal` or `-wal` next to the live file. Check on startup. |
| L3 watermark | Lets incremental sync skip unchanged pages. | Could derive `max(last_modified)` from pages, but an explicit value is clearer. | Update in the same transaction as the page upserts. Advance only when no transient failures remain (plan 00 section 6). |
| L4 md-cache | Debug view, plus `grep_runbooks` and the model's Read/Grep over the folder (plan 00 section 5). | **Yes.** `grep_runbooks` can run on the chunk text in SQLite. Storing a second copy of the corpus adds nothing except a second place the model can read. | Remove the folder. If kept for debugging: off by default, 1-day TTL, and the model's Read/Grep denied on it. |
| L5 doc-cache | Quote checks: a DOC quote must be a substring of the cached raw page (plan 00 section 7). | No, for DOC quote checks: validate_report needs the full raw text. Keep it, owner-only, with TTL. | Public vendor content, so low sensitivity. Keep under a TTL (for example 30 days) and cap size. Fetch only allowlisted hosts. |
| L6 ledger | Citations, the validator, the verifier, and the audit trail. Plan 00 makes it the single source of truth. | No, if citations and audit are required. | Separate directory from the index and token. Store redacted excerpts or hashes, not raw prod output where a hash is enough. TTL 30 days. Append-only by convention (see section 5.2). ACL to the current user. |
| L7 sync logs | Failure diagnosis for the sync job. | Reducible to counts and page IDs (plan 04 already says this). | Log counts, page IDs and error classes, never bodies or headers. TTL 14 days. |
| L8 token | Confluence access for the sync job. | No. | Windows Credential Manager, macOS Keychain, or Linux Secret Service, via `keyring`. Scoped read-only Cloud token. Expiry calendar reminder. The query server never reads it. Do not allow a plaintext fallback backend (UNVERIFIED that `keyring` can be configured to refuse one; check the keyring docs). |
| L9 scheduler entry | Daily sync. | Yes. Option: run sync at MCP server start when `last_success` is older than 24 h (plan 04 section 4.7), and skip the scheduler entirely. | Runs as the engineer's account (needed for keychain access). No elevated rights. |
| L10 eval outputs | Go/no-go and regression tracking (plan 00 section 10). | No, but the location is the issue. | Write results to a gitignored directory. Keep `golden.jsonl` out of the shared repo if it contains postmortem excerpts. This conflicts with the plan's "repo shareable from day one" (section 9 below). |
| L11 fixtures | Reproducible offline eval runs (plan 00 Phase 0). | Yes, by redacting at capture time and storing only the redacted form. | Redact with the same patterns as the ledger before writing. Store under the private eval directory. Never commit. |
| L12 Claude transcripts | Claude Code's own behaviour, not configurable away. | No. | `cleanupPeriodDays: 7`. Device encryption on. Keep the folder out of sync roots. |
| L13 reports | The deliverable. | No. | Gitignore `reports/`. Keep out of the shared repo. |
| L14 audit hook | Audit trail. | Yes, merge into L6. | One writer, one format, one place. |
| L15 pycache | Python import side effect. | Yes. | `PYTHONDONTWRITEBYTECODE=1` for the query server process. Gitignore `__pycache__`. |
| L16 SQLite temp spill | Large sorts or temp tables. | Yes. | `PRAGMA temp_store=MEMORY` on the query connection. Small corpus, so memory is fine (UNVERIFIED pragma name). |

### 3.1 Safety rules that apply to every local write

- **Location:** per-user application-data folder, not in the repo and not under OneDrive, iCloud, Dropbox or any sync root (plan 01 T15). The plan's `%LOCALAPPDATA%` path is correct for Windows.
- **Permissions:** only the current user can read or write the folder. Windows: `icacls <dir> /inheritance:r /grant:r "%USERNAME%:(OI)(CI)F"` (UNVERIFIED exact flags; check `icacls /?`). macOS and Linux: directories `0700`, files `0600`.
- **Disk encryption:** check it on each machine. BitLocker and Device encryption status is unverified in the plan (00 Q10). FileVault (macOS) and LUKS or similar (Linux) are general knowledge, UNVERIFIED here.
- **Retention:** every log, cache and ledger file has a TTL and a size cap. Index and ledger can always be rebuilt or re-derived, so long retention buys nothing.
- **Secrets:** no token in files, environment variables, argv or logs. Token only in the OS keychain (L8).
- **Git:** gitignore `index.sqlite*`, `*.jsonl` ledgers, `reports/`, `evals/results/`, `__pycache__/`, and any fixture directory. The repo holds code, configs, and a synthetic golden set only.

---

## 4. Platform equivalents

| Concern | Windows 11 | macOS | Linux |
|---|---|---|---|
| App data folder | `%LOCALAPPDATA%\SRE-Copilot\` (plan 00). Note plan 04 uses `%LOCALAPPDATA%\SRE-RAG\logs\`, an inconsistent name, see section 9 | `~/Library/Application Support/SRE-Copilot/` (suggested, not in plan) | `$XDG_DATA_HOME/sre-copilot/` (default `~/.local/share/sre-copilot/`) |
| Token store | Windows Credential Manager via `keyring` (search snippet of keyring source: VERIFIED-partial, see [keyring source](https://sources.debian.org/src/python-keyring/25.7.0-1/keyring/backends/Windows.py)) | macOS Keychain via `keyring` (UNVERIFIED) | Secret Service (GNOME Keyring, KWallet). On headless Linux there may be no backend, so decide in advance (UNVERIFIED) |
| Scheduler | Task Scheduler (plan 04; setting names unverified) | launchd (UNVERIFIED) | systemd user timer or cron (UNVERIFIED) |
| ACL / permissions | `icacls` (see 3.1) | `chmod 700` | `chmod 700` |
| Disk encryption | Device encryption status to check (plan Q10, unverified) | FileVault (UNVERIFIED) | LUKS or distro default (UNVERIFIED) |
| Process identity | Same Windows user for all MCP servers and sync | Same | Same |

Same-user caveat (all platforms): the query server, the sync job and Claude Code run as the same OS user. File permissions cannot stop that user's own processes from writing. The enforcement that matters is what the query server's code can do, and what the model can reach through MCP tools, not OS ACLs. ACLs protect against bugs, accidents and other accounts.

---

## 5. Making the query-time server strictly read-only

Goal: "read-only at query time, write only in a separate sync job" should be enforceable, not just documented.

### 5.1 Enforcement layers

| Layer | Mechanism | What it stops | Strength |
|---|---|---|---|
| 1. Process split | Two entry points: `sync` (writes, holds token) and `runbooks-mcp` (reads). Separate Python modules; the query module does not import the Confluence client or `keyring` | Query code accidentally writing or calling Confluence | Strong if enforced by a test that greps imports in the query module and fails CI |
| 2. Index open mode | Query connection opens `file:<abs path>?mode=ro` (URI form, `uri=True`). Do not use `immutable=1` unless the file is only ever replaced atomically and the server reopens on each swap | Writes through the query connection | Strong. `mode=ro` is documented as "opened read-only" ([SQLite URI docs](https://sqlite.org/uri.html), VERIFIED). `immutable=1` gives wrong results or SQLITE_CORRUPT if the file changes underneath (VERIFIED, same page) |
| 3. Journal mode | Built file uses rollback journal (`journal_mode=DELETE`), set and checkpointed before close. Then a read-only reader needs no `-shm` | Reader needing write access to create WAL/SHM files | Medium. Design hypothesis; test on Windows |
| 4. Directory ACL | Query process's account has read-only rights on the index directory. SQLite then cannot create journal or temp files there | Journal and temp file creation | Medium. Same-user caveat applies |
| 5. Token isolation | Query server never reads L8. Verified by test that the keyring module is absent from the query import graph | Query server obtaining Confluence credentials | Strong |
| 6. Network isolation | Query server makes no outbound calls except `docs_fetch` (allowlisted hosts, if phase 2). `runbooks` makes none | Exfiltration or unexpected writes via HTTP | Medium. No OS sandbox on native Windows (plan 00 D15) |
| 7. MCP surface | `runbooks` exposes only read tools (`search_runbooks`, `get_runbook`, `grep_runbooks`, `index_status`). No tool takes a path, a URL, or a write verb | Model asking for a write | Strong, because the surface is in code and reviewed |
| 8. Ledger as the only write | Ledger path is a separate directory from the index and token, and the server holds no other write handle | Ledger append turning into index writes | Medium. Append-only is by convention, not enforced |

### 5.2 The ledger contradiction

Plan 00 section 2 and C6 have the query-time `runbooks` and `infra` MCP servers writing the ledger on every call. So the query server does write. The honest statement is:

> The query server is read-only with respect to the index, Confluence, production and the token. Its local writes are the evidence ledger and the docs server's doc-cache/, each in its own directory.

Options to make the ledger write as narrow as possible:
- **Option A (recommended):** the query server appends to its own ledger file. Nothing else. Excerpts are redacted, and hashes are used where a hash is enough.
- **Option B:** a separate ledger process receives events over a local socket or named pipe and does the writes. More moving parts. Makes the query server write-free, but adds a dependency that must run on every query path.
- **Option C:** the MCP server returns ledger entries in its response and the verifier reads them from the model's context. Rejected: plan 00 D10 requires the verifier to read raw ledger entries, not the drafter's view, so the ledger must be written outside the drafter's control.

Option A is the one to take. Option B is worth it only if an append-only file cannot be enforced at the OS level. Windows ACL-based append-only (`FILE_APPEND_DATA` without `FILE_WRITE_DATA`) is possible in principle, but not verified here.

### 5.3 Atomic index swap (sync side)

1. Sync builds `index.sqlite.new` in a staging directory on the same volume.
2. It runs `PRAGMA integrity_check`, row-count checks against the previous build, and a small canned query set.
3. It sets `journal_mode=DELETE` and closes.
4. It replaces the live file with `os.replace(new, live)`.

Caveats, not yet verified:
- `os.replace` is documented as an atomic rename on POSIX when source and destination are on the same filesystem. The Python docs page fetched truncated before the section, so the Windows behaviour is unconfirmed. Reported behaviour on Windows is that the replace fails if another process holds the destination open without share-delete rights (UNVERIFIED, from memory, [Python os docs](https://docs.python.org/3/library/os.html)).
- Therefore the query server should open the index per session (or per request) and close it, rather than hold it open for the whole process life. Test on Windows with a long-running query process before relying on it.
- If `os.replace` fails, the sync job keeps the old file, logs the failure, and retries. Never delete the live file first.

---

## 6. No-local-index design (live Confluence search at query time)

What it removes: L1, L2, L3, L4, and the token-in-sync-job split, because the query server would need the token. It keeps L6 (ledger) and L5 (docs cache, if phase 2).

### 6.1 Costs and benefits

| Dimension | Local index (plan) | Live CQL search at query time | Notes |
|---|---|---|---|
| Local writes | Index, staging, watermark, md-cache, sync logs | Ledger only (plus any optional page cache) | Live search removes the largest class of writes |
| Confluence writes | None | None | Both GET-only |
| Token location | Sync job only | Query server (must hold it) | Live search widens the token's exposure. Mitigated only by read-only scope and view-only account |
| Freshness | Daily sync plus daily reconcile. Deletions lag up to a day | Immediate for what CQL returns. CQL indexing lag is reported (UNVERIFIED, community threads) | Live wins on freshness for deletions |
| Retrieval quality | BM25 over section chunks, with grep over full text, tunable and measurable | CQL text match over whole pages. Limited ranking control, no section-level chunking, no regex over corpus | Local index wins; the plan's recall@5 target assumes it |
| Reproducibility | Frozen corpus snapshot, eval results comparable run to run | Corpus changes under the eval; golden set needs fixtures to replay | Local index wins for eval (plan 00 section 10 requires comparable runs) |
| Latency | Milliseconds for local search | Each query needs CQL calls plus one GET per candidate page (plan 04 fetches each page directly), multiplied by 2 to 4 query variants | Live is seconds, not milliseconds (estimate, UNVERIFIED on the target instance). Plan 00 target is < 1 s p95 for search, which live search likely misses |
| Availability | Works offline and during Confluence outages | Fails when Confluence, VPN or the token is down | Local index wins for incident response, when Confluence is often part of the incident |
| Rate limits | Used only by the daily sync | Every query spends points on Cloud (points-based, enforced since 2026-03-02, plan 04 section 3.4) | Live search burns the quota during incidents, the worst time |
| Permissions | Index contains what the engineer could read at sync time. Stale permissions possible | Always current, because each call is made as the engineer | Live wins on permission freshness |
| Deletion handling | Requires reconcile (plan 04 section 4.5) | Automatic | Live wins |
| Versioning and citations | Pinned to page version in chunk and ledger | Version at call time, must be recorded per call | Equal if the ledger records version |

### 6.2 Assessment

The live design is viable for a small corpus (a few hundred runbooks, plan 00). It removes most local writes. But it costs latency and availability in exactly the situations the copilot is for, weakens the retrieval the eval plan depends on, and moves the token into the query path. Those are the main reasons not to make it the default. It is a sound fallback for a first spike or if the user's footprint constraint is absolute.

---

## 7. Recommendation

Keep a local index, with these changes. This is the smallest footprint that still gives the eval and latency properties the plan relies on.

1. **Split the processes.** `sync` is the only writer of the index and the only holder of the token. `runbooks-mcp` opens the index with `mode=ro`, imports no Confluence or keyring code, and has no network path. Enforce the import rule with a test.
2. **Drop L4 (md-cache).** `grep_runbooks` runs on chunk text in SQLite. Do not give the model Read or Grep access to any cache folder.
3. **Keep L6 (ledger) as the one query-time write.** Own directory, redacted excerpts or hashes, 30-day TTL, gitignored, merge the audit hook into it (kills L14).
4. **Build by staging and swap** (section 5.3). Use rollback journal mode for the built file.
5. **Scope the token.** Cloud: scoped token with read scopes only, on an account that is view-only in the allowlisted spaces. DC: confirm the PAT's permission ceiling before use, since no read-only scope was found in the material read.
6. **Contain eval outputs.** Results and fixtures go to gitignored directories. Postmortem-derived golden cases stay out of the shared repo until reviewed. Fixtures are redacted at capture.
7. **Set TTLs and caps** on logs (14 days), ledger (30 days), doc cache (30 days, if used), and set `cleanupPeriodDays: 7` for Claude transcripts.
8. **Turn off pycache and temp spill** for the query process (L15, L16).
9. **Measure before choosing the live design.** A two-day spike: CQL plus direct GET on the real Cloud or DC instance, timing a realistic incident query set. If p95 is under the plan's 1 s target and the rate-limit cost is acceptable, the live design becomes a serious option, with its token caveat.

---

## 8. One-page summary: what writes, where, why, avoidable?

| # | Write | Target | Why | Avoidable? | Make it safe |
|---|---|---|---|---|---|
| a | Confluence (all) | Confluence | None needed | Already none (GET-only) | Test that sync client rejects non-GET; read-only scopes; view-only account |
| b | Production (k8s, cloud) | Prod | None in RAG path | Already none | Covered by infra design (RBAC, typed verbs), not this report |
| L1 | `index.sqlite` | Local | Local search corpus | No (local design) | Sync-only writer; `mode=ro` for queries; ACL; no sync root; rebuildable |
| L2 | Staging, `-journal`, `-wal`, `-shm`, temp | Local | SQLite and staging | Mostly | Rollback mode; delete on failure; atomic swap |
| L3 | Watermark, sync markers | Local (in L1) | Incremental sync | Could derive | Same transaction as upserts |
| L4 | Markdown cache | Local | Debug, grep | **Yes** | Remove; grep on SQLite; if kept, debug-only, 1-day TTL |
| L5 | Doc cache (phase 2) | Local | DOC quote checks | No (DOC checks need it) | Owner-only; TTL 30 days; allowlisted hosts |
| L6 | Evidence ledger | Local | Citations, verifier, audit | No | Own dir; redacted; 30-day TTL; the only query-time write |
| L7 | Sync logs | Local | Diagnosis | Reducible | Counts and IDs only; 14-day TTL |
| L8 | Confluence token | OS keychain | Sync auth | No | Keychain only; query server never reads it; scoped read token |
| L9 | Scheduler entry | OS | Daily sync | Yes | Run at MCP start if stale, or manual |
| L10 | Eval results and golden set | Repo or private dir | Go/no-go | No (location is the issue) | Gitignore results; keep postmortem cases private |
| L11 | Eval fixtures from infra | Local | Offline replay | Yes (redact at capture) | Redact before write; never commit |
| L12 | Claude transcripts | `~/.claude/projects` | Claude Code behaviour | No | `cleanupPeriodDays: 7`; device encryption |
| L13 | Reports | `reports/` | Deliverable | No | Gitignore; outside shared repo |
| L14 | Audit hook | Local | Audit | Yes (merge into L6) | One ledger |
| L15 | `__pycache__` | Repo | Python import | Yes | `PYTHONDONTWRITEBYTECODE=1`; gitignore |
| L16 | SQLite temp spill | Local temp | Large sorts | Yes | `temp_store=MEMORY` on query connection |

---

## 9. Conflicts and gaps found in the plan files

| # | Where | Issue | Suggested fix |
|---|---|---|---|
| 1 | 00 section 2 (C2, C6) and section 9.2 | Query servers write the ledger on every call, so "read-only at query time" is inaccurate as written | Restate as "read-only except the ledger append" (section 5.2) |
| 2 | 00 section 3 D2 and section 6 | Confluence side has no read-only identity requirement comparable to the K8s RBAC one. The plan says "read scope" but does not define it, and classic personal tokens inherit full user rights | Add a Confluence identity row: scoped read-only token plus view-only account |
| 3 | 00 section 2 and section 6 vs 04 section 4.8 | Token store: plan 00 says Credential Manager; plan 04 says keyring with Credential Manager. Consistent, but 04 has no fallback rule | Add "no plaintext fallback" rule |
| 4 | 00 section 2 vs 04 section 4.6 | Data folder names differ: `SRE-Copilot\` (00) vs `SRE-RAG\logs\` (04) | Use one root, `%LOCALAPPDATA%\SRE-Copilot\`, for everything |
| 5 | 00 section 5 and section 10 | Eval plan keeps "last accepted results file in the repo" (05 section 6) and the repo is "shareable from day one" (00 principle 7), but golden cases come from postmortems | Gitignore results; keep postmortem-derived cases in a private store |
| 6 | 00 section 5 (grep) | Model's Read and Grep over the Markdown cache duplicates the corpus and widens read exposure | Remove cache or deny model access to it |
| 7 | 04 section 4.5 vs 00 section 6 | 04 says reconcile weekly or daily; 00 settles on daily | Use daily (00) and update 04 |
| 8 | 04 section 4.3 vs 00 section 6 | 04 uses a 30-day first-run window; 00 corrects this to full backfill | Use full backfill (00). Note this is the largest first-run write |
| 9 | 05 section 7 | Logs "every tool call, args, result hash, and full result in a content-addressed folder". The full-result folder is a large local write of prod data | Store hash and redacted excerpt only; drop the full-result folder |
| 10 | 01 section 4.7 and 06 section 4.7 | Audit hook writes a second log in addition to the ledger | Merge (L14 into L6) |
| 11 | 04 section 3.3 | Cloud scoped-token wording is "use the narrowest scope"; no list of read scope names was verified | Look up scope names on the live Atlassian scopes page before implementation |

---

## 10. Sources and verification status

| Claim | Source | Status |
|---|---|---|
| `mode=ro` opens database read-only; `immutable=1` means read-only media, skips locking; wrong results or SQLITE_CORRUPT if file changes | [sqlite.org/uri.html](https://sqlite.org/uri.html) (fetched) | VERIFIED |
| Cloud scoped API tokens: scopes chosen at creation, 1 to 365 days, shown once, call `api.atlassian.com/ex/confluence/{cloudId}`. No separate read-only token type stated | [Atlassian support: scoped API tokens](https://support.atlassian.com/confluence/kb/scoped-api-tokens-in-confluence-cloud/) (fetched) | VERIFIED |
| Exact page-read scope names (for example `read:page:confluence`) | [Atlassian Confluence scopes](https://developer.atlassian.com/cloud/confluence/scopes-for-oauth-2-3lo-and-forge-apps/) returned 404 | UNVERIFIED |
| Scopes cannot be changed after creation | [Atlassian community](https://community.atlassian.com/forums/Confluence-questions/401-Unauthorized-Error-with-Scoped-API-Token/qaq-p/3185039) (search snippet) | UNVERIFIED |
| Scoped token limited by the holding account's Confluence permissions | [Atlan docs](https://docs.atlan.com/apps/knowledge-sources/confluence) (search snippet) | UNVERIFIED |
| 401s reported with read-only scoped tokens | Atlassian community threads (search snippets) | UNVERIFIED |
| `keyring` Windows backend stores credentials in Windows Credential Manager and needs pywin32 | [keyring Windows backend source](https://sources.debian.org/src/python-keyring/25.7.0-1/keyring/backends/Windows.py) (search snippet, not fetched) | UNVERIFIED-partial |
| `os.replace` atomic on POSIX; Windows behaviour with an open destination | [Python os docs](https://docs.python.org/3/library/os.html) (fetched, truncated before section) | UNVERIFIED for the atomic and Windows points |
| Claude Code transcripts stored plaintext for 30 days; `cleanupPeriodDays` | Plan 00 section 9.1, citing [data-usage](https://code.claude.com/docs/en/data-usage) | VERIFIED in plan (not re-fetched here) |
| WAL read-only readers may need `-shm`; `temp_store=MEMORY` pragma; `PYTHONDONTWRITEBYTECODE` | Memory of SQLite and CPython docs | UNVERIFIED |
| macOS and Linux data folders, Keychain, Secret Service, launchd, systemd, FileVault, LUKS | General knowledge | UNVERIFIED |
| Latency and rate-limit cost of live CQL search | Estimates from plan 04 section 3.4 | UNVERIFIED (must be measured on the instance) |

---

## 11. Items to verify on a real machine before building

1. Confirm the Confluence page-read scope names on the live Atlassian scopes page, and run one GET per endpoint with a read-only scoped token.
2. Confirm the scoped token's effective permissions with an account that is view-only in one test space.
3. Confirm Data Center PAT permission model (is there any narrowing?).
4. On Windows: open the index read-only in one process, attempt `os.replace` of the file from another process, and record the result.
5. Confirm rollback-journal read-only opens need no `-shm` on Windows.
6. Confirm `keyring` behaviour when no secure backend exists, and whether a plaintext fallback can be disabled.
7. Measure live CQL plus GET latency on the instance for 10 representative incident queries.
8. Check device encryption status on the laptop (plan 00 Q10).
