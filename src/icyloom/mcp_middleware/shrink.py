"""Middleware principal de compression MCP (Shrink).

Wrapper qui intercepte les descriptions tools/prompts/resources
et les compresse avant exposition aux clients MCP.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Callable

from mcp.types import (
    Tool,
    Prompt,
    Resource,
    ResourceTemplate,
    ListToolsResult,
    ListPromptsResult,
    ListResourcesResult,
    ListResourceTemplatesResult,
)

from .preserve_patterns import PROTECTED_PATTERNS, extract_protected_segments, is_protected, protect_and_compress
from .filler_drop import drop_filler, drop_filler_preserving, shorten_smart

log = logging.getLogger("icyloom.mcp_middleware.shrink")


@dataclass
class ShrinkConfig:
    """Configuration du middleware shrink."""
    max_tool_description: int = 120
    max_prompt_description: int = 160
    max_resource_description: int = 100
    max_resource_template_description: int = 120
    enable_filler_drop: bool = True
    filler_passes: int = 8
    protect_patterns: tuple = field(default_factory=lambda: PROTECTED_PATTERNS)
    log_compression: bool = True


@dataclass
class CompressionStats:
    """Statistiques de compression."""
    original_chars: int = 0
    compressed_chars: int = 0
    tools_processed: int = 0
    prompts_processed: int = 0
    resources_processed: int = 0
    templates_processed: int = 0
    
    @property
    def reduction_pct(self) -> float:
        if self.original_chars == 0:
            return 0.0
        return (1 - self.compressed_chars / self.original_chars) * 100


class ShrinkMiddleware:
    """Middleware de compression pour serveur MCP.
    
    S'insère entre le registre d'outils et le client MCP pour compresser
    toutes les descriptions exposées (tools, prompts, resources, templates).
    """
    
    def __init__(self, config: ShrinkConfig | None = None):
        self.config = config or ShrinkConfig()
        self.stats = CompressionStats()
    
    def shrink_description(self, text: str, max_length: int) -> str:
        """Compresse une description en préservant le contenu technique."""
        if not text or len(text) <= max_length:
            return text
        
        original = text
        protected = extract_protected_segments(text)
        
        # 1. Drop filler (8 passes)
        if self.config.enable_filler_drop:
            text = drop_filler_preserving(text, protected, self.config.filler_passes)
            # Re-extract protected segments after filler drop (positions changed)
            protected = extract_protected_segments(text)
        
        # 2. Raccourcir intelligemment
        text = shorten_smart(text, max_length, protected)
        
        if self.config.log_compression and len(original) != len(text):
            reduction = (1 - len(text) / len(original)) * 100
            log.debug("Shrink: %d→%d chars (%.1f%% reduction)", len(original), len(text), reduction)
        
        return text
    
    def shrink_tool(self, tool: Tool) -> Tool:
        """Compresse la description d'un outil."""
        if not tool.description:
            return tool
        
        original_desc = tool.description
        compressed = self.shrink_description(original_desc, self.config.max_tool_description)
        
        if compressed != original_desc:
            self.stats.original_chars += len(original_desc)
            self.stats.compressed_chars += len(compressed)
            self.stats.tools_processed += 1
            return Tool(
                name=tool.name,
                description=compressed,
                inputSchema=tool.input_schema,
                annotations=tool.annotations,
            )
        return tool
    
    def shrink_prompt(self, prompt: Prompt) -> Prompt:
        """Compresse la description d'un prompt."""
        if not prompt.description:
            return prompt
        
        original_desc = prompt.description
        compressed = self.shrink_description(original_desc, self.config.max_prompt_description)
        
        if compressed != original_desc:
            self.stats.original_chars += len(original_desc)
            self.stats.compressed_chars += len(compressed)
            self.stats.prompts_processed += 1
            return Prompt(
                name=prompt.name,
                description=compressed,
                arguments=prompt.arguments,
            )
        return prompt
    
    def shrink_resource(self, resource: Resource) -> Resource:
        """Compresse la description d'une ressource."""
        if not resource.description:
            return resource
        
        original_desc = resource.description
        compressed = self.shrink_description(original_desc, self.config.max_resource_description)
        
        if compressed != original_desc:
            self.stats.original_chars += len(original_desc)
            self.stats.compressed_chars += len(compressed)
            self.stats.resources_processed += 1
            return Resource(
                uri=resource.uri,
                name=resource.name,
                description=compressed,
                mimeType=resource.mimeType,
                annotations=resource.annotations,
            )
        return resource
    
    def shrink_resource_template(self, template: ResourceTemplate) -> ResourceTemplate:
        """Compresse la description d'un template de ressource."""
        if not template.description:
            return template
        
        original_desc = template.description
        compressed = self.shrink_description(original_desc, self.config.max_resource_template_description)
        
        if compressed != original_desc:
            self.stats.original_chars += len(original_desc)
            self.stats.compressed_chars += len(compressed)
            self.stats.templates_processed += 1
            return ResourceTemplate(
                uriTemplate=template.uriTemplate,
                name=template.name,
                description=compressed,
                mimeType=template.mimeType,
                annotations=template.annotations,
            )
        return template
    
    # --- Wrappers pour résultats de liste ---
    
    def wrap_list_tools(self, result: ListToolsResult) -> ListToolsResult:
        """Compresse la liste des outils."""
        if not result.tools:
            return result
        
        compressed_tools = [self.shrink_tool(t) for t in result.tools]
        return ListToolsResult(tools=compressed_tools, nextCursor=result.next_cursor)
    
    def wrap_list_prompts(self, result: ListPromptsResult) -> ListPromptsResult:
        """Compresse la liste des prompts."""
        if not result.prompts:
            return result
        
        compressed_prompts = [self.shrink_prompt(p) for p in result.prompts]
        return ListPromptsResult(prompts=compressed_prompts, nextCursor=result.next_cursor)
    
    def wrap_list_resources(self, result: ListResourcesResult) -> ListResourcesResult:
        """Compresse la liste des ressources."""
        if not result.resources:
            return result
        
        compressed_resources = [self.shrink_resource(r) for r in result.resources]
        return ListResourcesResult(resources=compressed_resources, nextCursor=result.next_cursor)
    
    def wrap_list_resource_templates(self, result: ListResourceTemplatesResult) -> ListResourceTemplatesResult:
        """Compresse la liste des templates de ressources."""
        if not result.resourceTemplates:
            return result
        
        compressed_templates = [self.shrink_resource_template(t) for t in result.resourceTemplates]
        return ListResourceTemplatesResult(resourceTemplates=compressed_templates, nextCursor=result.next_cursor)
    
    def get_stats(self) -> CompressionStats:
        """Retourne les statistiques de compression."""
        return self.stats
    
    def reset_stats(self) -> None:
        """Remet les statistiques à zéro."""
        self.stats = CompressionStats()


def shrink_description(text: str, max_length: int = 120, 
                       enable_filler_drop: bool = True,
                       passes: int = 8) -> str:
    """Fonction utilitaire pour compresser une description standalone.
    
    Args:
        text: Texte à compresser
        max_length: Longueur maximale
        enable_filler_drop: Activer suppression filler
        passes: Nombre de passes filler drop
    
    Returns:
        Description compressée.
    """
    config = ShrinkConfig(
        max_tool_description=max_length,
        max_prompt_description=max_length,
        max_resource_description=max_length,
        max_resource_template_description=max_length,
        enable_filler_drop=enable_filler_drop,
        filler_passes=passes,
    )
    middleware = ShrinkMiddleware(config)
    return middleware.shrink_description(text, max_length)


def shrink_tool_schema(tool: Tool, max_desc: int = 120) -> Tool:
    """Compresse la description d'un outil (fonction utilitaire)."""
    config = ShrinkConfig(max_tool_description=max_desc)
    middleware = ShrinkMiddleware(config)
    return middleware.shrink_tool(tool)