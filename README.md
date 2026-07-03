# arc-plugin-ghidra

Interactive control of a **running Ghidra UI** from arc. Not headless: it
attaches to the CodeBrowser the analyst is actively driving, so renames land
live, and arc can ask "where's the cursor?", pull xrefs/strings, decompile,
comment, and navigate the analyst's view.

Two halves:

- **`ghidra-extension/`** — a **pure-Java Ghidra extension** that embeds an HTTP
  server and **auto-starts with the CodeBrowser**. Because it runs inside the
  JVM, it works under the **normal Ghidra launcher** — no PyGhidra, no Jython,
  no per-session script. Install once, enable once, done.
- **`src/arc_plugin_ghidra/`** — the arc plugin: a stdlib-only HTTP client that
  contributes the `ghidra_*` tools. No third-party runtime dependencies.

## Tools

| Tool | Does |
|---|---|
| `ghidra_current_location` | program / address / containing function at the cursor |
| `ghidra_decompile` | C pseudocode for a function (name, address, or current) |
| `ghidra_list_functions` | functions, optional name-substring filter |
| `ghidra_disassemble` | listing at an address for N code units |
| `ghidra_xrefs` | references to/from a function or address |
| `ghidra_strings` | defined strings, optional value-substring filter |
| `ghidra_rename_function` | rename a function (live, undoable) |
| `ghidra_set_comment` | set/clear eol/pre/post/plate/repeatable comment |
| `ghidra_create_label` | create a user label at an address |
| `ghidra_goto` | navigate the analyst's CodeBrowser to a target |

## Setup

### 1. Build the Ghidra extension (once, against YOUR Ghidra)

```bash
cd ghidra-extension
export GHIDRA_INSTALL_DIR=/Applications/ghidra_12.0.1_PUBLIC
export JAVA_HOME=$(/usr/libexec/java_home -v 21)   # JDK 21+
gradle
# -> dist/ghidra_<ver>_..._arc_ghidra_bridge.zip
```

A prebuilt zip for Ghidra 12.0.1 is checked in under `ghidra-extension/dist/`.
Ghidra extensions are version-locked, so rebuild if your Ghidra differs.

### 2. Install + enable in Ghidra (once)

1. **File → Install Extensions → `+`** → pick the `dist/*.zip` → OK.
2. **Restart Ghidra.**
3. Open a program (CodeBrowser).
4. **File → Configure → Developer** → check **ArcGhidraBridgePlugin** → OK.

That's it. The extension now auto-serves on `127.0.0.1:8765` **every session**
under the normal launcher — you never run a script again.

### 3. arc side (once)

```bash
pip install -e /path/to/arc-plugin-ghidra   # into arc's venv
arc plugins                                  # confirm 'ghidra' is enabled
arc-plugin-ghidra check                      # -> UP 127.0.0.1:8765 (program: ...)
```

arc connects on the first `ghidra_*` tool call. HTTP is stateless, so there's
nothing to keep alive — the extension survives across arc sessions and Ghidra
restarts re-arm it automatically.

## Config (`~/.arc/config.yml`)

```yaml
plugins:
  enabled:
    - name: ghidra
      config:
        host: 127.0.0.1        # extension binds loopback only
        port: 8765             # must match the extension (arc.bridge.port)
        timeout: 10            # seconds per normal call
        decompile_timeout: 60  # seconds for decompilation
```

An entry as small as `- name: ghidra` works — the defaults above apply.

The extension's port can be overridden with the JVM property
`-Darc.bridge.port=NNNN` (set in Ghidra's launch properties); keep the config
`port` in sync.

## Troubleshooting

- **`arc-plugin-ghidra check` says DOWN** → Ghidra isn't running, no program is
  open, or the extension isn't enabled. Re-check *Configure → Developer*.
- **Tool says "bridge not reachable"** → same as above; the message has the steps.
- **Extension won't install / load** → you built against a different Ghidra
  version. Rebuild with `GHIDRA_INSTALL_DIR` pointing at the exact install.

## Security note

The extension binds `127.0.0.1` only. This is a dual-use reverse-engineering
tool for authorized analysis of software you have the right to inspect.
