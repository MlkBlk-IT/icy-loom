"""Middleware MCP pour compression des descriptions (shrink).

Inspiré de caveman-shrink : compresse descriptions tools/prompts/resources
tout en préservant code, URLs, chemins, identifiants techniques.
"""

from .shrink import ShrinkMiddleware, shrink_description, shrink_tool_schema, ShrinkConfig, CompressionStats
from .preserve_patterns import PROTECTED_PATTERNS, is_protected, extract_protected_segments, protect_and_compress
from .filler_drop import drop_filler, drop_filler_preserving, shorten_smart, FILLER_PATTERNS
from .gateway import ShrinkGateway, create_shrink_gateway

__all__ = [
    "ShrinkMiddleware",
    "shrink_description",
    "shrink_tool_schema",
    "ShrinkConfig",
    "CompressionStats",
    "PROTECTED_PATTERNS",
    "is_protected",
    "extract_protected_segments",
    "protect_and_compress",
    "drop_filler",
    "drop_filler_preserving",
    "shorten_smart",
    "FILLER_PATTERNS",
    "ShrinkGateway",
    "create_shrink_gateway",
]