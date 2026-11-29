"""Patterns protégés : code, URLs, chemins, identifiants techniques.

Ces patterns NE sont JAMAIS compressés/modifiés.
"""

import re
from typing import Pattern

# Patterns qui identifient du contenu technique à préserver EXACTEMENT
PROTECTED_PATTERNS: tuple[Pattern[str], ...] = (
    # URLs (http/https/ws/wss/file/data)
    re.compile(r"https?://[^\s\"'>)]+"),
    re.compile(r"wss?://[^\s\"'>)]+"),
    re.compile(r"file://[^\s\"'>)]+"),
    re.compile(r"data:[a-zA-Z0-9.+-]+/[a-zA-Z0-9.+-]+;base64,[^\s\"'>)]*"),
    
    # Chemins Windows (C:\, D:\, UNC \\server\share)
    re.compile(r"[A-Za-z]:[/\\][^\s\"'>:)]*"),
    re.compile(r"\\\\[^\s\"'>)]+"),
    
    # Chemins Unix/POSIX
    re.compile(r"(?:^|\s)/[^\s\"'>:)]*"),
    re.compile(r"(?:^|\s)\./[^\s\"'>:)]*"),
    re.compile(r"(?:^|\s)\.\./[^\s\"'>:)]*"),
    re.compile(r"(?:^|\s)~[^\s\"'>:)]*"),
    
    # Identifiants techniques (snake_case, camelCase, PascalCase, UPPER_SNAKE)
    re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+(?:\.[a-z][a-z0-9_]*)*\b"),
    re.compile(r"\b[a-z]+(?:[A-Z][a-z0-9]+)+\b"),
    re.compile(r"\b[A-Z][a-z0-9]*(?:[A-Z][a-z0-9]*)*\b"),
    re.compile(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b"),
    
    # Noms de fichiers avec extensions techniques
    re.compile(r"\b[\w.-]+\.(?:py|js|ts|tsx|jsx|json|yaml|yml|toml|ini|cfg|conf|md|txt|rs|go|java|kt|swift|cs|rb|php|sh|bat|ps1|sql|html|css|scss|less|vue|svelte|dockerfile|gitignore|gitattributes)\b", re.IGNORECASE),
    
    # URLs de packages (npm, pypi, cargo, go, maven)
    re.compile(r"@?[\w.-]+/[\w.-]+@[\w.-]+"),
    re.compile(r"[\w-]+==[\w.-]+"),
    re.compile(r"[\w-]+~=[\w.-]+"),
    
    # Versions semver
    re.compile(r"\bv?\d+\.\d+\.\d+(?:-[\w.-]+)?(?:\+[\w.-]+)?\b"),
    
    # Hashes (git, sha256, md5)
    re.compile(r"\b[a-f0-9]{7,64}\b"),
    
    # Clés API / tokens (format connu)
    re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    
    # JSON Paths / XPath / CSS selectors - MORE RESTRICTIVE
    re.compile(r"\$\.[\w\[\]'\".-]+"),  # JSONPath starting with $.
    re.compile(r"\$\{[\w\[\]'\".-]+\}"),  # ${...} template
    re.compile(r"//[\w/@\[\]'-]+"),  # XPath starting with //
    # CSS selectors removed - too many false positives on natural language
    
    # Commandes shell / flags
    re.compile(r"\s--[\w-]+(?:=\S*)?"),
    re.compile(r"\s-[a-zA-Z]\b"),
    
    # Variables d'environnement
    re.compile(r"\$\{?[\w_]+\}?"),
    re.compile(r"%[\w_]+%"),
    
    # Emojis (souvent porteurs de sens dans docs)
    re.compile(r"[\U0001F300-\U0001FAFF]"),
    
    # Code inline (backticks) - sera géré par extraction séparée
)

# Mots-clés techniques qui ne doivent pas être tronqués
TECH_KEYWORDS = frozenset({
    "async", "await", "return", "yield", "import", "export", "from", "as",
    "class", "def", "function", "const", "let", "var", "interface", "type",
    "enum", "struct", "trait", "impl", "mod", "use", "pub", "priv", "async",
    "try", "catch", "finally", "throw", "raise", "except", "with", "using",
    "if", "else", "elif", "switch", "case", "default", "for", "while", "do",
    "break", "continue", "in", "of", "is", "as", "instanceof", "typeof",
    "true", "false", "null", "undefined", "None", "nil", "void", "never",
    "string", "number", "boolean", "object", "array", "map", "set", "promise",
    "then", "catch", "finally", "resolve", "reject", "await", "async",
    "get", "set", "constructor", "static", "extends", "implements", "super",
    "this", "self", "Me", "base", "parent", "prototype", "__init__", "__new__",
    "main", "run", "execute", "call", "apply", "bind", "proto", "proto",
    "stdin", "stdout", "stderr", "argv", "argc", "env", "args", "kwargs",
    "config", "settings", "options", "params", "options", "flags", "opts",
    "input", "output", "result", "error", "err", "ok", "success", "fail",
    "true", "false", "yes", "no", "on", "off", "enabled", "disabled",
    "active", "inactive", "running", "stopped", "pending", "complete",
    "loading", "ready", "idle", "busy", "waiting", "processing", "done",
})


def is_protected(text: str) -> bool:
    """Vérifie si un segment de texte contient du contenu protégé."""
    if not text:
        return False
    for pattern in PROTECTED_PATTERNS:
        if pattern.search(text):
            return True
    return False


def extract_protected_segments(text: str) -> list[tuple[int, int, str]]:
    """Extrait tous les segments protégés avec leurs positions.
    
    Returns:
        Liste de (start, end, matched_text) triée par position.
    """
    segments: list[tuple[int, int, str]] = []
    for pattern in PROTECTED_PATTERNS:
        for match in pattern.finditer(text):
            segments.append((match.start(), match.end(), match.group(0)))
    # Déduplication et tri
    segments.sort(key=lambda x: x[0])
    merged: list[tuple[int, int, str]] = []
    for start, end, matched in segments:
        if merged and start <= merged[-1][1]:
            # Chevauchement - garder le plus long
            if end > merged[-1][1]:
                merged[-1] = (merged[-1][0], end, text[merged[-1][0]:end])
        else:
            merged.append((start, end, matched))
    return merged


def protect_and_compress(text: str, compressor_fn, max_length: int) -> str:
    """Protège les segments techniques, compresse le reste, puis restaure.
    
    Args:
        text: Texte à compresser
        compressor_fn: Fonction de compression (text, max_len) -> compressed
        max_length: Longueur maximale cible
    
    Returns:
        Texte compressé avec segments protégés intacts.
    """
    if not text or len(text) <= max_length:
        return text
    
    segments = extract_protected_segments(text)
    if not segments:
        return compressor_fn(text, max_length)
    
    # Reconstruire en compressant seulement les parties non-protégées
    parts: list[str] = []
    last_end = 0
    remaining_budget = max_length
    
    # Budget pour les parties non-protégées
    protected_chars = sum(end - start for start, end, _ in segments)
    non_protected_budget = max(50, remaining_budget - protected_chars - 10)  # marge
    
    for start, end, matched in segments:
        if start > last_end:
            # Partie non-protégée avant ce segment
            before = text[last_end:start]
            if before.strip():
                compressed = compressor_fn(before, non_protected_budget)
                parts.append(compressed)
        parts.append(matched)
        last_end = end
    
    # Reste après le dernier segment
    if last_end < len(text):
        after = text[last_end:]
        if after.strip():
            compressed = compressor_fn(after, non_protected_budget)
            parts.append(compressed)
    
    result = "".join(parts)
    return result[:max_length] if len(result) > max_length else result