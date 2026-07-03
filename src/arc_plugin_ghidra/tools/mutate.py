"""Mutating Ghidra tools: rename, comment, label. Each runs inside a Ghidra
transaction on the extension side, so the change appears live in the analyst's
CodeBrowser and lands in their undo history."""
from __future__ import annotations

from typing import Any, ClassVar

from arc_plugin_ghidra.tools import ToolContext
from arc_plugin_ghidra.tools._base import (
    ToolInputSchema,
    bridge_post,
    require_str,
)


class GhidraRenameFunction:
    name: ClassVar[str] = "ghidra_rename_function"
    description: ClassVar[str] = (
        "Rename a function. `target` is the current name or an address inside it; "
        "`new_name` is the new name. The rename appears live in Ghidra."
    )

    def __init__(self, ctx: ToolContext) -> None:
        self._ctx = ctx

    @property
    def input_schema(self) -> ToolInputSchema:
        return ToolInputSchema(
            properties={
                "target": {
                    "type": "string",
                    "description": "Current function name or an address inside it.",
                },
                "new_name": {"type": "string", "description": "New function name."},
            },
            required=["target", "new_name"],
        )

    def execute(self, input: dict[str, Any]) -> str:
        target = require_str(input, "target")
        new_name = require_str(input, "new_name")
        res = bridge_post(self._ctx, "rename_function", target=target, new_name=new_name)
        self._ctx.emit(
            "ghidra.renamed_function",
            {"entry": res.get("entry"), "new": res.get("new")},
        )
        return f"renamed {res.get('old')} -> {res.get('new')} at {res.get('entry')}"


class GhidraSetComment:
    name: ClassVar[str] = "ghidra_set_comment"
    description: ClassVar[str] = (
        "Set a comment at an address. `kind` is one of eol, pre, post, plate, "
        "repeatable (default eol). Pass empty `text` to clear it."
    )

    _KINDS = ("eol", "pre", "post", "plate", "repeatable")

    def __init__(self, ctx: ToolContext) -> None:
        self._ctx = ctx

    @property
    def input_schema(self) -> ToolInputSchema:
        return ToolInputSchema(
            properties={
                "address": {"type": "string", "description": "Address to comment at."},
                "text": {"type": "string", "description": "Comment text ('' clears)."},
                "kind": {
                    "type": "string",
                    "description": "Comment kind.",
                    "enum": list(self._KINDS),
                    "default": "eol",
                },
            },
            required=["address", "text"],
        )

    def execute(self, input: dict[str, Any]) -> str:
        addr = require_str(input, "address")
        text = str(input.get("text", ""))
        kind = str(input.get("kind", "eol") or "eol").lower()
        if kind not in self._KINDS:
            kind = "eol"
        bridge_post(self._ctx, "set_comment", address=addr, kind=kind, text=text)
        self._ctx.emit("ghidra.set_comment", {"address": addr, "kind": kind})
        verb = "cleared" if not text else "set"
        return f"{verb} {kind} comment at {addr}"


class GhidraCreateLabel:
    name: ClassVar[str] = "ghidra_create_label"
    description: ClassVar[str] = "Create a user-defined label (symbol) at an address."

    def __init__(self, ctx: ToolContext) -> None:
        self._ctx = ctx

    @property
    def input_schema(self) -> ToolInputSchema:
        return ToolInputSchema(
            properties={
                "address": {"type": "string", "description": "Address to label."},
                "name": {"type": "string", "description": "Label name."},
            },
            required=["address", "name"],
        )

    def execute(self, input: dict[str, Any]) -> str:
        addr = require_str(input, "address")
        name = require_str(input, "name")
        bridge_post(self._ctx, "create_label", address=addr, name=name)
        self._ctx.emit("ghidra.created_label", {"address": addr, "name": name})
        return f"created label {name} at {addr}"
