# 04 - Confluence Ingestion and Daily Sync Plan

Scope: keep a local, read-only runbook index current on a Windows 11 laptop, using the engineer's own personal token. Covers Confluence Cloud and Data Center.

Research date: 2026-11-16. Verified sources are cited inline. Items marked **[unverified]** came from memory or from a source that did not confirm them, and must be checked on a real instance before implementation.

---

## 1. Summary recommendation

1. **Build a small custom Python sync job, not a third-party loader.** It is about 300 lines, uses plain `requests`, and talks to two backends behind one adapter interface. Cloud and Data Center differ enough in auth, body formats, and CQL behavior that a generic loader would hide the parts you need to control.
2. **Select pages with a label (`runbook`) plus a space allow-list.** Page IDs are the stable key. Store the version number with each page so re-indexing is idempotent.
3. **Use a two-tier sync.** A cheap incremental pass runs daily (changed pages since the last watermark). A periodic reconcile pass (weekly, or daily if cheap) lists all IDs under the selected labels and deletes anything gone from the index. Incremental passes cannot see deletions, so the reconcile is required.
4. **Convert Data Center pages from `body.export_view` (rendered HTML) and Cloud pages from `storage` or `atlas_doc_format`** to Markdown with a converter you control. Keep macros as placeholders with their name and parameters, not raw XML.
5. **Schedule with Windows Task Scheduler**: a daily trigger with "Run task as soon as possible after a scheduled start is missed" enabled, plus a staleness check when the MCP server starts (sync in the background if the index is older than 24 hours).
6. **Store the token in Windows Credential Manager** (via the Python `keyring` library), never in a file in the repo or in `.env`. Cloud personal tokens expire within 365 days, so the job must detect a 401 and surface a clear "rotate token" message.

Ranked options are in section 2. Pipeline design is in section 4.

---

## 2. Ranked options

| Rank | Option | What it is | Pros | Cons | Verdict |
|---|---|---|---|---|---|
| 1 | **Custom thin sync (Python, `requests`)** | Own adapter for Cloud (v2 + v1 CQL) and DC (v1 content/search), SQLite state, own converter | Full control over incremental logic, deletions, metadata, and macro handling. Easy to test. Works with personal tokens. No hidden write paths. | You own the converter and retry logic (~300 LOC). Must track API changes yourself. | **Recommended** |
| 2 | **`confluence-markdown-exporter`** (Spenhouet, PyPI and GitHub, MIT) | Exports Confluence pages to Markdown files, with attachments and metadata | Mature converter with macro handling; installable via pip or Homebrew. Good as a reference or as the converter inside option 1. | Built for export, not incremental sync. Single-maintainer project (per one third-party blog; not verified against the contributor list). Check commit history before depending on it. | Use as converter library or reference. Verify maintenance first. |
| 3 | **LlamaIndex / LangChain Confluence loaders** | Framework loaders that pull pages into documents | Quick start. Each framework supports Cloud via personal token. | Loader behavior and incremental support vary by version. Pulls heavy framework dependencies. Often lacks deletion detection and version-based skipping. Converter quality varies. | Only if you already use the framework for the RAG layer. Still needs your own state and reconcile. |
| 4 | **Atlassian Rovo MCP server** (official, Cloud only) | Cloud-hosted MCP with Confluence read/search tools | Official, maintained by Atlassian. Auth via OAuth 2.1 or API token. | **Cloud only**, so it fails the Data Center requirement. Cloud-hosted: the requirement is local and read-only with no hosted infra. Data is fetched through Atlassian's hosted endpoint, which may conflict with the "everything runs locally" goal. Fetches on demand rather than building a local index. | Not a sync pipeline. Could be a fallback for ad hoc Cloud lookups, but do not use it as the index source. |
| 5 | **`sooperset/mcp-atlassian`** (community, local MCP) | Local MCP server supporting Cloud and Server/Data Center | Local process, supports both editions, personal tokens and PATs. | Community project; API surface and maintenance need checking. Still an on-demand tool, not a sync engine. | Consider as a reference for DC endpoint usage. Do not treat it as the ingestion pipeline. |

