"""Day 15: optional Langfuse tracing.

Only names, statuses, timings and error types are sent. Never messages, prompts, tool
arguments, tool results or exception text: they can hold purchase order data.
Tracing is on only when both Langfuse keys are set, and it must never break a turn.
"""
import hashlib
import json
import logging
import os
from contextlib import contextmanager
from contextvars import ContextVar

from langchain_core.callbacks import BaseCallbackHandler

log = logging.getLogger(__name__)
_current: ContextVar = ContextVar("span", default=None)
_case: ContextVar = ContextVar("eval_case", default=None)
_client = None
_ready = False


def get_client():
    """The Langfuse client, or None when tracing is off."""
    global _client, _ready
    if not _ready:
        _ready = True
        public, secret = os.getenv("LANGFUSE_PUBLIC_KEY"), os.getenv("LANGFUSE_SECRET_KEY")
        if public and secret:
            try:
                from langfuse import Langfuse
                from opentelemetry.sdk.trace import TracerProvider

                # Own provider, so spans from other libraries are not sent along.
                _client = Langfuse(public_key=public, secret_key=secret, timeout=5, tracer_provider=TracerProvider(),
                                   host=os.getenv("LANGFUSE_HOST") or "https://cloud.langfuse.com")
            except ModuleNotFoundError as error:
                # A module name is safe to log, and says what to install.
                log.warning("Tracing disabled: module '%s' is not installed. "
                            "Run: python -m pip install -r requirements.txt", error.name)
            except Exception as error:
                log.warning("Tracing disabled: %s", type(error).__name__)
    return _client


def reset() -> None:
    global _client, _ready
    _client, _ready = None, False


def _try(fn):
    try:
        return fn()
    except Exception as error:
        log.warning("Tracing failed: %s", type(error).__name__)
        return None


def _start(name: str, kind: str, metadata: dict):
    client = get_client()
    if not client:
        return None
    parent = _current.get() or client
    return _try(lambda: parent.start_observation(name=name, as_type=kind, metadata=metadata))


def _finish(span, error: str | None = None, **metadata) -> None:
    if not span:
        return
    if error:
        _try(lambda: span.update(level="ERROR", status_message=error))
    if metadata:
        _try(lambda: span.update(metadata=metadata))
    _try(span.end)


@contextmanager
def span(name: str, kind: str = "span", **metadata):
    """Time a block. Yields a dict: whatever is put in it is added to the trace."""
    current = _start(name, kind, metadata)
    token = _current.set(current or _current.get())
    result = {}
    try:
        yield result
    except Exception as error:
        result["error"] = type(error).__name__
        raise
    finally:
        _current.reset(token)
        _finish(current, result.pop("error", None), **result)


@contextmanager
def turn(name: str, thread_id: str):
    """The root trace of one chat turn or approval."""
    if not get_client():
        yield {}
        return
    # Hashed: anyone holding a raw thread_id can approve actions in that chat.
    session = hashlib.sha256(thread_id.encode()).hexdigest()[:16]
    metadata = {"eval_case": _case.get()} if _case.get() else {}
    context = _try(lambda: _propagate(session))
    if context:
        _try(context.__enter__)
    try:
        with span(name, "agent", **metadata) as result:
            yield result
    finally:
        if context:
            _try(lambda: context.__exit__(None, None, None))


def _propagate(session: str):
    from langfuse import propagate_attributes

    return propagate_attributes(session_id=session)


@contextmanager
def eval_case(case_id: str):
    token = _case.set(case_id)
    try:
        yield
    finally:
        _case.reset(token)


def flush() -> None:
    if _client:
        _try(_client.flush)


class Tracer(BaseCallbackHandler):
    """Records each graph node and tool call."""

    run_inline = True

    def __init__(self):
        self.spans = {}

    def on_chain_start(self, serialized, inputs, *, run_id, metadata=None, **kwargs):
        name = kwargs.get("name")
        if name and name == (metadata or {}).get("langgraph_node"):
            self.spans[run_id] = _start(f"node:{name}", "chain", {})

    def on_chain_end(self, outputs, *, run_id, **kwargs):
        failed = outputs.get("error") if isinstance(outputs, dict) else None
        _finish(self.spans.pop(run_id, None), failed)

    def on_chain_error(self, error, *, run_id, **kwargs):
        _finish(self.spans.pop(run_id, None), type(error).__name__)

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        self.spans[run_id] = _start(f"tool:{(serialized or {}).get('name', 'unknown')}", "tool", {})

    def on_tool_end(self, output, *, run_id, **kwargs):
        try:
            failed = json.loads(getattr(output, "content", output)).get("ok") is False
        except Exception:
            failed = False
        _finish(self.spans.pop(run_id, None), "tool reported failure" if failed else None)

    def on_tool_error(self, error, *, run_id, **kwargs):
        _finish(self.spans.pop(run_id, None), type(error).__name__)
