"""The MCP gateway: the four CLI capabilities as MCP tools, with a human-approval gate."""

from penyaku.gateway.mcp.gate import (
    ConfirmationGate,
    GateError,
    PlacementBinding,
    token_ttl_seconds_from_environment,
)
from penyaku.gateway.mcp.handlers import McpHandlers, build_handlers
from penyaku.gateway.mcp.server import build_mcp_gateway, run_mcp_server

__all__ = [
    "ConfirmationGate",
    "GateError",
    "McpHandlers",
    "PlacementBinding",
    "build_handlers",
    "build_mcp_gateway",
    "run_mcp_server",
    "token_ttl_seconds_from_environment",
]
