from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict  # JSON Schema, exactly as the MCP server advertises it


class MCPConnection(ABC):
    """One open connection to the MCP server, alive for a single voice request."""

    @property
    @abstractmethod
    def tools(self) -> list[ToolSpec]:
        """Tools the voice model is allowed to call."""

    @abstractmethod
    async def call_tool(self, name: str, arguments: dict) -> str:
        """Run a tool and return its result as text. Raise on failure."""


class MCPBlock(ABC):
    """
    THE MCP BLOCK.

    The voice model decides when to call tools; this block only (1) advertises the
    server's tools and (2) executes calls. Replace it by pointing the default client
    at the team's real server (env vars) or by subclassing this.
    """

    @abstractmethod
    def connect(self) -> AbstractAsyncContextManager[MCPConnection]:
        """Usage: `async with block.connect() as conn: ...`"""
