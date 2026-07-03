"""GhidraPlugin — the class arc loads via the `arc.plugins` entry point.

Session-scoped (Shape A): owns one BridgeConn for the session and contributes
the Ghidra tools bound to it. The connection itself is lazy — see bridge.py —
so we register tools unconditionally and never fail the session just because
Ghidra isn't up yet. Each tool call (re)connects as needed.
"""
from __future__ import annotations

from typing import Any

try:
    from arc.plugin_api import (
        PluginBuildContext,
        RuntimeEvent,
        SessionContext,
        Tool,
        TurnOutcome,
    )
except ImportError:  # pragma: no cover — installable / inspectable without arc
    PluginBuildContext = Any  # type: ignore[misc, assignment]
    RuntimeEvent = Any        # type: ignore[misc, assignment]
    SessionContext = Any      # type: ignore[misc, assignment]
    Tool = Any                # type: ignore[misc, assignment]
    TurnOutcome = Any         # type: ignore[misc, assignment]

from arc_plugin_ghidra.bridge import DEFAULT_HOST, DEFAULT_PORT, GhidraClient
from arc_plugin_ghidra.tools import ToolContext
from arc_plugin_ghidra.tools.mutate import (
    GhidraCreateLabel,
    GhidraRenameFunction,
    GhidraSetComment,
)
from arc_plugin_ghidra.tools.navigate import GhidraGoto
from arc_plugin_ghidra.tools.query import (
    GhidraCurrentLocation,
    GhidraDecompile,
    GhidraDisassemble,
    GhidraListFunctions,
    GhidraStrings,
    GhidraXrefs,
)

_TOOL_CLASSES = (
    GhidraCurrentLocation,
    GhidraDecompile,
    GhidraListFunctions,
    GhidraDisassemble,
    GhidraXrefs,
    GhidraStrings,
    GhidraRenameFunction,
    GhidraSetComment,
    GhidraCreateLabel,
    GhidraGoto,
)


class GhidraPlugin:
    name = "ghidra"

    def __init__(
        self,
        *,
        host: str,
        port: int,
        timeout: int,
        decompile_timeout: int,
    ) -> None:
        self._bridge = GhidraClient(
            host=host,
            port=port,
            timeout=timeout,
            decompile_timeout=decompile_timeout,
        )
        self._ctx = ToolContext(bridge=self._bridge)
        self._bus: Any = None
        self._tools: list[Any] = []

    # ── Bus binding ──────────────────────────────────────────────────────────

    def bind_bus(self, bus: Any) -> None:
        self._bus = bus
        self._ctx.bind_bus(bus)

    # ── Lifecycle ──────────────────────────────────────────────────────────────

    def on_session_start(self, ctx: SessionContext) -> None:
        # Tools register unconditionally; the bridge connects lazily on first
        # use. We do NOT probe Ghidra here — the analyst may bring it up later.
        self._tools = [cls(self._ctx) for cls in _TOOL_CLASSES]
        self._emit(
            "ghidra.ready",
            {"endpoint": self._bridge.endpoint, "tools": [t.name for t in self._tools]},
        )

    def on_session_end(self, ctx: SessionContext, outcome: TurnOutcome | None) -> None:
        # HTTP client is stateless — nothing to close. The extension keeps
        # serving in Ghidra across arc sessions.
        self._tools = []

    # ── Tool contribution ──────────────────────────────────────────────────────

    def provides_tools(self) -> list[Tool]:
        return list(self._tools)

    # ── Internal ────────────────────────────────────────────────────────────────

    def _emit(self, event_type: str, payload: dict[str, Any]) -> None:
        if self._bus is None:
            return
        self._bus.emit(RuntimeEvent(type=event_type, payload=payload, stage="plugin"))


def build(config: dict, build_ctx: PluginBuildContext) -> GhidraPlugin:
    plugin = GhidraPlugin(
        host=str(config.get("host", DEFAULT_HOST)),
        port=int(config.get("port", DEFAULT_PORT)),
        timeout=int(config.get("timeout", 10)),
        decompile_timeout=int(config.get("decompile_timeout", 60)),
    )
    if getattr(build_ctx, "bus", None) is not None:
        plugin.bind_bus(build_ctx.bus)
    return plugin
