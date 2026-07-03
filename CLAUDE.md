# arc-plugin-ghidra — developer guide

External arc plugin (Shape A) that drives a **live Ghidra UI**. Two halves in
one repo: a **pure-Java Ghidra extension** (the in-Ghidra HTTP server) and the
**arc-side Python plugin** (the HTTP client + tools). Target: Ghidra 12.0.1,
normal app launcher.

## Code map

```
ghidra-extension/                 the Java Ghidra extension (build with gradle)
  build.gradle / settings.gradle  delegates to <ghidra>/support/buildExtension.gradle
  extension.properties            @extname@/@extversion@ filled at build
  Module.manifest                 (empty, required)
  src/main/java/arcghidra/
    ArcGhidraBridgePlugin.java     ProgramPlugin; starts server in init(), stops in dispose()
    BridgeServer.java              JDK HttpServer + all route handlers
    J.java                         tiny JSON emitter (no deps)
  dist/                           built extension zip lands here

src/arc_plugin_ghidra/            the arc-side Python plugin
  plugin.py     GhidraPlugin + build() entry point
  bridge.py     GhidraClient — stdlib-only (urllib) HTTP client
  cli.py        `arc-plugin-ghidra check | extension`
  tools/
    _base.py    arc.plugin_api import guards, bridge_get/bridge_post helpers
    query.py    location, decompile, functions, disassemble, xrefs, strings
    mutate.py   rename_function, set_comment, create_label (transactional)
    navigate.py goto
tests/          FakeBridge (fake HTTP client) + lifecycle/tool tests
```

## Why this architecture (the whole story)

The requirement was: control the live GUI, config once, **normal app launcher**.

- **v1 embedded a JVM** (pyghidra, batch `open_program`). Wrong shape — it
  doesn't attach to the analyst's live session, and it dragged in every
  JVM/TUI gotcha from v1.
- **ghidra_bridge (Jython/PyGhidra)** was the first attempt here. Dead end on
  Ghidra 12: `.py` scripts route to the **PyGhidra** provider, which only has a
  Python interpreter when Ghidra is launched Python-first (`pyghidraRun`). The
  normal Java-first launcher has *no Python at all* → "Ghidra was not started
  with PyGhidra." There is no toggle that fixes this.
- **A Java extension** (this design, à la LaurieWired's GhidraMCP) sidesteps all
  of it: the server is Java, lives in the JVM, and auto-starts with the
  CodeBrowser regardless of PyGhidra/Jython. Works under the normal launcher.
  Config-once = install the zip + enable in Configure→Developer. The arc side is
  then a plain HTTP client with zero third-party deps.

## Non-obvious decisions

- **Auto-start:** `ArcGhidraBridgePlugin extends ProgramPlugin`, `@PluginInfo`
  with `packageName = DeveloperPluginPackage.NAME` so it appears under
  Configure→Developer. Server starts in `init()`, stops in `dispose()`.
- **Threading:** reads run on the HttpServer thread (Ghidra's program DB is safe
  for concurrent reads). Mutations wrap `program.startTransaction/endTransaction`
  (thread-safe, and shows in the analyst's undo). `goto` touches the GUI, so it's
  marshalled via `Swing.runNow`.
- **Live cursor** comes from `plugin.getCurrentProgram()` / `getProgramLocation()`
  — always current, no caching.
- **JSON by hand** (`J.java`) to avoid any external dependency in the extension.
- **Port** default 8765 (both sides). Override with `-Darc.bridge.port=` on the
  Ghidra side; keep config `port` in sync.
- **No connection lifecycle** on the arc side — HTTP is stateless. `on_session_end`
  just drops tools; the extension keeps serving across arc sessions.
- **Param naming gotcha:** `GhidraClient.get/post` reserve the `timeout` kwarg for
  the HTTP client timeout, so the decompile endpoint's server-side timeout is sent
  as `timeout_secs` (matches `BridgeServer.decompile`).

## Known follow-ups

- `Listing.setComment(Address,int,String)` and `CodeUnit.*_COMMENT` are
  deprecated-for-removal in Ghidra 12 (still work in 12.0.1). Migrate to the
  `CommentType` enum API when bumping past 12.x.

## Building + testing

```bash
# Java extension
cd ghidra-extension
export GHIDRA_INSTALL_DIR=/Applications/ghidra_12.0.1_PUBLIC
export JAVA_HOME=$(/usr/libexec/java_home -v 21)
gradle                     # -> dist/*.zip

# Python plugin
pip install -e ".[dev]"    # arc.plugin_api resolved from v2/.venv
pytest && ruff check src tests
```

Tools are tested against `FakeBridge` (conftest) — a fake HTTP client recording
(method, path, params) and returning canned JSON. No live Ghidra needed.

New endpoint → add a route in `BridgeServer.start()` + a handler, rebuild the
zip, then a tool class in `tools/*.py` and register it in `plugin._TOOL_CLASSES`.

## Conventions

- Use Edit/Write, not bash heredocs. WHY-only comments. No emojis in code/commits.
- Tools raise `ToolError`; never return error strings.