**Why custom wins:** the hard parts (watermarks, deletion reconcile, idempotent versioned upserts, macro-aware conversion, and Windows scheduling) are the same whichever library you use. Libraries cover conversion only. Writing the sync loop yourself keeps it auditable, which matters for a tool an SRE trusts during incidents.

---

## 3. API facts (what each backend gives you)

### 3.1 Confluence Cloud

- **v2 REST API** (`/wiki/api/v2/...`): cursor-based pagination. You pass `limit` and `cursor`, and the next URL comes in the `Link` header or `_links.next`. Endpoints include `GET /pages`, `GET /pages/{id}`, `GET /spaces/{id}/pages`, `GET /labels/{id}/pages`. [Source: https://developer.atlassian.com/cloud/confluence/rest/v2/intro/ ; https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-page/]
- **v2 gaps [unverified in detail]:** The fetched pages did not show whether v2 `GET /pages` supports a modified-since filter or `sort=modified-date`, nor the `limit` maximum. Check the OpenAPI spec linked from the v2 docs before relying on either. One third-party guide says CQL search remains on v1. [Source: https://www.activepieces.com/blog/confluence-api-cloud-rest-v2-vs-v1-2026-guide.md, third-party, not verified against Atlassian]
- **v1 CQL search** (`GET /wiki/rest/api/content/search?cql=...`): needed for label + space + date filtering in one query. Date syntax: `lastmodified >= "2026-11-15 00:00"`; supported formats are `yyyy-MM-dd`, `yyyy-MM-dd HH:mm`, and the slash variants. Operators: `= != > >= < <=`. Results are relative to the **Confluence server time zone by default**. [Source: https://developer.atlassian.com/cloud/confluence/advanced-searching-using-cql/]
- **Expand caveat:** on v1 search, `expand=body.storage.value` capped results at 50 even when `limit` was higher. Drop the body expand from the search call and fetch bodies separately. [Source: same CQL page]
- **Community reports (forum, not official):** CQL date filters behaved oddly on Cloud (timezone mismatch, "search manager unable to execute" errors, and search indexing lag where pages were visible via REST but not yet via CQL). Treat CQL as a candidate list, and verify with a direct `GET /pages/{id}` before trusting it. Sources: https://community.atlassian.com/t5/Confluence-questions/Syntax-for-lastModified-doesn-t-appear-to-do-what-I-think-it/qaq-p/1774768 ; https://community.developer.atlassian.com/t/rest-api-content-search-by-lastmodified-does-not-work/40055

### 3.2 Confluence Data Center

- **Endpoint:** the v1 content API, `GET /rest/api/content/search?cql=...&limit=&start=`. Offset pagination with `start`/`limit`. Use `Link`/`size` to detect the last page. [Source: https://developer.atlassian.com/server/confluence/confluence-server-rest-api/]
- **Known issue:** a Server-era Jira report says offset pagination may not terminate at the end of results when counts exceed 200. Verify with a test query on your instance, and stop on an empty page as well as on `size < limit`. [Source: https://jira.atlassian.com/browse/CONFSERVER-95396]
- **CQL date filter works on DC** (a community post reports a personal-space `lastModified > "date"` query working on DC where Cloud failed). Verify on your instance. [Source: https://community.atlassian.com/forums/Confluence-questions/CQL-search-with-personal-space-works-on-Data-Center-but-fails-on/qaq-p/3191360]
- **Rate limiting on DC** is admin-configured per node. No default numbers were confirmed from Atlassian. Read the admin rate-limit page for your version and back off on 429. [Source: https://confluence.atlassian.com/doc/improving-instance-stability-with-rate-limiting-992679004.html]

### 3.3 Authentication

| Edition | Credential | Header | Lifetime and limits | Source |
|---|---|---|---|---|
| Cloud | Personal API token, with account email | `Authorization: Basic base64(email:token)` | New tokens default to 1 year; can be set to 1 to 365 days. Scoped tokens are recommended and must call `api.atlassian.com/ex/confluence/{cloudId}` instead of the site URL. Tokens are shown once. | https://support.atlassian.com/atlassian-account/docs/manage-api-tokens-for-your-atlassian-account/ |
| DC 7.9+ | Personal access token (PAT) | `Authorization: Bearer <token>` | Max expiry default 365 days; max 10 tokens per user (admin-configurable). Expired tokens cannot be reactivated. Expiry warning 5 days before. Creatable via UI or `POST /rest/pat/latest/tokens`. | https://confluence.atlassian.com/enterprise/using-personal-access-tokens-1026032365.html |

Both are the engineer's own credentials, which fits the constraint. Access is bounded by that user's permissions, so the index contains only what that engineer can read. Verify whether each token inherits the creating user's permissions on your instance, as the Cloud docs did not state it explicitly.

### 3.4 Rate limits (Cloud)

- Points-based quota per hour, reset at the top of each UTC hour. Global default pool is 65,000 points/hour; a base 1 point per request plus object costs (pages, spaces, attachments +1; users and permission reads +2). Writes cost the base 1.
- Per-tenant pools exist, by review only.
- On 429: retry only idempotent requests, and only when `Retry-After` is present. Use exponential backoff with jitter.
- Headers: `X-RateLimit-NearLimit` (true below 20% remaining), `RateLimit-Reason`.
- Enforcement for points-based limits on Jira and Confluence Cloud apps began **March 2, 2026**.
- Source: https://developer.atlassian.com/cloud/confluence/rate-limiting

For a single engineer's daily sync of a few thousand pages, the quota is not a practical constraint. The concern is bursts during a full backfill. Throttle to a small concurrency (1-2 requests) and honor `Retry-After`.

### 3.5 Body formats

- **Cloud:** `storage` (XML-like, macros as `ac:structured-macro`, attachments as `ri:attachment`, page links as `ri:page`, code as `ac:parameter language`) and `atlas_doc_format` (ADF JSON). Storage is easier to map to Markdown with a parser. [Source: https://developer.atlassian.com/cloud/confluence/confluence-storage-format/ ; the fetch returned 404, so this link is from search results and **should be checked**.]
- **DC:** `body.storage` and `body.export_view` (rendered HTML with macros expanded). `export_view` is usually the best input for a Markdown converter because macro output is already resolved, though you lose macro names. Use storage when you need macro names for placeholders.
- **Recommended:** fetch `storage` for both editions, plus `export_view` on DC only if the rendered text is needed. Map macros by name in the converter.

### 3.6 Tooling status (verified where noted)

- **Atlassian Rovo MCP server**: official, Cloud-only, GA. Search results disagreed on the GA date and the endpoint URL (one source gives `https://mcp.atlassian.com/v1/mcp/authv2`, another `https://mcp.atlassian.com/v2/mcp`). Check Atlassian's current docs before configuring. Sources: https://developer.atlassian.com/cloud/rovo-mcp/ ; https://developer.atlassian.com/cloud/rovo-mcp/changelog/
- **confluence-markdown-exporter** (Spenhouet): MIT, on PyPI and Homebrew. Latest version seen is 5.1.1 in search; the page did not show a date, so check the GitHub release history. Source: https://github.com/Spenhouet/confluence-markdown-exporter ; https://pypi.org/project/confluence-markdown-exporter/
- **Credential storage**: Windows Credential Manager is the right store. The fetched Microsoft page was Credential Guard, not Credential Manager, so the claim below is **[unverified against a fetched source]**. Python `keyring` uses it on Windows.

---

## 4. Pipeline design

### 4.1 Data model (SQLite, local file under the user profile)

```
pages(
  page_id      TEXT PRIMARY KEY,   -- stable across moves and renames
  backend      TEXT,               -- 'cloud' | 'dc'
  space_key    TEXT,
  title        TEXT,
  version      INTEGER,            -- page version number; the idempotency key
  last_modified TEXT,              -- ISO 8601, UTC
  author       TEXT,
  url          TEXT,               -- web UI link
  parent_id    TEXT,               -- hierarchy
  ancestors    TEXT,               -- JSON array of ancestor titles/ids
  labels       TEXT,               -- JSON array
  content_hash TEXT,               -- sha256 of converted Markdown
  indexed_at   TEXT,
  deleted      INTEGER DEFAULT 0
)
sync_state(key TEXT PRIMARY KEY, value TEXT)  -- 'watermark', 'last_full_reconcile', 'last_success'
sync_log(run_id, started_at, finished_at, status, counts_json, error)
```

Chunks and embeddings live in the RAG store, keyed by `page_id`. Every chunk carries `page_id`, `version`, `chunk_index`, `url`, `space_key`, `labels`, `last_modified`, `author`, `ancestors`.

### 4.2 Selection

- Include pages with label `runbook` (configurable) **in an allow-list of spaces**. Labels are set by authors, so the allow-list is a second guard against stray pages.
- Exclude `status != current` (drafts, trashed). Cloud: pass `status=current` where supported. DC: CQL `type = page and space in (...) and label = "runbook"`.
- Always store `page_id`. Titles change; IDs do not.

### 4.3 Incremental sync (daily)

Pseudocode:

```
run_incremental(backend):
  watermark = state.get('watermark') or (now - 30 days)   # first run = bounded backfill
  window_end = now_utc - 5 minutes                         # guard against indexing lag
  cql = f'type = page and label = "runbook" and space in ({spaces}) ' \
        f'and lastmodified >= "{fmt(watermark - 1 hour)}" and lastmodified <= "{fmt(window_end)}"'
  # overlap by 1 hour: upserts are idempotent, so overlap is cheap and covers time zone drift

  for page_summary in paginate_search(cql):           # cursor (Cloud v2) or start/limit (DC)
      page = get_page(page_summary.id, expand=storage, version, labels, ancestors)  # direct fetch
      if page.version == db.version(page.id) and page.content_hash_ok:
          continue                                    # already indexed at this version
      md = convert_to_markdown(page)                  # section 4.4
      chunks = chunk(md, by_heading=True, max_tokens=...)
      with db.transaction():
          rag.delete_where(page_id=page.id)           # remove old chunks first
          rag.insert(chunks with metadata)
          db.upsert(page, version=page.version, content_hash=sha256(md))
  state.set('watermark', window_end)
  state.set('last_success', now)
```

Notes:

- The direct `get_page` after each CQL hit is intentional. It avoids the expand-caps-at-50 problem and gives the current version even when search indexing lags.
- A page that falls outside the watermark window but was moved or relabeled is caught by the reconcile pass.
- Upsert is keyed on `(page_id, version)`. Re-running the same window produces no duplicate chunks.

### 4.4 Converting to Markdown

- Headings, paragraphs, lists, tables: map to GFM. Tables with merged cells become HTML tables or a flattened text block with a note.
- Code blocks: `ac:structured-macro name="code"` with `language` parameter → fenced block with language.
- Panels, info/warning/note: map to blockquote with a leading label (`> **Warning:** ...`). These are often where runbook warnings live, so do not drop them.
- Expand macros: render as a `<details>` section or a heading plus content.
- Images and attachments: do not embed. Store the attachment filename and a link to the page. Optionally download text attachments (logs, `.md`, `.txt`) if the RAG layer needs them. Skip binaries.
- Unknown macros: emit `[macro: name, params]` and keep the body text if present. Log the macro name to a counter so you can see what to handle next.
- User mentions and page links: resolve page links to titles and URLs, so cross-references stay useful.
- Output one Markdown file per page under the local cache (for debugging), with front matter: `page_id`, `version`, `title`, `space`, `url`, `labels`, `ancestors`, `last_modified`, `author`.

### 4.5 Reconcile pass (weekly, daily if cheap)

Incremental sync cannot detect deletions, moves that do not bump version, or label removals. Reconcile:

```
run_reconcile(backend):
  live_ids = set()
  for page_summary in paginate_search(f'type = page and label = "runbook" and space in ({spaces})'):
      live_ids.add(page_summary.id)                   # IDs only, no body expand
  indexed_ids = db.ids(backend, deleted=0)
  for pid in indexed_ids - live_ids:
      rag.delete_where(page_id=pid)
      db.mark_deleted(pid)
  for pid in live_ids - indexed_ids:
      enqueue(get_page(pid))                          # newly labeled pages
  for pid in live_ids & indexed_ids:
      check version via cheap get; if changed, enqueue
```

For a few thousand pages, the ID listing is a few dozen requests. Reconcile also re-checks `ancestors` and `labels` for pages whose hierarchy changed (moves), updating metadata without re-chunking unless content changed.

### 4.6 Failure handling and logging

- **Per request:** retry on 429 and 5xx with `Retry-After` and jittered exponential backoff (max 4 retries). Do not retry non-idempotent calls.
- **Per page:** catch errors per page, log `page_id` and reason, continue. A single broken page must not stop the run. Store `last_error` in the pages table.
- **Per run:** write a `sync_log` row. Do not advance the watermark if any page failed transiently; instead, keep failed IDs in a retry queue. Advance only when all pages succeed or are marked permanently failed.
- **Auth failure (401/403):** stop the run, log "token invalid or expired", and write a Windows toast or a file flag the MCP server reads so the user sees it in Claude Code.
- **Logs:** rotating file under `%LOCALAPPDATA%\SRE-RAG\logs\`. Never log token values, request headers, or page bodies. Log page IDs, versions, and counts.

### 4.7 Scheduling on Windows

Two triggers, both calling the same script:

1. **Task Scheduler, daily** (e.g. 07:30 local). Enable **"Run task as soon as possible after a scheduled start is missed"**, so a laptop that was off or asleep runs the task at next wake/login. Also set "Start the task only if the computer is on AC power" to off (or on, if you prefer) and "Run only if network connection is available" to on. [The exact setting names are from memory, not verified against a fetched source; the fetched Microsoft Task Scheduler page was an overview only. Verify in the Task Scheduler UI.]
2. **Staleness check at MCP server start.** On startup, read `sync_state.last_success`. If older than 24 hours, spawn the sync as a detached background process and report "index syncing" in the MCP status. This covers the case where Task Scheduler's catch-up did not fire or the task is disabled.

Keep the scheduled task running under the engineer's own Windows account (not SYSTEM), so the token in Credential Manager is accessible.

### 4.8 Token storage

- Store the token with `keyring` under service name `sre-rag-confluence`, username = site URL. On Windows this uses Windows Credential Manager. [Library behavior from memory, verify.]
- Never put the token in `.env`, settings files, the repo, or the index.
- Prompt once via a setup command (`sync --set-token`) that reads with `getpass`, not from argv, so the token does not appear in shell history.
- Set a calendar reminder for the token expiry date. Cloud tokens can be created with a 1-365 day lifetime; DC PATs default to a 365-day max.
- Use the narrowest scope Cloud tokens allow (read-only Confluence scopes).

---

## 5. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| CQL time-zone mismatch on Cloud (server time zone, not UTC) | Missed or duplicated pages in incremental window | Overlap window by 1 hour; upserts are idempotent. Weekly reconcile catches the rest. Test with a page edited at a known time. |
| CQL indexing lag (page visible via REST, not yet via search) | Edits missed for a few hours | Watermark stops 5 minutes before now; reconcile pass covers the remainder. |
| Deletions and label removals not seen by incremental sync | Stale or deleted runbooks answered as current (**high risk for SRE answers**) | Weekly full ID reconcile; prefer daily if cheap. Surface "last reconciled" in MCP answers. |
| Expand caps results at 50 on CQL | Silent truncation | Search without body expand, fetch each page directly. |
| DC offset pagination may not terminate correctly | Infinite loop or missed pages | Stop on empty page and on `size < limit`; cap total iterations; test on instance. |
| Macro conversion loses content (panels, expand, custom macros) | Runbook warnings missing from answers | Map known macros; log unknown macro names; review a sample of converted pages per space. |
| Token expiry (Cloud up to 365 days, DC PAT default 365) | Silent sync failure | 401 → clear error and status flag; calendar reminder. |
| Rate limit (Cloud points-based since March 2026) during full backfill | 429s, partial index | Concurrency 1-2; honor Retry-After; backfill in windows across days. |
| Permissions: engineer sees pages others cannot, and the index inherits this | Index exposes content to anyone who reads the local index | Index stays local, per-user; do not share the database. Keep the index file under the user profile with default ACLs. |
| Stale or abandoned third-party converter | Breaks on Confluence format changes | Keep converter behind one module; pin versions; own the sync loop. |
| Task Scheduler does not run while laptop is off | Index up to a day stale | Catch-up setting + MCP staleness check on start. |
| Confluence instance upgrade changes API (v1 deprecation) | Breakage | Pin to documented v2 endpoints where available; keep v1 use confined to CQL search. |

## 6. Open questions to verify on a real instance

1. Does Cloud v2 `GET /pages` support a modified-since filter or `sort=modified-date`, and what is the `limit` max? (Check the OpenAPI spec.)
2. Does the Cloud CQL `lastmodified` filter respect the server time zone on your site? Test with a known edit time.
3. DC: confirm the `limit` ceiling and the last-page behavior for `/rest/api/content/search`.
4. Does a personal token inherit exactly the creating user's permissions on both editions?
5. Confirm the Task Scheduler setting names on your Windows build.
6. Confirm `confluence-markdown-exporter` commit activity in the last 6 months before adopting it as a converter.

## 7. Sources

- Cloud rate limiting: https://developer.atlassian.com/cloud/confluence/rate-limiting
- Cloud CQL search: https://developer.atlassian.com/cloud/confluence/advanced-searching-using-cql/
- Cloud v2 intro: https://developer.atlassian.com/cloud/confluence/rest/v2/intro/
- Cloud v2 pages group: https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-page/
- Cloud API tokens: https://support.atlassian.com/atlassian-account/docs/manage-api-tokens-for-your-atlassian-account/
- Cloud storage format (not fetched, 404 on attempt): https://developer.atlassian.com/cloud/confluence/confluence-storage-format/
- DC personal access tokens: https://confluence.atlassian.com/enterprise/using-personal-access-tokens-1026032365.html
- DC server REST API: https://developer.atlassian.com/server/confluence/confluence-server-rest-api/
- DC rate limiting: https://confluence.atlassian.com/doc/improving-instance-stability-with-rate-limiting-992679004.html
- DC pagination issue: https://jira.atlassian.com/browse/CONFSERVER-95396
- DC CQL personal-space report (community): https://community.atlassian.com/forums/Confluence-questions/CQL-search-with-personal-space-works-on-Data-Center-but-fails-on/qaq-p/3191360
- Cloud lastModified community threads: https://community.atlassian.com/t5/Confluence-questions/Syntax-for-lastModified-doesn-t-appear-to-do-what-I-think-it/qaq-p/1774768 ; https://community.developer.atlassian.com/t/rest-api-content-search-by-lastmodified-does-not-work/40055
- Atlassian Rovo MCP server: https://developer.atlassian.com/cloud/rovo-mcp/ ; changelog: https://developer.atlassian.com/cloud/rovo-mcp/changelog/
- confluence-markdown-exporter: https://github.com/Spenhouet/confluence-markdown-exporter ; https://pypi.org/project/confluence-markdown-exporter/
- Task Scheduler overview: https://learn.microsoft.com/en-us/windows/win32/taskschd/task-scheduler-start-page
- Third-party v1 vs v2 guide (not verified): https://www.activepieces.com/blog/confluence-api-cloud-rest-v2-vs-v1-2026-guide.md
