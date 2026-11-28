#!/usr/bin/env python3
"""Behavioral checks for Node Check using a local stub Wings API."""

from pathlib import Path
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/node_check.py"


def require(name: str, condition: bool) -> None:
    if not condition:
        raise AssertionError(name)


class Stub(BaseHTTPRequestHandler):
    token = "test-token"
    document = {
        "version": "1.11.10",
        "node_id": "node-1",
        "system": {"os": "linux", "arch": "amd64", "kernel_version": "6.8.0"},
        "docker": {"version": "27.0.0"},
    }

    def do_GET(self):
        if self.path != "/api/system":
            self.send_response(404)
            self.end_headers()
            return
        if self.headers.get("Authorization") != "Bearer " + self.token:
            self.send_response(401)
            self.end_headers()
            return
        body = json.dumps(self.document).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def run(args: list[str], env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args], text=True, capture_output=True, env=env)


def main() -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    env = dict(os.environ, DANEX_NODE_TOKEN=Stub.token)
    try:
        result = run(["--url", base, "--expected-version", "1.11.10", "--expected-node", "node-1"], env)
        require("valid node passes", result.returncode == 0)
        require("valid node reports OK", "status: OK" in result.stdout)

        result = run(["--url", base, "--print-fingerprint"], env)
        require("fingerprint is printable", result.returncode == 0)
        first = result.stdout.strip()
        require("fingerprint is sha256", len(first) == 64 and all(c in "0123456789abcdef" for c in first))
        second = run(["--url", base, "--print-fingerprint"], env).stdout.strip()
        require("fingerprint is stable", first == second)

        result = run(["--url", base, "--expected-fingerprint", "0" * 64], env)
        require("wrong fingerprint fails", result.returncode == 1 and "fingerprint mismatch" in result.stdout)

        result = run(["--url", base, "--expected-node", "node-2"], env)
        require("wrong node identity fails", result.returncode == 1 and "node identity mismatch" in result.stdout)

        result = run(["--url", base], dict(os.environ, DANEX_NODE_TOKEN="wrong"))
        require("bad token is a request error", result.returncode == 2 and "HTTP 401" in result.stderr)

        result = run(["--url", base, "--json"], env)
        report = json.loads(result.stdout)
        require("json report has profile", report["profile"]["system.arch"] == "amd64" and report["ok"] is True)

        Stub.document = dict(Stub.document, version="1.12.0")
        result = run(["--url", base, "--expected-fingerprint", first], env)
        require("drift changes fingerprint", result.returncode == 1)
    finally:
        server.shutdown()
        server.server_close()

    print("Node Check checks passed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except AssertionError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
