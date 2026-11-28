import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable


LOGGER = logging.getLogger(__name__)


def run_webserver(on_advance: Callable[[], None], host: str = "0.0.0.0", port: int = 8080) -> None:
    """Run a very small HTTP server and call `on_advance` on GET /advance."""

    advance_lock = threading.Lock()

    class AdvanceHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - required by BaseHTTPRequestHandler API
            if self.path == "/health":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"OK")
                return

            if self.path != "/advance":
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"Not Found")
                return

            if not advance_lock.acquire(blocking=False):
                self.send_response(429)
                self.end_headers()
                self.wfile.write(b"Advance already in progress")
                return

            try:
                on_advance()
            except Exception:  # Keep the server alive even if callback fails.
                LOGGER.exception("Advance callback failed")
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b"Callback failed")
                return
            finally:
                advance_lock.release()

            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"OK")

        def log_message(self, format: str, *args) -> None:
            LOGGER.info("webserver: " + format, *args)

    server = ThreadingHTTPServer((host, port), AdvanceHandler)  # type: ignore[arg-type]
    LOGGER.info("Webserver listening on http://%s:%s", host, port)
    server.serve_forever()


