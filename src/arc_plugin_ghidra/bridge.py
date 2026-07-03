"""GhidraClient — the arc-side HTTP client to the arc_ghidra_bridge extension.

The Ghidra side is a pure-Java extension (see ../ghidra-extension) that embeds
an HTTP server and auto-starts with the CodeBrowser under the *normal* Ghidra
launcher — no PyGhidra, no Jython, no per-session script. This client just
speaks HTTP to it on 127.0.0.1, using only the stdlib (urllib) so the plugin
has no third-party runtime dependency.

HTTP is stateless, so there's no connection to keep alive or reconnect: each
call either reaches the extension or raises BridgeError with instructions to
bring it up. Tools convert BridgeError to ToolError.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765  # ArcGhidraBridgePlugin.DEFAULT_PORT


class BridgeError(Exception):
    """Connection or remote-call failure. Tools map this to ToolError."""


class GhidraClient:
    def __init__(
        self,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        timeout: int = 10,
        decompile_timeout: int = 60,
    ) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout
        self._decompile_timeout = decompile_timeout

    @property
    def decompile_timeout(self) -> int:
        return self._decompile_timeout

    @property
    def endpoint(self) -> str:
        return f"{self._host}:{self._port}"

    def _url(self, path: str) -> str:
        return f"http://{self._host}:{self._port}/{path.lstrip('/')}"

    def get(self, path: str, *, timeout: int | None = None, **params: Any) -> dict:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        url = self._url(path) + (f"?{query}" if query else "")
        return self._request(urllib.request.Request(url, method="GET"), timeout)

    def post(self, path: str, *, timeout: int | None = None, **fields: Any) -> dict:
        data = urllib.parse.urlencode(
            {k: ("" if v is None else v) for k, v in fields.items()}
        ).encode()
        req = urllib.request.Request(self._url(path), data=data, method="POST")
        return self._request(req, timeout)

    def _request(self, req: urllib.request.Request, timeout: int | None) -> dict:
        try:
            with urllib.request.urlopen(req, timeout=timeout or self._timeout) as resp:
                return json.loads(resp.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as exc:
            # The extension returns {"error": "..."} with a 4xx/5xx for bad
            # requests (unknown function, bad address, etc.).
            body = exc.read().decode("utf-8", "replace")
            try:
                msg = json.loads(body).get("error", body)
            except Exception:  # noqa: BLE001
                msg = body or str(exc)
            raise BridgeError(str(msg)) from exc
        except (urllib.error.URLError, ConnectionError, OSError) as exc:
            raise BridgeError(self._unreachable_msg(exc)) from exc

    def _unreachable_msg(self, exc: object) -> str:
        return (
            f"Ghidra bridge not reachable at {self.endpoint}. Make sure Ghidra is "
            "open with a program, and that the arc_ghidra_bridge extension is "
            "installed (File > Install Extensions) and enabled (File > Configure > "
            f"Developer). It auto-serves once enabled. [{type(exc).__name__}: {exc}]"
        )
