"""`arc-plugin-ghidra` CLI — setup helpers for the Ghidra-side extension.

  arc-plugin-ghidra check       ping the bridge; report whether it's serving
  arc-plugin-ghidra extension   print how to build + install the Ghidra extension

There is no per-session install step: the Ghidra side is a Java extension that
auto-starts with the CodeBrowser once installed and enabled. This CLI just
helps you confirm it's up and points you at the build/install steps.
"""
from __future__ import annotations

import argparse
import sys

from arc_plugin_ghidra.bridge import DEFAULT_HOST, DEFAULT_PORT, BridgeError, GhidraClient


def _check(host: str, port: int) -> None:
    client = GhidraClient(host=host, port=port, timeout=5)
    try:
        res = client.get("ping")
    except BridgeError as exc:
        print(f"DOWN  {client.endpoint}\n{exc}")
        sys.exit(1)
    prog = res.get("program")
    where = f"program: {prog}" if prog else "no program open"
    print(f"UP    {client.endpoint}  ({where})")


def _extension() -> None:
    print(
        "Ghidra-side extension (build once against YOUR Ghidra):\n"
        "  cd ghidra-extension\n"
        "  export GHIDRA_INSTALL_DIR=/Applications/ghidra_12.0.1_PUBLIC\n"
        "  export JAVA_HOME=$(/usr/libexec/java_home -v 21)\n"
        "  gradle\n"
        "  # -> dist/ghidra_<ver>_..._arc_ghidra_bridge.zip\n"
        "\n"
        "Install it in Ghidra (one time):\n"
        "  1. File > Install Extensions > '+' > pick the dist zip > OK\n"
        "  2. Restart Ghidra\n"
        "  3. Open a program (CodeBrowser)\n"
        "  4. File > Configure > Developer > enable 'ArcGhidraBridgePlugin' (once)\n"
        "\n"
        f"It then auto-serves on 127.0.0.1:{DEFAULT_PORT} every session. Verify with:\n"
        "  arc-plugin-ghidra check\n"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="arc-plugin-ghidra", description=__doc__)
    sub = parser.add_subparsers(dest="command")

    p_check = sub.add_parser("check", help="Ping the bridge and report status.")
    p_check.add_argument("--host", default=DEFAULT_HOST)
    p_check.add_argument("--port", type=int, default=DEFAULT_PORT)

    sub.add_parser("extension", help="Print build + install steps for the Ghidra extension.")

    args = parser.parse_args(argv)
    if args.command == "check":
        _check(args.host, args.port)
    elif args.command == "extension":
        _extension()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
