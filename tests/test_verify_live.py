"""UNIT tests for the verification script itself. They do not prove a real model or Langfuse works."""
import json
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from langfuse import Langfuse

from scripts import verify_live

NAMES = ["ask", "node:agent", "llm", "tool:lookup_vendor"]


class Obs:
    def __init__(self, name, model="ChatModel"):
        self.name, self.metadata = name, {"model": model}


def test_trace_needs_every_step_and_a_real_model():
    assert verify_live.trace_problems([Obs(n) for n in NAMES]) == []
    assert verify_live.trace_problems([Obs("connection-check")])
    assert verify_live.trace_problems([Obs(n, "OfflineLLM") for n in NAMES])


def test_offline_answer_is_not_accepted(monkeypatch, capsys):
    monkeypatch.setenv("LLM_MODEL", "x:y")
    monkeypatch.setattr(verify_live, "ask_app", lambda *_: {"selected_tool": None, "status": "no_action"})
    assert verify_live.main("http://unused", 0) == 1
    assert "LLM: FAIL" in capsys.readouterr().out


def test_no_model_is_reported_as_not_checked():
    assert verify_live.main("http://unused", 0) == 2


def test_reads_traces_through_the_real_sdk():
    paths = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            paths.append(self.path)
            now = datetime.now(timezone.utc).isoformat()
            data = [{"id": n, "traceId": "t", "type": "SPAN", "name": n, "startTime": now, "endTime": now,
                     "projectId": "p", "metadata": {"model": "ChatModel"}} for n in NAMES]
            body = json.dumps({"data": data, "meta": {}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    client = Langfuse(public_key="pk-verify-unit", secret_key="sk", base_url=f"http://127.0.0.1:{httpd.server_port}")
    assert verify_live.find_trace(client, "thread", 0) == []
    assert "/api/public/v2/observations" in paths[0] and "sessionId=" in paths[0]
    httpd.shutdown()
