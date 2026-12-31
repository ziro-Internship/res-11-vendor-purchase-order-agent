"""Windows cannot delete an open file, so eval cases must not leave a database open in their temp folder."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# A fresh process, so app.api is imported inside the case, as it is when the runner is run directly.
SCRIPT = """
import sqlite3
opened = []
real = sqlite3.connect
sqlite3.connect = lambda path, *a, **k: opened.append(str(path)) or real(path, *a, **k)
from evals.run_evals import load_cases, run_case
case = next(c for c in load_cases() if any("post" in t for t in c["turns"]))
assert run_case(case) == []
assert opened and set(opened) == {":memory:"}, opened
"""


def test_cases_open_no_database_file():
    env = {k: v for k, v in os.environ.items() if k != "MEMORY_DB"}
    done = subprocess.run([sys.executable, "-c", SCRIPT], cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 0, done.stderr
