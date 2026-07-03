"""Tool context shared by all Ghidra tools.

Tools hold a ToolContext (constructor injection) rather than reaching for
globals. It carries the HTTP client to the Ghidra extension plus an
event-emit shim.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from arc_plugin_ghidra.bridge import GhidraClient


@dataclass
class ToolContext:
    bridge: GhidraClient
    _bus: Any = None

    def bind_bus(self, bus: Any) -> None:
        self._bus = bus

    def emit(self, event_type: str, payload: dict[str, Any], *, stage: str = "tool") -> None:
        if self._bus is None:
            return
        from arc_plugin_ghidra.tools._base import make_event

        evt = make_event(event_type, payload, stage)
        if evt is not None:
            self._bus.emit(evt)
