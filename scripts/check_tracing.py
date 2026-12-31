"""Check the real Langfuse connection. Run: python scripts/check_tracing.py

Sends one empty test trace. Prints no keys, headers or record data.
"""
import logging
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import tracing  # noqa: E402

HINTS = {401: "keys are wrong, or belong to a different region than the host",
         403: "keys are not allowed for this project", 404: "the host is not a Langfuse server"}


class Failures(logging.Handler):
    """Export runs on a background thread and only reports through these loggers."""

    def __init__(self):
        super().__init__(logging.WARNING)
        self.found = []

    def emit(self, record):
        text = record.getMessage()
        if "export" in text.lower():
            code = re.search(r"\b[45]\d\d\b", text)
            self.found.append(int(code.group()) if code else record.levelname)


def check() -> int:
    missing = [n for n in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY") if not os.getenv(n)]
    if missing:
        print("FAIL: not set:", ", ".join(missing))
        return 1
    print("Server:", tracing.safe_url(tracing.base_url()))
    client = tracing.get_client()
    if not client:
        print("FAIL: the Langfuse client could not start (see the warning above)")
        return 1
    failures = Failures()
    logger = logging.getLogger("opentelemetry")
    logger.addHandler(failures)
    ok = True
    try:
        client.auth_check()
        print("Keys: accepted")
    except Exception as error:
        status = getattr(error, "status_code", None)
        print(f"Keys: FAIL ({type(error).__name__}, status {status}) {HINTS.get(status, 'server not reachable')}")
        ok = False
    with tracing.span("connection-check"):
        pass
    tracing.flush()
    logger.removeHandler(failures)
    if failures.found:
        code = failures.found[-1]
        print(f"Export: FAIL ({code}) {HINTS.get(code, 'could not deliver the trace')}")
        return 1
    print("Export: sent without errors")
    return 0 if ok else 1


if __name__ == "__main__":
    load_dotenv(ROOT / ".env")
    raise SystemExit(check())
