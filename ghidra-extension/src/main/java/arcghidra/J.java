/* arc_ghidra_bridge — minimal JSON string emitter (no external deps). */
package arcghidra;

final class J {
	private J() {}

	/** Quote + escape a string as a JSON string literal; null -> JSON null. */
	static String q(String s) {
		if (s == null) {
			return "null";
		}
		StringBuilder b = new StringBuilder(s.length() + 2);
		b.append('"');
		for (int i = 0; i < s.length(); i++) {
			char c = s.charAt(i);
			switch (c) {
				case '"': b.append("\\\""); break;
				case '\\': b.append("\\\\"); break;
				case '\n': b.append("\\n"); break;
				case '\r': b.append("\\r"); break;
				case '\t': b.append("\\t"); break;
				default:
					if (c < 0x20) {
						b.append(String.format("\\u%04x", (int) c));
					} else {
						b.append(c);
					}
			}
		}
		return b.append('"').toString();
	}

	static String num(long n) {
		return Long.toString(n);
	}

	static String bool(boolean v) {
		return v ? "true" : "false";
	}
}
