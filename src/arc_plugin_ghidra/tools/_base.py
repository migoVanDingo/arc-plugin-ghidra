"""Shared plumbing for Ghidra tools.

Import-guards for the arc plugin API (so the package imports and unit-tests
run without arc installed), plus a couple of tiny helpers every tool reuses.
Underscore-prefixed — not part of any public surface.
"""
from __future__ import annotations

from typing import Any

try:
    from arc.plugin_api import ToolError, ToolInputSchema
except ImportError:  # pragma: no cover — tests / wheel-inspection without arc
    class ToolError(Exception):  # type: ignore[no-redef]
        pass

    class ToolInputSchema:  # type: ignore[no-redef]
        def __init__(self, properties: dict, required: list) -> None:
            self.properties = properties
            self.required = required

        def to_json_schema(self) -> dict:
            return {
                "type": "object",
                "properties": self.properties,
                "required": self.required,
            }


def make_event(event_type: str, payload: dict[str, Any], stage: str) -> Any:
    """Build a RuntimeEvent if arc is present; return None otherwise."""
    try:
        from arc.plugin_api import RuntimeEvent
    except ImportError:  # pragma: no cover
        return None
    return RuntimeEvent(type=event_type, payload=payload, stage=stage)


def require_str(input: dict[str, Any], key: str) -> str:
    """Pull a required non-empty string arg or raise a model-actionable error."""
    val = str(input.get(key, "") or "").strip()
    if not val:
        raise ToolError(f"`{key}` is required and must be non-empty")
    return val


def bridge_get(ctx: Any, path: str, *, timeout: int | None = None, **params: Any) -> dict:
    """GET a bridge endpoint; map connection/remote failure to ToolError."""
    from arc_plugin_ghidra.bridge import BridgeError

    try:
        return ctx.bridge.get(path, timeout=timeout, **params)
    except BridgeError as exc:
        raise ToolError(str(exc)) from exc


def bridge_post(ctx: Any, path: str, *, timeout: int | None = None, **fields: Any) -> dict:
    """POST to a bridge endpoint; map connection/remote failure to ToolError."""
    from arc_plugin_ghidra.bridge import BridgeError

    try:
        return ctx.bridge.post(path, timeout=timeout, **fields)
    except BridgeError as exc:
        raise ToolError(str(exc)) from exc
