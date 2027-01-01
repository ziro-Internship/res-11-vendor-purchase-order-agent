import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
COPIED = re.findall(r"^COPY (\S+) \S+$", DOCKERFILE, re.M)


def test_build_context_excludes_secrets():
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    assert "*" in lines and "**/.env*" in lines
    assert "COPY . ." not in DOCKERFILE
    assert {f"!{name}" for name in COPIED if name != "."} <= set(lines)


def test_compose_is_private_persistent_and_unprivileged():
    service = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))["services"]["agent"]
    assert service["ports"][0].startswith("${BIND_ADDRESS:-127.0.0.1}")
    assert "agent-data:/app/runtime" in service["volumes"]
    assert service["environment"]["MEMORY_DB"].startswith("/app/runtime/")
    assert "USER appuser" in DOCKERFILE


def test_app_runs_from_only_the_copied_files(tmp_path):
    for name in COPIED:
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, tmp_path / name)
        else:
            shutil.copy(source, tmp_path / name)
    code = ("from fastapi.testclient import TestClient\nfrom app.api import app\nc = TestClient(app)\n"
            "assert c.get('/health').json() == {'ok': True}\nassert c.get('/').status_code == 200\n"
            "r = c.post('/chat', json={'thread_id': 't', 'message': 'find gloves'}).json()\n"
            "assert r['status'] == 'success', r\n")
    env = {**os.environ, "PYTHONPATH": str(tmp_path), "MEMORY_DB": ":memory:", "LLM_MODEL": ""}
    done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True,
                          timeout=120)
    assert done.returncode == 0, done.stderr


def test_public_setup_requires_https_and_password():
    compose = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
    caddy = (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")
    assert "ports: !reset []" in compose  # the app port is not published
    for name in ("DOMAIN", "BASIC_AUTH_USER", "BASIC_AUTH_HASH"):
        assert f"${{{name}:?" in compose  # Compose refuses to start without it
    assert "basic_auth" in caddy and "http://" not in caddy
    assert "proxy.env" in (ROOT / ".gitignore").read_text(encoding="utf-8").split()
