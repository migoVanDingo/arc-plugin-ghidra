"""Read-only Ghidra tools: current location, decompile, functions, disassembly,
xrefs, strings. Each is one HTTP call to the arc_ghidra_bridge extension."""
from __future__ import annotations

from typing import Any, ClassVar

from arc_plugin_ghidra.tools import ToolContext
from arc_plugin_ghidra.tools._base import (
    ToolError,
    ToolInputSchema,
    bridge_get,
    require_str,
)

_MAX_RESULTS = 5000


class GhidraCurrentLocation:
    name: ClassVar[str] = "ghidra_current_location"
    description: ClassVar[str] = (
        "Report where the analyst's cursor is in the live Ghidra CodeBrowser: "
        "current program, address, and containing function. Use this to answer "
        "'what am I looking at?' / 'where am I?' / 'what function am I in?'."
    )

    def __init__(self, ctx: ToolContext) -> None:
        self._ctx = ctx

    @property
    def input_schema(self) -> ToolInputSchema:
        return ToolInputSchema(properties={}, required=[])

    def execute(self, input: dict[str, Any]) -> str:
        loc = bridge_get(self._ctx, "current_location")
        if not loc.get("program"):
            return "No program is open in Ghidra."
        fn = loc.get("function")
        fn_line = (
            f"{fn['name']} (entry {fn['entry']})" if fn else "(not inside a function)"
        )
        return (
            f"program:  {loc['program']}\n"
            f"address:  {loc.get('address')}\n"
            f"function: {fn_line}"
        )


class GhidraDecompile:
    name: ClassVar[str] = "ghidra_decompile"
    description: ClassVar[str] = (
        "Decompile a function to C pseudocode. `target` is a function name or an "
        "address inside it. Omit `target` to decompile the function at the "
        "analyst's current cursor."
    )

    def __init__(self, ctx: ToolContext) -> None:
        self._ctx = ctx

    @property
    def input_schema(self) -> ToolInputSchema:
        return ToolInputSchema(
            properties={
                "target": {
                    "type": "string",
                    "description": "Function name or address. Omit for the current function.",
                }
            },
            required=[],
        )

    def execute(self, input: dict[str, Any]) -> str:
        target = str(input.get("target", "") or "").strip()
        res = bridge_get(
            self._ctx,
            "decompile",
            timeout=self._ctx.bridge.decompile_timeout + 5,
            target=target or None,
            timeout_secs=self._ctx.bridge.decompile_timeout,
        )
        code = res.get("code")
        if not code:
            raise ToolError(f"could not decompile {target or '(cursor)'!r}")
        self._ctx.emit("ghidra.decompiled", {"function": res.get("function")})
        return code


class GhidraListFunctions:
    name: ClassVar[str] = "ghidra_list_functions"
    description: ClassVar[str] = (
        "List functions in the current program, optionally filtered by a "
        "case-insensitive substring of the name. Returns name, entry address, size."
    )

    def __init__(self, ctx: ToolContext) -> None:
        self._ctx = ctx

    @property
    def input_schema(self) -> ToolInputSchema:
        return ToolInputSchema(
            properties={
                "filter": {
                    "type": "string",
                    "description": "Case-insensitive substring to match function names.",
                },
                "limit": {
                    "type": "integer",
                    "description": f"Max results (1-{_MAX_RESULTS}).",
                    "default": 100,
                    "minimum": 1,
                    "maximum": _MAX_RESULTS,
                },
            },
            required=[],
        )

    def execute(self, input: dict[str, Any]) -> str:
        needle = str(input.get("filter", "") or "")
        limit = max(1, min(int(input.get("limit", 100)), _MAX_RESULTS))
        rows = bridge_get(self._ctx, "functions", filter=needle, limit=limit).get("functions", [])
        if not rows:
            return "No matching functions." if needle else "No functions found."
        lines = [f"{r['entry']}  {r['name']}  ({r['size']} bytes)" for r in rows]
        header = f"{len(rows)} function(s)" + (f" matching {needle!r}" if needle else "")
        return header + ":\n" + "\n".join(lines)


class GhidraDisassemble:
    name: ClassVar[str] = "ghidra_disassemble"
    description: ClassVar[str] = (
        "Return the disassembly listing starting at an address, for `count` "
        "instructions/code units."
    )

    def __init__(self, ctx: ToolContext) -> None:
        self._ctx = ctx

    @property
    def input_schema(self) -> ToolInputSchema:
        return ToolInputSchema(
            properties={
                "address": {"type": "string", "description": "Start address, e.g. 0x401000."},
                "count": {
                    "type": "integer",
                    "description": "Number of code units (1-500).",
                    "default": 32,
                    "minimum": 1,
                    "maximum": 500,
                },
            },
            required=["address"],
        )

    def execute(self, input: dict[str, Any]) -> str:
        addr = require_str(input, "address")
        count = max(1, min(int(input.get("count", 32)), 500))
        rows = bridge_get(self._ctx, "disassemble", address=addr, count=count).get("lines", [])
        if not rows:
            raise ToolError(f"no code at {addr!r} (undefined, or not an instruction)")
        return "\n".join(f"{r['address']}  {r['text']}" for r in rows)


class GhidraXrefs:
    name: ClassVar[str] = "ghidra_xrefs"
    description: ClassVar[str] = (
        "List cross-references to and from a target (function name or address). "
        "'to' = who references it; 'from' = what it references."
    )

    def __init__(self, ctx: ToolContext) -> None:
        self._ctx = ctx

    @property
    def input_schema(self) -> ToolInputSchema:
        return ToolInputSchema(
            properties={
                "target": {
                    "type": "string",
                    "description": "Function name or address to find xrefs for.",
                }
            },
            required=["target"],
        )

    def execute(self, input: dict[str, Any]) -> str:
        target = require_str(input, "target")
        res = bridge_get(self._ctx, "xrefs", target=target)
        to = res.get("to", [])
        frm = res.get("from", [])
        out = [f"xrefs for {res.get('address')}:"]
        out.append(f"  to ({len(to)}):")
        out += [f"    {r['from']}  {r['type']}" for r in to] or ["    (none)"]
        out.append(f"  from ({len(frm)}):")
        out += [f"    {r['to']}  {r['type']}" for r in frm] or ["    (none)"]
        return "\n".join(out)


class GhidraStrings:
    name: ClassVar[str] = "ghidra_strings"
    description: ClassVar[str] = (
        "List defined strings in the current program, optionally filtered by a "
        "case-insensitive substring of the string value."
    )

    def __init__(self, ctx: ToolContext) -> None:
        self._ctx = ctx

    @property
    def input_schema(self) -> ToolInputSchema:
        return ToolInputSchema(
            properties={
                "filter": {
                    "type": "string",
                    "description": "Case-insensitive substring to match string contents.",
                },
                "limit": {
                    "type": "integer",
                    "description": f"Max results (1-{_MAX_RESULTS}).",
                    "default": 100,
                    "minimum": 1,
                    "maximum": _MAX_RESULTS,
                },
            },
            required=[],
        )

    def execute(self, input: dict[str, Any]) -> str:
        needle = str(input.get("filter", "") or "")
        limit = max(1, min(int(input.get("limit", 100)), _MAX_RESULTS))
        rows = bridge_get(self._ctx, "strings", filter=needle, limit=limit).get("strings", [])
        if not rows:
            return "No matching strings." if needle else "No defined strings found."
        return "\n".join(f"{r['address']}  {r['value']}" for r in rows)
