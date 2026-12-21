"""``penyaku mcp``: the entry point of the MCP server.

The protocol itself lives in the infrastructure adapter (``mcp`` SDK, stdio); this
module only composes it, so importing penyaku never pays for the SDK.
"""

from __future__ import annotations

from typing import Any

from penyaku.composition import build_mcp_server
from penyaku.gateway.mcp.gate import ConfirmationGate
from penyaku.gateway.mcp.handlers import McpHandlers, build_handlers

__all__ = ["build_handlers", "build_mcp_gateway", "run_mcp_server"]


def build_mcp_gateway(
    handlers: McpHandlers | None = None,
    gate: ConfirmationGate | None = None,
) -> Any:
    """The protocol server with the gateway handlers wired in (an SDK object; duck-typed here).

    The wiring goes through the composition root: the ``mcp`` SDK import stays inside
    the infrastructure adapter, and only ``penyaku mcp`` ever pays for it.
    """
    return build_mcp_server(handlers if handlers is not None else build_handlers(gate))


def run_mcp_server() -> None:
    """Serve the MCP server on stdio until the client closes the connection."""
    build_mcp_gateway().run()
