"""A small HTTP server the runner on the simulator (or the iPhone) talks to.

The runner (a UI test, the only thing allowed to read and touch another app) asks
`GET /command` and waits; `send` hands it the next command and waits for its
`POST /result`. One command at a time, as the walk does one thing at a time.
"""

import json
import queue
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from journey_core.errors import DeviceError

POLL_S = 25          # how long one GET waits for a command before the runner asks again


class _Server6(ThreadingHTTPServer):
    address_family = socket.AF_INET6


class Bridge:
    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self._commands: queue.Queue[dict[str, Any]] = queue.Queue()
        self._results: dict[int, queue.Queue[dict[str, Any]]] = {}
        self._lock = threading.Lock()
        self._next = 0
        self.seen = threading.Event()            # the runner has asked at least once
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: object) -> None:
                pass

            def do_GET(self) -> None:
                bridge.seen.set()
                try:
                    command = bridge._commands.get(timeout=POLL_S)
                except queue.Empty:
                    command = {"id": -1, "op": "none"}
                self._send(command)

            def do_POST(self) -> None:
                size = int(self.headers.get("content-length") or 0)
                try:
                    body = json.loads(self.rfile.read(size) or b"{}")
                except ValueError:
                    body = {}
                waiting = bridge._results.get(int(body.get("id", -1)))
                if waiting is not None:
                    waiting.put(body)
                self._send({})

            def _send(self, body: dict[str, Any]) -> None:
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        server = _Server6 if ":" in host else ThreadingHTTPServer    # the tunnel to a
        self._server = server((host, port), Handler)                 # real phone is IPv6
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        host, port = str(self._server.server_address[0]), self._server.server_address[1]
        return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"

    def send(self, op: str, timeout: float = 120, **extra: Any) -> dict[str, Any]:
        """Run `op` on the runner and return its answer. Raises DeviceError when the
        runner says it failed or does not answer in `timeout` seconds."""
        with self._lock:
            self._next += 1
            ident = self._next
            waiting: queue.Queue[dict[str, Any]] = queue.Queue()
            self._results[ident] = waiting
            self._commands.put({"id": ident, "op": op, **extra})
            try:
                reply = waiting.get(timeout=timeout)
            except queue.Empty:
                raise DeviceError(f"the iOS runner did not answer {op!r} in {timeout:g} s") \
                    from None
            finally:
                self._results.pop(ident, None)
        if reply.get("error"):
            raise DeviceError(f"iOS runner, {op}: {str(reply['error'])[:200]}")
        return reply

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
