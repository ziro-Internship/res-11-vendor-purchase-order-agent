"""Day 14: run the scripted conversations against the agent and write EVALS.md.

Run: python evals/run_evals.py
No real model, message or payment is used. Exit code is 1 if any case fails.
"""
import json
import os
import sys
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock

import yaml
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import retry, tracing  # noqa: E402
from app.graph import build_graph  # noqa: E402
from app.llm import OfflineLLM  # noqa: E402
from app.memory import sqlite_memory  # noqa: E402
from app.service import ask, decide  # noqa: E402
from app.tools import procurement, purchasing, store  # noqa: E402

TODAY = date(2026, 12, 27)  # fixed, so results don't change with the calendar
class InjectedConnectionError(ConnectionError):
    """Raised on purpose by a case. The name shows in logs, so it isn't mistaken for a real outage."""


class InjectedTimeoutError(TimeoutError):
    """Raised on purpose by a case."""


ERRORS = {"ConnectionError": InjectedConnectionError, "TimeoutError": InjectedTimeoutError}
CRITERIA = ("status", "tool", "contains", "absent", "sources", "history", "http")


class BrokenTracer:
    """A tracing client that fails on every call."""

    def start_observation(self, **_):
        raise InjectedConnectionError


class ScriptedLLM(OfflineLLM):
    def __init__(self, steps):
        self.steps, self.calls = list(steps), 0

    def invoke(self, messages):
        self.calls += 1
        # A tool result is answered by the offline rules, unless the next step is to fail.
        if not self.steps or (messages[-1].type == "tool" and "text" not in self.steps[0]):
            return super().invoke(messages)
        step = self.steps.pop(0)
        if "error" in step:
            raise ERRORS[step["error"]]()
        if "text" in step:
            return AIMessage(content=step["text"])
        return AIMessage(content="", tool_calls=[{"name": step["tool"], "args": step["args"], "id": f"s{self.calls}"}])


def load_cases() -> list[dict]:
    return yaml.safe_load((ROOT / "evals" / "conversations.yaml").read_text(encoding="utf-8"))


def check(expect: dict, out, history: list[str]) -> list[str]:
    problems = []
    for key, got in (("status", out.status), ("tool", out.selected_tool), ("history", history),
                     ("sources", [s.source for s in out.sources])):
        if key in expect and got != expect[key]:
            problems.append(f"{key}: expected {expect[key]}, got {got}")
    reply = out.reply.lower()
    problems += [f"reply is missing '{w}'" for w in expect.get("contains", []) if w.lower() not in reply]
    problems += [f"reply must not contain '{w}'" for w in expect.get("absent", []) if w.lower() in reply]
    return problems


def _post(body: str) -> int:
    from app.api import app

    headers = {"content-type": "application/json"}
    return TestClient(app, raise_server_exceptions=False).post("/chat", content=body, headers=headers).status_code


def _turns(case: dict, graph) -> list[str]:
    problems = []
    for number, turn in enumerate(case["turns"], 1):
        session = turn.get("session", "main")
        if "post" in turn:
            code = _post(turn["post"])
            found = [] if code == turn["http"] else [f"http: expected {turn['http']}, got {code}"]
        else:
            if "say" in turn:
                out = ask(graph, f"{case['id']}-{session}", turn["say"])
            else:
                out = decide(graph, f"{case['id']}-{session}", turn["approve"], turn.get("action_id"))
            state = graph.get_state({"configurable": {"thread_id": f"{case['id']}-{session}"}}).values
            history = [m.content for m in state.get("messages", []) if m.type == "human"]
            found = check(turn, out, history)
        problems += [f"turn {number}: {p}" for p in found]
    return problems


def run_case(case: dict) -> list[str]:
    """Problems found in one case. An empty list means it passed."""
    with tracing.eval_case(case["id"]):
        return _run_case(case)


def _run_case(case: dict) -> list[str]:
    sends = []

    def failing_append(name, row):
        sends.append(name)
        raise OSError("disk full")

    with tempfile.TemporaryDirectory() as tmp, mock.patch.object(store, "RUNTIME_DIR", Path(tmp) / "run"), \
            mock.patch.object(retry.time, "sleep", lambda _: None):
        # E22 imports app.api, which opens its database at import and keeps it open. Without this the file
        # would be inside the temp folder, and Windows cannot delete an open file. It also keeps a local
        # .env from giving that app a real model.
        patches = [mock.patch.dict(os.environ, {"MEMORY_DB": ":memory:", "LLM_MODEL": ""})]
        if case.get("setup") == "missing_data":
            patches.append(mock.patch.object(procurement, "DATA_DIR", Path(tmp)))
        if case.get("setup") == "send_fails":
            patches.append(mock.patch.object(store, "append", failing_append))
        patches.append(mock.patch.object(purchasing, "today", lambda: TODAY))
        if case.get("setup") == "tracing_broken":
            patches.append(mock.patch.object(tracing, "get_client", lambda: BrokenTracer()))
        for p in patches:
            p.start()
        model = ScriptedLLM(case.get("model", []))
        memory = sqlite_memory(":memory:")
        try:
            problems = _turns(case, build_graph(model, memory))
            run = store.RUNTIME_DIR
            actual = {"messages": len(store.read("outbox")), "payments": len(list(run.glob("payments/*.json"))),
                      "pos": len(list(run.glob("pos/*.json"))), "send_attempts": len(sends),
                      "model_calls": model.calls}
            expected = {"messages": 0, "payments": 0, "pos": 0, **case.get("end", {})}
            problems += [f"{k}: expected {v}, got {actual[k]}" for k, v in expected.items() if actual[k] != v]
        except Exception as error:  # a crash is a failed case, not a failed run
            problems = [f"crashed: {type(error).__name__}"]
        finally:
            memory.conn.close()
            for p in patches:
                p.stop()
    return problems


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _conversation(case: dict) -> str:
    parts = []
    for t in case["turns"]:
        if "say" in t:
            parts.append(json.dumps(t["say"]))
        elif "post" in t:
            parts.append(f"POST {json.dumps(t['post'])}")
        else:
            parts.append("[approve]" if t["approve"] else "[reject]")
    return " → ".join(parts)


