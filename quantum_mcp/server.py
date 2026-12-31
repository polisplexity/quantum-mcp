"""Read-only local MCP server over standard input and output."""

from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from . import api, runtime


async def solve(request: dict[str, Any]) -> dict[str, Any]:
    """Return all optimal pairs by exact enumeration and the greedy baseline."""
    return await runtime.execute("solve", request)


async def compare(request: dict[str, Any]) -> dict[str, Any]:
    """Compare exact coverage with greedy, uniform references and local Aer sampling."""
    return await runtime.execute("compare", request)


async def thresholds(request: dict[str, Any]) -> dict[str, Any]:
    """Add thresholds_m (1–8 distinct distances) to the example shape. Return all optima."""
    return await runtime.execute("thresholds", request)


async def alternatives(request: dict[str, Any]) -> dict[str, Any]:
    """Add pair_a and pair_b (two site IDs each) to the example shape. Compare origins."""
    return await runtime.execute("alternatives", request)


def serve():
    service = FastMCP(
        "Polisplexity Quantum MCP",
        instructions="Use example for the request shape. Choose solve for decisions. "
                     "Compare provides an experimental local simulation.",
        log_level="WARNING",
    )
    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
    for operation in (api.capabilities, api.example, api.validate, solve, compare,
                      thresholds, alternatives):
        service.tool(annotations=hints)(operation)
    service.run(transport="stdio")
