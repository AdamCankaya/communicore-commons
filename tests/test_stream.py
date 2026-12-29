"""Verify framing and mutation delivery across a real loopback socket."""
from dataclasses import replace
import json
import socket
from threading import Thread
import time
from urllib.request import build_opener, ProxyHandler, Request

import uvicorn

from communicore import config
from communicore.api import ROOT, create_app


def test_live_sse_rebind_and_reconnect(tmp_path):
    client = build_opener(ProxyHandler({}))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        settings = replace(config.load(ROOT / "config.example.toml"), port=port, workspaces=[tmp_path])
        server = uvicorn.Server(uvicorn.Config(create_app(settings, tmp_path), log_level="error",
                                               timeout_graceful_shutdown=1))
        worker = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        url = f"http://127.0.0.1:{port}/api/"
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started

            def read_event(stream, kind):
                assert stream.readline().startswith(b"id: ")
                assert stream.readline().strip() == f"event: {kind}".encode()
                data = json.loads(stream.readline().removeprefix(b"data: "))
                assert stream.readline() == b"\n"
                return data

            with client.open(url + "events", timeout=4) as stream:
                assert len(read_event(stream, "roster")) == 8
                assert len(read_event(stream, "workspaces")["projects"]) == 1
                assert read_event(stream, "snapshot") == []
                token = (tmp_path / ".ingest-token").read_text()
                event = dict(workspace=str(tmp_path), runtime_id="thread", status="tool",
                             current_task="Inspect password=hidden")
                request = Request(url + "ingest", json.dumps(event).encode(),
                                  {"Authorization": f"Bearer {token}"})
                with client.open(request, timeout=4) as response:
                    assert response.status == 200
                message = read_event(stream, "message")
                assert "hidden" not in str(message)
                change = dict(workspace=message["workspace"], agent_id="classic-03")
                request = Request(url + "bindings/thread", json.dumps(change).encode(),
                                  {"X-CommuniCore": "1"})
                with client.open(request, timeout=4) as response:
                    assert response.status == 200
                assert read_event(stream, "message")["agent_id"] == "classic-03"
            with client.open(url + "events", timeout=4) as stream:
                read_event(stream, "roster")
                assert len(read_event(stream, "workspaces")["projects"]) == 1
                assert read_event(stream, "snapshot")[0]["agent_id"] == "classic-03"
        finally:
            server.should_exit = True
            worker.join(5)
            assert not worker.is_alive()
