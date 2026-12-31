import gzip
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app import tracing
from app.graph import build_graph
from app.llm import OfflineLLM
from app.service import ask, decide
from app.tools import store
from evals.run_evals import load_cases, run_case

SECRET = "sk-lf-test-secret"


def require_tracing_packages():
    """Fail with the fix, rather than with an empty export."""
    try:
        import langfuse  # noqa: F401
        import opentelemetry.sdk.trace  # noqa: F401
    except ModuleNotFoundError as error:
        pytest.fail(f"'{error.name}' is not installed. Run: python -m pip install -r requirements.txt", pytrace=False)


@pytest.fixture(autouse=True)
def fresh_client():
    tracing.reset()
    yield
    tracing.reset()


@pytest.fixture
def server(monkeypatch):
    """A local stand-in for Langfuse that keeps what was sent to it."""
    require_tracing_packages()
    bodies = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            bodies.append(gzip.decompress(body) if self.headers.get("Content-Encoding") == "gzip" else body)
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", f"pk-{uuid.uuid4().hex}")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", SECRET)
    monkeypatch.setenv("LANGFUSE_HOST", f"http://127.0.0.1:{httpd.server_port}")
    yield bodies
    tracing.flush()
    httpd.shutdown()


def sent(bodies) -> bytes:
    tracing.flush()
    return b"".join(bodies)


def test_missing_package_is_named_in_the_log(monkeypatch, caplog):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", SECRET)
    monkeypatch.setitem(__import__("sys").modules, "langfuse", None)
    assert tracing.get_client() is None
    assert "module 'langfuse' is not installed" in caplog.text and SECRET not in caplog.text


def test_off_without_keys():
    assert tracing.get_client() is None
    assert ask(build_graph(), "t", "find gloves").status == "success"


def test_bad_setup_falls_back(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", f"pk-{uuid.uuid4().hex}")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", SECRET)
    monkeypatch.setitem(__import__("sys").modules, "langfuse", None)  # makes the import fail
    assert tracing.get_client() is None
    assert ask(build_graph(), "t", "find gloves").status == "success"


def test_nodes_model_and_tools_are_exported(server):
    ask(build_graph(), "my-session-id", "find gloves")
    data = sent(server)
    for name in (b"ask", b"node:agent", b"node:tools", b"llm", b"tool:search_items"):
        assert name in data
    assert b"my-session-id" not in data


def test_no_business_data_or_secrets_are_exported(server, caplog):
    graph = build_graph()
    ask(graph, "t1", "send V001: confidential-note")
    decide(graph, "t1", True)
    ask(graph, "t2", "pay INV0001 1987440")
    decide(graph, "t2", True)
    ask(graph, "t3", "what is the policy on held invoices")
    data = sent(server)
    vendor = store.find("vendors", "vendor_id", "V001")
    for private in ("confidential-note", "V001", "INV0001", "1987440", "PO0001", vendor["gstin"], vendor["name"],
                    "payment-policy", SECRET):
        assert private.encode() not in data, private
    assert b"tool:execute_payment" in data and b"decide" in data
    assert SECRET not in caplog.text


def test_errors_are_traced_by_type_only(server):
    class Broken(OfflineLLM):
        def invoke(self, messages):
            raise ValueError("secret-detail PO0001")

    assert ask(build_graph(Broken()), "t", "hi").status == "error"
    data = sent(server)
    assert b"ValueError" in data and b"ERROR" in data
    assert b"secret-detail" not in data and b"PO0001" not in data


def test_eval_case_id_is_recorded(server):
    case = next(c for c in load_cases() if c["id"] == "E01")
    assert run_case(case) == []
    data = sent(server)
    assert b"eval_case" in data and b"E01" in data


def test_unreachable_host_does_not_break_the_agent(monkeypatch):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", f"pk-{uuid.uuid4().hex}")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", SECRET)
    monkeypatch.setenv("LANGFUSE_HOST", "http://127.0.0.1:9")
    require_tracing_packages()
    assert tracing.get_client() is not None
    graph = build_graph()
    assert ask(graph, "t", "send V001: hello").status == "needs_approval"
    assert decide(graph, "t", True).status == "success"
    tracing.flush()


def test_failing_client_does_not_break_the_agent(monkeypatch):
    class Failing:
        def start_observation(self, **_):
            raise RuntimeError("down")

    monkeypatch.setattr(tracing, "get_client", lambda: Failing())
    assert ask(build_graph(), "t", "find gloves").status == "success"
