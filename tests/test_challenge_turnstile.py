#!/usr/bin/env python3
from __future__ import annotations

import http.client
import json
import os
import pathlib
import socket
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs


ROOT = pathlib.Path(__file__).resolve().parents[1]
BINARY = ROOT / "challenge_guard"
BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


class VerifyHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        response = form.get("response", [""])[0]
        ok = (
            form.get("secret") == ["test-secret"]
            and response == "good-token"
        )
        result = {"success": ok, "action": "clearance", "hostname": "127.0.0.1"}
        if response == "wrong-host-token":
            result = {"success": True, "action": "clearance", "hostname": "evil.example"}
        elif response == "wrong-action-token":
            result = {"success": True, "action": "other", "hostname": "127.0.0.1"}
        body = json.dumps(result).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        pass


def free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def wait_ready(port: int) -> None:
    deadline = time.time() + 5
    while time.time() < deadline:
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            conn.request("GET", "/health")
            conn.getresponse().read()
            conn.close()
            return
        except Exception:
            time.sleep(0.05)
    raise RuntimeError("challenge_guard did not start")


def request(port: int, method: str, path: str, payload: dict | None = None, ua: str = BROWSER_UA) -> tuple[int, str]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        body = json.dumps(payload) if payload is not None else None
        headers = {"User-Agent": ua}
        if body is not None:
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        return int(resp.status), resp.read().decode("utf-8", errors="replace")
    finally:
        conn.close()


def main() -> int:
    if not BINARY.exists():
        print("challenge_guard turnstile tests skipped: binary not built")
        return 0
    mock = HTTPServer(("127.0.0.1", 0), VerifyHandler)
    threading.Thread(target=mock.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            port = free_port()
            config = root / "config.json"
            config.write_text(json.dumps({
                "database": {"host": "127.0.0.1", "user": "", "password": "", "name": ""},
                "network": {
                    "waf_challenge_enabled": True,
                    "waf_challenge_bind": "127.0.0.1",
                    "waf_challenge_port": port,
                    "waf_challenge_secret": "PteroProtect-Test-Only-Secret-9f3K2mQ7",
                    "waf_challenge_type": 1,
                    "provider_token_gate_enabled": False,
                    "waf_turnstile_site_key": "test-site-key",
                    "waf_turnstile_secret": "test-secret",
                    "waf_turnstile_verify_url": f"http://127.0.0.1:{mock.server_address[1]}/siteverify",
                },
            }), encoding="utf-8")
            env = os.environ.copy()
            env["PTEROPROTECT_CONFIG_PATH"] = str(config)
            proc = subprocess.Popen([str(BINARY)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                wait_ready(port)
                status, html = request(port, "GET", "/page?rd=/")
                assert status == 200, status
                assert "challenges.cloudflare.com/turnstile/v0/api.js" in html, html[:200]
                assert "Verify you are human" in html
                assert "const RD='/'" in html, html[:300]
                assert "const RD=/" not in html, html[:300]
                status, _ = request(port, "GET", "/new", ua="curl/8.0")
                assert status == 401, status
                status, body = request(port, "GET", "/new")
                assert status == 200, (status, body)
                issued = json.loads(body)
                assert issued.get("provider") == "turnstile", issued
                assert issued.get("site_key") == "test-site-key", issued
                nonce = str(issued.get("nonce") or "")
                assert nonce
                status, body = request(port, "POST", "/solve", {"nonce": nonce, "turnstile_token": "wrong-host-token", "rd": "/"})
                assert status == 401, (status, body)
                status, body = request(port, "POST", "/solve", {"nonce": nonce, "turnstile_token": "wrong-action-token", "rd": "/"})
                assert status == 401, (status, body)
                status, body = request(port, "POST", "/solve", {"nonce": nonce, "turnstile_token": "bad-token", "rd": "/"})
                assert status == 401, (status, body)
                status, body = request(port, "POST", "/solve", {"nonce": nonce, "turnstile_token": "good-token", "rd": "/"})
                assert status == 200, (status, body)
                assert json.loads(body).get("ok") is True, body
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=3)
    finally:
        mock.shutdown()
        mock.server_close()
    print("challenge_guard turnstile tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
