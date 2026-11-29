"""Gateway MCP avec compression shrink intégrée.

Wrapper qui compresse les descriptions avant exposition aux clients.
"""

from __future__ import annotations

import logging
from typing import Any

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

from .shrink import ShrinkMiddleware, ShrinkConfig

log = logging.getLogger("icyloom.mcp_middleware.gateway")


class ShrinkGateway:
    """Gateway MCP qui compresse descriptions tools/prompts/resources.
    
    S'utilise comme wrapper autour d'un ToolProxy ou serveur MCP existant.
    Intercepte list_tools, list_prompts, list_resources, list_resource_templates
    et compresse les descriptions avant retour au client.
    """
    
    def __init__(self, upstream: Any, config: ShrinkConfig | None = None):
        """Initialise le gateway.
        
        Args:
            upstream: Objet amont avec méthodes list_tools, list_prompts, etc.
            config: Configuration de compression.
        """
        self.upstream = upstream
        self.shrink = ShrinkMiddleware(config)
    
    async def list_tools(self, server_name: str | None = None, **kwargs) -> ListToolsResult:
        """Liste outils avec descriptions compressées."""
        result = await self.upstream.list_tools(server_name, **kwargs)
        return self.shrink.wrap_list_tools(result)
    
    async def list_prompts(self, server_name: str | None = None, **kwargs) -> ListPromptsResult:
        """Liste prompts avec descriptions compressées."""
        result = await self.upstream.list_prompts(server_name, **kwargs)
        return self.shrink.wrap_list_prompts(result)
    
    async def list_resources(self, server_name: str | None = None, **kwargs) -> ListResourcesResult:
        """Liste ressources avec descriptions compressées."""
        result = await self.upstream.list_resources(server_name, **kwargs)
        return self.shrink.wrap_list_resources(result)
    
    async def list_resource_templates(self, server_name: str | None = None, **kwargs) -> ListResourceTemplatesResult:
        """Liste templates ressources avec descriptions compressées."""
        result = await self.upstream.list_resource_templates(server_name, **kwargs)
        return self.shrink.wrap_list_resource_templates(result)
    
    # Délégation transparente pour les autres méthodes
    async def call_tool(self, server_name: str, tool_name: str, arguments: dict, **kwargs):
        """Appel d'outil - pas de compression (résultats déjà gérés par toolcompress)."""
        return await self.upstream.call_tool(server_name, tool_name, arguments, **kwargs)
    
    async def get_prompt(self, server_name: str, prompt_name: str, arguments: dict | None = None, **kwargs):
        """Récupération prompt - pas de compression sur le contenu."""
        return await self.upstream.get_prompt(server_name, prompt_name, arguments, **kwargs)
    
    async def read_resource(self, server_name: str, uri: str, **kwargs):
        """Lecture ressource - pas de compression sur le contenu."""
        return await self.upstream.read_resource(server_name, uri, **kwargs)
    
    async def subscribe_resource(self, server_name: str, uri: str, **kwargs):
        return await self.upstream.subscribe_resource(server_name, uri, **kwargs)
    
    async def unsubscribe_resource(self, server_name: str, uri: str, **kwargs):
        return await self.upstream.unsubscribe_resource(server_name, uri, **kwargs)
    
    def __getattr__(self, name: str):
        """Délégation transparente pour tout le reste."""
        return getattr(self.upstream, name)
    
    def get_compression_stats(self):
        """Retourne les statistiques de compression."""
        return self.shrink.get_stats()
    
    def reset_compression_stats(self):
        """Remet les stats à zéro."""
        self.shrink.reset_stats()


def create_shrink_gateway(upstream: Any, 
                          max_tool_desc: int = 120,
                          max_prompt_desc: int = 160,
                          max_resource_desc: int = 100,
                          max_template_desc: int = 120,
                          enable_filler_drop: bool = True) -> ShrinkGateway:
    """Factory pour créer un gateway shrink configuré."""
    config = ShrinkConfig(
        max_tool_description=max_tool_desc,
        max_prompt_description=max_prompt_desc,
        max_resource_description=max_resource_desc,
        max_resource_template_description=max_template_desc,
        enable_filler_drop=enable_filler_drop,
    )
    return ShrinkGateway(upstream, config)