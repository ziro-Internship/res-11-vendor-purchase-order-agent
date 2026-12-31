import base64
import logging
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import tracing
from evals.run_evals import load_cases, run_case
from scripts.check_tracing import check

SECRET = "sk-lf-diagnostic-secret"


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    tracing.reset()
    # A new key each time: the SDK keeps one client per public key.
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", f"pk-{uuid.uuid4().hex}")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", SECRET)
    monkeypatch.delenv("LANGFUSE_BASE_URL", raising=False)
    yield
    tracing.reset()


@pytest.fixture
def server(monkeypatch):
    state = {"status": 200, "requests": []}

    class Handler(BaseHTTPRequestHandler):
        def reply(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            state["requests"].append((self.command, self.path, self.headers.get("Authorization", "")))
            body = b'{"data":[{"id":"p","name":"p","metadata":{},"organization":{"id":"o","name":"o"}}]}' \
                if self.command == "GET" else b""
            self.send_response(state["status"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = reply

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{httpd.server_port}"
    monkeypatch.setenv("LANGFUSE_HOST", state["url"])
    yield state
    httpd.shutdown()


@pytest.mark.parametrize("value,expected", [
    ("", "https://cloud.langfuse.com"), ("https://us.cloud.langfuse.com/", "https://us.cloud.langfuse.com"),
    ('"http://localhost:3000"', "http://localhost:3000"), ("cloud.langfuse.com", "https://cloud.langfuse.com"),
    (" https://x.test/api/public/otel/v1/traces ", "https://x.test"),
])
def test_host_is_tidied(monkeypatch, value, expected):
    monkeypatch.setenv("LANGFUSE_HOST", value)
    assert tracing.base_url() == expected


def test_log_address_has_no_credentials():
    assert tracing.safe_url("https://user:pass@h.test:8/x?k=1") == "https://h.test:8"


def test_working_setup_uses_the_right_endpoint_and_auth(server, monkeypatch, capsys):
    monkeypatch.setenv("LANGFUSE_HOST", server["url"] + "/")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://127.0.0.1:9")  # must not override LANGFUSE_HOST
    assert check() == 0
    posts = [(path, auth) for method, path, auth in server["requests"] if method == "POST"]
    assert posts and posts[0][0] == "/api/public/otel/v1/traces"
    assert base64.b64decode(posts[0][1].split()[1]).decode().endswith(":" + SECRET)
    out = capsys.readouterr().out
    assert "Keys: accepted" in out and SECRET not in out and "Basic " not in out


def test_wrong_keys_are_reported(server, capsys, caplog):
    server["status"] = 401
    assert check() == 1
    out = capsys.readouterr().out
    assert "Keys: FAIL" in out and "Export: FAIL (401)" in out
    assert SECRET not in out + caplog.text


def test_unreachable_server_is_reported(monkeypatch, capsys):
    monkeypatch.setenv("LANGFUSE_HOST", "http://127.0.0.1:9")
    assert check() == 1
    out = capsys.readouterr().out
    assert "server not reachable" in out and "Export: FAIL" in out and SECRET not in out


def test_injected_faults_are_labelled(monkeypatch, caplog):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "")
    tracing.reset()
    caplog.set_level(logging.WARNING, logger="app")
    for case in load_cases():
        if case["id"] in ("E25", "E26", "E31", "E32"):
            assert run_case(case) == []
    messages = [r.getMessage() for r in caplog.records]
    assert any("InjectedConnectionError" in m for m in messages)
    assert all("Injected" in m for m in messages if "Error" in m)
