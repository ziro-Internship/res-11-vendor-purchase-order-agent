"""Send one real LLM request through the running app and confirm its trace arrived in Langfuse.

    docker compose exec agent python scripts/verify_live.py

Exit code 0: both confirmed. 1: a check failed. 2: something is not configured, so not fully checked.
Makes a real (billable) model call. Prints no keys and no reply text.
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request
import uuid
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import tracing  # noqa: E402

# The offline stand-in cannot handle this wording, so a correct tool call means a real model answered.
QUESTION = "Which city is the supplier with ID V001 based in?"
EXPECTED = {"ask", "node:agent", "llm", "tool:lookup_vendor"}


def ask_app(url: str, thread_id: str) -> dict:
    body = json.dumps({"thread_id": thread_id, "message": QUESTION}).encode()
    request = urllib.request.Request(f"{url}/chat", body, {"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=180) as response:
        return json.load(response)


def trace_problems(observations) -> list[str]:
    names = {o.name for o in observations}
    problems = [f"missing from the trace: {n}" for n in sorted(EXPECTED - names)]
    if any("OfflineLLM" in str(o.metadata) for o in observations if o.name == "llm"):
        problems.append("the trace shows the offline stand-in, not a real model")
    return problems


def find_trace(client, thread_id: str, wait: int) -> list[str]:
    session = hashlib.sha256(thread_id.encode()).hexdigest()[:16]
    problems = ["no trace found"]
    deadline = time.monotonic() + wait
    while True:
        try:
            found = client.api.observations.get_many(session_id=session, fields="core,basic,metadata", limit=50).data
            problems = trace_problems(found) if found else ["no trace found"]
        except Exception as error:
            problems = [f"could not read traces: {type(error).__name__}, status {getattr(error, 'status_code', None)}"]
        if not problems or time.monotonic() >= deadline:
            return problems
        time.sleep(5)


def main(url: str, wait: int) -> int:
    if not os.getenv("LLM_MODEL", "").strip():
        print("NOT CHECKED: LLM_MODEL is not set, so no real model is in use.")
        return 2
    thread_id = f"verify-{uuid.uuid4().hex}"
    try:
        reply = ask_app(url, thread_id)
    except Exception as error:
        print(f"LLM: FAIL (app not reachable: {type(error).__name__})")
        return 1
    if (reply.get("selected_tool"), reply.get("status")) != ("lookup_vendor", "success"):
        print(f"LLM: FAIL (tool {reply.get('selected_tool')}, status {reply.get('status')}). See the app logs.")
        return 1
    print("LLM: PASS (a real model chose lookup_vendor and it ran)")
    client = tracing.get_client()
    if not client:
        print("Langfuse: NOT CHECKED (keys not set)")
        return 2
    problems = find_trace(client, thread_id, wait)
    print("Langfuse: PASS (workflow trace found)" if not problems else f"Langfuse: FAIL ({'; '.join(problems)})")
    return 1 if problems else 0


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--wait", type=int, default=90, help="seconds to wait for the trace")
    args = parser.parse_args()
    raise SystemExit(main(args.url, args.wait))
