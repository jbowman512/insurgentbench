import json
import mimetypes
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from .runs import (
    RunRecord,
    discover_runs,
    find_run,
    is_valid_run_id,
    load_run_detail,
)
from .stream import format_sse, stream_events

RUN_ROUTE = re.compile(r"^/api/runs/([^/]+)(/stream)?$")
CHUNK_SIZE = 64 * 1024
CHARSET_TYPES = {
    "application/javascript",
    "application/json",
    "image/svg+xml",
    "text/javascript",
}


def _content_type(path: Path) -> str:
    content_type, _ = mimetypes.guess_type(path.name)
    content_type = content_type or "application/octet-stream"
    if content_type.startswith("text/") or content_type in CHARSET_TYPES:
        return f"{content_type}; charset=utf-8"
    return content_type


class WatcherServer(ThreadingHTTPServer):
    results_dir: Path
    ui_dist: Path
    stream_options: dict | None


class WatcherHandler(BaseHTTPRequestHandler):
    def _send_json(
        self,
        status: int,
        payload: dict,
        *,
        send_body: bool = True,
    ) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if send_body:
            self.wfile.write(body)
        self.close_connection = True

    def _send_method_not_allowed(self, *, send_body: bool = True) -> None:
        self._send_json(
            405,
            {"error": "method not allowed"},
            send_body=send_body,
        )

    def _serve_stream(self, record: RunRecord) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        options = self.server.stream_options or {}
        try:
            self.wfile.write(format_sse("run", record.descriptor).encode("utf-8"))
            self.wfile.flush()
            for event, data in stream_events(record, **options):
                self.wfile.write(format_sse(event, data).encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return

    def _serve_static(self, path: str) -> None:
        ui_dist = self.server.ui_dist.resolve()
        relative = path.lstrip("/")
        if ".." in relative.split("/"):
            self._send_json(404, {"error": "not found"})
            return
        try:
            candidate = (ui_dist / relative).resolve()
        except (OSError, ValueError):
            self._send_json(404, {"error": "not found"})
            return
        if not candidate.is_relative_to(ui_dist):
            self._send_json(404, {"error": "not found"})
            return
        if candidate.is_file():
            target = candidate
        else:
            try:
                target = (ui_dist / "index.html").resolve()
            except (OSError, ValueError):
                self._send_json(404, {"error": "not found"})
                return
            if not target.is_relative_to(ui_dist) or not target.is_file():
                self._send_json(404, {"error": "not found"})
                return
        length = target.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", _content_type(target))
        self.send_header("Content-Length", str(length))
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            with target.open("rb") as handle:
                while True:
                    chunk = handle.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path == "/api/runs":
            records = discover_runs(self.server.results_dir)
            self._send_json(
                200, {"runs": [record.descriptor for record in records]}
            )
            return
        if path.startswith("/api/runs/"):
            match = RUN_ROUTE.fullmatch(path)
            if match is None:
                self._send_json(400, {"error": "invalid run id"})
                return
            run_id = match.group(1)
            if not is_valid_run_id(run_id):
                self._send_json(400, {"error": "invalid run id"})
                return
            record = find_run(self.server.results_dir, run_id)
            if record is None:
                self._send_json(404, {"error": "unknown run"})
                return
            if match.group(2):
                self._serve_stream(record)
            else:
                self._send_json(200, load_run_detail(record))
            return
        if path == "/api" or path.startswith("/api/"):
            self._send_json(404, {"error": "not found"})
            return
        self._serve_static(path)

    def _handle_unsupported_method(self) -> None:
        self._send_method_not_allowed(send_body=self.command != "HEAD")

    def __getattr__(self, name: str):
        if name.startswith("do_"):
            return self._handle_unsupported_method
        raise AttributeError(name)


def create_server(
    results_dir: Path,
    ui_dist: Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    stream_options: dict | None = None,
) -> ThreadingHTTPServer:
    server = WatcherServer((host, port), WatcherHandler)
    server.results_dir = Path(results_dir)
    server.ui_dist = Path(ui_dist)
    server.stream_options = stream_options
    return server
