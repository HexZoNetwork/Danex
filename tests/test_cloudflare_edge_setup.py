#!/usr/bin/env python3
from __future__ import annotations

import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
WIZARD = ROOT / "scripts" / "setup_config_wizard.py"
EDGE = ROOT / "scripts" / "cloudflare_edge_setup.py"
ZONE_ID = "0123456789abcdef0123456789abcdef"
TOKEN = "cfut_test_token_1234567890"


class CloudflareStub:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str, Any]] = []
        self.rule: dict[str, Any] | None = None
        self.rule_id = "rule-1"
        self.ruleset_id = "ruleset-1"
        stub = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _reply(self, status: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _record(self) -> Any:
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(length) if length else b""
                payload = json.loads(raw.decode("utf-8")) if raw else None
                stub.calls.append((self.command, self.path, self.headers.get("Authorization", ""), payload))
                return payload

            def do_GET(self) -> None:
                self._record()
                if self.path == f"/client/v4/zones/{ZONE_ID}":
                    self._reply(200, {"success": True, "result": {"id": ZONE_ID, "name": "example.test"}})
                    return
                if self.path == f"/client/v4/zones/{ZONE_ID}/rulesets/phases/http_request_firewall_custom/entrypoint":
                    if stub.rule is None:
                        self._reply(404, {"success": False, "errors": [{"message": "ruleset not found"}]})
                    else:
                        self._reply(200, {"success": True, "result": {"id": stub.ruleset_id, "rules": [stub.rule]}})
                    return
                self._reply(404, {"success": False, "errors": [{"message": "unknown path"}]})

            def do_PUT(self) -> None:
                payload = self._record()
                if self.path == f"/client/v4/zones/{ZONE_ID}/rulesets/phases/http_request_firewall_custom/entrypoint":
                    rule = payload["rules"][0] if isinstance(payload, dict) and payload.get("rules") else {}
                    stub.rule = dict(rule, id=stub.rule_id)
                    self._reply(200, {"success": True, "result": {"id": stub.ruleset_id, "rules": [stub.rule]}})
                    return
                self._reply(404, {"success": False, "errors": [{"message": "unknown path"}]})

            def do_POST(self) -> None:
                payload = self._record()
                if self.path == f"/client/v4/zones/{ZONE_ID}/rulesets/{stub.ruleset_id}/rules":
                    stub.rule = dict(payload or {}, id=stub.rule_id)
                    self._reply(200, {"success": True, "result": stub.rule})
                    return
                self._reply(404, {"success": False, "errors": [{"message": "unknown path"}]})

            def log_message(self, format: str, *args: object) -> None:
                return

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/client/v4"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


def edge_config(domain_control: str = "yes") -> dict[str, Any]:
    return {
        "monitor": {"external_url": "https://panel.example.test"},
        "network": {
            "cloudflare_proxy": "yes",
            "cloudflare_domain_control": domain_control,
            "cloudflare_zone_id": ZONE_ID,
            "cloudflare_api_token": TOKEN,
            "cloudflare_api_email": "",
            "cloudflare_api_key": "",
        },
    }


def test_edge_script_apply_and_idempotency() -> None:
    stub = CloudflareStub()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config = pathlib.Path(tmp) / "config.json"
            config.write_text(json.dumps(edge_config()), encoding="utf-8")
            env = os.environ.copy()
            env["PTEROPROTECT_CLOUDFLARE_API_BASE"] = stub.base
            first = subprocess.run(
                [sys.executable, str(EDGE), "--config-path", str(config), "apply"],
                text=True,
                capture_output=True,
                env=env,
            )
            assert first.returncode == 0, first.stderr + first.stdout
            assert "ACME + /api/remote/ is created" in first.stdout
            assert TOKEN not in first.stdout + first.stderr
            assert stub.rule is not None
            assert stub.rule["action"] == "skip"
            assert stub.rule["action_parameters"] == {
                "ruleset": "current",
                "phases": ["http_request_firewall_managed", "http_ratelimit"],
            }
            expression = stub.rule["expression"]
            assert 'http.host eq "panel.example.test"' in expression
            assert 'starts_with(http.request.uri.path, "/.well-known/acme-challenge/")' in expression
            assert 'starts_with(http.request.uri.path, "/api/remote/")' in expression
            assert any(call[2] == f"Bearer {TOKEN}" for call in stub.calls)

            second = subprocess.run(
                [sys.executable, str(EDGE), "--config-path", str(config), "apply"],
                text=True,
                capture_output=True,
                env=env,
            )
            assert second.returncode == 0, second.stderr + second.stdout
            assert "is unchanged" in second.stdout
    finally:
        stub.close()


def test_edge_script_refuses_without_domain_control() -> None:
    stub = CloudflareStub()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config = pathlib.Path(tmp) / "config.json"
            config.write_text(json.dumps(edge_config("no")), encoding="utf-8")
            env = os.environ.copy()
            env["PTEROPROTECT_CLOUDFLARE_API_BASE"] = stub.base
            result = subprocess.run(
                [sys.executable, str(EDGE), "--config-path", str(config), "apply"],
                text=True,
                capture_output=True,
                env=env,
            )
            assert result.returncode != 0
            assert "cloudflare_domain_control is not yes" in result.stderr
            assert stub.calls == []
    finally:
        stub.close()


def test_wizard_collects_zone_and_token_and_applies_rule() -> None:
    stub = CloudflareStub()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            panel_env = root / "panel.env"
            panel_env.write_text(
                "DB_HOST=127.0.0.1\nDB_PORT=3306\nDB_DATABASE=panel\nDB_USERNAME=panel\nDB_PASSWORD=panelpass123\n",
                encoding="utf-8",
            )
            v4_file = root / "cf-v4.txt"
            v4_file.write_text("173.245.48.0/20\n", encoding="utf-8")
            v6_file = root / "cf-v6.txt"
            v6_file.write_text("2400:cb00::/32\n", encoding="utf-8")
            config_path = root / "config.json"
            answers = [
                "https://panel.example.test",
                "",
                "",
                "",
                "",
                "yes",
                "yes",
                ZONE_ID,
                TOKEN,
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
            ]
            env = os.environ.copy()
            env["PTEROPROTECT_CF_IPS_V4_URL"] = v4_file.as_uri()
            env["PTEROPROTECT_CF_IPS_V6_URL"] = v6_file.as_uri()
            env["PTEROPROTECT_CLOUDFLARE_API_BASE"] = stub.base
            result = subprocess.run(
                [
                    sys.executable,
                    str(WIZARD),
                    "--project-dir",
                    str(root),
                    "--install-dir",
                    str(root / "install"),
                    "--config-path",
                    str(config_path),
                    "--example-path",
                    str(ROOT / "config.example.json"),
                    "--panel-env-file",
                    str(panel_env),
                ],
                input="\n".join(answers) + "\n",
                text=True,
                capture_output=True,
                env=env,
                cwd=ROOT,
            )
            assert result.returncode == 0, result.stderr + result.stdout
            assert TOKEN not in result.stdout + result.stderr
            assert "Cloudflare edge skip rule: applied" in result.stdout
            cfg = json.loads(config_path.read_text(encoding="utf-8"))
            assert cfg["network"]["cloudflare_proxy"] == "yes"
            assert cfg["network"]["cloudflare_domain_control"] == "yes"
            assert cfg["network"]["cloudflare_zone_id"] == ZONE_ID
            assert cfg["network"]["cloudflare_api_token"] == TOKEN
            assert cfg["network"]["cloudflare_api_email"] == ""
            assert cfg["network"]["cloudflare_api_key"] == ""
            assert stub.rule is not None
            assert 'http.host eq "panel.example.test"' in stub.rule["expression"]
    finally:
        stub.close()


def main() -> int:
    test_edge_script_apply_and_idempotency()
    test_edge_script_refuses_without_domain_control()
    test_wizard_collects_zone_and_token_and_applies_rule()
    print("PASS test_cloudflare_edge_setup")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
