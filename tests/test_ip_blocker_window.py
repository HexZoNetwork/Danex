#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
from datetime import datetime, timezone


ROOT = pathlib.Path(__file__).resolve().parents[1]
WINDOW = ROOT / "scripts/access_log_window.py"
NORMALIZE = ROOT / "scripts/pteroprotect_nginx_normalize.py"


def ts(now: float) -> str:
    return datetime.fromtimestamp(now, timezone.utc).strftime("%d/%b/%Y:%H:%M:%S +0000")


def line(ip: str, when: float, path: str, status: int) -> str:
    return f'{ip} - - [{ts(when)}] "GET {path} HTTP/1.1" {status} 64 "-" "test-agent"\n'


def test_window(tmp: pathlib.Path) -> None:
    now = datetime.now(timezone.utc).timestamp()
    log = tmp / "access.log"
    state = tmp / "state.json"
    out = tmp / "out"
    log.write_text(
        line("198.51.100.7", now, "/__pteroprotect/challenge?rd=/", 302)
        + line("198.51.100.7", now, "/server/select-plan", 504)
        + line("198.51.100.8", now, "/api/remote/status", 429),
        encoding="utf-8",
    )
    cmd = [
        sys.executable,
        str(WINDOW),
        "--log", str(log),
        "--state", str(state),
        "--out-dir", str(out),
        "--window", "60",
        "--accepted-ignore-regex", "^/__pteroprotect/challenge(/|$)",
    ]
    subprocess.run(cmd, check=True)
    with log.open("a", encoding="utf-8") as handle:
        handle.write(line("198.51.100.7", now + 0.2, "/server/select-plan", 200))
    subprocess.run(cmd, check=True)
    accepted = (out / "accepted.txt").read_text(encoding="utf-8")
    overload = (out / "overload.txt").read_text(encoding="utf-8")
    limiter = (out / "limiter.txt").read_text(encoding="utf-8")
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    if "       1 198.51.100.7" not in accepted:
        raise AssertionError("incremental accepted count for 200 traffic is wrong")
    if "       1 198.51.100.7" not in overload:
        raise AssertionError("overload count should include 504 traffic exactly once")
    if "       1 198.51.100.8" not in limiter:
        raise AssertionError("limiter count should include 429 traffic")
    if summary["overload_total"] != 2 or summary["limiter_total"] != 1:
        raise AssertionError(f"unexpected summary totals: {summary}")
    second = json.loads(state.read_text(encoding="utf-8"))
    if second.get("offset", 0) <= 0:
        raise AssertionError("window state did not advance read offset")


def test_normalize(tmp: pathlib.Path) -> None:
    nginx = tmp / "nginx"
    enabled = nginx / "sites-enabled"
    enabled.mkdir(parents=True)
    panel = enabled / "pterodactyl.conf"
    panel.write_text(
        "server {\n"
        "    listen 443 ssl;\n"
        "    server_name hx.example.test;\n"
        "    access_log /var/log/nginx/pterodactyl.app-access.log combined;\n"
        "    location / {\n"
        "        proxy_pass http://127.0.0.1:8080;\n"
        "    }\n"
        "    location /__pteroprotect/challenge/check {\n"
        "        internal;\n"
        "        proxy_pass http://127.0.0.1:18444;\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    api = enabled / "api.conf"
    api.write_text(
        "server {\n"
        "    listen 443 ssl;\n"
        "    server_name api.example.test;\n"
        "    location / {\n"
        "        proxy_pass http://127.0.0.1:8787;\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    subprocess.run(
        [sys.executable, str(NORMALIZE), "--nginx-dir", str(nginx), "--apply", "--no-validate"],
        check=True,
    )
    panel_text = panel.read_text(encoding="utf-8")
    api_text = api.read_text(encoding="utf-8")
    for text in (panel_text, api_text):
        if "access_log /var/log/nginx/pteroprotect.access.log combined;" not in text:
            raise AssertionError("canonical access log missing from normalized vhost")
        if "limit_conn pteroprotect_api_global_conn 120;" not in text:
            raise AssertionError("global connection limit missing from normalized vhost")
        if "limit_req zone=pteroprotect_api_global_req burst=120 nodelay;" not in text:
            raise AssertionError("global request limit missing from normalized vhost")
    if "pterodactyl.app-access.log" in panel_text:
        raise AssertionError("old per-vhost access log was not replaced")
    challenge_block = panel_text.split("location /__pteroprotect/challenge/check {", 1)[1].split("}", 1)[0]
    if "limit_conn pteroprotect_conn" in challenge_block or "limit_req zone=pteroprotect_req" in challenge_block:
        raise AssertionError("challenge check location must not get public limits")

    # A failed validation restores every modified file.
    before = (panel_text, api_text)
    panel.write_text(panel_text.replace("proxy_pass http://127.0.0.1:8080;", "proxy_pass http://127.0.0.1:8080;"), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(NORMALIZE), "--nginx-dir", str(nginx), "--apply", "--validate-command", "false"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if result.returncode == 0:
        raise AssertionError("normalizer should fail when validation fails")
    if panel.read_text(encoding="utf-8") != before[0] or api.read_text(encoding="utf-8") != before[1]:
        raise AssertionError("normalizer did not restore files after validation failure")


def main() -> int:
    with tempfile.TemporaryDirectory() as raw:
        tmp = pathlib.Path(raw)
        test_window(tmp)
        test_normalize(tmp)
    print("ip blocker access window and nginx normalize tests ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
