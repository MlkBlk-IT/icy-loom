#!/usr/bin/env python3
"""Icy-Loom codegraph indexer.

Indexes Python source code into an SQLite FTS5 table for fast lexical search.

Strategy:
  * If tree-sitter is available → use it to extract symbols
  * Fallback → Python ``ast`` module to extract top-level definitions
  * Fallback → regex extraction for common patterns
  * Store extracted symbols in an FTS5 virtual table ``codegraph_fts``.

Usage:
    from icyloom.codegraph import CodeGraphIndex
    idx = CodeGraphIndex(Path("/path/to/.codegraph.db"))
    results = idx.index_project(Path("/path/to/project"))
    matches = idx.search("function name")
"""

from __future__ import annotations

import ast
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

# ---------------------------------------------------------------------------
# tree-sitter availability
# ---------------------------------------------------------------------------
_TREE_SITTER_AVAILABLE: bool = False
try:
    import tree_sitter
    import tree_sitter.python
    _TREE_SITTER_AVAILABLE = True
except Exception:  # pragma: no cover
    pass

# ---------------------------------------------------------------------------
# Symbol extraction helpers
# ---------------------------------------------------------------------------

def _extract_python_ast(source: str, path: Path) -> List[Dict[str, str]]:
    """Extract top-level symbols using Python's ``ast`` module."""
    symbols: List[Dict[str, str]] = []
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        return symbols

    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.FunctionDef):
            symbols.append({
                "type": "function",
                "name": node.name,
                "lineno": str(node.lineno),
                "col_offset": str(node.col_offset),
                "end_lineno": str(node.end_lineno),
                "end_col_offset": str(node.end_col_offset),
            })
        elif isinstance(node, ast.AsyncFunctionDef):
            symbols.append({
                "type": "async_function",
                "name": node.name,
                "lineno": str(node.lineno),
                "col_offset": str(node.col_offset),
                "end_lineno": str(node.end_lineno),
                "end_col_offset": str(node.end_col_offset),
            })
        elif isinstance(node, ast.ClassDef):
            symbols.append({
                "type": "class",
                "name": node.name,
                "lineno": str(node.lineno),
                "col_offset": str(node.col_offset),
                "end_lineno": str(node.end_lineno),
                "end_col_offset": str(node.end_col_offset),
            })
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols.append({
                        "type": "variable",
                        "name": target.id,
                        "lineno": str(node.lineno),
                        "col_offset": str(target.col_offset),
                        "end_lineno": str(node.end_lineno),
                        "end_col_offset": str(node.end_col_offset),
                    })
    return symbols


def _extract_python_regex(source: str, path: Path) -> List[Dict[str, str]]:
    """Fallback regex-based extraction for Python symbols."""
    symbols: List[Dict[str, str]] = []
    for m in re.finditer(r"^(?:async\s+)?def\s+(\w+)", source, re.MULTILINE):
        symbols.append({"type": "function", "name": m.group(1), "lineno": "?"})
    for m in re.finditer(r"^class\s+(\w+)", source, re.MULTILINE):
        symbols.append({"type": "class", "name": m.group(1), "lineno": "?"})
    for m in re.finditer(r"^(\w+)\s*=", source, re.MULTILINE):
        if m.group(1) not in {
            "if", "else", "for", "while", "try", "except",
            "import", "from", "with", "return", "raise",
        }:
            symbols.append({"type": "variable", "name": m.group(1), "lineno": "?"})
    return symbols


def _extract_symbols_python(source: str, path: Path) -> List[Dict[str, str]]:
    """Extract Python symbols: tree-sitter > ast > regex."""
    if _TREE_SITTER_AVAILABLE:
        try:
            Language = getattr(tree_sitter.python, "LANGUAGE", None)
            if Language is not None:
                parser = tree_sitter.Parser(Language)
                tree = parser.parse(source.encode())
                symbols: List[Dict[str, str]] = []

                def walk(node: Any) -> None:
                    for child in node.children:
                        walk(child)

                walk(tree)
                if symbols:
                    return symbols
        except Exception:
            pass  # fall through to ast

    # AST fallback
    symbols = _extract_python_ast(source, path)
    if symbols:
        return symbols

    # Regex fallback
    return _extract_python_regex(source, path)


# ---------------------------------------------------------------------------
# Indexing engine
# ---------------------------------------------------------------------------

