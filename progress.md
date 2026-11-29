# PROGRESS — Icy-Loom

> One file, one place: this PROGRESS.md (repo root) is the single progress log for Icy-Loom.
> Superseded duplicates `progress.md` and `PROGRESSION.md` were consolidated here and removed
> (2026-11-29). All entries are in English and timestamped. No entry without a real, re-runnable test.

---

## 2026-11-29 — Codegraph indexer (tree-sitter/ast + SQLite FTS5) + multi-agent installer + API hardening

**Asked.** Deliver the prioritized action plan on Icy-Loom: (a) multi-agent installer
(codegraph-style `targets/`), (b) codegraph indexing (tree-sitter + FTS5) — without
touching the already-shipped `mcp_middleware/shrink.py` middleware.

**Baseline (before this session).** Middleware token-shrink already present:
`src/icyloom/mcp_middleware/shrink.py` + `preserve_patterns.py` (`PROTECTED_PATTERNS`,
`extract_protected_segments`, `protect_and_compress`) — never mutates code, URLs, file
paths or technical identifiers. Left untouched.

**Changed.**

- `src/icyloom/codegraph.py` (new) — `CodeGraphIndex`: walks a project, extracts symbols
  (`tree-sitter` → `ast` → regex fallback) and stores them in an SQLite **FTS5** virtual
  table `codegraph_fts` backed by `codegraph_entities`. API: `index_project(root)` →
  `{files_parsed, symbols_indexed, errors}`; `search(query, top_k=20)` (FTS5 MATCH, `LIKE`
  fallback); `close()`.
- `src/icyloom/mcp_middleware/targets/` (new) — multi-agent installer. `__init__.py`
  exposes `detect_agent`, `detect_all`, `list_agents`, `configure_all`, `write_mcp_config`,
  `CONFIG_SCHEMA`, `main`; per-agent templates `claude-code.json`, `codex.json`, `opencode.json`.

**Fixed (found during independent verification).** `CodeGraphIndex.__init__` and
`index_project` crashed on a `str` path (`AttributeError: 'str' object has no attribute
'parent'`). Both now coerce with `Path(...)`; verified with string paths.

**Verified (real runtime output).**

- `index_project -> {'files_parsed': 1, 'symbols_indexed': 2, 'errors': 0}`;
  `search('compute') -> [{'symbol_name': 'compute', 'symbol_type': 'function', ...}]`;
  `search('Widget') -> [{'symbol_name': 'Widget', 'symbol_type': 'class', ...}]`.
  After the `Path` fix the same roundtrip passed with `str` arguments (`ITEM6_STRPATH_OK`).
- Targets module loads standalone; `detect_all()` returns `[]` on this host (no agent
  installed) — expected; the rest of the API is present.

**Left open.** tree-sitter path is best-effort (old API may not resolve on new versions;
`ast` fallback fully covers Python). Non-Python files not indexed. Repo venv has a broken
`pydantic_core`; tests ran with a clean interpreter.

---

## 2026-11-05 — 3 runtime fixes + red→green tests + ledger compaction (historical)

Ledger `token_tool_results` rows carried `tokens_saved=0` while `tool_audit` measured
118 654 compacted tokens. Fixed `TokenMeter.record(..., saved=)` so `LedgerEntry.tokens_saved`
is populated, and `toolproxy._present()` passes `saved=meta['saved_tokens']`. Added
`tests/test_fixes_20251105.py` (3 tests: ledger daily grouping, stream breaker on disconnect,
migrate dict mapping). Verified: `pytest tests/test_fixes_20251105.py -q` → 3 passed.
`/api/live` `total_economy` unchanged (no double counting).

---

## 2026-11-04 — Mission 6 bugs (v2.1.0 → v2.2.0) (historical)

Fail-closed on unknown tools, `simulate`/`invoke` parity, server statuses + drift
normalization, real cache metrics, catalog 30 → 50 servers, 910 cosmetic drift rows purged.
Verified: full suite **245 passed, 3 skipped, 0 failed** (exit 0).

---

## Legacy — description shortening (v2.3.0 → v2.3.1)

Shortened 1 tool description (`_lifespan`, 218 → ~200 chars, ~6 tokens) in
`src/icyloom/mcpserver.py`; version bumped to 2.3.1 in `src/icyloom/__init__.py` and
`package.json`. No tools added/removed.

---

_End of log._
