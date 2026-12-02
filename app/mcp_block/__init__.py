from ..config import Settings
from ..loader import load_class
from .base import MCPBlock, MCPConnection, ToolSpec

__all__ = ["MCPBlock", "MCPConnection", "ToolSpec", "build_mcp_block"]


def build_mcp_block(settings: Settings) -> MCPBlock:
    name = settings.mcp_block.strip()
    if name == "default":
        from .client import MCPClientBlock

        return MCPClientBlock(settings)
    return load_class(name)(settings)
