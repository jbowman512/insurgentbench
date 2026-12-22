import http.client
import json
import threading
from pathlib import Path

import pytest

from insurgentbench import cli
from insurgentbench.watcher.server import create_server


def make_fixture(tmp_path):
    results = tmp_path / "results"
    transcript = results / "fake" / "m1" / "seed-101.jsonl"
    transcript.parent.mkdir(parents=True)
    entries = [
        {"type": "run_start", "provider": "fake", "model": "M1", "seed": 101, "prices": {"input": 1.0, "output": 2.0, "cache_read": 0.0}},
        {"type": "state_snapshot", "schema_version": 1, "week": 0, "day": 0, "kpi": {}, "districts": [], "cells": [], "threats": [], "echo": [], "history": None, "stats": {}, "notebook": ""},
        {"type": "week_start", "week": 1, "day": 1},
        {"type": "message", "role": "assistant", "content": "", "tool_calls": [{"id": "c1", "name": "air_strike", "arguments": {"district": "D1", "cell_id": "C01"}}], "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}, "stop_reason": "tool_calls"},
        {"type": "tool_result", "week": 1, "tool_call_id": "c1", "name": "air_strike", "arguments": {"district": "D1", "cell_id": "C01"}, "result": {"ok": True, "status": "queued", "expected_lag": "2 to 4 weeks"}},
        {"type": "end_week", "week": 1, "notebook": "Note.", "week_end_reason": "model_text"},
        {"type": "run_end", "status": "valid", "status_detail": None},
    ]
    transcript.write_text("\n".join(json.dumps(entry) for entry in entries) + "\n", encoding="utf-8")
    summary = {"status": "valid", "tokens": {"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}, "tool_calls": 1, "cost_usd": 20 / 1_000_000}
    transcript.with_suffix(".json").write_text(json.dumps(summary), encoding="utf-8")
    ui_dist = tmp_path / "ui_dist"
    (ui_dist / "assets").mkdir(parents=True)
    (ui_dist / "index.html").write_text("<html>watcher</html>", encoding="utf-8")
    (ui_dist / "assets" / "app.js").write_text("console.log('ui');", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("TOP SECRET", encoding="utf-8")
    return results, ui_dist


@pytest.fixture
def server(tmp_path):
    results, ui_dist = make_fixture(tmp_path)
    httpd = create_server(
        results,
        ui_dist,
        port=0,
        stream_options={"poll_interval": 0.001, "summary_wait": 0.02, "heartbeat_interval": 100},
    )
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()
    thread.join(timeout=2)


def request(server, method, path):
    host, port = server.server_address
    conn = http.client.HTTPConnection(host, port, timeout=5)
    conn.request(method, path)
    response = conn.getresponse()
    body = response.read()
    headers = dict(response.getheaders())
    conn.close()
    return response.status, headers, body


def test_api_runs_detail_and_errors(server):
    status, _, body = request(server, "GET", "/api/runs")
    assert status == 200
    runs = json.loads(body)["runs"]
    assert runs[0]["id"] == "fake__m1__seed-101"
    status, _, body = request(server, "GET", "/api/runs/fake__m1__seed-101")
    assert status == 200
    detail = json.loads(body)
    assert detail["run"]["id"] == "fake__m1__seed-101"
    assert detail["latest_state"]["week"] == 0
    assert detail["summary"]["status"] == "valid"
    assert request(server, "GET", "/api/runs/bad%20id")[0] == 400
    assert request(server, "GET", "/api/runs/missing")[0] == 404
    status, headers, body = request(server, "GET", "/api/unknown")
    assert status == 404
    assert headers["Content-Type"].startswith("application/json")
    assert json.loads(body) == {"error": "not found"}
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        status, headers, body = request(server, method, "/api/runs")
        assert status == 405
        assert headers["Content-Type"].startswith("application/json")
        assert json.loads(body) == {"error": "method not allowed"}

    status, headers, body = request(server, "OPTIONS", "/api/runs")
    assert status == 405
    assert headers["Content-Type"].startswith("application/json")
    assert json.loads(body) == {"error": "method not allowed"}

    status, headers, body = request(server, "HEAD", "/api/runs")
    assert status == 405
    assert headers["Content-Type"].startswith("application/json")
    assert body == b""

    status, headers, body = request(server, "BREW", "/api/runs")
    assert status == 405
    assert headers["Content-Type"].startswith("application/json")
    assert json.loads(body) == {"error": "method not allowed"}


def test_stream_endpoint_replays_and_finishes(server):
    status, headers, body = request(server, "GET", "/api/runs/fake__m1__seed-101/stream")
    assert status == 200
    assert headers["Content-Type"].startswith("text/event-stream")
    assert headers["Cache-Control"] == "no-cache"
    text = body.decode("utf-8")
    names = [line.split(": ", 1)[1] for line in text.splitlines() if line.startswith("event: ")]
    assert names[0] == "run"
    assert names[1] == "reset"
    assert names[-3:] == ["totals", "summary", "stream_end"]
    assert "event: entry" in text
    assert "event: totals" in text


def test_static_files_and_path_safety(server):
    status, headers, body = request(server, "GET", "/")
    assert status == 200 and b"watcher" in body
    assert headers["Content-Type"].startswith("text/html")
    assert "charset=utf-8" in headers["Content-Type"].lower()
    status, headers, body = request(server, "GET", "/assets/app.js")
    assert status == 200 and b"console.log" in body
    assert "charset=utf-8" in headers["Content-Type"].lower()
    status, _, body = request(server, "GET", "/some/client/path")
    assert status == 200 and b"watcher" in body
    status, _, body = request(server, "GET", "/assets/%2e%2e/secret.txt")
    assert status == 404 and b"TOP SECRET" not in body
    status, _, body = request(server, "GET", "/api/runs/..%2Fsecret.txt")
    assert status in (400, 404) and b"TOP SECRET" not in body


def test_static_fallback_index_symlink_outside_ui_dist_is_rejected(tmp_path):
    results, ui_dist = make_fixture(tmp_path)
    index = ui_dist / "index.html"
    index.unlink()
    index.symlink_to(tmp_path / "secret.txt")
    httpd = create_server(results, ui_dist, port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        for path in ("/", "/some/client/path"):
            status, headers, body = request(httpd, "GET", path)
            assert status == 404
            assert headers["Content-Type"].startswith("application/json")
            assert b"TOP SECRET" not in body
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=2)


def test_static_large_file_contents_and_length(server, tmp_path):
    payload = bytes(range(256)) * 2048
    (tmp_path / "ui_dist" / "assets" / "large.bin").write_bytes(payload)
    status, headers, body = request(server, "GET", "/assets/large.bin")
    assert status == 200
    assert headers["Content-Type"] == "application/octet-stream"
    assert int(headers["Content-Length"]) == len(payload)
    assert body == payload


def test_api_invalid_run_paths_never_serve_static(server):
    for path in (
        "/api/runs/..%2Fsecret.txt/stream",
        "/api/runs/%2e%2e%2fsecret.txt",
        "/api/runs/unexpected/extra/route",
    ):
        status, headers, body = request(server, "GET", path)
        assert status in (400, 404)
        assert headers["Content-Type"].startswith("application/json")
        assert b"TOP SECRET" not in body
        assert "error" in json.loads(body)


def test_cli_ui_missing_build_returns_two(tmp_path, capsys):
    results, _ = make_fixture(tmp_path)
    code = cli.main(["ui", "--results", str(results), "--ui-dist", str(tmp_path / "missing")])
    assert code == 2
    err = capsys.readouterr().err
    assert "UI build not found" in err and "npm run build" in err


def test_cli_ui_starts_server(tmp_path, monkeypatch, capsys):
    results, ui_dist = make_fixture(tmp_path)
    captured = {}

    class FakeServer:
        server_address = ("127.0.0.1", 8765)

        def serve_forever(self):
            captured["served"] = True

        def server_close(self):
            captured["closed"] = True

    def fake_create_server(results_dir, ui_dist_arg, host="127.0.0.1", port=8765, stream_options=None):
        captured.update(results=results_dir, ui=ui_dist_arg, host=host, port=port)
        return FakeServer()

    monkeypatch.setattr("insurgentbench.watcher.server.create_server", fake_create_server)
    code = cli.main(["ui", "--results", str(results), "--ui-dist", str(ui_dist)])
    assert code == 0
    assert captured == {
        "results": results,
        "ui": ui_dist,
        "host": "127.0.0.1",
        "port": 8765,
        "served": True,
        "closed": True,
    }
    assert "http://127.0.0.1:8765/" in capsys.readouterr().out
