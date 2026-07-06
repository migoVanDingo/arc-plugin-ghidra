# Building Ghidra extensions — the full guide

How to create a Ghidra extension from scratch, handle Ghidra version drift,
and install/configure it — written around `arc_ghidra_bridge` but general.
Everything here was verified against Ghidra 12.0.1 / 11.3.2 on macOS.

## 1. What a Ghidra extension is

A zip that Ghidra unpacks into its per-user (or per-install) `Extensions/`
directory. At runtime Ghidra scans every installed extension's `lib/*.jar`
with its `ClassSearcher`; any class extending a Ghidra extension point
(`Plugin`, `Analyzer`, `Loader`, `Exporter`, `FileSystem`, …) becomes
available in the tool. No manifest wiring — discovery is by classpath scan.

Required layout (this is exactly what the built zip contains):

```
arc_ghidra_bridge/
  extension.properties     name/description/author/version metadata
  Module.manifest          empty file, but REQUIRED — marks it as a module
  lib/
    arc_ghidra_bridge.jar  your compiled classes
    *-src.zip              sources (optional, gradle adds them)
  ghidra_scripts/          (optional) scripts shipped with the extension
  data/, os/<platform>/    (optional) data files, native binaries
```

`extension.properties` in the *source* tree uses `@extname@`/`@extversion@`
tokens; Ghidra's `buildExtension.gradle` substitutes them at build time —
`extversion` becomes the **exact version of the Ghidra you built against**
(read from `<ghidra>/Ghidra/application.properties`). That matters for
version handling (§4).

## 2. Creating one from scratch

Two starting points:

1. **The shipped skeleton** — `<ghidra>/Extensions/Ghidra/Skeleton/` contains
   a complete buildable extension with sample `SkeletonPlugin`,
   `SkeletonAnalyzer`, `SkeletonLoader`, `SkeletonExporter`,
   `SkeletonFileSystem`. Copy it, delete the extension points you don't need.
2. **This repo's `ghidra-extension/`** — minimal by construction: one plugin
   class + helpers, no analyzer/loader baggage. Better template for
   "plugin that runs a service" shapes.

Either way the build files are tiny because all real logic is delegated to
Ghidra's own `support/buildExtension.gradle`:

```gradle
// build.gradle — the entire thing
def ghidraInstallDir
if (System.env.GHIDRA_INSTALL_DIR) {
    ghidraInstallDir = System.env.GHIDRA_INSTALL_DIR
} else if (project.hasProperty("GHIDRA_INSTALL_DIR")) {
    ghidraInstallDir = project.getProperty("GHIDRA_INSTALL_DIR")
} else {
    throw new GradleException("GHIDRA_INSTALL_DIR is not defined!")
}

task distributeExtension {
    group = "Ghidra"
    apply from: new File(ghidraInstallDir).getCanonicalPath() + "/support/buildExtension.gradle"
    dependsOn ':buildExtension'
}
```

`buildExtension.gradle` compiles `src/main/java` against **every jar in the
Ghidra install**, jars it, and zips the layout above into
`dist/ghidra_<ver>_<RELEASE>_<yyyymmdd>_<dirname>.zip`. The extension **name
is the directory name** — rename the checkout dir, you rename the extension.

### The plugin class

For a tool plugin (the `arc_ghidra_bridge` shape):

```java
@PluginInfo(
    status = PluginStatus.RELEASED,          // HIDDEN/UNSTABLE won't show in Configure
    packageName = DeveloperPluginPackage.NAME, // which group it appears under in File→Configure
    category = PluginCategoryNames.COMMON,
    shortDescription = "...",
    description = "..."
)
public class MyPlugin extends ProgramPlugin {
    public MyPlugin(PluginTool tool) { super(tool); }  // this exact ctor signature is required
    @Override public void init() { /* start services here */ }
    @Override protected void dispose() { /* stop them here */ }
}
```

Non-obvious rules learned the hard way:

- **Lifecycle:** `init()` is called once when the plugin is added to a tool
  (i.e. when the CodeBrowser opens with the plugin enabled); `dispose()` when
  the tool closes. Start/stop long-lived services (our HTTP server) there —
  not in the constructor.
