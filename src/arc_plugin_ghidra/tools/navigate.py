"""Navigation tools that drive the analyst's Ghidra view."""
from __future__ import annotations

from typing import Any, ClassVar

from arc_plugin_ghidra.tools import ToolContext
from arc_plugin_ghidra.tools._base import ToolError, ToolInputSchema, bridge_post, require_str


class GhidraGoto:
    name: ClassVar[str] = "ghidra_goto"
    description: ClassVar[str] = (
        "Navigate the analyst's Ghidra CodeBrowser to a target (function name or "
        "address). Use to 'show me X' — the analyst's view jumps there."
    )

    def __init__(self, ctx: ToolContext) -> None:
        self._ctx = ctx

    @property
    def input_schema(self) -> ToolInputSchema:
        return ToolInputSchema(
            properties={
                "target": {
                    "type": "string",
                    "description": "Function name or address to navigate to.",
                }
            },
            required=["target"],
        )

    def execute(self, input: dict[str, Any]) -> str:
        target = require_str(input, "target")
        res = bridge_post(self._ctx, "goto", target=target)
        if not res.get("ok"):
            raise ToolError(f"could not navigate to {target!r}")
        self._ctx.emit("ghidra.navigated", {"target": target})
        return f"navigated Ghidra to {res.get('address', target)}"
