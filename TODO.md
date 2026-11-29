# TODO — Icy-Loom

> One file, one place: this TODO.md (repo root) is the single backlog for Icy-Loom.
> Superseded duplicates were consolidated here and removed (2026-11-29). English, timestamped.
> Product is marked **RETIRED** in the project docs (do not launch / reconnect unless an
> explicit « un-retire » decision is taken). Items below are recorded work only.

## Done — 2026-11-29
- [x] Middleware token-shrink (`src/icyloom/mcp_middleware/shrink.py` + `preserve_patterns.py`) — never mutates code/URLs/paths/identifiers.
- [x] Codegraph indexer `src/icyloom/codegraph.py` (tree-sitter/ast + SQLite FTS5) — verified runtime: index 1 file/2 symbols, `search()` returns function+class.
- [x] Multi-agent installer `src/icyloom/mcp_middleware/targets/` (detect/list/configure + per-agent JSON: claude-code, codex, opencode).
- [x] Hardening: `CodeGraphIndex` accepts `str` paths (was `Path`-only, crashed).

## Open
- [ ] Codegraph: index non-Python languages (beyond `*.py`); validate the tree-sitter path on the current `tree_sitter.python` API (ast fallback covers Python now).
- [ ] `search()`: tokenize/sanitize the query before FTS5 MATCH (punctuation can raise; the `LIKE` fallback only triggers on `OperationalError`).
- [ ] Multi-agent installer: runtime-test each `targets/*.json` against a really installed agent (configs are syntactically valid, untested against live CLIs).
- [ ] Repo venv: `pydantic_core` import is broken — rebuild the venv so in-repo tests can run.

## Legacy remains (from prior audit — 2026-11-28)
- [ ] /api/live incremental delta (already implemented in a prior session; keep only if a further optimization is desired).
- [ ] v2.3.1 tag not created (tags stop at v2.3.0).
- [ ] Registry hygiene: 102 server entries, 84 dormant — prune servers unused > 90 days.
- [ ] Uncommitted files in the working tree — triage/commit before any product resume.
</｜DSML｜ parameter><parameter name=