- **`ProgramPlugin`** gives you `getCurrentProgram()` /
  `getProgramLocation()` and open/close/activate callbacks — the live-cursor
  state. Plain `Plugin` doesn't.
- **Threading:** the program database is safe for concurrent *reads* from any
  thread. *Mutations* must be wrapped in
  `program.startTransaction(...)`/`endTransaction(...)` (also gets you undo).
  Anything touching Swing/GUI (navigation, dialogs) must go through
  `Swing.runNow(...)`.
- **Dependencies:** keep the extension dependency-free if you can. Third-party
  jars must be dropped in `lib/` and can clash with Ghidra's own classpath.
  We emit JSON by hand (`J.java`) and use the JDK's
  `com.sun.net.httpserver` for exactly this reason.
- **Why a Java extension at all** (vs scripting): under the normal Java-first
  launcher there is **no Python** — PyGhidra only exists when Ghidra is
  launched via `pyghidraRun`. A Java extension lives in the JVM and works
  regardless of launcher. Install once, runs every session.

## 3. Building

```bash
cd ghidra-extension
export GHIDRA_INSTALL_DIR=/Applications/ghidra_12.0.1_PUBLIC
export JAVA_HOME=$(/usr/libexec/java_home -v 21)
gradle            # → dist/ghidra_12.0.1_PUBLIC_<date>_arc_ghidra_bridge.zip
```

Toolchain requirements come from the target Ghidra's
`Ghidra/application.properties` — check `application.java.min` /
`application.gradle.min` there, don't guess:

| Ghidra | JDK | Gradle |
|---|---|---|
| 11.3.x | 21 | ≥ 8.5 |
| 12.0.x | 21 | ≥ 8.5 |

`buildExtension.gradle` enforces the Gradle range itself and fails the build
with a clear message if you're outside it. Wrong JDK fails less clearly
(compiler errors or `UnsupportedClassVersionError` at load) — set `JAVA_HOME`
explicitly as above.

## 4. Handling different Ghidra versions

Three separate mechanisms interact; understand each:

1. **The version gate (hard).** The zip's `extension.properties` gets
   `version=<ghidra version you built against>` stamped in at build time.
   On startup Ghidra compares that to its own `application.version`; on
   mismatch the extension is flagged incompatible and skipped. **A zip built
   against 12.0.1 will not load in 11.3.2 or 12.1 — period.** This is
   metadata gating, independent of whether the code would actually work.
2. **Compile-time API drift (real).** You compile against the target
   install's jars, so API removals surface as build errors and deprecations
   as warnings. Treat `[removal]` warnings as a to-do list for the next major
   bump. Current known one here: `Listing.setComment(Address,int,String)` +
   the `CodeUnit.*_COMMENT` int constants are deprecated-for-removal in 12.x
   (still functional in 12.0.1) — migrate to the `CommentType` enum API
   before any 13.x bump.
3. **Per-version user state (isolation).** User settings dirs are versioned —
   `~/Library/ghidra/ghidra_11.3.2_PUBLIC/` and
   `~/Library/ghidra/ghidra_12.0.1_PUBLIC/` are fully independent, each with
   its own `Extensions/` and its own plugin-enable state. Installing into one
   version does nothing for another.

So the strategy for supporting N Ghidra versions is simply: **one build per
version, from the same source tree.**

```bash
for G in /Applications/ghidra_11.3.2_PUBLIC /Applications/ghidra_12.0.1_PUBLIC; do
  GHIDRA_INSTALL_DIR=$G gradle clean buildExtension
done
```

Each run drops a version-stamped zip in `dist/`; the filename tells you which
install it belongs to. If source-level drift ever forces divergent code, use
per-version branches — do NOT try reflection shims inside one jar; the
version gate makes a universal jar pointless anyway.

**After upgrading Ghidra** (even a patch bump, 12.0 → 12.0.1): rebuild,
reinstall into the *new* version's settings dir, re-enable the plugin once.
Ghidra offers to migrate old-version settings on first launch, but treat the
extension itself as not migrated.

## 5. Installing

