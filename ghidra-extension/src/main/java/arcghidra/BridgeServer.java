/* arc_ghidra_bridge — the embedded HTTP server and its route handlers.
 *
 * One JDK HttpServer bound to loopback. Reads run on the server thread (the
 * Ghidra program DB is safe for concurrent reads); mutations wrap a program
 * transaction; GUI navigation (goto) is marshalled onto the Swing thread.
 * Responses are JSON built by hand (see J) so the arc client parses cleanly.
 */
package arcghidra;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Executors;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpServer;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.decompiler.DecompiledFunction;
import ghidra.app.services.GoToService;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.CodeUnit;
import ghidra.program.model.listing.Data;
import ghidra.program.model.listing.DataIterator;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.listing.Program;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;
import ghidra.program.model.symbol.ReferenceManager;
import ghidra.program.model.symbol.SourceType;
import ghidra.program.util.ProgramLocation;
import ghidra.util.Msg;
import ghidra.util.Swing;
import ghidra.util.task.TaskMonitor;

class BridgeServer {

	/** A route returns a JSON body; thrown exceptions become HTTP 400 + {"error"}. */
	private interface Route {
		String handle(Map<String, String> p) throws Exception;
	}

	private final ArcGhidraBridgePlugin plugin;
	private final int port;
	private HttpServer http;

	BridgeServer(ArcGhidraBridgePlugin plugin, int port) {
		this.plugin = plugin;
		this.port = port;
	}

