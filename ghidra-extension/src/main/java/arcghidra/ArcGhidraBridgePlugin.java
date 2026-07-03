/* arc_ghidra_bridge — Ghidra extension plugin.
 *
 * A ProgramPlugin that stands up an embedded HTTP server (JDK
 * com.sun.net.httpserver, no external deps) the moment the CodeBrowser loads.
 * Because it lives in the JVM, it works under the NORMAL Ghidra launcher —
 * no PyGhidra, no Jython, no per-session script. Install the extension once
 * and enable it under File -> Configure -> Developer; it auto-serves every
 * session thereafter.
 *
 * The arc runtime (arc-plugin-ghidra) talks to it as a plain HTTP client on
 * 127.0.0.1. Reads of live cursor state come straight off this plugin
 * (getCurrentProgram / getProgramLocation), so they reflect the analyst's
 * view as it is right now.
 */
package arcghidra;

import ghidra.app.DeveloperPluginPackage;
import ghidra.app.plugin.PluginCategoryNames;
import ghidra.app.plugin.ProgramPlugin;
import ghidra.framework.plugintool.PluginInfo;
import ghidra.framework.plugintool.PluginTool;
import ghidra.framework.plugintool.util.PluginStatus;
import ghidra.util.Msg;

//@formatter:off
@PluginInfo(
	status = PluginStatus.RELEASED,
	packageName = DeveloperPluginPackage.NAME,
	category = PluginCategoryNames.COMMON,
	shortDescription = "arc HTTP bridge",
	description = "Embedded HTTP server that exposes the running Ghidra UI to the " +
		"arc agent runtime. Auto-starts with the CodeBrowser; no Python-in-Ghidra."
)
//@formatter:on
public class ArcGhidraBridgePlugin extends ProgramPlugin {

	static final int DEFAULT_PORT = 8765;

	private BridgeServer server;

	public ArcGhidraBridgePlugin(PluginTool tool) {
		super(tool);
	}

	@Override
	public void init() {
		super.init();
		int port = Integer.getInteger("arc.bridge.port", DEFAULT_PORT);
		try {
			server = new BridgeServer(this, port);
			server.start();
			Msg.info(this, "arc bridge serving on 127.0.0.1:" + port);
		}
		catch (Exception e) {
			Msg.error(this, "arc bridge failed to start on port " + port + ": " + e.getMessage(), e);
			server = null;
		}
	}

	@Override
	protected void dispose() {
		if (server != null) {
			server.stop();
			server = null;
		}
		super.dispose();
	}
}