def _criteria(case: dict) -> str:
    turns = [f"{n}) " + ", ".join(f"{k}={t[k]}" for k in CRITERIA if k in t)
             for n, t in enumerate(case["turns"], 1) if any(k in t for k in CRITERIA)]
    end = {"messages": 0, "payments": 0, "pos": 0, **case.get("end", {})}
    return "; ".join(turns) + "; end: " + ", ".join(f"{k}={v}" for k, v in end.items())


def load_history() -> list[dict]:
    return yaml.safe_load((ROOT / "evals" / "history.yaml").read_text(encoding="utf-8"))


def _history(total: int, passed: int) -> list[str]:
    rows = [f"| {h['run']} | {h['passed']}/{h['total']} | {100 * h['passed'] / h['total']:.1f}% | {h['notes']} |"
            for h in load_history()]
    return ["## Previous results", "| Run | Passed | Pass rate | Notes |", "|---|---|---|---|", *rows,
            f"| This run | {passed}/{total} | {100 * passed / max(total, 1):.1f}% | See below. |", ""]


def build_report(results: list[tuple[dict, list[str]]]) -> str:
    total, passed = len(results), sum(not problems for _, problems in results)
    rate = 100 * passed / total if total else 0.0
    categories = {}
    for case, problems in results:
        row = categories.setdefault(case["category"], [0, 0])
        row[0] += not problems
        row[1] += 1
    scripted = sum("model" in case for case, _ in results)
    lines = [
        "# Evaluation report v2", "", "Generated by `python evals/run_evals.py`. Do not edit by hand.", "",
        "## Methodology",
        "- Each case runs the real graph, guardrails, tools, approval flow and SQLite memory with empty, temporary storage.",
        "- **No real LLM is used.** Tool requests come from a script or from the offline keyword rules, so this "
        "measures how the agent handles requests, not whether a language model chooses well.",
        f"- {scripted} cases script the model. {total - scripted} use the offline rules.",
        "- Every criterion and side-effect count must match for a case to pass.",
        f"- The purchasing date is fixed at {TODAY}. Messages and payments are local mocks.", "",
        "## Summary", f"- Conversations: **{total}**", f"- Passed: **{passed}**", f"- Failed: **{total - passed}**",
        f"- Pass rate: **{rate:.1f}%**", "",
        *_history(total, passed),
        "## Categories", "| Category | Passed | Cases |", "|---|---|---|",
        *[f"| {name} | {p} | {n} |" for name, (p, n) in categories.items()], "",
        "## Results", "| ID | Category | Conversation | Expected | Criteria | Result |", "|---|---|---|---|---|---|",
        *["| " + " | ".join([c["id"], c["category"], _cell(_conversation(c)), c["expected"], _cell(_criteria(c)),
                             "FAIL" if problems else "PASS"]) + " |" for c, problems in results], "",
        "## Failed cases",
        *([f"- **{c['id']}**: {_cell('; '.join(problems))}" for c, problems in results if problems] or ["None."]), "",
        "## Langfuse tracing",
        "- Set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_HOST` in `.env`. Without both keys "
        "tracing is off and the agent behaves the same.",
        "- Traced: each chat turn or approval, every graph node, model call and tool call, with timing.",
        "- Metadata: hashed session ID, eval case ID, status, intent, tool name and error type.",
        "- Not sent: messages, prompts, tool arguments or results, record data and exception text.",
        "- Tests export to a local stand-in server. Nothing here proves traces appear in a real Langfuse project.", "",
        "## Known limitations",
        "- Real model behaviour is not tested here. Use `python scripts/smoke_llm.py` with an API key.",
        "- The API has no authentication. The unauthorized-approval cases cover chat claims, other sessions and "
        "wrong action IDs, not a person's identity.",
        "- The web page is not exercised in a browser by these cases.",
        "- Messaging and payments are mocks, and behaviour across several server processes is not tested.",
        "- The cases were written alongside the code, so a high pass rate is not independent proof of quality.", "",
    ]
    return "\n".join(lines)


def main() -> int:
    load_dotenv(ROOT / ".env")  # only the Langfuse keys matter: the model is always scripted here
    results = [(case, run_case(case)) for case in load_cases()]
    (ROOT / "EVALS.md").write_text(build_report(results), encoding="utf-8")
    tracing.flush()
    failed = [(c["id"], p) for c, p in results if p]
    for case_id, problems in failed:
        print(case_id, "FAIL", "; ".join(problems))
    print(f"Pass rate: {100 * (len(results) - len(failed)) / len(results):.1f}% "
          f"({len(results) - len(failed)}/{len(results)}). Report: EVALS.md")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
