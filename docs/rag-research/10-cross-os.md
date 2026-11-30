# 10 - Cross-OS portability: runtime, packaging, scheduling, credentials, testing

Research date: 2026-11-16. Scope: macOS, Windows 11, Linux laptops; read-only AI SRE copilot made of local stdio MCP servers (runbook RAG over SQLite, read-only infra server, docs-fetch) plus a daily Confluence sync; host is GitHub Copilot; no hosted infrastructure.

Tags: **VERIFIED** = checked against an official page or a primary source in this session (search-result snippets count as verified only where noted). **UNVERIFIED** = from memory, a secondary source, or not checked.

---

## 1. Summary recommendation

1. **Language/runtime: Python 3.12+ managed by `uv`.** Use the official MCP Python SDK (v2 is now the stable line; v1.x is maintenance). It has the most mature path for SQLite (stdlib `sqlite3`), keyring, platformdirs and Atlassian/Confluence clients, and `uv` gives the team one install command on all three OSes, including Python itself. Caveat: a Python build must have FTS5 (see section 6); verify it in CI.
2. **Fallback / alternative: a single Go binary** built with the official MCP Go SDK (v1.7.0, Jul 27 2026, says it supports spec 2026-07-28). Best if zero-runtime install matters more than iteration speed. Kubernetes client-go is the reference client. Go gives the cleanest Windows/macOS/Linux distribution (one file per OS/arch), at the cost of a build pipeline with code signing and an update channel you have to build yourself.
3. **Not recommended as primary: Node/TypeScript with `npx`.** The TS SDK is solid (v2 stable line), but `npx` cold-start latency, and native SQLite bindings (better-sqlite3 / node:sqlite status) are a cross-OS risk we did not verify. Use it only if the team is already Node-first.
4. **Not recommended: containers as the default.** Docker Desktop requires a paid subscription above 250 employees or $10M revenue (VERIFIED), and Copilot's stdio MCP model wants a local process anyway. Containers add friction for little gain in a read-only local tool.
5. **Scheduling: do not depend on an OS scheduler.** Use a portable "sync-on-startup-if-stale" design inside the sync entrypoint (a last-success timestamp, a lock file, and a background run when older than ~24h), with an optional per-OS scheduler installed by a `sync install-schedule` command as a best-effort accelerator. Laptops sleep, so missed-run semantics differ per OS (section 4).
6. **Credentials: `keyring` 25.x** (macOS Keychain, Windows Credential Locker/Manager, Linux Secret Service / KWallet), with no environment-variable fallback. On headless Linux, the token is entered per run (getpass or stdin pipe), never stored, and background sync is disabled (section 5).
7. **Config/data: `platformdirs`** for all paths. Keep the SQLite index out of Desktop/OneDrive-synced folders (section 3).
8. **Testing: GitHub Actions matrix** on `windows-latest`, `macos-latest` (arm64), `ubuntu-latest`, plus an `ubuntu-24.04-arm` leg if arm64 Linux laptops matter (section 7).

---

## 2. Ranked options

### 2a. Implementation language / runtime

