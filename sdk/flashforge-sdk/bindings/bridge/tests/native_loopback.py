"""Shared local HTTP fixture for Python and JVM native integration tests."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading


class LoopbackFixture:
    def __init__(self):
        self.slow_started = threading.Event()
        self.release_slow = threading.Event()
        self.requests = []
        self._lock = threading.Lock()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def _record(self, body=None):
                with owner._lock:
                    owner.requests.append((self.command, self.path, body))

            def _json(self, value, status=200):
                body = json.dumps(value, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self._record()
                if self.path == "/json":
                    self._json({"hello": "from-rust", "number": 7})
                elif self.path == "/slow":
                    body = b'{"finished":true}'
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(body[:1])
                    self.wfile.flush()
                    owner.slow_started.set()
                    owner.release_slow.wait(15)
                    try:
                        self.wfile.write(body[1:])
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                else:
                    self._json({"error": "unknown fixture route"}, 404)

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                if length > 65536:
                    self._json({"error": "fixture request too large"}, 413)
                    return
                body = json.loads(self.rfile.read(length))
                self._record(body)
                if self.path == "/echo":
                    self._json({"echo": body})
                elif self.path == "/detail":
                    self._json({"code": 0, "detail": {
                        "printProgress": 0.5, "printDuration": 0,
                        "nozzleCnt": 2, "nozzleTemps": [210, 215], "camera": 2,
                    }})
                else:
                    self._json({"error": "unknown fixture route"}, 404)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.05}, daemon=True)
        self.base_url = "http://127.0.0.1:" + str(self.server.server_port)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.release_slow.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        if self.thread.is_alive():
            raise AssertionError("loopback server did not stop")


def assert_network_records(records, fixture):
    """Require matching semantics through each real native language boundary."""
    results = {record["label"]: record["response"] for record in records}
    assert results["info"]["result"]["network_enabled"] is True
    assert "http.lan_detail" in results["info"]["result"]["operations"]
    assert results["plaintext_denied"]["error"]["code"] == "invalid_arguments"
    assert results["opened"]["ok"] is True
    assert results["get"]["result"] == {
        "status": 200, "body": {"hello": "from-rust", "number": 7},
    }
    assert results["post"]["result"]["body"] == {"echo": {"name": "部件💡", "count": 3}}
    detail = results["detail"]["result"]
    assert detail["snapshot"]["print_progress"] == 0.5
    assert detail["snapshot"]["print_duration"] == 0
    assert detail["snapshot"]["reported_cumulative_print_seconds"] is None
    assert detail["nozzles"]["declared_count"] == 2
    assert detail["nozzles"]["temperatures"] == [210, 215]
    assert detail["capabilities"]["camera"] == 2
    assert results["cancel_requested"]["result"]["cancellation_requested"] is True
    assert results["cancelled"]["error"]["code"] == "cancelled"
    assert results["finished"]["result"]["phase"] == "finished"
    assert results["finished"]["result"]["cancellation_requested"] is True
    assert results["reuse"]["error"]["code"] == "operation_used"
    assert results["removed"]["result"]["removed"] is True
    assert results["closed"]["result"]["removed"] is True
    with fixture._lock:
        requests = list(fixture.requests)
    assert requests == [
        ("GET", "/json", None),
        ("POST", "/echo", {"name": "部件💡", "count": 3}),
        ("POST", "/detail", {"serialNumber": "fixture-serial", "checkCode": "fixture-check"}),
        ("GET", "/slow", None),
    ]
