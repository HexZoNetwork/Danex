#!/usr/bin/env python3
from __future__ import annotations

import http.server
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
WIZARD = ROOT / "scripts" / "setup_config_wizard.py"
VIEWS = ROOT / "panel_overrides" / "resources" / "views"


def test_wizard_help_and_cloudflare() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        panel_env = root / "panel.env"
        panel_env.write_text(
            "\n".join(
                [
                    "APP_URL=https://panel.example.test",
                    "DB_HOST=127.0.0.2",
                    "DB_PORT=3307",
                    "DB_DATABASE=panel_test",
                    "DB_USERNAME=panel_test_user",
                    "DB_PASSWORD=panel_test_pass_12345",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        v4_file = root / "cf-v4.txt"
        v4_file.write_text("173.245.48.0/20\n103.21.244.0/22\n", encoding="utf-8")
        v6_file = root / "cf-v6.txt"
        v6_file.write_text("2400:cb00::/32\n2606:4700::/32\n", encoding="utf-8")
        config_path = root / "config.json"
        stdin = "\n".join(
            [
                "panel_url=--h",
                "https://panel.example.test/",
                "ptlc_test_key",
                "ptla_test_key",
                "123456:TESTTOKEN",
                "-1001234567890",
                "",
                "cloudflare_proxy=--h",
                "yes",
                "no",
                "",
                "",
                "",
                "waf_challenge_secret=--h",
                "",
                "",
                "",
                "",
                "",
                "",
            ]
        ) + "\n"
        env = os.environ.copy()
        env["PTEROPROTECT_CF_IPS_V4_URL"] = v4_file.as_uri()
        env["PTEROPROTECT_CF_IPS_V6_URL"] = v6_file.as_uri()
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
            input=stdin,
            text=True,
            capture_output=True,
            env=env,
            cwd=ROOT,
        )
        assert result.returncode == 0, result.stderr + result.stdout
        assert "Public URL of your Pterodactyl panel" in result.stdout, "panel_url help must print"
        assert "Is the panel web traffic proxied by Cloudflare" in result.stdout, "cloudflare help must print"
        assert "Secret used to sign WAF challenge" in result.stdout, "waf_challenge_secret help must print"
        assert "wrote" in result.stdout

        cfg = json.loads(config_path.read_text(encoding="utf-8"))
        assert cfg["monitor"]["external_url"] == "https://panel.example.test"
        assert cfg["ptlc"]["url"] == "https://panel.example.test"
        assert cfg["ptlc"]["api_key"] == "ptlc_test_key"
        assert cfg["ptlc"]["app_key"] == "ptla_test_key"
        assert cfg["telegram"]["token"] == "123456:TESTTOKEN"
        assert cfg["telegram"]["chat_id"] == "-1001234567890"
        assert cfg["ai"]["api_key"] == ""
        assert cfg["network"]["waf_turnstile_site_key"] == ""
        assert cfg["network"]["waf_turnstile_secret"] == ""
        assert cfg["network"]["redis_url"] == "redis://127.0.0.1:6379/0"
        assert cfg["network"]["cloudflare_proxy"] == "yes"
        assert cfg["network"]["cloudflare_domain_control"] == "no"
        assert cfg["network"]["cloudflare_zone_id"] == ""
        assert cfg["network"]["cloudflare_api_token"] == ""
        assert "Cloudflare edge skip rule: skipped" in result.stdout
        assert cfg["network"]["real_ip_enabled"] is True
        assert cfg["network"]["real_ip_header"] == "CF-Connecting-IP"
        assert cfg["network"]["real_ip_recursive"] is True
        assert cfg["network"]["trusted_proxy_ipv4_cidrs"] == "173.245.48.0/20,103.21.244.0/22"
        assert cfg["network"]["trusted_proxy_ipv6_cidrs"] == "2400:cb00::/32,2606:4700::/32"
        assert cfg["database"]["host"] == "127.0.0.2"
        assert cfg["database"]["port"] == 3307
        assert cfg["database"]["name"] == "panel_test"
        assert cfg["database"]["user"] == "panel_test_user"
        assert cfg["database"]["password"] == "panel_test_pass_12345"
        assert cfg["network"]["waf_challenge_enabled"] is True
        generated = [
            cfg["network"]["waf_challenge_secret"],
            cfg["network"]["unblock_portal_token"],
            cfg["network"]["rce_control_key"],
            cfg["network"]["emergency_control_token"],
            cfg["network"]["node_auth_key"],
            cfg["resilience"]["replay"]["hmac_secret"],
        ]
        assert all(value and len(value) >= 24 for value in generated)
        assert len(set(generated)) == len(generated)
        assert stat.S_IMODE(config_path.stat().st_mode) == 0o640


def test_wizard_direct_mode() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        panel_env = root / "panel.env"
        panel_env.write_text(
            "DB_HOST=127.0.0.1\nDB_PORT=3306\nDB_DATABASE=panel\nDB_USERNAME=panel\nDB_PASSWORD=secret\n",
            encoding="utf-8",
        )
        config_path = root / "config.json"
        stdin = "\n".join(
            [
                "https://panel.direct.test",
                "",
                "",
                "",
                "",
                "no",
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
        ) + "\n"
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
            input=stdin,
            text=True,
            capture_output=True,
            cwd=ROOT,
        )
        assert result.returncode == 0, result.stderr + result.stdout
        cfg = json.loads(config_path.read_text(encoding="utf-8"))
        assert cfg["network"]["cloudflare_proxy"] == "no"
        assert cfg["network"]["real_ip_enabled"] is False
        assert cfg["telegram"]["token"] == ""
        assert cfg["ptlc"]["api_key"] == ""
        assert cfg["ai"]["api_key"] == ""
        assert cfg["network"]["waf_challenge_secret"] != "replace_me"
        assert len(cfg["network"]["waf_challenge_secret"]) >= 24
        assert len(cfg["resilience"]["replay"]["hmac_secret"]) >= 32


def test_ip_guard_view() -> None:
    guard = (VIEWS / "layouts" / "client-ip-guard.blade.php").read_text(encoding="utf-8")
    assert "https://api.ipify.org?format=json" in guard
    assert "intervalMs = 30000" in guard
    assert "/__pteroprotect/session/reset-clearance" in guard
    assert "visibilitychange" in guard
    assert "pageshow" in guard
    assert "waf_challenge_enabled" in guard
    assert "real_ip_enabled" in guard
    for layout in ("templates/wrapper.blade.php", "layouts/admin.blade.php"):
        text = (VIEWS / layout).read_text(encoding="utf-8")
        assert "@include('layouts.client-ip-guard')" in text, f"{layout} must load client IP guard"


def test_auto_cloudflare_detection_and_opt_out() -> None:
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_HEAD(self) -> None:
            self.send_response(200)
            self.send_header("Server", "cloudflare")
            self.send_header("CF-Ray", "test-SIN")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            panel_url = f"http://127.0.0.1:{server.server_address[1]}"
            v4_file = root / "cf-v4.txt"
            v4_file.write_text("173.245.48.0/20\n103.21.244.0/22\n", encoding="utf-8")
            v6_file = root / "cf-v6.txt"
            v6_file.write_text("2400:cb00::/32\n2606:4700::/32\n", encoding="utf-8")
            example = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
            example["monitor"]["external_url"] = panel_url
            example["network"]["real_ip_enabled"] = False
            example["network"]["cloudflare_proxy"] = "auto"
            example.pop("telegram", None)
            config_path = root / "config.json"
            mirror_path = root / "project-config.json"
            config_path.write_text(json.dumps(example), encoding="utf-8")
            mirror_path.write_text(json.dumps(example), encoding="utf-8")
            env = os.environ.copy()
            env["PTEROPROTECT_CF_IPS_V4_URL"] = v4_file.as_uri()
            env["PTEROPROTECT_CF_IPS_V6_URL"] = v6_file.as_uri()
            command = [
                sys.executable,
                str(WIZARD),
                "--auto-cloudflare",
                "--project-dir",
                str(root),
                "--install-dir",
                str(root / "install"),
                "--config-path",
                str(config_path),
                "--mirror-config-path",
                str(mirror_path),
                "--example-path",
                str(ROOT / "config.example.json"),
            ]
            result = subprocess.run(
                command,
                text=True,
                capture_output=True,
                env=env,
                cwd=ROOT,
            )
            assert result.returncode == 0, result.stderr + result.stdout
            assert "Cloudflare proxy detected" in result.stdout
            cfg = json.loads(config_path.read_text(encoding="utf-8"))
            mirror = json.loads(mirror_path.read_text(encoding="utf-8"))
            assert cfg["network"]["real_ip_enabled"] is True
            assert "telegram" not in cfg
            assert cfg["network"]["real_ip_header"] == "CF-Connecting-IP"
            assert cfg["network"]["real_ip_recursive"] is True
            assert cfg["network"]["trusted_proxy_ipv4_cidrs"] == "173.245.48.0/20,103.21.244.0/22"
            assert cfg["network"]["trusted_proxy_ipv6_cidrs"] == "2400:cb00::/32,2606:4700::/32"
            assert mirror["network"]["real_ip_enabled"] is True
            assert mirror["network"]["trusted_proxy_ipv4_cidrs"] == cfg["network"]["trusted_proxy_ipv4_cidrs"]

            cfg["network"]["cloudflare_proxy"] = "no"
            cfg["network"]["real_ip_enabled"] = False
            cfg["network"]["trusted_proxy_ipv4_cidrs"] = ""
            cfg["network"]["trusted_proxy_ipv6_cidrs"] = ""
            config_path.write_text(json.dumps(cfg), encoding="utf-8")
            result = subprocess.run(
                command,
                text=True,
                capture_output=True,
                env=env,
                cwd=ROOT,
            )
            assert result.returncode == 0, result.stderr + result.stdout
            assert "Cloudflare auto-config skipped" in result.stdout
            cfg = json.loads(config_path.read_text(encoding="utf-8"))
            assert cfg["network"]["real_ip_enabled"] is False
            assert cfg["network"]["trusted_proxy_ipv4_cidrs"] == ""
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_setup_flags_and_realip_sanitizer() -> None:
    setup = (ROOT / "setup.sh").read_text(encoding="utf-8")
    assert "--config             Run the interactive config wizard" in setup
    assert "--config-only        Run the interactive config wizard" in setup
    assert "setup_config_wizard.py" in setup
    assert "--auto-cloudflare" in setup
    assert "auto-detecting optional Cloudflare proxy real-IP setup" in setup
    assert "real_ip_(?:header|recursive)" in setup
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Cloudflare is optional" in readme
    assert "Cloudflare proxy (optional)" in readme
    assert "cloudflare_proxy" in readme
    assert "Local firewall bans" in readme


def main() -> int:
    test_wizard_help_and_cloudflare()
    test_wizard_direct_mode()
    test_auto_cloudflare_detection_and_opt_out()
    test_ip_guard_view()
    test_setup_flags_and_realip_sanitizer()
    print("PASS test_config_wizard_and_ip_guard")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
