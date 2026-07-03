"""arc-plugin-ghidra — interactive control of a running Ghidra UI.

Unlike headless Ghidra tooling, this plugin attaches to the Ghidra GUI the
analyst is actively driving. Renames land in their CodeBrowser live; tools can
read the current cursor location and navigate the analyst's view.

The Ghidra side is a pure-Java extension (see ../ghidra-extension) that embeds
an HTTP server and auto-starts with the CodeBrowser under the NORMAL launcher —
no PyGhidra, no Jython, no per-session script. This Python package is the
arc-side HTTP client.

  arc_plugin_ghidra/
    plugin.py    GhidraPlugin (session-scoped) + build() entry point
    bridge.py    GhidraClient — stdlib-only HTTP client to the extension
    cli.py       `arc-plugin-ghidra check | extension`
    tools/
      query.py     read-only: location, decompile, functions, disasm, xrefs, strings
      mutate.py    transactional writes: rename, comment, label
      navigate.py  drive the GUI: goto
"""
__version__ = "0.1.0"
