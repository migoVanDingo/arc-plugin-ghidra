"""Lifecycle: build → session start → tools → session end."""
from __future__ import annotations

from arc_plugin_ghidra.plugin import build


def test_build_reads_config(build_ctx):
    plugin = build(
        {"host": "10.0.0.5", "port": 5000, "decompile_timeout": 30},
        build_ctx,
    )
    assert plugin.name == "ghidra"
    assert plugin._bridge.endpoint == "10.0.0.5:5000"
    assert plugin._bridge.decompile_timeout == 30


def test_build_defaults(build_ctx):
    plugin = build({}, build_ctx)
    assert plugin._bridge.endpoint == "127.0.0.1:8765"


def test_session_registers_all_tools_with_unique_names(build_ctx, session_ctx):
    plugin = build({}, build_ctx)
    assert plugin.provides_tools() == []  # nothing before session start

    plugin.on_session_start(session_ctx)
    tools = plugin.provides_tools()
    names = [t.name for t in tools]

    assert len(tools) == 10
    assert len(set(names)) == len(names)
    assert all(n.startswith("ghidra_") for n in names)
    assert "ghidra_current_location" in names
    assert "ghidra_rename_function" in names


def test_session_start_emits_ready(build_ctx, session_ctx, bus):
    plugin = build({}, build_ctx)  # build_ctx.bus is the same bus fixture
    plugin.on_session_start(session_ctx)
    assert "ghidra.ready" in bus.types()


def test_session_end_clears_tools(build_ctx, session_ctx):
    plugin = build({}, build_ctx)
    plugin.on_session_start(session_ctx)
    assert plugin.provides_tools()  # non-empty

    plugin.on_session_end(session_ctx, None)
    assert plugin.provides_tools() == []
