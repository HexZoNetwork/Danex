#!/usr/bin/env python3
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "pteroprotect_site_blacklist.py"


def env_for(tmp, include, extra=None):
    env = os.environ.copy()
    env["PTEROPROTECT_SITE_BLACKLIST_FILE"] = str(tmp / "state.json")
    env["PTEROPROTECT_SITE_BLACKLIST_LOCK"] = str(tmp / "state.lock")
    env["PTEROPROTECT_SITE_BLACKLIST_INCLUDE"] = str(include)
    env["PTEROPROTECT_SITE_BLACKLIST_NO_RELOAD"] = "1"
    env["PTEROPROTECT_CONFIG_FILE"] = str(tmp / "config.json")
    if extra:
        env.update(extra)
    return env


def run_cli(tmp, include, args, extra=None):
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)] + args,
        env=env_for(tmp, include, extra),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return proc


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def test_core():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        include = tmp / "inc.conf"
        p = run_cli(tmp, include, ["ban", "203.0.113.7", "3600"])
        check(p.returncode == 0, f"ban failed: {p.stderr}")
        p = run_cli(tmp, include, ["ban", "2001:db8::1234", "3600"])
        check(p.returncode == 0, f"v6 ban failed: {p.stderr}")
        p = run_cli(tmp, include, ["ban", "::ffff:198.51.100.8", "3600"])
        check(p.returncode == 0, f"mapped ban failed: {p.stderr}")
        text = include.read_text()
        check("203.0.113.7/32 1;" in text, "missing v4 entry")
        check("2001:db8::/64 1;" in text, "v6 did not aggregate to /64")
        check("198.51.100.8/32 1;" in text, "mapped v4 not normalized")
        p = run_cli(tmp, include, ["unban", "203.0.113.7"])
        check(p.returncode == 0, f"unban failed: {p.stderr}")
        text = include.read_text()
        check("203.0.113.7" not in text, "v4 still present after unban")
        check("2001:db8::/64 1;" in text, "v6 lost after unban")

        state = json.loads((tmp / "state.json").read_text())
        key = "2001:db8::/64"
        state["bans"][key]["expires"] = int(time.time()) - 5
        state["bans"]["198.51.100.8/32"]["expires"] = 0
        (tmp / "state.json").write_text(json.dumps(state))
        p = run_cli(tmp, include, ["sync"])
        check(p.returncode == 0, f"sync failed: {p.stderr}")
        text = include.read_text()
        check("2001:db8::/64" not in text, "expired v6 not pruned")
        check("198.51.100.8/32 1;" in text, "permanent ban not retained")
        state = json.loads((tmp / "state.json").read_text())
        check(key not in state["bans"], "expired entry still in state")

        p = run_cli(tmp, include, ["ban", "2001:db8::1", "60"])
        check(p.returncode == 0, f"re-ban failed: {p.stderr}")
        p = run_cli(tmp, include, ["ban", "2001:db8::2", "0"])
        check(p.returncode == 0, f"permanent ban failed: {p.stderr}")
        state = json.loads((tmp / "state.json").read_text())
        check(state["bans"]["2001:db8::/64"]["expires"] == 0, "permanent upgrade failed")


def test_allowlist_exemption():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        include = tmp / "inc.conf"
        banned_v4 = "203.0.113.20"
        banned_v6 = "2001:db8:abcd::1"
        other_v4 = "203.0.113.21"
        p = run_cli(tmp, include, ["ban", banned_v4, "3600"])
        check(p.returncode == 0, f"v4 ban failed: {p.stderr}")
        p = run_cli(tmp, include, ["ban", banned_v6, "3600"])
        check(p.returncode == 0, f"v6 ban failed: {p.stderr}")
        p = run_cli(tmp, include, ["ban", other_v4, "3600"])
        check(p.returncode == 0, f"other ban failed: {p.stderr}")
        text = include.read_text()
        check("203.0.113.20/32 1;" in text, "pre-allow v4 ban missing")
        check("2001:db8:abcd::/64 1;" in text, "pre-allow v6 ban missing")

        (tmp / "config.json").write_text(json.dumps({
            "network": {"essential_allowlist": [banned_v4, banned_v6]}
        }), encoding="utf-8")
        p = run_cli(tmp, include, ["sync"])
        check(p.returncode == 0, f"sync failed: {p.stderr}")
        text = include.read_text()
        check("203.0.113.20/32" not in text, "allowlisted v4 still enforced")
        check("2001:db8:abcd::/64" not in text, "allowlisted v6 still enforced")
        check("203.0.113.21/32 1;" in text, "non-allowlisted ban dropped")

        p = run_cli(tmp, include, ["ban", "203.0.113.20", "60"])
        check(p.returncode == 0, f"allowlisted ban failed: {p.stderr}")
        p = run_cli(tmp, include, ["list"])
        check(p.returncode == 0 and "203.0.113.20" not in p.stdout, "allowlisted ban listed")
        check("203.0.113.21" in p.stdout, "normal ban missing from list")

        (tmp / "config.json").write_text('{"network":{"essential_allowlist":[]}}', encoding="utf-8")
        p = run_cli(tmp, include, ["sync"])
        check(p.returncode == 0, f"sync failed: {p.stderr}")
        check("203.0.113.20/32 1;" in include.read_text(), "removed allowlist did not restore retained ban")


