import asyncio
import json
import os
import shlex
import sys
from contextlib import asynccontextmanager

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

from ..config import ROOT, Settings
from .base import MCPBlock, MCPConnection, ToolSpec


DEFAULT_SERVER = ROOT / "mcp_servers" / "demo_server.py"


def parse_args(value: str) -> list[str]:
    """Split MCP_ARGS. POSIX shlex would eat the backslashes in Windows paths."""
    if os.name != "nt":
        return shlex.split(value)
    return [a.strip("\"'") for a in shlex.split(value, posix=False)]


class _Connection(MCPConnection):
    def __init__(self, session: ClientSession, tools: list[ToolSpec], timeout: float):
        self._session = session
        self._tools = tools
        self._timeout = timeout

    @property
    def tools(self) -> list[ToolSpec]:
        return self._tools

    async def call_tool(self, name: str, arguments: dict) -> str:
        if name not in {t.name for t in self._tools}:  # the model can only use exposed tools
            raise ValueError(f"Tool '{name}' is not available")
        async with asyncio.timeout(self._timeout):
            result = await self._session.call_tool(name, arguments)
        text = "\n".join(c.text for c in result.content if getattr(c, "type", None) == "text").strip()
        if not text and getattr(result, "structuredContent", None):
            text = json.dumps(result.structuredContent)
        if result.isError:
            raise RuntimeError(text or "MCP tool reported an error")
        return text


class MCPClientBlock(MCPBlock):
    """Generic MCP client. Works with any MCP server over stdio or streamable HTTP."""

    def __init__(self, settings: Settings):
        self.s = settings

    @asynccontextmanager
    async def _session(self):
        s = self.s
        if s.mcp_transport == "stdio":
            params = StdioServerParameters(
                command=s.mcp_command or sys.executable,
                args=parse_args(s.mcp_args) if s.mcp_args else [str(DEFAULT_SERVER)],
            )
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session
        elif s.mcp_transport == "http":
            headers = {"Authorization": f"Bearer {s.mcp_auth_token}"} if s.mcp_auth_token else None
            async with streamable_http_client(s.mcp_url, headers=headers) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    yield session
        else:
            raise ValueError(f"Unknown MCP_TRANSPORT '{s.mcp_transport}'")

    @asynccontextmanager
    async def connect(self):
        async with self._session() as session:
            listed = await session.list_tools()  # first page only; fine for typical servers
            allow = set(self.s.tool_allowlist)
            tools = [
                ToolSpec(t.name, t.description or "", t.inputSchema or {})
                for t in listed.tools
                if not allow or t.name in allow
            ]
            yield _Connection(session, tools, self.s.mcp_tool_timeout_s)