| Rank | Option | Cross-OS install friction | MCP SDK maturity | Kubernetes client | Stdio MCP from Copilot | Verdict |
|---|---|---|---|---|---|---|
| 1 | **Python 3.12+ + uv** (`uv tool install`) | Low. `uv` is a single static binary per OS, and `uv tool install` puts a venv per tool and links the executable. uv can also manage Python itself (`uv python install` - exact OS coverage UNVERIFIED). Windows copies rather than symlinks the executable (VERIFIED, uv docs). | Official Python SDK; v2.0.0 on PyPI says it supports spec 2026-07-28 and `pip install mcp` now installs 2.x (VERIFIED via PyPI listing snippet; v1.x is maintenance per 1.30.0 page). FastMCP inside the SDK. | Official `kubernetes` Python client - availability not checked this session (UNVERIFIED). Shelling out to `kubectl` is the simpler, read-only-friendly path. | Yes: Copilot launches `command`/`args` over stdio (VERIFIED, GitHub Copilot CLI docs and VS Code MCP docs). | **Recommended** |
| 2 | **Go single binary** | Lowest at runtime (one file, no interpreter). Needs signed/notarized builds for macOS and Windows SmartScreen friction (UNVERIFIED general knowledge), and an update channel. | Official Go SDK v1.7.0 (Jul 27 2026), says full 2026-07-28 support; roots, sampling and logging are deprecated on that revision (VERIFIED, newreleases.io and pkg.go.dev snippets). | client-go is the reference Kubernetes client (UNVERIFIED version this session). | Yes, stdio standard. | Strong fallback if you want no Python on laptops |
| 3 | **TypeScript/Node + npx** | Medium: Node install per laptop; `npx` cold starts; native SQLite addon prebuilds per OS need checking (UNVERIFIED). | Official TS SDK; v2 is the stable line, v1.x still patched (VERIFIED via ts.sdk.modelcontextprotocol.io snippet; release dates from third party, UNVERIFIED). | `@kubernetes/client-node` (UNVERIFIED this session). | Yes. | Viable if team is Node-first |
| 4 | **Rust single binary** | Low at runtime, high build cost for a team of this size. | Community SDKs only in our checks (UNVERIFIED). | `kube-rs` (UNVERIFIED). | Yes if implemented. | Not recommended now |
| 5 | **Containers (Docker Desktop)** | High: Docker Desktop licensing (section 2c), WSL2 dependency on Windows, file-mount and path translation pain for kubeconfig and cloud creds. | Any SDK inside the image. | Works, but kubeconfig and cloud creds must be mounted. | Possible via `docker run -i` over stdio, but adds a moving part. | Not recommended as default |

### 2b. Packaging / distribution to a team

| Rank | Method | macOS | Windows 11 | Linux | Notes |
|---|---|---|---|---|---|
| 1 | `uv tool install` from a pinned git tag or internal index, plus `uv tool upgrade` | Good | Good (uv must be installed; installer method UNVERIFIED for winget ID) | Good | VERIFIED: `uv tool upgrade <name>`, `--force` to override executable clobbering, install dir on PATH with `uv tool update-shell`. Git URL / private index install not covered by the fetched page (UNVERIFIED for specifics). |
| 2 | `pipx install` | Good | Good | Good | Same model as uv tool; fine as alternative (UNVERIFIED specifics this session). |
| 3 | Single Go binary via GitHub Releases | Good (signing needed) | Good (SmartScreen/AV friction possible, UNVERIFIED) | Good | Needs release automation. |
| 4 | Homebrew tap | Best | N/A | Good on Linuxbrew | Extra maintenance; optional sugar for macOS. |
| 5 | `npx` | Good | Good | Good | Only if TS chosen. |
| 6 | Docker image | Needs Docker Desktop or Colima | Needs Docker Desktop (license-gated) | Good with Docker Engine | Avoid as default. |

### 2c. Docker Desktop licensing (VERIFIED, docs.docker.com/subscription/desktop-license/)

- Free for businesses with **fewer than 250 employees AND less than $10 million annual revenue**.
- Paid subscription (Pro, Team or Business) required for professional use in larger organizations, government entities, or commercial use beyond the free tier limits.
- The page covers Docker Desktop; it does not say the Docker Engine/CLI alone is covered. It says the open-source Docker/Moby licensing terms "aren't changing" without stating them (VERIFIED wording).
- **Implication:** if the company is over either threshold, every engineer's Docker Desktop needs a paid seat. This is a strong reason not to make containers mandatory.

---

## 3. Per-OS gotchas