Two equivalent routes; both end with the unzipped layout in the versioned
user `Extensions/` dir.

**UI route (first-time install):**
1. Ghidra **project window** (not CodeBrowser): `File → Install Extensions`
2. `+` (or the green plus), pick the `dist/*.zip`, OK
3. Restart Ghidra (it prompts; the classpath is scanned at startup only)

**On-disk route (rebuilds / automation)** — what Ghidra's installer actually
does, minus the clicks:

```bash
# macOS. Linux: ~/.config/ghidra/<ver>/Extensions  Windows: %APPDATA%\ghidra\<ver>\Extensions
EXT=~/Library/ghidra/ghidra_12.0.1_PUBLIC/Extensions
rm -rf "$EXT/arc_ghidra_bridge"
unzip -q dist/ghidra_12.0.1_PUBLIC_*_arc_ghidra_bridge.zip -d "$EXT"
```

Ghidra must not be running (the jar is held open); restart to pick it up.
There is also a system-wide location, `<ghidra>/Ghidra/Extensions/` —
extensions there load for every user of that install, but they're wiped when
you delete the install dir on upgrade. Prefer the user dir.

**Fast dev loop:** once installed, a rebuild only changes the jar — you can
swap `$EXT/arc_ghidra_bridge/lib/arc_ghidra_bridge.jar` and restart Ghidra;
no need to reinstall the whole zip. (Plugin *enabled* state persists across
reinstalls either way — it's stored in the tool config, not the extension.)

## 6. Enabling + configuring (Ghidra side)

Installation makes the classes *available*; each tool still has to *enable*
the plugin, once:

1. Open any program so the **CodeBrowser** loads. First time after install,
   Ghidra pops "New extension plugins found" — you can enable it right there.
2. Otherwise: `File → Configure`, click **Configure** under **Developer**
   (that's where our `packageName = DeveloperPluginPackage.NAME` puts it),
   check **ArcGhidraBridgePlugin**, OK.
3. The enabled state saves with the tool; from now on the bridge auto-starts
   with every CodeBrowser. Confirm in the console/log:
   `arc bridge serving on 127.0.0.1:8765`.

Port override, if 8765 is taken: launch Ghidra with
`-Darc.bridge.port=9000` — add it to `support/launch.properties`
(`VMARGS=-Darc.bridge.port=9000`) to make it permanent.

## 7. Configuring the arc side

The Python half is a stateless HTTP client; it needs nothing installed into
Ghidra. Setup:

```bash
# in v2/.venv — the canonical venv for arc + all plugins
pip install -e /path/to/arc-plugin-ghidra
```

arc discovers it via the `arc.plugins` entry point and prompts once; answer
yes and it persists to `~/.arc/config.yml`. If you overrode the port, keep
the arc side in sync:

```yaml
plugins:
  enabled:
    ghidra:
      config:
        port: 9000        # must match -Darc.bridge.port
```

Verify end-to-end (Ghidra running, program open):

```bash
arc-plugin-ghidra check
# UP    http://127.0.0.1:8765  (program: /crackme.bin)
```

`arc-plugin-ghidra extension` reprints the build/install steps if you forget.

## 8. Troubleshooting

| Symptom | Cause |
|---|---|
| Extension absent from Install Extensions list after restart | zip built against a different Ghidra version (check `extension.properties` inside the zip vs `application.version`) |
| "GHIDRA_INSTALL_DIR is not defined!" | env var not exported in the shell running gradle |
| Gradle fails immediately with version message | Gradle outside `application.gradle.min/max` range |
| `UnsupportedClassVersionError` in Ghidra log | built with a newer JDK than Ghidra runs on — pin `JAVA_HOME` to 21 |
| Plugin not listed under File → Configure → Developer | plugin class not `PluginStatus.RELEASED`, wrong ctor signature, or jar didn't make it into `lib/` |
| `arc-plugin-ghidra check` → DOWN | plugin not *enabled* in the CodeBrowser, no program window open yet, or port mismatch |
| Bridge fails to start, "Address already in use" | stale Ghidra instance or another service on 8765 — override the port (§6) |
