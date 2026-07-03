"""Tool behavior against a FakeBridge: formatting, arg validation, event
emission, and BridgeError -> ToolError mapping. Response shapes mirror the
JSON the Ghidra extension returns."""
from __future__ import annotations

import pytest

from arc_plugin_ghidra.bridge import BridgeError
from arc_plugin_ghidra.tools import ToolContext
from arc_plugin_ghidra.tools._base import ToolError
from arc_plugin_ghidra.tools.mutate import GhidraRenameFunction, GhidraSetComment
from arc_plugin_ghidra.tools.navigate import GhidraGoto
from arc_plugin_ghidra.tools.query import (
    GhidraCurrentLocation,
    GhidraDecompile,
    GhidraListFunctions,
    GhidraXrefs,
)


def ctx(fake_bridge, bus=None):
    c = ToolContext(bridge=fake_bridge)
    if bus is not None:
        c.bind_bus(bus)
    return c


def test_current_location_formats(fake_bridge):
    fake_bridge.responses["current_location"] = {
        "program": "a.out",
        "address": "0x401000",
        "function": {"name": "main", "entry": "0x401000"},
    }
    out = GhidraCurrentLocation(ctx(fake_bridge)).execute({})
    assert "a.out" in out and "main" in out and "0x401000" in out


def test_current_location_no_program(fake_bridge):
    fake_bridge.responses["current_location"] = {"program": None}
    assert "No program" in GhidraCurrentLocation(ctx(fake_bridge)).execute({})


def test_decompile_passes_target_and_timeout(fake_bridge):
    fake_bridge.responses["decompile"] = {"function": "sub_401000", "code": "int f(){}"}
    out = GhidraDecompile(ctx(fake_bridge)).execute({"target": "sub_401000"})
    assert "int f(){}" in out
    method, path, params = fake_bridge.calls[-1]
    assert (method, path) == ("GET", "decompile")
    assert params["target"] == "sub_401000"
    assert params["timeout_secs"] == 60


def test_decompile_current_function_sends_no_target(fake_bridge):
    fake_bridge.responses["decompile"] = {"function": "main", "code": "void main(){}"}
    GhidraDecompile(ctx(fake_bridge)).execute({})
    _, _, params = fake_bridge.calls[-1]
    assert params["target"] is None


def test_decompile_empty_result_raises(fake_bridge):
    fake_bridge.responses["decompile"] = {"function": None, "code": None}
    with pytest.raises(ToolError):
        GhidraDecompile(ctx(fake_bridge)).execute({"target": "nope"})


def test_list_functions_filter_passed_through(fake_bridge):
    fake_bridge.responses["functions"] = {
        "functions": [{"name": "encrypt", "entry": "0x401200", "size": 120}]
    }
    out = GhidraListFunctions(ctx(fake_bridge)).execute({"filter": "enc", "limit": 5})
    assert "encrypt" in out and "0x401200" in out
    _, _, params = fake_bridge.calls[-1]
    assert params == {"filter": "enc", "limit": 5}


def test_xrefs_formats_both_directions(fake_bridge):
    fake_bridge.responses["xrefs"] = {
        "address": "0x401000",
        "to": [{"from": "0x401500", "type": "CALL"}],
        "from": [{"to": "0x402000", "type": "DATA"}],
    }
    out = GhidraXrefs(ctx(fake_bridge)).execute({"target": "main"})
    assert "0x401500" in out and "0x402000" in out


def test_rename_emits_event_and_summarizes(fake_bridge, bus):
    fake_bridge.responses["rename_function"] = {
        "old": "FUN_401000",
        "new": "parse_header",
        "entry": "0x401000",
    }
    out = GhidraRenameFunction(ctx(fake_bridge, bus)).execute(
        {"target": "0x401000", "new_name": "parse_header"}
    )
    assert "FUN_401000 -> parse_header" in out
    assert "ghidra.renamed_function" in bus.types()
    method, path, _ = fake_bridge.calls[-1]
    assert (method, path) == ("POST", "rename_function")


def test_rename_requires_new_name(fake_bridge):
    with pytest.raises(ToolError):
        GhidraRenameFunction(ctx(fake_bridge)).execute({"target": "main", "new_name": "  "})


def test_set_comment_clear_vs_set(fake_bridge):
    fake_bridge.responses["set_comment"] = {"ok": True}
    t = GhidraSetComment(ctx(fake_bridge))
    assert "set eol" in t.execute({"address": "0x401000", "text": "hi"})
    assert "cleared eol" in t.execute({"address": "0x401000", "text": ""})


def test_set_comment_bad_kind_falls_back_to_eol(fake_bridge):
    fake_bridge.responses["set_comment"] = {"ok": True}
    GhidraSetComment(ctx(fake_bridge)).execute(
        {"address": "0x401000", "text": "x", "kind": "bogus"}
    )
    _, _, params = fake_bridge.calls[-1]
    assert params["kind"] == "eol"


def test_goto_failure_raises(fake_bridge):
    fake_bridge.responses["goto"] = {"ok": False}
    with pytest.raises(ToolError):
        GhidraGoto(ctx(fake_bridge)).execute({"target": "nowhere"})


def test_bridge_error_becomes_tool_error(fake_bridge):
    fake_bridge.raise_error = BridgeError("Ghidra bridge not reachable at 127.0.0.1:8765")
    with pytest.raises(ToolError) as ei:
        GhidraCurrentLocation(ctx(fake_bridge)).execute({})
    assert "not reachable" in str(ei.value)
