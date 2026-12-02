"""
Demo MCP server: a stand-in for the team's real one. The voice model discovers these
tools automatically and decides when to call them. Replace this file (or just point the
API at the real server via env vars); nothing else changes.

Standalone over HTTP:  python mcp_servers/demo_server.py --transport http
(default is stdio, which the API spawns itself)
"""
import os
import argparse
import ast
import operator
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("demo-voice-tools", host="127.0.0.1", port=8001)

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg,
}


def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ValueError("Unsupported expression")


@mcp.tool()
def get_current_time(timezone: str = "UTC") -> str:
    """Get the current date and time in an IANA timezone, e.g. 'Africa/Cairo' or 'America/New_York'."""
    try:
        now = datetime.now(ZoneInfo(timezone))
    except ZoneInfoNotFoundError:
        return f"Unknown timezone '{timezone}'."
    return now.strftime(f"%A, %d %B %Y, %H:%M ({timezone})")


@mcp.tool()
def calculate(expression: str) -> str:
    """Evaluate an arithmetic expression using + - * / ** % and parentheses, e.g. '(12 + 8) * 3'."""
    try:
        return str(_eval(ast.parse(expression, mode="eval").body))
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError):
        return "I could not evaluate that expression."


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    args = ap.parse_args()
    mcp.run(transport="streamable-http" if args.transport == "http" else "stdio")