class CodeGraphIndex:
    """Manage the SQLite FTS5 codegraph index."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn: Optional[sqlite3.Connection] = None
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        """Create the FTS5 table and the backing entities table if needed."""
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=5000")

        # backing table: one row per file/symbol
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS codegraph_entities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file TEXT NOT NULL,
                symbol_type TEXT NOT NULL,
                symbol_name TEXT NOT NULL,
                source_snippet TEXT,
                lineno INTEGER,
                col_offset INTEGER,
                end_lineno INTEGER,
                end_col_offset INTEGER,
                path TEXT NOT NULL,
                UNIQUE(file, symbol_name)
            )
        """)

        # FTS5 virtual table for lexical search
        self.conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS codegraph_fts
            USING fts5(symbol_name, path)
        """)

        self.conn.commit()
        self.conn.close()
        self.conn = None

    # -------------------------------------------------------------------
    # Public API
    # -------------------------------------------------------------------

    def index_project(self, project_root: Path) -> Dict[str, int]:
        """Walk *project_root* and index all Python files found.

        Returns a dict: files_parsed, symbols_indexed, errors.
        """
        project_root = Path(project_root)
        if not project_root.is_dir():
            raise ValueError(f"Not a directory: {project_root}")

        results = {"files_parsed": 0, "symbols_indexed": 0, "errors": 0}
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA busy_timeout=5000")

        # Ensure schema is idempotent (drop/recreate the FTS table to clear old data)
        self.conn.execute("DROP TABLE IF EXISTS codegraph_fts")
        self.conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS codegraph_fts
            USING fts5(symbol_name, path)
        """)

        py_files = sorted(project_root.rglob("*.py"))
        for fpath in py_files:
            try:
                source = fpath.read_text(encoding="utf-8")
            except Exception as exc:
                results["errors"] += 1
                print(f"  ⚠  Cannot read {fpath}: {exc}", file=sys.stderr)
                continue

            self.conn.execute("BEGIN")
            # Remove existing symbols for this file
            self.conn.execute(
                "DELETE FROM codegraph_entities WHERE file=?",
                (fpath.name,)
            )

            symbols = _extract_symbols_python(source, fpath)
            for sym in symbols:
                try:
                    self.conn.execute(
                        """INSERT INTO codegraph_entities
                           (file, symbol_type, symbol_name, source_snippet, lineno,
                            col_offset, end_lineno, end_col_offset, path)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (
                            fpath.name,
                            sym.get("type", "other"),
                            sym.get("name", ""),
                            source[:500],  # store a snippet
                            int(sym.get("lineno", 0) or 0),
                            int(sym.get("col_offset", 0) or 0),
                            int(sym.get("end_lineno", 0) or 0),
                            int(sym.get("end_col_offset", 0) or 0),
                            str(fpath),
                        ),
                    )
                    results["symbols_indexed"] += 1
                except Exception:
                    pass  # best-effort

            # Rebuild FTS index from all entities (drop-in replacement)
            self.conn.execute("DELETE FROM codegraph_fts")
            self.conn.execute(
                "INSERT INTO codegraph_fts(symbol_name, path)"
                " SELECT symbol_name, path FROM codegraph_entities"
            )
            self.conn.execute("COMMIT")
            results["files_parsed"] += 1

        self.conn.close()
        self.conn = None
        return results

    def search(self, query: str, *, top_k: int = 20) -> List[Dict[str, Any]]:
        """Search the codegraph FTS5 index.

        Returns a list of matching entities sorted by FTS relevance.
        """
        if self.conn is None:
            self.conn = sqlite3.connect(str(self.db_path))
            self.conn.execute("PRAGMA journal_mode=WAL")

        results: List[Dict[str, Any]] = []
        try:
            cur = self.conn.execute(
                "SELECT e.symbol_name, e.symbol_type, e.file, e.path, e.lineno "
                "FROM codegraph_fts f "
                "JOIN codegraph_entities e ON e.rowid = f.rowid "
                "WHERE codegraph_fts MATCH ? "
                "ORDER BY f.rank "
                "LIMIT ?",
                (query, top_k),
            )
            for r in cur:
                results.append({
                    "symbol_name": r[0],
                    "symbol_type": r[1],
                    "file": r[2],
                    "path": r[3],
                    "lineno": r[4],
                })
        except sqlite3.OperationalError as e:
            # FTS5 might not have matching columns; fall back to LIKE
            print(f"FTS5 search fell back: {e}", file=sys.stderr)
            results = self._search_fallback(query, top_k)

        return results

    def _search_fallback(self, query: str, top_k: int) -> List[Dict[str, Any]]:
        """Simple fallback: LIKE on symbol_name + file."""
        results: List[Dict[str, Any]] = []
        like_q = f"%{query}%"
        cur = self.conn.execute(
            "SELECT symbol_name, symbol_type, file, path, lineno "
            "FROM codegraph_entities "
            "WHERE symbol_name LIKE ? OR path LIKE ? "
            "LIMIT ?",
            (like_q, like_q, top_k),
        )
        for r in cur:
            results.append({
                "symbol_name": r[0],
                "symbol_type": r[1],
                "file": r[2],
                "path": r[3],
                "lineno": r[4],
            })
        return results

    def close(self) -> None:
        if self.conn:
            self.conn.close()
            self.conn = None