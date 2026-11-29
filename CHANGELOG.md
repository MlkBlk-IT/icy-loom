# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) — versioning:
[SemVer](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- **Publish workflow**: `secrets` is not allowed in a job-level `if` (the workflow file was rejected by GitHub). The npm job now exposes `NPM_TOKEN` through `env` and skips its publish step when the token is absent.

### Documentation

- README figures re-measured on 2026-11-29 from the live `tool_registry`: **222 tools across 16 servers** (the earlier 194 / 14 was measured on 2026-11-02 on a 14-server stack). Test suite: 254 collected, 251 passed, 3 skipped, 0 failed.
- The npm wrapper is **not published** (`npm view icyloom` returns 404); the README no longer presents `npm install -g icyloom` as available.

## [2.4.0] — 2026-11-29

### Added

- **Code graph indexer** (`src/icyloom/codegraph.py`): project symbols extracted (tree-sitter, Python `ast` or regex fallback) into a SQLite FTS5 table; `index_project()` / `search()`.
- **Multi-agent MCP installer** (`mcp_middleware/targets/`): per-agent JSON targets for Claude Code, Codex and OpenCode.

### Changed

- SQLite MCP server pinned with an explicit base.
- Dashboard live counters.

### Fixed

- `Path` coercion in the API.

## [2.3.0] — 2026-11-22

### Added

- **Semantic cache (L2)** — TideCache-inspired multi-level cache: L0 exact hash,
  L1 lexical normalisation, **L2 semantic** (same meaning, different words).
  Embeddings come from any OpenAI-compatible endpoint (LM Studio,
  `text-embedding-qwen3-embedding-4b`), stored in the new `semantic_cache`
  SQLite table, cosine search in pure stdlib (no new dependency, CPU-only).
  Off by default — enable with `cache.semantic_enabled: true`
  (`semantic_threshold`, `semantic_url`). See `docs/SEMANTIC-CACHE.md`.
- **Dashboard**: semantic cache metrics (entries, reuses, hit rate, by provider)
  and a reworked console UI; `/api/status` now reports the `semantic` block.

### Fixed

- **`token_tool_schemas` measured the raw schema**; the agent only receives the
  compressed contract, so the cost was overestimated ~2-3x. Now measured on the
  compressed schema.
- **`token_cache_read` stayed at 0**: the canonical fallback path, which serves
  the real hits, was never metered.
- **Duplicate `tool_error` flood**: identical errors (same server/tool/cause) are
  deduplicated over a 1-hour window.
- **Dead servers no longer re-probed** by the catalogue refresh while in backoff
  (saved 7-20 s of latency every 5 minutes).

### Changed

- System tray UI strings and docstrings translated to English.
## [2.2.2] — 2026-11-06

### Added

- **PyPI distribution**: every release now publishes the wheel and the sdist to
  PyPI — `pip install icyloom`, or `pipx install icyloom` for a clean CLI.
- **NPM distribution**: the `icyloom` npm package wraps the CLI and delegates to
  the Python package — `npm install -g icyloom`.
- **Publish workflow** (`.github/workflows/publish.yml`): builds, runs
  `twine check`, then publishes on every GitHub release — PyPI through trusted
  publishing (OIDC, no token stored in the repo), npm with provenance.
- **Hermes Agent plugin manifest**: `plugin.yaml` + `register(ctx)` entrypoint
  declaring the 21 MCP tools.

## [2.2.1] — 2026-11-05

### Fixed

- **`ledger.daily()` grouped by `date(ts)`** instead of the non-existent SQLite
  function `day(ts)`, which silently returned an empty series.
- **Stream disconnect handled**: `httpx.ReadTimeout` / `ReadError` /
  `RemoteProtocolError` mid-stream now log an error event, trip the circuit
  breaker, and never cache a truncated response.
- **`migrate.py` column mapping**: source columns (`prompt_hash`,
  `normalized_prompt`, `original_prompt`) are mapped to target columns
  (`key`, `normalized`, `original`). `_copy()` returns the real inserted row
  count; the migration is idempotent (`INSERT OR IGNORE`).
- **Tool-result compaction savings in the ledger**: `token_tool_results`
  rows now carry `tokens_saved` (from `compress_result.saved_tokens`), so the
  ledger reflects the real compaction economy. `/api/live` is unaffected — its
  tool domain reads `tool_audit.tokens_saved` directly, not the ledger.

## [2.2.0] — 2026-11-04

### Fixed

- **Fail-closed on unknown tools**: a tool absent from the registry (and never
  published by its server) is now treated as `unknown` — denied by default
  (`unknown_tool_policy: deny|approval`). Previously it defaulted to
  `side_effects="none"` and was allowed. The audit showed unknown tools
  (`filesystem.delete_file`, `github.delete_file`) actually being called.
- **`tool_simulate` now matches `invoke_tool`**: role capabilities are checked
  before destructive approval, and a single `_decide()` point serves `call()`,
  `simulate()` and `run_script`. A reader asking for a destructive tool gets
  `deny`, not `approval`.
- **`pwsh.execute_command` classified by the command** (option A): read-only
  commands (`Get-Date`, `Get-ChildItem`, `Test-Path`…) are `none` and pass for
  a reader; anything else stays `destructive`.
- **Drift noise removed**: schemas are normalized before hashing (`$schema`
  stripped, keys sorted). 910 cosmetic `tool_drift` entries purged; only real
  changes are journalised now.
- **Dead servers no longer polled**: `refresh_catalog` re-reads the active
  servers every cycle instead of the list frozen at startup.
- **Error messages are actionable**: a failing server now reports
  `<server>: <ExceptionType>: <message> (vérifier commande/env dans icyloom.yaml)`.
- **One writer for the headline**: the snapshot poll overwrote the live value
  every 2 s, so the headline alternated between two different figures. The
  live poll is now its only writer.

### Added

- **Real per-server status**: `server_statuses()` (`up`/`down`/`no-tools` +
  `tool_count` + `last_error`), exposed by `proxy_info(servers)` and by
  `/api/tools/catalog`. The console cards show the truthful badge
  (actif / en panne / sans outils / dormant).
- **Cache metrics instrumented**: `cache_read`/`cache_write` are really recorded
  (they were hard-coded to 0). `tokens_saved` = tokens of cache-served results
  minus tokens of the call key; `tool_schemas` = tokens of tool schemas served.
- **Catalogue: 102 server entries** — 18 active in `tool_proxy.servers`, 84
  dormant in `tool_proxy.catalog`. The console lists them with a real
  per-server Tester and a pager (25 per page); the dormant ones stay disabled
  until they are enabled.
- **A live economy metric in the console** — `GET /api/live` re-queries SQLite
  every second. The toolbar shows `💰 N tok économisés · X %`, a ticker that
  eases toward the true value and a live session clock. The frozen `143` left
  the headline; the ledger row count stays as a secondary reference.
- **The economy is summed over disjoint domains** — cache LLM (`llm_events`
  hits), compression (`context_sources` before − anchor), tools (`tool_audit`,
  tokenised rows only) and tool-cache hits (`ledger.tool_tokens_saved`). The
  previous formula added `SUM(ledger.tokens_saved)` **and** the context delta,
  which counted the same compression twice: the toolbar and the registry card
  disagreed. They now agree, and `/api/live` returns the breakdown per domain.

### Tests

- New `tests/test_mission_20251104.py` (red→green). Full suite:
  **245 passed, 3 skipped, 0 failed**.

## [2.1.0] — 2026-11-04

### Added

- **Trust signals on the relay**: the gateway now reads what the downstream
  servers *declare* about themselves instead of guessing everything alone.
  - **MCP annotations** (`readOnlyHint`, `destructiveHint`, `idempotentHint`,
    `openWorldHint`) are captured at registration and complete the side-effect
    classification. The default mode `raise` never grants a privilege: an
    annotation can only **escalate** the effect (a tool with an innocuous
    name that declares itself destructive is treated as destructive). The mode
    `authoritative` trusts the server's declaration
    (`tool_registry.annotations_trust`).
  - **Definition drift** (`tool_drift`): every tool definition is hashed
    (description, input/output schema, annotations). A change is journalised
    with the field, the old value and the new value. The spec treats a tool
    description as untrusted input — a server that changes behaviour between
    two versions must be visible, not silent. New meta-tool `tool_drift`.
  - **Structured output verification**: the `structuredContent` of a result is
    checked against the `outputSchema` the server declares. A mismatch is
    reported (`schema_valid: false` + `schema_errors`) instead of being served
    silently.
  - **Untrusted content detection**: tool results are scanned for the usual
    injection families (instruction override, role hijack, credential leak,
    forged tool call, hidden markup...). A flagged result is served with an
    `untrusted` block and a warning; the call itself is not blocked.
  - **Policy dry-run**: new meta-tool `tool_simulate` returns the decision
    the policy would take (allow / approval / deny, with the reason) without
    executing anything.
- **The console shows the trust signals** — the Gateway V2 view gains a
  *Trust signals* panel: what the downstream servers declare (MCP
  annotations), the definition drift (`tool_drift`), and the results that were
  flagged (untrusted content, structured result off-schema).
- **New mark, one motto** — the mark keeps its original ink-and-paper identity
  (hand-drawn flame rising through the warp threads of a loom) and gains a
  cooler, bluer palette: the warp threads are now blue (`#2F6BE8`), the weft
  threads violet (`#7A34C9`). Regenerated as `logo.svg`, `logo.png` and
  `logo.ico` from a single SVG source. The console hero keeps a single motto —
  *One ledger, every call.* — and the long paragraph is gone.
- **The mark is now visible in the console** — the Overview hero displays the
  logo at 132 px next to the motto (the sidebar mark grows from 38 px to
  46 px). The mark used to exist only as the favicon and a small sidebar
  glyph.

## [2.0.0] — 2026-11-02

IcyLoom becomes a **policy-aware MCP tool gateway**. The client no longer sees
every downstream tool: it sees a small set of meta-tools, and the proxy
decides what to expose, what to allow, and what to compress.

### Added

- **System tray icon** (`icyloom tray`): the package now ships the
  notification-area icon. It starts the stack in the background, opens the
  console, shows the state of the four services, writes the MCP configuration
  of a client (Cursor, Claude Code, Codex, Windsurf) in one click, and
  registers itself for start-with-session — `HKCU\…\Run` on Windows, XDG
  autostart on Linux, LaunchAgent on macOS. `pystray` and `Pillow` are
  default dependencies on Windows (the icon comes with the install); the
  `tray`, `tray-linux` and `tray-macos` extras cover the other platforms.
  One-shot installer on Windows: `scripts/install-windows.ps1`.
- **Central tool registry** (`tool_registry`): one catalogue for every
  downstream MCP tool — qualified name, description, input/output schema,
  domain, intent, tags, required inputs, side effects, security level,
  scope, owner, risk, call count and measured latency.
- **Lexical selection index** (SQLite FTS5/BM25, with a Python fallback when
  FTS5 is missing): `search_tools` returns the tools ranked by intent, with
  a per-server cap so one server cannot take over the list. Synonyms are
  carried by the index itself, so a French intent ("creer un ticket")
  reaches an English-named tool (`create_issue`). **No embeddings and no
  external service**: the app stays installable from GitHub.
- **Dynamic tool selection**: new meta-tools `search_tools`,
  `get_tool_schema`, `invoke_tool`, `run_tool_script`, `tool_policy` and
  `gateway_stats`.
- **Tool contracts**: the agent sees a compressed schema (short
  descriptions, no `title`/`examples`); the full schema stays in the
  registry and is re-injected at call time. Property order is preserved, so
  the prompt cache still hits.
- **Permission engine** (`tool_policy`): roles, project scope, environment
  and risk level. A destructive tool always requires an explicit approval;
  a write outside the configured project roots is refused.
- **Execution sandbox** (`run_tool_script`): a restricted Python subset
  (AST allowlist, no imports, no network, instruction budget, timeout) that
  chains several tool calls in a single turn. Read-only by default.
- **Result compression**: oversized results (JSON, logs, diffs, HTML) are
  summarised before entering the history; the raw payload stays retrievable
  through its reference.
- **Policy audit trail** (`tool_audit`): actor, role, intent, tool,
  arguments hash, decision and reason, what was compressed, final result.
- **Token accounting per category**: system prompt, tool schemas, tool
  results, cache reads, cache writes, LLM calls.

### Changed

- Every tool call now goes through the policy engine and the result
  compressor. The default role is `operator` (read + write); destructive
  tools still require `confirm=true`.
- `tool_proxy.search` now ranks through the registry instead of a substring
  match on names and descriptions; the in-memory catalogue remains as a
  fallback for servers whose catalogue has not been loaded yet.

## [1.0.1] — 2026-11-01

Correctness fixes to the cache expiry, the tool-cache TTL and the token
accounting, plus a stampede guard and a safe configuration reload. No
breaking change, no schema migration required.

### Fixed

- **The cache never expired (silent).** `CacheStore._expired` built its SQL
  with a parameterised **table name** (`FROM ?`), which SQLite always rejects
  with `OperationalError`; the `except` swallowed it, so every entry lived
  forever. The age is now computed in Python (`datetime.strptime` on the
  stored timestamp). An unreadable timestamp is treated as **expired**
  (fail-closed: never serve a result whose age cannot be proven) instead of
  "not expired", and the anomaly is logged instead of being dropped.
- **Tool-cache rows recorded the wrong TTL.** `cache_set` stored the global
  `default_ttl_seconds` even when a per-server `ttl_seconds` was the value
  actually applied on read (`_ttl(server)`). The stored TTL now matches the
  enforced one, so any maintenance performed from the table is truthful.
- **`tool_tokens_saved` was hard-coded to 0 on every tool-cache hit.** The
  ledger published "0 tokens saved" whatever the payload size, so the
  tool cache looked like a pure latency win. The hit now measures the tokens
  of the cached payload with the local counter (`tiktoken` when installed,
  estimator otherwise) and records the counter name and byte size in the
  entry metadata.
- **A first entry created by one caller was recomputed by its N twins.**
  Identical concurrent non-streaming requests all missed and all paid the
  upstream. A single-flight gate now lets the first request produce while the
  others await its result and re-read the cache (one upstream call for N
  simultaneous identical requests). Streaming requests are deliberately left
  out: the consumer must see the bytes as they arrive.
- **A configuration change was applied by overwriting the file.** Writing the
  tool registry now keeps a timestamped `.bak` copy first, reloads the
  catalog from disk, and reports the backup path and the active servers, so a
  bad edit is always reversible.

### Changed

- Version `1.0.0` → `1.0.1`.
- README: the tool path now documents the measured token saving, and the
  "no measured token savings on tool calls" limitation is replaced by the
  real constraint — the counter is **local** (exact with `tiktoken`,
  estimated otherwise), never the upstream's own count.

## [1.0.0] — 2026-10-31

First public release. Everything below was verified by an executed command on
Windows and by the CI matrix (Ubuntu + Windows, Python 3.11 / 3.12 / 3.13).

### Added

- **Installable package**: `pip install` from a wheel or from the GitHub
  release. The normalisation rules and the tool registry now ship **inside the
  package** (`src/icyloom/data/`) and are read through `importlib.resources`.
- **User data directory**: outside a repository checkout, the configuration,
  the SQLite database and the logs are written to `%LOCALAPPDATA%\icyloom`
  (Windows) or `$XDG_DATA_HOME/icyloom` / `~/.local/share/icyloom` (Linux,
  macOS) — never inside `site-packages`. Override with `ICYLOOM_DATA_DIR`.
- **Self-sufficient default configuration**: `icyloom init` writes a
  configuration with no upstream and no tool server. LM Studio, Node, `uvx`
  and any paid API are optional, never required.
- **`doctor` separates warnings from failures**: a missing upstream or a
  missing tool executable is a warning; a missing configuration, unreadable
  data, an unreadable database or a corrupt tool registry are still failures.
- **Automated proofs** (`tests/test_proofs.py`):
  - cache round trip — first request misses and calls the upstream, the
    identical second request is served from the cache, the response is
    identical and the ledger records both;
  - tool relay — a real MCP stdio server is reached, answers, and its result
    is served from the cache on the second identical call;
  - installation — `icyloom serve` followed by `icyloom check --transport all`
    returns 21/21.
- **CI** (`.github/workflows/ci.yml`): test matrix, wheel build + `twine
  check` + wheel install outside the repository, and a job that runs the
  README quickstart command for command.
- `TESTING.md`: what a tester should check and how to report.

### Fixed

- `icyloom check` used the hardcoded ports 8151/8152. The HTTP and SSE
  endpoints are now read from the configuration.
- `icyloom check` endpoints never dial a wildcard host (`0.0.0.0`, `::`).

### Changed

- The internal design documents moved to `docs/archive/` (nothing deleted).
- `pyproject.toml`: real author, project URLs, operating-system and Python
  classifiers, `py.typed` marker.

### Known limitations

- Context compression stays **off by default**: `ctx_verify` proves the
  invariants survive a round trip, but answer quality is not proven.
- Token savings on *tool* calls are not measured: a tool-cache hit is
  ledgered with 0 tokens saved.
- The semantic (vector) cache stays opt-in and needs an external vector store.
- Python 3.14 is **not** in the supported range yet and is excluded from CI.