	void start() throws IOException {
		http = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), port), 0);
		http.setExecutor(Executors.newSingleThreadExecutor());

		route("/ping", p -> "{\"ok\":true,\"program\":" + J.q(programName()) + "}");
		route("/current_location", this::currentLocation);
		route("/decompile", this::decompile);
		route("/functions", this::functions);
		route("/disassemble", this::disassemble);
		route("/xrefs", this::xrefs);
		route("/strings", this::strings);
		route("/rename_function", this::renameFunction);
		route("/set_comment", this::setComment);
		route("/create_label", this::createLabel);
		route("/goto", this::gotoTarget);

		http.start();
	}

	void stop() {
		if (http != null) {
			http.stop(0);
			http = null;
		}
	}

	// ── Routing plumbing ─────────────────────────────────────────────────────

	private void route(String path, Route r) {
		http.createContext(path, wrap(r));
	}

	private HttpHandler wrap(Route r) {
		return (HttpExchange ex) -> {
			String body;
			int code;
			try {
				body = r.handle(params(ex));
				code = 200;
			}
			catch (BadRequest br) {
				body = "{\"error\":" + J.q(br.getMessage()) + "}";
				code = 400;
			}
			catch (Exception e) {
				// Log detail server-side; return a generic body so local paths /
				// stack internals aren't disclosed over the wire.
				Msg.error(this, "arc bridge route error", e);
				body = "{\"error\":\"internal error (see Ghidra log)\"}";
				code = 500;
			}
			byte[] out = body.getBytes(StandardCharsets.UTF_8);
			ex.getResponseHeaders().set("Content-Type", "application/json");
			ex.sendResponseHeaders(code, out.length);
			try (OutputStream os = ex.getResponseBody()) {
				os.write(out);
			}
		};
	}

	private Map<String, String> params(HttpExchange ex) throws IOException {
		Map<String, String> m = new HashMap<>();
		parseInto(m, ex.getRequestURI().getRawQuery());
		if ("POST".equalsIgnoreCase(ex.getRequestMethod())) {
			try (InputStream is = ex.getRequestBody()) {
				parseInto(m, new String(is.readAllBytes(), StandardCharsets.UTF_8));
			}
		}
		return m;
	}

	private void parseInto(Map<String, String> m, String raw) {
		if (raw == null || raw.isEmpty()) {
			return;
		}
		for (String pair : raw.split("&")) {
			int eq = pair.indexOf('=');
			if (eq < 0) {
				continue;
			}
			String k = URLDecoder.decode(pair.substring(0, eq), StandardCharsets.UTF_8);
			String v = URLDecoder.decode(pair.substring(eq + 1), StandardCharsets.UTF_8);
			m.put(k, v);
		}
	}

	private static class BadRequest extends Exception {
		BadRequest(String msg) {
			super(msg);
		}
	}

	// ── Ghidra helpers ───────────────────────────────────────────────────────

	private Program program() throws BadRequest {
		Program p = plugin.getCurrentProgram();
		if (p == null) {
			throw new BadRequest("no program open in Ghidra");
		}
		return p;
	}

	private String programName() {
		Program p = plugin.getCurrentProgram();
		return p == null ? null : p.getName();
	}

	private Address addr(Program p, String s) throws BadRequest {
		if (s == null || s.isEmpty()) {
			throw new BadRequest("missing address");
		}
		Address a = p.getAddressFactory().getAddress(s);
		if (a == null) {
			throw new BadRequest("bad address: " + s);
		}
		return a;
	}

	/** Resolve a function by address-inside-it or by exact name. Null target -> current. */
	private Function resolveFunction(Program p, String target) {
		FunctionManager fm = p.getFunctionManager();
		if (target == null || target.isEmpty()) {
			ProgramLocation loc = plugin.getProgramLocation();
			Address a = loc == null ? null : loc.getAddress();
			return a == null ? null : fm.getFunctionContaining(a);
		}
		Address a = p.getAddressFactory().getAddress(target);
		if (a != null) {
			Function f = fm.getFunctionContaining(a);
			if (f == null) {
				f = fm.getFunctionAt(a);
			}
			if (f != null) {
				return f;
			}
		}
		for (Function f : fm.getFunctions(true)) {
			if (f.getName().equals(target)) {
				return f;
			}
		}
		return null;
	}

	private int intParam(Map<String, String> p, String key, int def, int min, int max) {
		try {
			int v = Integer.parseInt(p.get(key));
			return Math.max(min, Math.min(v, max));
		}
		catch (Exception e) {
			return def;
		}
	}

	// ── Routes: reads ────────────────────────────────────────────────────────

	private String currentLocation(Map<String, String> p) {
		Program prog = plugin.getCurrentProgram();
		if (prog == null) {
			return "{\"program\":null}";
		}
		ProgramLocation loc = plugin.getProgramLocation();
		Address a = loc == null ? null : loc.getAddress();
		Function f = a == null ? null : prog.getFunctionManager().getFunctionContaining(a);
		StringBuilder b = new StringBuilder("{");
		b.append("\"program\":").append(J.q(prog.getName()));
		b.append(",\"address\":").append(J.q(a == null ? null : a.toString()));
		if (f == null) {
			b.append(",\"function\":null");
		}
		else {
			b.append(",\"function\":{\"name\":").append(J.q(f.getName()))
					.append(",\"entry\":").append(J.q(f.getEntryPoint().toString())).append("}");
		}
		return b.append("}").toString();
	}

	private String decompile(Map<String, String> p) throws BadRequest {
		Program prog = program();
		Function f = resolveFunction(prog, p.get("target"));
		if (f == null) {
			throw new BadRequest("no function matching: " + p.getOrDefault("target", "(cursor)"));
		}
		int timeout = intParam(p, "timeout_secs", 60, 1, 600);
		DecompInterface di = new DecompInterface();
		try {
			di.openProgram(prog);
			DecompileResults res = di.decompileFunction(f, timeout, TaskMonitor.DUMMY);
			if (res == null || !res.decompileCompleted()) {
				throw new BadRequest("decompile failed for " + f.getName());
			}
			DecompiledFunction dd = res.getDecompiledFunction();
			String c = dd == null ? null : dd.getC();
			return "{\"function\":" + J.q(f.getName()) + ",\"code\":" + J.q(c) + "}";
		}
		finally {
			di.dispose();
		}
	}

	private String functions(Map<String, String> p) throws BadRequest {
		Program prog = program();
		String needle = p.getOrDefault("filter", "").toLowerCase();
		int limit = intParam(p, "limit", 100, 1, 5000);
		StringBuilder b = new StringBuilder("{\"functions\":[");
		int n = 0;
		for (Function f : prog.getFunctionManager().getFunctions(true)) {
			String name = f.getName();
			if (!needle.isEmpty() && !name.toLowerCase().contains(needle)) {
				continue;
			}
			if (n > 0) {
				b.append(",");
			}
			b.append("{\"name\":").append(J.q(name))
					.append(",\"entry\":").append(J.q(f.getEntryPoint().toString()))
					.append(",\"size\":").append(J.num(f.getBody().getNumAddresses())).append("}");
			if (++n >= limit) {
				break;
			}
		}
		return b.append("]}").toString();
	}

	private String disassemble(Map<String, String> p) throws BadRequest {
		Program prog = program();
		Address a = addr(prog, p.get("address"));
		int count = intParam(p, "count", 32, 1, 500);
		Listing lst = prog.getListing();
		StringBuilder b = new StringBuilder("{\"lines\":[");
		CodeUnit cu = lst.getCodeUnitAt(a);
		int n = 0;
		while (cu != null && n < count) {
			if (n > 0) {
				b.append(",");
			}
			b.append("{\"address\":").append(J.q(cu.getAddress().toString()))
					.append(",\"text\":").append(J.q(cu.toString())).append("}");
			cu = lst.getCodeUnitAfter(cu.getAddress());
			n++;
		}
		return b.append("]}").toString();
	}

	private String xrefs(Map<String, String> p) throws BadRequest {
		Program prog = program();
		String target = p.get("target");
		Function f = resolveFunction(prog, target);
		Address a = f != null ? f.getEntryPoint() : addr(prog, target);
		ReferenceManager rm = prog.getReferenceManager();
		StringBuilder b = new StringBuilder("{\"address\":").append(J.q(a.toString())).append(",\"to\":[");
		int n = 0;
		ReferenceIterator it = rm.getReferencesTo(a);
		while (it.hasNext()) {
			Reference r = it.next();
			if (n++ > 0) {
				b.append(",");
			}
			b.append("{\"from\":").append(J.q(r.getFromAddress().toString()))
					.append(",\"type\":").append(J.q(r.getReferenceType().getName())).append("}");
		}
		b.append("],\"from\":[");
		n = 0;
		for (Reference r : rm.getReferencesFrom(a)) {
			if (n++ > 0) {
				b.append(",");
			}
			b.append("{\"to\":").append(J.q(r.getToAddress().toString()))
					.append(",\"type\":").append(J.q(r.getReferenceType().getName())).append("}");
		}
		return b.append("]}").toString();
	}

	private String strings(Map<String, String> p) throws BadRequest {
		Program prog = program();
		String needle = p.getOrDefault("filter", "").toLowerCase();
		int limit = intParam(p, "limit", 100, 1, 5000);
		StringBuilder b = new StringBuilder("{\"strings\":[");
		int n = 0;
		DataIterator it = prog.getListing().getDefinedData(true);
		while (it.hasNext()) {
			Data d = it.next();
			String tn = d.getDataType().getName().toLowerCase();
			if (!(tn.contains("string") || tn.contains("unicode") || tn.contains("char"))) {
				continue;
			}
			String val = d.getDefaultValueRepresentation();
			if (!needle.isEmpty() && (val == null || !val.toLowerCase().contains(needle))) {
				continue;
			}
			if (n > 0) {
				b.append(",");
			}
			b.append("{\"address\":").append(J.q(d.getAddress().toString()))
					.append(",\"value\":").append(J.q(val)).append("}");
			if (++n >= limit) {
				break;
			}
		}
		return b.append("]}").toString();
	}

	// ── Routes: mutations (transactional) ────────────────────────────────────

	private String renameFunction(Map<String, String> p) throws Exception {
		Program prog = program();
		Function f = resolveFunction(prog, p.get("target"));
		if (f == null) {
			throw new BadRequest("no function matching: " + p.getOrDefault("target", ""));
		}
		String newName = require(p, "new_name");
		String old = f.getName();
		int tx = prog.startTransaction("arc rename function");
		boolean ok = false;
		try {
			f.setName(newName, SourceType.USER_DEFINED);
			ok = true;
		}
		finally {
			prog.endTransaction(tx, ok);
		}
		return "{\"old\":" + J.q(old) + ",\"new\":" + J.q(f.getName())
				+ ",\"entry\":" + J.q(f.getEntryPoint().toString()) + "}";
	}

	private String setComment(Map<String, String> p) throws Exception {
		Program prog = program();
		Address a = addr(prog, p.get("address"));
		String text = p.getOrDefault("text", "");
		int kind = commentKind(p.getOrDefault("kind", "eol"));
		int tx = prog.startTransaction("arc set comment");
		boolean ok = false;
		try {
			prog.getListing().setComment(a, kind, text.isEmpty() ? null : text);
			ok = true;
		}
		finally {
			prog.endTransaction(tx, ok);
		}
		return "{\"ok\":true}";
	}

	private String createLabel(Map<String, String> p) throws Exception {
		Program prog = program();
		Address a = addr(prog, p.get("address"));
		String name = require(p, "name");
		int tx = prog.startTransaction("arc create label");
		boolean ok = false;
		try {
			prog.getSymbolTable().createLabel(a, name, SourceType.USER_DEFINED);
			ok = true;
		}
		finally {
			prog.endTransaction(tx, ok);
		}
		return "{\"ok\":true}";
	}

	private String gotoTarget(Map<String, String> p) throws BadRequest {
		Program prog = program();
		String target = p.get("target");
		Function f = resolveFunction(prog, target);
		Address a = f != null ? f.getEntryPoint() : addr(prog, target);
		GoToService gs = plugin.getTool().getService(GoToService.class);
		if (gs == null) {
			throw new BadRequest("GoToService unavailable");
		}
		boolean went = Swing.runNow(() -> gs.goTo(new ProgramLocation(prog, a)));
		return "{\"ok\":" + J.bool(went) + ",\"address\":" + J.q(a.toString()) + "}";
	}

	private int commentKind(String kind) {
		switch (kind.toLowerCase()) {
			case "pre": return CodeUnit.PRE_COMMENT;
			case "post": return CodeUnit.POST_COMMENT;
			case "plate": return CodeUnit.PLATE_COMMENT;
			case "repeatable": return CodeUnit.REPEATABLE_COMMENT;
			default: return CodeUnit.EOL_COMMENT;
		}
	}

	private String require(Map<String, String> p, String key) throws BadRequest {
		String v = p.get(key);
		if (v == null || v.trim().isEmpty()) {
			throw new BadRequest("missing required parameter: " + key);
		}
		return v;
	}
}