def test_reload_failure_rolls_back():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        include = tmp / "inc.conf"
        include.write_text("198.51.100.9/32 1;\n")
        fake = tmp / "nginx"
        fake.write_text("#!/bin/sh\nexit 1\n")
        fake.chmod(0o755)
        p = run_cli(
            tmp,
            include,
            ["ban", "203.0.113.10", "60"],
            {
                "PTEROPROTECT_SITE_BLACKLIST_NO_RELOAD": "0",
                "PTEROPROTECT_NGINX_BIN": str(fake),
                "PTEROPROTECT_SYSTEMCTL_BIN": "/nonexistent-systemctl",
            },
        )
        check(p.returncode == 1, f"expected reload failure, got {p.returncode}")
        check(include.read_text() == "198.51.100.9/32 1;\n", "rollback did not restore include")


def free_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def fetch(port, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    conn.request("GET", "/", headers=headers or {})
    resp = conn.getresponse()
    body = resp.read()
    status = resp.status
    conn.close()
    return status, body


def test_nginx_enforcement():
    nginx = subprocess.run(["sh", "-c", "command -v nginx"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if nginx.returncode != 0 or not nginx.stdout.strip():
        print("skip nginx enforcement (nginx not found)")
        return
    nginx_bin = nginx.stdout.strip()
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        include = tmp / "inc.conf"
        include.write_text("203.0.113.7/32 1;\n2001:db8::/64 1;\n")
        direct_include = tmp / "direct_inc.conf"
        direct_include.write_text("127.0.0.1/32 1;\n")
        direct_port = free_port()
        cf_port = free_port()
        direct_banned_port = free_port()
        other_port = free_port()
        conf = tmp / "nginx.conf"
        conf.write_text(
            f"worker_processes 1;\n"
            f"pid {tmp}/nginx.pid;\n"
            f"error_log {tmp}/error.log;\n"
            f"events {{ worker_connections 64; }}\n"
            f"http {{\n"
            f"  access_log off;\n"
            f"  client_body_temp_path {tmp}/body;\n"
            f"  proxy_temp_path {tmp}/proxy;\n"
            f"  fastcgi_temp_path {tmp}/fastcgi;\n"
            f"  uwsgi_temp_path {tmp}/uwsgi;\n"
            f"  scgi_temp_path {tmp}/scgi;\n"
            f"  geo $remote_addr $pteroprotect_site_blocked {{ default 0; include {include}; }}\n"
            f"  geo $remote_addr $pteroprotect_site_blocked_direct {{ default 0; include {direct_include}; }}\n"
            f"  server {{\n"
            f"    listen 127.0.0.1:{direct_port};\n"
            f"    location / {{ if ($pteroprotect_site_blocked) {{ return 470; }} return 200 'ok'; }}\n"
            f"  }}\n"
            f"  server {{\n"
            f"    listen 127.0.0.1:{cf_port};\n"
            f"    set_real_ip_from 127.0.0.1;\n"
            f"    real_ip_header CF-Connecting-IP;\n"
            f"    real_ip_recursive on;\n"
            f"    location / {{ if ($pteroprotect_site_blocked) {{ return 470; }} return 200 'ok'; }}\n"
            f"  }}\n"
            f"  server {{\n"
            f"    listen 127.0.0.1:{direct_banned_port};\n"
            f"    location / {{ if ($pteroprotect_site_blocked_direct) {{ return 470; }} return 200 'ok'; }}\n"
            f"  }}\n"
            f"  server {{\n"
            f"    listen 127.0.0.1:{other_port};\n"
            f"    location / {{ return 200 'other-ok'; }}\n"
            f"  }}\n"
            f"}}\n"
        )
        test = subprocess.run([nginx_bin, "-t", "-c", str(conf), "-p", str(tmp)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        check(test.returncode == 0, f"nginx -t failed: {test.stderr}")
        start = subprocess.run([nginx_bin, "-c", str(conf), "-p", str(tmp)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        check(start.returncode == 0, f"nginx start failed: {start.stderr}")
        try:
            deadline = time.time() + 3
            while time.time() < deadline:
                try:
                    fetch(direct_port)
                    break
                except OSError:
                    time.sleep(0.05)
            status, body = fetch(direct_port)
            check(status == 200 and body == b"ok", f"direct allowed failed: {status} {body!r}")
            status, body = fetch(direct_port, {"CF-Connecting-IP": "203.0.113.7"})
            check(status == 200 and body == b"ok", f"untrusted CF header was honored: {status} {body!r}")
            status, body = fetch(direct_banned_port)
            check(status == 470 and body == b"", f"direct source ban failed: {status} {body!r}")
            status, body = fetch(other_port)
            check(status == 200 and body == b"other-ok", f"ban leaked to other vhost: {status} {body!r}")
            status, body = fetch(cf_port, {"CF-Connecting-IP": "203.0.113.7"})
            check(status == 470 and body == b"", f"cf banned failed: {status} {body!r}")
            status, body = fetch(cf_port, {"CF-Connecting-IP": "2001:db8::abcd"})
            check(status == 470 and body == b"", f"cf v6 banned failed: {status} {body!r}")
            status, body = fetch(cf_port, {"CF-Connecting-IP": "198.51.100.4"})
            check(status == 200 and body == b"ok", f"cf allowed failed: {status} {body!r}")
        finally:
            subprocess.run([nginx_bin, "-c", str(conf), "-p", str(tmp), "-s", "quit"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    tests = [test_core, test_allowlist_exemption, test_reload_failure_rolls_back, test_nginx_enforcement]
    for test in tests:
        test()
        print(f"PASS {test.__name__}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
