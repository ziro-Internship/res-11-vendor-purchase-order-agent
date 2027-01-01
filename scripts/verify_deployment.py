"""Build and check the Docker deployment on this machine. Works on Windows, macOS and Linux.

    python scripts/verify_deployment.py           # app container
    python scripts/verify_deployment.py --proxy   # also HTTPS and password through Caddy

Uses its own Compose project and volume, which it deletes afterwards. Runs in offline mode: no LLM calls.
"""
import argparse
import base64
import json
import os
import secrets
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP, HTTP, HTTPS = "18000", "18080", "18443"
# Local checks only: localhost gets a certificate from Caddy's own authority, and no system proxy is wanted.
TLS = ssl.create_default_context()
TLS.check_hostname, TLS.verify_mode = False, ssl.CERT_NONE


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=TLS),
                                     NoRedirect)
results = []


def report(name: str, passed: bool, detail: str = "") -> None:
    results.append(passed)
    print(f"{'PASS' if passed else 'FAIL'}  {name}{f'  ({detail})' if detail else ''}", flush=True)


def run(*args: str, env=None, check=True) -> str:
    done = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and done.returncode:
        raise RuntimeError(f"{' '.join(args[:6])} failed:\n{done.stderr[-2000:]}")
    return done.stdout.strip()


def request(url: str, body: dict | None = None, password: str | None = None):
    headers = {"Content-Type": "application/json"}
    if password:
        headers["Authorization"] = "Basic " + base64.b64encode(f"demo:{password}".encode()).decode()
    data = json.dumps(body).encode() if body else None
    try:
        with OPENER.open(urllib.request.Request(url, data, headers), timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""
    except OSError:
        return 0, b""


def wait_for(url: str, password: str | None = None) -> bool:
    for _ in range(60):
        if request(url, password=password)[0] == 200:
            return True
        time.sleep(2)
    return False


def main(proxy: bool) -> int:
    run("docker", "version")
    with tempfile.TemporaryDirectory() as tmp:
        override = Path(tmp) / "override.yml"
        # Offline mode, so the approval check is predictable even if .env names a model.
        override.write_text('services:\n  agent:\n    environment:\n      LLM_MODEL: ""\n', encoding="utf-8")
        password = secrets.token_urlsafe(18)
        env = {**os.environ, "APP_PORT": APP, "BIND_ADDRESS": "127.0.0.1", "HTTP_PORT": HTTP, "HTTPS_PORT": HTTPS}
        files = ["-f", "docker-compose.yml"]
        if proxy:
            env.update(DOMAIN="localhost", BASIC_AUTH_USER="demo", BASIC_AUTH_HASH=run(
                "docker", "run", "--rm", "caddy:2", "caddy", "hash-password", "--plaintext", password))
            files += ["-f", "docker-compose.prod.yml"]
        compose = ["docker", "compose", "-p", "res11-verify", "--project-directory", str(ROOT), *files,
                   "-f", str(override)]
        base = f"https://localhost:{HTTPS}" if proxy else f"http://127.0.0.1:{APP}"
        auth = password if proxy else None
        try:
            run(*compose, "config", "-q", env=env)
            report("Compose configuration is valid", True)
            run(*compose, "build", env=env)
            report("Image builds", True)
            run(*compose, "up", "-d", env=env)
            report("App answers /health", wait_for(f"{base}/health", auth))
            thread = {"thread_id": "verify"}
            status, body = request(f"{base}/chat", {**thread, "message": "send V001: check"}, auth)
            report("Message waits for approval", status == 200 and b"needs_approval" in body)
            run(*compose, "down", env=env)
            run(*compose, "up", "-d", env=env)
            wait_for(f"{base}/health", auth)
            _, body = request(f"{base}/approve", {**thread, "approve": True}, auth)
            report("Pending approval survives a new container", b'"status":"success"' in body)
            _, body = request(f"{base}/approve", {**thread, "approve": True}, auth)
            report("Approval cannot run twice", b"no_action" in body)
            user = run(*compose, "exec", "-T", "agent", "id", "-un", env=env)
            report("App runs as a non-root user", user == "appuser", user)
            found = run(*compose, "exec", "-T", "agent", "find", "/app", "-name", ".env*", env=env)
            report("No .env file in the image", not found)
            if proxy:
                report("No password is refused", request(f"{base}/health")[0] == 401)
                report("Wrong password is refused", request(f"{base}/health", password="wrong")[0] == 401)
                report("Actions need the password", request(f"{base}/approve", {**thread, "approve": True})[0] == 401)
                code = request(f"http://localhost:{HTTP}/health")[0]
                report("HTTP redirects to HTTPS", code in (301, 308), str(code))
                report("App port is not published", request(f"http://127.0.0.1:{APP}/health")[0] == 0)
        except RuntimeError as error:
            report("Docker command", False, str(error))
        finally:
            run(*compose, "down", "-v", env=env, check=False)
    print(f"\n{sum(results)}/{len(results)} checks passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--proxy", action="store_true")
    raise SystemExit(main(parser.parse_args().proxy))