| Area | macOS | Windows 11 | Linux | Applies to all |
|---|---|---|---|---|
| Config/data dirs (use `platformdirs`) | `~/Library/Application Support/<app>`, `~/Library/Caches`, `~/Library/Logs` (UNVERIFIED specifics, platformdirs convention) | `%LOCALAPPDATA%\<app>` (AppData\Local), not Roaming, for a large SQLite index (UNVERIFIED) | `$XDG_DATA_HOME` / `~/.local/share`, `$XDG_CONFIG_HOME` / `~/.config` (UNVERIFIED) | Never hardcode paths; keep the index out of Desktop, Documents, OneDrive or Dropbox-synced folders (SQLite + sync clients = corruption risk, UNVERIFIED general advice). Our project lives under `Desktop\PROJECTS\...` and may be OneDrive-redirected, so verify before choosing the index path. |
| Path quirks | Case-insensitive FS default; `~` expansion is not automatic in JSON configs | `\` vs `/`; drive letters; reserved names (`CON`, `NUL`); MAX_PATH unless long-path support is enabled (UNVERIFIED on current Win11 defaults) | Case-sensitive | Use `pathlib` and `Path.resolve()`; never string-concatenate. Quote paths with spaces in configs ("SRE Support"). |
| Line endings and encoding | LF | CRLF is common in files saved by editors; Python `open()` defaults to the locale encoding (often cp1252 on Windows) | LF | Always pass `encoding="utf-8"` and `newline=""` where bytes matter. Normalize Confluence exports to LF before hashing. |
| Unicode | NFD filenames possible from some sources (HFS+ legacy; APFS preserves form) | Filenames are UTF-16 | UTF-8 usually | `unicodedata.normalize("NFC", ...)` on names and content used as keys. |
| Subprocess (kubectl, cloud CLIs) | Use argv arrays, `shell=False` (Python default for list args). `kubectl` from Homebrew may live in `/opt/homebrew/bin`, not on the GUI-launched Copilot PATH. | `kubectl.exe`, `az.cmd` and `gcloud.cmd` are batch wrappers; **do not** run them with `shell=False` assumptions (`.cmd` needs `cmd /c` or the resolved `.cmd` path). Use `shutil.which()` at startup. | Usually on PATH; snap/flatpak installs may have a different PATH. | Pass explicit `--kubeconfig` and `--context`; set a timeout on every call; capture stderr separately from stdout. |
| MCP stdio transport | stdout must carry only JSON-RPC; all logs to stderr (applies everywhere, but a stray `print()` on Windows breaks the same way) | Same; also watch for `\r\n` if any code path writes text-mode to stdout | Same | Set `PYTHONUTF8=1` or equivalent for the server process so Unicode output does not break framing (UNVERIFIED, Python 3.7+ UTF-8 mode behaviour). |
| Process lifecycle / signals | SIGTERM, SIGINT, and process groups work normally | No SIGTERM semantics; `TerminateProcess` is forced. Child processes (kubectl) can outlive the parent unless you use a Job Object. | SIGTERM/SIGKILL; `systemd` user units handle cleanup | Handle stdin EOF as the shutdown signal for stdio servers; use `try/finally` for lock-file release; treat lock files older than N minutes as stale. |
| Clock and sleep | launchd StartCalendarInterval jobs that were missed while asleep run on wake, coalesced (VERIFIED, Apple launchd.plist man page); a job whose time passes while the machine is off does not run after power-on unless configured (VERIFIED, Apple developer forums snippet) | Task Scheduler "Run task as soon as possible after a scheduled start is missed" = `StartWhenAvailable`, default delay about 10 minutes (VERIFIED, Microsoft docs snippet). Known side effect: on Windows 8.1 / Server 2012 R2, such tasks can restart the machine after reboot (VERIFIED, Microsoft support snippet). | systemd timers with `OnCalendar=` and `Persistent=true` run a missed calendar job at next activation (VERIFIED, systemd.timer man page). `Persistent=` does not apply to monotonic timers such as `OnUnitActiveSec=` (VERIFIED, man page). | Use wall-clock "last success" timestamps, not "every 24h" timers. |
| Keychain prompts | macOS Keychain may prompt the first time an unsigned/ad-hoc Python process reads an item. Plan a one-time prompt in the setup docs (UNVERIFIED specifics). | Credential Manager needs no prompt for the same user. | Secret Service requires a running D-Bus session and unlocked keyring (see section 5). | |
| Install prerequisites | Xcode CLT may be needed for some native wheels (UNVERIFIED; prefer wheels) | Long-path enable and Developer Mode are sometimes needed for uv/venv tooling (UNVERIFIED) | Build deps for keyring backends (`dbus-python` for KWallet, UNVERIFIED) | |

---

## 4. Scheduling the daily sync

### Options

| Option | Pros | Cons |
|---|---|---|
| launchd (macOS) | Native; runs missed calendar jobs on wake (VERIFIED) | Plist per user; must be installed by code; one more thing to debug |
| Task Scheduler (Windows) | Native; `StartWhenAvailable` gives catch-up (VERIFIED) | XML/COM API; `schtasks` quirks; restart side effect on old Windows (VERIFIED) |
| systemd user timer (Linux) | `Persistent=true` catch-up (VERIFIED); `loginctl enable-linger` for logged-out runs (UNVERIFIED specifics) | Not on every distro's desktop default; cron fallback needed on non-systemd systems (UNVERIFIED) |
| cron | Simple | No catch-up; not on macOS launchd as-is; poor laptop-sleep behaviour |
| **Sync-on-startup-if-stale (recommended primary)** | One code path on all OSes; catch-up is natural (runs when the laptop next has a server start, or on first query after 24h); no OS-specific scheduler setup | Only runs when the copilot is used; needs a lock file and a background thread; the first query after a stale period is slower unless sync is async |

### Recommended design

- The sync job records `last_success_utc` in a small state file in the platformdirs data dir.
- On MCP server start (and on a periodic check while running), if `now - last_success > 24h`, start the sync in a background process/thread with a lock file. Queries against the existing index keep working during sync (SQLite WAL mode, UNVERIFIED specifics).
- Optional: `sync install-schedule` writes the per-OS scheduler entry (launchd / Task Scheduler / systemd timer) as an accelerator. It is not required for correctness.
- Expose `sync status` so engineers can see staleness; the copilot can surface "index is N days old" in answers.

---

## 5. Credentials via OS keychains

| Platform | Backend (via `keyring`) | Notes |
|---|---|---|
| macOS | Keychain | VERIFIED: listed as recommended backend. Expect a first-run prompt (UNVERIFIED specifics). |
| Windows 11 | Windows Credential Locker/Manager backend | VERIFIED: keyring page lists "Windows Credential Locker". The exact store name used by the backend should be checked on a real machine (UNVERIFIED nuance). |
| Linux (desktop) | Freedesktop Secret Service via `secretstorage` (GNOME Keyring, KeePassXC, etc.) | VERIFIED: needs `secretstorage`. |
| Linux (KDE) | KWallet via `dbus-python` | VERIFIED: `dbus-python` often fails to install via pip; system package recommended. |
| Headless Linux / CI / WSL | No Secret Service by default | VERIFIED: keyring docs describe starting D-Bus and `gnome-keyring-daemon --unlock` manually; the app must run in the same D-Bus session. Not a good default for laptops. |
| `keyrings.alt` | Plaintext/encrypted file fallback (third party, possibly insecure) | VERIFIED: keyring docs call it opt-in and possibly insecure. Do not enable silently. |
| Null backend | Stores nothing | VERIFIED: `PYTHON_KEYRING_BACKEND=keyring.backends.null.Keyring` or `keyring --disable`. Use to detect "no keychain" and fail with a clear message. |

Recommended policy:
- Primary: `keyring` with a service name like `sre-copilot-confluence`.
- Headless fallback (Linux, WSL, servers): no stored token. Run `sre-copilot sync` with the token entered by getpass or piped on stdin for that run only. Background sync is disabled when the keyring backend is null. CI runs no live sync and needs no token. The tool never reads the token from an environment variable.
- Never write tokens into MCP JSON configs (the VS Code `mcp.json` and Copilot CLI `mcp-config.json` both support `env`, which is plaintext on disk, VERIFIED for `env` in Copilot CLI docs). Reference a credential-helper command instead, or let the server read the keychain itself.
- Read-only infra server: prefer kubeconfig and cloud CLI profiles already on the laptop; do not copy credentials into the app's store.
- Lock-file and token-file permissions: on POSIX, `0600`; on Windows, the ACL inherited from `%LOCALAPPDATA%` (UNVERIFIED specifics).

---

## 6. SQLite FTS5 and sqlite-vec

### FTS5
- **Status: UNVERIFIED for Windows python.org builds.** Searches found that the Windows installer bundles its own SQLite (e.g., 3.42.0 in 2023, 3.49.1 in a later commit, VERIFIED via python-checkins snippets), and that older 3.3 Windows binaries lacked FTS (VERIFIED, 2014 python-list thread). Whether the current bundled build has `ENABLE_FTS5` was not confirmed.
- **Action:** add a startup self-check and a CI test on all three OSes:
  ```python
  import sqlite3

  con = sqlite3.connect(":memory:")
  con.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
  ```
  and `PRAGMA compile_options`. If FTS5 is missing, fall back to a bundled SQLite (`pysqlite3-binary` or `apsw` - availability per OS UNVERIFIED).

### sqlite-vec
- **VERIFIED (PyPI, latest stable 0.1.9, released Mar 31 2026):** wheels for `win_amd64`, `manylinux_2_17_x86_64`, `manylinux_2_17_aarch64`, `macosx_11_0_arm64`, `macosx_10_6_x86_64`. Tagged `py3-none`, so any Python 3 interpreter is fine at the wheel level.
- Python minimum version not stated on the page (UNVERIFIED).
- The loadable-extension requirement: Python must be built with `--enable-loadable-sqlite-extensions` (VERIFIED, third-party fork README snippet). Python.org builds: UNVERIFIED for this flag. Test with `conn.enable_load_extension(True)` in CI.
- 0.1.10a4 (May 18 2026) is a pre-release only (VERIFIED).
- **Recommendation:** start with FTS5 keyword/BM25 search (no extension needed) for runbook RAG; add sqlite-vec only if embedding quality measurably improves recall. Make vector search optional so the install does not fail on a platform without loadable extensions.

---

## 7. Testing across OSes in CI (GitHub Actions)

Verified labels (VERIFIED, docs.github.com runners reference):

| Need | Label |
|---|---|
| Linux x64 | `ubuntu-latest` (also `ubuntu-24.04`, `ubuntu-26.04`) |
| Linux arm64 | `ubuntu-24.04-arm`, `ubuntu-26.04-arm` |
| Windows x64 | `windows-latest` (also `windows-2025`, `windows-2025-vs2026`, `windows-2022`) |
| Windows arm64 | `windows-11-arm`, `windows-11-vs2026-arm` |
| macOS arm64 | `macos-latest` (currently macOS 26 arm64 per the docs; `macos-15` pins 15) |
| macOS Intel | `macos-15-intel`, `macos-26-intel` |

Suggested matrix: `os: [ubuntu-latest, windows-latest, macos-latest]`, plus `ubuntu-24.04-arm` if arm64 Linux is supported. Pin image labels (e.g., `macos-15`, `windows-2025`) for reproducibility rather than `-latest`, because labels migrate (VERIFIED: GitHub changelog on image migrations, May/June 2026 snippets, status of those dates UNVERIFIED).

Tests to include:
- FTS5 self-check (section 6) and sqlite-vec load test if enabled.
- keyring round-trip with a test service name; skip with a clear message when the null backend is active (Linux CI).
- Path tests on backslash and Unicode inputs; CRLF round-trip for Confluence content.
- Subprocess tests with a fake `kubectl`/`az` on PATH, including the Windows `.cmd` case.
- Stdio MCP handshake test: spawn the server, send `initialize`, assert stdout is only JSON-RPC.
- Sync lock and stale-detection tests; simulate clock jumps.
- Install test: `uv tool install .` into a clean environment and run `--help` on each OS.

---

## 8. Install and update story for a team

1. **Prerequisite (once per laptop):** install `uv` (macOS: `brew install uv` or the standalone installer; Windows: standalone installer or winget - winget ID UNVERIFIED; Linux: standalone installer). Pin the uv version in the README.
2. **Install:** `uv tool install "sre-copilot @ git+https://<internal-git>/sre-copilot@v0.3.0"` (or from an internal index). Installs the entrypoints with their own venv. Make sure the uv tool directory is on PATH (`uv tool update-shell`, VERIFIED).
3. **Configure Copilot:**
   - VS Code: `.vscode/mcp.json` with a top-level `servers` object and `"type": "stdio"`, `command`, `args` (VERIFIED, VS Code MCP reference).
   - Copilot CLI: `~/.copilot/mcp-config.json` with a top-level `mcpServers` object (VERIFIED). The CLI does **not** read `.vscode/mcp.json` (VERIFIED). Ship a `sre-copilot init` that writes both, with absolute paths to the installed executables (PATH differences between GUI-launched and terminal-launched apps are a known risk, UNVERIFIED specifics).
   - Copilot CLI project-level files: `.mcp.json` or `.github/mcp.json`; project servers load only after folder trust (VERIFIED).
4. **Credentials:** `sre-copilot auth confluence` stores the token via keyring; headless: per-run token entry only (section 5).
5. **Sync:** runs on server start if stale; `sre-copilot sync status` to inspect; optional `sre-copilot sync install-schedule`.
6. **Update:** `uv tool upgrade sre-copilot` (VERIFIED). Index schema migrations run on start with a backup of the old DB file. Pin a version range in the install instructions.
7. **Uninstall:** `uv tool uninstall sre-copilot`; delete the platformdirs data dir and the keyring entry (documented).

---

## 9. Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Copilot config split (VS Code `servers` vs CLI `mcpServers`) causes "works in one host only" | Medium | Generate both via `init`; document; test both in CI with a config-parse test. |
| FTS5 or loadable-extension missing in a team member's Python build | High | Startup self-check; ship bundled SQLite fallback; CI matrix. |
| keyring fails silently on headless Linux or WSL | Medium | Null-backend detection, explicit error, per-run token entry; no env-var path. |
| Windows `.cmd` wrappers for cloud CLIs break under `shell=False` | Medium | Resolve with `shutil.which`, invoke via `cmd /c` only when necessary, test on Windows. |
| SQLite index in a OneDrive/Dropbox folder corrupts | High | Store the index under platformdirs, not Desktop/Documents; warn in `doctor`. |
| Sync runs while the index is being queried | Medium | WAL mode, atomic swap of a new index file (UNVERIFIED specifics), lock file. |
| Docker Desktop licence if containers are later required | Medium | Keep containers optional; check thresholds (250 employees, $10M). |
| MCP SDK major version churn (Python v2 now default on `pip install mcp`) | Medium | Pin `mcp>=2,<3` (or the exact version) and test handshake in CI. |
| Labels for GitHub-hosted runners migrate | Low | Pin image labels. |
| Unsigned binaries (only if Go chosen) trigger Gatekeeper/SmartScreen | Medium | Code-sign/notarize; UNVERIFIED specifics. |
| Clock/sleep semantics differ; "daily" can run late or twice | Low | Wall-clock last-success logic, not timers. |

---

## 10. Source URLs

- MCP Python SDK (PyPI 1.29.1 / 1.30.0 / 2.0.0 listings, via search snippets): https://pypi.org/project/mcp/1.29.1/ , https://pypi.org/project/mcp/1.30.0/ , https://newreleases.io/project/pypi/mcp/release/2.0.0
- MCP Go SDK v1.7.0 notes: https://newreleases.io/project/github/modelcontextprotocol/go-sdk/release/v1.7.0-pre.1 and https://pkg.go.dev/github.com/modelcontextprotocol/go-sdk@v1.7.0
- MCP TypeScript SDK v2 docs: https://ts.sdk.modelcontextprotocol.io/v2/
- sqlite-vec on PyPI (fetched): https://pypi.org/project/sqlite-vec/
- keyring on PyPI (fetched): https://pypi.org/project/keyring/
- Docker Desktop license (fetched): https://docs.docker.com/subscription/desktop-license/
- GitHub Copilot CLI MCP config (fetched): https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers
- VS Code MCP configuration reference: https://code.visualstudio.com/docs/agents/reference/mcp-configuration
- uv tools (fetched): https://docs.astral.sh/uv/concepts/tools/
- GitHub-hosted runners (fetched): https://docs.github.com/en/actions/reference/runners/github-hosted-runners
- GitHub Actions image migrations (changelog snippet): https://github.blog/changelog/2026-05-14-github-actions-upcoming-image-migrations
- Apple launchd.plist / Scheduling Timed Jobs (search snippets): https://developer.apple.com/library/prerelease/content/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/ScheduledJobs.html , https://developer.apple.com/forums/thread/52369
- systemd.timer man page (search snippets): https://manpages.debian.org/buster/systemd/systemd.timer.5.en.html
- Windows Task Scheduler StartWhenAvailable (search snippets): https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-server-2008-r2-and-2008/cc722178(v=ws.11) , https://technet.microsoft.com/en-us/library/cc722178
- Python Windows installer SQLite updates (search snippets): https://www.python.org/pipermail/python-checkins/2023-May/182848.html , https://www.python.org/pipermail/python-list/2014-January/815630.html
- sqlite-vec fork README (loadable extensions note, search snippet): https://github.com/vlasky/sqlite-vec

## 11. Open items to verify before committing to the stack

1. Run `PRAGMA compile_options` on a Windows 11 and macOS Python 3.12+ install for `ENABLE_FTS5` and `ENABLE_LOAD_EXTENSION`.
2. Confirm the official `kubernetes` Python client and client-go versions and whether read-only RBAC is enough for the infra server.
3. Confirm the `uv` winget package ID and the Windows install path for the Copilot CLI and VS Code MCP servers.
4. Confirm Windows keyring backend store name and whether macOS prompts appear for the team's signing setup.
5. Confirm where the project folder syncs (OneDrive redirect for Desktop?) before choosing the index location.
